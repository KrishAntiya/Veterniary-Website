"""Seed a fresh, empty database with demo animals, product categories and products."""
import os

import django

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'vetcare_project.settings')
django.setup()

from store import db

# (name, slug, image under media/, position)
ANIMALS = [
    ('Cattle & Dairy', 'cattle-dairy', 'categories/Cattle.png', 10),
    ('Dogs & Puppies', 'dogs-puppies', 'categories/Dog.png', 20),
    ('Cats & Kittens', 'cats-kittens', 'categories/cat.png', 30),
    ('Poultry / Birds', 'poultry-birds', 'categories/poultry.png', 40),
    ('Horse', 'horse', 'categories/Horse.png', 50),
    ('Fish', 'fish', 'categories/Fish.png', 60),
]

CATEGORIES = ['Suppliment & Immunity', 'Ectoparasiticide', 'Anthelmentics']

# (animal slug, category name, product name, slug, price, old_price)
PRODUCTS = [
    ('cattle-dairy', 'Suppliment & Immunity', 'Calcium Supplement for Cows', 'calcium-supplement', 450.00, 500.00),
    ('dogs-puppies', 'Ectoparasiticide', 'Anti-Tick Shampoo', 'anti-tick-shampoo', 299.00, 350.00),
    ('cats-kittens', 'Anthelmentics', 'Cat Dewormer Tablets', 'cat-dewormer', 150.00, 180.00),
    ('poultry-birds', 'Suppliment & Immunity', 'Bird Multivitamin Drops', 'bird-multivitamin', 120.00, None),
]


def seed_data():
    if db.scalar("SELECT COUNT(*) FROM store_animal") or db.scalar("SELECT COUNT(*) FROM store_category"):
        print("Data already exists. Skipping.")
        return

    print("Seeding animals...")
    animal_ids = {slug: db.scalar(
        "INSERT INTO store_animal (name, slug, image, sort_order) OUTPUT INSERTED.id VALUES (%s, %s, %s, %s)",
        [name, slug, image, order],
    ) for name, slug, image, order in ANIMALS}

    print("Seeding product categories...")
    category_ids = {name: db.create_category(name) for name in CATEGORIES}

    print("Seeding products...")
    for animal_slug, cat_name, name, slug, price, old_price in PRODUCTS:
        product_id = db.scalar(
            """
            INSERT INTO store_product
                (category_id, name, slug, image, description, price, old_price,
                 rating, reviews_count, is_featured, is_bestseller, is_available, created_at)
            OUTPUT INSERTED.id
            VALUES (%s, %s, %s, '', '', %s, %s, 0, 0, 1, 0, 1, SYSDATETIMEOFFSET())
            """,
            [category_ids[cat_name], name, slug, price, old_price],
        )
        db.set_product_animals(product_id, [animal_ids[animal_slug]])
    print("Successfully seeded sample data!")


if __name__ == '__main__':
    seed_data()
