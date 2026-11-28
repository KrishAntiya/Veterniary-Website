"""One-time change (2026-11-29): split animals out of store_category.

Before: store_category held both animals (Cattle & Dairy, Dogs & Puppies, ...,
"Large Animals") and product categories (Liver Care, Antibiotics, ...), and
each product had exactly one of them.

After:
  store_animal          animals shown on the home page
  store_product_animal  which animals a product is for (several allowed)
  store_category        product categories only; store_product.category_id
                        may be NULL ("No category")

Usage (from the repo root):
  python database/2026-11-29_split_animals.py           dry run: shows what would change, then rolls back
  python database/2026-11-29_split_animals.py --apply   makes the change

Everything runs in one transaction, so a failure changes nothing.
"""
import csv
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'vetcare_project.settings')

import django  # noqa: E402

django.setup()

from django.db import transaction  # noqa: E402

from store import db  # noqa: E402
from store.catalog_rules import split_product_type  # noqa: E402

CSV_PATH = os.path.join(ROOT, 'large_animals_products.csv')

# Old store_category rows that are animals: id -> (expected name, new slug)
ANIMAL_ROWS = {
    1: ('Cattle & Dairy', 'cattle-dairy'),
    2: ('Dogs & Puppies', 'dogs-puppies'),
    3: ('Cats & Kittens', 'cats-kittens'),
    4: ('Poultry / Birds', 'poultry-birds'),
    5: ('Horse', 'horse'),          # its old slug was wrongly 'cattle'
    6: ('Fish', 'fish'),
}
LARGE_ANIMALS_ID = 7

# Demo products from seed_data.py: name -> product category name
SEED_CATEGORIES = {
    'Calcium Supplement for Cows': 'Suppliment & Immunity',
    'Anti-Tick Shampoo': 'Ectoparasiticide',
    'Cat Dewormer Tablets': 'Anthelmentics',
    'Bird Multivitamin Drops': 'Suppliment & Immunity',
}


class DryRun(Exception):
    pass


def create_schema():
    db.execute("""
        IF OBJECT_ID(N'dbo.store_animal', N'U') IS NULL
        CREATE TABLE dbo.store_animal (
            id          BIGINT IDENTITY(1,1) PRIMARY KEY,
            name        NVARCHAR(100) NOT NULL,
            slug        NVARCHAR(50)  NOT NULL UNIQUE,
            image       NVARCHAR(100) NULL,
            sort_order  INT           NOT NULL DEFAULT 0
        )
    """)
    db.execute("""
        IF OBJECT_ID(N'dbo.store_product_animal', N'U') IS NULL
        CREATE TABLE dbo.store_product_animal (
            product_id  BIGINT NOT NULL REFERENCES dbo.store_product(id),
            animal_id   BIGINT NOT NULL REFERENCES dbo.store_animal(id),
            PRIMARY KEY (product_id, animal_id)
        )
    """)
    db.execute("""
        IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = 'IX_store_product_animal_animal')
        CREATE INDEX IX_store_product_animal_animal ON dbo.store_product_animal(animal_id)
    """)
    nullable = db.scalar("""
        SELECT is_nullable FROM sys.columns
        WHERE object_id = OBJECT_ID('dbo.store_product') AND name = 'category_id'
    """)
    if not nullable:
        # An index on the column blocks ALTER COLUMN, so drop and recreate it.
        for idx in db.query("""
            SELECT i.name FROM sys.indexes i
            JOIN sys.index_columns ic ON ic.object_id = i.object_id AND ic.index_id = i.index_id
            JOIN sys.columns c ON c.object_id = ic.object_id AND c.column_id = ic.column_id
            WHERE i.object_id = OBJECT_ID('dbo.store_product') AND c.name = 'category_id'
              AND i.is_primary_key = 0 AND i.is_unique_constraint = 0
        """):
            db.execute(f"DROP INDEX [{idx['name']}] ON dbo.store_product")
        db.execute("ALTER TABLE dbo.store_product ALTER COLUMN category_id BIGINT NULL")
        db.execute("CREATE INDEX IX_store_product_category ON dbo.store_product(category_id)")


def category_id_for(name, cache):
    """Id of the product category with this name, creating it if needed."""
    key = name.lower()
    if key not in cache:
        row = db.query_one("SELECT id FROM store_category WHERE name = %s", [name])
        if row:
            cache[key] = row['id']
        else:
            cache[key] = db.scalar(
                "INSERT INTO store_category (name, slug) OUTPUT INSERTED.id VALUES (%s, %s)",
                [name, db._slugify_unique('store_category', name)],
            )
            print(f"  + created product category: {name}")
    return cache[key]


