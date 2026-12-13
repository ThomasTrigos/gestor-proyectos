"""
Servicio de Prevención de Intrusiones a Nivel Aplicación (estilo Fail2Ban de 2 niveles)
y gestión de instantáneas en caché para GeoIP + Jails persistentes en PostgreSQL (Neon).

Esquema anti-bloqueo accidental para oficinas y redes CGNAT:
- Nivel 1 (CUENTA_IP): Bloquea únicamente el par (IP + identificador) tras `max_intentos_cuenta`
  fallos en `ventana_observacion_minutos`, sin afectar a otros compañeros en la misma IP pública.
  Se limpia automáticamente a 0 apenas el usuario inicia sesión con éxito.
- Nivel 2 (IP_GLOBAL): Bloquea toda la IP tras `max_intentos_ip_global` fallos acumulados
  desde esa IP (ataque de fuerza bruta / credential stuffing).
- Honeypot (HONEYPOT): Baneo inmediato por 24 h si la IP escanea rutas trampa de bots
  (/.env, /wp-login.php, /phpmyadmin, /.git/config, etc.).
"""
import hashlib
import os
import uuid
from datetime import timedelta
from django.core.cache import cache, caches
from django.utils import timezone

from apps.core.models import AuditLog, BloqueoSeguridad, ConfiguracionSeguridad
from apps.core.services.geoip_service import (
    PAISES_CONO_SUR_DEFAULT,
    ip_en_lista_blanca,
    obtener_pais_ip,
    parsear_codigos_pais,
)

SNAPSHOT_CACHE_KEY = 'seguridad_perimetral_snapshot_v1'
SNAPSHOT_TTL_SECONDS = 15

RUTAS_HONEYPOT_EXACTAS = {
    '/.env',
    '/.env.local',
    '/.env.production',
    '/.git/config',
    '/.git/head',
    '/wp-login.php',
    '/xmlrpc.php',
    '/phpmyadmin',
    '/phpmyadmin/index.php',
    '/pma',
    '/adminer.php',
    '/actuator/env',
}

RUTAS_HONEYPOT_PREFIJOS = (
    '/wp-admin/',
    '/wp-content/',
    '/wp-includes/',
    '/vendor/phpunit/',
    '/boaform/',
    '/cgi-bin/',
)


def _fast_cache():
    try:
        return caches['throttles']
    except Exception:
        return cache


def _counter_key_cuenta(ip_str: str, identificador: str) -> str:
    raw = f"{ip_str.strip()}|{(identificador or '').strip().lower()}"
    digest = hashlib.sha256(raw.encode('utf-8')).hexdigest()[:32]
    return f"f2b_cnt_acct_{digest}"


def _counter_key_ip(ip_str: str) -> str:
    digest = hashlib.sha256(ip_str.strip().encode('utf-8')).hexdigest()[:32]
    return f"f2b_cnt_ip_{digest}"


def invalidar_cache_seguridad():
    """Invalida la instantánea en memoria RAM para aplicar cambios o desbloqueos de inmediato."""
    try:
        _fast_cache().delete(SNAPSHOT_CACHE_KEY)
    except Exception:
        pass


def obtener_o_crear_configuracion_seguridad() -> ConfiguracionSeguridad:
    """Obtiene el registro singleton de ConfiguracionSeguridad o lo inicializa con defaults seguros."""
    conf = ConfiguracionSeguridad.objects.first()
    if conf:
        return conf

    env_geo_raw = os.getenv('GEOIP_ENABLED', 'True').strip().lower()
    geoip_default = env_geo_raw not in ('false', '0', 'no', 'off')

    env_f2b_raw = os.getenv('FAIL2BAN_ENABLED', 'True').strip().lower()
    f2b_default = env_f2b_raw not in ('false', '0', 'no', 'off')

    env_paises = parsear_codigos_pais(os.getenv('GEOIP_ALLOWED_COUNTRIES', ''))
    paises_default = env_paises if env_paises else list(PAISES_CONO_SUR_DEFAULT)

    env_allowlist = os.getenv('GEOIP_ALLOWLIST_IPS', '').strip()

    conf = ConfiguracionSeguridad.objects.create(
        geoip_activo=geoip_default,
        paises_permitidos=paises_default,
        ips_lista_blanca=env_allowlist,
        fail2ban_activo=f2b_default,
    )
    return conf


