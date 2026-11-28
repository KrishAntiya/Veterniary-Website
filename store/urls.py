from django.urls import path
from . import panel_views, views

urlpatterns = [
    path('', views.home, name='home'),
    path('signup/', views.signup, name='signup'),
    path('login/', views.login_user, name='login'),
    path('logout/', views.logout_user, name='logout'),
    path('forgot-password/', views.forgot_password, name='forgot_password'),
    path('reset-password/<str:token>/', views.reset_password, name='reset_password'),
    path('category/', views.category, name='category'),
    path('category/<slug:slug>/', views.category_detail, name='category_detail'),
    path('animal/<slug:slug>/', views.animal, name='animal'),
    path('product/', views.product, name='product'),
    path('wishlist/', views.wishlist, name='wishlist'),
    path('profile/', views.profile, name='profile'),
    path('cart/', views.cart, name='cart'),
    path('add-to-cart/<int:product_id>/', views.add_to_cart, name='add_to_cart'),
    path('update-cart/<int:item_id>/', views.update_cart, name='update_cart'),
    path('remove-from-cart/<int:item_id>/', views.remove_from_cart, name='remove_from_cart'),

    # Admin panel (Users.is_admin = 1 only)
    path('manage/', panel_views.dashboard, name='panel_dashboard'),
    path('manage/products/', panel_views.products, name='panel_products'),
    path('manage/products/new/', panel_views.product_create, name='panel_product_create'),
    path('manage/products/<int:product_id>/edit/', panel_views.product_edit, name='panel_product_edit'),
    path('manage/products/<int:product_id>/delete/', panel_views.product_delete, name='panel_product_delete'),
    path('manage/products/<int:product_id>/toggle/', panel_views.product_toggle, name='panel_product_toggle'),
    path('manage/categories/', panel_views.categories, name='panel_categories'),
    path('manage/categories/new/', panel_views.category_create, name='panel_category_create'),
    path('manage/categories/<int:category_id>/edit/', panel_views.category_edit, name='panel_category_edit'),
    path('manage/categories/<int:category_id>/delete/', panel_views.category_delete, name='panel_category_delete'),
    path('manage/animals/', panel_views.animals, name='panel_animals'),
    path('manage/animals/new/', panel_views.animal_create, name='panel_animal_create'),
    path('manage/animals/<int:animal_id>/edit/', panel_views.animal_edit, name='panel_animal_edit'),
    path('manage/animals/<int:animal_id>/delete/', panel_views.animal_delete, name='panel_animal_delete'),
    path('manage/users/', panel_views.users, name='panel_users'),
    path('manage/users/<int:user_id>/toggle/<str:flag>/', panel_views.user_toggle, name='panel_user_toggle'),
]
