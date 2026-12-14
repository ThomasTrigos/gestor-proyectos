import os
from django.conf import settings
from rest_framework import viewsets, status
from rest_framework.decorators import api_view, permission_classes, action
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from .models import (
    Adjunto,
    AuditLog,
    BloqueoSeguridad,
    ConfiguracionEmail,
    ConfiguracionIA,
    ConfiguracionSeguridad,
    Recordatorio,
)
from .serializers import (
    AdjuntoSerializer,
    AuditLogSerializer,
    BloqueoSeguridadSerializer,
    ConfiguracionEmailSerializer,
    ConfiguracionIASerializer,
    ConfiguracionSeguridadSerializer,
    RecordatorioSerializer,
)
from apps.personal.permissions import EsRRHH, EsRRHHoGerente, EsGerente
from apps.proyectos.models import Proyecto, EstadoProyecto
from apps.tareas.models import Tarea
from apps.reuniones.models import Reunion
from apps.financiacion.models import Financiacion, CuotaPago
from apps.personal.models import Personal
from apps.empresas.models import Empresa
from django.db.models import Count, Sum, Q, Subquery, OuterRef, F
from django.utils import timezone
from datetime import timedelta
from decimal import Decimal

class AdjuntoViewSet(viewsets.ModelViewSet):
    queryset = Adjunto.objects.all().order_by('-created_at')
    serializer_class = AdjuntoSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        qs = super().get_queryset()
        user = self.request.user
        if not user or not user.is_authenticated:
            return qs.none()
        if user.is_superuser or user.is_staff:
            return qs

        personal = getattr(user, 'personal', None)
        if not personal:
            return qs.none()
        if personal.rol in ['RRHH', 'GERENTE']:
            return qs

        proy_ids = list(
            Proyecto.objects.filter(
                Q(lider_proyecto=personal) | Q(equipo_asignaciones__personal=personal)
            ).values_list('id', flat=True)
        )
        tarea_ids = list(
            Tarea.objects.filter(
                Q(asignado_a=personal) | Q(proyecto_id__in=proy_ids)
            ).values_list('id', flat=True)
        )
        reunion_ids = list(
            Reunion.objects.filter(
                Q(participantes_internos__personal=personal) | Q(proyecto_id__in=proy_ids)
            ).values_list('id', flat=True)
        )
        allowed_object_ids = set(proy_ids) | set(tarea_ids) | set(reunion_ids)

        return qs.filter(Q(subido_por=personal) | Q(object_id__in=allowed_object_ids))

    def _verificar_propiedad_o_admin(self, instance):
        from rest_framework.exceptions import PermissionDenied
        user = self.request.user
        if user.is_superuser or user.is_staff:
            return
        personal = getattr(user, 'personal', None)
        if personal and (personal.rol in ['RRHH', 'GERENTE'] or instance.subido_por_id == personal.id):
            return
        raise PermissionDenied("No cuenta con permisos para modificar o eliminar este archivo adjunto.")

    def perform_create(self, serializer):
        personal = getattr(self.request.user, 'personal', None) if self.request.user.is_authenticated else None
        serializer.save(subido_por=personal)

    def perform_update(self, serializer):
        self._verificar_propiedad_o_admin(self.get_object())
        serializer.save()

    def perform_destroy(self, instance):
        self._verificar_propiedad_o_admin(instance)
        instance.delete()

class AuditLogViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = AuditLog.objects.select_related('usuario_id').order_by('-fecha')
    serializer_class = AuditLogSerializer
    permission_classes = [EsRRHHoGerente]
    filterset_fields = {
        'tabla': ['exact', 'icontains'],
        'registro_id': ['exact'],
        'usuario_id': ['exact'],
        'accion': ['exact'],
        'fecha': ['gte', 'lte']
    }

    def get_queryset(self):
        qs = super().get_queryset()
        fecha_desde = self.request.query_params.get('fecha_desde')
        fecha_hasta = self.request.query_params.get('fecha_hasta')
        if fecha_desde:
            qs = qs.filter(fecha__date__gte=fecha_desde)
        if fecha_hasta:
            qs = qs.filter(fecha__date__lte=fecha_hasta)
        return qs

