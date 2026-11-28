"""All database access for the store, written as raw SQL.

There are no Django models. Tables are created and changed in SQL Server
directly (see database/schema.sql). Every query uses %s placeholders, so
values are always passed as parameters, never formatted into the SQL.
"""
from django.conf import settings
from django.db import connection, transaction


# ---------------------------------------------------------------- helpers

def _run(cur, sql, params):
    # With no params, pass None so a literal % in the SQL (e.g. LIKE 'x%')
    # isn't mistaken for a placeholder.
    cur.execute(sql, list(params) if params else None)


def query(sql, params=()):
    """Run a SELECT and return a list of dicts (column name -> value)."""
    with connection.cursor() as cur:
        _run(cur, sql, params)
        cols = [c[0] for c in cur.description]
        return [dict(zip(cols, row)) for row in cur.fetchall()]


def query_one(sql, params=()):
    rows = query(sql, params)
    return rows[0] if rows else None


def scalar(sql, params=()):
    with connection.cursor() as cur:
        _run(cur, sql, params)
        row = cur.fetchone()
        return row[0] if row else None


def execute(sql, params=()):
    """Run INSERT/UPDATE/DELETE. Returns the number of affected rows."""
    with connection.cursor() as cur:
        _run(cur, sql, params)
        return cur.rowcount


def media_url(path):
    return f"{settings.MEDIA_URL}{path}" if path else ''


def _with_image_url(row):
    if row is not None:
        row['image_url'] = media_url(row.get('image'))
    return row


# ---------------------------------------------------------------- products

PRODUCT_COLUMNS = """
    p.id, p.name, p.slug, p.image, p.description, p.price, p.old_price,
    p.rating, p.reviews_count, p.is_featured, p.is_bestseller,
    p.is_available, p.created_at, p.category_id
"""


def _products(where='', params=(), order='p.id', limit=None):
    top = f"TOP ({int(limit)})" if limit else ''
    sql = f"""
        SELECT {top} {PRODUCT_COLUMNS}
        FROM store_product p
        WHERE p.is_available = 1 {('AND ' + where) if where else ''}
        ORDER BY {order}
    """
    return [_with_image_url(r) for r in query(sql, params)]


def featured_products():
    return _products('p.is_featured = 1')


def new_arrivals(limit=8):
    return _products(order='p.created_at DESC', limit=limit)


def best_sellers(limit=8):
    return _products('p.is_bestseller = 1', limit=limit)


def deals(limit=8):
    return _products('p.old_price IS NOT NULL AND p.old_price > p.price', limit=limit)


def get_available_product(product_id):
    return _with_image_url(query_one(
        f"SELECT {PRODUCT_COLUMNS} FROM store_product p "
        "WHERE p.id = %s AND p.is_available = 1",
        [product_id],
    ))


# ---------------------------------------------------------------- categories

def all_categories():
    return [_with_image_url(r) for r in query(
        "SELECT id, name, slug, image FROM store_category ORDER BY id"
    )]


# ---------------------------------------------------------------- users

USER_COLUMNS = "UserId, FullName, Email, PhoneNumber, PasswordHash, IsActive, is_admin"


def get_user_by_id(user_id):
    return query_one(f"SELECT {USER_COLUMNS} FROM Users WHERE UserId = %s", [user_id])


def get_user_by_email(email):
    return query_one(f"SELECT {USER_COLUMNS} FROM Users WHERE Email = %s", [email])


def email_exists(email):
    return scalar("SELECT COUNT(*) FROM Users WHERE Email = %s", [email]) > 0


def create_user(email, full_name, phone, password_hash):
    """Insert a user and return the new UserId."""
    return scalar(
        """
        INSERT INTO Users (FullName, Email, PhoneNumber, PasswordHash,
                           IsActive, IsEmailVerified, is_admin,
                           CreatedAt, UpdatedAt)
        OUTPUT INSERTED.UserId
        VALUES (%s, %s, %s, %s, 1, 0, 0, SYSDATETIMEOFFSET(), SYSDATETIMEOFFSET())
        """,
        [full_name, email, phone or None, password_hash],
    )


def set_password_hash(user_id, password_hash):
    execute(
        "UPDATE Users SET PasswordHash = %s, UpdatedAt = SYSDATETIMEOFFSET() WHERE UserId = %s",
        [password_hash, user_id],
    )


def touch_last_login(user_id):
    execute("UPDATE Users SET LastLoginAt = SYSDATETIMEOFFSET() WHERE UserId = %s", [user_id])


# ---------------------------------------------------------------- cart
# A cart belongs either to a user (user_id) or to an anonymous visitor
# (session_id holds a random token kept in that visitor's session).

def find_cart_id(user_id=None, token=None):
    if user_id:
        return scalar("SELECT TOP (1) id FROM store_cart WHERE user_id = %s", [user_id])
    if token:
        return scalar("SELECT TOP (1) id FROM store_cart WHERE session_id = %s", [token])
    return None


