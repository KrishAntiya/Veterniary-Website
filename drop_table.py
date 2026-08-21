import os
import django
from django.db import connection

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'vetcare_project.settings')
django.setup()

try:
    with connection.cursor() as cursor:
        cursor.execute("DROP TABLE Users")
        print("Dropped Users table")
except Exception as e:
    print(f"Error dropping table: {e}")
