import json

from django import forms
from django.contrib.auth.hashers import make_password
from django.test import RequestFactory, SimpleTestCase
from django.urls import reverse

from . import pwa, views
from .auth import AnonymousUser
from .forms import AddressForm, ChangePasswordForm, ProfileDetailsForm, clean_indian_phone


class PwaViewTests(SimpleTestCase):
    """The PWA endpoints never touch the database, so they are called directly."""

    def setUp(self):
        self.factory = RequestFactory()

    def test_manifest(self):
        response = pwa.manifest(self.factory.get('/manifest.webmanifest'))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response['Content-Type'], 'application/manifest+json')
        data = json.loads(response.content)
        self.assertEqual(data['display'], 'standalone')
        self.assertEqual(data['start_url'], '/?source=pwa')
        sizes = {icon['sizes'] for icon in data['icons']}
        self.assertIn('192x192', sizes)
        self.assertIn('512x512', sizes)
        self.assertTrue(any(icon.get('purpose') == 'maskable' for icon in data['icons']))

    def test_service_worker(self):
        response = pwa.service_worker(self.factory.get('/sw.js'))
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response['Content-Type'].startswith('application/javascript'))
        self.assertEqual(response['Cache-Control'], 'no-cache')
        body = response.content.decode()
        self.assertIn("const OFFLINE_URL = '/offline/'", body)
        self.assertIn("const CACHE = 'swastik-v", body)
        self.assertNotIn('{%', body)

    def test_offline_page(self):
        response = pwa.offline(self.factory.get('/offline/'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "You're offline")


VALID_ADDRESS = {
    'label': 'Farm', 'full_name': '  Ramesh   Patel ', 'phone': '98765 43210',
    'line1': 'Plot 12, Dairy Road', 'line2': '', 'city': 'Palanpur',
    'state': 'Gujarat', 'pincode': '385001',
}


class PhoneTests(SimpleTestCase):
    def test_accepts_common_formats(self):
        for value in ('9876543210', '98765 43210', '+91-9876543210', '+91 98765 43210',
                      '919876543210', '09876543210', '(987) 654-3210'):
            with self.subTest(value=value):
                self.assertEqual(clean_indian_phone(value), '9876543210')

    def test_rejects_bad_numbers(self):
        for value in ('12345', '5876543210', '98765432101', 'abcdefghij', ''):
            with self.subTest(value=value):
                with self.assertRaises(forms.ValidationError):
                    clean_indian_phone(value)


class ProfileFormTests(SimpleTestCase):
    def test_details_phone_optional_and_normalised(self):
        form = ProfileDetailsForm({'FullName': ' Krish   Antiya ', 'PhoneNumber': ''})
        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(form.cleaned_data['FullName'], 'Krish Antiya')
        form = ProfileDetailsForm({'FullName': 'Krish', 'PhoneNumber': '+91 98765-43210'})
        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(form.cleaned_data['PhoneNumber'], '9876543210')

    def test_invalid_field_is_linked_to_its_error(self):
        form = ProfileDetailsForm({'FullName': 'Krish', 'PhoneNumber': '123'})
        self.assertFalse(form.is_valid())
        html = str(form['PhoneNumber'])
        self.assertIn('aria-invalid="true"', html)
        self.assertIn('aria-describedby="id_PhoneNumber_error"', html)

    def test_address_valid(self):
        form = AddressForm(VALID_ADDRESS)
        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(form.cleaned_data['full_name'], 'Ramesh Patel')
        self.assertEqual(form.cleaned_data['phone'], '9876543210')

    def test_address_rejects_bad_pincode_and_state(self):
        for field, value in (('pincode', '38500'), ('pincode', '085001'), ('pincode', '38500a'),
                             ('state', 'Narnia'), ('state', '')):
            with self.subTest(field=field, value=value):
                form = AddressForm({**VALID_ADDRESS, field: value})
                self.assertFalse(form.is_valid())
                self.assertIn(field, form.errors)


class ChangePasswordFormTests(SimpleTestCase):
    def setUp(self):
        self.row = {'Email': 'farmer@example.com', 'FullName': 'Test Farmer',
                    'PasswordHash': make_password('Old-pass-2026')}

    def form(self, old, new1, new2):
        return ChangePasswordForm({'old_password': old, 'password1': new1, 'password2': new2},
                                  user_row=self.row)

    def test_wrong_current_password(self):
        form = self.form('wrong-pass', 'Brand-new-pass-77', 'Brand-new-pass-77')
        self.assertFalse(form.is_valid())
        self.assertIn('old_password', form.errors)

    def test_mismatched_new_passwords(self):
        form = self.form('Old-pass-2026', 'Brand-new-pass-77', 'Brand-new-pass-78')
        self.assertFalse(form.is_valid())
        self.assertIn('password2', form.errors)

    def test_same_as_old(self):
        form = self.form('Old-pass-2026', 'Old-pass-2026', 'Old-pass-2026')
        self.assertFalse(form.is_valid())
        self.assertIn('password1', form.errors)

    def test_valid_change(self):
        form = self.form('Old-pass-2026', 'Brand-new-pass-77', 'Brand-new-pass-77')
        self.assertTrue(form.is_valid(), form.errors)


class AccountUrlTests(SimpleTestCase):
    def test_paths(self):
        expected = {
            ('profile', ()): '/profile/',
            ('profile_details', ()): '/profile/details/',
            ('profile_password', ()): '/profile/password/',
            ('profile_addresses', ()): '/profile/addresses/',
            ('address_create', ()): '/profile/addresses/new/',
            ('address_edit', (4,)): '/profile/addresses/4/edit/',
            ('address_delete', (4,)): '/profile/addresses/4/delete/',
            ('address_default', (4,)): '/profile/addresses/4/default/',
        }
        for (name, args), path in expected.items():
            with self.subTest(name=name):
                self.assertEqual(reverse(name, args=args), path)

    def test_logged_out_is_sent_to_login(self):
        for view in (views.profile, views.profile_details, views.profile_password,
                     views.profile_addresses, views.address_create):
            with self.subTest(view=view.__name__):
                request = RequestFactory().get('/profile/')
                request.user = AnonymousUser()
                response = view(request)
                self.assertEqual(response.status_code, 302)
                self.assertTrue(response['Location'].startswith(reverse('login')))
