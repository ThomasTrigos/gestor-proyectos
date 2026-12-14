from datetime import timedelta
from rest_framework import viewsets, status
from rest_framework.views import APIView
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.permissions import AllowAny, IsAuthenticated
from django.contrib.auth.models import User
from django.db.models import Q
from django.utils import timezone
from django.conf import settings
from rest_framework_simplejwt.tokens import RefreshToken, AccessToken
from rest_framework.throttling import ScopedRateThrottle
from django.core.cache import cache

from .models import Personal, Invitacion
from .throttling import LoginIdentifierRateThrottle
from .serializers import (
    PersonalSerializer, PersonalListSerializer,
    InvitacionSerializer, CompletarRegistroSerializer
)
from apps.personal.permissions import EsRRHH, EsRRHHoGerente
from apps.core.services.email_service import (
    enviar_email_credenciales_iniciales,
    enviar_email_invitacion,
    enviar_email_invitacion_detallado,
)


class LoginView(APIView):
    # Endpoint público: no debe autenticar tokens/cookies previos (un token vencido causaba 401 falso)
    authentication_classes = []
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle, LoginIdentifierRateThrottle]
    throttle_scope = 'auth_login'

    CLAVES_ANTERIORES_RETIRADAS = {
        'AdminPassword2026!',
        'RrhhPassword2026!',
        'GerentePassword2026!',
        'EmpleadoPassword2026!',
    }
    CUENTAS_DEMO_INICIALES = {
        'admin',
        'rrhh',
        'gerente',
        'pedro.dev',
        'lucia.dev',
        'tomas.dev',
    }

    def post(self, request):
        identificador = (
            request.data.get('identificador')
            or request.data.get('username')
            or request.data.get('email')
            or ''
        ).strip()
        password = request.data.get('password', '')
        if not isinstance(password, str):
            password = str(password or '')

        if not identificador or not password:
            return Response(
                {'error': 'Debe ingresar un usuario o correo electrónico y la contraseña.'},
                status=status.HTTP_400_BAD_REQUEST
            )

        from apps.core.middleware import _extraer_ip_segura
        from apps.core.services.security_jail_service import (
            limpiar_fallos_autenticacion,
            registrar_fallo_autenticacion,
            verificar_bloqueo_login,
        )

        client_ip = _extraer_ip_segura(request) or ''
        cf_country = request.META.get('HTTP_CF_IPCOUNTRY', '')

        # Verificar bloqueo Fail2Ban activo ANTES de ejecutar hashing PBKDF2 costoso
        bloqueo_activo = verificar_bloqueo_login(client_ip, identificador)
        if bloqueo_activo:
            minutos_rest = max(1, int((bloqueo_activo['expira_en'] - timezone.now()).total_seconds() // 60) + 1)
            return Response(
                {
                    'error': (
                        f'Acceso bloqueado temporalmente por seguridad tras múltiples intentos fallidos '
                        f'({minutos_rest} min restantes). Un administrador o RRHH puede desbloquearlo en un clic '
                        f'desde Auditoría > Seguridad Perimetral.'
                    ),
                    'code': 'fail2ban_locked',
                    'expira_en': bloqueo_activo['expira_en'].isoformat(),
                },
                status=status.HTTP_429_TOO_MANY_REQUESTS
            )

        # Auto-inicialización segura: si la instancia acaba de crearse con BD vacía (0 usuarios),
        # crea las 6 cuentas iniciales de forma no destructiva antes de validar el login.
        if not User.objects.exists():
            try:
                from django.core.management import call_command
                call_command('ensure_initial_users', verbosity=0)
            except Exception:
                pass

        # Buscar usuario por nombre de usuario (username) o por correo electrónico (email)
        user = User.objects.filter(
            Q(username__iexact=identificador) | Q(email__iexact=identificador)
        ).first()

        password_valida = bool(user and user.check_password(password))
        # Tolerar espacios o saltos de línea invisibles arrastrados al copiar y pegar credenciales
        if not password_valida and user and password != password.strip() and password.strip():
            password_valida = user.check_password(password.strip())

        if not user or not password_valida:
            try:
                import uuid
                from apps.core.models import AuditLog
                from apps.core.middleware import get_current_ip
                target_personal = getattr(user, 'personal', None) if user else None
                reg_id = target_personal.id if target_personal else uuid.uuid5(uuid.NAMESPACE_OID, identificador.lower())
                AuditLog.objects.create(
                    tabla='auth_login',
                    registro_id=reg_id,
                    accion='MODIFICAR',
                    campo='intento_login_fallido',
                    valor_nuevo=identificador[:100],
                    usuario_id=target_personal,
                    ip_address=get_current_ip() or client_ip or None,
                )
            except Exception:
                pass

            bloqueo_nuevo = registrar_fallo_autenticacion(
                client_ip,
                identificador,
                motivo='Intentos fallidos de inicio de sesión',
                cf_country=cf_country,
            )
            if bloqueo_nuevo:
                minutos_rest = max(1, int((bloqueo_nuevo.expira_en - timezone.now()).total_seconds() // 60) + 1)
                return Response(
                    {
                        'error': (
                            f'Se superó el límite de intentos fallidos y se activó un bloqueo preventivo '
                            f'por {minutos_rest} minutos. Un administrador de RRHH puede liberarlo desde Auditoría > Seguridad.'
                        ),
                        'code': 'fail2ban_locked',
                        'expira_en': bloqueo_nuevo.expira_en.isoformat(),
                    },
                    status=status.HTTP_429_TOO_MANY_REQUESTS
                )

            pwd_clean = password.strip()
            if user and pwd_clean and (
                user.check_password(password.swapcase())
                or user.check_password(pwd_clean.swapcase())
            ):
                return Response(
                    {
                        'error': (
                            'Credenciales inválidas: parece tener Bloq Mayús (Caps Lock) activado. '
                            'Desactívelo e intente nuevamente.'
                        )
                    },
                    status=status.HTTP_401_UNAUTHORIZED
                )

            if (
                user
                and user.username.lower() in self.CUENTAS_DEMO_INICIALES
                and (
                    pwd_clean in self.CLAVES_ANTERIORES_RETIRADAS
                    or pwd_clean.swapcase() in self.CLAVES_ANTERIORES_RETIRADAS
                )
            ):
                return Response(
                    {
                        'error': (
                            'Se detectó una contraseña de una versión anterior (posiblemente autocompletada por su navegador). '
                            'Utilice la contraseña actual unificada y verifique con el ícono del ojo qué texto envió el navegador.'
                        )
                    },
                    status=status.HTTP_401_UNAUTHORIZED
                )

            return Response(
                {'error': 'Credenciales inválidas. Verifique el usuario/email y la contraseña.'},
                status=status.HTTP_401_UNAUTHORIZED
            )

        personal_check = getattr(user, 'personal', None)
        if not user.is_active or (personal_check is not None and not personal_check.activo):
            return Response(
                {'error': 'La cuenta se encuentra a la espera de aprobación por Recursos Humanos o ha sido desactivada.'},
                status=status.HTTP_401_UNAUTHORIZED
            )

        # Limpiar contadores de fallos previos tras autenticación exitosa
        limpiar_fallos_autenticacion(client_ip, identificador)
        if user.username.lower() != identificador.lower():
            limpiar_fallos_autenticacion(client_ip, user.username)

        # Generar tokens JWT
        refresh = RefreshToken.for_user(user)
        access_token_str = str(refresh.access_token)
        refresh_token_str = str(refresh)

        # Obtener datos de Personal asociado
        personal = getattr(user, 'personal', None)
        if personal:
            user_data = {
                'id': str(personal.id),
                'email': personal.email,
                'nombre': personal.nombre,
                'apellido': personal.apellido,
                'telefono': personal.telefono or '',
                'cargo': personal.cargo or '',
                'rol': personal.rol,
                'username': user.username,
                'debe_cambiar_password': bool(personal.debe_cambiar_password),
            }
        else:
            rol = 'RRHH' if (user.is_staff or user.is_superuser) else 'GERENTE'
            user_data = {
                'id': str(user.id),
                'email': user.email or f"{user.username}@gestor.com",
                'nombre': user.first_name or user.username,
                'apellido': user.last_name or '',
                'telefono': '',
                'cargo': 'Directivo',
                'rol': rol,
                'username': user.username,
                'debe_cambiar_password': False,
            }

        response = Response({
            'access': access_token_str,
            'refresh': refresh_token_str,
            'user': user_data,
        })

        # Configurar Cookies HttpOnly Seguras (inmunes a extracción por scripts XSS)
        is_secure = not settings.DEBUG
        samesite_policy = 'None' if is_secure else 'Lax'
        response.set_cookie(
            'access_token',
            access_token_str,
            httponly=True,
            secure=is_secure,
            samesite=samesite_policy,
            max_age=10 * 60  # 10 minutos (coincidente con ACCESS_TOKEN_LIFETIME)
        )
        response.set_cookie(
            'refresh_token',
            refresh_token_str,
            httponly=True,
            secure=is_secure,
            samesite=samesite_policy,
            path='/api/auth/',
            max_age=7 * 24 * 3600  # 7 días
        )

        return response


class LogoutView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]

    def post(self, request):
        # 1. Invalidar el Refresh Token en blacklist permanente
        refresh_token = request.data.get('refresh') or request.COOKIES.get('refresh_token')
        if refresh_token:
            try:
                token = RefreshToken(refresh_token)
                token.blacklist()
            except Exception:
                pass

        # 2. Revocar inmediatamente el Access Token en caché durante su tiempo de vida remanente
        access_token = (
            request.data.get('access')
            or request.COOKIES.get('access_token')
            or request.META.get('HTTP_AUTHORIZATION', '').replace('Bearer ', '').strip()
        )
        if access_token:
            try:
                acc_token = AccessToken(access_token)
                jti = acc_token.get('jti')
                if jti:
                    cache.set(f"revoked_access_{jti}", True, timeout=600)
            except Exception:
                pass

        response = Response({'ok': True, 'mensaje': 'Sesión cerrada exitosamente.'})
        is_secure = not settings.DEBUG
        samesite_policy = 'None' if is_secure else 'Lax'
        response.delete_cookie('access_token', samesite=samesite_policy)
        response.delete_cookie('refresh_token', path='/api/auth/', samesite=samesite_policy)
        return response


def _generar_username_unico(nombre: str, apellido: str, email: str, preferido: str = '') -> str:
    import re
    import unicodedata

    def _limpiar(texto: str) -> str:
        norm = unicodedata.normalize('NFKD', texto or '').encode('ascii', 'ignore').decode('ascii')
        limpio = re.sub(r'[^a-zA-Z0-9._-]', '', norm.lower().replace(' ', '.'))
        return limpio.strip('._-')

    base = _limpiar(preferido)
    if not base and nombre and apellido:
        base = _limpiar(f"{nombre}.{apellido}")
    if not base and email:
        base = _limpiar(email.split('@')[0])
    if not base:
        base = 'usuario'
    base = base[:130]

    candidato = base
    contador = 1
    while User.objects.filter(username__iexact=candidato).exists():
        candidato = f"{base}{contador}"
        contador += 1
    return candidato


def _generar_clave_temporal() -> str:
    """Genera una contraseña temporal legible y segura (10 caracteres alfanuméricos sin caracteres confusos)."""
    import secrets
    alfabeto = 'ABCDEFGHJKLMNPQRSTUVWXYZabcdefghjkmnpqrstuvwxyz23456789'
    # Garantizar al menos 1 mayúscula, 1 minúscula y 1 dígito para cumplir política de complejidad
    chars = [
        secrets.choice('ABCDEFGHJKLMNPQRSTUVWXYZ'),
        secrets.choice('abcdefghjkmnpqrstuvwxyz'),
        secrets.choice('23456789'),
    ] + [secrets.choice(alfabeto) for _ in range(7)]
    secrets.SystemRandom().shuffle(chars)
    return ''.join(chars)


class PersonalViewSet(viewsets.ModelViewSet):
    queryset = Personal.objects.select_related('user').all().order_by('-created_at')
    permission_classes = [EsRRHHoGerente]
    filterset_fields = ['rol', 'activo']
    search_fields = ['nombre', 'apellido', 'email']
    
    def get_serializer_class(self):
        if self.action == 'list':
            return PersonalListSerializer
        return PersonalSerializer

    def get_permissions(self):
        if self.action in ['mi_perfil', 'cambiar_password']:
            return [IsAuthenticated()]
        if self.action in ['list', 'retrieve']:
            return [EsRRHHoGerente()]
        return [EsRRHH()]

    def create(self, request, *args, **kwargs):
        from django.db import transaction

        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        validated = dict(serializer.validated_data)
        username_req = validated.pop('username', '')
        pwd_req = (validated.pop('password_temporal', '') or '').strip()
        enviar_email = bool(validated.pop('enviar_email_credenciales', False))
        if not validated.get('fecha_ingreso'):
            validated['fecha_ingreso'] = timezone.localdate()

        password_temporal = pwd_req or _generar_clave_temporal()

        with transaction.atomic():
            username_final = _generar_username_unico(
                validated.get('nombre', ''),
                validated.get('apellido', ''),
                validated.get('email', ''),
                preferido=username_req,
            )
            user = User.objects.create_user(
                username=username_final,
                email=validated['email'],
                first_name=validated.get('nombre', ''),
                last_name=validated.get('apellido', ''),
                password=password_temporal,
                is_active=validated.get('activo', True),
            )
            personal = Personal.objects.create(
                user=user,
                debe_cambiar_password=True,
                **validated,
            )

        email_enviado = False
        email_error = None
        if enviar_email:
            email_enviado, email_error = enviar_email_credenciales_iniciales(
                personal,
                username=username_final,
                password_temporal=password_temporal,
                request=request,
            )

        data = dict(PersonalSerializer(personal, context={'request': request}).data)
        data['credenciales_iniciales'] = {
            'username': username_final,
            'password_temporal': password_temporal,
            'debe_cambiar_password': True,
            'email_enviado': email_enviado,
            'email_error': email_error,
        }
        headers = self.get_success_headers(data)
        return Response(data, status=status.HTTP_201_CREATED, headers=headers)

    @action(detail=True, methods=['post'], url_path='generar-clave-temporal')
    def generar_clave_temporal(self, request, pk=None):
        """
        Genera o regenera un usuario y contraseña temporal de un solo uso para un miembro existente,
        obligándolo a cambiarla en su próximo inicio de sesión.
        """
        from django.db import transaction

        personal = self.get_object()
        pwd_req = (request.data.get('password_temporal') or '').strip()
        if pwd_req and len(pwd_req) < 6:
            return Response(
                {'error': 'La contraseña temporal manual debe tener al menos 6 caracteres.'},
                status=status.HTTP_400_BAD_REQUEST,
            )
        password_temporal = pwd_req or _generar_clave_temporal()
        enviar_email = bool(request.data.get('enviar_email', False))

        with transaction.atomic():
            if not personal.user:
                username_final = _generar_username_unico(
                    personal.nombre,
                    personal.apellido,
                    personal.email,
                    preferido=request.data.get('username', ''),
                )
                user = User.objects.create_user(
                    username=username_final,
                    email=personal.email,
                    first_name=personal.nombre,
                    last_name=personal.apellido,
                    password=password_temporal,
                    is_active=personal.activo,
                )
                personal.user = user
            else:
                user = personal.user
                username_final = user.username
                user.set_password(password_temporal)
                user.is_active = personal.activo
                user.save(update_fields=['password', 'is_active'])

            personal.debe_cambiar_password = True
            personal.save(update_fields=['user', 'debe_cambiar_password'])

        email_enviado = False
        email_error = None
        if enviar_email:
            email_enviado, email_error = enviar_email_credenciales_iniciales(
                personal,
                username=username_final,
                password_temporal=password_temporal,
                request=request,
            )

        return Response({
            'ok': True,
            'username': username_final,
            'password_temporal': password_temporal,
            'debe_cambiar_password': True,
            'email_enviado': email_enviado,
            'email_error': email_error,
        })

    @action(detail=False, methods=['post'])
    def cambiar_password(self, request):
        """
        Permite a cualquier usuario autenticado actualizar su propia contraseña
        proporcionando su contraseña actual para validar su identidad.
        """
        user = request.user
        password_actual = request.data.get('password_actual', '').strip()
        password_nuevo = request.data.get('password_nuevo', '').strip()
        password_confirm = request.data.get('password_confirm', '').strip()

        if not password_actual or not password_nuevo or not password_confirm:
            return Response(
                {'error': 'Debe completar los tres campos: contraseña actual, nueva contraseña y su confirmación.'},
                status=status.HTTP_400_BAD_REQUEST
            )

        if not user.check_password(password_actual):
            return Response(
                {'error': 'La contraseña actual no es correcta. Verifique e intente nuevamente.'},
                status=status.HTTP_400_BAD_REQUEST
            )

        if password_nuevo != password_confirm:
            return Response(
                {'error': 'La nueva contraseña y su confirmación no coinciden.'},
                status=status.HTTP_400_BAD_REQUEST
            )

        if password_actual == password_nuevo:
            return Response(
                {'error': 'La nueva contraseña debe ser diferente a la contraseña actual.'},
                status=status.HTTP_400_BAD_REQUEST
            )

        from django.contrib.auth.password_validation import validate_password
        from django.core.exceptions import ValidationError as DjangoValidationError
        try:
            validate_password(password_nuevo, user=user)
        except DjangoValidationError as e:
            return Response(
                {'error': ' '.join(e.messages)},
                status=status.HTTP_400_BAD_REQUEST
            )

        user.set_password(password_nuevo)
        user.save()

        personal = getattr(user, 'personal', None)
        if personal and personal.debe_cambiar_password:
            personal.debe_cambiar_password = False
            personal.save(update_fields=['debe_cambiar_password'])

        # Revocar todos los RefreshTokens previos emitidos para este usuario
        try:
            from rest_framework_simplejwt.token_blacklist.models import OutstandingToken, BlacklistedToken
            for out_tok in OutstandingToken.objects.filter(user=user):
                BlacklistedToken.objects.get_or_create(token=out_tok)
        except Exception:
            pass

        # Emitir nuevo par de tokens para que la sesión web continúe sin interrupciones tras el cambio inicial
        nuevo_refresh = RefreshToken.for_user(user)
        nuevo_access_str = str(nuevo_refresh.access_token)
        nuevo_refresh_str = str(nuevo_refresh)

        # Registrar evento de seguridad en auditoría
        try:
            import uuid
            from apps.core.models import AuditLog
            from apps.core.middleware import get_current_ip
            AuditLog.objects.create(
                tabla='auth_user',
                registro_id=personal.id if personal else uuid.uuid5(uuid.NAMESPACE_OID, str(user.id)),
                accion='MODIFICAR',
                campo='password',
                valor_anterior='[PROTEGIDO]',
                valor_nuevo='[ACTUALIZADO]',
                usuario_id=personal,
                ip_address=get_current_ip(),
            )
        except Exception:
            pass

        response = Response({
            'ok': True,
            'debe_cambiar_password': False,
            'access': nuevo_access_str,
            'refresh': nuevo_refresh_str,
            'mensaje': 'Tu contraseña ha sido actualizada con éxito. Ya puedes operar normalmente en el sistema.'
        })
        is_secure = not settings.DEBUG
        samesite_policy = 'None' if is_secure else 'Lax'
        response.set_cookie(
            'access_token',
            nuevo_access_str,
            httponly=True,
            secure=is_secure,
            samesite=samesite_policy,
            max_age=10 * 60
        )
        response.set_cookie(
            'refresh_token',
            nuevo_refresh_str,
            httponly=True,
            secure=is_secure,
            samesite=samesite_policy,
            path='/api/auth/',
            max_age=7 * 24 * 3600
        )
        return response

    @action(detail=False, methods=['get', 'patch', 'put'])
    def mi_perfil(self, request):
        """
        Permite a cualquier usuario autenticado (de cualquier rol) consultar
        y actualizar sus medios de contacto (teléfono, email, datos personales).
        """
        user = request.user
        personal = getattr(user, 'personal', None)

        if request.method == 'GET':
            if personal:
                return Response(PersonalSerializer(personal).data)
            return Response({
                'id': str(user.id),
                'nombre': user.first_name or user.username,
                'apellido': user.last_name or '',
                'email': user.email,
                'telefono': '',
                'cargo': 'Directivo' if user.is_staff else 'Gerente',
                'rol': 'RRHH' if (user.is_staff or user.is_superuser) else 'GERENTE',
                'username': user.username,
            })

        # PATCH / PUT
        telefono = request.data.get('telefono')
        email = request.data.get('email')
        nombre = request.data.get('nombre')
        apellido = request.data.get('apellido')

        if personal:
            if telefono is not None:
                personal.telefono = telefono.strip()
            if email is not None and email.strip():
                nuevo_email = email.strip()
                if Personal.objects.filter(email__iexact=nuevo_email).exclude(id=personal.id).exists():
                    return Response({'error': 'El correo electrónico ingresado ya se encuentra registrado por otro usuario.'}, status=400)
                personal.email = nuevo_email
                user.email = nuevo_email
                user.save(update_fields=['email'])
            if nombre is not None and nombre.strip():
                personal.nombre = nombre.strip()
                user.first_name = nombre.strip()
                user.save(update_fields=['first_name'])
            if apellido is not None:
                personal.apellido = apellido.strip()
                user.last_name = apellido.strip()
                user.save(update_fields=['last_name'])
            personal.save()

            user_data = {
                'id': str(personal.id),
                'email': personal.email,
                'nombre': personal.nombre,
                'apellido': personal.apellido,
                'telefono': personal.telefono,
                'cargo': personal.cargo,
                'rol': personal.rol,
                'username': user.username,
            }
            return Response({
                'ok': True,
                'mensaje': 'Medios de contacto y datos de perfil actualizados exitosamente.',
                'user': user_data,
                'personal': PersonalSerializer(personal).data
            })
        else:
            if email is not None and email.strip():
                user.email = email.strip()
            if nombre is not None and nombre.strip():
                user.first_name = nombre.strip()
            if apellido is not None:
                user.last_name = apellido.strip()
            user.save()
            user_data = {
                'id': str(user.id),
                'email': user.email,
                'nombre': user.first_name or user.username,
                'apellido': user.last_name or '',
                'telefono': (telefono or '').strip(),
                'cargo': 'Directivo',
                'rol': 'RRHH' if (user.is_staff or user.is_superuser) else 'GERENTE',
                'username': user.username,
            }
            return Response({
                'ok': True,
                'mensaje': 'Datos de perfil actualizados exitosamente.',
                'user': user_data
            })


class InvitacionViewSet(viewsets.ModelViewSet):
    queryset = Invitacion.objects.all().order_by('-created_at')
    serializer_class = InvitacionSerializer
    permission_classes = [EsRRHHoGerente]
    filterset_fields = ['estado', 'rol']
    search_fields = ['email', 'nombre', 'apellido', 'cargo']

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        self.perform_create(serializer)
        headers = self.get_success_headers(serializer.data)
        data = dict(serializer.data)
        instancia = serializer.instance
        data['email_enviado'] = getattr(instancia, '_email_enviado', False)
        data['email_error'] = getattr(instancia, '_email_error', None)
        data['url_activacion'] = getattr(instancia, '_url_activacion', '')
        return Response(data, status=status.HTTP_201_CREATED, headers=headers)

    def perform_create(self, serializer):
        user = self.request.user
        personal = getattr(user, 'personal', None)

        rol_a_invitar = serializer.validated_data.get('rol', 'EMPLEADO')
        # Regla: RRHH solo puede invitar a Empleados; Gerente puede invitar a cualquiera
        if personal and personal.rol == 'RRHH' and rol_a_invitar in ['RRHH', 'GERENTE']:
            from rest_framework.exceptions import PermissionDenied
            raise PermissionDenied("Los usuarios de Recursos Humanos solo pueden invitar personal con rol EMPLEADO.")

        invitacion = serializer.save(creado_por=personal)
        enviado, error_msg, url_act = enviar_email_invitacion_detallado(invitacion, request=self.request)
        invitacion._email_enviado = enviado
        invitacion._email_error = error_msg
        invitacion._url_activacion = url_act

    @action(detail=True, methods=['post'])
    def reenviar(self, request, pk=None):
        invitacion = self.get_object()
        if invitacion.estado == 'APROBADO':
            return Response({'error': 'Esta invitación ya fue aceptada y el usuario está aprobado.'}, status=400)
        
        # Renovar vigencia a 48 horas a partir de ahora
        invitacion.fecha_expiracion = timezone.now() + timedelta(hours=48)
        invitacion.estado = 'PENDIENTE'
        invitacion.save(update_fields=['fecha_expiracion', 'estado'])

        enviado, error_msg, url_act = enviar_email_invitacion_detallado(invitacion, request=request)
        return Response({
            'ok': True,
            'email_enviado': enviado,
            'email_error': error_msg,
            'url_activacion': url_act,
            'mensaje': (
                f'Invitación reenviada exitosamente a {invitacion.email}. Vence en 48 horas.'
                if enviado
                else f'Se renovó la invitación por 48 horas, pero falló el envío por correo: {error_msg or "Sin configuración SMTP/API activa"}. Puedes copiar el enlace de activación manualmente.'
            )
        })

    @action(detail=True, methods=['post'])
    def revocar(self, request, pk=None):
        invitacion = self.get_object()
        if invitacion.estado == 'APROBADO':
            return Response({'error': 'No se puede revocar una invitación ya aprobada.'}, status=400)
        
        invitacion.estado = 'REVOCADA'
        invitacion.save(update_fields=['estado'])
        return Response({'ok': True, 'mensaje': 'Invitación revocada correctamente.'})

    @action(detail=True, methods=['post'])
    def aprobar(self, request, pk=None):
        """
        Aprobación formal por parte de RRHH o Gerente del usuario registrado.
        """
        invitacion = self.get_object()
        user_aprobador = request.user
        personal_aprobador = getattr(user_aprobador, 'personal', None)

        if not invitacion.personal_creado:
            return Response({'error': 'El usuario aún no ha completado el formulario de registro con su contraseña.'}, status=400)

        # Activar la ficha de Personal y el User de Django
        personal = invitacion.personal_creado
        personal.activo = True
        personal.save(update_fields=['activo'])

        if personal.user:
            personal.user.is_active = True
            personal.user.save(update_fields=['is_active'])

        invitacion.estado = 'APROBADO'
        invitacion.aprobado_por = personal_aprobador
        invitacion.fecha_aprobacion = timezone.now()
        invitacion.save(update_fields=['estado', 'aprobado_por', 'fecha_aprobacion'])

        return Response({
            'ok': True,
            'mensaje': f'El usuario {personal.nombre} {personal.apellido} ha sido formalmente aprobado y ya puede iniciar sesión en la plataforma.'
        })


class ValidarInvitacionView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = 'invitaciones_publicas'

    def get(self, request):
        token_str = request.query_params.get('token')
        if not token_str:
            return Response({'valido': False, 'error': 'Token de invitación no proporcionado.'}, status=400)

        try:
            invitacion = Invitacion.objects.get(token=token_str)
        except (Invitacion.DoesNotExist, ValueError):
            return Response({'valido': False, 'error': 'El enlace de invitación no es válido o no existe.'}, status=404)

        if invitacion.estado == 'APROBADO':
            return Response({
                'valido': False,
                'error': 'Esta invitación ya fue utilizada y la cuenta ya está activada. Puedes iniciar sesión normalmente.'
            }, status=400)

        if invitacion.estado == 'REVOCADA':
            return Response({
                'valido': False,
                'error': 'Esta invitación ha sido revocada por la administración.'
            }, status=400)

        if invitacion.esta_expirada():
            return Response({
                'valido': False,
                'expirada': True,
                'error': 'El enlace de invitación ha vencido (plazo límite de 48 horas superado). Solicita a Recursos Humanos que te reenvíen la invitación.'
            }, status=400)

        diff = invitacion.fecha_expiracion - timezone.now()
        horas_restantes = max(0, int(diff.total_seconds() // 3600))

        return Response({
            'valido': True,
            'email': invitacion.email,
            'nombre': invitacion.nombre,
            'apellido': invitacion.apellido,
            'cargo': invitacion.cargo,
            'rol': invitacion.rol,
            'rol_display': invitacion.get_rol_display(),
            'horas_restantes': horas_restantes,
            'fecha_expiracion': invitacion.fecha_expiracion
        })


class CompletarRegistroView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = 'invitaciones_publicas'

    def post(self, request):
        serializer = CompletarRegistroSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(serializer.errors, status=400)

        token = serializer.validated_data['token']
        password = serializer.validated_data['password']

        try:
            invitacion = Invitacion.objects.get(token=token)
        except (Invitacion.DoesNotExist, ValueError):
            return Response({'error': 'Invitación inválida.'}, status=404)

        if invitacion.estado == 'APROBADO':
            return Response({'error': 'Esta invitación ya fue completada anteriormente.'}, status=400)

        if invitacion.esta_expirada():
            return Response({'error': 'La invitación ha expirado.'}, status=400)

        # Generar username único a partir del email o nombre
        base_username = invitacion.email.split('@')[0]
        username = base_username
        contador = 1
        while User.objects.filter(username=username).exists():
            username = f"{base_username}{contador}"
            contador += 1

        # Crear User inactivo (a la espera de aprobación de RRHH)
        user = User.objects.create_user(
            username=username,
            email=invitacion.email,
            first_name=invitacion.nombre,
            last_name=invitacion.apellido,
            password=password,
            is_active=False # Inactivo hasta que RRHH lo apruebe
        )

        # Crear ficha de Personal
        personal = Personal.objects.create(
            user=user,
            nombre=invitacion.nombre,
            apellido=invitacion.apellido,
            email=invitacion.email,
            cargo=invitacion.cargo,
            rol=invitacion.rol,
            activo=False, # Inactivo hasta aprobación
            fecha_ingreso=timezone.now().date()
        )

        invitacion.personal_creado = personal
        invitacion.estado = 'REGISTRADO'
        invitacion.save(update_fields=['personal_creado', 'estado'])

        return Response({
            'ok': True,
            'mensaje': '¡Registro completado exitosamente! Tu cuenta ha sido creada y se encuentra pendiente de aprobación por el área de Recursos Humanos. Te notificaremos cuando puedas acceder.'
        })
