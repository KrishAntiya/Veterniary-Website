"""Admin panel routes, mounted at /manage/ in vetcare_project/urls.py.

Every view requires Users.is_admin = 1 (store.auth.admin_required).
Reverse with the namespace: {% url 'adminpanel:products' %}.
"""
from django.urls import path

from . import views

app_name = 'adminpanel'

urlpatterns = [
    path('', views.dashboard, name='dashboard'),
    path('products/', views.products, name='products'),
    path('products/new/', views.product_create, name='product_create'),
    path('products/<int:product_id>/edit/', views.product_edit, name='product_edit'),
    path('products/<int:product_id>/delete/', views.product_delete, name='product_delete'),
    path('products/<int:product_id>/toggle/', views.product_toggle, name='product_toggle'),
    path('categories/', views.categories, name='categories'),
    path('categories/new/', views.category_create, name='category_create'),
    path('categories/<int:category_id>/edit/', views.category_edit, name='category_edit'),
    path('categories/<int:category_id>/delete/', views.category_delete, name='category_delete'),
    path('animals/', views.animals, name='animals'),
    path('animals/new/', views.animal_create, name='animal_create'),
    path('animals/<int:animal_id>/edit/', views.animal_edit, name='animal_edit'),
    path('animals/<int:animal_id>/delete/', views.animal_delete, name='animal_delete'),
    path('users/', views.users, name='users'),
    path('users/<int:user_id>/toggle/<str:flag>/', views.user_toggle, name='user_toggle'),
]
