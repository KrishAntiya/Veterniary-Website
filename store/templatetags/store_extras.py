"""Template helpers for the storefront.  Load with {% load store_extras %}."""
from decimal import Decimal, ROUND_HALF_UP

from django import template

register = template.Library()


def _prices(product):
    price, mrp = product.get('price'), product.get('old_price')
    if price is None or not mrp:
        return None, None
    price, mrp = Decimal(str(price)), Decimal(str(mrp))
    return (price, mrp) if mrp > price > 0 else (None, None)


@register.filter
def discount_percent(product):
    """Whole-number % off the MRP, e.g. ₹1001 vs MRP ₹1109 -> 10.
    Returns 0 when there is no real discount (no MRP, MRP <= price, or under 1%)."""
    price, mrp = _prices(product)
    if price is None:
        return 0
    pct = ((mrp - price) / mrp * 100).quantize(Decimal('1'), rounding=ROUND_HALF_UP)
    return int(pct)


@register.filter
def savings(product):
    """Rupees saved against the MRP (0 when there is no discount)."""
    price, mrp = _prices(product)
    return (mrp - price) if price is not None else 0
