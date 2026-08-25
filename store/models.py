from django.db import models
from django.contrib.auth.models import AbstractBaseUser, BaseUserManager, PermissionsMixin

class CustomUserManager(BaseUserManager):
    def create_user(self, Email, FullName, password=None, **extra_fields):
        if not Email:
            raise ValueError('The Email must be set')
        email = self.normalize_email(Email)
        user = self.model(Email=email, FullName=FullName, **extra_fields)
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_superuser(self, Email, FullName, password=None, **extra_fields):
        extra_fields.setdefault('is_staff', True)
        extra_fields.setdefault('is_superuser', True)
        return self.create_user(Email, FullName, password, **extra_fields)

class CustomUser(AbstractBaseUser, PermissionsMixin):
    UserId = models.AutoField(primary_key=True, db_column='UserId')
    FullName = models.CharField(max_length=100, db_column='FullName')
    Email = models.EmailField(max_length=255, unique=True, db_column='Email')
    password = models.CharField(max_length=255, db_column='PasswordHash', verbose_name='password')
    PhoneNumber = models.CharField(max_length=20, null=True, blank=True, db_column='PhoneNumber')
    is_active = models.BooleanField(default=True, db_column='IsActive')
    is_staff = models.BooleanField(default=False) # required by django admin
    IsEmailVerified = models.BooleanField(default=False, db_column='IsEmailVerified')
    CreatedAt = models.DateTimeField(auto_now_add=True, db_column='CreatedAt')
    UpdatedAt = models.DateTimeField(auto_now=True, null=True, blank=True, db_column='UpdatedAt')
    last_login = models.DateTimeField(null=True, blank=True, db_column='LastLoginAt', verbose_name='last login')

    objects = CustomUserManager()

    USERNAME_FIELD = 'Email'
    REQUIRED_FIELDS = ['FullName']

    class Meta:
        db_table = 'Users'

    def __str__(self):
        return self.Email


class Category(models.Model):
    name = models.CharField(max_length=100)
    slug = models.SlugField(unique=True)
    image = models.ImageField(upload_to='categories/', blank=True, null=True)

    class Meta:
        verbose_name_plural = 'Categories'

    def __str__(self):
        return self.name

class Product(models.Model):
    category = models.ForeignKey(Category, related_name='products', on_delete=models.CASCADE)
    name = models.CharField(max_length=200)
    slug = models.SlugField(unique=True)
    image = models.ImageField(upload_to='products/')
    description = models.TextField(blank=True)
    
    # Pricing
    price = models.DecimalField(max_digits=10, decimal_places=2) # Current selling price
    old_price = models.DecimalField(max_digits=10, decimal_places=2, blank=True, null=True) # MRP/Original price
    
    # Reviews & Rating (simplification for now)
    rating = models.DecimalField(max_digits=3, decimal_places=1, default=0.0)
    reviews_count = models.IntegerField(default=0)
    
    # Options
    is_featured = models.BooleanField(default=False)
    is_bestseller = models.BooleanField(default=False)
    is_available = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.name

class Cart(models.Model):
    user = models.OneToOneField(CustomUser, on_delete=models.CASCADE, null=True, blank=True)
    session_id = models.CharField(max_length=255, null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        if self.user:
            return f"Cart for {self.user.FullName}"
        return f"Anonymous Cart (Session: {self.session_id})"

class CartItem(models.Model):
    cart = models.ForeignKey(Cart, related_name='items', on_delete=models.CASCADE)
    product = models.ForeignKey(Product, on_delete=models.CASCADE)
    quantity = models.PositiveIntegerField(default=1)
    added_at = models.DateTimeField(auto_now_add=True)

    def total_price(self):
        return self.quantity * self.product.price

    def __str__(self):
        return f"{self.quantity} x {self.product.name}"
