"""
Servicio de notificaciones por correo electrónico del motor de scraping CEE:
1. Alertas técnicas inmediatas a desarrolladores ante incidencias fuera de modo PRUEBA.
2. Notificación resumen al finalizar cada proceso de extracción hacia los destinatarios activos.
El envío es resiliente: cualquier fallo SMTP se registra en logs sin interrumpir el scraping.
"""
import html
import logging

from django.conf import settings
from django.core.mail import EmailMultiAlternatives
from django.utils import timezone

from apps.scraping.models import EjecucionScraping, IncidenciaScraping
from apps.users.models import Usuario

logger = logging.getLogger(__name__)


def obtener_destinatarios_notificacion_activos() -> list[str]:
    """
    Retorna la lista deduplicada de correos electrónicos de usuarios activos
    marcados con recibe_notificaciones=True.
    """
    correos_qs = (
        Usuario.objects.filter(
            is_active=True,
            recibe_notificaciones=True,
        )
        .exclude(email='')
        .order_by('id')
        .values_list('email', flat=True)
    )
    vistos: set[str] = set()
    resultado: list[str] = []
    for correo in correos_qs:
        limpio = (correo or '').strip()
        if limpio and limpio.lower() not in vistos:
            vistos.add(limpio.lower())
            resultado.append(limpio)
    return resultado


def notificar_incidencia_desarrolladores(incidencia: IncidenciaScraping) -> int:
    """
    Envía alerta técnica automática a todos los usuarios activos con recibe_alertas_tecnicas=True,
    omitiendo el envío si la corrida es de tipo PRUEBA.
    """
    ejecucion = incidencia.ejecucion
    if ejecucion.tipo_ejecucion == EjecucionScraping.TipoEjecucion.PRUEBA:
        return 0

    destinatarios = list(
        Usuario.objects.filter(
            is_active=True,
            recibe_alertas_tecnicas=True,
        )
        .exclude(email='')
        .values_list('email', flat=True)
    )
    if not destinatarios:
        return 0

    asunto = (
        f"[CEE Scraping Alerta] Incidencia en {incidencia.institucion.nombre} "
        f"(Ejecución #{ejecucion.pk})"
    )
    cuerpo = (
        f"Se ha registrado una incidencia técnica durante una ejecución de scraping.\n\n"
        f"Institución: {incidencia.institucion.nombre}\n"
        f"Ejecución ID: #{ejecucion.pk} ({ejecucion.get_tipo_ejecucion_display()})\n"
        f"Alcance: {ejecucion.get_alcance_display()}\n"
        f"URL afectada: {incidencia.url_afectada or 'N/A'}\n"
        f"Error: {incidencia.mensaje_error}\n\n"
        f"Traceback:\n{incidencia.traceback or 'Sin traceback disponible.'}\n"
    )

    try:
        msg = EmailMultiAlternatives(
            subject=asunto,
            body=cuerpo,
            from_email=settings.DEFAULT_FROM_EMAIL,
            to=destinatarios,
        )
        return msg.send()
    except Exception as exc:
        logger.warning("No se pudo enviar correo de alerta técnica: %s", exc)
        return 0


