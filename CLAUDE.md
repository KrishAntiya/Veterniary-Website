# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project

Swastik Pharma: a Django e-commerce store for veterinary / animal-care products. One Django project (`vetcare_project/`) with one app (`store/`). Windows dev environment, Python 3.13, Django 6, SQL Server Express backend.

## Commands

All commands run from the repo root using the existing virtualenv (`venv/`):

```powershell
.\venv\Scripts\Activate.ps1
python manage.py runserver            # http://127.0.0.1:8000, admin at /admin/
python manage.py makemigrations store
python manage.py migrate
python manage.py test store           # tests: store/tests.py (currently empty)
python manage.py test store.tests.SomeTestCase.test_method   # single test
pip install -r requirements.txt
```

There is no linter or build step. Static CSS is served from `static/`, and `base.html` cache-busts it with `styles.css?v=N`. Bump N when CSS changes are not showing up.

### Root-level helper scripts
These are standalone scripts that call `django.setup()` themselves. Run them with `python <script>.py`:
- `import_csv.py`: imports products from `large_animals_products.csv`. It creates a Category from the first comma-separated `product_type`, skips products whose name already exists, and copies the first image from `images/` into `media/products/`. Paths are hardcoded to `d:\Swastik Pharma\...`.
- `seed_data.py`: seeds 4 demo categories and products. Does nothing if any Category already exists.
- `update_category_images.py`: assigns `media/categories/*.png` to categories by keyword match on the name.
- `make_superuser.py`: promotes a hardcoded email to staff/superuser.
- `check_migrations.py` / `check_tables.py`: inspect the SQL Server DB directly.
- `drop_table.py`: **drops the `Users` table**. Destructive, never run it casually.

## Database

- Engine `mssql` (mssql-django + pyodbc), DB `SwastikPharma` on `.\SQLEXPRESS`, requires **ODBC Driver 17 for SQL Server**. Connection errors usually mean the `MSSQL$SQLEXPRESS` service is not running.
- `db.sqlite3` exists in the repo but is **not used**.
- Secrets live in a git-ignored `.env` at the repo root (`DJANGO_SECRET_KEY`, `DB_PASSWORD`, `DJANGO_DEBUG`; see `.env.example`). `settings.py` loads it with a small built-in loader (no python-dotenv), and real environment variables take precedence. `DEBUG` defaults to False when `DJANGO_DEBUG` is unset, and media files are only served when DEBUG is on. Never hardcode secrets back into `settings.py`.
- `media/` is intentionally tracked in git because the site's category and product images live there.

## Architecture

- **Custom user model** `store.CustomUser` (`AUTH_USER_MODEL`) maps to a pre-existing SQL Server `Users` table using PascalCase fields with explicit `db_column`s (`UserId`, `FullName`, `Email`, `PhoneNumber`, `PasswordHash` for `password`, `LastLoginAt` for `last_login`). The login field is `Email`, and the manager signature is `create_user(Email, FullName, password)`. Use these PascalCase attribute names (e.g. `user.FullName`) in views and templates. Other models (`Category`, `Product`, `Cart`, `CartItem`) use normal snake_case and Django default table names.
- **Passwords** use Argon2 first (`PASSWORD_HASHERS`), so `argon2-cffi` is required.
- **Cart** works for both logged-in and anonymous users: `views.get_or_create_cart` keys the cart on `user` (OneToOne) when authenticated, or otherwise on `session_key` (creating a session if needed). Anonymous carts are **not merged** into the user cart on login.
- **Cart count badge**: the `store.context_processors.cart_context` context processor puts `cart_item_count` into every template. `add_to_cart` uses **HTMX** (loaded from CDN in `base.html`): when the `HX-Request` header is present it returns only the `<span id="cart-count">` fragment instead of redirecting. Keep that id/markup in sync with `base.html`.
- **Home page** sections come from `Product` flags: `is_featured`, `is_bestseller`, deals = `old_price > price`, new arrivals = newest by `created_at`. All filtered on `is_available`.
- **Templates** live in `store/templates/` and all extend `base.html` (`{% block content %}`). Styling is a single `static/css/styles.css` with CSS variables (`--text-dark`, `--border-color`, …) plus Font Awesome from CDN. Templates also contain a lot of inline styles.
- **Media**: product/category images are `ImageField`s under `media/` and are served by Django only when `DEBUG=True`.

## Current gaps (as of 2026-11)
- `views.product` renders `product.html`, which does not exist, so `/product/` errors.
- `category.html` and `wishlist.html` are static. There is no Wishlist model and the category view passes no context.
- No checkout/orders.
- Only `Category` and `Product` are registered in admin.
