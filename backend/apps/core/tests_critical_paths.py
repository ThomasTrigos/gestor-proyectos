import io
from datetime import timedelta
from decimal import Decimal
from django.test import TestCase
from django.utils import timezone
from django.core.cache import cache
from django.contrib.auth.models import User
from django.contrib.contenttypes.models import ContentType
from django.core.files.uploadedfile import SimpleUploadedFile
from rest_framework.test import APIClient

from apps.core.models import Adjunto, Recordatorio
from apps.empresas.models import Empresa, ContactoEmpresa
from apps.personal.models import Personal, Invitacion
from apps.proyectos.models import Proyecto, EstadoProyecto, ProyectoEquipo, ProyectoDia0, ProyectoSnapshot
from apps.proyectos.views import asegurar_columnas_kanban
from apps.proyectos.services.phs_engine import (
    calcular_phs_dia0,
    calcular_phs_snapshot,
    calcular_metricas_evm,
    generar_sugerencias_automaticas,
)
from apps.tareas.models import Tarea
from apps.reuniones.models import Reunion
from apps.financiacion.models import Financiacion, CuotaPago


class BaseCriticalPathTestCase(TestCase):
    def setUp(self):
        cache.clear()
        self.client = APIClient()

        # 1. Usuarios de los 3 roles
        self.user_rrhh = User.objects.create_user(
            username='cp_rrhh', email='cp_rrhh@empresa.com', password='PasswordSegura2026!'
        )
        self.rrhh = Personal.objects.create(
            user=self.user_rrhh,
            nombre='Valeria',
            apellido='RRHH',
            email='cp_rrhh@empresa.com',
            cargo='Líder RRHH',
            rol='RRHH',
            fecha_ingreso='2025-01-10',
        )

        self.user_gerente = User.objects.create_user(
            username='cp_gerente', email='cp_gerente@empresa.com', password='PasswordSegura2026!'
        )
        self.gerente = Personal.objects.create(
            user=self.user_gerente,
            nombre='Esteban',
            apellido='Gerente',
            email='cp_gerente@empresa.com',
            cargo='Gerente Operaciones',
            rol='GERENTE',
            fecha_ingreso='2025-01-10',
        )

        self.user_lider = User.objects.create_user(
            username='cp_lider', email='cp_lider@empresa.com', password='PasswordSegura2026!'
        )
        self.lider = Personal.objects.create(
            user=self.user_lider,
            nombre='Pedro',
            apellido='Líder',
            email='cp_lider@empresa.com',
            cargo='Tech Lead',
            rol='EMPLEADO',
            fecha_ingreso='2025-02-01',
        )

        self.user_empleado = User.objects.create_user(
            username='cp_dev', email='cp_dev@empresa.com', password='PasswordSegura2026!'
        )
        self.empleado = Personal.objects.create(
            user=self.user_empleado,
            nombre='Lucía',
            apellido='Dev',
            email='cp_dev@empresa.com',
            cargo='Frontend Dev',
            rol='EMPLEADO',
            fecha_ingreso='2025-03-01',
        )

        self.user_externo = User.objects.create_user(
            username='cp_externo', email='cp_externo@empresa.com', password='PasswordSegura2026!'
        )
        self.empleado_ajeno = Personal.objects.create(
            user=self.user_externo,
            nombre='Tomás',
            apellido='Ajeno',
            email='cp_externo@empresa.com',
            cargo='DevOps',
            rol='EMPLEADO',
            fecha_ingreso='2025-03-01',
        )

        # 2. Empresa y Proyecto base
        self.empresa = Empresa.objects.create(
            razon_social='Tech Solutions SA',
            nombre_comercial='TechSol',
            cuit='30-71223344-9',
            direccion='Av. Corrientes 1234',
            telefono='1155667788',
            email='contacto@techsol.com',
        )
        ContactoEmpresa.objects.create(
            empresa=self.empresa,
            nombre='Laura Cliente',
            cargo='CTO',
            telefono='1155667788',
            email='laura@techsol.com',
            es_principal=True,
        )

        self.proyecto = Proyecto.objects.create(
            nombre='Plataforma Cloud Core',
            descripcion='Modernización de plataforma core',
            empresa=self.empresa,
            tipo_servicio=['DESARROLLO'],
            lider_proyecto=self.lider,
            fecha_inicio_estimada=timezone.localdate() - timedelta(days=30),
            fecha_fin_estimada=timezone.localdate() + timedelta(days=60),
        )
        EstadoProyecto.objects.create(
            proyecto=self.proyecto,
            estado='TRABAJANDO',
            razon_cambio='Proyecto en curso',
            cambiado_por=self.rrhh,
        )
        ProyectoEquipo.objects.get_or_create(proyecto=self.proyecto, personal=self.empleado, defaults={'es_lider': False})
        asegurar_columnas_kanban(self.proyecto)


# ==============================================================================
# CAMINO CRÍTICO 1: PERMISOS POR ROL (RBAC MATRIZ COMPLETA)
# ==============================================================================
class CriticalPath1RBACTests(BaseCriticalPathTestCase):
    def test_matriz_permisos_empleado_restringido_y_aislado(self):
        """EMPLEADO no accede a módulos administrativos/directivos y solo ve sus recursos."""
        self.client.force_authenticate(user=self.user_empleado)

        # Bloqueos 403 en endpoints administrativos y gerenciales
        for url in [
            '/api/empresas/',
            '/api/personal/',
            '/api/invitaciones/',
            '/api/auditoria/',
            '/api/metricas/resumen-general/',
            '/api/metricas/proyectos-por-estado/',
            '/api/configuracion-email/',
            '/api/configuracion-ia/',
        ]:
            res = self.client.get(url)
            self.assertEqual(res.status_code, 403, f"EMPLEADO no debería acceder a {url}")

        # EMPLEADO no puede crear ni borrar proyectos ni tareas
        res_post_proy = self.client.post('/api/proyectos/', {
            'nombre': 'Intento Empleado',
            'descripcion': 'No autorizado',
            'empresa': str(self.empresa.id),
            'tipo_servicio': ['DESARROLLO'],
        })
        self.assertEqual(res_post_proy.status_code, 403)

        res_post_tarea = self.client.post('/api/tareas/', {
            'proyecto': str(self.proyecto.id),
            'asignado_a': str(self.empleado.id),
            'titulo': 'Tarea no autorizada',
            'descripcion': 'Desc',
            'prioridad': 'MEDIA',
            'fecha_limite': str(timezone.localdate() + timedelta(days=5)),
        })
        self.assertEqual(res_post_tarea.status_code, 403)

        # Empleado ajeno al proyecto no ve el proyecto ni puede acceder por ID directo
        self.client.force_authenticate(user=self.user_externo)
        res_list = self.client.get('/api/proyectos/')
        self.assertEqual(res_list.status_code, 200)
        resultados = res_list.data.get('results', res_list.data)
        self.assertEqual(len(resultados), 0)
        res_detail = self.client.get(f'/api/proyectos/{self.proyecto.id}/')
        self.assertEqual(res_detail.status_code, 404)

    def test_matriz_permisos_gerente_lectura_vs_rrhh_escritura(self):
        """GERENTE lee empresas/personal/métricas y crea tareas/reuniones, pero solo RRHH administra altas estructurales."""
        self.client.force_authenticate(user=self.user_gerente)

        # GERENTE puede leer empresas, personal y métricas
        self.assertEqual(self.client.get('/api/empresas/').status_code, 200)
        self.assertEqual(self.client.get('/api/personal/').status_code, 200)
        self.assertEqual(self.client.get('/api/metricas/resumen-general/').status_code, 200)

        # GERENTE NO puede dar de alta/borrar empresas ni personal
        res_crear_personal = self.client.post('/api/personal/', {
            'nombre': 'Nuevo',
            'apellido': 'Staff',
            'email': 'nuevo@empresa.com',
            'cargo': 'QA',
            'rol': 'EMPLEADO',
            'fecha_ingreso': '2026-01-01',
        })
        self.assertEqual(res_crear_personal.status_code, 403)
        self.assertEqual(self.client.delete(f'/api/empresas/{self.empresa.id}/').status_code, 403)

        # GERENTE SÍ puede crear tareas operativas
        res_tarea = self.client.post('/api/tareas/', {
            'proyecto': str(self.proyecto.id),
            'asignado_a': str(self.empleado.id),
            'titulo': 'Tarea creada por Gerencia',
            'descripcion': 'Revisión técnica',
            'prioridad': 'ALTA',
            'fecha_limite': str(timezone.localdate() + timedelta(days=7)),
        })
        self.assertEqual(res_tarea.status_code, 201)

    def test_kanban_empleado_no_mueve_tarjeta_de_otro_companero_pero_lider_si(self):
        """En Kanban, un empleado común solo mueve sus propias tarjetas; el líder del proyecto puede mover cualquiera."""
        col_pend = self.proyecto.columnas_kanban.filter(nombre='Por hacer').first()
        col_prog = self.proyecto.columnas_kanban.filter(nombre='En Progreso').first()

        tarea_lider = Tarea.objects.create(
            proyecto=self.proyecto,
            asignado_a=self.lider,
            titulo='Arquitectura Base',
            descripcion='Solo líder',
            prioridad='ALTA',
            columna_kanban=col_pend,
            fecha_limite=timezone.localdate() + timedelta(days=10),
        )

        # Empleado común intenta mover tarjeta del líder -> 403
        self.client.force_authenticate(user=self.user_empleado)
        res_forbidden = self.client.post(f'/api/proyectos/{self.proyecto.id}/kanban/mover-tarjeta/', {
            'tarea_id': str(tarea_lider.id),
            'columna_destino_id': str(col_prog.id),
            'nuevo_orden': 0,
        })
        self.assertEqual(res_forbidden.status_code, 403)

        # El líder mueve la tarjeta -> 200 y sincroniza estado a EN_PROGRESO
        self.client.force_authenticate(user=self.user_lider)
        res_ok = self.client.post(f'/api/proyectos/{self.proyecto.id}/kanban/mover-tarjeta/', {
            'tarea_id': str(tarea_lider.id),
            'columna_destino_id': str(col_prog.id),
            'nuevo_orden': 0,
        })
        self.assertEqual(res_ok.status_code, 200)
        tarea_lider.refresh_from_db()
        self.assertEqual(tarea_lider.estado, 'EN_PROGRESO')

    def test_rrhh_no_puede_invitar_rol_gerente_ni_auto_escalarse(self):
        """RRHH solo invita EMPLEADO y ningún usuario puede auto-modificar su propio rol."""
        self.client.force_authenticate(user=self.user_rrhh)
        res_inv = self.client.post('/api/invitaciones/', {
            'nombre': 'Intento',
            'apellido': 'Gerente',
            'email': 'intento_gerente@empresa.com',
            'cargo': 'Director',
            'rol': 'GERENTE',
        })
        self.assertEqual(res_inv.status_code, 403)

        # RRHH intenta cambiar su propio rol
        res_self = self.client.patch(f'/api/personal/{self.rrhh.id}/', {'rol': 'GERENTE'})
        self.assertEqual(res_self.status_code, 400)


