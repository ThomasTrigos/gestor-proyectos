import base64
import json
import logging
import os
import sys
import threading
import urllib.error
import urllib.request
from email.utils import parseaddr
from django.core.mail import get_connection, EmailMultiAlternatives
from django.conf import settings
from django.db import close_old_connections
from django.utils.html import escape

logger = logging.getLogger(__name__)

PROVEEDORES_HTTP_API = {'BREVO_API', 'RESEND'}


def despachar_en_background(fn, *args, **kwargs):
    """
    Ejecuta tareas de envío de correo en un hilo secundario no bloqueante en producción/desarrollo
    para que las peticiones HTTP (crear/mover reuniones o tareas) respondan al instante (<150ms),
    manteniendo ejecución síncrona determinista durante la corrida de tests automatizados.
    """
    email_backend = getattr(settings, 'EMAIL_BACKEND', '')
    if 'test' in sys.argv or email_backend.endswith('locmem.EmailBackend'):
        return fn(*args, **kwargs)

    def _runner():
        close_old_connections()
        try:
            fn(*args, **kwargs)
        except Exception as exc:
            logger.error(f"Error en tarea de email en segundo plano ({fn.__name__}): {exc}")
        finally:
            close_old_connections()

    hilo = threading.Thread(target=_runner, daemon=True)
    hilo.start()
    return True


def _es_entorno_test_locmem() -> bool:
    email_backend = getattr(settings, 'EMAIL_BACKEND', '')
    return ('test' in sys.argv) or email_backend.endswith('locmem.EmailBackend')


def obtener_config_entorno_respaldo():
    """
    Construye una ConfiguracionEmail en memoria desde variables de entorno (BREVO_API_KEY,
    RESEND_API_KEY o EMAIL_HOST + EMAIL_HOST_USER + EMAIL_HOST_PASSWORD) si no hay una activa en BD.
    """
    from apps.core.models import ConfiguracionEmail

    remitente_env = os.getenv('DEFAULT_FROM_EMAIL', getattr(settings, 'DEFAULT_FROM_EMAIL', 'noreply@gestorproyectos.com'))

    brevo_key = os.getenv('BREVO_API_KEY', '').strip()
    if brevo_key:
        c = ConfiguracionEmail(
            proveedor='BREVO_API',
            host='api.brevo.com',
            port=443,
            usuario='api-key',
            use_tls=True,
            use_ssl=False,
            remitente_default=remitente_env,
            activo=True,
        )
        c.set_password(brevo_key)
        return c

    resend_key = os.getenv('RESEND_API_KEY', '').strip()
    if resend_key:
        c = ConfiguracionEmail(
            proveedor='RESEND',
            host='api.resend.com',
            port=443,
            usuario='resend',
            use_tls=True,
            use_ssl=False,
            remitente_default=remitente_env,
            activo=True,
        )
        c.set_password(resend_key)
        return c

    smtp_host = os.getenv('EMAIL_HOST', '').strip()
    smtp_user = os.getenv('EMAIL_HOST_USER', '').strip()
    smtp_pass = os.getenv('EMAIL_HOST_PASSWORD', '').strip()
    if smtp_host and smtp_user and smtp_pass:
        c = ConfiguracionEmail(
            proveedor='OTRO',
            host=smtp_host,
            port=int(os.getenv('EMAIL_PORT', 587)),
            usuario=smtp_user,
            use_tls=os.getenv('EMAIL_USE_TLS', 'True').lower() in ('true', '1'),
            use_ssl=os.getenv('EMAIL_USE_SSL', 'False').lower() in ('true', '1'),
            remitente_default=remitente_env or smtp_user,
            activo=True,
        )
        c.set_password(smtp_pass)
        return c

    return None


def _resolver_config_email(config_especifica=None):
    if config_especifica is not None:
        return config_especifica
    try:
        from apps.core.models import ConfiguracionEmail
        config = ConfiguracionEmail.objects.filter(activo=True).first()
        if config:
            return config
    except Exception as e:
        logger.warning(f"No se pudo consultar ConfiguracionEmail activa de BD: {e}")
    return obtener_config_entorno_respaldo()


