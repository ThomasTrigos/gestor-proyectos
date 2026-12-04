from django.core.cache import caches
from rest_framework.throttling import AnonRateThrottle, UserRateThrottle


class FastAnonRateThrottle(AnonRateThrottle):
    """
    Usa caché en memoria RAM para el control general de tasa de lectura/navegación,
    evitando 6 consultas SQL de escritura contra PostgreSQL remoto en cada petición HTTP.
    Los endpoints críticos de login mantienen su propio throttle persistente en base de datos.
    """
    @property
    def cache(self):
        return caches['throttles']


class FastUserRateThrottle(UserRateThrottle):
    @property
    def cache(self):
        return caches['throttles']
