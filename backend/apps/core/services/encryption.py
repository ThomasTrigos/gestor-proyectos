import base64
import hashlib
from django.conf import settings
from cryptography.fernet import Fernet, MultiFernet


def _derivar_clave_fernet(secreto_str: str) -> bytes:
    """
    Convierte una cadena arbitraria en una clave válida de 32 bytes urlsafe-base64 para Fernet.
    Si ya es una clave Fernet base64 válida, la conserva directamente.
    """
    raw = secreto_str.encode('utf-8')
    try:
        Fernet(raw)
        return raw
    except Exception:
        digest = hashlib.sha256(raw).digest()
        return base64.urlsafe_b64encode(digest)


def _obtener_multi_fernet() -> MultiFernet:
    """
    Construye una instancia MultiFernet donde EMAIL_ENCRYPTION_KEY (si está configurada)
    actúa como clave primaria de cifrado y SECRET_KEY permanece como clave de respaldo
    para descifrar secretos previos sin pérdida de datos ante rotaciones.
    """
    claves = []
    clave_dedicada = getattr(settings, 'EMAIL_ENCRYPTION_KEY', None)
    if clave_dedicada and str(clave_dedicada).strip():
        claves.append(Fernet(_derivar_clave_fernet(str(clave_dedicada).strip())))

    secreto_django = getattr(settings, 'SECRET_KEY', 'default-gestor-proyectos-secret-key')
    clave_respaldo = _derivar_clave_fernet(str(secreto_django))
    claves.append(Fernet(clave_respaldo))

    return MultiFernet(claves)


def cifrar_texto(texto: str) -> str:
    """
    Cifra un texto plano utilizando Fernet (AES-128-CBC + HMAC-SHA256).
    Devuelve la cadena cifrada en formato ASCII.
    """
    if not texto:
        return ""
    mf = _obtener_multi_fernet()
    cifrado_bytes = mf.encrypt(texto.encode('utf-8'))
    return cifrado_bytes.decode('ascii')


def descifrar_texto(texto_cifrado: str) -> str:
    """
    Descifra un texto cifrado con Fernet (probando clave dedicada y respaldo).
    Si ocurre un error o el texto está vacío, devuelve cadena vacía.
    """
    if not texto_cifrado:
        return ""
    try:
        mf = _obtener_multi_fernet()
        descifrado_bytes = mf.decrypt(texto_cifrado.encode('ascii'))
        return descifrado_bytes.decode('utf-8')
    except Exception:
        return ""
