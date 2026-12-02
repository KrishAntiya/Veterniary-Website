from django.urls import path
from . import pwa, views

urlpatterns = [
    path('', views.home, name='home'),

    # Progressive Web App (must be at the site root so the service worker covers every page)
    path('manifest.webmanifest', pwa.manifest, name='pwa_manifest'),
    path('sw.js', pwa.service_worker, name='pwa_service_worker'),
    path('offline/', pwa.offline, name='pwa_offline'),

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
    path('profile/details/', views.profile_details, name='profile_details'),
    path('profile/password/', views.profile_password, name='profile_password'),
    path('profile/addresses/', views.profile_addresses, name='profile_addresses'),
    path('profile/addresses/new/', views.address_create, name='address_create'),
    path('profile/addresses/<int:address_id>/edit/', views.address_edit, name='address_edit'),
    path('profile/addresses/<int:address_id>/delete/', views.address_delete, name='address_delete'),
    path('profile/addresses/<int:address_id>/default/', views.address_default, name='address_default'),
    path('cart/', views.cart, name='cart'),
    path('add-to-cart/<int:product_id>/', views.add_to_cart, name='add_to_cart'),
    path('update-cart/<int:item_id>/', views.update_cart, name='update_cart'),
    path('remove-from-cart/<int:item_id>/', views.remove_from_cart, name='remove_from_cart'),
]
# The admin panel (/manage/) lives in the adminpanel app: see adminpanel/urls.py.
