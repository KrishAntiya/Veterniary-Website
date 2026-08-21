import os
import django
from django.db import connection

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'vetcare_project.settings')
django.setup()

from store.models import CustomUser

try:
    print(list(CustomUser.objects.all()))
except Exception as e:
    print(f"Error: {e}")