# ==============================================================================
# CAMINO CRÍTICO 2: JWT, ROTACIÓN DE REFRESH, LOGOUT Y BAJA DE PERSONAL
# ==============================================================================
class CriticalPath2JWTRefreshTests(BaseCriticalPathTestCase):
    def test_login_ignora_token_vencido_o_invalido_previo(self):
        """Regresión: un Bearer/cookie vencido en el navegador no debe provocar 401 en el login."""
        res = self.client.post(
            '/api/auth/login/',
            {'identificador': 'cp_dev', 'password': 'PasswordSegura2026!'},
            HTTP_AUTHORIZATION='Bearer token.vencido.invalido',
        )
        self.assertEqual(res.status_code, 200)

        self.client.cookies['access_token'] = 'cookie.vencida.invalida'
        res2 = self.client.post('/api/auth/login/', {'identificador': 'cp_dev', 'password': 'PasswordSegura2026!'})
        self.assertEqual(res2.status_code, 200)

    def test_flujo_completo_login_refresh_rotacion_y_reuso_bloqueado(self):
        """Al refrescar el JWT se rota el refresh token y reutilizar el token viejo falla con 401."""
        res_login = self.client.post('/api/auth/login/', {
            'identificador': 'cp_dev@empresa.com',
            'password': 'PasswordSegura2026!',
        })
        self.assertEqual(res_login.status_code, 200)
        access_1 = res_login.data['access']
        refresh_1 = res_login.data['refresh']
        self.assertIn('access_token', res_login.cookies)

        # Usar access_1
        api = APIClient()
        api.credentials(HTTP_AUTHORIZATION=f'Bearer {access_1}')
        self.assertEqual(api.get('/api/proyectos/').status_code, 200)

        # Rotar refresh_1 -> obtiene access_2 y refresh_2
        res_ref = self.client.post('/api/token/refresh/', {'refresh': refresh_1})
        self.assertEqual(res_ref.status_code, 200)
        refresh_2 = res_ref.data['refresh']
        self.assertNotEqual(refresh_1, refresh_2)

        # Reutilizar refresh_1 ya rotado debe rechazarse (BLACKLIST_AFTER_ROTATION)
        res_reuse = self.client.post('/api/token/refresh/', {'refresh': refresh_1})
        self.assertEqual(res_reuse.status_code, 401)

    def test_logout_revoca_inmediatamente_access_y_refresh_token(self):
        """Tras logout, tanto el access token vigente (vía caché jti) como el refresh token quedan invalidados."""
        res_login = self.client.post('/api/auth/login/', {
            'identificador': 'cp_gerente',
            'password': 'PasswordSegura2026!',
        })
        access = res_login.data['access']
        refresh = res_login.data['refresh']

        api = APIClient()
        api.credentials(HTTP_AUTHORIZATION=f'Bearer {access}')
        self.assertEqual(api.get('/api/proyectos/').status_code, 200)

        # Ejecutar logout
        res_logout = api.post('/api/auth/logout/', {'refresh': refresh, 'access': access})
        self.assertEqual(res_logout.status_code, 200)

        # El mismo access token (aún dentro de sus 10 min) debe ser rechazado de inmediato
        self.assertEqual(api.get('/api/proyectos/').status_code, 401)
        # El refresh token tampoco puede usarse
        self.assertEqual(self.client.post('/api/token/refresh/', {'refresh': refresh}).status_code, 401)

    def test_desactivar_personal_corta_acceso_jwt_login_y_refresh(self):
        """Si RRHH desactiva a un empleado con sesión activa, su JWT, su refresh y futuros logins se bloquean."""
        res_login = self.client.post('/api/auth/login/', {
            'identificador': 'cp_dev',
            'password': 'PasswordSegura2026!',
        })
        access = res_login.data['access']
        refresh = res_login.data['refresh']

        # RRHH da de baja lógica al empleado (activo=False)
        self.empleado.activo = False
        self.empleado.save()
        self.user_empleado.refresh_from_db()
        self.assertFalse(self.user_empleado.is_active)

        # 1. Petición con access_token previamente emitido -> 401
        api = APIClient()
        api.credentials(HTTP_AUTHORIZATION=f'Bearer {access}')
        self.assertEqual(api.get('/api/proyectos/').status_code, 401)

        # 2. Intento de rotar su refresh_token -> 401
        res_refresh = self.client.post('/api/token/refresh/', {'refresh': refresh})
        self.assertEqual(res_refresh.status_code, 401)

        # 3. Nuevo intento de login -> 401
        res_relogin = self.client.post('/api/auth/login/', {
            'identificador': 'cp_dev',
            'password': 'PasswordSegura2026!',
        })
        self.assertEqual(res_relogin.status_code, 401)


# ==============================================================================
# CAMINO CRÍTICO 3: AISLAMIENTO FINANCIERO ESTRICTO Y BIMONETARISMO
# ==============================================================================
class CriticalPath3FinancialIsolationTests(BaseCriticalPathTestCase):
    def setUp(self):
        super().setUp()
        self.fin_ars = Financiacion.objects.create(
            proyecto=self.proyecto,
            empresa=self.empresa,
            monto_total=Decimal('1000000.00'),
            moneda='ARS',
            forma_pago='PLAN_CUOTAS',
            cantidad_cuotas=2,
            fecha_acuerdo=timezone.localdate(),
        )
        self.cuota_ars_1 = CuotaPago.objects.create(
            financiacion=self.fin_ars,
            numero_cuota=1,
            monto=Decimal('500000.00'),
            moneda='ARS',
            estado='PAGADO',
        )
        self.cuota_ars_2 = CuotaPago.objects.create(
            financiacion=self.fin_ars,
            numero_cuota=2,
            monto=Decimal('500000.00'),
            moneda='ARS',
            estado='PENDIENTE',
        )

        self.fin_usd = Financiacion.objects.create(
            proyecto=self.proyecto,
            empresa=self.empresa,
            monto_total=Decimal('10000.00'),
            moneda='USD',
            forma_pago='ENTREGABLES',
            fecha_acuerdo=timezone.localdate(),
        )
        CuotaPago.objects.create(
            financiacion=self.fin_usd,
            tipo_pago='ENTREGABLE',
            entregable='MVP Fase 1',
            monto=Decimal('4000.00'),
            moneda='USD',
            estado='PAGADO',
        )
        CuotaPago.objects.create(
            financiacion=self.fin_usd,
            tipo_pago='ENTREGABLE',
            entregable='Entrega Final',
            monto=Decimal('6000.00'),
            moneda='USD',
            estado='EN_ESPERA',
        )

        self.dia0 = ProyectoDia0.objects.create(
            proyecto=self.proyecto,
            presupuesto_base=Decimal('50000.00'),
            phs_inicial=88,
        )
        self.snapshot = ProyectoSnapshot.objects.create(
            proyecto=self.proyecto,
            numero_corte=1,
            pv=30.0,
            ev=30.0,
            ac=Decimal('15000.00'),
            phs=85,
        )

    def test_empleado_y_lider_bloqueados_en_financiacion_y_en_health_score_e_historial(self):
        """Ni un empleado ni un líder técnico (rol EMPLEADO) pueden ver finanzas, Health Score (PHS) ni historial de estados."""
        for u in (self.user_empleado, self.user_lider):
            self.client.force_authenticate(user=u)
            self.assertEqual(self.client.get('/api/financiacion/').status_code, 403)
            self.assertEqual(self.client.get('/api/cuotas/').status_code, 403)
            self.assertEqual(self.client.get('/api/metricas/resumen-financiero/').status_code, 403)

            # Endpoints de PHS y estados posibles bloqueados con 403 para EMPLEADO
            self.assertEqual(self.client.get(f'/api/proyectos/{self.proyecto.id}/dia0/').status_code, 403)
            self.assertEqual(self.client.get(f'/api/proyectos/{self.proyecto.id}/snapshots-sugerencias/').status_code, 403)
            self.assertEqual(self.client.get(f'/api/proyectos/{self.proyecto.id}/snapshots/').status_code, 403)
            self.assertEqual(self.client.get(f'/api/proyectos/{self.proyecto.id}/health-score/').status_code, 403)
            self.assertEqual(self.client.get(f'/api/proyectos/{self.proyecto.id}/estados_posibles/').status_code, 403)

            # En el detalle del proyecto, PHS e historial de estados quedan ocultos para EMPLEADO
            res_proy = self.client.get(f'/api/proyectos/{self.proyecto.id}/')
            self.assertEqual(res_proy.status_code, 200)
            self.assertIsNone(res_proy.data['phs_actual'])
            self.assertIsNone(res_proy.data['nivel_riesgo_actual'])
            self.assertEqual(res_proy.data['estados'], [])

    def test_gerente_lee_montos_exactos_bimonetarios_pero_no_modifica_planes(self):
        """GERENTE visualiza montos reales en PHS y finanzas ARS/USD sin poder crear/borrar acuerdos."""
        self.client.force_authenticate(user=self.user_gerente)

        res_d0 = self.client.get(f'/api/proyectos/{self.proyecto.id}/dia0/')
        self.assertEqual(Decimal(str(res_d0.data['presupuesto_base'])), Decimal('50000.00'))

        res_fin = self.client.get('/api/metricas/resumen-financiero/')
        self.assertEqual(res_fin.status_code, 200)
        por_moneda = {item['moneda']: item for item in res_fin.data}

        self.assertEqual(por_moneda['ARS']['total_acordado'], 1000000.0)
        self.assertEqual(por_moneda['ARS']['total_cobrado'], 500000.0)
        self.assertEqual(por_moneda['ARS']['porcentaje_cobrado'], 50.0)

        self.assertEqual(por_moneda['USD']['total_acordado'], 10000.0)
        self.assertEqual(por_moneda['USD']['total_cobrado'], 4000.0)
        self.assertEqual(por_moneda['USD']['porcentaje_cobrado'], 40.0)

        # GERENTE no puede eliminar ni crear planes financieros
        self.assertEqual(self.client.delete(f'/api/financiacion/{self.fin_ars.id}/').status_code, 403)
        self.assertEqual(self.client.patch(f'/api/cuotas/{self.cuota_ars_2.id}/', {'estado': 'PAGADO'}).status_code, 403)