def obtener_conexion_email(config_especifica=None):
    """
    Retorna una tupla (conexion_o_None, remitente_default).
    Mantiene compatibilidad con callers existentes.
    """
    config = _resolver_config_email(config_especifica)
    if config and config.proveedor not in PROVEEDORES_HTTP_API:
        password = config.get_password()
        conexion = get_connection(
            backend='django.core.mail.backends.smtp.EmailBackend',
            host=config.host,
            port=config.port,
            username=config.usuario,
            password=password,
            use_tls=config.use_tls,
            use_ssl=config.use_ssl,
            timeout=10,
        )
        remitente = config.remitente_default or config.usuario
        return conexion, remitente

    if config and config.proveedor in PROVEEDORES_HTTP_API:
        remitente = config.remitente_default or getattr(settings, 'DEFAULT_FROM_EMAIL', 'noreply@gestorproyectos.com')
        return None, remitente

    remitente_global = getattr(settings, 'DEFAULT_FROM_EMAIL', 'noreply@gestorproyectos.com')
    return None, remitente_global


def _parsear_remitente(remitente: str) -> tuple[str, str]:
    nombre, email = parseaddr((remitente or '').strip())
    if not email:
        email = getattr(settings, 'DEFAULT_FROM_EMAIL', 'noreply@gestorproyectos.com')
        if '<' in email:
            nombre2, email2 = parseaddr(email)
            return nombre2 or 'Gestor de Proyectos', email2
    return (nombre or 'Gestor de Proyectos'), email


def _enviar_por_http_api(config, remitente: str, destinatarios: list[str], asunto: str, cuerpo_texto: str, cuerpo_html: str, adjunto_ics=None):
    api_key = (config.get_password() or '').strip()
    if not api_key:
        raise ValueError(f"La configuración de {config.get_proveedor_display()} no tiene una API Key almacenada.")

    nombre_sender, email_sender = _parsear_remitente(remitente)
    to_limpios = [d.strip() for d in destinatarios if d and d.strip()]
    if not to_limpios:
        raise ValueError("No se especificó un correo destinatario válido.")

    if config.proveedor == 'BREVO_API':
        payload = {
            'sender': {'name': nombre_sender, 'email': email_sender},
            'to': [{'email': d} for d in to_limpios],
            'subject': asunto,
            'htmlContent': cuerpo_html,
            'textContent': cuerpo_texto,
        }
        if adjunto_ics:
            nombre_ics, contenido_ics = adjunto_ics
            raw_bytes = contenido_ics.encode('utf-8') if isinstance(contenido_ics, str) else contenido_ics
            payload['attachment'] = [{
                'name': nombre_ics,
                'content': base64.b64encode(raw_bytes).decode('ascii'),
            }]
        req = urllib.request.Request(
            'https://api.brevo.com/v3/smtp/email',
            data=json.dumps(payload).encode('utf-8'),
            headers={
                'accept': 'application/json',
                'content-type': 'application/json',
                'api-key': api_key,
            },
            method='POST',
        )
    elif config.proveedor == 'RESEND':
        payload = {
            'from': f"{nombre_sender} <{email_sender}>",
            'to': to_limpios,
            'subject': asunto,
            'html': cuerpo_html,
            'text': cuerpo_texto,
        }
        if adjunto_ics:
            nombre_ics, contenido_ics = adjunto_ics
            raw_bytes = contenido_ics.encode('utf-8') if isinstance(contenido_ics, str) else contenido_ics
            payload['attachments'] = [{
                'filename': nombre_ics,
                'content': base64.b64encode(raw_bytes).decode('ascii'),
            }]
        req = urllib.request.Request(
            'https://api.resend.com/emails',
            data=json.dumps(payload).encode('utf-8'),
            headers={
                'accept': 'application/json',
                'content-type': 'application/json',
                'Authorization': f'Bearer {api_key}',
            },
            method='POST',
        )
    else:
        raise ValueError(f"Proveedor HTTP no soportado: {config.proveedor}")

    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            if resp.status not in (200, 201, 202):
                raise RuntimeError(f"Respuesta inesperada HTTP {resp.status} del proveedor de correo.")
            return True
    except urllib.error.HTTPError as http_err:
        body_err = ''
        try:
            body_err = http_err.read().decode('utf-8', errors='ignore')
        except Exception:
            pass
        if 'unrecognised ip' in body_err.lower() or 'authorised_ips' in body_err.lower():
            import re
            ip_match = re.search(r'\b(?:\d{1,3}\.){3}\d{1,3}\b', body_err)
            ip_txt = f" ({ip_match.group(0)})" if ip_match else ""
            raise RuntimeError(
                f"Brevo bloqueó el envío porque tiene activa la protección de 'Authorised IPs' y la IP de este servidor{ip_txt} no figura autorizada. "
                "Entra a https://app.brevo.com/security/authorised_ips y desactiva la restricción de IPs (recomendado en Render, ya que sus IPs son dinámicas)."
            ) from http_err
        raise RuntimeError(f"HTTP {http_err.code} desde {config.proveedor}: {body_err[:240]}") from http_err


