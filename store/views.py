import logging
import secrets

from django.contrib import messages
from django.contrib.auth.hashers import make_password
from django.http import Http404, HttpResponse
from django.shortcuts import redirect, render
from django.views.decorators.http import require_POST

from . import auth, db, password_reset
from .auth import login_required
from .forms import (
    AddressForm, ChangePasswordForm, ForgotPasswordForm, ProfileDetailsForm,
    SetNewPasswordForm, UserLoginForm, UserRegistrationForm,
)

logger = logging.getLogger(__name__)


def client_ip(request):
    return request.META.get('REMOTE_ADDR', '?')

CART_TOKEN_KEY = 'cart_token'
MAX_QTY_PER_ADD = 99   # matches the max on the product card's quantity box


# ================================================================ account / profile
# Templates live in store/templates/account/. Every address query is scoped to
# request.user.UserId in store/db.py, so a foreign id simply returns 404.

def _account(request, template, section, **context):
    context.update(section=section, profile=db.get_user_profile(request.user.UserId))
    return render(request, f'account/{template}', context)


@login_required
def profile(request):
    user_id = request.user.UserId
    return _account(request, 'overview.html', 'overview',
                    default_address=db.default_address(user_id),
                    address_count=db.address_count(user_id))


@login_required
def profile_details(request):
    user = request.user
    form = ProfileDetailsForm(request.POST or None,
                              initial={'FullName': user.FullName, 'PhoneNumber': user.PhoneNumber or ''})
    if request.method == 'POST' and form.is_valid():
        db.update_user_details(user.UserId, form.cleaned_data['FullName'], form.cleaned_data['PhoneNumber'])
        request.user = auth.CurrentUser(db.get_user_by_id(user.UserId))
        logger.info('Profile details updated for %s (UserId %s)', user.Email, user.UserId)
        messages.success(request, 'Your details are saved.')
        return redirect('profile')
    return _account(request, 'details.html', 'details', form=form)


@login_required
def profile_password(request):
    row = db.get_user_by_id(request.user.UserId)
    form = ChangePasswordForm(request.POST or None, user_row=row)
    if request.method == 'POST' and form.is_valid():
        db.set_password_hash(row['UserId'], make_password(form.cleaned_data['password1']))
        # Log in again so this browser gets the new password fingerprint:
        # it stays signed in while every other device is signed out.
        auth.login(request, db.get_user_by_id(row['UserId']))
        logger.info('Password changed for %s (UserId %s) from %s', row['Email'], row['UserId'], client_ip(request))
        messages.success(request, 'Your password is changed. Other devices have been logged out.')
        return redirect('profile')
    if request.method == 'POST' and 'old_password' in form.errors:
        logger.warning('Change password: wrong current password for %s from %s', row['Email'], client_ip(request))
    return _account(request, 'password.html', 'password', form=form)


@login_required
def profile_addresses(request):
    return _account(request, 'addresses.html', 'addresses',
                    addresses=db.user_addresses(request.user.UserId),
                    max_addresses=db.MAX_ADDRESSES)


@login_required
def address_create(request):
    user_id = request.user.UserId
    if db.address_count(user_id) >= db.MAX_ADDRESSES:
        messages.error(request, f'You can save up to {db.MAX_ADDRESSES} addresses. Delete one to add another.')
        return redirect('profile_addresses')
    form = AddressForm(request.POST or None,
                       initial={'full_name': request.user.FullName, 'phone': request.user.PhoneNumber or ''})
    if request.method == 'POST' and form.is_valid():
        address_id = db.create_address(user_id, form.cleaned_data)
        logger.info('Address %s added by UserId %s', address_id, user_id)
        messages.success(request, 'Address added.')
        return redirect('profile_addresses')
    return _account(request, 'address_form.html', 'addresses', form=form, address=None)


@login_required
def address_edit(request, address_id):
    user_id = request.user.UserId
    address = db.get_address(user_id, address_id)
    if address is None:
        raise Http404
    initial = {k: address[k] or '' for k in ('label', 'full_name', 'phone', 'line1', 'line2',
                                               'city', 'state', 'pincode')}
    initial['is_default'] = address['is_default']
    form = AddressForm(request.POST or None, initial=initial)
    if request.method == 'POST' and form.is_valid():
        db.update_address(user_id, address_id, form.cleaned_data)
        logger.info('Address %s edited by UserId %s', address_id, user_id)
        messages.success(request, 'Address saved.')
        return redirect('profile_addresses')
    return _account(request, 'address_form.html', 'addresses', form=form, address=address)


@login_required
@require_POST
def address_delete(request, address_id):
    user_id = request.user.UserId
    if not db.delete_address(user_id, address_id):
        raise Http404
    logger.info('Address %s deleted by UserId %s', address_id, user_id)
    messages.success(request, 'Address deleted.')
    return redirect('profile_addresses')


