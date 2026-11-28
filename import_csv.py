import os
import django
import csv
from django.utils.text import slugify
from django.core.files import File

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'vetcare_project.settings')
django.setup()

from store.models import Category, Product

def import_data():
    csv_file_path = r"d:\Swastik Pharma\large_animals_products.csv"
    base_image_dir = r"d:\Swastik Pharma\images"

    with open(csv_file_path, newline='', encoding='utf-8-sig') as csvfile:
        reader = csv.DictReader(csvfile)
        
        for row in reader:
            title = row.get('title', '').strip()
            if not title:
                continue
            
            # Check if product already exists to avoid duplicates if run multiple times
            if Product.objects.filter(name=title).exists():
                print(f"Product already exists: {title}")
                continue

            product_type = row.get('product_type', '').strip()
            price_str = row.get('price', '0')
            description = row.get('description', '')
            local_image_paths = row.get('local_image_paths', '')

            # Parse category
            cat_name = "Uncategorized"
            if product_type:
                # Use the first part if separated by comma
                cat_name = product_type.split(',')[0].strip()

            cat_slug = slugify(cat_name)
            if not cat_slug:
                cat_slug = 'uncategorized'
            
            category, created = Category.objects.get_or_create(
                slug=cat_slug,
                defaults={'name': cat_name}
            )

            # Parse price
            try:
                price = float(price_str)
            except ValueError:
                price = 0.0

            # Product slug
            prod_slug_base = slugify(title)[:40]
            prod_slug = prod_slug_base
            counter = 1
            while Product.objects.filter(slug=prod_slug).exists():
                prod_slug = f"{prod_slug_base}-{counter}"
                counter += 1

            product = Product(
                category=category,
                name=title,
                slug=prod_slug,
                description=description,
                price=price,
                old_price=price,
                is_available=True
            )

            # Handle image
            if local_image_paths:
                first_image_path = local_image_paths.split('|')[0].strip()
                # first_image_path is something like "output\images\..."
                if "images\\" in first_image_path:
                    rel_path = first_image_path.split("images\\", 1)[1]
                    abs_path = os.path.join(base_image_dir, rel_path)
                    
                    if os.path.exists(abs_path):
                        with open(abs_path, 'rb') as f:
                            product.image.save(os.path.basename(abs_path), File(f), save=False)
                    else:
                        print(f"Image not found: {abs_path}")
            
            product.save()
            print(f"Imported: {title}")

    print("Import finished.")

if __name__ == '__main__':
    import_data()
