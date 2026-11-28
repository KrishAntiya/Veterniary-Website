"""Server-side sessions stored in the django_session table with raw SQL.

Replaces django.contrib.sessions (which needs its own model). Enabled with
SESSION_ENGINE = 'store.session_backend'.
"""
from django.contrib.sessions.backends.base import CreateError, SessionBase, UpdateError
from django.db import IntegrityError, transaction

from . import db


class SessionStore(SessionBase):

    def load(self):
        row = db.query_one(
            "SELECT session_data FROM django_session "
            "WHERE session_key = %s AND expire_date > SYSDATETIMEOFFSET()",
            [self.session_key],
        )
        if row is None:
            self._session_key = None
            return {}
        return self.decode(row['session_data'])

    def exists(self, session_key):
        return bool(db.scalar(
            "SELECT COUNT(*) FROM django_session WHERE session_key = %s", [session_key]
        ))

    def create(self):
        while True:
            self._session_key = self._get_new_session_key()
            try:
                self.save(must_create=True)
            except CreateError:
                continue  # key collision, try another
            self.modified = True
            return

    def save(self, must_create=False):
        if self.session_key is None:
            return self.create()
        data = self.encode(self._get_session(no_load=must_create))
        age = self.get_expiry_age()
        if must_create:
            try:
                with transaction.atomic():
                    db.execute(
                        "INSERT INTO django_session (session_key, session_data, expire_date) "
                        "VALUES (%s, %s, DATEADD(second, %s, SYSDATETIMEOFFSET()))",
                        [self.session_key, data, age],
                    )
            except IntegrityError:
                raise CreateError
        else:
            updated = db.execute(
                "UPDATE django_session SET session_data = %s, "
                "expire_date = DATEADD(second, %s, SYSDATETIMEOFFSET()) "
                "WHERE session_key = %s",
                [data, age, self.session_key],
            )
            if not updated:
                raise UpdateError  # deleted meanwhile, e.g. logged out in another tab

    def delete(self, session_key=None):
        session_key = session_key or self.session_key
        if session_key is None:
            return
        db.execute("DELETE FROM django_session WHERE session_key = %s", [session_key])

    @classmethod
    def clear_expired(cls):
        db.execute("DELETE FROM django_session WHERE expire_date < SYSDATETIMEOFFSET()")