def _enviar_correo_unificado(
    destinatarios: list[str],
    asunto: str,
    cuerpo_texto: str,
    cuerpo_html: str,
    config_especifica=None,
    adjunto_ics=None,
    raise_on_error: bool = False,
) -> tuple[bool, str | None]:
    """
    Despachador centralizado (HTTPS API 443 + SMTP + LocMem en tests).
    Retorna (enviado: bool, mensaje_error: str | None).
    """
    config = _resolver_config_email(config_especifica)
    to_limpios = [d.strip() for d in (destinatarios or []) if d and d.strip()]
    if not to_limpios:
        msg = "No hay dirección de correo destinataria válida."
        if raise_on_error:
            raise ValueError(msg)
        return False, msg

    if config and config.proveedor in PROVEEDORES_HTTP_API:
        remitente = config.remitente_default or getattr(settings, 'DEFAULT_FROM_EMAIL', 'noreply@gestorproyectos.com')
        try:
            _enviar_por_http_api(
                config=config,
                remitente=remitente,
                destinatarios=to_limpios,
                asunto=asunto,
                cuerpo_texto=cuerpo_texto,
                cuerpo_html=cuerpo_html,
                adjunto_ics=adjunto_ics,
            )
            return True, None
        except Exception as exc:
            logger.error(f"Error enviando email por {config.proveedor} a {to_limpios}: {exc}")
            if raise_on_error:
                raise
            return False, str(exc)

    if config is None:
        if _es_entorno_test_locmem():
            remitente = getattr(settings, 'DEFAULT_FROM_EMAIL', 'noreply@gestorproyectos.com')
            conexion = None
        else:
            msg = "No existe ninguna configuración de correo activa en ConfiguracionEmail (ni API Key en variables de entorno)."
            logger.warning(msg)
            if raise_on_error:
                raise ValueError(msg)
            return False, msg
    else:
        conexion, remitente = obtener_conexion_email(config_especifica=config)

    msg = EmailMultiAlternatives(
        subject=asunto,
        body=cuerpo_texto,
        from_email=remitente,
        to=to_limpios,
        connection=conexion,
    )
    msg.attach_alternative(cuerpo_html, "text/html")
    if adjunto_ics:
        nombre_ics, contenido_ics = adjunto_ics
        msg.attach(nombre_ics, contenido_ics, 'text/calendar')

    try:
        sent = msg.send(fail_silently=False)
        return bool(sent), (None if sent else "El backend de correo no confirmó la entrega del mensaje.")
    except Exception as exc:
        logger.error(f"Error SMTP al enviar email a {to_limpios}: {exc}")
        if raise_on_error:
            raise
        err_lower = str(exc).lower()
        if 'timed out' in err_lower or 'unreachable' in err_lower or 'connection refused' in err_lower:
            return False, (
                "El servidor SMTP no respondió (posible bloqueo de puertos 587/465 en Render Free Tier). "
                "Recomendado: configurar Brevo API HTTP v3 (Puerto 443) en Configuración > Config. Correo."
            )
        return False, str(exc)