class RecordatorioViewSet(viewsets.ModelViewSet):
    queryset = Recordatorio.objects.select_related('usuario').order_by('fecha', 'hora', '-created_at')
    serializer_class = RecordatorioSerializer
    permission_classes = [IsAuthenticated]
    filterset_fields = {
        'fecha': ['exact', 'gte', 'lte'],
        'completado': ['exact'],
        'prioridad': ['exact'],
    }

    def get_queryset(self):
        qs = super().get_queryset()
        user = self.request.user
        personal = getattr(user, 'personal', None) if user.is_authenticated else None
        if personal and personal.rol not in ['RRHH', 'GERENTE']:
            qs = qs.filter(usuario=personal)
        return qs

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = self.request.user
        personal = getattr(user, 'personal', None) if user.is_authenticated else None
        email_dest = serializer.validated_data.get('email_destino')
        if not email_dest:
            email_dest = personal.email if personal else (user.email if user.is_authenticated else None)
        recordatorio = serializer.save(usuario=personal, email_destino=email_dest)

        aviso_email = None
        if recordatorio.enviar_email_futuro:
            from .services.email_service import enviar_email_recordatorio
            from .models import ConfiguracionEmail
            tiene_smtp = ConfiguracionEmail.objects.filter(activo=True).exists()
            enviado = enviar_email_recordatorio(recordatorio)
            if not tiene_smtp:
                aviso_email = (
                    f"Nota guardada exitosamente. Aviso: Para que los correos lleguen a tu casilla ({email_dest}), "
                    "es necesario activar un servidor de correo saliente (Gmail, Outlook, Brevo, etc.) en Configuración > Config. Correo."
                )
            elif not enviado:
                aviso_email = (
                    f"Nota guardada, pero ocurrió un problema al entregar el correo a {email_dest}. "
                    "Verifique las credenciales SMTP en Configuración > Config. Correo."
                )

        headers = self.get_success_headers(serializer.data)
        data = dict(serializer.data)
        if aviso_email:
            data['aviso_email'] = aviso_email
        return Response(data, status=status.HTTP_201_CREATED, headers=headers)

    def _verificar_propiedad_recordatorio(self, instance):
        user = self.request.user
        if user and (user.is_superuser or user.is_staff):
            return
        personal = getattr(user, 'personal', None) if (user and user.is_authenticated) else None
        if personal and (personal.rol == 'RRHH' or instance.usuario_id == personal.id):
            return
        raise PermissionDenied("Solo puedes modificar o eliminar tus propios recordatorios y notas.")

    def perform_update(self, serializer):
        self._verificar_propiedad_recordatorio(self.get_object())
        serializer.save()

    def perform_destroy(self, instance):
        self._verificar_propiedad_recordatorio(instance)
        instance.delete()

    @action(detail=True, methods=['post'])
    def toggle_completado(self, request, pk=None):
        recordatorio = self.get_object()
        self._verificar_propiedad_recordatorio(recordatorio)
        recordatorio.completado = not recordatorio.completado
        recordatorio.save(update_fields=['completado'])
        return Response({'id': recordatorio.id, 'completado': recordatorio.completado})


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def calendario_eventos(request):
    """
    Endpoint unificado de alta velocidad para el Calendario de Actividades y Compromisos.
    Consolida en 1 única petición HTTP (en vez de 6) los eventos visibles respetando
    de forma estricta todos los permisos RBAC, aislamiento financiero, PHS y propiedad.
    """
    from apps.proyectos.serializers import ProyectoSerializer
    from apps.tareas.serializers import TareaSerializer
    from apps.reuniones.serializers import ReunionSerializer
    from apps.financiacion.serializers import FinanciacionSerializer
    from apps.personal.serializers import PersonalListSerializer

    user = request.user
    personal = getattr(user, 'personal', None)
    es_directivo = bool(
        user.is_superuser or user.is_staff or (personal and personal.rol in ['RRHH', 'GERENTE'])
    )

    if not es_directivo and not personal:
        return Response({
            'reuniones': [],
            'tareas': [],
            'recordatorios': [],
            'proyectos': [],
            'financiaciones': [],
            'personal': [],
        })

    # 1. Proyectos (precargados sin N+1 y con enmascaramiento RBAC en ProyectoSerializer)
    proyectos_qs = Proyecto.objects.select_related(
        'empresa', 'lider_proyecto', 'perfil_dia0'
    ).prefetch_related(
        'estados__cambiado_por', 'equipo_asignaciones__personal', 'snapshots'
    ).filter(
        eliminado=False,
        empresa__eliminado=False,
    ).order_by('-created_at')

    if not es_directivo:
        proyectos_qs = proyectos_qs.filter(
            Q(lider_proyecto=personal) | Q(equipo_asignaciones__personal=personal)
        ).distinct()

    # 2. Tareas (para EMPLEADO solo pendientes propias o de proyectos que lidera)
    tareas_qs = Tarea.objects.select_related(
        'proyecto__empresa', 'asignado_a', 'asignado_por', 'columna_kanban'
    ).filter(
        proyecto__eliminado=False,
        proyecto__empresa__eliminado=False,
    ).order_by('-created_at')

    if not es_directivo:
        tareas_qs = tareas_qs.filter(
            Q(asignado_a=personal) |
            Q(proyecto__lider_proyecto=personal) |
            Q(proyecto__equipo_asignaciones__personal=personal, proyecto__equipo_asignaciones__es_lider=True)
        ).exclude(estado__in=['COMPLETADA', 'CANCELADA']).distinct()

    # 3. Reuniones (para EMPLEADO solo pendientes en las que participa o lidera)
    reuniones_qs = Reunion.objects.select_related(
        'proyecto__empresa', 'creado_por'
    ).prefetch_related(
        'participantes_internos__personal', 'participantes_externos'
    ).filter(
        eliminado=False
    ).filter(
        Q(proyecto__isnull=True) | Q(proyecto__eliminado=False, proyecto__empresa__eliminado=False)
    ).order_by('-fecha_hora_inicio')

    if not es_directivo:
        reuniones_qs = reuniones_qs.filter(completada=False).filter(
            Q(proyecto__equipo_asignaciones__personal=personal) |
            Q(proyecto__lider_proyecto=personal) |
            Q(participantes_internos__personal=personal) |
            Q(creado_por=personal)
        ).distinct()

    # 4. Recordatorios (estrictamente propios para EMPLEADO)
    recordatorios_qs = Recordatorio.objects.select_related('usuario').order_by('fecha', 'hora', '-created_at')
    if not es_directivo:
        recordatorios_qs = recordatorios_qs.filter(usuario=personal)

    # 5. Financiación y Personal (exclusivos para RRHH y GERENTE)
    if es_directivo:
        financiaciones_qs = Financiacion.objects.select_related(
            'proyecto', 'empresa'
        ).prefetch_related('cuotas').filter(
            proyecto__eliminado=False,
            proyecto__empresa__eliminado=False,
        ).order_by('-created_at')
        personal_qs = Personal.objects.select_related('user').filter(activo=True).order_by('nombre', 'apellido')
        financiaciones_data = FinanciacionSerializer(financiaciones_qs, many=True, context={'request': request}).data
        personal_data = PersonalListSerializer(personal_qs, many=True, context={'request': request}).data
    else:
        financiaciones_data = []
        personal_data = []

    return Response({
        'reuniones': ReunionSerializer(reuniones_qs, many=True, context={'request': request}).data,
        'tareas': TareaSerializer(tareas_qs, many=True, context={'request': request}).data,
        'recordatorios': RecordatorioSerializer(recordatorios_qs, many=True, context={'request': request}).data,
        'proyectos': ProyectoSerializer(proyectos_qs, many=True, context={'request': request}).data,
        'financiaciones': financiaciones_data,
        'personal': personal_data,
    })