# ==============================================================================
# CAMINO CRÍTICO 4: BORRADO LÓGICO (PAPELERA Y CASCADAS FUNCIONALES)
# ==============================================================================
class CriticalPath4SoftDeleteTests(BaseCriticalPathTestCase):
    def test_borrado_logico_empresa_oculta_cascada_y_restauracion_recupera_todo(self):
        """Enviar una Empresa a papelera oculta sus proyectos, tareas, finanzas y métricas sin pérdida de datos."""
        Tarea.objects.create(
            proyecto=self.proyecto,
            asignado_a=self.empleado,
            titulo='Tarea Activa',
            descripcion='Desc',
            prioridad='ALTA',
            estado='PENDIENTE',
            fecha_limite=timezone.localdate() + timedelta(days=5),
        )
        Financiacion.objects.create(
            proyecto=self.proyecto,
            empresa=self.empresa,
            monto_total=Decimal('200000.00'),
            moneda='ARS',
            fecha_acuerdo=timezone.localdate(),
        )
        reunion = Reunion.objects.create(
            proyecto=self.proyecto,
            titulo='Kickoff Cliente',
            tipo_reunion='VIRTUAL',
            fecha_hora_inicio=timezone.now() + timedelta(days=2),
        )

        self.client.force_authenticate(user=self.user_rrhh)

        # Enviar Empresa a papelera
        res_del = self.client.delete(f'/api/empresas/{self.empresa.id}/')
        self.assertIn(res_del.status_code, (200, 204))
        self.empresa.refresh_from_db()
        self.assertTrue(self.empresa.eliminado)
        self.assertEqual(self.empresa.eliminado_por, self.rrhh)

        # Listados activos y métricas deben excluir las entidades dependientes de la empresa eliminada
        self.assertEqual(len(self.client.get('/api/empresas/').data['results']), 0)
        self.assertEqual(len(self.client.get('/api/proyectos/').data['results']), 0)
        self.assertEqual(len(self.client.get('/api/tareas/').data['results']), 0)
        self.assertEqual(len(self.client.get('/api/financiacion/').data['results']), 0)
        self.assertEqual(len(self.client.get('/api/reuniones/').data['results']), 0)

        res_resumen = self.client.get('/api/metricas/resumen-general/').data
        self.assertEqual(res_resumen['total_empresas'], 0)
        self.assertEqual(res_resumen['total_proyectos'], 0)
        self.assertEqual(res_resumen['proyectos_activos'], 0)
        self.assertEqual(res_resumen['tareas_pendientes'], 0)

        # EMPLEADO no puede espiar ?papelera=true
        self.client.force_authenticate(user=self.user_empleado)
        self.assertEqual(len(self.client.get('/api/proyectos/?papelera=true').data['results']), 0)

        # RRHH restaura la Empresa -> todo vuelve intacto
        self.client.force_authenticate(user=self.user_rrhh)
        self.assertEqual(len(self.client.get('/api/empresas/?papelera=true').data['results']), 1)
        res_rest = self.client.post(f'/api/empresas/{self.empresa.id}/restaurar/')
        self.assertEqual(res_rest.status_code, 200)

        self.assertEqual(len(self.client.get('/api/empresas/').data['results']), 1)
        self.assertEqual(len(self.client.get('/api/proyectos/').data['results']), 1)
        self.assertEqual(len(self.client.get('/api/tareas/').data['results']), 1)
        self.assertEqual(len(self.client.get('/api/reuniones/').data['results']), 1)

        # Borrado lógico y restauración individual de Reunión
        self.client.delete(f'/api/reuniones/{reunion.id}/')
        self.assertEqual(len(self.client.get('/api/reuniones/').data['results']), 0)
        self.assertEqual(len(self.client.get('/api/reuniones/?papelera=true').data['results']), 1)
        self.assertEqual(self.client.post(f'/api/reuniones/{reunion.id}/restaurar/').status_code, 200)
        self.assertEqual(len(self.client.get('/api/reuniones/').data['results']), 1)


# ==============================================================================
# CAMINO CRÍTICO 5: MOTOR PHS CON CASOS BORDE MATEMÁTICOS Y DE NEGOCIO
# ==============================================================================
class CriticalPath5PHSEdgeCasesTests(BaseCriticalPathTestCase):
    def test_ceros_explicitos_reuniones_y_nlp_disparan_alerta_inminente(self):
        """reuniones_reales=0 y señales NLP en 0.0 no deben sobreescribirse por defaults y activan alerta INMINENTE."""
        snap_crisis = calcular_phs_snapshot(self.proyecto, {
            'pv': 50.0,
            'ev': 15.0,
            'ac': 60.0,
            'reuniones_planificadas': 4,
            'reuniones_reales': 0,        # Cero absoluto de contacto
            'dias_retraso_total': 20,
            'dias_retraso_cliente': 18,   # RFC = 0.90 >= 0.75
            'n4_empoderamiento': 0.0,     # Cero autonomía
            'n6_participacion_cliente': 0.0,
            'n7_tension': 0.85,           # Alta tensión > 0.25
            's_cliente': -0.9,
            's_equipo': -0.5,
        })
        self.assertEqual(snap_crisis['ratio_contacto'], 0.0)
        self.assertEqual(snap_crisis['rfc'], 0.9)
        self.assertEqual(snap_crisis['nivel_riesgo'], 'INMINENTE')
        self.assertGreaterEqual(snap_crisis['phs'], 1)
        self.assertLessEqual(snap_crisis['phs'], 100)

    def test_division_por_cero_y_valores_extremos_fuera_de_rango(self):
        """PV=0, EV=0, AC=0 y escalas extremas o negativas no producen ZeroDivisionError ni salen de [1, 100]."""
        evm_ceros = calcular_metricas_evm(pv=0.0, ev=0.0, ac=0.0, presupuesto_base=0.0)
        self.assertEqual(evm_ceros['spi'], 1.0)
        self.assertEqual(evm_ceros['cpi'], 1.0)
        self.assertEqual(evm_ceros['csi'], 1.0)

        dia0_extremo = calcular_phs_dia0({
            'pm_experiencia_anios': -10,
            'presupuesto_base': -999999,
            'complejidad_tecnica': 999,
            'certeza_requerimientos': -50,
            'competencia_equipo_pct': 5000,
            'conocimiento_sponsor': 99,
            'duracion_estimada_dias': 0,
        })
        self.assertGreaterEqual(dia0_extremo['phs_inicial'], 10)
        self.assertLessEqual(dia0_extremo['phs_inicial'], 98)

    def test_tareas_canceladas_no_penalizan_vencidas_ni_bloquean_100_por_ciento_ev(self):
        """Las tareas en estado CANCELADA se excluyen del denominador de EV y de tasa_tareas_vencidas."""
        # Pasamos el proyecto a SEGUIMIENTO con 1 tarea completada de cada etapa y 1 tarea CANCELADA vencida
        EstadoProyecto.objects.create(
            proyecto=self.proyecto,
            estado='SEGUIMIENTO',
            razon_cambio='Paso a seguimiento',
            cambiado_por=self.rrhh,
        )
        Tarea.objects.create(
            proyecto=self.proyecto,
            asignado_a=self.empleado,
            titulo='T1 Oportunidad',
            descripcion='Ok',
            prioridad='MEDIA',
            estado='COMPLETADA',
            estado_proyecto='OPORTUNIDAD',
            fecha_limite=timezone.localdate() - timedelta(days=20),
        )
        Tarea.objects.create(
            proyecto=self.proyecto,
            asignado_a=self.empleado,
            titulo='T2 Desarrollo',
            descripcion='Ok',
            prioridad='ALTA',
            estado='COMPLETADA',
            estado_proyecto='TRABAJANDO',
            fecha_limite=timezone.localdate() - timedelta(days=5),
        )
        Tarea.objects.create(
            proyecto=self.proyecto,
            asignado_a=self.empleado,
            titulo='T3 Seguimiento',
            descripcion='Ok',
            prioridad='BAJA',
            estado='COMPLETADA',
            estado_proyecto='SEGUIMIENTO',
            fecha_limite=timezone.localdate() + timedelta(days=5),
        )
        # Tarea cancelada con fecha límite vieja en el pasado
        Tarea.objects.create(
            proyecto=self.proyecto,
            asignado_a=self.empleado,
            titulo='Tarea Descartada',
            descripcion='Cancelada de común acuerdo',
            prioridad='ALTA',
            estado='CANCELADA',
            estado_proyecto='TRABAJANDO',
            fecha_limite=timezone.localdate() - timedelta(days=40),
        )

        sug = generar_sugerencias_automaticas(self.proyecto)
        self.assertEqual(sug['tasa_tareas_vencidas'], 0.0)
        self.assertEqual(sug['ev'], 100.0)


