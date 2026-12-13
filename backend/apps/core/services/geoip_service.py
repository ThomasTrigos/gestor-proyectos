"""
Servicio GeoIP offline de ultra-baja latencia (< 0.01 ms por consulta).

Utiliza la tabla binaria compacta `geoip_country_db.zlib` compilada a partir de
DB-IP Country Lite (https://db-ip.com, licencia Creative Commons Attribution 4.0 - CC BY 4.0),
cubriendo rangos globales IPv4 e IPv6 en memoria mediante `array` y búsqueda binaria `bisect`
sin llamadas HTTP externas ni llaves de API propietarias.
"""
import array
import bisect
import ipaddress
import os
import struct
import threading
import zlib
from pathlib import Path

PAISES_CONO_SUR_DEFAULT = ['AR', 'UY', 'CL', 'PY', 'BO']

NOMBRES_PAISES = {
    'AR': 'Argentina',
    'UY': 'Uruguay',
    'CL': 'Chile',
    'PY': 'Paraguay',
    'BO': 'Bolivia',
    'BR': 'Brasil',
    'PE': 'Perú',
    'CO': 'Colombia',
    'EC': 'Ecuador',
    'VE': 'Venezuela',
    'MX': 'México',
    'ES': 'España',
    'US': 'Estados Unidos',
    'CA': 'Canadá',
    'GB': 'Reino Unido',
    'DE': 'Alemania',
    'FR': 'Francia',
    'NL': 'Países Bajos',
    'IT': 'Italia',
    'PT': 'Portugal',
    'RU': 'Rusia',
    'CN': 'China',
    'IN': 'India',
    'JP': 'Japón',
    'KR': 'Corea del Sur',
    'SG': 'Singapur',
    'AU': 'Australia',
    'LOCAL': 'Red Local / Privada',
    'ZZ': 'Desconocido',
}

_DB_PATH = Path(__file__).resolve().parent.parent / 'data' / 'geoip_country_db.zlib'
_LOCK = threading.Lock()
_LOADED = False
_V4_STARTS = None
_V4_CODES = b''
_V6_STARTS = None
_V6_CODES = b''


def _ensure_loaded():
    global _LOADED, _V4_STARTS, _V4_CODES, _V6_STARTS, _V6_CODES
    if _LOADED:
        return
    with _LOCK:
        if _LOADED:
            return
        if not _DB_PATH.exists():
            _V4_STARTS = array.array('I')
            _V6_STARTS = array.array('Q')
            _LOADED = True
            return

        raw = zlib.decompress(_DB_PATH.read_bytes())
        magic, n4, n6 = struct.unpack_from('<4sII', raw, 0)
        if magic != b'GIP1':
            raise RuntimeError('Formato inválido en geoip_country_db.zlib')

        is_little_endian = struct.pack('<I', 1) == array.array('I', [1]).tobytes()
        offset = 12

        a4 = array.array('I')
        a4.frombytes(raw[offset : offset + n4 * 4])
        if not is_little_endian:
            a4.byteswap()
        offset += n4 * 4

        c4 = raw[offset : offset + n4 * 2]
        offset += n4 * 2

        a6 = array.array('Q')
        a6.frombytes(raw[offset : offset + n6 * 8])
        if not is_little_endian:
            a6.byteswap()
        offset += n6 * 8

        c6 = raw[offset : offset + n6 * 2]

        _V4_STARTS = a4
        _V4_CODES = c4
        _V6_STARTS = a6
        _V6_CODES = c6
        _LOADED = True


def es_ip_privada_o_local(ip_str: str) -> bool:
    """Devuelve True si la IP es loopback, LAN privada, link-local o bloque de test RFC 5737."""
    if not ip_str:
        return True
    try:
        ip_obj = ipaddress.ip_address(ip_str.strip())
        return not ip_obj.is_global
    except ValueError:
        return True


def parsear_codigos_pais(valor) -> list[str]:
    """Normaliza una lista o cadena separada por comas de códigos ISO-3166-1 alpha-2."""
    if isinstance(valor, str):
        partes = [p.strip().upper() for p in valor.replace(';', ',').split(',')]
    elif isinstance(valor, (list, tuple, set)):
        partes = [str(p).strip().upper() for p in valor]
    else:
        partes = []

    resultado = []
    vistos = set()
    for code in partes:
        if len(code) == 2 and code.isalpha() and code not in vistos:
            vistos.add(code)
            resultado.append(code)
    return resultado


def ip_en_lista_blanca(ip_str: str, texto_lista_blanca: str = '') -> bool:
    """Verifica si una IP coincide con alguna IP exacta o subred CIDR en la lista blanca."""
    if not ip_str:
        return False
    try:
        ip_obj = ipaddress.ip_address(ip_str.strip())
    except ValueError:
        return False

    env_extra = os.getenv('GEOIP_ALLOWLIST_IPS', '')
    combinado = f"{texto_lista_blanca or ''}\n{env_extra}"
    tokens = [
        tok.strip()
        for linea in combinado.splitlines()
        for tok in linea.replace(';', ',').split(',')
        if tok.strip() and not tok.strip().startswith('#')
    ]
    for token in tokens:
        try:
            if '/' in token:
                net = ipaddress.ip_network(token, strict=False)
                if ip_obj in net:
                    return True
            else:
                if ip_obj == ipaddress.ip_address(token):
                    return True
        except ValueError:
            continue
    return False


def obtener_pais_ip(ip_str: str, fallback_cf_country: str = '') -> str:
    """
    Resuelve el código de país ISO-3166-1 alpha-2 para una IP pública.
    Retorna 'LOCAL' para IPs no globales (loopback/LAN/test) o 'ZZ' si no se identifica.
    """
    if not ip_str:
        return 'LOCAL'
    try:
        ip_obj = ipaddress.ip_address(ip_str.strip())
    except ValueError:
        return 'ZZ'

    if not ip_obj.is_global:
        return 'LOCAL'

    _ensure_loaded()
    code = 'ZZ'
    if ip_obj.version == 4 and _V4_STARTS:
        idx = bisect.bisect_right(_V4_STARTS, int(ip_obj)) - 1
        if idx >= 0:
            code = _V4_CODES[idx * 2 : idx * 2 + 2].decode('ascii', errors='ignore') or 'ZZ'
    elif ip_obj.version == 6 and _V6_STARTS:
        idx = bisect.bisect_right(_V6_STARTS, int(ip_obj) >> 64) - 1
        if idx >= 0:
            code = _V6_CODES[idx * 2 : idx * 2 + 2].decode('ascii', errors='ignore') or 'ZZ'

    if code == 'ZZ' and fallback_cf_country:
        cf = fallback_cf_country.strip().upper()
        if len(cf) == 2 and cf.isalpha() and cf != 'XX':
            return cf
    return code


def obtener_nombre_pais(codigo_iso: str) -> str:
    codigo = (codigo_iso or 'ZZ').strip().upper()
    return NOMBRES_PAISES.get(codigo, codigo)
