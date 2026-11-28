"""Session-based login built directly on the Users table (no Django auth app).

Passwords are hashed with Django's password hashers (Argon2 first, see
PASSWORD_HASHERS), which work on plain strings and need no models.
"""
from functools import wraps

from django.contrib.auth.hashers import check_password, make_password
from django.http import Http404
from django.middleware.csrf import rotate_token
from django.shortcuts import redirect
from django.utils.crypto import constant_time_compare, salted_hmac
from django.utils.functional import SimpleLazyObject

from . import db

SESSION_USER_KEY = '_user_id'
SESSION_HASH_KEY = '_user_hash'


class CurrentUser:
    """What templates and views see as request.user / {{ user }}."""

    is_authenticated = True

    def __init__(self, row):
        self.UserId = row['UserId']
        self.FullName = row['FullName']
        self.Email = row['Email']
        self.PhoneNumber = row['PhoneNumber']
        self.is_admin = bool(row['is_admin'])

    @property
    def first_name(self):
        return (self.FullName or '').split()[0] if (self.FullName or '').strip() else self.Email

    @property
    def initials(self):
        parts = (self.FullName or '').split()
        letters = ''.join(p[0] for p in parts[:2]) if parts else (self.Email or '?')[0]
        return letters.upper()

    def __str__(self):
        return self.Email


class AnonymousUser:
    is_authenticated = False
    UserId = None
    FullName = ''
    Email = ''
    PhoneNumber = None
    is_admin = False

    def __str__(self):
        return 'Anonymous'


def _password_fingerprint(password_hash):
    # Changes whenever the password changes, which logs out old sessions.
    return salted_hmac('store.auth.session', password_hash).hexdigest()


def authenticate(email, password):
    """Return the Users row if the email/password pair is valid, else None."""
    row = db.get_user_by_email(email)
    if row is None or not row['IsActive']:
        make_password(password)  # same work as a real check, so timing reveals nothing
        return None

    def upgrade_hash(raw):
        db.set_password_hash(row['UserId'], make_password(raw))

    if check_password(password, row['PasswordHash'], setter=upgrade_hash):
        return db.get_user_by_id(row['UserId'])
    return None


def login(request, row):
    request.session.cycle_key()
    request.session[SESSION_USER_KEY] = row['UserId']
    request.session[SESSION_HASH_KEY] = _password_fingerprint(row['PasswordHash'])
    rotate_token(request)
    db.touch_last_login(row['UserId'])
    request.user = CurrentUser(row)


def logout(request):
    request.session.flush()
    request.user = AnonymousUser()


def get_user(request):
    user_id = request.session.get(SESSION_USER_KEY)
    if not user_id:
        return AnonymousUser()
    row = db.get_user_by_id(user_id)
    if (
        row is None
        or not row['IsActive']
        or not constant_time_compare(
            request.session.get(SESSION_HASH_KEY, ''),
            _password_fingerprint(row['PasswordHash']),
        )
    ):
        request.session.flush()
        return AnonymousUser()
    return CurrentUser(row)


class CurrentUserMiddleware:
    """Sets request.user (lazily, so pages that never use it skip the query)."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        request.user = SimpleLazyObject(lambda: get_user(request))
        return self.get_response(request)


def user_context(request):
    """Template context processor: exposes {{ user }}."""
    return {'user': request.user}


def login_required(view):
    @wraps(view)
    def wrapper(request, *args, **kwargs):
        if not request.user.is_authenticated:
            return redirect('login')
        return view(request, *args, **kwargs)
    return wrapper


def admin_required(view):
    """Logged-out visitors go to login; logged-in non-admins get a 404,
    so the admin panel's existence isn't revealed."""
    @wraps(view)
    def wrapper(request, *args, **kwargs):
        if not request.user.is_authenticated:
            return redirect('login')
        if not request.user.is_admin:
            raise Http404
        return view(request, *args, **kwargs)
    return wrapper
