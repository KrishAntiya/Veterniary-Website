import os
import django

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'vetcare_project.settings')
django.setup()

from store.models import Category

def update_images():
    categories = Category.objects.all()
    
    for category in categories:
        name_lower = category.name.lower()
        if 'cattle' in name_lower or 'dairy' in name_lower:
            category.image = 'categories/Cattle.png'
        elif 'dog' in name_lower or 'puppies' in name_lower:
            category.image = 'categories/Dog.png'
        elif 'cat' in name_lower or 'kittens' in name_lower:
            category.image = 'categories/cat.png'
        elif 'poultry' in name_lower or 'bird' in name_lower:
            category.image = 'categories/poultry.png'
        elif 'fish' in name_lower or 'aqua' in name_lower:
            category.image = 'categories/Fish.png'
        elif 'horse' in name_lower or 'equine' in name_lower:
            category.image = 'categories/Horse.png'
        else:
            continue
            
        category.save()
        print(f"Updated image for category: {category.name} -> {category.image}")

if __name__ == '__main__':
    update_images()