# ==============================================================================
# CAMINO CRÍTICO 6: SUBIDA DE ARCHIVOS Y PROCESAMIENTO SEGURO DE DOCUMENTOS
# ==============================================================================
class CriticalPath6FileUploadEdgeCasesTests(BaseCriticalPathTestCase):
    def setUp(self):
        super().setUp()
        self.ct_proy = ContentType.objects.get_for_model(Proyecto)
        self.client.force_authenticate(user=self.user_rrhh)

    def test_rechaza_archivo_vacio_sobrepeso_doble_extension_y_elf(self):
        """Valida rechazo de 0 bytes, > 5 MB, doble extensión (.pdf.exe / .BAT) y binarios ELF."""
        # 1. Archivo vacío (0 bytes)
        vacio = SimpleUploadedFile('vacio.pdf', b'', content_type='application/pdf')
        res_vacio = self.client.post('/api/adjuntos/', {
            'archivo': vacio,
            'content_type': self.ct_proy.id,
            'object_id': str(self.proyecto.id),
        }, format='multipart')
        self.assertEqual(res_vacio.status_code, 400)

        # 2. Doble extensión maliciosa y mayúsculas
        doble_ext = SimpleUploadedFile('factura.pdf.EXE', b'contenido inocuo', content_type='application/pdf')
        res_doble = self.client.post('/api/adjuntos/', {
            'archivo': doble_ext,
            'content_type': self.ct_proy.id,
            'object_id': str(self.proyecto.id),
        }, format='multipart')
        self.assertEqual(res_doble.status_code, 400)

        # 3. Cabecera binaria Linux ELF disfrazada de imagen PNG
        elf_camuflado = SimpleUploadedFile('diagrama.png', b'\x7fELF\x02\x01\x01\x00datos', content_type='image/png')
        res_elf = self.client.post('/api/adjuntos/', {
            'archivo': elf_camuflado,
            'content_type': self.ct_proy.id,
            'object_id': str(self.proyecto.id),
        }, format='multipart')
        self.assertEqual(res_elf.status_code, 400)

        # 4. Supera 5 MB
        pesado = SimpleUploadedFile('grande.pdf', b'X' * (5 * 1024 * 1024 + 1), content_type='application/pdf')
        res_pesado = self.client.post('/api/adjuntos/', {
            'archivo': pesado,
            'content_type': self.ct_proy.id,
            'object_id': str(self.proyecto.id),
        }, format='multipart')
        self.assertEqual(res_pesado.status_code, 400)

    def test_sanitiza_path_traversal_en_nombre_y_maneja_pdf_docx_corruptos_con_400(self):
        """Sanitiza secuencias ../../ en nombre_original y devuelve 400 limpio ante PDF/DOCX corruptos."""
        archivo_valido = SimpleUploadedFile('../../secretos/especificacion.txt', b'Alcance funcional aprobado.', content_type='text/plain')
        res_ok = self.client.post('/api/adjuntos/', {
            'archivo': archivo_valido,
            'nombre_original': '../../../etc/hosts',
            'content_type': self.ct_proy.id,
            'object_id': str(self.proyecto.id),
        }, format='multipart')
        self.assertEqual(res_ok.status_code, 201)
        self.assertEqual(res_ok.data['nombre_original'], 'hosts')
        self.assertNotIn('..', res_ok.data['nombre_original'])

        # PDF corrupto en análisis de minuta -> 400 controlado (nunca 500)
        pdf_corrupto = SimpleUploadedFile('corrupto.pdf', b'%PDF-1.4 contenido truncado invalido', content_type='application/pdf')
        res_pdf_bad = self.client.post('/api/proyectos/analizar-minuta/', {'archivo': pdf_corrupto}, format='multipart')
        self.assertEqual(res_pdf_bad.status_code, 400)

        # DOCX corrupto (no es un archivo ZIP válido) -> 400 controlado
        docx_corrupto = SimpleUploadedFile('corrupto.docx', b'esto no es un zip valido', content_type='application/vnd.openxmlformats-officedocument.wordprocessingml.document')
        res_docx_bad = self.client.post('/api/reuniones/analizar-transcripcion/', {'archivo': docx_corrupto}, format='multipart')
        self.assertEqual(res_docx_bad.status_code, 400)


