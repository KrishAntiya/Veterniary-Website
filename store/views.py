from django.shortcuts import render, redirect
from django.contrib.auth import login, logout, authenticate
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from .models import Category, Product, Cart, CartItem
from .forms import UserRegistrationForm, UserLoginForm
from django.shortcuts import render, redirect, get_object_or_404
from django.http import HttpResponse

# Create your views here.
@login_required(login_url='login')
def profile(request):
    return render(request, 'profile.html')

def category(request):
    return render(request, 'category.html')

def product(request):
    return render(request, 'product.html')

def wishlist(request):
    return render(request, 'wishlist.html')

def get_or_create_cart(request):
    if request.user.is_authenticated:
        cart, created = Cart.objects.get_or_create(user=request.user)
    else:
        session_id = request.session.session_key
        if not session_id:
            request.session.create()
            session_id = request.session.session_key
        cart, created = Cart.objects.get_or_create(session_id=session_id)
    return cart

def cart(request):
    cart_obj = get_or_create_cart(request)
    items = cart_obj.items.all()
    total_amount = sum(item.total_price() for item in items)
    
    context = {
        'items': items,
        'total_amount': total_amount,
    }
    return render(request, 'cart.html', context)

def add_to_cart(request, product_id):
    if request.method == 'POST':
        product = get_object_or_404(Product, id=product_id)
        cart_obj = get_or_create_cart(request)
        
        quantity = int(request.POST.get('quantity', 1))
        
        # Check if item is already in cart
        cart_item, created = CartItem.objects.get_or_create(cart=cart_obj, product=product)
        if not created:
            cart_item.quantity += quantity
            cart_item.save()
        else:
            cart_item.quantity = quantity
            cart_item.save()
            
        # Recalculate total items in cart for HTMX response
        cart_item_count = sum(item.quantity for item in cart_obj.items.all())
        
        # If the request is from HTMX, just return the updated badge
        if request.headers.get('HX-Request'):
            return HttpResponse(f'<span id="cart-count" class="cart-count">{cart_item_count}</span>')
            
        return redirect('cart')
    return redirect('home')

def remove_from_cart(request, item_id):
    if request.method == 'POST':
        cart_obj = get_or_create_cart(request)
        cart_item = get_object_or_404(CartItem, id=item_id, cart=cart_obj)
        cart_item.delete()
        
    return redirect('cart')

def update_cart(request, item_id):
    if request.method == 'POST':
        cart_obj = get_or_create_cart(request)
        cart_item = get_object_or_404(CartItem, id=item_id, cart=cart_obj)
        action = request.POST.get('action')
        
        if action == 'plus':
            cart_item.quantity += 1
            cart_item.save()
        elif action == 'minus' and cart_item.quantity > 1:
            cart_item.quantity -= 1
            cart_item.save()
            
    return redirect('cart')

def home(request):
    from django.db.models import F
    
    categories = Category.objects.all()
    featured_products = Product.objects.filter(is_featured=True, is_available=True)
    
    new_arrivals = Product.objects.filter(is_available=True).order_by('-created_at')[:8]
    best_sellers = Product.objects.filter(is_available=True, is_bestseller=True)[:8]
    deals = Product.objects.filter(is_available=True, old_price__isnull=False, old_price__gt=F('price'))[:8]
    
    context = {
        'categories': categories,
        'featured_products': featured_products,
        'new_arrivals': new_arrivals,
        'best_sellers': best_sellers,
        'deals': deals,
    }
    return render(request, 'index.html', context)

def signup(request):
    if request.user.is_authenticated:
        return redirect('home')
    if request.method == 'POST':
        form = UserRegistrationForm(request.POST)
        if form.is_valid():
            user = form.save()
            login(request, user)
            messages.success(request, f"Welcome, {user.FullName}! Your account has been created.")
            return redirect('home')
    else:
        form = UserRegistrationForm()
    return render(request, 'signup.html', {'form': form})

def login_user(request):
    if request.user.is_authenticated:
        return redirect('home')
    if request.method == 'POST':
        form = UserLoginForm(request, data=request.POST)
        if form.is_valid():
            username = form.cleaned_data.get('username')
            password = form.cleaned_data.get('password')
            user = authenticate(username=username, password=password)
            if user is not None:
                login(request, user)
                messages.info(request, f"You are now logged in as {user.FullName}.")
                return redirect('home')
            else:
                messages.error(request, "Invalid email or password.")
        else:
            messages.error(request, "Invalid email or password.")
    else:
        form = UserLoginForm()
    return render(request, 'login.html', {'form': form})

def logout_user(request):
    logout(request)
    messages.info(request, "You have successfully logged out.")
    return redirect('home')
