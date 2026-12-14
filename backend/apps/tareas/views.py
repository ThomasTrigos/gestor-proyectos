from rest_framework import viewsets, status
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.response import Response
from django.db.models import Q
from django.utils import timezone
from rest_framework.permissions import IsAuthenticated
from .models import Tarea
from .serializers import TareaSerializer, TareaConfirmacionSerializer
from apps.personal.authentication import TokenConfirmacionAuthentication
from apps.personal.permissions import EsRRHH, EsRRHHoGerente


def _es_lider_proyecto(proyecto, personal) -> bool:
    if not proyecto or not personal:
        return False
    if proyecto.lider_proyecto_id == personal.id:
        return True
    return proyecto.equipo_asignaciones.filter(personal=personal, es_lider=True).exists()


def _es_integrante_proyecto(proyecto, personal_obj) -> bool:
    if not proyecto or not personal_obj:
        return False
    if proyecto.lider_proyecto_id == personal_obj.id:
        return True
    return proyecto.equipo_asignaciones.filter(personal=personal_obj).exists()


class TareaViewSet(viewsets.ModelViewSet):
    queryset = Tarea.objects.all().order_by('-created_at')
    serializer_class = TareaSerializer
    filterset_fields = ['proyecto', 'asignado_a', 'estado', 'prioridad', 'estado_proyecto']
    search_fields = ['titulo']

    def get_queryset(self):
        qs = Tarea.objects.select_related(
            'proyecto__empresa', 'asignado_a', 'asignado_por', 'columna_kanban'
        ).filter(
            proyecto__eliminado=False,
            proyecto__empresa__eliminado=False,
        ).order_by('-created_at')
        user = self.request.user
        if user and user.is_authenticated and not (user.is_superuser or user.is_staff):
            personal = getattr(user, 'personal', None)
            if not personal:
                return qs.none()
            if personal.rol not in ['RRHH', 'GERENTE']:
                qs = qs.filter(
                    Q(asignado_a=personal) |
                    Q(proyecto__lider_proyecto=personal) |
                    Q(proyecto__equipo_asignaciones__personal=personal, proyecto__equipo_asignaciones__es_lider=True)
                ).exclude(estado='CANCELADA').distinct()
        if self.request.query_params.get('solo_pendientes') == 'true':
            qs = qs.exclude(estado__in=['COMPLETADA', 'CANCELADA'])
        return qs

    def get_permissions(self):
        if self.action in ['list', 'retrieve', 'completar', 'cambiar_estado', 'create', 'update', 'partial_update']:
            return [IsAuthenticated()]
        return [EsRRHH()]

    @action(detail=True, methods=['post'], permission_classes=[IsAuthenticated])
    def completar(self, request, pk=None):
        tarea = self.get_object()
        personal = getattr(request.user, 'personal', None) if request.user.is_authenticated else None
        if personal and personal.rol not in ['RRHH', 'GERENTE'] and not (request.user.is_superuser or request.user.is_staff):
            if tarea.asignado_a_id != personal.id and not _es_lider_proyecto(tarea.proyecto, personal):
                return Response({'error': 'No tienes permiso para modificar esta tarea.'}, status=status.HTTP_403_FORBIDDEN)

        tarea.estado = 'COMPLETADA'
        tarea.fecha_completada = timezone.now()
        if tarea.proyecto:
            col_comp = tarea.proyecto.columnas_kanban.filter(estado_asociado='COMPLETADA').order_by('orden').first()
            if col_comp:
                tarea.columna_kanban = col_comp
        tarea.save()
        return Response(TareaSerializer(tarea).data)

    @action(detail=True, methods=['post'], permission_classes=[IsAuthenticated])
    def cambiar_estado(self, request, pk=None):
        tarea = self.get_object()
        personal = getattr(request.user, 'personal', None) if request.user.is_authenticated else None
        if personal and personal.rol not in ['RRHH', 'GERENTE'] and not (request.user.is_superuser or request.user.is_staff):
            if tarea.asignado_a_id != personal.id and not _es_lider_proyecto(tarea.proyecto, personal):
                return Response({'error': 'No tienes permiso para modificar esta tarea.'}, status=status.HTTP_403_FORBIDDEN)

        nuevo_estado = request.data.get('estado')
        if nuevo_estado not in ['PENDIENTE', 'EN_PROGRESO', 'COMPLETADA', 'CANCELADA']:
            return Response({'error': 'Estado no válido.'}, status=status.HTTP_400_BAD_REQUEST)

        tarea.estado = nuevo_estado
        if nuevo_estado == 'COMPLETADA':
            tarea.fecha_completada = timezone.now()
        elif nuevo_estado == 'EN_PROGRESO' and not tarea.fecha_inicio_trabajo:
            tarea.fecha_inicio_trabajo = timezone.now()

        if tarea.proyecto:
            col = tarea.proyecto.columnas_kanban.filter(estado_asociado=nuevo_estado).order_by('orden').first()
            if col:
                tarea.columna_kanban = col

        tarea.save()
        return Response(TareaSerializer(tarea).data)

    def _validar_permisos_escritura_empleado(self, proyecto, asignado_a, instance=None, validated_data=None):
        user = self.request.user
        if not user or not user.is_authenticated:
            raise PermissionDenied("Autenticación requerida.")
        if user.is_superuser or user.is_staff:
            return
        personal = getattr(user, 'personal', None)
        if not personal:
            raise PermissionDenied("Perfil de personal no encontrado.")
        if personal.rol in ['RRHH', 'GERENTE']:
            return

        # Rol EMPLEADO: debe ser líder del proyecto
        if not proyecto or not _es_lider_proyecto(proyecto, personal):
            raise PermissionDenied("Solo RRHH, Gerencia o el Líder de este proyecto pueden crear o editar tareas.")

        if not asignado_a or not _es_integrante_proyecto(proyecto, asignado_a):
            raise PermissionDenied(
                "Como Líder de Proyecto solo puedes asignar tareas a integrantes involucrados en este proyecto."
            )

        # Si es edición y la tarea fue impuesta al propio líder por otra persona, no puede reprogramar sus fechas
        if instance is not None and validated_data is not None:
            impuesta_por_otro = (
                instance.asignado_por_id is not None
                and instance.asignado_por_id != personal.id
                and instance.asignado_a_id == personal.id
            )
            if impuesta_por_otro:
                cambio_inicio = 'fecha_inicio' in validated_data and validated_data['fecha_inicio'] != instance.fecha_inicio
                cambio_limite = 'fecha_limite' in validated_data and validated_data['fecha_limite'] != instance.fecha_limite
                if cambio_inicio or cambio_limite:
                    raise PermissionDenied("No puedes reprogramar fechas de una tarea impuesta por otra persona.")

    def _notificar_asignacion_tarea(self, tarea):
        from apps.core.services.email_service import enviar_email_tarea, despachar_en_background
        from apps.core.services.icalendar_service import generar_ics_tarea
        if not tarea.asignado_a:
            return
        try:
            ics_content = generar_ics_tarea(tarea)
            despachar_en_background(enviar_email_tarea, tarea, ics_content)
            tarea.notificado_email = True
            tarea.notificado_icalendar = True
            tarea.save(update_fields=['notificado_email', 'notificado_icalendar'])
        except Exception:
            pass

    def perform_create(self, serializer):
        from apps.core.middleware import get_current_user
        from apps.core.signals import get_personal_from_user
        from apps.core.services.email_service import enviar_email_equipo, despachar_en_background
        from apps.proyectos.models import ProyectoEquipo
        from apps.proyectos.views import asegurar_columnas_kanban

        proyecto = serializer.validated_data.get('proyecto')
        asignado_a = serializer.validated_data.get('asignado_a')
        self._validar_permisos_escritura_empleado(proyecto, asignado_a)

        user = self.request.user if (self.request and self.request.user.is_authenticated) else get_current_user()
        personal = get_personal_from_user(user)

        tarea = serializer.save(asignado_por=personal)

        # 1. Si la tarea pertenece a un proyecto y tiene un asignado, auto-incorporarlo al equipo del proyecto
        if tarea.proyecto and tarea.asignado_a:
            pe, pe_created = ProyectoEquipo.objects.get_or_create(
                proyecto=tarea.proyecto,
                personal=tarea.asignado_a,
                defaults={'es_lider': False}
            )
            if pe_created:
                try:
                    despachar_en_background(enviar_email_equipo, tarea.proyecto, tarea.asignado_a)
                    pe.notificado_email = True
                    pe.save(update_fields=['notificado_email'])
                except Exception:
                    pass

        # 2. Vincular directamente al tablero Kanban
        if tarea.proyecto:
            asegurar_columnas_kanban(tarea.proyecto)
            if not tarea.columna_kanban or tarea.columna_kanban.proyecto_id != tarea.proyecto_id:
                cols = list(tarea.proyecto.columnas_kanban.all().order_by('orden'))
                col_match = next((c for c in cols if c.estado_asociado == tarea.estado), cols[0] if cols else None)
                if col_match:
                    tarea.columna_kanban = col_match
                    tarea.save(update_fields=['columna_kanban'])

        # 3. Notificaciones por email e iCalendar (en segundo plano para respuesta inmediata)
        self._notificar_asignacion_tarea(tarea)

    def perform_update(self, serializer):
        from apps.core.services.email_service import enviar_email_equipo, despachar_en_background
        from apps.proyectos.models import ProyectoEquipo
        from apps.proyectos.views import asegurar_columnas_kanban

        instance = serializer.instance
        asignado_anterior_id = instance.asignado_a_id
        proyecto_dest = serializer.validated_data.get('proyecto', instance.proyecto)
        asignado_dest = serializer.validated_data.get('asignado_a', instance.asignado_a)
        # Si es EMPLEADO también validar sobre el proyecto origen de la tarea
        if instance.proyecto and proyecto_dest != instance.proyecto:
            self._validar_permisos_escritura_empleado(instance.proyecto, instance.asignado_a)
        self._validar_permisos_escritura_empleado(proyecto_dest, asignado_dest, instance=instance, validated_data=serializer.validated_data)

        tarea = serializer.save()

        # 1. Si la tarea pertenece a un proyecto y tiene un asignado, auto-incorporarlo al equipo del proyecto
        if tarea.proyecto and tarea.asignado_a:
            pe, pe_created = ProyectoEquipo.objects.get_or_create(
                proyecto=tarea.proyecto,
                personal=tarea.asignado_a,
                defaults={'es_lider': False}
            )
            if pe_created:
                try:
                    despachar_en_background(enviar_email_equipo, tarea.proyecto, tarea.asignado_a)
                    pe.notificado_email = True
                    pe.save(update_fields=['notificado_email'])
                except Exception:
                    pass

        # 2. Vincular directamente al tablero Kanban si no tiene o pertenece a otro proyecto
        if tarea.proyecto:
            asegurar_columnas_kanban(tarea.proyecto)
            if not tarea.columna_kanban or tarea.columna_kanban.proyecto_id != tarea.proyecto_id:
                cols = list(tarea.proyecto.columnas_kanban.all().order_by('orden'))
                col_match = next((c for c in cols if c.estado_asociado == tarea.estado), cols[0] if cols else None)
                if col_match:
                    tarea.columna_kanban = col_match
                    tarea.save(update_fields=['columna_kanban'])

        # 3. Si cambió el profesional asignado, notificar por email al nuevo responsable
        if tarea.asignado_a_id and tarea.asignado_a_id != asignado_anterior_id:
            self._notificar_asignacion_tarea(tarea)