def _calc_proyectos_estado():
    latest_states = Proyecto.objects.filter(
        eliminado=False,
        empresa__eliminado=False,
    ).annotate(
        estado=Subquery(
            EstadoProyecto.objects.filter(proyecto=OuterRef('pk')).order_by('-fecha_cambio').values('estado')[:1]
        )
    ).values('estado').annotate(cantidad=Count('id'))
    return list(latest_states)


def _calc_tareas_programador():
    tareas = Personal.objects.filter(rol__in=['EMPLEADO', 'PROGRAMADOR']).annotate(
        total=Count('tareas_asignadas'),
        pendientes=Count('tareas_asignadas', filter=Q(tareas_asignadas__estado='PENDIENTE')),
        en_progreso=Count('tareas_asignadas', filter=Q(tareas_asignadas__estado='EN_PROGRESO')),
        completadas=Count('tareas_asignadas', filter=Q(tareas_asignadas__estado='COMPLETADA')),
    ).values('id', 'nombre', 'apellido', 'total', 'pendientes', 'en_progreso', 'completadas')
    data = []
    for t in tareas:
        t_dict = dict(t)
        t_dict['personal_id'] = str(t['id'])
        data.append(t_dict)
    return data


def _calc_resumen_financiero():
    """
    Calcula el resumen financiero agrupado por moneda con 2 consultas GROUP BY
    en lugar de consultar 3 veces por cada moneda.
    """
    acordado_por_moneda = {
        row['moneda']: (row['total'] or Decimal('0.00'))
        for row in Financiacion.objects.filter(
            proyecto__eliminado=False,
            proyecto__empresa__eliminado=False,
        ).values('moneda').annotate(total=Sum('monto_total'))
    }
    cuotas_por_moneda = {
        row['moneda']: {
            'cobrado': row['cobrado'] or Decimal('0.00'),
            'pendiente': row['pendiente'] or Decimal('0.00'),
        }
        for row in CuotaPago.objects.filter(
            financiacion__proyecto__eliminado=False,
            financiacion__proyecto__empresa__eliminado=False,
        ).values('moneda').annotate(
            cobrado=Sum('monto', filter=Q(estado='PAGADO')),
            pendiente=Sum(
                'monto',
                filter=Q(estado__in=['PENDIENTE', 'VENCIDO', 'EN_ESPERA', 'VERIFICANDOSE', 'IMPAGO']),
            ),
        )
    }

    monedas = set(acordado_por_moneda.keys()) | set(cuotas_por_moneda.keys())
    if not monedas:
        monedas = {'ARS'}

    monedas_ordenadas = sorted(list(monedas), key=lambda m: (0 if m == 'ARS' else (1 if m == 'USD' else 2), m))
    resultado = []
    for m in monedas_ordenadas:
        total_acordado = acordado_por_moneda.get(m, Decimal('0.00'))
        cuota_info = cuotas_por_moneda.get(m, {'cobrado': Decimal('0.00'), 'pendiente': Decimal('0.00')})
        total_cobrado = cuota_info['cobrado']
        total_pendiente = cuota_info['pendiente']

        if total_acordado > 0 and (total_cobrado + total_pendiente) == 0:
            total_pendiente = total_acordado

        divisor = total_acordado if total_acordado > 0 else (total_cobrado + total_pendiente)
        porcentaje_cobrado = round(float((total_cobrado / divisor) * 100), 1) if divisor > 0 else 0.0

        resultado.append({
            'moneda': m,
            'total_acordado': float(total_acordado),
            'total_cobrado': float(total_cobrado),
            'total_pendiente': float(total_pendiente),
            'porcentaje_cobrado': min(100.0, porcentaje_cobrado),
        })
    return resultado


