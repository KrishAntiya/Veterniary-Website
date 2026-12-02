"""Custom admin panel at /manage/. Every view requires Users.is_admin = 1."""
import logging
import math

from urllib.parse import urlencode

from django.contrib import messages
from django.db import transaction
from django.http import Http404
from django.shortcuts import redirect, render
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from . import db
from store.auth import admin_required
from .forms import AnimalForm, CategoryForm, ProductForm, save_image

PER_PAGE = 25
logger = logging.getLogger(__name__)


def audit(request, action, *args):
    """Log an admin action with who did it."""
    logger.info('Admin %s: ' + action, request.user.Email, *args)


def _int(value, default=None):
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


@admin_required
def dashboard(request):
    return render(request, 'adminpanel/dashboard.html', {
        'section': 'dashboard',
        'stats': db.dashboard_stats(),
    })


# ---------------------------------------------------------------- products

@admin_required
def products(request):
    search = request.GET.get('q', '').strip()
    raw_cat, raw_animal = request.GET.get('category', ''), request.GET.get('animal', '')
    category_id = db.NO_CATEGORY if raw_cat == db.NO_CATEGORY else _int(raw_cat)
    animal_id = db.NO_ANIMAL if raw_animal == db.NO_ANIMAL else _int(raw_animal)
    page = max(1, _int(request.GET.get('page'), 1))
    rows, total = db.panel_products(search, category_id, page, PER_PAGE, animal_id=animal_id)
    pages = max(1, math.ceil(total / PER_PAGE))
    return render(request, 'adminpanel/products.html', {
        'section': 'products',
        'products': rows,
        'total': total,
        'page': page,
        'pages': pages,
        'q': search,
        'category_id': category_id,
        'animal_id': animal_id,
        'filter_query': urlencode({k: v for k, v in (
            ('q', search), ('category', category_id or ''), ('animal', animal_id or '')) if v}),
        'categories': db.category_choices(),
        'animals': db.animal_choices(),
    })


def _product_data(form):
    d = dict(form.cleaned_data)
    d['image'] = save_image(d['image'], 'products') if d.get('image') else None
    return d


def _product_form(request, initial=None):
    return ProductForm(request.POST or None, request.FILES or None, initial=initial,
                       category_choices=db.category_choices(),
                       animal_choices=db.animal_choices())


@admin_required
def product_create(request):
    form = _product_form(request, initial={'is_available': True})
    if request.method == 'POST' and form.is_valid():
        with transaction.atomic():
            new_id = db.create_product(_product_data(form))
            db.set_product_animals(new_id, form.cleaned_data['animals'])
        audit(request, 'added product %r (id %s)', form.cleaned_data['name'], new_id)
        messages.success(request, f"Added “{form.cleaned_data['name']}”.")
        return redirect('adminpanel:products')
    return render(request, 'adminpanel/product_form.html', {
        'section': 'products', 'form': form, 'product': None,
    })


@admin_required
def product_edit(request, product_id):
    product = db.get_product(product_id)
    if product is None:
        raise Http404
    initial = {k: product[k] for k in (
        'name', 'category_id', 'price', 'old_price', 'description',
        'is_available', 'is_featured', 'is_bestseller')}
    initial['animals'] = db.product_animal_ids(product_id)
    form = _product_form(request, initial=initial)
    if request.method == 'POST' and form.is_valid():
        with transaction.atomic():
            db.update_product(product_id, _product_data(form))
            db.set_product_animals(product_id, form.cleaned_data['animals'])
        audit(request, 'edited product %r (id %s)', form.cleaned_data['name'], product_id)
        messages.success(request, f"Saved “{form.cleaned_data['name']}”.")
        return redirect('adminpanel:products')
    return render(request, 'adminpanel/product_form.html', {
        'section': 'products', 'form': form, 'product': product,
    })