def enviar_email_tarea(tarea, ics_content=None):
    import uuid
    if not tarea.asignado_a or not getattr(tarea.asignado_a, 'email', None):
        logger.warning(f"No se pudo enviar email de tarea '{tarea.titulo}': profesional sin correo.")
        return False

    asunto = f"Nueva tarea asignada: {tarea.titulo}"
    if not getattr(tarea, 'token_confirmacion', None):
        tarea.token_confirmacion = uuid.uuid4()
        tarea.save(update_fields=['token_confirmacion'])
    token = tarea.token_confirmacion
    url_confirmacion = f"{settings.FRONTEND_URL}/tareas/{tarea.id}/confirmar?token={token}"

    nombre_seguro = escape(tarea.asignado_a.nombre) if tarea.asignado_a else 'Estimado/a'
    proyecto_nombre = tarea.proyecto.nombre if tarea.proyecto else '-'
    proyecto_seguro = escape(proyecto_nombre)
    titulo_seguro = escape(tarea.titulo)
    descripcion_segura = escape(tarea.descripcion or '')

    fecha_inicio_html = f"<p><strong>Fecha de Inicio:</strong> {tarea.fecha_inicio}</p>" if tarea.fecha_inicio else ""
    cuerpo_texto = (
        f"Hola {tarea.asignado_a.nombre},\n\n"
        f"Recibiste una nueva tarea en el proyecto \"{proyecto_nombre}\":\n"
        f"- Título: {tarea.titulo}\n"
        f"- Prioridad: {tarea.get_prioridad_display()}\n"
        f"- Fecha Límite: {tarea.fecha_limite}\n"
        f"- Confirmar lectura: {url_confirmacion}\n"
    )
    mensaje_html = f"""
    <h2>Hola {nombre_seguro},</h2>
    <p>Se te ha asignado una nueva tarea en el proyecto <strong>{proyecto_seguro}</strong>.</p>
    <p><strong>Título:</strong> {titulo_seguro}</p>
    <p><strong>Descripción:</strong> {descripcion_segura}</p>
    <p><strong>Prioridad:</strong> {tarea.get_prioridad_display()}</p>
    {fecha_inicio_html}
    <p><strong>Fecha Límite:</strong> {tarea.fecha_limite}</p>
    <br>
    <a href="{url_confirmacion}" style="padding:10px 15px; background-color:#28a745; color:white; text-decoration:none; border-radius:5px;">Confirmar Lectura</a>
    """
    ok, err = _enviar_correo_unificado(
        destinatarios=[tarea.asignado_a.email],
        asunto=asunto,
        cuerpo_texto=cuerpo_texto,
        cuerpo_html=mensaje_html,
        adjunto_ics=('tarea.ics', ics_content) if ics_content else None,
    )
    if not ok:
        logger.warning(f"No se pudo enviar email de tarea {tarea.id} a {tarea.asignado_a.email}: {err}")
    return ok


def enviar_email_reunion(reunion, ics_content=None):
    asunto = f"Invitación a reunión: {reunion.titulo}"
    titulo_seguro = escape(reunion.titulo)
    proyecto_seguro = escape(reunion.proyecto.nombre if reunion.proyecto else '-')
    descripcion_segura = escape(reunion.descripcion or '')
    ubicacion_segura = escape(reunion.ubicacion or '-')
    adjunto = ('reunion.ics', ics_content) if ics_content else None

    for partic_int in reunion.participantes_internos.all():
        personal = partic_int.personal
        nombre_seguro = escape(personal.nombre)
        mensaje_html = f"""
        <h2>Hola {nombre_seguro},</h2>
        <p>Has sido invitado a una reunión del proyecto <strong>{proyecto_seguro}</strong>.</p>
        <p><strong>Título:</strong> {titulo_seguro}</p>
        <p><strong>Descripción:</strong> {descripcion_segura}</p>
        <p><strong>Fecha y Hora:</strong> {reunion.fecha_hora_inicio} a {reunion.fecha_hora_fin}</p>
        <p><strong>Ubicación/Link:</strong> {ubicacion_segura}</p>
        """
        _enviar_correo_unificado(
            destinatarios=[personal.email],
            asunto=asunto,
            cuerpo_texto="Por favor, visualice este email en un cliente que soporte HTML.",
            cuerpo_html=mensaje_html,
            adjunto_ics=adjunto,
        )

    for partic_ext in reunion.participantes_externos.all():
        if partic_ext.email:
            nombre_ext_seguro = escape(partic_ext.nombre)
            mensaje_html = f"""
            <h2>Hola {nombre_ext_seguro},</h2>
            <p>Has sido invitado a una reunión del proyecto <strong>{proyecto_seguro}</strong>.</p>
            <p><strong>Título:</strong> {titulo_seguro}</p>
            <p><strong>Descripción:</strong> {descripcion_segura}</p>
            <p><strong>Fecha y Hora:</strong> {reunion.fecha_hora_inicio} a {reunion.fecha_hora_fin}</p>
            <p><strong>Ubicación/Link:</strong> {ubicacion_segura}</p>
            """
            _enviar_correo_unificado(
                destinatarios=[partic_ext.email],
                asunto=asunto,
                cuerpo_texto="Por favor, visualice este email en un cliente que soporte HTML.",
                cuerpo_html=mensaje_html,
                adjunto_ics=adjunto,
            )