def obtener_snapshot_seguridad() -> dict:
    """
    Retorna la configuración vigente y los bloqueos activos desde memoria RAM (`LocMemCache`, 0 consultas SQL),
    sincronizando contra PostgreSQL como máximo una vez cada 15 segundos o tras una invalidación.
    """
    fc = _fast_cache()
    snap = fc.get(SNAPSHOT_CACHE_KEY)
    if snap is not None:
        return snap

    now = timezone.now()
    try:
        conf = obtener_o_crear_configuracion_seguridad()
        # Marcar como inactivos los bloqueos cuyo tiempo ya venció
        BloqueoSeguridad.objects.filter(activo=True, expira_en__lte=now).update(activo=False)

        activos_qs = BloqueoSeguridad.objects.filter(activo=True, expira_en__gt=now)
        ip_bans = {}
        acct_bans = {}

        for b in activos_qs:
            info = {
                'id': str(b.id),
                'tipo': b.tipo,
                'ip_address': b.ip_address,
                'identificador': b.identificador,
                'pais': b.pais,
                'motivo': b.motivo,
                'intentos': b.intentos,
                'expira_en': b.expira_en,
            }
            if b.tipo in ('IP_GLOBAL', 'HONEYPOT') or not b.identificador:
                prev = ip_bans.get(b.ip_address)
                if not prev or b.expira_en > prev['expira_en']:
                    ip_bans[b.ip_address] = info
            else:
                key = f"{b.ip_address}|{b.identificador.strip().lower()}"
                prev = acct_bans.get(key)
                if not prev or b.expira_en > prev['expira_en']:
                    acct_bans[key] = info

        # Interruptores maestros de emergencia por variable de entorno en Render
        env_geo_override = os.getenv('GEOIP_ENABLED', '').strip().lower()
        geoip_efectivo = conf.geoip_activo and (env_geo_override not in ('false', '0', 'no', 'off'))

        env_f2b_override = os.getenv('FAIL2BAN_ENABLED', '').strip().lower()
        f2b_efectivo = conf.fail2ban_activo and (env_f2b_override not in ('false', '0', 'no', 'off'))

        paises = set(parsear_codigos_pais(conf.paises_permitidos) or PAISES_CONO_SUR_DEFAULT)

        snap = {
            'geoip_activo': geoip_efectivo,
            'paises_permitidos': paises,
            'ips_lista_blanca': conf.ips_lista_blanca or '',
            'fail2ban_activo': f2b_efectivo,
            'ventana_observacion_minutos': max(1, conf.ventana_observacion_minutos),
            'max_intentos_cuenta': max(2, conf.max_intentos_cuenta),
            'minutos_bloqueo_cuenta': max(1, conf.minutos_bloqueo_cuenta),
            'max_intentos_ip_global': max(3, conf.max_intentos_ip_global),
            'minutos_bloqueo_ip': max(1, conf.minutos_bloqueo_ip),
            'honeypot_activo': conf.honeypot_activo and f2b_efectivo,
            'ip_bans': ip_bans,
            'acct_bans': acct_bans,
        }
    except Exception:
        # Fallback seguro durante migraciones iniciales si la tabla aún no existe
        snap = {
            'geoip_activo': False,
            'paises_permitidos': set(PAISES_CONO_SUR_DEFAULT),
            'ips_lista_blanca': '',
            'fail2ban_activo': False,
            'ventana_observacion_minutos': 10,
            'max_intentos_cuenta': 8,
            'minutos_bloqueo_cuenta': 15,
            'max_intentos_ip_global': 20,
            'minutos_bloqueo_ip': 60,
            'honeypot_activo': False,
            'ip_bans': {},
            'acct_bans': {},
        }

    fc.set(SNAPSHOT_CACHE_KEY, snap, timeout=SNAPSHOT_TTL_SECONDS)
    return snap


