"""How a CSV `product_type` value maps to animals and one product category.

A product_type is a comma-separated list mixing animal tags and product
categories, e.g. "Large Animals , Anthelmentics" or "Skin Care , Birds ,
Large Animals". Used by import_csv.py and the 2026-11-29 data script.
"""

# Lower-cased CSV tag -> slugs of store_animal rows it stands for.
ANIMAL_TAGS = {
    'large animals': ['cattle-dairy', 'horse'],
    'birds': ['poultry-birds'],
}

# Every product in large_animals_products.csv is a large-animal product, so a
# row with no animal tag at all still gets these animals.
DEFAULT_ANIMALS = ['cattle-dairy', 'horse']


def split_product_type(product_type, default_animals=DEFAULT_ANIMALS):
    """Return (animal_slugs, category_name_or_None) for a CSV product_type."""
    animals, category = [], None
    for part in (product_type or '').split(','):
        part = ' '.join(part.split())  # trim and collapse inner spaces
        if not part:
            continue
        slugs = ANIMAL_TAGS.get(part.lower())
        if slugs:
            animals.extend(s for s in slugs if s not in animals)
        elif category is None:
            category = part
    return (animals or list(default_animals)), category