def obtener_personal_involucrado_reunion(reunion):
    involucrados = {}
    internos_qs = list(reunion.participantes_internos.select_related('personal').all())
    for pi in internos_qs:
        if pi.personal and pi.personal.activo:
            involucrados[pi.personal.id] = pi.personal

    if not involucrados and reunion.proyecto:
        if reunion.proyecto.lider_proyecto and reunion.proyecto.lider_proyecto.activo:
            involucrados[reunion.proyecto.lider_proyecto.id] = reunion.proyecto.lider_proyecto
        for eq in reunion.proyecto.equipo_asignaciones.select_related('personal').all():
            if eq.personal and eq.personal.activo:
                involucrados[eq.personal.id] = eq.personal

    return list(involucrados.values())


def enviar_email_modificacion_reunion(reunion, cambios_lista, ics_content=None):
    asunto = f"🔄 Reunión actualizada: {reunion.titulo}"
    titulo_seguro = escape(reunion.titulo)
    proyecto_seguro = escape(reunion.proyecto.nombre if reunion.proyecto else 'General')
    descripcion_segura = escape(reunion.descripcion or '-')
    ubicacion_segura = escape(reunion.ubicacion or '-')
    cambios_html = "".join(f"<li>{escape(c)}</li>" for c in (cambios_lista or []))
    fin_txt = f" a {reunion.fecha_hora_fin}" if reunion.fecha_hora_fin else ""
    adjunto = ('reunion_actualizada.ics', ics_content) if ics_content else None

    destinatarios_internos = obtener_personal_involucrado_reunion(reunion)
    enviados = 0

    for personal in destinatarios_internos:
        if not personal.email:
            continue
        nombre_seguro = escape(personal.nombre)
        mensaje_html = f"""
        <div style="font-family: Arial, sans-serif; max-width: 600px; margin: 0 auto; padding: 20px; border: 1px solid #e2e8f0; border-radius: 8px;">
            <h2 style="color: #d97706; margin-top: 0;">🔄 Actualización de Reunión</h2>
            <p>Hola <strong>{nombre_seguro}</strong>,</p>
            <p>Se han modificado los detalles de una reunión en la que estás involucrado/a (Proyecto: <strong>{proyecto_seguro}</strong>).</p>
            <div style="background-color: #fffbeb; padding: 14px; border-left: 4px solid #f59e0b; border-radius: 4px; margin: 14px 0;">
                <strong>Cambios registrados:</strong>
                <ul style="margin: 8px 0 0 0; padding-left: 18px;">{cambios_html}</ul>
            </div>
            <p><strong>Título:</strong> {titulo_seguro}</p>
            <p><strong>Nueva Fecha y Hora:</strong> {reunion.fecha_hora_inicio}{fin_txt}</p>
            <p><strong>Ubicación / Enlace:</strong> {ubicacion_segura}</p>
            <p><strong>Descripción:</strong> {descripcion_segura}</p>
        </div>
        """
        ok, _ = _enviar_correo_unificado(
            destinatarios=[personal.email],
            asunto=asunto,
            cuerpo_texto=f"Se actualizó la reunión '{reunion.titulo}'. Cambios: {'; '.join(cambios_lista or [])}",
            cuerpo_html=mensaje_html,
            adjunto_ics=adjunto,
        )
        if ok:
            enviados += 1

    for partic_ext in reunion.participantes_externos.all():
        if partic_ext.email:
            nombre_ext_seguro = escape(partic_ext.nombre)
            mensaje_html = f"""
            <div style="font-family: Arial, sans-serif; max-width: 600px; margin: 0 auto; padding: 20px; border: 1px solid #e2e8f0; border-radius: 8px;">
                <h2 style="color: #d97706; margin-top: 0;">🔄 Actualización de Reunión</h2>
                <p>Hola <strong>{nombre_ext_seguro}</strong>,</p>
                <p>Se han actualizado los datos de la reunión <strong>{titulo_seguro}</strong> ({proyecto_seguro}).</p>
                <div style="background-color: #fffbeb; padding: 14px; border-left: 4px solid #f59e0b; border-radius: 4px; margin: 14px 0;">
                    <strong>Cambios registrados:</strong>
                    <ul style="margin: 8px 0 0 0; padding-left: 18px;">{cambios_html}</ul>
                </div>
                <p><strong>Nueva Fecha y Hora:</strong> {reunion.fecha_hora_inicio}{fin_txt}</p>
                <p><strong>Ubicación / Enlace:</strong> {ubicacion_segura}</p>
            </div>
            """
            ok, _ = _enviar_correo_unificado(
                destinatarios=[partic_ext.email],
                asunto=asunto,
                cuerpo_texto=f"Se actualizó la reunión '{reunion.titulo}'. Cambios: {'; '.join(cambios_lista or [])}",
                cuerpo_html=mensaje_html,
                adjunto_ics=adjunto,
            )
            if ok:
                enviados += 1

    return enviados


