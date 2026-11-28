"""Give animals (home page tiles) an image from media/categories/ by keyword."""
import os

import django

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'vetcare_project.settings')
django.setup()

from store import db

# (keywords in the animal name, image path under media/)
RULES = [
    (('cattle', 'dairy', 'cow'), 'categories/Cattle.png'),
    (('dog', 'puppies'), 'categories/Dog.png'),
    (('cat', 'kittens'), 'categories/cat.png'),
    (('poultry', 'bird'), 'categories/poultry.png'),
    (('fish', 'aqua'), 'categories/Fish.png'),
    (('horse', 'equine'), 'categories/Horse.png'),
]


def update_images():
    for animal in db.query("SELECT id, name FROM store_animal WHERE image IS NULL OR image = ''"):
        name_lower = animal['name'].lower()
        image = next((img for words, img in RULES if any(w in name_lower for w in words)), None)
        if image is None:
            continue
        db.execute("UPDATE store_animal SET image = %s WHERE id = %s", [image, animal['id']])
        print(f"Updated image for animal: {animal['name']} -> {image}")


if __name__ == '__main__':
    update_images()
