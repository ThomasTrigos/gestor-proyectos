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


class SecurityPerimeterMiddleware:
    """
    Capa de Defensa Perimetral en Tiempo Real:
    1. Filtro GeoIP configurable (por defecto Cono Sur: AR, UY, CL, PY, BO), eximiendo /api/health/,
       preflights OPTIONS, redes privadas/locales y la lista blanca administrativa.
    2. Verificación instantánea de IPs baneadas globalmente por el motor Fail2Ban (IP_GLOBAL / HONEYPOT / MANUAL).
    3. Detección proactiva de rutas trampa (Honeypots) típicas de bots y escáneres (/.env, /wp-login.php, etc.).
    """
    RUTAS_EXENTAS_PREFIJOS = (
        '/api/health',
    )

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if request.method == 'OPTIONS':
            return self.get_response(request)

        path_clean = (request.path or '/').rstrip('/') or '/'
        if any(path_clean == pref or path_clean.startswith(pref + '/') for pref in self.RUTAS_EXENTAS_PREFIJOS):
            return self.get_response(request)

        client_ip = _extraer_ip_segura(request) or ''
        cf_country = request.META.get('HTTP_CF_IPCOUNTRY', '')

        from django.http import JsonResponse
        from django.utils import timezone
        from apps.core.services.geoip_service import (
            es_ip_privada_o_local,
            ip_en_lista_blanca,
            obtener_nombre_pais,
            obtener_pais_ip,
        )
        from apps.core.services.security_jail_service import (
            es_ruta_honeypot,
            obtener_snapshot_seguridad,
            registrar_bloqueo_honeypot,
            registrar_evento_geoip_bloqueado,
        )

        snap = obtener_snapshot_seguridad()

        # Lista blanca administrativa exime tanto de GeoIP como de Fail2Ban
        if client_ip and ip_en_lista_blanca(client_ip, snap['ips_lista_blanca']):
            return self.get_response(request)

        # 1. Evaluación GeoIP (solo sobre IPs públicas globales)
        if snap['geoip_activo'] and client_ip and not es_ip_privada_o_local(client_ip):
            pais = obtener_pais_ip(client_ip, fallback_cf_country=cf_country)
            if pais not in snap['paises_permitidos']:
                registrar_evento_geoip_bloqueado(client_ip, pais, request.path)
                nombre_pais = obtener_nombre_pais(pais)
                return JsonResponse(
                    {
                        'error': (
                            f'Acceso restringido por política geográfica regional '
                            f'(ubicación detectada: {nombre_pais} [{pais}]).'
                        ),
                        'code': 'geoip_blocked',
                        'country': pais,
                    },
                    status=403,
                )

        # 2. Evaluación de Baneo Global de IP (Fail2Ban Nivel 2 / Honeypot / Manual)
        if snap['fail2ban_activo'] and client_ip:
            ban_ip = snap['ip_bans'].get(client_ip)
            now = timezone.now()
            if ban_ip and ban_ip['expira_en'] > now:
                minutos = max(1, int((ban_ip['expira_en'] - now).total_seconds() // 60) + 1)
                return JsonResponse(
                    {
                        'error': (
                            f'Su dirección IP ({client_ip}) se encuentra bloqueada temporalmente '
                            f'por actividad sospechosa ({minutos} min restantes).'
                        ),
                        'code': 'ip_banned',
                        'expira_en': ban_ip['expira_en'].isoformat(),
                    },
                    status=403,
                )

        # 3. Evaluación de Rutas Trampa (Honeypot contra escáneres automatizados)
        if snap['honeypot_activo'] and client_ip and es_ruta_honeypot(request.path):
            registrar_bloqueo_honeypot(client_ip, request.path, cf_country=cf_country)
            return JsonResponse(
                {
                    'error': 'Acceso bloqueado por detección de escaneo automatizado.',
                    'code': 'honeypot_banned',
                },
                status=403,
            )

        return self.get_response(request)