def notificar_resumen_extraccion(
    ejecucion: EjecucionScraping,
    fuentes_resumen: list[dict],
    total_cursos: int,
    total_cohortes: int,
    total_incidencias: int,
) -> int:
    """
    Envía el reporte consolidado al finalizar un proceso de extracción únicamente a los
    destinatarios activos configurados en el sistema.
    Retorna la cantidad de mensajes enviados (0 si no hay destinatarios activos o falla SMTP).
    """
    destinatarios = obtener_destinatarios_notificacion_activos()
    if not destinatarios:
        logger.info(
            "Ejecución #%s finalizada sin destinatarios de notificación activos.",
            ejecucion.pk,
        )
        return 0

    nombres_fuentes = [f.get('nombre', f.get('slug', '').upper()) for f in fuentes_resumen]
    fuentes_txt = ', '.join(nombres_fuentes) if nombres_fuentes else ejecucion.get_alcance_display()

    mapa_estado = {
        EjecucionScraping.EstadoEjecucion.COMPLETADO: 'EXITOSA (COMPLETADO)',
        EjecucionScraping.EstadoEjecucion.PARCIAL: 'PARCIAL (CON INCIDENCIAS)',
        EjecucionScraping.EstadoEjecucion.FALLIDO: 'FALLIDA (FALLIDO)',
        EjecucionScraping.EstadoEjecucion.EN_PROCESO: 'EN PROCESO',
    }
    estado_legible = mapa_estado.get(ejecucion.estado, ejecucion.estado)

    inicio_local = timezone.localtime(ejecucion.fecha_inicio)
    fin_local = timezone.localtime(ejecucion.fecha_fin) if ejecucion.fecha_fin else timezone.localtime()
    duracion_seg = max(0, int((fin_local - inicio_local).total_seconds()))
    inicio_str = inicio_local.strftime('%d/%m/%Y %H:%M:%S')
    fin_str = fin_local.strftime('%d/%m/%Y %H:%M:%S')
    ejecutor_str = ejecucion.usuario.username if ejecucion.usuario else 'CLI / Sistema'

    incidencias_db = list(
        ejecucion.incidencias.select_related('institucion').order_by('id')[:30]
    )

    etiqueta_asunto = (
        'EXITOSA'
        if ejecucion.estado == EjecucionScraping.EstadoEjecucion.COMPLETADO
        else ('PARCIAL' if ejecucion.estado == EjecucionScraping.EstadoEjecucion.PARCIAL else 'FALLIDA')
    )
    asunto = (
        f"[CEE Scraping] Extracción {etiqueta_asunto} — {fuentes_txt} "
        f"({total_cursos} cursos) | Ejecución #{ejecucion.pk}"
    )

    lineas_detalle_fuentes = []
    for f in fuentes_resumen:
        lineas_detalle_fuentes.append(
            f"  - {f.get('nombre', f.get('slug'))}: "
            f"{f.get('cursos', 0)} cursos | "
            f"{f.get('cohortes', 0)} cohortes | "
            f"{f.get('incidencias', 0)} incidencias"
        )
    bloque_fuentes_txt = '\n'.join(lineas_detalle_fuentes) if lineas_detalle_fuentes else f"  - {fuentes_txt}"

    if incidencias_db:
        lineas_inc = [
            f"  - [{inc.institucion.nombre}] {inc.url_afectada or 'URL general'} -> {inc.mensaje_error}"
            for inc in incidencias_db
        ]
        bloque_incidencias_txt = '\n'.join(lineas_inc)
    elif total_incidencias > 0:
        bloque_incidencias_txt = f"  - Se registraron {total_incidencias} incidencia(s) durante la corrida."
    else:
        bloque_incidencias_txt = "  - Ninguna incidencia ni error registrado."

    cuerpo_texto = (
        f"Reporte de Ejecución de Web Scraping — Plataforma de Inteligencia Competitiva CEE\n"
        f"{'=' * 78}\n\n"
        f"• Ejecución ID           : #{ejecucion.pk}\n"
        f"• Fuente(s) procesada(s) : {fuentes_txt}\n"
        f"• Estado de extracción   : {estado_legible}\n"
        f"• Tipo de ejecución      : {ejecucion.get_tipo_ejecucion_display()}\n"
        f"• Ejecutado por          : {ejecutor_str}\n"
        f"• Fecha y hora de inicio : {inicio_str}\n"
        f"• Fecha y hora de fin    : {fin_str} (Duración: {duracion_seg} s)\n"
        f"• Cursos procesados      : {total_cursos}\n"
        f"• Cohortes actualizadas  : {total_cohortes}\n"
        f"• Incidencias / errores  : {total_incidencias}\n\n"
        f"Detalle por fuente:\n"
        f"{bloque_fuentes_txt}\n\n"
        f"Errores o incidencias:\n"
        f"{bloque_incidencias_txt}\n"
    )

    color_estado = (
        '#166534'
        if ejecucion.estado == EjecucionScraping.EstadoEjecucion.COMPLETADO
        else ('#854d0e' if ejecucion.estado == EjecucionScraping.EstadoEjecucion.PARCIAL else '#991b1b')
    )
    filas_fuentes_html = ''.join(
        f"<tr>"
        f"<td style='padding:6px 10px;border-bottom:1px solid #e5e7eb;'><strong>{html.escape(str(f.get('nombre', '')))}</strong></td>"
        f"<td style='padding:6px 10px;border-bottom:1px solid #e5e7eb;'>{f.get('cursos', 0)}</td>"
        f"<td style='padding:6px 10px;border-bottom:1px solid #e5e7eb;'>{f.get('cohortes', 0)}</td>"
        f"<td style='padding:6px 10px;border-bottom:1px solid #e5e7eb;'>{f.get('incidencias', 0)}</td>"
        f"</tr>"
        for f in fuentes_resumen
    )
    if incidencias_db:
        inc_html = '<ul style="margin:6px 0;padding-left:18px;color:#991b1b;">' + ''.join(
            f"<li><strong>[{html.escape(inc.institucion.nombre)}]</strong> "
            f"{html.escape(inc.url_afectada or 'URL general')}: "
            f"{html.escape(inc.mensaje_error)}</li>"
            for inc in incidencias_db
        ) + '</ul>'
    else:
        inc_html = '<p style="margin:6px 0;color:#166534;">Ninguna incidencia ni error registrado.</p>'

    cuerpo_html = f"""
    <div style="font-family:'Segoe UI',Arial,sans-serif;max-width:680px;margin:0 auto;border:1px solid #e5e7eb;border-radius:8px;overflow:hidden;">
        <div style="background:#7d1e23;color:#ffffff;padding:14px 20px;">
            <h2 style="margin:0;font-size:18px;">CEE — Reporte de Proceso de Extracción</h2>
            <p style="margin:4px 0 0;font-size:13px;opacity:0.9;">Ejecución #{ejecucion.pk} · {html.escape(fuentes_txt)}</p>
        </div>
        <div style="padding:18px 20px;color:#111111;font-size:14px;line-height:1.5;">
            <p style="margin-top:0;">
                Estado del proceso:
                <strong style="color:{color_estado};">{html.escape(estado_legible)}</strong>
            </p>
            <table style="width:100%;border-collapse:collapse;margin-bottom:16px;font-size:13px;">
                <tr><td style="padding:5px 0;color:#4b5563;width:38%;">Fuente(s) procesada(s):</td><td><strong>{html.escape(fuentes_txt)}</strong></td></tr>
                <tr><td style="padding:5px 0;color:#4b5563;">Fecha y hora de inicio:</td><td>{html.escape(inicio_str)}</td></tr>
                <tr><td style="padding:5px 0;color:#4b5563;">Fecha y hora de fin:</td><td>{html.escape(fin_str)} ({duracion_seg} s)</td></tr>
                <tr><td style="padding:5px 0;color:#4b5563;">Tipo / Ejecutor:</td><td>{html.escape(ejecucion.get_tipo_ejecucion_display())} · {html.escape(ejecutor_str)}</td></tr>
                <tr><td style="padding:5px 0;color:#4b5563;">Cursos procesados:</td><td><strong>{total_cursos}</strong></td></tr>
                <tr><td style="padding:5px 0;color:#4b5563;">Cohortes actualizadas:</td><td><strong>{total_cohortes}</strong></td></tr>
                <tr><td style="padding:5px 0;color:#4b5563;">Incidencias / errores:</td><td><strong>{total_incidencias}</strong></td></tr>
            </table>
            <h3 style="font-size:14px;margin:14px 0 6px;border-bottom:2px solid #7d1e23;padding-bottom:4px;">Desglose por Fuente</h3>
            <table style="width:100%;border-collapse:collapse;font-size:13px;margin-bottom:14px;">
                <thead>
                    <tr style="background:#f9fafb;text-align:left;">
                        <th style="padding:6px 10px;border-bottom:1px solid #d1d5db;">Fuente</th>
                        <th style="padding:6px 10px;border-bottom:1px solid #d1d5db;">Cursos</th>
                        <th style="padding:6px 10px;border-bottom:1px solid #d1d5db;">Cohortes</th>
                        <th style="padding:6px 10px;border-bottom:1px solid #d1d5db;">Incidencias</th>
                    </tr>
                </thead>
                <tbody>{filas_fuentes_html}</tbody>
            </table>
            <h3 style="font-size:14px;margin:14px 0 6px;border-bottom:2px solid #7d1e23;padding-bottom:4px;">Errores o Incidencias</h3>
            {inc_html}
        </div>
    </div>
    """

    try:
        msg = EmailMultiAlternatives(
            subject=asunto,
            body=cuerpo_texto,
            from_email=settings.DEFAULT_FROM_EMAIL,
            to=destinatarios,
        )
        msg.attach_alternative(cuerpo_html, 'text/html')
        enviados = msg.send()
        logger.info(
            "Notificación de extracción #%s enviada a %s destinatario(s).",
            ejecucion.pk,
            len(destinatarios),
        )
        return len(destinatarios) if enviados else 0
    except Exception as exc:
        logger.warning(
            "Error al enviar notificación de fin de extracción #%s (el scraping no se ve afectado): %s",
            ejecucion.pk,
            exc,
        )
        return 0
