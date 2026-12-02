# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project

Swastik Pharma: a Django e-commerce store for veterinary / animal-care products. One Django project (`vetcare_project/`) split into apps:
- `store/` is the storefront plus shared code (login, sessions, logging, PWA, base SQL helpers).
- `adminpanel/` is the admin panel at `/manage/`. It may import from `store`, but `store` never imports from it. Windows dev environment, Python 3.13, Django 6, SQL Server Express backend.

## Commands

All commands run from the repo root using the existing virtualenv (`venv/`):

```powershell
.\venv\Scripts\Activate.ps1
python manage.py runserver            # http://127.0.0.1:8000 (no /admin/)
python manage.py test store adminpanel   # all tests (SimpleTestCase, no test DB)
python manage.py test store.tests.SomeTestCase.test_method   # single test
pip install -r requirements.txt
```

There is no linter or build step. Static CSS is served from `static/`, and `base.html` cache-busts it with `styles.css?v=N`. Bump N when CSS changes are not showing up.

### Root-level helper scripts
These are standalone scripts that call `django.setup()` themselves. Run them with `python <script>.py`:
- `import_csv.py`: imports products from `large_animals_products.csv`. It splits `product_type` with `store/catalog_rules.split_product_type` into animal tags (`Large Animals` = Cattle & Dairy + Horse, `Birds` = Poultry / Birds; rows with no animal tag also get Cattle + Horse) and one product category (the first non-animal part, created if missing). It skips names that already exist and copies the first image from `images/` into `media/products/`. Paths are hardcoded to `d:\Swastik Pharma\...`.
- `seed_data.py`: seeds 6 animals, 3 product categories and 4 demo products into an empty DB. Does nothing if animals or categories exist.
- `update_category_images.py`: gives animals with no image a `media/categories/*.png` by keyword match on the name.
- `database/2026-11-29_split_animals.py`: one-time change that split animals out of `store_category` (dry run by default, `--apply` to write; refuses to run twice).
- `check_tables.py`: lists the SQL Server tables.
- `drop_table.py`: **drops the `Users` table**. Destructive, never run it casually.

## Database

- **Database-first, no ORM: there are no Django models and no migrations.** Never add `models.py`, run `makemigrations`/`migrate`, or reintroduce `django.contrib.auth/admin/sessions/contenttypes`. Tables are defined in `database/schema.sql` (guarded `IF OBJECT_ID ... IS NULL` CREATEs, run in SSMS), and schema changes go there and into the DB by hand.
- All SQL lives in `store/db.py` (helpers `query`, `query_one`, `scalar`, `execute`, `slugify_unique`, `with_image_url`, plus one function per operation). Admin-only queries live in `adminpanel/db.py`, which imports those helpers. Shared catalog writes used by the scripts (`create_category`, `set_product_animals`) stay in `store/db.py`, and `adminpanel.db` re-exports them. Always pass values as `%s` parameters. Rows come back as dicts. Use `OUTPUT INSERTED.<id>` for new ids and `SYSDATETIMEOFFSET()` for timestamps (columns are `datetimeoffset`).
- Tables: `Users`, `store_animal`, `store_category`, `store_product`, `store_product_animal`, `store_cart`, `store_cartitem`, `store_address`, `django_session`. The old Django auth/admin tables were dropped.
- **Catalog model**: `store_animal` (home page tiles, `sort_order`), `store_category` = **product categories only** (Pain Management, Liver Care, ...), and `store_product.category_id` is **nullable** (one category or none). `store_product_animal` links a product to **several** animals. Deleting a product or category must also delete its `store_product_animal` rows (FK); `db.delete_product`/`delete_category` already do.
- Engine `mssql` (mssql-django + pyodbc), DB `SwastikPharma` on `.\SQLEXPRESS`, requires **ODBC Driver 17 for SQL Server**. Connection errors usually mean the `MSSQL$SQLEXPRESS` service is not running.
- `db.sqlite3` exists in the repo but is **not used**.
- Secrets live in a git-ignored `.env` at the repo root (`DJANGO_SECRET_KEY`, `DB_PASSWORD`, `DJANGO_DEBUG`; see `.env.example`). `settings.py` loads it with a small built-in loader (no python-dotenv), and real environment variables take precedence. `DEBUG` defaults to False when `DJANGO_DEBUG` is unset, and media files are only served when DEBUG is on. Never hardcode secrets back into `settings.py`.
- `media/` is intentionally tracked in git because the site's category and product images live there.

