from rest_framework import viewsets, status
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated
from rest_framework.parsers import MultiPartParser, FormParser, JSONParser
from django.db.models import Q
from django.utils import timezone
from .models import Reunion
from .serializers import ReunionSerializer
from apps.personal.permissions import EsRRHH, EsRRHHoGerente
from apps.core.services.email_service import (
    despachar_en_background,
    enviar_email_reunion,
    enviar_email_modificacion_reunion,
    obtener_personal_involucrado_reunion,
)
from apps.core.services.icalendar_service import generar_ics_reunion
from apps.proyectos.services.nlp_analyzer import extraer_texto_de_archivo, diagnosticar_reunion_completa


def _es_lider_proyecto(proyecto, personal) -> bool:
    if not proyecto or not personal:
        return False
    if proyecto.lider_proyecto_id == personal.id:
        return True
    return proyecto.equipo_asignaciones.filter(personal=personal, es_lider=True).exists()


def _ids_integrantes_proyecto(proyecto) -> set:
    if not proyecto:
        return set()
    ids = set(proyecto.equipo_asignaciones.values_list('personal_id', flat=True))
    if proyecto.lider_proyecto_id:
        ids.add(proyecto.lider_proyecto_id)
    return ids


class ReunionViewSet(viewsets.ModelViewSet):
    queryset = Reunion.objects.all()
    serializer_class = ReunionSerializer
    filterset_fields = ['proyecto', 'tipo_reunion']
    search_fields = ['titulo']
    ordering_fields = ['titulo', 'fecha_hora_inicio', 'fecha_hora_fin', 'created_at', 'updated_at']

    def get_queryset(self):
        user = self.request.user
        personal = getattr(user, 'personal', None) if user and user.is_authenticated else None
        es_directivo = bool(user and user.is_authenticated and (user.is_superuser or user.is_staff or (personal and personal.rol in ['RRHH', 'GERENTE'])))
        papelera = (self.request.query_params.get('papelera', 'false').lower() == 'true') and es_directivo
        base_qs = Reunion.objects.select_related('proyecto__empresa', 'creado_por').prefetch_related(
            'participantes_internos__personal', 'participantes_externos'
        )
        if papelera:
            qs = base_qs.filter(eliminado=True).order_by('-fecha_eliminacion')
        else:
            qs = base_qs.filter(eliminado=False).filter(
                Q(proyecto__isnull=True) | Q(proyecto__eliminado=False, proyecto__empresa__eliminado=False)
            ).order_by('-fecha_hora_inicio')

        if user and user.is_authenticated and not (user.is_superuser or user.is_staff):
            if not personal:
                return qs.none()
            if personal.rol not in ['RRHH', 'GERENTE']:
                qs = qs.filter(
                    Q(proyecto__equipo_asignaciones__personal=personal) |
                    Q(proyecto__lider_proyecto=personal) |
                    Q(participantes_internos__personal=personal) |
                    Q(creado_por=personal)
                ).distinct()

        if self.request.query_params.get('solo_pendientes') == 'true':
            qs = qs.filter(completada=False)
        return qs

    def get_permissions(self):
        if self.action in [
            'list', 'retrieve', 'completar',
            'analizar_transcripcion', 'analizar_acta', 'estado_ia',
            'create', 'update', 'partial_update',
        ]:
            return [IsAuthenticated()]
        return [EsRRHHoGerente()]

    @action(detail=True, methods=['post'], permission_classes=[IsAuthenticated])
    def completar(self, request, pk=None):
        reunion = self.get_object()
        personal = getattr(request.user, 'personal', None) if request.user.is_authenticated else None
        if personal and personal.rol not in ['RRHH', 'GERENTE'] and not (request.user.is_superuser or request.user.is_staff):
            es_participante = reunion.participantes_internos.filter(personal=personal).exists()
            es_del_proyecto = reunion.proyecto and (
                reunion.proyecto.lider_proyecto_id == personal.id or
                reunion.proyecto.equipo_asignaciones.filter(personal=personal).exists()
            )
            if not es_participante and not es_del_proyecto and reunion.creado_por_id != personal.id:
                return Response({'error': 'No tienes permiso para modificar esta reunión.'}, status=status.HTTP_403_FORBIDDEN)

        reunion.completada = not reunion.completada
        reunion.fecha_completada = timezone.now() if reunion.completada else None
        reunion.save(update_fields=['completada', 'fecha_completada'])
        return Response({
            'id': str(reunion.id),
            'completada': reunion.completada,
            'fecha_completada': reunion.fecha_completada
        })

    def perform_destroy(self, instance):
        instance.eliminado = True
        instance.fecha_eliminacion = timezone.now()
        user = self.request.user
        if hasattr(user, 'personal'):
            instance.eliminado_por = user.personal
        instance.save()

    @action(detail=True, methods=['post'], permission_classes=[EsRRHHoGerente])
    def restaurar(self, request, pk=None):
        try:
            reunion = Reunion.objects.get(pk=pk, eliminado=True)
        except Reunion.DoesNotExist:
            return Response({'error': 'La reunión no se encuentra en la papelera.'}, status=status.HTTP_404_NOT_FOUND)

        reunion.eliminado = False
        reunion.fecha_eliminacion = None
        reunion.eliminado_por = None
        reunion.save()
        return Response({'ok': True, 'mensaje': f'Reunión "{reunion.titulo}" restaurada exitosamente.'})

    def _validar_participantes_proyecto_lider(self, proyecto, internos_ids):
        if internos_ids is None:
            return
        permitidos = _ids_integrantes_proyecto(proyecto)
        for pid in internos_ids:
            if pid not in permitidos:
                raise PermissionDenied(
                    "Como Líder de Proyecto solo puedes convocar integrantes involucrados en el proyecto que lideras."
                )

    def perform_create(self, serializer):
        user = self.request.user
        personal = getattr(user, 'personal', None) if (user and user.is_authenticated) else None
        es_admin_o_directivo = bool(
            user and (user.is_superuser or user.is_staff or (personal and personal.rol in ['RRHH', 'GERENTE']))
        )
        if not es_admin_o_directivo:
            proyecto = serializer.validated_data.get('proyecto')
            if not proyecto or not _es_lider_proyecto(proyecto, personal):
                raise PermissionDenied(
                    "Solo RRHH, Gerencia o el Líder de un proyecto pueden crear reuniones, limitándose al proyecto que lideran."
                )
            internos_ids = serializer.validated_data.get('participantes_internos_ids', [])
            self._validar_participantes_proyecto_lider(proyecto, internos_ids)

        reunion = serializer.save(creado_por=personal)
        ics_content = generar_ics_reunion(reunion)
        despachar_en_background(enviar_email_reunion, reunion, ics_content)

    def perform_update(self, serializer):
        from apps.core.models import Recordatorio

        instance = serializer.instance
        user = self.request.user
        personal = getattr(user, 'personal', None) if (user and user.is_authenticated) else None

        if not (user and (user.is_superuser or user.is_staff)):
            if not personal:
                raise PermissionDenied("Perfil de personal no encontrado.")

            campos_post_reunion = {'resultado', 'compromisos', 'acta'}
            campos_enviados = set(serializer.validated_data.keys())
            solo_cierre_post_reunion = bool(
                instance.completada and campos_enviados and campos_enviados.issubset(campos_post_reunion)
            )

            if solo_cierre_post_reunion:
                es_admin_o_dir = personal.rol in ['RRHH', 'GERENTE']
                es_participante = instance.participantes_internos.filter(personal=personal).exists()
                es_de_proyecto = instance.proyecto and (
                    _es_lider_proyecto(instance.proyecto, personal)
                    or instance.proyecto.equipo_asignaciones.filter(personal=personal).exists()
                )
                if not (es_admin_o_dir or es_participante or es_de_proyecto or instance.creado_por_id == personal.id):
                    raise PermissionDenied("No tienes permiso para registrar el acta o evaluación de esta reunión.")
            elif personal.rol == 'EMPLEADO':
                if instance.creado_por_id != personal.id:
                    raise PermissionDenied(
                        "No puedes modificar ni arrastrar reuniones impuestas por otras personas."
                    )
                proyecto_dest = serializer.validated_data.get('proyecto', instance.proyecto)
                if not proyecto_dest or not _es_lider_proyecto(proyecto_dest, personal):
                    raise PermissionDenied(
                        "Solo puedes mantener la reunión dentro de un proyecto del que seas líder."
                    )
                internos_ids = serializer.validated_data.get('participantes_internos_ids', None)
                self._validar_participantes_proyecto_lider(proyecto_dest, internos_ids)
            elif personal.rol == 'GERENTE':
                if instance.creado_por_id is not None and instance.creado_por_id != personal.id:
                    raise PermissionDenied(
                        "No puedes modificar ni arrastrar reuniones impuestas por otras personas."
                    )

        # Capturar estado previo para detectar modificaciones reales
        prev_titulo = instance.titulo
        prev_inicio = instance.fecha_hora_inicio
        prev_fin = instance.fecha_hora_fin
        prev_ubicacion = instance.ubicacion or ''
        prev_tipo = instance.tipo_reunion
        prev_desc = instance.descripcion or ''
        prev_internos = set(instance.participantes_internos.values_list('personal_id', flat=True))
        prev_externos = sorted((e.nombre or '', e.email or '') for e in instance.participantes_externos.all())

        reunion = serializer.save()

        cambios = []
        if reunion.titulo != prev_titulo:
            cambios.append(f"Título actualizado a '{reunion.titulo}'")
        if reunion.fecha_hora_inicio != prev_inicio or reunion.fecha_hora_fin != prev_fin:
            inicio_local = timezone.localtime(reunion.fecha_hora_inicio) if timezone.is_aware(reunion.fecha_hora_inicio) else reunion.fecha_hora_inicio
            cambios.append(f"Horario reprogramado para el {inicio_local.strftime('%d/%m/%Y %H:%M hs')}")
        if (reunion.ubicacion or '') != prev_ubicacion:
            cambios.append(f"Ubicación/enlace actualizado a '{reunion.ubicacion or 'Sin especificar'}'")
        if reunion.tipo_reunion != prev_tipo:
            cambios.append(f"Modalidad cambiada a {reunion.get_tipo_reunion_display()}")
        if (reunion.descripcion or '') != prev_desc:
            cambios.append("Descripción / agenda actualizada")

        nuevos_internos = set(reunion.participantes_internos.values_list('personal_id', flat=True))
        nuevos_externos = sorted((e.nombre or '', e.email or '') for e in reunion.participantes_externos.all())
        if nuevos_internos != prev_internos or nuevos_externos != prev_externos:
            cambios.append("Lista de participantes actualizada")

        if cambios:
            try:
                ics_content = generar_ics_reunion(reunion, es_actualizacion=True)
                despachar_en_background(enviar_email_modificacion_reunion, reunion, cambios, ics_content)
            except Exception:
                pass

            # Crear notificación interna (Recordatorio) en lote para cada participante involucrado
            try:
                inicio_dt = timezone.localtime(reunion.fecha_hora_inicio) if timezone.is_aware(reunion.fecha_hora_inicio) else reunion.fecha_hora_inicio
                involucrados = obtener_personal_involucrado_reunion(reunion)
                resumen_cambios = "; ".join(cambios)
                avisos_nuevos = [
                    Recordatorio(
                        usuario=p_inv,
                        titulo=f"Reunión modificada: {reunion.titulo}",
                        descripcion=f"Se modificó una reunión en la que participas ({resumen_cambios}).",
                        fecha=inicio_dt.date(),
                        hora=inicio_dt.time().replace(second=0, microsecond=0),
                        prioridad='ALTA',
                        email_destino=p_inv.email,
                    )
                    for p_inv in involucrados
                    if not (personal and p_inv.id == personal.id)
                ]
                if avisos_nuevos:
                    Recordatorio.objects.bulk_create(avisos_nuevos)
            except Exception:
                pass

    @action(detail=False, methods=['get'], url_path='estado-ia')
    def estado_ia(self, request):
        from apps.proyectos.services.nlp_analyzer import obtener_estado_configuracion_ia
        return Response(obtener_estado_configuracion_ia())

    def _verificar_cuota_ia(self, request):
        from django.core.cache import cache
        ident = str(request.user.pk) if request.user and request.user.is_authenticated else 'anon'
        rate_key = f"throttle_ia_reun_{ident}"
        hits = cache.get(rate_key, 0)
        if hits >= 15:
            return False
        cache.set(rate_key, hits + 1, timeout=60)
        return True

    @action(detail=False, methods=['post'], url_path='analizar-transcripcion', parser_classes=[MultiPartParser, FormParser, JSONParser])
    def analizar_transcripcion(self, request):
        if not self._verificar_cuota_ia(request):
            return Response(
                {'error': 'Se alcanzó el límite de análisis con IA por minuto. Intente nuevamente en unos segundos.'},
                status=status.HTTP_429_TOO_MANY_REQUESTS
            )
        archivo = request.FILES.get('archivo')
        texto = request.data.get('texto', '')

        if archivo:
            try:
                texto = extraer_texto_de_archivo(archivo)
            except Exception as e:
                return Response({'error': f"Error al extraer texto del archivo: {str(e)}"}, status=status.HTTP_400_BAD_REQUEST)

        if not texto or not str(texto).strip():
            return Response({'error': 'No se proveyó texto ni archivo de transcripción para analizar.'}, status=status.HTTP_400_BAD_REQUEST)

        proveedor = request.data.get('proveedor', 'AUTO')
        diagnostico = diagnosticar_reunion_completa(str(texto), proveedor_solicitado=proveedor)
        return Response({
            'texto_extraido': str(texto)[:3000] + ('...' if len(str(texto)) > 3000 else ''),
            'caracteres': len(str(texto)),
            'diagnostico': diagnostico,
            'proveedor': diagnostico.get('proveedor', 'Desconocido'),
            'es_ia_remota': diagnostico.get('es_ia_remota', False)
        })

    @action(detail=True, methods=['post'], url_path='analizar-acta')
    def analizar_acta(self, request, pk=None):
        if not self._verificar_cuota_ia(request):
            return Response(
                {'error': 'Se alcanzó el límite de análisis con IA por minuto. Intente nuevamente en unos segundos.'},
                status=status.HTTP_429_TOO_MANY_REQUESTS
            )
        reunion = self.get_object()
        if not reunion.acta or not reunion.acta.strip():
            return Response({'error': 'Esta reunión no cuenta con texto en su acta para analizar.'}, status=status.HTTP_400_BAD_REQUEST)

        proveedor = request.data.get('proveedor', 'AUTO')
        diagnostico = diagnosticar_reunion_completa(reunion.acta, proveedor_solicitado=proveedor)
        return Response({
            'reunion_id': str(reunion.id),
            'titulo': reunion.titulo,
            'diagnostico': diagnostico,
            'proveedor': diagnostico.get('proveedor', 'Desconocido'),
            'es_ia_remota': diagnostico.get('es_ia_remota', False)
        })

