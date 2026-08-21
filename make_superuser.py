import os
import django

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'vetcare_project.settings')
django.setup()

from store.models import CustomUser

try:
    user = CustomUser.objects.get(Email='krishantiya252@gmail.com')
    user.is_staff = True
    user.is_superuser = True
    user.save()
    print(f"Successfully made {user.FullName} a superuser!")
except CustomUser.DoesNotExist:
    print("User with email krishantiya252@gmail.com does not exist.")
except Exception as e:
    print(f"Error: {e}")