def enviar_email_equipo(proyecto, personal, es_lider: bool = False):
    if not personal or not getattr(personal, 'email', None):
        logger.warning(f"No se pudo enviar email de proyecto '{proyecto.nombre}': profesional sin correo.")
        return False

    rol_texto = "como Líder del Proyecto" if es_lider else "al equipo del proyecto"
    asunto = f"Incorporación al proyecto: {proyecto.nombre}"
    token = personal.token_confirmacion
    url = f"{settings.FRONTEND_URL}/proyectos/{proyecto.id}?token={token}"
    nombre_seguro = escape(personal.nombre)
    proyecto_seguro = escape(proyecto.nombre)

    cuerpo_texto = (
        f"Hola {personal.nombre},\n\n"
        f"Has sido agregado {rol_texto} \"{proyecto.nombre}\".\n"
        f"Puedes consultarlo en: {url}\n"
    )
    mensaje_html = f"""
    <h2>Hola {nombre_seguro},</h2>
    <p>Has sido incorporado {rol_texto} <strong>{proyecto_seguro}</strong>.</p>
    <br>
    <a href="{url}" style="padding:10px 15px; background-color:#007bff; color:white; text-decoration:none; border-radius:5px;">Ver Proyecto</a>
    """
    ok, err = _enviar_correo_unificado(
        destinatarios=[personal.email],
        asunto=asunto,
        cuerpo_texto=cuerpo_texto,
        cuerpo_html=mensaje_html,
    )
    if not ok:
        logger.warning(f"No se pudo enviar email de proyecto {proyecto.id} a {personal.email}: {err}")
    return ok


def enviar_email_recordatorio(recordatorio):
    destinatario = recordatorio.email_destino or (recordatorio.usuario.email if recordatorio.usuario else None)
    if not destinatario:
        return False

    asunto = f"⏰ Recordatorio: {recordatorio.titulo}"
    hora_str = f" a las {recordatorio.hora.strftime('%H:%M')}" if recordatorio.hora else ""
    nombre_seguro = escape(recordatorio.usuario.nombre) if recordatorio.usuario else ''
    titulo_seguro = escape(recordatorio.titulo)
    descripcion_segura = escape(recordatorio.descripcion or '')

    mensaje_html = f"""
    <div style="font-family: Arial, sans-serif; max-width: 600px; margin: 0 auto; padding: 20px; border: 1px solid #e2e8f0; border-radius: 8px;">
        <h2 style="color: #4f46e5; margin-top: 0;">⏰ Recordatorio / Nota Programada</h2>
        <p>Hola <strong>{nombre_seguro}</strong>,</p>
        <p>Te enviamos la nota que programaste para recordar:</p>
        <div style="background-color: #f8fafc; padding: 16px; border-left: 4px solid #4f46e5; border-radius: 4px; margin: 16px 0;">
            <h3 style="margin: 0 0 8px 0; color: #1e293b; font-size: 18px;">{titulo_seguro}</h3>
            {f'<p style="margin: 0; color: #475569; font-size: 14px; white-space: pre-wrap;">{descripcion_segura}</p>' if recordatorio.descripcion else ''}
        </div>
        <p style="font-size: 13px; color: #64748b;">
            📅 <strong>Fecha programada:</strong> {recordatorio.fecha}{hora_str}<br>
            ⭐ <strong>Prioridad:</strong> {recordatorio.get_prioridad_display()}
        </p>
        <hr style="border: none; border-top: 1px solid #e2e8f0; margin: 20px 0;">
        <p style="font-size: 12px; color: #94a3b8; text-align: center;">
            Gestor de Proyectos — Notificación automática de recordatorios.
        </p>
    </div>
    """
    ok, _ = _enviar_correo_unificado(
        destinatarios=[destinatario],
        asunto=asunto,
        cuerpo_texto=f"Recordatorio: {recordatorio.titulo}\n\n{recordatorio.descripcion or ''}\n\nFecha: {recordatorio.fecha}{hora_str}",
        cuerpo_html=mensaje_html,
    )
    if ok:
        recordatorio.email_enviado = True
        recordatorio.save(update_fields=['email_enviado'])
    return ok


