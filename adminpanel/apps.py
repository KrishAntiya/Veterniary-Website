from django.apps import AppConfig


class AdminpanelConfig(AppConfig):
    """The shop's admin panel at /manage/ (products, categories, animals, users)."""
    name = 'adminpanel'
    verbose_name = 'Admin panel'