class TareaConfirmacionView(viewsets.ViewSet):
    permission_classes = []

    def _validar_acceso_tarea(self, request, tarea):
        token_str = request.query_params.get('token')
        if token_str:
            try:
                import uuid
                token_uuid = uuid.UUID(token_str)
                # Validar únicamente el token efímero unívoco de la tarea (con fecha de expiración)
                if tarea.token_confirmacion and tarea.token_confirmacion == token_uuid:
                    if tarea.fecha_expiracion_token and timezone.now() > tarea.fecha_expiracion_token:
                        return False, "El enlace de confirmación de esta tarea ha expirado."
                    return True, None
            except (ValueError, TypeError):
                return False, "Token con formato inválido."

        # Si el usuario está autenticado y tiene permisos
        user = request.user
        if user and user.is_authenticated:
            personal = getattr(user, 'personal', None)
            if personal and (personal.id == tarea.asignado_a_id or personal.rol in ['RRHH', 'GERENTE']):
                return True, None
            if user.is_staff or user.is_superuser:
                return True, None

        return False, "Acceso no autorizado. Se requiere un token válido o sesión iniciada."

    @action(detail=True, methods=['get'])
    def detalle(self, request, pk=None):
        try:
            tarea = Tarea.objects.get(pk=pk)
        except Tarea.DoesNotExist:
            return Response({'error': 'Tarea no encontrada.'}, status=404)

        autorizado, error_msg = self._validar_acceso_tarea(request, tarea)
        if not autorizado:
            return Response({'error': error_msg}, status=403)

        return Response(TareaSerializer(tarea).data)

    @action(detail=True, methods=['post'])
    def confirmar(self, request, pk=None):
        try:
            tarea = Tarea.objects.get(pk=pk)
        except Tarea.DoesNotExist:
            return Response({'error': 'Tarea no encontrada.'}, status=404)

        autorizado, error_msg = self._validar_acceso_tarea(request, tarea)
        if not autorizado:
            return Response({'error': error_msg}, status=403)

        serializer = TareaConfirmacionSerializer(data=request.data)
        if serializer.is_valid():
            accion = serializer.validated_data['accion']
            now = timezone.now()
            if accion == 'LEER' and not tarea.fecha_leido:
                tarea.fecha_leido = now
            elif accion == 'INICIAR':
                if not tarea.fecha_leido:
                    tarea.fecha_leido = now
                if not tarea.fecha_inicio_trabajo:
                    tarea.fecha_inicio_trabajo = now
                tarea.estado = 'EN_PROGRESO'
            elif accion == 'COMPLETAR':
                tarea.fecha_completada = now
                tarea.estado = 'COMPLETADA'
            tarea.save()
            return Response({'status': 'ok', 'estado': tarea.estado})
        return Response(serializer.errors, status=400)

class MisTareasView(viewsets.ReadOnlyModelViewSet):
    authentication_classes = [TokenConfirmacionAuthentication]
    permission_classes = [IsAuthenticated]
    serializer_class = TareaSerializer
    
    def get_queryset(self):
        user = self.request.user
        if not user or not user.is_authenticated:
            return Tarea.objects.none()
        return Tarea.objects.filter(asignado_a=user).select_related('proyecto__empresa', 'asignado_a').order_by('-created_at')