def enviar_email_prueba(destinatario: str, config=None):
    """
    Envía un email real de prueba a la casilla especificada para validar credenciales SMTP o API HTTP.
    """
    asunto = "✅ Prueba de Envío de Email — Gestor de Proyectos"
    mensaje_html = f"""
    <div style="font-family: Arial, sans-serif; max-width: 600px; margin: 0 auto; padding: 24px; border: 1px solid #10b981; border-radius: 8px;">
        <h2 style="color: #059669; margin-top: 0;">🎉 ¡Conexión de Correo Exitosa!</h2>
        <p>Este es un correo real de verificación enviado desde tu plataforma de <strong>Gestor de Proyectos</strong>.</p>
        <div style="background-color: #ecfdf5; padding: 16px; border-left: 4px solid #10b981; border-radius: 4px; margin: 20px 0;">
            <p style="margin: 0; color: #065f46; font-size: 14px;">
                Tus credenciales configuradas son válidas y están debidamente cifradas en la base de datos con AES/Fernet.
            </p>
        </div>
        <p style="font-size: 13px; color: #64748b;">
            A partir de ahora, todas las invitaciones a miembros, asignaciones de tareas y recordatorios de proyectos llegarán a las bandejas de entrada de los usuarios.
        </p>
    </div>
    """
    _enviar_correo_unificado(
        destinatarios=[destinatario],
        asunto=asunto,
        cuerpo_texto="Prueba de conexión de correo exitosa desde el Gestor de Proyectos.",
        cuerpo_html=mensaje_html,
        config_especifica=config,
        raise_on_error=True,
    )
    return True


def _resolver_frontend_url(request=None) -> str:
    frontend_url = getattr(settings, 'FRONTEND_URL', 'http://localhost:5173')
    if request:
        origin = request.headers.get('Origin') or request.headers.get('Referer')
        if origin:
            from urllib.parse import urlparse
            parsed = urlparse(origin)
            if parsed.scheme and parsed.netloc:
                frontend_url = f"{parsed.scheme}://{parsed.netloc}"
    return frontend_url.rstrip('/')


def enviar_email_invitacion_detallado(invitacion, request=None) -> tuple[bool, str | None, str]:
    """
    Envía una invitación formal y retorna (enviado: bool, detalle_error: str | None, url_activacion: str).
    """
    frontend_url = _resolver_frontend_url(request=request)
    url_activacion = f"{frontend_url}/activar-cuenta?token={invitacion.token}"
    fecha_expira_str = invitacion.fecha_expiracion.strftime('%d/%m/%Y a las %H:%M hs')

    asunto = "✉️ Invitación para unirte a Gestor de Proyectos"
    nombre_seguro = escape(invitacion.nombre)
    apellido_seguro = escape(invitacion.apellido)
    cargo_seguro = escape(invitacion.cargo)
    rol_seguro = escape(invitacion.get_rol_display())
    email_seguro = escape(invitacion.email)

    mensaje_html = f"""
    <div style="font-family: Arial, sans-serif; max-width: 600px; margin: 0 auto; padding: 24px; border: 1px solid #e2e8f0; border-radius: 8px; background-color: #ffffff;">
        <h2 style="color: #4f46e5; margin-top: 0; font-size: 22px;">👋 ¡Hola {nombre_seguro}!</h2>
        <p style="color: #334155; font-size: 15px; line-height: 1.5;">
            Has sido invitado a incorporarte a la plataforma de <strong>Gestor de Proyectos</strong> con el cargo de <strong>{cargo_seguro}</strong> ({rol_seguro}).
        </p>
        <div style="background-color: #f1f5f9; padding: 18px; border-radius: 6px; margin: 20px 0; border-left: 4px solid #4f46e5;">
            <p style="margin: 0 0 8px 0; color: #1e293b; font-size: 14px;"><strong>Detalles de tu invitación:</strong></p>
            <p style="margin: 0; color: #475569; font-size: 13px;">
                👤 <strong>Nombre:</strong> {nombre_seguro} {apellido_seguro}<br>
                📧 <strong>Email de acceso:</strong> {email_seguro}<br>
                💼 <strong>Rol:</strong> {rol_seguro}<br>
                ⏳ <strong>Validez:</strong> 48 horas (Vence el {fecha_expira_str})
            </p>
        </div>
        <p style="color: #334155; font-size: 14px;">
            Haz clic en el siguiente botón para establecer tu contraseña y completar tu registro:
        </p>
        <div style="text-align: center; margin: 28px 0;">
            <a href="{url_activacion}" style="background-color: #4f46e5; color: #ffffff; padding: 12px 28px; text-decoration: none; border-radius: 6px; font-weight: bold; font-size: 15px; display: inline-block;">
                Completar Registro y Activar Cuenta
            </a>
        </div>
        <p style="color: #64748b; font-size: 12px;">
            Si el botón no funciona, copia y pega este enlace en tu navegador:<br>
            <a href="{url_activacion}" style="color: #4f46e5; word-break: break-all;">{url_activacion}</a>
        </p>
        <p style="color: #e11d48; font-size: 12px; font-weight: 500;">
            ⚠️ Este enlace es de un solo uso y vencerá en 48 horas. Una vez completado tu registro, el área de Recursos Humanos confirmará la activación de tu usuario.
        </p>
    </div>
    """
    enviado, error = _enviar_correo_unificado(
        destinatarios=[invitacion.email],
        asunto=asunto,
        cuerpo_texto=f"Invitación para unirte a Gestor de Proyectos:\n\nHola {invitacion.nombre}, completa tu registro ingresando a:\n{url_activacion}\n\nEste enlace expira el {fecha_expira_str}.",
        cuerpo_html=mensaje_html,
    )
    return enviado, error, url_activacion