## Architecture

- **Login** is hand-rolled in `store/auth.py` on the PascalCase `Users` table (`UserId`, `FullName`, `Email`, `PhoneNumber`, `PasswordHash`, `IsActive`, `LastLoginAt`). `CurrentUserMiddleware` sets `request.user` (a `CurrentUser` with those PascalCase attributes, or `AnonymousUser`), `user_context` exposes `{{ user }}`, and `store.auth.login_required` protects views. The session stores `UserId` plus an HMAC of the password hash, so changing a password logs out other sessions.
- **Admin panel**: the `adminpanel` app, mounted at `/manage/` in `vetcare_project/urls.py` before `store.urls`.
  - Files: `views.py`, `forms.py`, `db.py`, templates in `adminpanel/templates/adminpanel/`, styles in `adminpanel/static/adminpanel/panel.css`. It's separate from the storefront `base.html`.
  - URLs are namespaced: `{% url 'adminpanel:products' %}`, `redirect('adminpanel:categories')`. Every view uses `store.auth.admin_required`: logged-out visitors are redirected to login, and non-admins get a 404. Access comes from `Users.is_admin = 1` (`request.user.is_admin`), and the profile page shows an "Admin panel" button only to admins. Pages: dashboard, products (search; filter by animal/category including 'none'; CRUD with animal checkboxes; show/hide), animals (CRUD; delete only untags products), product categories (CRUD; delete goes through a confirm page that moves its products, leaves them without a category, or deletes them), users (toggle admin/active; admins can't change themselves). Uploads go through `validate_image` (Pillow, 5 MB, JPG/PNG/WEBP/GIF) and are saved as `media/<folder>/<uuid>.<ext>`. Old image files are not deleted on replace.
- **Account pages** live at `/profile/...`: `views.profile*` and `address_*`, templates in `store/templates/account/`.
  - Every page extends `account/base.html`, which has the side menu (tabs on phones), messages and a logout form. The storefront `base.html` doesn't render messages.
  - Pages: the overview (real data only, no demo content), My details (name and phone; email is read-only), Change password, and saved Addresses.
  - **Every `store_address` query in `db.py` is scoped by `user_id`**, so another user's id returns 404. Keep it that way.
  - Exactly one address is the default. The first address becomes the default, and deleting the default hands it to the newest remaining one. A user can save up to `db.MAX_ADDRESSES` (10).
  - Changing the password calls `auth.login()` again: this browser stays logged in and other sessions die.
  - Phones go through `forms.clean_indian_phone`, which stores 10 digits. Account forms use `AccessibleErrorsMixin` with `account/_field.html`.
- **Password reset** (`store/password_reset.py`, `/forgot-password/` -> emailed `/reset-password/<token>/`): no table. The token is a `django.core.signing` payload of `UserId` plus an HMAC of the current `PasswordHash`, valid for 1 hour and single-use (it dies when the hash changes). Links are built from `settings.SITE_URL`, never from the request Host (`ALLOWED_HOSTS` is `*`). Email goes through SMTP when `EMAIL_HOST` is set in `.env`, otherwise it prints to the runserver console. `login.html`, `forgot_password.html` and `reset_password.html` extend `auth_base.html` (`signup.html` is still standalone).
- **Logging**: `LOGGING` in settings writes one file per day to `logs/YYYY-MM-DD.log` (git-ignored, kept 30 days) through `store/logging_handlers.DailyFileHandler`, which never renames files, so it is safe on Windows with the autoreloader. The `store.*` loggers (INFO) record signups, logins, failed logins, password reset steps. The `adminpanel.*` loggers record admin actions (`adminpanel.views.audit`). `django.request` (404s/500s) and `django.server` (one line per request) also go to the file. Never log passwords, reset tokens or links. Check today's log first when debugging.
- **Sessions** use `store/session_backend.py` (`SESSION_ENGINE`), a raw-SQL backend on the existing `django_session` table.
- **Passwords** are hashed with Django's hasher functions (`make_password`/`check_password`, Argon2 first in `PASSWORD_HASHERS`), so `argon2-cffi` is required. Signup runs `AUTH_PASSWORD_VALIDATORS`. Forms in `store/forms.py` are plain `forms.Form`s whose field names (`Email`, `FullName`, `PhoneNumber`, `password1`, `password2`; login `username`, `password`) the templates rely on.
- **Cart** (`store_cart` / `store_cartitem`): `views.current_cart_id` keys the cart on `user_id` when logged in, otherwise on a random token kept in the session under `cart_token` (stored in `store_cart.session_id`). Anonymous carts are **not merged** into the user cart on login. Cart item dicts nest `product` (with `image_url` and `category.name`) for the templates.
- **Cart count badge**: the `store.context_processors.cart_context` context processor puts `cart_item_count` into every template. `add_to_cart` uses **HTMX** (loaded from CDN in `base.html`): when the `HX-Request` header is present it returns only the `<span id="cart-count">` fragment instead of redirecting. Keep that id/markup in sync with `base.html`.
- **Storefront catalog**: the home page shows animal tiles (`db.all_animals`) linking to `/animal/<slug>/` (`views.animal`). That page shows product category tiles for that animal (`db.categories_for_animal`) and a product grid (`db.catalog_products`, 24 per page, `?category=<slug>`, `?sort=` from the `db.CATALOG_SORTS` whitelist). `/category/<slug>/` (`views.category_detail`) is one category across animals. Both render `catalog.html`. The old `/category/` redirects home. `store.context_processors.nav_context` feeds the header menu and the home "Top Product Categories" block (`nav_animals`, `nav_categories`).
- **Home page** product sections come from `store_product` flags: `is_featured`, `is_bestseller`, deals = `old_price > price`, new arrivals = newest by `created_at`. All filtered on `is_available`.
- **Templates** live in `store/templates/` and all extend `base.html` (`{% block content %}`). Styling is a single `static/css/styles.css` with CSS variables (`--text-dark`, `--border-color`, …) plus Font Awesome from CDN. Templates also contain a lot of inline styles.
- **PWA** (installable app): `store/pwa.py` serves `/manifest.webmanifest`, `/sw.js` (template `store/templates/pwa/sw.js`, must stay at the site root so its scope is `/`) and `/offline/` (`offline.html`, standalone with inline CSS). These views use `render_to_string` without the request, so no context processor or database query runs. `store/templates/pwa/head.html` (manifest link, theme colour, icons, `static/js/pwa.js`) is included in `base.html`, `auth_base.html` and `signup.html`, not in the admin panel. `pwa.js` registers the worker and shows the header `#install-app` button only after `beforeinstallprompt`. The worker **never caches pages**: navigations go to the network and fall back to `/offline/`. Only `/static/`, `/media/` and the CDN hosts are cached (stale-while-revalidate). Bump `CACHE` in `sw.js` when precached files change. Icons in `static/icons/` were generated from `static/images/logo.png`. Service workers need HTTPS except on localhost.
- **Media**: `image` columns hold paths under `media/` (e.g. `products/x.jpg`). `db.py` adds `image_url` (`MEDIA_URL` + path), and templates use `{{ product.image_url }}`. Media is served by Django only when `DEBUG=True`.

## Current gaps (as of 2026-11)
- `views.product` renders `product.html`, which does not exist, so `/product/` errors.
- `wishlist.html` is static. There is no wishlist table.
- No checkout/orders.
- The admin panel has no orders, reports or activity log yet.
