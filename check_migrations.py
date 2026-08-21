import os
import django
from django.db import connection

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'vetcare_project.settings')
django.setup()

try:
    with connection.cursor() as cursor:
        cursor.execute("SELECT app, name FROM django_migrations")
        print("Applied migrations:", cursor.fetchall())
except Exception as e:
    print(f"Error: {e}")