# ==============================================================================
# CAMINO CRÍTICO 7: RECORDATORIOS PROPIOS, LÍDER DE PROYECTO, ARRASTRE Y AVISOS
# ==============================================================================
class CriticalPath7LiderRecordatoriosCalendarioTests(BaseCriticalPathTestCase):
    def test_empleado_guarda_y_gestiona_sus_recordatorios_y_notas_propias(self):
        """Un empleado puede guardar, completar y reprogramar sus notas propias con aislamiento total."""
        self.client.force_authenticate(user=self.user_empleado)
        hoy = str(timezone.localdate() + timedelta(days=2))
        res_create = self.client.post('/api/recordatorios/', {
            'titulo': 'Revisar PR de autenticación',
            'descripcion': 'Verificar cobertura de tests antes de la daily',
            'fecha': hoy,
            'hora': '09:30',
            'prioridad': 'ALTA',
            'enviar_email_futuro': False,
        }, format='json')
        self.assertEqual(res_create.status_code, 201)
        rec_id = res_create.data['id']

        # Reprogramar su propio recordatorio (Drag & Drop)
        nueva_fecha = str(timezone.localdate() + timedelta(days=4))
        res_patch = self.client.patch(f'/api/recordatorios/{rec_id}/', {'fecha': nueva_fecha}, format='json')
        self.assertEqual(res_patch.status_code, 200)
        self.assertEqual(res_patch.data['fecha'], nueva_fecha)

        # Otro empleado no ve ni puede modificar la nota ajena
        self.client.force_authenticate(user=self.user_externo)
        res_list = self.client.get('/api/recordatorios/')
        resultados = res_list.data.get('results', res_list.data)
        self.assertEqual(len(resultados), 0)
        self.assertEqual(self.client.patch(f'/api/recordatorios/{rec_id}/', {'titulo': 'Intruso'}).status_code, 404)

    def test_lider_proyecto_asigna_tareas_y_reuniones_solo_en_su_proyecto_e_integrantes(self):
        """El Líder (EMPLEADO) crea tareas y reuniones para su equipo, pero no fuera de su proyecto."""
        otro_proyecto = Proyecto.objects.create(
            nombre='Proyecto Ajeno',
            descripcion='Liderado por otro',
            empresa=self.empresa,
            tipo_servicio=['CONSULTORIA'],
            lider_proyecto=self.empleado_ajeno,
        )
        ProyectoEquipo.objects.get_or_create(proyecto=otro_proyecto, personal=self.lider, defaults={'es_lider': False})

        self.client.force_authenticate(user=self.user_lider)

        # 1. Crear tarea para integrante del proyecto que lidera -> 201
        res_tarea_ok = self.client.post('/api/tareas/', {
            'proyecto': str(self.proyecto.id),
            'asignado_a': str(self.empleado.id),
            'titulo': 'Maquetar vista de pendientes',
            'descripcion': 'Solo tareas activas',
            'prioridad': 'ALTA',
            'fecha_limite': str(timezone.localdate() + timedelta(days=7)),
        }, format='json')
        self.assertEqual(res_tarea_ok.status_code, 201)

        # 2. Intentar asignar tarea en su proyecto a empleado NO involucrado en el proyecto -> 403
        res_tarea_ajeno = self.client.post('/api/tareas/', {
            'proyecto': str(self.proyecto.id),
            'asignado_a': str(self.empleado_ajeno.id),
            'titulo': 'Asignación fuera de equipo',
            'descripcion': 'No permitido',
            'prioridad': 'MEDIA',
            'fecha_limite': str(timezone.localdate() + timedelta(days=7)),
        }, format='json')
        self.assertEqual(res_tarea_ajeno.status_code, 403)

        # 3. Intentar crear tarea en proyecto donde es miembro común pero NO líder -> 403
        res_tarea_otro_proy = self.client.post('/api/tareas/', {
            'proyecto': str(otro_proyecto.id),
            'asignado_a': str(self.lider.id),
            'titulo': 'No soy líder aquí',
            'descripcion': 'No permitido',
            'prioridad': 'MEDIA',
            'fecha_limite': str(timezone.localdate() + timedelta(days=7)),
        }, format='json')
        self.assertEqual(res_tarea_otro_proy.status_code, 403)

        # 4. Crear reunión en el proyecto que lidera con integrantes del proyecto -> 201
        inicio_str = (timezone.now() + timedelta(days=3)).strftime('%Y-%m-%dT10:00:00Z')
        res_reun_ok = self.client.post('/api/reuniones/', {
            'proyecto': str(self.proyecto.id),
            'titulo': 'Sincronización Técnica Sprint',
            'tipo_reunion': 'VIRTUAL',
            'fecha_hora_inicio': inicio_str,
            'participantes_internos_ids': [str(self.empleado.id)],
        }, format='json')
        self.assertEqual(res_reun_ok.status_code, 201)
        self.assertEqual(res_reun_ok.data['creado_por'], str(self.lider.id))

        # 5. Intentar crear reunión general sin proyecto -> 403
        res_reun_sin_proy = self.client.post('/api/reuniones/', {
            'proyecto': None,
            'titulo': 'Reunión General No Autorizada',
            'tipo_reunion': 'VIRTUAL',
            'fecha_hora_inicio': inicio_str,
        }, format='json')
        self.assertEqual(res_reun_sin_proy.status_code, 403)

    def test_bloqueo_arrastre_reunion_impuesta_y_notificacion_al_modificar(self):
        """Nadie puede arrastrar/editar reuniones impuestas por otros; al modificar el autor, se notifica a los involucrados."""
        from django.core import mail

        # RRHH convoca una reunión para el proyecto
        self.client.force_authenticate(user=self.user_rrhh)
        inicio_orig = (timezone.now() + timedelta(days=2)).replace(microsecond=0)
        res_crear = self.client.post('/api/reuniones/', {
            'proyecto': str(self.proyecto.id),
            'titulo': ' Comité Operativo Obligatorio',
            'tipo_reunion': 'VIRTUAL',
            'ubicacion': 'Google Meet Sala 1',
            'fecha_hora_inicio': inicio_orig.isoformat(),
            'participantes_internos_ids': [str(self.lider.id), str(self.empleado.id)],
            'participantes_externos_datos': [{'nombre': 'Cliente PO', 'email': 'po@techsol.com'}],
        }, format='json')
        self.assertEqual(res_crear.status_code, 201)
        reunion_id = res_crear.data['id']
        mail.outbox.clear()

        # Ni el empleado ni el líder ni el gerente pueden arrastrar/reprogramar una reunión impuesta por RRHH
        nuevo_inicio = (inicio_orig + timedelta(days=1)).isoformat()
        for u_no_autor in (self.user_empleado, self.user_lider, self.user_gerente):
            self.client.force_authenticate(user=u_no_autor)
            res_drag = self.client.patch(f'/api/reuniones/{reunion_id}/', {
                'fecha_hora_inicio': nuevo_inicio,
            }, format='json')
            self.assertEqual(res_drag.status_code, 403)

        # RRHH (autor) reprograma la reunión -> 200 + envío de correos + avisos internos a los involucrados
        self.client.force_authenticate(user=self.user_rrhh)
        res_mod = self.client.patch(f'/api/reuniones/{reunion_id}/', {
            'fecha_hora_inicio': nuevo_inicio,
            'ubicacion': 'Zoom Link Actualizado',
        }, format='json')
        self.assertEqual(res_mod.status_code, 200)

        destinatarios_email = {dest for m in mail.outbox for dest in m.to}
        self.assertIn(self.lider.email, destinatarios_email)
        self.assertIn(self.empleado.email, destinatarios_email)
        self.assertIn('po@techsol.com', destinatarios_email)

        avisos_internos = Recordatorio.objects.filter(
            usuario__in=[self.lider, self.empleado],
            titulo__icontains='Reunión modificada',
        )
        self.assertEqual(avisos_internos.count(), 2)

    def test_calendario_eventos_unificado_respeta_rbac_estricto_y_sin_n_plus_1(self):
        """El endpoint rápido /api/calendario/eventos/ mantiene aislamiento total por rol y evita tormentas SQL."""
        # Sin autenticación -> 401
        self.client.force_authenticate(user=None)
        self.assertEqual(self.client.get('/api/calendario/eventos/').status_code, 401)

        # Preparar datos sensibles, completados y ajenos
        Financiacion.objects.create(
            proyecto=self.proyecto,
            empresa=self.empresa,
            monto_total=Decimal('900000.00'),
            moneda='ARS',
            fecha_acuerdo=timezone.localdate(),
        )
        ProyectoDia0.objects.create(proyecto=self.proyecto, presupuesto_base=Decimal('50000.00'), phs_inicial=84)
        ProyectoSnapshot.objects.create(proyecto=self.proyecto, numero_corte=1, pv=20.0, ev=20.0, ac=Decimal('5000.00'), phs=82)

        Recordatorio.objects.create(usuario=self.empleado, titulo='Nota propia Lucía', fecha=timezone.localdate())
        Recordatorio.objects.create(usuario=self.rrhh, titulo='Nota privada RRHH', fecha=timezone.localdate())

        Tarea.objects.create(
            proyecto=self.proyecto,
            asignado_a=self.empleado,
            titulo='Tarea Pendiente Lucía',
            descripcion='Activa',
            prioridad='ALTA',
            estado='PENDIENTE',
            fecha_limite=timezone.localdate() + timedelta(days=3),
        )
        Tarea.objects.create(
            proyecto=self.proyecto,
            asignado_a=self.empleado,
            titulo='Tarea Ya Completada',
            descripcion='Finalizada',
            prioridad='MEDIA',
            estado='COMPLETADA',
            fecha_limite=timezone.localdate() + timedelta(days=1),
        )
        Reunion.objects.create(
            proyecto=self.proyecto,
            titulo='Reunión Pendiente',
            tipo_reunion='VIRTUAL',
            completada=False,
            fecha_hora_inicio=timezone.now() + timedelta(days=1),
        )
        Reunion.objects.create(
            proyecto=self.proyecto,
            titulo='Reunión Ya Realizada',
            tipo_reunion='VIRTUAL',
            completada=True,
            fecha_hora_inicio=timezone.now() - timedelta(days=1),
        )

        # 1. EMPLEADO recibe solo sus pendientes y sus notas, sin finanzas, sin PHS, sin estados ni personal global
        self.client.force_authenticate(user=self.user_empleado)
        res_emp = self.client.get('/api/calendario/eventos/')
        self.assertEqual(res_emp.status_code, 200)
        self.assertEqual(res_emp.data['financiaciones'], [])
        self.assertEqual(res_emp.data['personal'], [])
        self.assertEqual([r['titulo'] for r in res_emp.data['recordatorios']], ['Nota propia Lucía'])
        self.assertEqual([t['titulo'] for t in res_emp.data['tareas']], ['Tarea Pendiente Lucía'])
        self.assertEqual([m['titulo'] for m in res_emp.data['reuniones']], ['Reunión Pendiente'])
        self.assertEqual(len(res_emp.data['proyectos']), 1)
        self.assertIsNone(res_emp.data['proyectos'][0]['phs_actual'])
        self.assertEqual(res_emp.data['proyectos'][0]['estados'], [])

        # 2. GERENTE recibe vista completa y número acotado de consultas SQL (sin N+1 al escalar proyectos)
        for idx in range(6):
            p_extra = Proyecto.objects.create(
                nombre=f'Proyecto Escala {idx}',
                descripcion='Test N+1',
                empresa=self.empresa,
                tipo_servicio=['DESARROLLO'],
                lider_proyecto=self.lider,
            )
            EstadoProyecto.objects.create(proyecto=p_extra, estado='TRABAJANDO', razon_cambio='Inicio', cambiado_por=self.rrhh)
            ProyectoSnapshot.objects.create(proyecto=p_extra, numero_corte=1, pv=10.0, ev=10.0, ac=Decimal('1000.00'), phs=79)

        self.client.force_authenticate(user=self.user_gerente)
        from django.test.utils import CaptureQueriesContext
        from django.db import connection
        with CaptureQueriesContext(connection) as ctx:
            res_ger = self.client.get('/api/calendario/eventos/')
        self.assertEqual(res_ger.status_code, 200)
        self.assertLessEqual(len(ctx.captured_queries), 15)
        self.assertEqual(len(res_ger.data['financiaciones']), 1)
        self.assertGreaterEqual(len(res_ger.data['personal']), 4)
        self.assertEqual(len(res_ger.data['proyectos']), 7)


# ==============================================================================
# CAMINO CRÍTICO 8: RESILIENCIA DE LOGIN Y AUTO-INICIALIZACIÓN NO DESTRUCTIVA
# ==============================================================================
class LoginResilienceAndBootstrapTests(TestCase):
    def setUp(self):
        cache.clear()
        self.client = APIClient()

    def test_auto_inicializacion_cuando_base_de_datos_esta_vacia(self):
        """Si un contenedor arranca con 0 usuarios, el primer intento de login auto-inicializa las 6 cuentas base."""
        User.objects.all().delete()
        self.assertEqual(User.objects.count(), 0)

        res = self.client.post('/api/auth/login/', {
            'identificador': 'admin',
            'password': 'admin1234',
        })
        self.assertEqual(res.status_code, 200)
        self.assertEqual(User.objects.count(), 6)
        self.assertEqual(res.data['user']['username'], 'admin')

    def test_ensure_initial_users_no_sobrescribe_usuarios_existentes(self):
        """ensure_initial_users sin --reset-passwords no altera contraseñas ni usuarios cuando la BD ya tiene cuentas."""
        from django.core.management import call_command

        custom_admin = User.objects.create_user(username='admin', email='admin@gestor.com', password='MiClavePersonalizada99!')
        call_command('ensure_initial_users', verbosity=0)

        custom_admin.refresh_from_db()
        self.assertTrue(custom_admin.check_password('MiClavePersonalizada99!'))
        self.assertEqual(User.objects.count(), 1)

    def test_login_tolera_espacios_copiar_pegar_y_diagnostica_bloq_mayus_y_clave_anterior(self):
        """Tolera espacios invisibles al copiar/pegar y diagnostica Bloq Mayús o contraseñas viejas autocompletadas."""
        from django.core.management import call_command

        User.objects.all().delete()
        call_command('ensure_initial_users', verbosity=0)

        # 1. Espacios invisibles al copiar/pegar de una tabla
        res_spaces = self.client.post('/api/auth/login/', {
            'identificador': '  rrhh  ',
            'password': 'rrhh1234  \n',
        })
        self.assertEqual(res_spaces.status_code, 200)

        # 2. Bloq Mayús activado (RRHH1234 en lugar de rrhh1234) -> 401 con diagnóstico explícito
        res_caps = self.client.post('/api/auth/login/', {
            'identificador': 'RRHH',
            'password': 'RRHH1234',
        })
        self.assertEqual(res_caps.status_code, 401)
        self.assertIn('Bloq Mayús', res_caps.data['error'])

        # 3. Contraseña vieja retirada autocompletada por el navegador -> 401 con aviso específico
        res_old = self.client.post('/api/auth/login/', {
            'identificador': 'admin',
            'password': 'AdminPassword2026!',
        })
        self.assertEqual(res_old.status_code, 401)
        self.assertIn('versión anterior', res_old.data['error'])