def get_or_create_cart_id(user_id=None, token=None):
    with transaction.atomic():
        cart_id = find_cart_id(user_id, token)
        if cart_id:
            return cart_id
        return scalar(
            "INSERT INTO store_cart (user_id, session_id, created_at) "
            "OUTPUT INSERTED.id VALUES (%s, %s, SYSDATETIMEOFFSET())",
            [user_id, None if user_id else token],
        )


def cart_items(cart_id):
    """Cart lines, each with a nested 'product' dict for the templates."""
    rows = query(
        """
        SELECT ci.id, ci.quantity,
               p.id AS product_id, p.name, p.image, p.price, p.old_price,
               c.name AS category_name
        FROM store_cartitem ci
        JOIN store_product p ON p.id = ci.product_id
        LEFT JOIN store_category c ON c.id = p.category_id
        WHERE ci.cart_id = %s
        ORDER BY ci.added_at
        """,
        [cart_id],
    )
    items = []
    for r in rows:
        items.append({
            'id': r['id'],
            'quantity': r['quantity'],
            'total_price': r['quantity'] * r['price'],
            'product': {
                'id': r['product_id'],
                'name': r['name'],
                'image': r['image'],
                'image_url': media_url(r['image']),
                'price': r['price'],
                'old_price': r['old_price'],
                'category': {'name': r['category_name'] or ''},
            },
        })
    return items


def cart_item_count(cart_id):
    if not cart_id:
        return 0
    return scalar(
        "SELECT ISNULL(SUM(quantity), 0) FROM store_cartitem WHERE cart_id = %s",
        [cart_id],
    )


def add_cart_item(cart_id, product_id, quantity):
    with transaction.atomic():
        updated = execute(
            "UPDATE store_cartitem SET quantity = quantity + %s "
            "WHERE cart_id = %s AND product_id = %s",
            [quantity, cart_id, product_id],
        )
        if not updated:
            execute(
                "INSERT INTO store_cartitem (cart_id, product_id, quantity, added_at) "
                "VALUES (%s, %s, %s, SYSDATETIMEOFFSET())",
                [cart_id, product_id, quantity],
            )


def change_cart_item_quantity(cart_id, item_id, delta):
    """Add delta to a line's quantity, never going below 1."""
    return execute(
        "UPDATE store_cartitem SET quantity = quantity + %s "
        "WHERE id = %s AND cart_id = %s AND quantity + %s >= 1",
        [delta, item_id, cart_id, delta],
    )


def remove_cart_item(cart_id, item_id):
    return execute(
        "DELETE FROM store_cartitem WHERE id = %s AND cart_id = %s",
        [item_id, cart_id],
    )


# ================================================================ admin panel

def _slugify_unique(table, text, exclude_id=None):
    """A slug for `text` that is unique in `table` (slug columns are 50 chars)."""
    from django.utils.text import slugify
    assert table in ('store_product', 'store_category', 'store_animal')
    base = (slugify(text) or 'item')[:42].strip('-') or 'item'
    slug, n = base, 1
    while scalar(
        f"SELECT COUNT(*) FROM {table} WHERE slug = %s AND id <> %s",
        [slug, exclude_id or 0],
    ):
        n += 1
        slug = f"{base}-{n}"
    return slug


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
    return [_with_image_url(r) for r in rows], total


