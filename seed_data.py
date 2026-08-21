import os
import django

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'vetcare_project.settings')
django.setup()

from store.models import Category, Product

def seed_data():
    if Category.objects.exists():
        print("Data already exists. Skipping.")
        return

    print("Seeding Categories...")
    cat1 = Category.objects.create(name='Cattle & Dairy', slug='cattle-dairy')
    cat2 = Category.objects.create(name='Dogs & Puppies', slug='dogs-puppies')
    cat3 = Category.objects.create(name='Cats & Kittens', slug='cats-kittens')
    cat4 = Category.objects.create(name='Poultry / Birds', slug='poultry-birds')

    print("Seeding Products...")
    Product.objects.create(
        category=cat1,
        name='Calcium Supplement for Cows',
        slug='calcium-supplement',
        price=450.00,
        old_price=500.00,
        is_featured=True,
        is_available=True
    )
    Product.objects.create(
        category=cat2,
        name='Anti-Tick Shampoo',
        slug='anti-tick-shampoo',
        price=299.00,
        old_price=350.00,
        is_featured=True,
        is_available=True
    )
    Product.objects.create(
        category=cat3,
        name='Cat Dewormer Tablets',
        slug='cat-dewormer',
        price=150.00,
        old_price=180.00,
        is_featured=True,
        is_available=True
    )
    Product.objects.create(
        category=cat4,
        name='Bird Multivitamin Drops',
        slug='bird-multivitamin',
        price=120.00,
        is_featured=True,
        is_available=True
    )
    print("Successfully seeded sample data!")

if __name__ == '__main__':
    seed_data()