def es_ruta_honeypot(path: str) -> bool:
    if not path:
        return False
    norm = path.strip().lower()
    if norm in RUTAS_HONEYPOT_EXACTAS:
        return True
    return any(norm.startswith(pref) for pref in RUTAS_HONEYPOT_PREFIJOS)


def _registrar_audit_seguridad(campo: str, valor_nuevo: str, ip_str: str, personal=None, registro_uuid=None):
    try:
        reg_id = registro_uuid or uuid.uuid5(uuid.NAMESPACE_OID, f"sec|{ip_str}|{campo}")
        AuditLog.objects.create(
            tabla='seguridad_perimetral',
            registro_id=reg_id,
            accion='CREAR' if 'bloqueo' in campo else 'MODIFICAR',
            campo=campo,
            valor_nuevo=valor_nuevo[:250],
            usuario_id=personal,
            ip_address=ip_str or None,
        )
    except Exception:
        pass


def registrar_evento_geoip_bloqueado(ip_str: str, pais: str, path: str):
    """Registra en AuditLog un intento rechazado por GeoIP como máximo 1 vez cada 10 min por IP."""
    if not ip_str:
        return
    fc = _fast_cache()
    throttle_key = f"geoip_audit_{ip_str}"
    if fc.get(throttle_key):
        return
    fc.set(throttle_key, 1, timeout=600)
    _registrar_audit_seguridad(
        campo='bloqueo_geoip',
        valor_nuevo=f"País bloqueado: {pais} | Ruta: {(path or '/')[:80]}",
        ip_str=ip_str,
    )


def verificar_bloqueo_login(ip_str: str, identificador: str) -> dict | None:
    """
    Comprueba si la IP o el par (IP + identificador) tiene un bloqueo Fail2Ban vigente.
    Retorna el diccionario del bloqueo activo o None si puede continuar.
    """
    if not ip_str:
        return None
    snap = obtener_snapshot_seguridad()
    if not snap['fail2ban_activo']:
        return None
    if ip_en_lista_blanca(ip_str, snap['ips_lista_blanca']):
        return None

    now = timezone.now()
    ban_ip = snap['ip_bans'].get(ip_str)
    if ban_ip and ban_ip['expira_en'] > now:
        return ban_ip

    if identificador:
        key = f"{ip_str}|{identificador.strip().lower()}"
        ban_acct = snap['acct_bans'].get(key)
        if ban_acct and ban_acct['expira_en'] > now:
            return ban_acct

    return None


def _incrementar_contador(cache_key: str, window_seconds: int) -> int:
    """Incrementa un contador en DatabaseCache / Redis con ventana fija."""
    try:
        actual = cache.get(cache_key)
        if actual is None:
            cache.set(cache_key, 1, timeout=window_seconds)
            return 1
        nuevo = int(actual) + 1
        cache.set(cache_key, nuevo, timeout=window_seconds)
        return nuevo
    except Exception:
        fc = _fast_cache()
        actual = fc.get(cache_key) or 0
        nuevo = int(actual) + 1
        fc.set(cache_key, nuevo, timeout=window_seconds)
        return nuevo


def limpiar_fallos_autenticacion(ip_str: str, identificador: str):
    """Limpia el contador de fallos de Nivel 1 tras un inicio de sesión legítimo exitoso."""
    if not ip_str or not identificador:
        return
    key_acct = _counter_key_cuenta(ip_str, identificador)
    try:
        cache.delete(key_acct)
    except Exception:
        pass
    try:
        _fast_cache().delete(key_acct)
    except Exception:
        pass