def migrate():
    """Do the whole change. The caller owns the transaction."""
    if db.scalar("SELECT COUNT(*) FROM sys.tables WHERE name = 'store_animal'") and \
            db.scalar("SELECT COUNT(*) FROM store_animal"):
        raise SystemExit("store_animal already has rows: this change was already applied. Nothing done.")

    for cid, (name, _) in ANIMAL_ROWS.items():
        actual = db.scalar("SELECT name FROM store_category WHERE id = %s", [cid])
        if actual != name:
            raise SystemExit(f"store_category id {cid} is {actual!r}, expected {name!r}. Stopping, nothing changed.")

    create_schema()

    # 1. Animals, copied from the old category rows (same order, same images).
    animal_ids = {}       # new slug -> store_animal.id
    old_to_animal = {}    # old category id -> store_animal.id
    for order, (cid, (name, slug)) in enumerate(ANIMAL_ROWS.items(), start=1):
        image = db.scalar("SELECT image FROM store_category WHERE id = %s", [cid]) or None
        new_id = db.scalar(
            "INSERT INTO store_animal (name, slug, image, sort_order) OUTPUT INSERTED.id "
            "VALUES (%s, %s, %s, %s)",
            [name, slug, image, order * 10],
        )
        animal_ids[slug] = new_id
        old_to_animal[cid] = new_id

    def tag(product_id, slugs):
        for slug in slugs:
            db.execute(
                "IF NOT EXISTS (SELECT 1 FROM store_product_animal WHERE product_id = %s AND animal_id = %s) "
                "INSERT INTO store_product_animal (product_id, animal_id) VALUES (%s, %s)",
                [product_id, animal_ids[slug], product_id, animal_ids[slug]],
            )

    cache = {}
    done = set()

    # 2. CSV products: animals + their real product category.
    with open(CSV_PATH, newline='', encoding='utf-8-sig') as f:
        for row in csv.DictReader(f):
            title = row.get('title', '').strip()
            pid = db.scalar("SELECT id FROM store_product WHERE name = %s", [title]) if title else None
            if not pid:
                print(f"  ! CSV product not in the database, skipped: {title!r}")
                continue
            slugs, cat_name = split_product_type(row.get('product_type', ''))
            tag(pid, slugs)
            cat_id = category_id_for(cat_name, cache) if cat_name else None
            db.execute("UPDATE store_product SET category_id = %s WHERE id = %s", [cat_id, pid])
            done.add(pid)

    # 3. Demo seed products: keep their animal, give them a product category.
    for name, cat_name in SEED_CATEGORIES.items():
        row = db.query_one("SELECT id, category_id FROM store_product WHERE name = %s", [name])
        if not row or row['id'] in done:
            continue
        if row['category_id'] in old_to_animal:
            db.execute(
                "INSERT INTO store_product_animal (product_id, animal_id) VALUES (%s, %s)",
                [row['id'], old_to_animal[row['category_id']]],
            )
        db.execute("UPDATE store_product SET category_id = %s WHERE id = %s",
                   [category_id_for(cat_name, cache), row['id']])
        done.add(row['id'])

    # 4. Any other product still pointing at an animal row: tag that animal
    #    (Large Animals -> Cattle + Horse) and leave it without a category.
    old_ids = list(ANIMAL_ROWS) + [LARGE_ANIMALS_ID]
    for row in db.query(
        f"SELECT id, category_id FROM store_product WHERE category_id IN ({','.join(['%s'] * len(old_ids))})",
        old_ids,
    ):
        if row['category_id'] == LARGE_ANIMALS_ID:
            tag(row['id'], ['cattle-dairy', 'horse'])
        else:
            db.execute("INSERT INTO store_product_animal (product_id, animal_id) VALUES (%s, %s)",
                       [row['id'], old_to_animal[row['category_id']]])
        db.execute("UPDATE store_product SET category_id = NULL WHERE id = %s", [row['id']])
        print(f"  ~ product id {row['id']} was in an animal category: tagged, category cleared")

    # 5. Remove the animal rows from store_category.
    db.execute(
        f"DELETE FROM store_category WHERE id IN ({','.join(['%s'] * len(old_ids))})", old_ids,
    )


def summary():
    print("\nProducts per animal:")
    for r in db.query("""
        SELECT a.name, COUNT(pa.product_id) AS n FROM store_animal a
        LEFT JOIN store_product_animal pa ON pa.animal_id = a.id
        GROUP BY a.name, a.sort_order ORDER BY a.sort_order
    """):
        print(f"  {r['n']:4}  {r['name']}")
    print("\nProducts per product category:")
    for r in db.query("""
        SELECT c.name, COUNT(p.id) AS n FROM store_category c
        LEFT JOIN store_product p ON p.category_id = c.id
        GROUP BY c.name ORDER BY COUNT(p.id) DESC, c.name
    """):
        print(f"  {r['n']:4}  {r['name']}")
    print(f"\n  {db.scalar('SELECT COUNT(*) FROM store_product WHERE category_id IS NULL'):4}  products with no category")
    print(f"  {db.scalar('SELECT COUNT(*) FROM store_product p WHERE NOT EXISTS (SELECT 1 FROM store_product_animal pa WHERE pa.product_id = p.id)'):4}  products with no animal")
    print(f"  {db.scalar('SELECT COUNT(*) FROM store_product'):4}  products in total")


def main():
    apply = '--apply' in sys.argv
    try:
        with transaction.atomic():
            migrate()
            summary()
            if not apply:
                raise DryRun
    except DryRun:
        print("\nDRY RUN: nothing was changed. Run again with --apply to make these changes.")
        return
    print("\nAPPLIED: the change is saved.")


if __name__ == '__main__':
    main()