@login_required
@require_POST
def address_default(request, address_id):
    user_id = request.user.UserId
    if not db.set_default_address(user_id, address_id):
        raise Http404
    logger.info('Address %s set as default by UserId %s', address_id, user_id)
    messages.success(request, 'Default address updated.')
    return redirect('profile_addresses')


def category(request):
    """Old static page; the catalog now starts from an animal on the home page."""
    return redirect('home')


CATALOG_PER_PAGE = 24


def _page_numbers(page, pages):
    """Compact page list like [1, None, 4, 5, 6, None, 12] (None = dots)."""
    shown = sorted({1, pages, page - 1, page, page + 1} & set(range(1, pages + 1)))
    out, prev = [], 0
    for n in shown:
        if n - prev > 1:
            out.append(None)
        out.append(n)
        prev = n
    return out


def _render_catalog(request, animal=None, category=None, tiles=(), tile_kind='category'):
    sort = request.GET.get('sort', 'popular')
    if sort not in db.CATALOG_SORTS:
        sort = 'popular'
    try:
        page = max(1, int(request.GET.get('page', 1)))
    except ValueError:
        page = 1
    products, total = db.catalog_products(
        animal_id=animal['id'] if animal else None,
        category_id=category['id'] if category else None,
        sort=sort, page=page, per_page=CATALOG_PER_PAGE,
    )
    pages = max(1, -(-total // CATALOG_PER_PAGE))
    return render(request, 'catalog.html', {
        'animal': animal,
        'category': category,
        'tiles': tiles,
        'tile_kind': tile_kind,
        'products': products,
        'total': total,
        'sort': sort,
        'sorts': [('popular', 'Popularity'), ('new', 'New arrivals'),
                  ('price_asc', 'Price: Low to High'), ('price_desc', 'Price: High to Low')],
        'page': page,
        'pages': pages,
        'page_numbers': _page_numbers(page, pages),
        'first_shown': (page - 1) * CATALOG_PER_PAGE + 1 if total else 0,
        'last_shown': min(page * CATALOG_PER_PAGE, total),
    })


def animal(request, slug):
    """Animal page: its product categories as tiles, then its products.
    ?category=<slug> narrows the products to one product category."""
    animal_row = db.get_animal_by_slug(slug)
    if animal_row is None:
        raise Http404('Animal not found')
    tiles = db.categories_for_animal(animal_row['id'])
    selected = None
    cat_slug = request.GET.get('category')
    if cat_slug:
        selected = next((t for t in tiles if t['slug'] == cat_slug), None)
        if selected is None:
            raise Http404('Category not found for this animal')
    # Count for the sidebar's "All products" entry (includes products without a category).
    animal_row['product_count'] = db.catalog_products(animal_id=animal_row['id'], per_page=1)[1]
    return _render_catalog(request, animal=animal_row, category=selected, tiles=tiles)


def category_detail(request, slug):
    """One product category across all animals; tiles narrow it to an animal."""
    category_row = db.get_category_by_slug(slug)
    if category_row is None:
        raise Http404('Category not found')
    tiles = db.animals_for_category(category_row['id'])
    return _render_catalog(request, category=category_row, tiles=tiles, tile_kind='animal')


def product(request):
    return render(request, 'product.html')


def wishlist(request):
    return render(request, 'wishlist.html')


# ---------------------------------------------------------------- cart

def current_cart_id(request, create=False):
    """The visitor's cart id: by user when logged in, else by a session token."""
    if request.user.is_authenticated:
        user_id = request.user.UserId
        if create:
            return db.get_or_create_cart_id(user_id=user_id)
        return db.find_cart_id(user_id=user_id)

    token = request.session.get(CART_TOKEN_KEY)
    if not token:
        if not create:
            return None
        token = request.session[CART_TOKEN_KEY] = secrets.token_urlsafe(32)
    if create:
        return db.get_or_create_cart_id(token=token)
    return db.find_cart_id(token=token)


def cart(request):
    cart_id = current_cart_id(request)
    items = db.cart_items(cart_id) if cart_id else []
    context = {
        'items': items,
        'total_amount': sum(item['total_price'] for item in items),
    }
    return render(request, 'cart.html', context)


def add_to_cart(request, product_id):
    if request.method != 'POST':
        return redirect('home')

    if db.get_available_product(product_id) is None:
        raise Http404('Product not found')

    try:
        quantity = min(MAX_QTY_PER_ADD, max(1, int(request.POST.get('quantity', 1))))
    except ValueError:
        quantity = 1

    cart_id = current_cart_id(request, create=True)
    db.add_cart_item(cart_id, product_id, quantity)

    # HTMX only needs the updated badge.
    if request.headers.get('HX-Request'):
        count = db.cart_item_count(cart_id)
        return HttpResponse(f'<span id="cart-count" class="cart-count">{count}</span>')
    return redirect('cart')


def remove_from_cart(request, item_id):
    if request.method == 'POST':
        cart_id = current_cart_id(request)
        if not cart_id or not db.remove_cart_item(cart_id, item_id):
            raise Http404('Cart item not found')
    return redirect('cart')


def update_cart(request, item_id):
    if request.method == 'POST':
        cart_id = current_cart_id(request)
        if not cart_id:
            raise Http404('Cart item not found')
        action = request.POST.get('action')
        if action == 'plus':
            db.change_cart_item_quantity(cart_id, item_id, 1)
        elif action == 'minus':
            db.change_cart_item_quantity(cart_id, item_id, -1)
    return redirect('cart')


# ---------------------------------------------------------------- home

def home(request):
    context = {
        'animals': db.all_animals(),
        'featured_products': db.featured_products(),
        'new_arrivals': db.new_arrivals(8),
        'best_sellers': db.best_sellers(8),
        'deals': db.deals(8),
    }
    return render(request, 'index.html', context)


# ---------------------------------------------------------------- accounts

def signup(request):
    if request.user.is_authenticated:
        return redirect('home')
    if request.method == 'POST':
        form = UserRegistrationForm(request.POST)
        if form.is_valid():
            data = form.cleaned_data
            user_id = db.create_user(
                email=data['Email'],
                full_name=data['FullName'],
                phone=data['PhoneNumber'],
                password_hash=make_password(data['password1']),
            )
            auth.login(request, db.get_user_by_id(user_id))
            logger.info('Signup: new account %s (UserId %s) from %s', data['Email'], user_id, client_ip(request))
            messages.success(request, f"Welcome, {data['FullName']}! Your account has been created.")
            return redirect('home')
    else:
        form = UserRegistrationForm()
    return render(request, 'signup.html', {'form': form})


def login_user(request):
    if request.user.is_authenticated:
        return redirect('home')
    if request.method == 'POST':
        form = UserLoginForm(data=request.POST)
        if form.is_valid():
            row = auth.authenticate(form.cleaned_data['username'], form.cleaned_data['password'])
            if row is not None:
                auth.login(request, row)
                logger.info('Login OK: %s (UserId %s) from %s', row['Email'], row['UserId'], client_ip(request))
                messages.info(request, f"You are now logged in as {row['FullName']}.")
                return redirect('home')
        logger.warning('Login FAILED for %r from %s', request.POST.get('username', '')[:255], client_ip(request))
        messages.error(request, "Invalid email or password.")
    else:
        form = UserLoginForm()
    return render(request, 'login.html', {'form': form})


def logout_user(request):
    # POST only (the header's Logout button is a form with a CSRF token), so
    # another site can't log people out by linking or embedding /logout/.
    if request.method != 'POST':
        return redirect('home')
    if request.user.is_authenticated:
        logger.info('Logout: %s (UserId %s)', request.user.Email, request.user.UserId)
    auth.logout(request)
    messages.info(request, "You have successfully logged out.")
    return redirect('home')


# ---------------------------------------------------------------- password reset

def forgot_password(request):
    form = ForgotPasswordForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        email = form.cleaned_data['email']
        row = db.get_user_by_email(email)
        if row is None:
            logger.info('Password reset requested for %s from %s: no account with this email, nothing sent',
                        email, client_ip(request))
        elif not row['IsActive']:
            logger.info('Password reset requested for %s from %s: account is deactivated, nothing sent',
                        email, client_ip(request))
        else:
            try:
                password_reset.send_reset_email(row)
            except Exception:
                logger.exception('Password reset email FAILED for %s (UserId %s)', row['Email'], row['UserId'])
        # Same answer whether or not the account exists, so this page can't
        # be used to find out who has an account.
        messages.info(
            request,
            "If an account exists for that email, we've sent a link to reset your password. "
            f"It expires in {password_reset.RESET_LINK_MAX_AGE // 60} minutes.",
        )
        return redirect('login')
    return render(request, 'forgot_password.html', {'form': form})


def reset_password(request, token):
    row = password_reset.user_for_token(token)
    if row is None:
        logger.warning('Password reset link invalid, expired or already used (from %s)', client_ip(request))
        return render(request, 'reset_password.html', {'invalid': True})
    form = SetNewPasswordForm(request.POST or None, user_row=row)
    if request.method == 'POST' and form.is_valid():
        db.set_password_hash(row['UserId'], make_password(form.cleaned_data['password1']))
        logger.info('Password reset completed for %s (UserId %s) from %s', row['Email'], row['UserId'], client_ip(request))
        auth.logout(request)
        messages.success(request, 'Your password has been changed. Please log in with your new password.')
        return redirect('login')
    return render(request, 'reset_password.html', {'form': form})
