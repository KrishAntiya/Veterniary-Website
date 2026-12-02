"""Progressive Web App endpoints: manifest, service worker and offline page.

None of these touch the database, so they keep working when SQL Server is down.
Templates are rendered without the request on purpose: that skips the context
processors (nav_context, cart_context), which would query the database.
"""
from django.http import HttpResponse, JsonResponse
from django.template.loader import render_to_string
from django.templatetags.static import static

THEME_COLOR = '#1f8a4c'  # --primary-green in static/css/styles.css


def manifest(request):
    data = {
        'name': 'Swastik Pharma',
        'short_name': 'Swastik',
        'description': 'Genuine veterinary medicines and supplements for pets and livestock.',
        'id': '/',
        'start_url': '/?source=pwa',
        'scope': '/',
        'display': 'standalone',
        'orientation': 'portrait-primary',
        'theme_color': THEME_COLOR,
        'background_color': '#ffffff',
        'lang': 'en',
        'icons': [
            {'src': static('icons/icon-192.png'), 'sizes': '192x192', 'type': 'image/png', 'purpose': 'any'},
            {'src': static('icons/icon-512.png'), 'sizes': '512x512', 'type': 'image/png', 'purpose': 'any'},
            {'src': static('icons/maskable-512.png'), 'sizes': '512x512', 'type': 'image/png', 'purpose': 'maskable'},
        ],
    }
    return JsonResponse(data, content_type='application/manifest+json')


def service_worker(request):
    response = HttpResponse(render_to_string('pwa/sw.js'), content_type='application/javascript')
    # Browsers must re-check /sw.js on every load so a bumped CACHE name takes effect.
    response['Cache-Control'] = 'no-cache'
    response['Service-Worker-Allowed'] = '/'
    return response


def offline(request):
    return HttpResponse(render_to_string('offline.html'))