@admin_required
@require_POST
def product_delete(request, product_id):
    product = db.get_product(product_id)
    if product is None:
        raise Http404
    db.delete_product(product_id)
    audit(request, 'DELETED product %r (id %s)', product['name'], product_id)
    messages.success(request, f"Deleted “{product['name']}”.")
    return redirect('adminpanel:products')


@admin_required
@require_POST
def product_toggle(request, product_id):
    product = db.get_product(product_id)
    if product is None:
        raise Http404
    db.set_product_available(product_id, not product['is_available'])
    state = 'hidden' if product['is_available'] else 'visible'
    audit(request, 'made product %r (id %s) %s', product['name'], product_id, state)
    messages.success(request, f"“{product['name']}” is now {state}.")
    next_url = request.POST.get('next', '')
    if url_has_allowed_host_and_scheme(next_url, allowed_hosts={request.get_host()}):
        return redirect(next_url)
    return redirect('adminpanel:products')


# ---------------------------------------------------------------- categories

@admin_required
def categories(request):
    return render(request, 'adminpanel/categories.html', {
        'section': 'categories',
        'categories': db.panel_categories(),
    })


@admin_required
def category_create(request):
    form = CategoryForm(request.POST or None, request.FILES or None)
    if request.method == 'POST' and form.is_valid():
        image = save_image(form.cleaned_data['image'], 'categories') if form.cleaned_data['image'] else ''
        new_id = db.create_category(form.cleaned_data['name'], image)
        audit(request, 'added category %r (id %s)', form.cleaned_data['name'], new_id)
        messages.success(request, f"Added category “{form.cleaned_data['name']}”.")
        return redirect('adminpanel:categories')
    return render(request, 'adminpanel/category_form.html', {
        'section': 'categories', 'form': form, 'category': None,
    })


@admin_required
def category_edit(request, category_id):
    category = db.get_category(category_id)
    if category is None:
        raise Http404
    form = CategoryForm(request.POST or None, request.FILES or None,
                        initial={'name': category['name']})
    if request.method == 'POST' and form.is_valid():
        image = save_image(form.cleaned_data['image'], 'categories') if form.cleaned_data['image'] else None
        db.update_category(category_id, form.cleaned_data['name'], image)
        audit(request, 'edited category %r (id %s)', form.cleaned_data['name'], category_id)
        messages.success(request, f"Saved category “{form.cleaned_data['name']}”.")
        return redirect('adminpanel:categories')
    return render(request, 'adminpanel/category_form.html', {
        'section': 'categories', 'form': form, 'category': category,
        'product_count': db.category_product_count(category_id),
    })


@admin_required
def category_delete(request, category_id):
    """GET: confirmation page. POST: delete, after moving or deleting its products."""
    category = db.get_category(category_id)
    if category is None:
        raise Http404
    product_count = db.category_product_count(category_id)
    others = [(cid, name) for cid, name in db.category_choices() if cid != category_id]
    error = None

    if request.method == 'POST':
        action = request.POST.get('action', '')
        move_to = _int(request.POST.get('move_to'))
        if product_count and action == 'move' and move_to not in dict(others):
            error = 'Choose the category to move the products to.'
        elif product_count and action not in ('move', 'uncategorize', 'delete_products'):
            error = 'Choose what to do with the products in this category.'
        else:
            result = db.delete_category(
                category_id,
                move_to=move_to if action == 'move' else None,
                delete_products=(action == 'delete_products'),
                uncategorize=(action == 'uncategorize'),
            )
            if result is None:
                error = 'This category still has products. Choose what to do with them.'
            else:
                name = category['name']
                if product_count and action == 'move':
                    target = dict(others)[move_to]
                    audit(request, 'DELETED category %r (id %s), moved %s products to %r',
                          name, category_id, result, target)
                    messages.success(request, f"Deleted “{name}” and moved {result} product(s) to “{target}”.")
                elif product_count and action == 'uncategorize':
                    audit(request, 'DELETED category %r (id %s), %s products left without a category',
                          name, category_id, result)
                    messages.success(request, f"Deleted “{name}”. {result} product(s) now have no category.")
                elif product_count:
                    audit(request, 'DELETED category %r (id %s) and its %s products', name, category_id, result)
                    messages.success(request, f"Deleted “{name}” and its {result} product(s).")
                else:
                    audit(request, 'DELETED category %r (id %s)', name, category_id)
                    messages.success(request, f"Deleted category “{name}”.")
                return redirect('adminpanel:categories')
        product_count = db.category_product_count(category_id)

    return render(request, 'adminpanel/category_delete.html', {
        'section': 'categories',
        'category': category,
        'product_count': product_count,
        'others': others,
        'error': error,
    })


