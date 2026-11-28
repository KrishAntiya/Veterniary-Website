from . import db
from .views import current_cart_id

# Font Awesome icon per animal, picked by a word in its slug.
_ANIMAL_ICONS = [
    ('cattle', 'fa-cow'), ('cow', 'fa-cow'), ('buffalo', 'fa-cow'),
    ('dog', 'fa-dog'), ('cat', 'fa-cat'),
    ('poultry', 'fa-kiwi-bird'), ('bird', 'fa-kiwi-bird'),
    ('horse', 'fa-horse'), ('equine', 'fa-horse'),
    ('fish', 'fa-fish'), ('aqua', 'fa-fish'),
]


def animal_icon(slug):
    return next((icon for word, icon in _ANIMAL_ICONS if word in slug), 'fa-paw')


def cart_context(request):
    return {'cart_item_count': db.cart_item_count(current_cart_id(request))}


def nav_context(request):
    """Header menu: animals and the biggest product categories."""
    animals = db.all_animals()
    for a in animals:
        a['icon'] = animal_icon(a['slug'])
    return {'nav_animals': animals, 'nav_categories': db.nav_categories(6)}
