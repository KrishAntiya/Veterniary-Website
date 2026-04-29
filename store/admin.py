from django.contrib import admin
from .models import Category, Product

@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ['name', 'slug']
    prepopulated_fields = {'slug': ('name',)}

@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    list_display = ['name', 'price', 'category', 'is_available', 'is_featured']
    list_filter = ['is_available', 'is_featured', 'category']
    list_editable = ['price', 'is_available', 'is_featured']
    prepopulated_fields = {'slug': ('name',)}
