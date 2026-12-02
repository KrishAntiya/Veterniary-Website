"""Database access for the admin panel (/manage/), written as raw SQL.

Built on the helpers in store/db.py. Every query uses %s placeholders, so
values are always passed as parameters, never formatted into the SQL.
"""
from django.db import transaction

from store.db import (  # noqa: F401  (create_category / set_product_animals are re-exported for the views)
    ANIMAL_COLUMNS,
    PRODUCT_COLUMNS,
    create_category,
    execute,
    query,
    query_one,
    scalar,
    set_product_animals,
    slugify_unique,
    with_image_url,
)


def dashboard_stats():
    return query_one("""
        SELECT
            (SELECT COUNT(*) FROM store_product) AS products,
            (SELECT COUNT(*) FROM store_product WHERE is_available = 1) AS products_live,
            (SELECT COUNT(*) FROM store_product WHERE is_available = 0) AS products_hidden,
            (SELECT COUNT(*) FROM store_product WHERE image = '') AS products_no_image,
            (SELECT COUNT(*) FROM store_category) AS categories,
            (SELECT COUNT(*) FROM store_animal) AS animals,
            (SELECT COUNT(*) FROM store_product WHERE category_id IS NULL) AS products_no_category,
            (SELECT COUNT(*) FROM store_product p WHERE NOT EXISTS
                (SELECT 1 FROM store_product_animal pa WHERE pa.product_id = p.id)) AS products_no_animal,
            (SELECT COUNT(*) FROM Users) AS users,
            (SELECT COUNT(*) FROM Users WHERE is_admin = 1) AS admins,
            (SELECT COUNT(DISTINCT cart_id) FROM store_cartitem) AS active_carts
    """)


# ---------------------------------------------------------------- products

NO_CATEGORY = 'none'   # filter value meaning "products without a category"
NO_ANIMAL = 'none'     # filter value meaning "products without an animal"


def panel_products(search='', category_id=None, page=1, per_page=25, animal_id=None):
    """One page of products for the panel, plus the total match count.
    category_id / animal_id may be an id or 'none'."""
    where, params = [], []
    if search:
        where.append("p.name LIKE %s")
        params.append(f"%{search}%")
    if category_id == NO_CATEGORY:
        where.append("p.category_id IS NULL")
    elif category_id:
        where.append("p.category_id = %s")
        params.append(category_id)
    if animal_id == NO_ANIMAL:
        where.append("NOT EXISTS (SELECT 1 FROM store_product_animal pa WHERE pa.product_id = p.id)")
    elif animal_id:
        where.append("EXISTS (SELECT 1 FROM store_product_animal pa "
                     "WHERE pa.product_id = p.id AND pa.animal_id = %s)")
        params.append(animal_id)
    where_sql = ('WHERE ' + ' AND '.join(where)) if where else ''
    total = scalar(f"SELECT COUNT(*) FROM store_product p {where_sql}", params)
    rows = query(
        f"""
        SELECT p.id, p.name, p.image, p.price, p.old_price, p.is_available,
               p.is_featured, p.is_bestseller, c.name AS category_name,
               (SELECT STRING_AGG(a.name, ', ') WITHIN GROUP (ORDER BY a.sort_order)
                  FROM store_product_animal pa JOIN store_animal a ON a.id = pa.animal_id
                 WHERE pa.product_id = p.id) AS animal_names
        FROM store_product p
        LEFT JOIN store_category c ON c.id = p.category_id
        {where_sql}
        ORDER BY p.id DESC
        OFFSET %s ROWS FETCH NEXT %s ROWS ONLY
        """,
        params + [(page - 1) * per_page, per_page],
    )
    return [with_image_url(r) for r in rows], total


def get_product(product_id):
    return with_image_url(query_one(
        f"SELECT {PRODUCT_COLUMNS} FROM store_product p WHERE p.id = %s", [product_id]
    ))


def create_product(d):
    return scalar(
        """
        INSERT INTO store_product
            (category_id, name, slug, image, description, price, old_price,
             rating, reviews_count, is_featured, is_bestseller, is_available, created_at)
        OUTPUT INSERTED.id
        VALUES (%s, %s, %s, %s, %s, %s, %s, 0, 0, %s, %s, %s, SYSDATETIMEOFFSET())
        """,
        [d['category_id'], d['name'], slugify_unique('store_product', d['name']),
         d.get('image') or '', d['description'], d['price'], d['old_price'],
         d['is_featured'], d['is_bestseller'], d['is_available']],
    )


def update_product(product_id, d):
    """Update a product. The image changes only when d['image'] is given."""
    sets = ["category_id = %s", "name = %s", "slug = %s", "description = %s",
            "price = %s", "old_price = %s", "is_featured = %s",
            "is_bestseller = %s", "is_available = %s"]
    params = [d['category_id'], d['name'],
              slugify_unique('store_product', d['name'], exclude_id=product_id),
              d['description'], d['price'], d['old_price'],
              d['is_featured'], d['is_bestseller'], d['is_available']]
    if d.get('image'):
        sets.append("image = %s")
        params.append(d['image'])
    return execute(
        f"UPDATE store_product SET {', '.join(sets)} WHERE id = %s", params + [product_id]
    )


def delete_product(product_id):
    """Delete a product, removing it from carts and animal links first (FKs)."""
    with transaction.atomic():
        execute("DELETE FROM store_cartitem WHERE product_id = %s", [product_id])
        execute("DELETE FROM store_product_animal WHERE product_id = %s", [product_id])
        return execute("DELETE FROM store_product WHERE id = %s", [product_id])