def get_product(product_id):
    return _with_image_url(query_one(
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
        [d['category_id'], d['name'], _slugify_unique('store_product', d['name']),
         d.get('image') or '', d['description'], d['price'], d['old_price'],
         d['is_featured'], d['is_bestseller'], d['is_available']],
    )


def update_product(product_id, d):
    """Update a product. The image changes only when d['image'] is given."""
    sets = ["category_id = %s", "name = %s", "slug = %s", "description = %s",
            "price = %s", "old_price = %s", "is_featured = %s",
            "is_bestseller = %s", "is_available = %s"]
    params = [d['category_id'], d['name'],
              _slugify_unique('store_product', d['name'], exclude_id=product_id),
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
    return [_with_image_url(r) for r in query("""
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
    return _with_image_url(query_one(
        "SELECT id, name, slug, image FROM store_category WHERE id = %s", [category_id]
    ))


def create_category(name, image=''):
    return scalar(
        "INSERT INTO store_category (name, slug, image) OUTPUT INSERTED.id VALUES (%s, %s, %s)",
        [name, _slugify_unique('store_category', name), image or None],
    )


def update_category(category_id, name, image=None):
    sets, params = ["name = %s", "slug = %s"], [
        name, _slugify_unique('store_category', name, exclude_id=category_id)]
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


# ================================================================ animals & catalog

ANIMAL_COLUMNS = "a.id, a.name, a.slug, a.image, a.sort_order"


def all_animals():
    """Animals for the home page and menu, with their visible product counts."""
    return [_with_image_url(r) for r in query(f"""
        SELECT {ANIMAL_COLUMNS},
               (SELECT COUNT(*) FROM store_product_animal pa
                  JOIN store_product p ON p.id = pa.product_id
                 WHERE pa.animal_id = a.id AND p.is_available = 1) AS product_count
        FROM store_animal a
        ORDER BY a.sort_order, a.name
    """)]


def get_animal_by_slug(slug):
    return _with_image_url(query_one(
        f"SELECT {ANIMAL_COLUMNS} FROM store_animal a WHERE a.slug = %s", [slug]
    ))


def get_category_by_slug(slug):
    return _with_image_url(query_one(
        "SELECT id, name, slug, image FROM store_category WHERE slug = %s", [slug]
    ))


def nav_categories(limit=6):
    """Product categories with the most visible products, for the header menu."""
    return query(f"""
        SELECT TOP ({int(limit)}) c.id, c.name, c.slug, COUNT(p.id) AS product_count
        FROM store_category c
        JOIN store_product p ON p.category_id = c.id AND p.is_available = 1
        GROUP BY c.id, c.name, c.slug
        ORDER BY COUNT(p.id) DESC, c.name
    """)


def categories_for_animal(animal_id):
    """Product categories that have visible products for this animal."""
    return [_with_image_url(r) for r in query("""
        SELECT c.id, c.name, c.slug, c.image, COUNT(p.id) AS product_count
        FROM store_category c
        JOIN store_product p ON p.category_id = c.id AND p.is_available = 1
        JOIN store_product_animal pa ON pa.product_id = p.id AND pa.animal_id = %s
        GROUP BY c.id, c.name, c.slug, c.image
        ORDER BY c.name
    """, [animal_id])]


def animals_for_category(category_id):
    """Animals that have visible products in this product category."""
    return [_with_image_url(r) for r in query(f"""
        SELECT {ANIMAL_COLUMNS}, COUNT(p.id) AS product_count
        FROM store_animal a
        JOIN store_product_animal pa ON pa.animal_id = a.id
        JOIN store_product p ON p.id = pa.product_id AND p.is_available = 1 AND p.category_id = %s
        GROUP BY a.id, a.name, a.slug, a.image, a.sort_order
        ORDER BY a.sort_order, a.name
    """, [category_id])]


CATALOG_SORTS = {
    'popular': 'p.is_bestseller DESC, p.is_featured DESC, p.id DESC',
    'new': 'p.created_at DESC, p.id DESC',
    'price_asc': 'p.price ASC, p.id',
    'price_desc': 'p.price DESC, p.id',
}


def catalog_products(animal_id=None, category_id=None, sort='popular', page=1, per_page=24):
    """Visible products filtered by animal and/or category, plus the total count."""
    where, params = ["p.is_available = 1"], []
    if animal_id:
        where.append("EXISTS (SELECT 1 FROM store_product_animal pa "
                     "WHERE pa.product_id = p.id AND pa.animal_id = %s)")
        params.append(animal_id)
    if category_id:
        where.append("p.category_id = %s")
        params.append(category_id)
    where_sql = ' AND '.join(where)
    order = CATALOG_SORTS.get(sort, CATALOG_SORTS['popular'])  # whitelist only
    total = scalar(f"SELECT COUNT(*) FROM store_product p WHERE {where_sql}", params)
    rows = query(
        f"""
        SELECT {PRODUCT_COLUMNS}, c.name AS category_name
        FROM store_product p
        LEFT JOIN store_category c ON c.id = p.category_id
        WHERE {where_sql}
        ORDER BY {order}
        OFFSET %s ROWS FETCH NEXT %s ROWS ONLY
        """,
        params + [(page - 1) * per_page, per_page],
    )
    return [_with_image_url(r) for r in rows], total


# ---------------------------------------------------------------- animals (admin panel)

def panel_animals():
    return [_with_image_url(r) for r in query(f"""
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
    return _with_image_url(query_one(
        f"SELECT {ANIMAL_COLUMNS} FROM store_animal a WHERE a.id = %s", [animal_id]
    ))


def animal_product_count(animal_id):
    return scalar("SELECT COUNT(*) FROM store_product_animal WHERE animal_id = %s", [animal_id])


def create_animal(name, sort_order=0, image=''):
    return scalar(
        "INSERT INTO store_animal (name, slug, image, sort_order) OUTPUT INSERTED.id "
        "VALUES (%s, %s, %s, %s)",
        [name, _slugify_unique('store_animal', name), image or None, sort_order],
    )


def update_animal(animal_id, name, sort_order=0, image=None):
    sets = ["name = %s", "slug = %s", "sort_order = %s"]
    params = [name, _slugify_unique('store_animal', name, exclude_id=animal_id), sort_order]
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


def set_product_animals(product_id, animal_ids):
    """Replace a product's animal tags with exactly `animal_ids`."""
    with transaction.atomic():
        execute("DELETE FROM store_product_animal WHERE product_id = %s", [product_id])
        for animal_id in dict.fromkeys(animal_ids):  # unique, order kept
            execute(
                "INSERT INTO store_product_animal (product_id, animal_id) VALUES (%s, %s)",
                [product_id, animal_id],
            )