def registrar_fallo_autenticacion(
    ip_str: str,
    identificador: str,
    motivo: str = 'Intentos fallidos de inicio de sesión',
    cf_country: str = '',
) -> BloqueoSeguridad | None:
    """
    Contabiliza un intento fallido de autenticación y activa automáticamente:
    - Nivel 1 (CUENTA_IP) si alcanza `max_intentos_cuenta` para esa dupla (IP + Usuario).
    - Nivel 2 (IP_GLOBAL) si alcanza `max_intentos_ip_global` acumulados desde esa IP.
    """
    if not ip_str:
        return None

    snap = obtener_snapshot_seguridad()
    if not snap['fail2ban_activo']:
        return None
    if ip_en_lista_blanca(ip_str, snap['ips_lista_blanca']):
        return None

    ventana_seg = snap['ventana_observacion_minutos'] * 60
    ident_norm = (identificador or '').strip().lower()[:150]
    pais = obtener_pais_ip(ip_str, fallback_cf_country=cf_country)
    now = timezone.now()

    intentos_ip = _incrementar_contador(_counter_key_ip(ip_str), ventana_seg)
    intentos_cuenta = _incrementar_contador(_counter_key_cuenta(ip_str, ident_norm), ventana_seg) if ident_norm else 0

    bloqueo_creado = None

    # Evaluar primero Nivel 2 (IP Global por fuerza bruta masiva)
    if intentos_ip >= snap['max_intentos_ip_global']:
        expira = now + timedelta(minutes=snap['minutos_bloqueo_ip'])
        existente = BloqueoSeguridad.objects.filter(
            activo=True,
            tipo='IP_GLOBAL',
            ip_address=ip_str,
            expira_en__gt=now,
        ).first()
        if existente:
            existente.intentos = intentos_ip
            existente.expira_en = max(existente.expira_en, expira)
            existente.save(update_fields=['intentos', 'expira_en'])
            bloqueo_creado = existente
        else:
            bloqueo_creado = BloqueoSeguridad.objects.create(
                tipo='IP_GLOBAL',
                ip_address=ip_str,
                identificador='',
                pais=pais,
                motivo=f"Fuerza bruta detectada desde IP ({intentos_ip} fallos en {snap['ventana_observacion_minutos']} min)",
                intentos=intentos_ip,
                activo=True,
                expira_en=expira,
            )
            _registrar_audit_seguridad(
                campo='bloqueo_fail2ban_ip',
                valor_nuevo=f"IP {ip_str} ({pais}) bloqueada por {snap['minutos_bloqueo_ip']} min ({intentos_ip} fallos)",
                ip_str=ip_str,
                registro_uuid=bloqueo_creado.id,
            )
        invalidar_cache_seguridad()
        return bloqueo_creado

    # Evaluar Nivel 1 (Cuenta + IP sin afectar al resto de la oficina/CGNAT)
    if ident_norm and intentos_cuenta >= snap['max_intentos_cuenta']:
        expira = now + timedelta(minutes=snap['minutos_bloqueo_cuenta'])
        existente = BloqueoSeguridad.objects.filter(
            activo=True,
            tipo='CUENTA_IP',
            ip_address=ip_str,
            identificador=ident_norm,
            expira_en__gt=now,
        ).first()
        if existente:
            existente.intentos = intentos_cuenta
            existente.expira_en = max(existente.expira_en, expira)
            existente.save(update_fields=['intentos', 'expira_en'])
            bloqueo_creado = existente
        else:
            bloqueo_creado = BloqueoSeguridad.objects.create(
                tipo='CUENTA_IP',
                ip_address=ip_str,
                identificador=ident_norm,
                pais=pais,
                motivo=f"{motivo} ({intentos_cuenta} intentos fallidos)",
                intentos=intentos_cuenta,
                activo=True,
                expira_en=expira,
            )
            _registrar_audit_seguridad(
                campo='bloqueo_fail2ban_cuenta',
                valor_nuevo=f"Cuenta '{ident_norm}' desde IP {ip_str} ({pais}) bloqueada por {snap['minutos_bloqueo_cuenta']} min",
                ip_str=ip_str,
                registro_uuid=bloqueo_creado.id,
            )
        invalidar_cache_seguridad()

    return bloqueo_creado


