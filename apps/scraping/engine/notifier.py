"""
Servicio de notificaciones técnicas por correo electrónico ante incidencias de scraping.
Solo envía alertas cuando la ejecución NO es de tipo PRUEBA.
"""
import logging

from django.conf import settings
from django.core.mail import send_mail

from apps.scraping.models import EjecucionScraping, IncidenciaScraping
from apps.users.models import Usuario

logger = logging.getLogger(__name__)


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
        return send_mail(
            subject=asunto,
            message=cuerpo,
            from_email=settings.DEFAULT_FROM_EMAIL,
            recipient_list=destinatarios,
            fail_silently=True,
        )
    except Exception as exc:
        logger.warning("No se pudo enviar correo de alerta técnica: %s", exc)
        return 0