def _calc_proximas_reuniones():
    reuniones = Reunion.objects.filter(
        fecha_hora_inicio__gte=timezone.now(),
        eliminado=False
    ).select_related('proyecto__empresa').order_by('fecha_hora_inicio')[:10]
    return [{
        'id': str(r.id),
        'titulo': r.titulo,
        'motivo': r.titulo,
        'fecha_hora': r.fecha_hora_inicio,
        'fecha_hora_inicio': r.fecha_hora_inicio,
        'modalidad': r.tipo_reunion,
        'proyecto_nombre': r.proyecto.nombre if r.proyecto else '-',
        'empresa_nombre': r.proyecto.empresa.razon_social if r.proyecto and r.proyecto.empresa else '-'
    } for r in reuniones]


def _calc_carga_trabajo():
    carga = Personal.objects.annotate(
        personal_id=F('id'),
        proyectos_activos=Count('proyectos_asignados', distinct=True),
        tareas_pendientes=Count('tareas_asignadas', filter=Q(tareas_asignadas__estado='PENDIENTE')),
        tareas_vencidas=Count('tareas_asignadas', filter=Q(tareas_asignadas__estado='PENDIENTE', tareas_asignadas__fecha_limite__lt=timezone.now().date())),
    ).values('id', 'personal_id', 'nombre', 'apellido', 'cargo', 'proyectos_activos', 'tareas_pendientes', 'tareas_vencidas')
    return list(carga)


def _calc_proyectos_por_vencer():
    hasta = timezone.now().date() + timedelta(days=30)
    desde = timezone.now().date()
    proyectos = Proyecto.objects.filter(
        fecha_fin_estimada__range=[desde, hasta],
        eliminado=False
    ).select_related('empresa').prefetch_related('estados')
    data = []
    for p in proyectos:
        dias = (p.fecha_fin_estimada - desde).days if p.fecha_fin_estimada else 0
        estado_obj = p.estados.first()
        data.append({
            'id': str(p.id),
            'nombre': p.nombre,
            'fecha_estimada_fin': p.fecha_fin_estimada,
            'dias_restantes': dias,
            'estado': estado_obj.estado if estado_obj else 'OPORTUNIDAD',
            'empresa_nombre': p.empresa.razon_social if p.empresa else '-'
        })
    return data


def _calc_resumen_general():
    proyectos_vigentes = Proyecto.objects.filter(eliminado=False, empresa__eliminado=False)
    total_proyectos = proyectos_vigentes.count()
    total_empresas = Empresa.objects.filter(eliminado=False).count()
    total_personal = Personal.objects.filter(activo=True).count()
    tareas_pendientes = Tarea.objects.filter(
        estado='PENDIENTE',
        proyecto__eliminado=False,
        proyecto__empresa__eliminado=False,
    ).count()

    proyectos_activos = proyectos_vigentes.annotate(
        latest_estado=Subquery(
            EstadoProyecto.objects.filter(proyecto=OuterRef('pk')).order_by('-fecha_cambio').values('estado')[:1]
        )
    ).filter(latest_estado='TRABAJANDO').count()

    return {
        'total_proyectos': total_proyectos,
        'proyectos_activos': proyectos_activos,
        'total_empresas': total_empresas,
        'total_personal': total_personal,
        'tareas_pendientes': tareas_pendientes,
    }


@api_view(['GET'])
@permission_classes([EsRRHHoGerente])
def metricas_proyectos_estado(request):
    return Response(_calc_proyectos_estado())


@api_view(['GET'])
@permission_classes([EsRRHHoGerente])
def metricas_tareas_programador(request):
    return Response(_calc_tareas_programador())


@api_view(['GET'])
@permission_classes([EsRRHHoGerente])
def metricas_resumen_financiero(request):
    """
    Calcula el resumen financiero agrupado por moneda para proyectos activos.
    """
    return Response(_calc_resumen_financiero())


@api_view(['GET'])
@permission_classes([EsRRHHoGerente])
def metricas_proximas_reuniones(request):
    return Response(_calc_proximas_reuniones())


@api_view(['GET'])
@permission_classes([EsRRHHoGerente])
def metricas_carga_trabajo(request):
    return Response(_calc_carga_trabajo())


@api_view(['GET'])
@permission_classes([EsRRHHoGerente])
def metricas_proyectos_por_vencer(request):
    return Response(_calc_proyectos_por_vencer())


@api_view(['GET'])
@permission_classes([EsRRHHoGerente])
def metricas_resumen_general(request):
    return Response(_calc_resumen_general())


@api_view(['GET'])
@permission_classes([EsRRHHoGerente])
def metricas_tablero_completo(request):
    """
    Endpoint unificado del Tablero Ejecutivo: consolida las 7 métricas en 1 única petición HTTP.
    """
    return Response({
        'resumen_general': _calc_resumen_general(),
        'proyectos_por_estado': _calc_proyectos_estado(),
        'tareas_por_programador': _calc_tareas_programador(),
        'resumen_financiero': _calc_resumen_financiero(),
        'proximas_reuniones': _calc_proximas_reuniones(),
        'carga_trabajo': _calc_carga_trabajo(),
        'proyectos_por_vencer': _calc_proyectos_por_vencer(),
    })