def enviar_email_invitacion(invitacion, request=None):
    enviado, _, _ = enviar_email_invitacion_detallado(invitacion, request=request)
    return enviado


def enviar_email_credenciales_iniciales(personal, username: str, password_temporal: str, request=None) -> tuple[bool, str | None]:
    """Envía al miembro dado de alta directamente su usuario y contraseña temporal de un solo uso."""
    frontend_url = _resolver_frontend_url(request=request)
    url_login = f"{frontend_url}/login"
    nombre_seguro = escape(personal.nombre)
    user_seguro = escape(username)
    pwd_segura = escape(password_temporal)
    asunto = "🔑 Tus credenciales de acceso inicial — Gestor de Proyectos"

    mensaje_html = f"""
    <div style="font-family: Arial, sans-serif; max-width: 600px; margin: 0 auto; padding: 24px; border: 1px solid #e2e8f0; border-radius: 8px; background-color: #ffffff;">
        <h2 style="color: #4f46e5; margin-top: 0;">👋 ¡Bienvenido/a {nombre_seguro}!</h2>
        <p style="color: #334155; font-size: 14px;">
            Recursos Humanos creó tu usuario en <strong>Gestor de Proyectos</strong>. Para tu primer inicio de sesión utiliza estas credenciales temporales:
        </p>
        <div style="background-color: #f8fafc; padding: 16px; border-left: 4px solid #4f46e5; border-radius: 6px; margin: 18px 0; font-family: monospace; font-size: 14px;">
            <div><strong>Usuario o Email:</strong> {user_seguro} / {escape(personal.email)}</div>
            <div style="margin-top: 6px;"><strong>Contraseña temporal:</strong> {pwd_segura}</div>
        </div>
        <p style="color: #b45309; font-size: 13px; background-color: #fffbeb; padding: 10px; border-radius: 6px; border: 1px solid #fde68a;">
            ⚠️ Esta contraseña es de <strong>un solo uso</strong>: al ingresar por primera vez el sistema te pedirá definir tu contraseña personal definitiva.
        </p>
        <div style="text-align: center; margin: 24px 0;">
            <a href="{url_login}" style="background-color: #4f46e5; color: #ffffff; padding: 12px 26px; text-decoration: none; border-radius: 6px; font-weight: bold;">
                Ingresar al Sistema
            </a>
        </div>
    </div>
    """
    return _enviar_correo_unificado(
        destinatarios=[personal.email],
        asunto=asunto,
        cuerpo_texto=(
            f"Bienvenido/a a Gestor de Proyectos.\n"
            f"Usuario: {username} (o {personal.email})\n"
            f"Contraseña temporal (un solo uso): {password_temporal}\n"
            f"Ingresa en: {url_login}"
        ),
        cuerpo_html=mensaje_html,
    )
