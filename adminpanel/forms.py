import os
import uuid
from decimal import ROUND_HALF_UP, Decimal

from django import forms
from django.conf import settings
from PIL import Image, UnidentifiedImageError

MAX_IMAGE_BYTES = 5 * 1024 * 1024
IMAGE_FORMATS = {'JPEG': 'jpg', 'PNG': 'png', 'WEBP': 'webp', 'GIF': 'gif'}


def validate_image(upload):
    """Accept only real JPEG/PNG/WEBP/GIF files up to 5 MB."""
    if upload.size > MAX_IMAGE_BYTES:
        raise forms.ValidationError('Image must be 5 MB or smaller.')
    try:
        img = Image.open(upload)
        img.verify()
    except (UnidentifiedImageError, OSError, SyntaxError):
        raise forms.ValidationError('Upload a valid JPG, PNG, WEBP or GIF image.')
    if img.format not in IMAGE_FORMATS:
        raise forms.ValidationError('Upload a valid JPG, PNG, WEBP or GIF image.')
    upload.seek(0)
    upload.image_ext = IMAGE_FORMATS[img.format]
    return upload


def save_image(upload, folder):
    """Save a validated upload under media/<folder>/ with a random name.
    Returns the path stored in the database, e.g. 'products/ab12....jpg'."""
    name = f"{uuid.uuid4().hex}.{upload.image_ext}"
    dest_dir = os.path.join(settings.MEDIA_ROOT, folder)
    os.makedirs(dest_dir, exist_ok=True)
    with open(os.path.join(dest_dir, name), 'wb') as out:
        for chunk in upload.chunks():
            out.write(chunk)
    return f"{folder}/{name}"


class ProductForm(forms.Form):
    name = forms.CharField(max_length=200)
    category_id = forms.TypedChoiceField(label='Product category', coerce=int, required=False, empty_value=None)
    animals = forms.TypedMultipleChoiceField(
        label='Animals', coerce=int, required=False,
        widget=forms.CheckboxSelectMultiple,
        help_text='Tick every animal this product is for. It shows up on each of those animal pages.',
    )
    old_price = forms.DecimalField(label='MRP (₹)', max_digits=10, decimal_places=2, min_value=Decimal('0'),
                                   required=False, help_text='Leave empty if there is no discount.')
    discount = forms.DecimalField(
        label='Discount (%)', max_digits=5, decimal_places=2, required=False,
        min_value=Decimal('0'), max_value=Decimal('99'),
        help_text='Type a % to fill the selling price from the MRP automatically.',
    )
    # Not required on its own: it can be worked out from MRP + Discount.
    price = forms.DecimalField(label='Selling price (₹)', max_digits=10, decimal_places=2,
                               min_value=Decimal('0'), required=False)
    description = forms.CharField(widget=forms.Textarea(attrs={'rows': 6}), required=False)
    image = forms.FileField(required=False, help_text='JPG, PNG, WEBP or GIF, up to 5 MB.')
    is_available = forms.BooleanField(label='Visible on the site', required=False, initial=True)
    is_featured = forms.BooleanField(label='Featured', required=False)
    is_bestseller = forms.BooleanField(label='Best seller', required=False)

    def __init__(self, *args, category_choices=(), animal_choices=(), **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['category_id'].choices = [('', 'No category')] + list(category_choices)
        self.fields['animals'].choices = list(animal_choices)
        self.fields['image'].widget.attrs['accept'] = 'image/jpeg,image/png,image/webp,image/gif'
        # Hooks for the live calculation script in product_form.html
        self.fields['old_price'].widget.attrs.update({'data-price-role': 'mrp', 'step': '0.01'})
        self.fields['discount'].widget.attrs.update({'data-price-role': 'discount', 'step': '0.01'})
        self.fields['price'].widget.attrs.update({'data-price-role': 'price', 'step': '0.01'})
        # When editing, show the current discount worked out from price and MRP.
        if not self.is_bound and self.initial.get('discount') is None:
            pct = discount_from(self.initial.get('price'), self.initial.get('old_price'))
            if pct is not None:
                self.initial['discount'] = pct

    def clean_image(self):
        upload = self.cleaned_data.get('image')
        return validate_image(upload) if upload else None

    def clean(self):
        cleaned = super().clean()
        mrp, pct = cleaned.get('old_price'), cleaned.get('discount')
        if pct is not None and pct > 0:
            if mrp is None:
                if 'old_price' not in self.errors:
                    self.add_error('old_price', 'Enter the MRP so the discount can be applied to it.')
            else:
                # The discount is the source of truth: price = MRP minus that %.
                cleaned['price'] = price_from(mrp, pct)
        elif pct == 0 and mrp is not None and cleaned.get('price') is None:
            cleaned['price'] = mrp
        price = cleaned.get('price')
        if price is None and 'price' not in self.errors:
            self.add_error('price', 'Enter a selling price, or an MRP with a discount %.')
        if price is not None and mrp is not None and mrp < price:
            self.add_error('old_price', 'MRP cannot be lower than the selling price.')
        return cleaned


def price_from(mrp, pct):
    """Selling price = MRP less pct%, to the paisa. 1109 at 5% -> 1053.55."""
    return (Decimal(mrp) * (Decimal(100) - Decimal(pct)) / Decimal(100)).quantize(
        Decimal('0.01'), rounding=ROUND_HALF_UP)


def discount_from(price, mrp):
    """Discount % (2 decimals, trailing zeros dropped) from price and MRP, or None."""
    if price is None or not mrp:
        return None
    price, mrp = Decimal(str(price)), Decimal(str(mrp))
    if mrp <= 0 or price >= mrp:
        return None
    pct = ((mrp - price) / mrp * 100).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)
    # 10.00 -> 10 (not normalize(), which would give '1E+1'); 9.77 stays 9.77
    return pct.quantize(Decimal('1')) if pct == pct.to_integral() else pct


class AnimalForm(forms.Form):
    name = forms.CharField(max_length=100)
    sort_order = forms.IntegerField(
        label='Position', initial=0, min_value=0, max_value=100000,
        help_text='Lower numbers come first on the home page.',
    )
    image = forms.FileField(required=False, help_text='JPG, PNG, WEBP or GIF, up to 5 MB.')

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['image'].widget.attrs['accept'] = 'image/jpeg,image/png,image/webp,image/gif'

    def clean_image(self):
        upload = self.cleaned_data.get('image')
        return validate_image(upload) if upload else None


class CategoryForm(forms.Form):
    name = forms.CharField(max_length=100)
    image = forms.FileField(required=False, help_text='JPG, PNG, WEBP or GIF, up to 5 MB.')

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['image'].widget.attrs['accept'] = 'image/jpeg,image/png,image/webp,image/gif'

    def clean_image(self):
        upload = self.cleaned_data.get('image')
        return validate_image(upload) if upload else None