PUERTOS_SMTP_PERMITIDOS = {25, 465, 587, 2525}
PROVEEDORES_HTTP_API = {'BREVO_API', 'RESEND'}
HOSTS_HTTP_API_PERMITIDOS = {
    'BREVO_API': 'api.brevo.com',
    'RESEND': 'api.resend.com',
}


def validar_destino_smtp_seguro(host: str, port: int):
    return validar_destino_email_seguro(host, port, proveedor='OTRO')


def validar_destino_email_seguro(host: str, port: int, proveedor: str = 'OTRO'):
    """
    Previene ataques SSRF y escaneo de puertos internos validando que el puerto
    corresponda a SMTP estándar (o 443 exclusivamente para hosts oficiales de API HTTP)
    y que el host resuelva únicamente a IPs públicas globales.
    """
    import socket
    import ipaddress
    from django.conf import settings

    prov_norm = (proveedor or '').strip().upper()
    host_limpio = (host or '').strip()
    if prov_norm in PROVEEDORES_HTTP_API:
        host_limpio = HOSTS_HTTP_API_PERMITIDOS[prov_norm]
        return host_limpio, 443

    if not host_limpio:
        raise ValueError("El servidor SMTP (host) es obligatorio.")

    try:
        puerto_int = int(port)
    except (TypeError, ValueError):
        raise ValueError("El puerto SMTP debe ser un número entero válido.")

    if puerto_int not in PUERTOS_SMTP_PERMITIDOS:
        raise ValueError(f"Puerto SMTP no permitido. Use uno de los puertos estándar: {sorted(PUERTOS_SMTP_PERMITIDOS)}.")

    # Permitir localhost exclusivamente en entorno local de desarrollo (DEBUG=True)
    if settings.DEBUG and host_limpio.lower() in {'localhost', '127.0.0.1'}:
        return host_limpio, puerto_int

    # Si se ingresó una IP literal, validarla directamente antes de DNS
    try:
        ip_obj = ipaddress.ip_address(host_limpio)
        if not ip_obj.is_global:
            raise ValueError("Por seguridad no se permiten direcciones IP privadas, locales o reservadas como servidor SMTP.")
        return host_limpio, puerto_int
    except ValueError as e:
        if "Por seguridad" in str(e):
            raise

    # Resolver DNS y verificar todas las direcciones IP resultantes
    try:
        infos = socket.getaddrinfo(host_limpio, puerto_int, proto=socket.IPPROTO_TCP)
    except socket.gaierror:
        raise ValueError("No se pudo resolver el dominio del servidor SMTP especificado.")

    if not infos:
        raise ValueError("El dominio SMTP no devolvió direcciones válidas.")

    for info in infos:
        ip_str = info[4][0]
        ip_obj = ipaddress.ip_address(ip_str)
        if (
            ip_obj.is_private
            or ip_obj.is_loopback
            or ip_obj.is_link_local
            or ip_obj.is_reserved
            or ip_obj.is_multicast
            or ip_obj.is_unspecified
        ):
            raise ValueError("Por políticas anti-SSRF no se permite conectar a hosts que resuelvan a redes internas o privadas.")

    return host_limpio, puerto_int