# ==============================================================================
# CAMINO CRÍTICO 9: SEGURIDAD PERIMETRAL (GEOIP CONO SUR + FAIL2BAN 2 NIVELES)
# ==============================================================================
class PerimeterSecurityGeoIPAndFail2BanTests(TestCase):
    def setUp(self):
        from django.core.management import call_command
        from apps.core.services.security_jail_service import invalidar_cache_seguridad

        cache.clear()
        invalidar_cache_seguridad()
        self.client = APIClient()
        call_command('ensure_initial_users', verbosity=0)
        self.user_rrhh = User.objects.get(username='rrhh')
        self.user_empleado = User.objects.get(username='pedro.dev')

    def tearDown(self):
        from apps.core.services.security_jail_service import invalidar_cache_seguridad
        cache.clear()
        invalidar_cache_seguridad()

    def test_geoip_cono_sur_activo_por_defecto_exime_health_y_es_configurable(self):
        """GeoIP permite AR, UY, CL, PY, BO por defecto, bloquea otros países, exime /api/health/ y permite edición dinámica."""
        ips_cono_sur = {
            'AR': '181.89.138.77',
            'UY': '179.27.0.1',
            'CL': '190.160.0.1',
            'PY': '181.120.0.1',
            'BO': '12.144.82.1',
        }
        for code, ip in ips_cono_sur.items():
            res = self.client.post(
                '/api/auth/login/',
                {'identificador': 'rrhh', 'password': 'rrhh1234'},
                HTTP_X_FORWARDED_FOR=ip,
            )
            self.assertEqual(res.status_code, 200, f"País del Cono Sur {code} ({ip}) debió permitirse")

        # Países fuera del Cono Sur (US, BR, DE) se bloquean con 403
        for code, ip in [('US', '8.8.8.8'), ('BR', '200.160.2.3'), ('DE', '1.178.10.1')]:
            res_ext = self.client.get('/api/proyectos/', HTTP_X_FORWARDED_FOR=ip)
            self.assertEqual(res_ext.status_code, 403)
            self.assertEqual(res_ext.json()['code'], 'geoip_blocked')
            self.assertEqual(res_ext.json()['country'], code)

        # /api/health/ desde US (monitores internos de Render) SIEMPRE debe responder 200 {'status': 'ok'}
        res_health_us = self.client.get('/api/health/', HTTP_X_FORWARDED_FOR='8.8.8.8')
        self.assertEqual(res_health_us.status_code, 200)
        self.assertEqual(res_health_us.json(), {'status': 'ok'})

        # Salvaguarda anti-bloqueo propio: RRHH conectado desde AR no puede quitar AR sin ponerse en lista blanca
        self.client.force_authenticate(user=self.user_rrhh)
        res_self_lock = self.client.patch(
            '/api/seguridad/configuracion/',
            {'paises_permitidos': ['UY', 'CL']},
            format='json',
            HTTP_X_FORWARDED_FOR='181.89.138.77',
        )
        self.assertEqual(res_self_lock.status_code, 400)

        # Configurar dinámicamente: agregar Brasil (BR) y poner 8.8.8.8 en lista blanca
        res_cfg = self.client.patch(
            '/api/seguridad/configuracion/',
            {
                'paises_permitidos': ['AR', 'UY', 'CL', 'PY', 'BO', 'BR'],
                'ips_lista_blanca': '8.8.8.8',
            },
            format='json',
            HTTP_X_FORWARDED_FOR='181.89.138.77',
        )
        self.assertEqual(res_cfg.status_code, 200)

        # Ahora BR y la IP 8.8.8.8 pasan el filtro perimetral (llegan a autenticación 200/401 en vez de 403 GeoIP)
        self.client.force_authenticate(user=None)
        res_br_ok = self.client.post(
            '/api/auth/login/',
            {'identificador': 'rrhh', 'password': 'rrhh1234'},
            HTTP_X_FORWARDED_FOR='200.160.2.3',
        )
        self.assertEqual(res_br_ok.status_code, 200)

        res_us_wl = self.client.post(
            '/api/auth/login/',
            {'identificador': 'rrhh', 'password': 'rrhh1234'},
            HTTP_X_FORWARDED_FOR='8.8.8.8',
        )
        self.assertEqual(res_us_wl.status_code, 200)

    def test_fail2ban_dos_niveles_protege_ip_compartida_honeypot_y_desbloqueo_un_clic(self):
        """Nivel 1 aísla (IP + cuenta) sin bloquear compañeros de oficina, Honeypot banea IP y RRHH desbloquea en 1 clic."""
        # EMPLEADO no tiene acceso al panel de seguridad perimetral
        self.client.force_authenticate(user=self.user_empleado)
        self.assertEqual(self.client.get('/api/seguridad/configuracion/').status_code, 403)
        self.assertEqual(self.client.get('/api/seguridad/bloqueos/').status_code, 403)

        # RRHH ajusta umbral Nivel 1 a 3 intentos para testear rápido
        self.client.force_authenticate(user=self.user_rrhh)
        res_patch = self.client.patch(
            '/api/seguridad/configuracion/',
            {'max_intentos_cuenta': 3, 'max_intentos_ip_global': 10},
            format='json',
        )
        self.assertEqual(res_patch.status_code, 200)
        self.client.force_authenticate(user=None)

        ip_oficina_ar = '181.89.138.77'
        # 2 fallos devuelven 401; al 3.º se activa la celda Nivel 1 (429 fail2ban_locked)
        for idx in range(3):
            r = self.client.post(
                '/api/auth/login/',
                {'identificador': 'pedro.dev', 'password': 'ClaveErronea'},
                HTTP_X_FORWARDED_FOR=ip_oficina_ar,
            )
            if idx < 2:
                self.assertEqual(r.status_code, 401)
            else:
                self.assertEqual(r.status_code, 429)
                self.assertEqual(r.data['code'], 'fail2ban_locked')

        # Incluso con la clave real, pedro.dev sigue bloqueado temporalmente desde esa IP
        r_blocked = self.client.post(
            '/api/auth/login/',
            {'identificador': 'pedro.dev', 'password': 'pedro1234'},
            HTTP_X_FORWARDED_FOR=ip_oficina_ar,
        )
        self.assertEqual(r_blocked.status_code, 429)

        # Compañera en la MISMA IP de oficina (lucia.dev) NO sufre bloqueo y entra con 200 OK
        r_coworker = self.client.post(
            '/api/auth/login/',
            {'identificador': 'lucia.dev', 'password': 'lucia1234'},
            HTTP_X_FORWARDED_FOR=ip_oficina_ar,
        )
        self.assertEqual(r_coworker.status_code, 200)

        # RRHH consulta los bloqueos activos y desbloquea a pedro.dev con 1 clic
        self.client.force_authenticate(user=self.user_rrhh)
        res_list = self.client.get('/api/seguridad/bloqueos/?estado=activos')
        self.assertEqual(res_list.status_code, 200)
        self.assertEqual(res_list.data['resumen']['activos_total'], 1)
        bloqueo_id = res_list.data['results'][0]['id']

        res_unblock = self.client.post(f'/api/seguridad/bloqueos/{bloqueo_id}/desbloquear/')
        self.assertEqual(res_unblock.status_code, 200)

        # pedro.dev puede iniciar sesión de inmediato tras el desbloqueo en 1 clic
        self.client.force_authenticate(user=None)
        r_restored = self.client.post(
            '/api/auth/login/',
            {'identificador': 'pedro.dev', 'password': 'pedro1234'},
            HTTP_X_FORWARDED_FOR=ip_oficina_ar,
        )
        self.assertEqual(r_restored.status_code, 200)

        # Escaneo de ruta trampa Honeypot (/.env) desde otra IP del Cono Sur (UY) -> baneo global inmediato 403
        ip_scanner_uy = '179.27.0.1'
        r_trap = self.client.get('/.env', HTTP_X_FORWARDED_FOR=ip_scanner_uy)
        self.assertEqual(r_trap.status_code, 403)
        self.assertEqual(r_trap.json()['code'], 'honeypot_banned')

        # Queda baneada globalmente en cualquier ruta
        r_after_trap = self.client.post(
            '/api/auth/login/',
            {'identificador': 'rrhh', 'password': 'rrhh1234'},
            HTTP_X_FORWARDED_FOR=ip_scanner_uy,
        )
        self.assertEqual(r_after_trap.status_code, 403)
        self.assertEqual(r_after_trap.json()['code'], 'ip_banned')

        # Desbloqueo masivo en 1 clic libera también la IP del Honeypot
        self.client.force_authenticate(user=self.user_rrhh)
        res_unblock_all = self.client.post('/api/seguridad/bloqueos/desbloquear-todos/')
        self.assertEqual(res_unblock_all.status_code, 200)
        self.assertEqual(res_unblock_all.data['desbloqueados'], 1)


