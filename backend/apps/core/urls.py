from django.urls import path, include
from rest_framework.routers import DefaultRouter
from .views import (
    AdjuntoViewSet, AuditLogViewSet, RecordatorioViewSet, ConfiguracionEmailViewSet, ConfiguracionIAViewSet,
    BloqueoSeguridadViewSet, seguridad_configuracion_view,
    calendario_eventos,
    metricas_proyectos_estado, metricas_tareas_programador,
    metricas_resumen_financiero, metricas_proximas_reuniones,
    metricas_carga_trabajo, metricas_proyectos_por_vencer,
    metricas_resumen_general, metricas_tablero_completo,
)

router = DefaultRouter()
router.register(r'adjuntos', AdjuntoViewSet)
router.register(r'audit', AuditLogViewSet, basename='audit')
router.register(r'auditoria', AuditLogViewSet, basename='auditoria')
router.register(r'recordatorios', RecordatorioViewSet)
router.register(r'configuracion-email', ConfiguracionEmailViewSet)
router.register(r'configuracion-ia', ConfiguracionIAViewSet)
router.register(r'seguridad/bloqueos', BloqueoSeguridadViewSet, basename='seguridad-bloqueos')

urlpatterns = [
    path('seguridad/configuracion/', seguridad_configuracion_view, name='seguridad_configuracion'),
    path('calendario/eventos/', calendario_eventos, name='calendario_eventos'),
    path('metricas/proyectos-por-estado/', metricas_proyectos_estado),
    path('metricas/tareas-por-programador/', metricas_tareas_programador),
    path('metricas/resumen-financiero/', metricas_resumen_financiero),
    path('metricas/proximas-reuniones/', metricas_proximas_reuniones),
    path('metricas/carga-trabajo/', metricas_carga_trabajo),
    path('metricas/proyectos-por-vencer/', metricas_proyectos_por_vencer),
    path('metricas/resumen-general/', metricas_resumen_general),
    path('metricas/tablero-completo/', metricas_tablero_completo, name='metricas_tablero_completo'),
    path('', include(router.urls)),
]
