"""Password reset links without a database table.

A link carries a signed token holding the user's id and a fingerprint of
their current password hash. It expires after RESET_LINK_MAX_AGE seconds,
and it stops working as soon as the password changes, so each link can be
used only once.
"""
import logging

from django.conf import settings
from django.core import signing
from django.core.mail import send_mail
from django.template.loader import render_to_string
from django.urls import reverse
from django.utils.crypto import constant_time_compare, salted_hmac

from . import db

RESET_LINK_MAX_AGE = 60 * 60  # 1 hour
logger = logging.getLogger(__name__)
_SALT = 'store.password_reset'


def _fingerprint(password_hash):
    return salted_hmac(_SALT, password_hash).hexdigest()[:32]


def make_token(user_row):
    return signing.dumps(
        {'u': user_row['UserId'], 'h': _fingerprint(user_row['PasswordHash'])},
        salt=_SALT,
        compress=True,
    )


def user_for_token(token):
    """The Users row the token belongs to, or None if invalid/expired/used."""
    try:
        data = signing.loads(token, salt=_SALT, max_age=RESET_LINK_MAX_AGE)
    except signing.BadSignature:  # includes SignatureExpired
        return None
    row = db.get_user_by_id(data.get('u'))
    if row is None or not row['IsActive']:
        return None
    if not constant_time_compare(data.get('h', ''), _fingerprint(row['PasswordHash'])):
        return None
    return row


def send_reset_email(user_row):
    # The link is built from SITE_URL, never from the request's Host header,
    # so a forged Host can't make us email a link to someone else's site.
    link = settings.SITE_URL.rstrip('/') + reverse('reset_password', args=[make_token(user_row)])
    context = {
        'name': user_row['FullName'],
        'link': link,
        'minutes': RESET_LINK_MAX_AGE // 60,
    }
    send_mail(
        subject='Reset your Swastik Pharma password',
        message=render_to_string('emails/password_reset.txt', context),
        from_email=settings.DEFAULT_FROM_EMAIL,
        recipient_list=[user_row['Email']],
    )
    backend = settings.EMAIL_BACKEND
    if backend.endswith('console.EmailBackend'):
        logger.warning('Password reset email for %s was only PRINTED in the terminal: EMAIL_HOST is not set in .env',
                       user_row['Email'])
    elif backend.endswith('smtp.EmailBackend'):
        logger.info('Password reset email accepted by %s for %s (UserId %s)',
                    settings.EMAIL_HOST, user_row['Email'], user_row['UserId'])
    else:
        logger.info('Password reset email sent via %s for %s (UserId %s)',
                    backend.rsplit('.', 2)[-2], user_row['Email'], user_row['UserId'])
