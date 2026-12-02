import re
from types import SimpleNamespace

from django import forms
from django.contrib.auth.hashers import check_password
from django.contrib.auth.password_validation import validate_password

from . import db


def normalize_email(email):
    """Lower-case the domain part, as Django's user manager did."""
    email = (email or '').strip()
    name, sep, domain = email.rpartition('@')
    return f"{name}{sep}{domain.lower()}" if sep else email


class UserRegistrationForm(forms.Form):
    Email = forms.EmailField(label='Email', max_length=255)
    FullName = forms.CharField(label='FullName', max_length=100)
    PhoneNumber = forms.CharField(label='PhoneNumber', max_length=20, required=False)
    password1 = forms.CharField(label='Password', strip=False, widget=forms.PasswordInput)
    password2 = forms.CharField(label='Password confirmation', strip=False, widget=forms.PasswordInput)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            field.widget.attrs.update({'class': 'form-control'})

    def clean_Email(self):
        email = normalize_email(self.cleaned_data['Email'])
        if db.email_exists(email):
            raise forms.ValidationError('An account with this email already exists.')
        return email

    def clean(self):
        cleaned = super().clean()
        p1, p2 = cleaned.get('password1'), cleaned.get('password2')
        if p1 and p2 and p1 != p2:
            self.add_error('password2', "The two password fields didn't match.")
        elif p2:
            # Lets the similarity check compare the password with the email/name.
            candidate = SimpleNamespace(
                email=cleaned.get('Email', ''),
                username=cleaned.get('Email', ''),
                first_name=cleaned.get('FullName', ''),
                last_name='',
            )
            try:
                validate_password(p2, user=candidate)
            except forms.ValidationError as e:
                self.add_error('password2', e)
        return cleaned


class UserLoginForm(forms.Form):
    username = forms.EmailField(label="Email", widget=forms.EmailInput(attrs={'autofocus': True, 'class': 'form-control'}))
    password = forms.CharField(label="Password", strip=False, widget=forms.PasswordInput(attrs={'autocomplete': 'current-password', 'class': 'form-control'}))


class ForgotPasswordForm(forms.Form):
    email = forms.EmailField(label='Email', max_length=255)

    def clean_email(self):
        return normalize_email(self.cleaned_data['email'])


class SetNewPasswordForm(forms.Form):
    password1 = forms.CharField(label='New password', strip=False, widget=forms.PasswordInput)
    password2 = forms.CharField(label='Confirm new password', strip=False, widget=forms.PasswordInput)

    def __init__(self, *args, user_row=None, **kwargs):
        self.user_row = user_row
        super().__init__(*args, **kwargs)

    def clean(self):
        cleaned = super().clean()
        p1, p2 = cleaned.get('password1'), cleaned.get('password2')
        if p1 and p2 and p1 != p2:
            self.add_error('password2', "The two password fields didn't match.")
        elif p2:
            row = self.user_row or {}
            candidate = SimpleNamespace(
                email=row.get('Email', ''), username=row.get('Email', ''),
                first_name=row.get('FullName', ''), last_name='',
            )
            try:
                validate_password(p2, user=candidate)
            except forms.ValidationError as e:
                self.add_error('password2', e)
        return cleaned


# ---------------------------------------------------------------- profile / account

def clean_indian_phone(value):
    """Normalise an Indian mobile number to 10 digits.
    Accepts spaces, dashes, brackets and a +91 / 91 / 0 prefix."""
    digits = re.sub(r'[\s\-()]', '', value or '')
    if digits.startswith('+91'):
        digits = digits[3:]
    elif len(digits) == 12 and digits.startswith('91'):
        digits = digits[2:]
    elif len(digits) == 11 and digits.startswith('0'):
        digits = digits[1:]
    if not re.fullmatch(r'[6-9]\d{9}', digits):
        raise forms.ValidationError('Enter a 10-digit mobile number, for example 98765 43210.')
    return digits


def _style(form):
    for field in form.fields.values():
        if not isinstance(field.widget, forms.CheckboxInput):
            field.widget.attrs.setdefault('class', 'form-control')


class AccessibleErrorsMixin:
    """After validation, mark invalid inputs and point them at their error text
    (rendered by account/_field.html as <p id="id_<name>_error">)."""

    def full_clean(self):
        super().full_clean()
        for name in self.errors:
            if name in self.fields:
                attrs = self.fields[name].widget.attrs
                attrs['aria-invalid'] = 'true'
                attrs['aria-describedby'] = f'id_{name}_error'


