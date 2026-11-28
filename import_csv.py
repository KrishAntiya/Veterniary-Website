import csv
import os
import shutil

import django

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'vetcare_project.settings')
django.setup()

from django.conf import settings
from django.utils.text import slugify

from store import db
from store.catalog_rules import split_product_type

CSV_FILE_PATH = r"d:\Swastik Pharma\large_animals_products.csv"
BASE_IMAGE_DIR = r"d:\Swastik Pharma\images"


def get_or_create_category(name, slug):
    cat_id = db.scalar("SELECT id FROM store_category WHERE slug = %s", [slug])
    if cat_id:
        return cat_id
    return db.scalar(
        "INSERT INTO store_category (name, slug) OUTPUT INSERTED.id VALUES (%s, %s)",
        [name, slug],
    )


def unique_product_slug(title):
    base = slugify(title)[:40] or 'product'
    slug, counter = base, 1
    while db.scalar("SELECT COUNT(*) FROM store_product WHERE slug = %s", [slug]):
        slug = f"{base}-{counter}"
        counter += 1
    return slug


def copy_image(abs_path):
    """Copy into media/products/ (renaming on clash) and return the media path."""
    dest_dir = os.path.join(settings.MEDIA_ROOT, 'products')
    os.makedirs(dest_dir, exist_ok=True)
    stem, ext = os.path.splitext(os.path.basename(abs_path))
    name, counter = f"{stem}{ext}", 1
    while os.path.exists(os.path.join(dest_dir, name)):
        name = f"{stem}_{counter}{ext}"
        counter += 1
    shutil.copyfile(abs_path, os.path.join(dest_dir, name))
    return f"products/{name}"


def import_data():
    with open(CSV_FILE_PATH, newline='', encoding='utf-8-sig') as csvfile:
        for row in csv.DictReader(csvfile):
            title = row.get('title', '').strip()
            if not title:
                continue

            if db.scalar("SELECT COUNT(*) FROM store_product WHERE name = %s", [title]):
                print(f"Product already exists: {title}")
                continue

            # "Large Animals , Anthelmentics" -> animals [cattle-dairy, horse], category "Anthelmentics"
            animal_slugs, cat_name = split_product_type(row.get('product_type', ''))
            category_id = get_or_create_category(cat_name, slugify(cat_name) or 'category') if cat_name else None

            try:
                price = float(row.get('price', '0'))
            except ValueError:
                price = 0.0

            image = ''
            local_image_paths = row.get('local_image_paths', '')
            if local_image_paths:
                first_image_path = local_image_paths.split('|')[0].strip()
                if "images\\" in first_image_path:
                    rel_path = first_image_path.split("images\\", 1)[1]
                    abs_path = os.path.join(BASE_IMAGE_DIR, rel_path)
                    if os.path.exists(abs_path):
                        image = copy_image(abs_path)
                    else:
                        print(f"Image not found: {abs_path}")

            product_id = db.scalar(
                """
                INSERT INTO store_product
                    (category_id, name, slug, image, description, price, old_price,
                     rating, reviews_count, is_featured, is_bestseller, is_available, created_at)
                OUTPUT INSERTED.id
                VALUES (%s, %s, %s, %s, %s, %s, %s, 0, 0, 0, 0, 1, SYSDATETIMEOFFSET())
                """,
                [category_id, title, unique_product_slug(title), image,
                 row.get('description', ''), price, price],
            )
            animal_ids = []
            for slug in animal_slugs:
                animal = db.get_animal_by_slug(slug)
                if animal:
                    animal_ids.append(animal['id'])
                else:
                    print(f"  ! animal '{slug}' does not exist, tag skipped (add it in the admin panel)")
            db.set_product_animals(product_id, animal_ids)
            print(f"Imported: {title}")

    print("Import finished.")


if __name__ == '__main__':
    import_data()