class ConfiguracionEmailViewSet(viewsets.ModelViewSet):
    queryset = ConfiguracionEmail.objects.all().order_by('-activo', '-updated_at')
    serializer_class = ConfiguracionEmailSerializer
    permission_classes = [EsRRHHoGerente]

    @action(detail=False, methods=['get'])
    def activa(self, request):
        config = ConfiguracionEmail.objects.filter(activo=True).first()
        if not config:
            tiene_env = bool(
                os.getenv('BREVO_API_KEY', '').strip()
                or os.getenv('RESEND_API_KEY', '').strip()
                or (os.getenv('EMAIL_HOST_USER', '').strip() and os.getenv('EMAIL_HOST_PASSWORD', '').strip())
            )
            return Response(
                {
                    'activo': False,
                    'tiene_env_respaldo': tiene_env,
                    'mensaje': 'No hay configuración de correo guardada en esta base de datos.'
                },
                status=200
            )
        serializer = self.get_serializer(config)
        return Response(serializer.data)

    @action(detail=False, methods=['post'])
    def probar(self, request):
        email_destino = request.data.get('email_destino')
        if not email_destino:
            personal = getattr(request.user, 'personal', None)
            email_destino = personal.email if (personal and personal.email) else (request.user.email if request.user.is_authenticated else None)
            if not email_destino:
                return Response({'error': 'Debe especificar el campo email_destino'}, status=400)

        proveedor = (request.data.get('proveedor') or '').strip().upper() or 'GMAIL'
        password_plano = (request.data.get('password') or '').strip()
        host = (request.data.get('host') or '').strip()
        usuario = (request.data.get('usuario') or '').strip()
        es_http_api = proveedor in PROVEEDORES_HTTP_API

        config_a_probar = None
        if password_plano and (es_http_api or (host and usuario)):
            try:
                host_seguro, puerto_seguro = validar_destino_email_seguro(
                    host, request.data.get('port', 443 if es_http_api else 587), proveedor=proveedor
                )
            except ValueError as ve:
                return Response({'ok': False, 'error': str(ve)}, status=400)

            config_a_probar = ConfiguracionEmail(
                proveedor=proveedor,
                host=host_seguro,
                port=puerto_seguro,
                usuario=usuario or ('api-key' if es_http_api else ''),
                use_tls=True if es_http_api else bool(request.data.get('use_tls', True)),
                use_ssl=False if es_http_api else bool(request.data.get('use_ssl', False)),
                remitente_default=request.data.get('remitente_default') or usuario or getattr(settings, 'DEFAULT_FROM_EMAIL', 'noreply@gestorproyectos.com'),
            )
            config_a_probar.set_password(password_plano)
        else:
            config_id = request.data.get('config_id')
            if config_id:
                config_a_probar = ConfiguracionEmail.objects.filter(id=config_id).first()
            else:
                config_a_probar = ConfiguracionEmail.objects.filter(activo=True).first()

            if config_a_probar:
                try:
                    validar_destino_email_seguro(
                        config_a_probar.host,
                        config_a_probar.port,
                        proveedor=config_a_probar.proveedor,
                    )
                except ValueError as ve:
                    return Response({'ok': False, 'error': str(ve)}, status=400)

        from .services.email_service import enviar_email_prueba, obtener_config_entorno_respaldo
        if not config_a_probar:
            config_a_probar = obtener_config_entorno_respaldo()

        if not config_a_probar:
            return Response({
                'ok': False,
                'error': (
                    'No existe una configuración de correo activa en la base de datos actual ni ingresaste una clave/API Key. '
                    'Completa el formulario (recomendado: Brevo API HTTP v3) y pulsa "Guardar Configuración".'
                )
            }, status=400)

        clave_efectiva = (config_a_probar.get_password() or '').strip()
        if config_a_probar.proveedor == 'BREVO_API' and clave_efectiva.startswith('xsmtpsib-'):
            return Response({
                'ok': False,
                'error': (
                    "La clave guardada/ingresada comienza con 'xsmtpsib-' (clave de servidor SMTP), pero 'Brevo API HTTP v3 (Puerto 443)' "
                    "requiere una clave de la pestaña 'API Keys' de Brevo que comienza con 'xkeysib-'. "
                    "Genera una 'API Key' en app.brevo.com/settings/keys/api, pégala aquí y pulsa Guardar Configuración."
                )
            }, status=400)

        try:
            enviar_email_prueba(destinatario=email_destino, config=config_a_probar)
            return Response({
                'ok': True,
                'mensaje': f'¡Correo de prueba enviado exitosamente a {email_destino}!'
            })
        except ValueError as ve:
            return Response({'ok': False, 'error': str(ve)}, status=400)
        except Exception as exc:
            err_txt = str(exc)
            lower = err_txt.lower()
            if 'authorised_ips' in lower or 'unrecognised ip' in lower or 'desactiva la restricción de ips' in lower:
                msg = err_txt
            elif 'timed out' in lower or 'unreachable' in lower or 'connection refused' in lower:
                msg = (
                    f'El servidor de correo ({config_a_probar.host}:{config_a_probar.port}) no respondió o está bloqueado por red '
                    '(el plan gratuito de Render suele bloquear puertos SMTP 587/465). '
                    'Cambia el proveedor a "Brevo API HTTP v3 (Puerto 443)" o "Resend API HTTP".'
                )
            elif 'authentication' in lower or '535' in lower or '401' in lower:
                msg = f'Credenciales, remitente o API Key rechazados por el proveedor: {err_txt[:220]}'
            else:
                msg = f'No se pudo enviar el correo: {err_txt[:240]}'
            return Response({'ok': False, 'error': msg}, status=400)


class ConfiguracionIAViewSet(viewsets.ModelViewSet):
    queryset = ConfiguracionIA.objects.all().order_by('-es_predeterminado', '-activo', 'proveedor')
    serializer_class = ConfiguracionIASerializer
    permission_classes = [EsRRHHoGerente]

    @action(detail=False, methods=['get'])
    def proveedores(self, request):
        from apps.proyectos.services.nlp_analyzer import obtener_estado_configuracion_ia
        return Response(obtener_estado_configuracion_ia())

    @action(detail=False, methods=['post'])
    def probar(self, request):
        proveedor = request.data.get('proveedor', '').upper().strip()
        modelo = request.data.get('modelo', '').strip()
        api_key = request.data.get('api_key', '').strip()
        config_id = request.data.get('id')

        if not api_key and config_id:
            try:
                conf = ConfiguracionIA.objects.get(id=config_id)
                api_key = conf.get_api_key()
                if not modelo:
                    modelo = conf.modelo
                if not proveedor:
                    proveedor = conf.proveedor
            except ConfiguracionIA.DoesNotExist:
                return Response({'ok': False, 'error': 'Configuración de IA no encontrada.'}, status=404)

        if not api_key:
            env_map = {
                'GEMINI': ['GEMINI_API_KEY'],
                'GROK': ['GROK_API_KEY', 'XAI_API_KEY'],
                'CLAUDE': ['CLAUDE_API_KEY', 'ANTHROPIC_API_KEY'],
                'OPENAI': ['OPENAI_API_KEY'],
            }
            for k in env_map.get(proveedor, []):
                val = os.getenv(k, '').strip()
                if val:
                    api_key = val
                    break

        if not api_key:
            return Response({'ok': False, 'error': f'No se proporcionó una API Key para probar {proveedor}.'}, status=400)

        from apps.proyectos.services.nlp_analyzer import probar_conexion_proveedor
        resultado = probar_conexion_proveedor(proveedor, api_key, modelo)
        return Response(resultado)

    @action(detail=True, methods=['post'])
    def establecer_predeterminado(self, request, pk=None):
        config = self.get_object()
        config.es_predeterminado = True
        config.activo = True
        config.save()
        return Response({'ok': True, 'mensaje': f'{config.nombre} establecido como proveedor predeterminado.'})