class ProfileDetailsForm(AccessibleErrorsMixin, forms.Form):
    FullName = forms.CharField(label='Full name', max_length=100,
                               widget=forms.TextInput(attrs={'autocomplete': 'name'}))
    PhoneNumber = forms.CharField(label='Mobile number', max_length=20, required=False,
                                  widget=forms.TextInput(attrs={'autocomplete': 'tel', 'inputmode': 'tel'}))

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        _style(self)

    def clean_FullName(self):
        name = ' '.join(self.cleaned_data['FullName'].split())
        if not name:
            raise forms.ValidationError('Enter your name.')
        return name

    def clean_PhoneNumber(self):
        value = self.cleaned_data['PhoneNumber'].strip()
        return clean_indian_phone(value) if value else ''


class ChangePasswordForm(AccessibleErrorsMixin, SetNewPasswordForm):
    """Current password + new password (same rules as signup and reset)."""
    old_password = forms.CharField(label='Current password', strip=False,
                                   widget=forms.PasswordInput(attrs={'autocomplete': 'current-password'}))
    field_order = ['old_password', 'password1', 'password2']

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['password1'].widget.attrs['autocomplete'] = 'new-password'
        self.fields['password2'].widget.attrs['autocomplete'] = 'new-password'
        _style(self)

    def clean_old_password(self):
        old = self.cleaned_data['old_password']
        if not check_password(old, (self.user_row or {}).get('PasswordHash', '')):
            raise forms.ValidationError('Your current password is not correct.')
        return old

    def clean(self):
        cleaned = super().clean()
        old, new = cleaned.get('old_password'), cleaned.get('password1')
        if old and new and old == new and 'password2' not in self.errors:
            self.add_error('password1', 'Choose a password different from your current one.')
        return cleaned


INDIAN_STATES = [
    'Andaman and Nicobar Islands', 'Andhra Pradesh', 'Arunachal Pradesh', 'Assam', 'Bihar',
    'Chandigarh', 'Chhattisgarh', 'Dadra and Nagar Haveli and Daman and Diu', 'Delhi', 'Goa',
    'Gujarat', 'Haryana', 'Himachal Pradesh', 'Jammu and Kashmir', 'Jharkhand', 'Karnataka',
    'Kerala', 'Ladakh', 'Lakshadweep', 'Madhya Pradesh', 'Maharashtra', 'Manipur', 'Meghalaya',
    'Mizoram', 'Nagaland', 'Odisha', 'Puducherry', 'Punjab', 'Rajasthan', 'Sikkim',
    'Tamil Nadu', 'Telangana', 'Tripura', 'Uttar Pradesh', 'Uttarakhand', 'West Bengal',
]
ADDRESS_LABELS = ['Home', 'Shop', 'Farm', 'Other']


class AddressForm(AccessibleErrorsMixin, forms.Form):
    label = forms.ChoiceField(label='Address type', choices=[(x, x) for x in ADDRESS_LABELS],
                              initial='Home')
    full_name = forms.CharField(label="Receiver's name", max_length=100,
                                widget=forms.TextInput(attrs={'autocomplete': 'name'}))
    phone = forms.CharField(label='Mobile number', max_length=20,
                            widget=forms.TextInput(attrs={'autocomplete': 'tel', 'inputmode': 'tel'}))
    line1 = forms.CharField(label='House, building, street', max_length=200,
                            widget=forms.TextInput(attrs={'autocomplete': 'address-line1'}))
    line2 = forms.CharField(label='Area, landmark (optional)', max_length=200, required=False,
                            widget=forms.TextInput(attrs={'autocomplete': 'address-line2'}))
    city = forms.CharField(label='City / village', max_length=100,
                           widget=forms.TextInput(attrs={'autocomplete': 'address-level2'}))
    state = forms.ChoiceField(label='State',
                              choices=[('', 'Choose a state')] + [(s, s) for s in INDIAN_STATES],
                              widget=forms.Select(attrs={'autocomplete': 'address-level1'}))
    pincode = forms.CharField(label='Pincode', max_length=6,
                              widget=forms.TextInput(attrs={'autocomplete': 'postal-code',
                                                            'inputmode': 'numeric'}))
    is_default = forms.BooleanField(label='Use as my default address', required=False)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        _style(self)

    def clean_phone(self):
        return clean_indian_phone(self.cleaned_data['phone'])

    def clean_pincode(self):
        pin = self.cleaned_data['pincode'].strip()
        if not re.fullmatch(r'[1-9]\d{5}', pin):
            raise forms.ValidationError('Enter a 6-digit pincode, for example 385001.')
        return pin

    def clean_full_name(self):
        return ' '.join(self.cleaned_data['full_name'].split())
