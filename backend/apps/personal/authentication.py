from rest_framework.authentication import BaseAuthentication
from rest_framework.exceptions import AuthenticationFailed, PermissionDenied
from rest_framework_simplejwt.authentication import JWTAuthentication
from rest_framework_simplejwt.exceptions import InvalidToken
from rest_framework_simplejwt.settings import api_settings
from django.core.cache import cache
from .models import Personal
import uuid

class CookieJWTAuthentication(JWTAuthentication):
    """
    Autenticación JWT que soporta lectura tanto del encabezado HTTP Authorization: Bearer <token>
    como de cookies HttpOnly seguras ('access_token').
    Verifica además revocación inmediata por cierre de sesión (blacklist de access token)
    y precarga la ficha Personal con select_related en una única consulta SQL.
    """
    def get_user(self, validated_token):
        try:
            user_id = validated_token[api_settings.USER_ID_CLAIM]
        except KeyError:
            raise InvalidToken('El token no contiene identificador de usuario válido.')

        try:
            user = self.user_model.objects.select_related('personal').get(**{api_settings.USER_ID_FIELD: user_id})
        except self.user_model.DoesNotExist:
            raise AuthenticationFailed('Usuario no encontrado.', code='user_not_found')

        if not user.is_active:
            raise AuthenticationFailed('Usuario inactivo.', code='user_inactive')

        return user

    def authenticate(self, request):
        header = self.get_header(request)
        if header is not None:
            raw_token = self.get_raw_token(header)
        else:
            raw_token = request.COOKIES.get('access_token')

        if raw_token is None:
            return None

        if isinstance(raw_token, str):
            raw_token = raw_token.encode('utf-8')

        validated_token = self.get_validated_token(raw_token)

        # Verificar revocación inmediata de access token post-logout
        jti = validated_token.get('jti')
        if jti and cache.get(f"revoked_access_{jti}"):
            raise AuthenticationFailed('La sesión ha sido cerrada y el token ha sido revocado.', code='token_revoked')

        user = self.get_user(validated_token)
        personal = getattr(user, 'personal', None)
        if personal is not None and not personal.activo:
            raise AuthenticationFailed('La cuenta del personal se encuentra desactivada.', code='user_inactive')

        # Si el miembro tiene una contraseña temporal pendiente de cambio en primer ingreso,
        # solo puede invocar el cambio de contraseña, consulta de perfil o cierre de sesión.
        if personal is not None and getattr(personal, 'debe_cambiar_password', False):
            path_norm = (request.path or '').rstrip('/')
            rutas_permitidas = (
                '/api/personal/cambiar_password',
                '/api/personal/mi_perfil',
                '/api/auth/logout',
                '/api/token/refresh',
            )
            if not any(path_norm == ruta for ruta in rutas_permitidas):
                raise PermissionDenied({
                    'error': 'Por seguridad debes cambiar tu contraseña temporal de un solo uso antes de operar en el sistema.',
                    'detail': 'Por seguridad debes cambiar tu contraseña temporal de un solo uso antes de operar en el sistema.',
                    'code': 'password_change_required',
                })

        return user, validated_token


class TokenConfirmacionAuthentication(BaseAuthentication):
    def authenticate(self, request):
        token = request.query_params.get('token')
        if not token:
            return None
        try:
            val = uuid.UUID(token)
            personal = Personal.objects.get(token_confirmacion=val)
            return (personal, None)
        except (ValueError, Personal.DoesNotExist):
            raise AuthenticationFailed('Token inválido')