@api_view(['GET', 'PATCH', 'PUT'])
@permission_classes([EsRRHH])
def seguridad_configuracion_view(request):
    """
    Consulta y actualiza la política de Seguridad Perimetral (GeoIP Cono Sur + Fail2Ban de 2 niveles).
    Incluye salvaguarda anti-bloqueo propio para impedir que el administrador bloquee su propia ubicación actual.
    """
    from apps.core.middleware import _extraer_ip_segura
    from apps.core.services.geoip_service import (
        NOMBRES_PAISES,
        es_ip_privada_o_local,
        ip_en_lista_blanca,
        obtener_nombre_pais,
        obtener_pais_ip,
    )
    from apps.core.services.security_jail_service import (
        invalidar_cache_seguridad,
        obtener_o_crear_configuracion_seguridad,
    )

    conf = obtener_o_crear_configuracion_seguridad()
    client_ip = _extraer_ip_segura(request) or ''
    cf_country = request.META.get('HTTP_CF_IPCOUNTRY', '')
    pais_actual = obtener_pais_ip(client_ip, fallback_cf_country=cf_country)

    if request.method in ('PATCH', 'PUT'):
        serializer = ConfiguracionSeguridadSerializer(
            conf,
            data=request.data,
            partial=(request.method == 'PATCH'),
        )
        serializer.is_valid(raise_exception=True)

        nuevo_geoip = serializer.validated_data.get('geoip_activo', conf.geoip_activo)
        nuevos_paises = serializer.validated_data.get('paises_permitidos', conf.paises_permitidos)
        nueva_lista_blanca = serializer.validated_data.get('ips_lista_blanca', conf.ips_lista_blanca)

        # Salvaguarda anti-bloqueo propio si el administrador opera desde una IP pública global
        if (
            nuevo_geoip
            and client_ip
            and not es_ip_privada_o_local(client_ip)
            and not ip_en_lista_blanca(client_ip, nueva_lista_blanca)
            and pais_actual not in set(nuevos_paises or [])
        ):
            return Response(
                {
                    'error': (
                        f'Protección anti-bloqueo propio: su conexión actual proviene de '
                        f'{obtener_nombre_pais(pais_actual)} ({pais_actual}, IP {client_ip}). '
                        f'Mantenga {pais_actual} dentro de los países habilitados o agregue su IP a la Lista Blanca.'
                    )
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        serializer.save()
        invalidar_cache_seguridad()
    else:
        serializer = ConfiguracionSeguridadSerializer(conf)

    catalogo_paises = [
        {'code': code, 'name': name}
        for code, name in NOMBRES_PAISES.items()
        if len(code) == 2 and code != 'ZZ'
    ]

    data = dict(serializer.data)
    data['sesion_actual'] = {
        'ip_address': client_ip or '127.0.0.1',
        'pais': pais_actual,
        'pais_nombre': obtener_nombre_pais(pais_actual),
        'es_local': es_ip_privada_o_local(client_ip),
    }
    data['catalogo_paises'] = catalogo_paises
    data['overrides_entorno'] = {
        'geoip_forzado_off': os.getenv('GEOIP_ENABLED', '').strip().lower() in ('false', '0', 'no', 'off'),
        'fail2ban_forzado_off': os.getenv('FAIL2BAN_ENABLED', '').strip().lower() in ('false', '0', 'no', 'off'),
    }
    return Response(data)


class BloqueoSeguridadViewSet(viewsets.ReadOnlyModelViewSet):
    """
    Listado de IPs y cuentas bloqueadas por Fail2Ban / Honeypot con acciones en un clic para
    desbloquear un registro individual, desbloquear todos los activos o bloquear una IP manualmente.
    """
    queryset = BloqueoSeguridad.objects.select_related('desbloqueado_por').order_by('-activo', '-creado_en')
    serializer_class = BloqueoSeguridadSerializer
    permission_classes = [EsRRHH]

    def get_queryset(self):
        now = timezone.now()
        # Sincronizar estado de bloqueos expirados antes de listar
        BloqueoSeguridad.objects.filter(activo=True, expira_en__lte=now).update(activo=False)

        qs = super().get_queryset()
        estado = (self.request.query_params.get('estado') or 'activos').strip().lower()
        tipo = (self.request.query_params.get('tipo') or '').strip().upper()
        busqueda = (self.request.query_params.get('search') or '').strip()

        if estado == 'activos':
            qs = qs.filter(activo=True, expira_en__gt=now)
        elif estado == 'historial':
            qs = qs.filter(activo=False)

        if tipo:
            qs = qs.filter(tipo=tipo)

        if busqueda:
            qs = qs.filter(
                Q(ip_address__icontains=busqueda)
                | Q(identificador__icontains=busqueda)
                | Q(motivo__icontains=busqueda)
                | Q(pais__icontains=busqueda)
            )
        return qs

    def list(self, request, *args, **kwargs):
        now = timezone.now()
        response = super().list(request, *args, **kwargs)
        activos_qs = BloqueoSeguridad.objects.filter(activo=True, expira_en__gt=now)
        hace_24h = now - timedelta(hours=24)
        geoip_24h = AuditLog.objects.filter(
            tabla='seguridad_perimetral',
            campo='bloqueo_geoip',
            fecha__gte=hace_24h,
        ).count()

        resumen = {
            'activos_total': activos_qs.count(),
            'activos_cuenta_ip': activos_qs.filter(tipo='CUENTA_IP').count(),
            'activos_ip_global': activos_qs.filter(tipo__in=('IP_GLOBAL', 'MANUAL')).count(),
            'activos_honeypot': activos_qs.filter(tipo='HONEYPOT').count(),
            'eventos_geoip_24h': geoip_24h,
        }
        if isinstance(response.data, dict):
            response.data['resumen'] = resumen
        return response

    @action(detail=True, methods=['post'], url_path='desbloquear')
    def desbloquear(self, request, pk=None):
        from apps.core.services.security_jail_service import desbloquear_registro
        bloqueo = BloqueoSeguridad.objects.filter(pk=pk).first()
        if not bloqueo:
            return Response({'error': 'Registro de bloqueo no encontrado.'}, status=status.HTTP_404_NOT_FOUND)
        personal = getattr(request.user, 'personal', None)
        desbloquear_registro(bloqueo, personal=personal)
        return Response({
            'ok': True,
            'mensaje': (
                f'Se desbloqueó exitosamente a {bloqueo.ip_address}'
                + (f' ({bloqueo.identificador})' if bloqueo.identificador else '')
                + '.'
            ),
            'bloqueo': BloqueoSeguridadSerializer(bloqueo).data,
        })

    @action(detail=False, methods=['post'], url_path='desbloquear-todos')
    def desbloquear_todos(self, request):
        from apps.core.services.security_jail_service import desbloquear_todos_activos
        personal = getattr(request.user, 'personal', None)
        total = desbloquear_todos_activos(personal=personal)
        return Response({
            'ok': True,
            'desbloqueados': total,
            'mensaje': f'Se liberaron {total} bloqueo(s) activo(s).',
        })

    @action(detail=False, methods=['post'], url_path='bloquear-manual')
    def bloquear_manual(self, request):
        import ipaddress
        from apps.core.middleware import _extraer_ip_segura
        from apps.core.services.geoip_service import obtener_pais_ip
        from apps.core.services.security_jail_service import (
            _registrar_audit_seguridad,
            invalidar_cache_seguridad,
        )

        ip_raw = (request.data.get('ip_address') or '').strip()
        ident_raw = (request.data.get('identificador') or '').strip().lower()[:150]
        motivo_raw = (request.data.get('motivo') or 'Bloqueo manual aplicado por administración').strip()[:255]
        try:
            minutos = max(1, int(request.data.get('minutos') or 60))
        except (TypeError, ValueError):
            minutos = 60

        try:
            ip_validada = str(ipaddress.ip_address(ip_raw))
        except ValueError:
            return Response(
                {'error': 'Ingrese una dirección IPv4 o IPv6 válida.'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        mi_ip = _extraer_ip_segura(request) or ''
        if not ident_raw and mi_ip and ip_validada == mi_ip:
            return Response(
                {'error': 'Protección anti-bloqueo propio: no puede bloquear globalmente su propia dirección IP actual.'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        pais = obtener_pais_ip(ip_validada)
        expira = timezone.now() + timedelta(minutes=minutos)
        bloqueo = BloqueoSeguridad.objects.create(
            tipo='MANUAL',
            ip_address=ip_validada,
            identificador=ident_raw,
            pais=pais,
            motivo=motivo_raw,
            intentos=1,
            activo=True,
            expira_en=expira,
        )
        invalidar_cache_seguridad()
        personal = getattr(request.user, 'personal', None)
        _registrar_audit_seguridad(
            campo='bloqueo_manual',
            valor_nuevo=f"Bloqueo manual sobre {ip_validada}" + (f" ({ident_raw})" if ident_raw else "") + f" por {minutos} min",
            ip_str=ip_validada,
            personal=personal,
            registro_uuid=bloqueo.id,
        )
        return Response(BloqueoSeguridadSerializer(bloqueo).data, status=status.HTTP_201_CREATED)