def registrar_bloqueo_honeypot(ip_str: str, ruta: str, cf_country: str = '') -> BloqueoSeguridad | None:
    """Banea inmediatamente por 24 horas una IP que golpea rutas trampa de escáneres de vulnerabilidades."""
    if not ip_str:
        return None
    snap = obtener_snapshot_seguridad()
    if not snap['honeypot_activo']:
        return None
    if ip_en_lista_blanca(ip_str, snap['ips_lista_blanca']):
        return None

    now = timezone.now()
    pais = obtener_pais_ip(ip_str, fallback_cf_country=cf_country)
    expira = now + timedelta(hours=24)

    existente = BloqueoSeguridad.objects.filter(
        activo=True,
        ip_address=ip_str,
        tipo__in=('HONEYPOT', 'IP_GLOBAL'),
        expira_en__gt=now,
    ).first()
    if existente:
        existente.intentos += 1
        existente.expira_en = max(existente.expira_en, expira)
        existente.save(update_fields=['intentos', 'expira_en'])
        bloqueo = existente
    else:
        bloqueo = BloqueoSeguridad.objects.create(
            tipo='HONEYPOT',
            ip_address=ip_str,
            identificador='',
            pais=pais,
            motivo=f"Escaneo automatizado de ruta trampa: {(ruta or '/')[:100]}",
            intentos=1,
            activo=True,
            expira_en=expira,
        )
        _registrar_audit_seguridad(
            campo='bloqueo_honeypot',
            valor_nuevo=f"IP {ip_str} ({pais}) bloqueada 24 h por escaneo de {(ruta or '/')[:80]}",
            ip_str=ip_str,
            registro_uuid=bloqueo.id,
        )

    invalidar_cache_seguridad()
    return bloqueo


def desbloquear_registro(bloqueo: BloqueoSeguridad, personal=None) -> BloqueoSeguridad:
    """Desbloquea en un clic una IP o cuenta, reseteando sus contadores de fallos y la caché en memoria."""
    now = timezone.now()
    bloqueo.activo = False
    bloqueo.desbloqueado_en = now
    bloqueo.desbloqueado_por = personal
    bloqueo.save(update_fields=['activo', 'desbloqueado_en', 'desbloqueado_por'])

    # Limpiar contadores acumulados para que el usuario o IP pueda operar de inmediato
    try:
        cache.delete(_counter_key_ip(bloqueo.ip_address))
        _fast_cache().delete(_counter_key_ip(bloqueo.ip_address))
        if bloqueo.identificador:
            cache.delete(_counter_key_cuenta(bloqueo.ip_address, bloqueo.identificador))
            _fast_cache().delete(_counter_key_cuenta(bloqueo.ip_address, bloqueo.identificador))
    except Exception:
        pass

    invalidar_cache_seguridad()
    target = f"{bloqueo.ip_address} ({bloqueo.identificador})" if bloqueo.identificador else bloqueo.ip_address
    _registrar_audit_seguridad(
        campo='desbloqueo_manual',
        valor_nuevo=f"Desbloqueado manualmente: {target}",
        ip_str=bloqueo.ip_address,
        personal=personal,
        registro_uuid=bloqueo.id,
    )
    return bloqueo


def desbloquear_todos_activos(personal=None) -> int:
    """Desbloquea masivamente todas las celdas activas y limpia los contadores."""
    now = timezone.now()
    activos = list(BloqueoSeguridad.objects.filter(activo=True))
    total = len(activos)
    if not total:
        invalidar_cache_seguridad()
        return 0

    for b in activos:
        try:
            cache.delete(_counter_key_ip(b.ip_address))
            _fast_cache().delete(_counter_key_ip(b.ip_address))
            if b.identificador:
                cache.delete(_counter_key_cuenta(b.ip_address, b.identificador))
                _fast_cache().delete(_counter_key_cuenta(b.ip_address, b.identificador))
        except Exception:
            pass

    BloqueoSeguridad.objects.filter(activo=True).update(
        activo=False,
        desbloqueado_en=now,
        desbloqueado_por=personal,
    )
    invalidar_cache_seguridad()
    _registrar_audit_seguridad(
        campo='desbloqueo_masivo',
        valor_nuevo=f"Se desbloquearon manualmente {total} registro(s) activos",
        ip_str='',
        personal=personal,
    )
    return total