# ==============================================================================
# CAMINO CRÍTICO 10: PERSONAL SIN FECHA + CLAVE TEMPORAL, EMPRESAS Y CORREO API
# ==============================================================================
class OnboardingEmpresaYCorreoTests(BaseCriticalPathTestCase):
    def test_alta_directa_personal_sin_fecha_crea_usuario_temporal_y_exige_cambio_primer_login(self):
        """Registrar personal sin fecha_ingreso genera usuario + clave temporal y bloquea el sistema hasta cambiarla."""
        self.client.force_authenticate(user=self.user_rrhh)
        res_create = self.client.post('/api/personal/', {
            'nombre': 'Sofía',
            'apellido': 'Pérez',
            'email': 'sofia.perez@empresa.com',
            'cargo': 'QA Automation',
            'rol': 'EMPLEADO',
            'activo': True,
        }, format='json')
        self.assertEqual(res_create.status_code, 201)
        self.assertIsNotNone(res_create.data.get('fecha_ingreso'))
        creds = res_create.data.get('credenciales_iniciales')
        self.assertIsNotNone(creds)
        self.assertTrue(creds['debe_cambiar_password'])
        username_gen = creds['username']
        pwd_temp = creds['password_temporal']
        self.assertTrue(len(pwd_temp) >= 8)

        # Primer login con contraseña temporal -> debe_cambiar_password=True
        self.client.force_authenticate(user=None)
        res_login = self.client.post('/api/auth/login/', {
            'identificador': username_gen,
            'password': pwd_temp,
        })
        self.assertEqual(res_login.status_code, 200)
        self.assertTrue(res_login.data['user']['debe_cambiar_password'])
        access_tmp = res_login.data['access']

        # Intentar operar en proyectos antes de cambiar la contraseña temporal -> 403 password_change_required
        api_nuevo = APIClient()
        api_nuevo.credentials(HTTP_AUTHORIZATION=f'Bearer {access_tmp}')
        res_bloqueado = api_nuevo.get('/api/proyectos/')
        self.assertEqual(res_bloqueado.status_code, 403)
        self.assertEqual(res_bloqueado.data.get('code'), 'password_change_required')

        # Cambiar contraseña temporal por definitiva
        res_cambio = api_nuevo.post('/api/personal/cambiar_password/', {
            'password_actual': pwd_temp,
            'password_nuevo': 'MiClaveDefinitiva2026!',
            'password_confirm': 'MiClaveDefinitiva2026!',
        })
        self.assertEqual(res_cambio.status_code, 200)
        self.assertFalse(res_cambio.data.get('debe_cambiar_password'))

        # Tras cambiar contraseña, puede operar normalmente con su nuevo access token
        api_nuevo.credentials(HTTP_AUTHORIZATION=f"Bearer {res_cambio.data['access']}")
        self.assertEqual(api_nuevo.get('/api/proyectos/').status_code, 200)

    def test_empresa_permite_guardar_sin_sitio_web_o_texto_libre(self):
        """Nueva empresa no exige sitio_web ni rechaza formatos sin https://."""
        self.client.force_authenticate(user=self.user_rrhh)
        for idx, val_web in enumerate(['', None, '   ', 'www.cliente-sin-protocolo.com.ar']):
            res = self.client.post('/api/empresas/', {
                'razon_social': f'Empresa Sin Web {idx} SA',
                'nombre_comercial': f'SinWeb{idx}',
                'cuit': f'30-8899001{idx}-5',
                'direccion': 'Av. Mayo 500',
                'telefono': '1144556677',
                'email': f'contacto{idx}@sinweb.com',
                'sitio_web': val_web,
                'contactos': [{
                    'nombre': 'Ana Contacto',
                    'cargo': 'CEO',
                    'telefono': '1144556677',
                    'email': f'ana{idx}@sinweb.com',
                    'es_principal': True,
                }],
            }, format='json')
            self.assertEqual(res.status_code, 201, f'Falló con sitio_web={val_web!r}: {res.data}')

    def test_correo_brevo_api_http_y_diagnostico_invitacion(self):
        """Brevo API HTTP v3 envía vía HTTPS 443 y Invitacion reporta url_activacion y error si no hay config."""
        from unittest.mock import MagicMock, patch

        self.client.force_authenticate(user=self.user_rrhh)

        # 1. Guardar configuración BREVO_API (sin puerto SMTP bloqueable)
        res_cfg = self.client.post('/api/configuracion-email/', {
            'proveedor': 'BREVO_API',
            'password': 'xkeysib-demo-test-key-123456',
            'remitente_default': 'Gestor de Proyectos <remitente@empresa.com>',
            'activo': True,
        }, format='json')
        self.assertEqual(res_cfg.status_code, 201)
        self.assertEqual(res_cfg.data['host'], 'api.brevo.com')
        self.assertEqual(res_cfg.data['port'], 443)

        # 1b. Rechazar con diagnóstico claro si alguien pega una clave SMTP xsmtpsib- en BREVO_API
        res_bad_prefix = self.client.post('/api/configuracion-email/', {
            'proveedor': 'BREVO_API',
            'password': 'xsmtpsib-clave-smtp-incorrecta-para-api',
            'remitente_default': 'Gestor <remitente@empresa.com>',
            'activo': True,
        }, format='json')
        self.assertEqual(res_bad_prefix.status_code, 400)
        self.assertIn('xkeysib-', str(res_bad_prefix.data))

        # 2. Probar envío HTTP mockeando urllib.request.urlopen -> 200 OK
        mock_resp = MagicMock()
        mock_resp.status = 201
        mock_resp.__enter__.return_value = mock_resp
        with patch('apps.core.services.email_service.urllib.request.urlopen', return_value=mock_resp) as mock_url:
            res_test = self.client.post('/api/configuracion-email/probar/', {
                'email_destino': 'destino.real@gmail.com',
            }, format='json')
            self.assertEqual(res_test.status_code, 200)
            self.assertTrue(res_test.data['ok'])
            self.assertTrue(mock_url.called)

        # 2b. Si Brevo bloquea por Authorised IPs (HTTP 401 unrecognised IP), exponer mensaje accionable
        import io
        import urllib.error
        err_body = io.BytesIO(
            b'{"message":"We have detected you are using an unrecognised IP address 186.125.141.72. '
            b'https://app.brevo.com/security/authorised_ips","code":"unauthorized"}'
        )
        http_401 = urllib.error.HTTPError(
            url='https://api.brevo.com/v3/smtp/email',
            code=401,
            msg='Unauthorized',
            hdrs={},
            fp=err_body,
        )
        with patch('apps.core.services.email_service.urllib.request.urlopen', side_effect=http_401):
            res_ip = self.client.post('/api/configuracion-email/probar/', {
                'email_destino': 'destino.real@gmail.com',
            }, format='json')
            self.assertEqual(res_ip.status_code, 400)
            self.assertIn('authorised_ips', res_ip.data['error'])
            self.assertIn('186.125.141.72', res_ip.data['error'])

        # 3. Invitación devuelve url_activacion y estado real del envío
        with patch('apps.core.services.email_service.urllib.request.urlopen', return_value=mock_resp):
            res_inv = self.client.post('/api/invitaciones/', {
                'nombre': 'Marcos',
                'apellido': 'Invitado',
                'email': 'marcos.invitado@gmail.com',
                'cargo': 'Dev',
                'rol': 'EMPLEADO',
            }, format='json')
            self.assertEqual(res_inv.status_code, 201)
            self.assertTrue(res_inv.data['email_enviado'])
            self.assertIn('/activar-cuenta?token=', res_inv.data['url_activacion'])


class PerformanceConsolidatedEndpointsTests(BaseCriticalPathTestCase):
    """Pruebas de regresión para endpoints consolidados sin N+1 y respeto estricto de RBAC."""

    def test_proyecto_detalle_completo_rbac_y_presupuesto_queries(self):
        from django.db import connection
        from django.test.utils import CaptureQueriesContext

        col_pend = self.proyecto.columnas_kanban.order_by('orden').first()
        Tarea.objects.create(
            proyecto=self.proyecto,
            asignado_a=self.empleado,
            titulo='UI Dashboard',
            descripcion='Tarea asignada a empleado',
            prioridad='MEDIA',
            columna_kanban=col_pend,
            fecha_limite=timezone.localdate() + timedelta(days=5),
        )
        Tarea.objects.create(
            proyecto=self.proyecto,
            asignado_a=self.lider,
            titulo='Arquitectura Privada',
            descripcion='Tarea solo de otro miembro',
            prioridad='ALTA',
            columna_kanban=col_pend,
            fecha_limite=timezone.localdate() + timedelta(days=7),
        )
        Financiacion.objects.create(
            proyecto=self.proyecto,
            empresa=self.empresa,
            monto_total=Decimal('500000.00'),
            moneda='ARS',
            forma_pago='CONTADO',
            fecha_acuerdo=timezone.localdate(),
        )

        # 1. Gerente recibe payload completo con presupuesto acotado de queries y sin escrituras en kanban GET
        self.client.force_authenticate(user=self.user_gerente)
        with CaptureQueriesContext(connection) as ctx_gerente:
            res_ger = self.client.get(f'/api/proyectos/{self.proyecto.id}/detalle-completo/')
        self.assertEqual(res_ger.status_code, 200)
        for key in ('proyecto', 'tareas', 'reuniones', 'financiacion', 'personal', 'kanban'):
            self.assertIn(key, res_ger.data)
        self.assertEqual(len(res_ger.data['tareas']), 2)
        self.assertEqual(len(res_ger.data['financiacion']), 1)
        self.assertGreaterEqual(len(res_ger.data['personal']), 1)
        self.assertGreaterEqual(len(res_ger.data['kanban']['columnas']), 3)
        self.assertLessEqual(len(ctx_gerente), 30, f'Demasiadas queries en detalle-completo: {len(ctx_gerente)}')
        kanban_writes = [
            q['sql'] for q in ctx_gerente
            if ('INSERT INTO' in q['sql'] or 'UPDATE' in q['sql']) and 'columnakanban' in q['sql'].lower()
        ]
        self.assertEqual(kanban_writes, [], 'No debería reescribir Columnas Kanban cuando ya existen')

        # 2. Empleado del proyecto ve únicamente sus propias tareas y cero finanzas/PHS/historial/personal
        self.client.force_authenticate(user=self.user_empleado)
        res_emp = self.client.get(f'/api/proyectos/{self.proyecto.id}/detalle-completo/')
        self.assertEqual(res_emp.status_code, 200)
        self.assertEqual(res_emp.data['financiacion'], [])
        self.assertEqual(res_emp.data['personal'], [])
        self.assertEqual(res_emp.data['proyecto'].get('estados'), [])
        self.assertIsNone(res_emp.data['proyecto'].get('phs_actual'))
        self.assertIsNone(res_emp.data['proyecto'].get('nivel_riesgo_actual'))
        self.assertFalse(res_emp.data['proyecto'].get('tiene_perfil_dia0'))
        self.assertIsNone(res_emp.data['proyecto'].get('alerta_snapshot_pendiente'))
        self.assertEqual(len(res_emp.data['tareas']), 1)
        self.assertEqual(res_emp.data['tareas'][0]['titulo'], 'UI Dashboard')
        kanban_card_titles = [
            t['titulo']
            for col in res_emp.data['kanban']['columnas']
            for t in col['tareas']
        ]
        self.assertEqual(kanban_card_titles, ['UI Dashboard'])

        # 3. Empleado ajeno no puede acceder al detalle completo
        self.client.force_authenticate(user=self.user_externo)
        res_ext = self.client.get(f'/api/proyectos/{self.proyecto.id}/detalle-completo/')
        self.assertIn(res_ext.status_code, (403, 404))

    def test_tablero_completo_rbac_y_presupuesto_queries(self):
        from django.db import connection
        from django.test.utils import CaptureQueriesContext

        Financiacion.objects.create(
            proyecto=self.proyecto,
            empresa=self.empresa,
            monto_total=Decimal('250000.00'),
            moneda='ARS',
            forma_pago='CONTADO',
            fecha_acuerdo=timezone.localdate(),
        )

        # Empleados (común o líder) no pueden ver métricas del tablero gerencial
        for u in (self.user_empleado, self.user_lider, self.user_externo):
            self.client.force_authenticate(user=u)
            res_forbidden = self.client.get('/api/metricas/tablero-completo/')
            self.assertEqual(res_forbidden.status_code, 403)

        # Gerente recibe las 7 secciones en 1 sola llamada con queries acotadas
        self.client.force_authenticate(user=self.user_gerente)
        with CaptureQueriesContext(connection) as ctx_tab:
            res_ok = self.client.get('/api/metricas/tablero-completo/')
        self.assertEqual(res_ok.status_code, 200)
        expected_keys = (
            'resumen_general',
            'proyectos_por_estado',
            'tareas_por_programador',
            'resumen_financiero',
            'proximas_reuniones',
            'carga_trabajo',
            'proyectos_por_vencer',
        )
        for key in expected_keys:
            self.assertIn(key, res_ok.data)
        self.assertGreaterEqual(res_ok.data['resumen_general']['total_proyectos'], 1)
        self.assertLessEqual(len(ctx_tab), 25, f'Demasiadas queries en tablero-completo: {len(ctx_tab)}')


