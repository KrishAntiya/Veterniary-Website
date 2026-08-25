from .models import Cart

def cart_context(request):
    cart_item_count = 0
    if request.user.is_authenticated:
        cart = Cart.objects.filter(user=request.user).first()
    else:
        session_id = request.session.session_key
        if session_id:
            cart = Cart.objects.filter(session_id=session_id).first()
        else:
            cart = None
            
    if cart:
        cart_item_count = sum(item.quantity for item in cart.items.all())
        
    return {'cart_item_count': cart_item_count}
