from django.test import RequestFactory, SimpleTestCase
from django.urls import resolve, reverse

from store.auth import AnonymousUser

from . import views

# Every admin URL name with the path it had before the move to this app.
EXPECTED_PATHS = {
    ('dashboard', ()): '/manage/',
    ('products', ()): '/manage/products/',
    ('product_create', ()): '/manage/products/new/',
    ('product_edit', (7,)): '/manage/products/7/edit/',
    ('product_delete', (7,)): '/manage/products/7/delete/',
    ('product_toggle', (7,)): '/manage/products/7/toggle/',
    ('categories', ()): '/manage/categories/',
    ('category_create', ()): '/manage/categories/new/',
    ('category_edit', (3,)): '/manage/categories/3/edit/',
    ('category_delete', (3,)): '/manage/categories/3/delete/',
    ('animals', ()): '/manage/animals/',
    ('animal_create', ()): '/manage/animals/new/',
    ('animal_edit', (2,)): '/manage/animals/2/edit/',
    ('animal_delete', (2,)): '/manage/animals/2/delete/',
    ('users', ()): '/manage/users/',
    ('user_toggle', (5, 'admin')): '/manage/users/5/toggle/admin/',
}


class AdminPanelUrlTests(SimpleTestCase):
    def test_urls_keep_their_paths(self):
        for (name, args), path in EXPECTED_PATHS.items():
            with self.subTest(name=name):
                self.assertEqual(reverse(f'adminpanel:{name}', args=args), path)

    def test_paths_resolve_to_adminpanel_views(self):
        match = resolve('/manage/products/')
        self.assertEqual(match.func, views.products)
        self.assertEqual(match.namespace, 'adminpanel')

    def test_logged_out_visitor_is_sent_to_login(self):
        request = RequestFactory().get('/manage/')
        request.user = AnonymousUser()
        response = views.dashboard(request)
        self.assertEqual(response.status_code, 302)
        self.assertTrue(response['Location'].startswith(reverse('login')))
