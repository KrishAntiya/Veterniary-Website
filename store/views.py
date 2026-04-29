from django.shortcuts import render
from .models import Category, Product

# Create your views here.
def home(request):
    categories = Category.objects.all()
    featured_products = Product.objects.filter(is_featured=True, is_available=True)
    
    context = {
        'categories': categories,
        'featured_products': featured_products,
    }
    return render(request, 'index.html', context)
