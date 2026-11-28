from types import SimpleNamespace

from django import forms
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