def set_product_available(product_id, available):
    return execute(
        "UPDATE store_product SET is_available = %s WHERE id = %s", [available, product_id]
    )


# ---------------------------------------------------------------- categories

def panel_categories():
    return [with_image_url(r) for r in query("""
        SELECT c.id, c.name, c.slug, c.image, COUNT(p.id) AS product_count
        FROM store_category c
        LEFT JOIN store_product p ON p.category_id = c.id
        GROUP BY c.id, c.name, c.slug, c.image
        ORDER BY c.name
    """)]


def category_choices():
    return [(r['id'], r['name']) for r in query(
        "SELECT id, name FROM store_category ORDER BY name"
    )]


def get_category(category_id):
    return with_image_url(query_one(
        "SELECT id, name, slug, image FROM store_category WHERE id = %s", [category_id]
    ))


def update_category(category_id, name, image=None):
    sets, params = ["name = %s", "slug = %s"], [
        name, slugify_unique('store_category', name, exclude_id=category_id)]
    if image:
        sets.append("image = %s")
        params.append(image)
    return execute(
        f"UPDATE store_category SET {', '.join(sets)} WHERE id = %s", params + [category_id]
    )


def category_product_count(category_id):
    return scalar("SELECT COUNT(*) FROM store_product WHERE category_id = %s", [category_id])


def delete_category(category_id, move_to=None, delete_products=False, uncategorize=False):
    """Delete a category. Its products are first moved to `move_to`,
    deleted (and removed from carts) when `delete_products` is True, or
    left without a category when `uncategorize` is True.
    Returns the number of products moved/deleted, or None if the category
    still has products and neither option was chosen."""
    with transaction.atomic():
        affected = 0
        if move_to:
            affected = execute(
                "UPDATE store_product SET category_id = %s WHERE category_id = %s",
                [move_to, category_id],
            )
        elif uncategorize:
            affected = execute(
                "UPDATE store_product SET category_id = NULL WHERE category_id = %s", [category_id]
            )
        elif delete_products:
            for table in ('store_cartitem', 'store_product_animal'):
                execute(
                    f"DELETE FROM {table} WHERE product_id IN "
                    "(SELECT id FROM store_product WHERE category_id = %s)",
                    [category_id],
                )
            affected = execute("DELETE FROM store_product WHERE category_id = %s", [category_id])
        if category_product_count(category_id):
            return None
        execute("DELETE FROM store_category WHERE id = %s", [category_id])
        return affected


# ---------------------------------------------------------------- users

def panel_users(search=''):
    params, where = [], ''
    if search:
        where = "WHERE FullName LIKE %s OR Email LIKE %s"
        params = [f"%{search}%", f"%{search}%"]
    return query(
        f"""
        SELECT UserId, FullName, Email, PhoneNumber, IsActive, is_admin,
               CreatedAt, LastLoginAt
        FROM Users {where}
        ORDER BY UserId
        """,
        params,
    )


USER_FLAGS = {'admin': 'is_admin', 'active': 'IsActive'}


def toggle_user_flag(user_id, flag):
    column = USER_FLAGS[flag]  # whitelist: never put user input into SQL
    return execute(
        f"UPDATE Users SET {column} = 1 - {column}, UpdatedAt = SYSDATETIMEOFFSET() "
        "WHERE UserId = %s",
        [user_id],
    )


# ---------------------------------------------------------------- animals (admin panel)

def panel_animals():
    return [with_image_url(r) for r in query(f"""
        SELECT {ANIMAL_COLUMNS}, COUNT(pa.product_id) AS product_count
        FROM store_animal a
        LEFT JOIN store_product_animal pa ON pa.animal_id = a.id
        GROUP BY a.id, a.name, a.slug, a.image, a.sort_order
        ORDER BY a.sort_order, a.name
    """)]


def animal_choices():
    return [(r['id'], r['name']) for r in query(
        "SELECT id, name FROM store_animal ORDER BY sort_order, name"
    )]


def get_animal(animal_id):
    return with_image_url(query_one(
        f"SELECT {ANIMAL_COLUMNS} FROM store_animal a WHERE a.id = %s", [animal_id]
    ))


def animal_product_count(animal_id):
    return scalar("SELECT COUNT(*) FROM store_product_animal WHERE animal_id = %s", [animal_id])


def create_animal(name, sort_order=0, image=''):
    return scalar(
        "INSERT INTO store_animal (name, slug, image, sort_order) OUTPUT INSERTED.id "
        "VALUES (%s, %s, %s, %s)",
        [name, slugify_unique('store_animal', name), image or None, sort_order],
    )


def update_animal(animal_id, name, sort_order=0, image=None):
    sets = ["name = %s", "slug = %s", "sort_order = %s"]
    params = [name, slugify_unique('store_animal', name, exclude_id=animal_id), sort_order]
    if image:
        sets.append("image = %s")
        params.append(image)
    return execute(f"UPDATE store_animal SET {', '.join(sets)} WHERE id = %s", params + [animal_id])


def delete_animal(animal_id):
    """Delete an animal. Its products stay; they only lose this animal tag."""
    with transaction.atomic():
        untagged = execute("DELETE FROM store_product_animal WHERE animal_id = %s", [animal_id])
        execute("DELETE FROM store_animal WHERE id = %s", [animal_id])
        return untagged


def product_animal_ids(product_id):
    return [r['animal_id'] for r in query(
        "SELECT animal_id FROM store_product_animal WHERE product_id = %s", [product_id]
    )]
