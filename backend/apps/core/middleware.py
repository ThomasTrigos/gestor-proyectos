import ipaddress
import threading
from django.conf import settings

_thread_locals = threading.local()


def _extraer_ip_segura(request):
    xff = request.META.get('HTTP_X_FORWARDED_FOR', '')
    candidato = xff.split(',')[0].strip() if xff else request.META.get('REMOTE_ADDR', '')
    if not candidato:
        return None
    try:
        return str(ipaddress.ip_address(candidato))
    except ValueError:
        return None


def get_current_user():
    return getattr(_thread_locals, 'user', None)


def get_current_ip():
    return getattr(_thread_locals, 'ip_address', None)


class CurrentUserMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        _thread_locals.user = request.user if hasattr(request, 'user') else None
        _thread_locals.ip_address = _extraer_ip_segura(request)
        try:
            response = self.get_response(request)
            return response
        finally:
            _thread_locals.user = None
            _thread_locals.ip_address = None


class SecurityHeadersMiddleware:
    """
    Middleware que inyecta encabezados de seguridad HTTP modernos recomendados por OWASP:
    - Content-Security-Policy (CSP)
    - Permissions-Policy
    - Referrer-Policy
    - Strict-Transport-Security (HSTS en conexiones seguras)
    """
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)

        # Content-Security-Policy restrictivo (sin unsafe-eval en producción)
        if 'Content-Security-Policy' not in response:
            script_src = "'self' 'unsafe-inline' 'unsafe-eval'" if settings.DEBUG else "'self' 'unsafe-inline'"
            response['Content-Security-Policy'] = (
                "default-src 'self'; "
                f"script-src {script_src}; "
                "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; "
                "font-src 'self' https://fonts.gstatic.com data:; "
                "img-src 'self' data: blob: https:; "
                "connect-src 'self' http://localhost:* http://127.0.0.1:* ws://localhost:* ws://127.0.0.1:* https://*.trycloudflare.com https://*.onrender.com; "
                "frame-ancestors 'none'; "
                "object-src 'none'; "
                "base-uri 'self';"
            )

        # Permissions-Policy para restringir APIs del navegador innecesarias
        if 'Permissions-Policy' not in response:
            response['Permissions-Policy'] = (
                "accelerometer=(), camera=(), geolocation=(), gyroscope=(), "
                "magnetometer=(), microphone=(), payment=(), usb=()"
            )

        # Referrer-Policy
        if 'Referrer-Policy' not in response:
            response['Referrer-Policy'] = 'strict-origin-when-cross-origin'

        # HSTS para HTTPS
        if request.is_secure() or not settings.DEBUG:
            if 'Strict-Transport-Security' not in response:
                response['Strict-Transport-Security'] = 'max-age=31536000; includeSubDomains; preload'

        return response