# ---------------------------------------------------------------- animals

@admin_required
def animals(request):
    return render(request, 'adminpanel/animals.html', {
        'section': 'animals',
        'animals': db.panel_animals(),
    })


@admin_required
def animal_create(request):
    form = AnimalForm(request.POST or None, request.FILES or None)
    if request.method == 'POST' and form.is_valid():
        d = form.cleaned_data
        image = save_image(d['image'], 'categories') if d['image'] else ''
        new_id = db.create_animal(d['name'], d['sort_order'], image)
        audit(request, 'added animal %r (id %s)', d['name'], new_id)
        messages.success(request, f"Added animal “{d['name']}”.")
        return redirect('adminpanel:animals')
    return render(request, 'adminpanel/animal_form.html', {
        'section': 'animals', 'form': form, 'animal': None,
    })


@admin_required
def animal_edit(request, animal_id):
    animal = db.get_animal(animal_id)
    if animal is None:
        raise Http404
    form = AnimalForm(request.POST or None, request.FILES or None,
                      initial={'name': animal['name'], 'sort_order': animal['sort_order']})
    if request.method == 'POST' and form.is_valid():
        d = form.cleaned_data
        image = save_image(d['image'], 'categories') if d['image'] else None
        db.update_animal(animal_id, d['name'], d['sort_order'], image)
        audit(request, 'edited animal %r (id %s)', d['name'], animal_id)
        messages.success(request, f"Saved animal “{d['name']}”.")
        return redirect('adminpanel:animals')
    return render(request, 'adminpanel/animal_form.html', {
        'section': 'animals', 'form': form, 'animal': animal,
        'product_count': db.animal_product_count(animal_id),
    })


@admin_required
def animal_delete(request, animal_id):
    """GET: confirmation page. POST: delete; products stay, only untagged."""
    animal = db.get_animal(animal_id)
    if animal is None:
        raise Http404
    if request.method == 'POST':
        untagged = db.delete_animal(animal_id)
        audit(request, 'DELETED animal %r (id %s), untagged %s products', animal['name'], animal_id, untagged)
        messages.success(request, f"Deleted animal “{animal['name']}”. Its products were kept.")
        return redirect('adminpanel:animals')
    return render(request, 'adminpanel/animal_delete.html', {
        'section': 'animals', 'animal': animal,
        'product_count': db.animal_product_count(animal_id),
    })


# ---------------------------------------------------------------- users

@admin_required
def users(request):
    search = request.GET.get('q', '').strip()
    return render(request, 'adminpanel/users.html', {
        'section': 'users',
        'users': db.panel_users(search),
        'q': search,
    })


@admin_required
@require_POST
def user_toggle(request, user_id, flag):
    if flag not in db.USER_FLAGS:
        raise Http404
    if user_id == request.user.UserId:
        messages.error(request, "You can't change your own admin or active status.")
        return redirect('adminpanel:users')
    if not db.toggle_user_flag(user_id, flag):
        raise Http404
    audit(request, 'toggled %s for UserId %s', flag, user_id)
    messages.success(request, 'User updated.')
    return redirect('adminpanel:users')