class WorkflowFixesRegressionTests(BaseCriticalPathTestCase):
    """Regresión para Kanban, emails de asignación/proyecto y cierre post-reunión."""

    def test_kanban_estado_actual_y_mover_tarjeta_actualiza_estado_y_orden(self):
        col_por_hacer = self.proyecto.columnas_kanban.get(nombre='Por hacer')
        col_progreso = self.proyecto.columnas_kanban.get(nombre='En Progreso')
        col_completada = self.proyecto.columnas_kanban.get(nombre='Completada')

        t_emp = Tarea.objects.create(
            proyecto=self.proyecto,
            asignado_a=self.empleado,
            titulo='Tarjeta Propia Empleado',
            descripcion='Movible por empleado asignado',
            prioridad='MEDIA',
            columna_kanban=col_por_hacer,
            fecha_limite=timezone.localdate() + timedelta(days=5),
        )
        t_otra = Tarea.objects.create(
            proyecto=self.proyecto,
            asignado_a=self.lider,
            titulo='Tarjeta Otro Integrante',
            descripcion='No movible por empleado común',
            prioridad='ALTA',
            columna_kanban=col_por_hacer,
            fecha_limite=timezone.localdate() + timedelta(days=6),
        )

        # GERENTE ve estado_actual del proyecto; EMPLEADO recibe None
        self.client.force_authenticate(user=self.user_gerente)
        res_board_ger = self.client.get(f'/api/proyectos/{self.proyecto.id}/kanban/')
        self.assertEqual(res_board_ger.status_code, 200)
        self.assertEqual(res_board_ger.data.get('estado_actual'), 'TRABAJANDO')

        self.client.force_authenticate(user=self.user_empleado)
        res_board_emp = self.client.get(f'/api/proyectos/{self.proyecto.id}/kanban/')
        self.assertEqual(res_board_emp.status_code, 200)
        self.assertIsNone(res_board_emp.data.get('estado_actual'))

        # EMPLEADO asignado mueve su propia tarjeta -> En Progreso -> Completada
        res_m1 = self.client.post(f'/api/proyectos/{self.proyecto.id}/kanban/mover-tarjeta/', {
            'tarea_id': str(t_emp.id),
            'columna_destino_id': str(col_progreso.id),
            'nuevo_orden': 0,
        }, format='json')
        self.assertEqual(res_m1.status_code, 200)
        t_emp.refresh_from_db()
        self.assertEqual(t_emp.estado, 'EN_PROGRESO')
        self.assertEqual(t_emp.columna_kanban_id, col_progreso.id)

        # EMPLEADO NO puede mover tarjeta de otro compañero
        res_forb = self.client.post(f'/api/proyectos/{self.proyecto.id}/kanban/mover-tarjeta/', {
            'tarea_id': str(t_otra.id),
            'columna_destino_id': str(col_completada.id),
            'nuevo_orden': 0,
        }, format='json')
        self.assertEqual(res_forb.status_code, 403)

        # RRHH sí puede mover tarjeta a Completada y persiste estado y orden
        self.client.force_authenticate(user=self.user_rrhh)
        res_rrhh = self.client.post(f'/api/proyectos/{self.proyecto.id}/kanban/mover-tarjeta/', {
            'tarea_id': str(t_emp.id),
            'columna_destino_id': str(col_completada.id),
            'nuevo_orden': 0,
        }, format='json')
        self.assertEqual(res_rrhh.status_code, 200)
        t_emp.refresh_from_db()
        self.assertEqual(t_emp.estado, 'COMPLETADA')
        self.assertIsNotNone(t_emp.fecha_completada)

    def test_emails_asignacion_tarea_reasignacion_y_nuevo_proyecto(self):
        from django.core import mail

        self.client.force_authenticate(user=self.user_rrhh)
        mail.outbox.clear()

        # 1. Al crear proyecto con equipo_ids y lider_proyecto, notifica por defecto a ambos
        res_proy = self.client.post('/api/proyectos/', {
            'nombre': 'Proyecto Emails Notif',
            'descripcion': 'Prueba emails equipo',
            'empresa': str(self.empresa.id),
            'tipo_servicio': ['DESARROLLO'],
            'lider_proyecto': str(self.lider.id),
            'equipo_ids': [str(self.empleado.id)],
        }, format='json')
        self.assertEqual(res_proy.status_code, 201)
        destinatarios_proy = {dest for m in mail.outbox for dest in m.to}
        self.assertIn(self.empleado.email, destinatarios_proy)
        self.assertIn(self.lider.email, destinatarios_proy)

        # 2. Al crear tarea y al reasignar tarea a otro personal, envía email
        mail.outbox.clear()
        res_t = self.client.post('/api/tareas/', {
            'proyecto': str(self.proyecto.id),
            'asignado_a': str(self.empleado.id),
            'titulo': 'Tarea Notificada',
            'descripcion': 'Envío inicial',
            'prioridad': 'MEDIA',
            'fecha_limite': str(timezone.localdate() + timedelta(days=3)),
        }, format='json')
        self.assertEqual(res_t.status_code, 201)
        self.assertTrue(any(self.empleado.email in m.to for m in mail.outbox))

        mail.outbox.clear()
        res_reasignar = self.client.patch(f"/api/tareas/{res_t.data['id']}/", {
            'asignado_a': str(self.empleado_ajeno.id),
        }, format='json')
        self.assertEqual(res_reasignar.status_code, 200)
        destinatarios_reasig = {dest for m in mail.outbox for dest in m.to}
        self.assertIn(self.empleado_ajeno.email, destinatarios_reasig)

    def test_reunion_cierre_post_reunion_permite_guardar_resultado_y_acta(self):
        self.client.force_authenticate(user=self.user_rrhh)
        res_crea = self.client.post('/api/reuniones/', {
            'proyecto': str(self.proyecto.id),
            'titulo': 'Sync Semanal Cliente',
            'tipo_reunion': 'VIRTUAL',
            'fecha_hora_inicio': (timezone.now() + timedelta(days=1)).isoformat(),
            'participantes_internos_ids': [str(self.gerente.id)],
        }, format='json')
        self.assertEqual(res_crea.status_code, 201)
        reunion_id = res_crea.data['id']

        # Gerente marca reunión como completada y registra evaluación y acta
        self.client.force_authenticate(user=self.user_gerente)
        res_comp = self.client.post(f'/api/reuniones/{reunion_id}/completar/')
        self.assertEqual(res_comp.status_code, 200)
        self.assertTrue(res_comp.data['completada'])

        res_cierre = self.client.patch(f'/api/reuniones/{reunion_id}/', {
            'resultado': 'EXCELENTE',
            'compromisos': 'Enviar presupuesto firmado el viernes',
            'acta': 'Acuerdos validados sin objeciones.',
        }, format='json')
        self.assertEqual(res_cierre.status_code, 200)
        self.assertEqual(res_cierre.data['resultado'], 'EXCELENTE')

        # Gerente sigue sin poder alterar título o agenda de reunión impuesta por RRHH
        res_titulo = self.client.patch(f'/api/reuniones/{reunion_id}/', {
            'titulo': 'Título alterado sin permiso',
        }, format='json')
        self.assertEqual(res_titulo.status_code, 403)





