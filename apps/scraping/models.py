from django.conf import settings
from django.db import models
from django.utils import timezone

from apps.catalog.models import Cohorte, Institucion


class EjecucionScraping(models.Model):
    """Tabla 11: Registro maestro de cada corrida de extracción."""

    class Alcance(models.TextChoices):
        TODAS = 'TODAS', 'Todas'
        PUCP = 'PUCP', 'PUCP'
        CIBERTEC = 'CIBERTEC', 'Cibertec'
        UPC = 'UPC', 'UPC'

    class TipoEjecucion(models.TextChoices):
        MANUAL = 'MANUAL', 'Manual'
        PROGRAMADA = 'PROGRAMADA', 'Programada'
        PRUEBA = 'PRUEBA', 'Prueba'

    class EstadoEjecucion(models.TextChoices):
        EN_PROCESO = 'EN_PROCESO', 'En proceso'
        COMPLETADO = 'COMPLETADO', 'Completado'
        PARCIAL = 'PARCIAL', 'Parcial'
        FALLIDO = 'FALLIDO', 'Fallido'

    usuario = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='ejecuciones_scraping',
        verbose_name='usuario ejecutor',
    )
    fecha_inicio = models.DateTimeField('fecha de inicio', default=timezone.now)
    fecha_fin = models.DateTimeField('fecha de fin', null=True, blank=True)
    alcance = models.CharField(
        'alcance',
        max_length=20,
        choices=Alcance.choices,
        default=Alcance.TODAS,
    )
    tipo_ejecucion = models.CharField(
        'tipo de ejecución',
        max_length=20,
        choices=TipoEjecucion.choices,
        default=TipoEjecucion.MANUAL,
    )
    estado = models.CharField(
        'estado',
        max_length=20,
        choices=EstadoEjecucion.choices,
        default=EstadoEjecucion.EN_PROCESO,
    )

    class Meta:
        db_table = 'ejecucion_scraping'
        verbose_name = 'Ejecución de Scraping'
        verbose_name_plural = 'Ejecuciones de Scraping'
        ordering = ['-fecha_inicio']

    def __str__(self) -> str:
        ts = timezone.localtime(self.fecha_inicio).strftime('%Y-%m-%d %H:%M')
        return f"#{self.pk} [{self.alcance}] {self.tipo_ejecucion} — {self.estado} ({ts})"


class ObservacionCohorte(models.Model):
    """Tabla 12: Snapshot histórico de precios, costo/hora y estado de una cohorte por corrida."""

    ejecucion = models.ForeignKey(
        EjecucionScraping,
        on_delete=models.CASCADE,
        related_name='observaciones',
        verbose_name='ejecución',
    )
    cohorte = models.ForeignKey(
        Cohorte,
        on_delete=models.CASCADE,
        related_name='observaciones',
        verbose_name='cohorte',
    )
    fecha_captura = models.DateTimeField('fecha de captura', default=timezone.now)
    precio_regular_obs = models.DecimalField(
        'precio regular observado',
        max_digits=10,
        decimal_places=2,
        null=True,
        blank=True,
    )
    precio_publico_desc_obs = models.DecimalField(
        'precio público con descuento observado',
        max_digits=10,
        decimal_places=2,
        null=True,
        blank=True,
    )
    costo_hora_obs = models.DecimalField(
        'costo por hora observado',
        max_digits=10,
        decimal_places=2,
        null=True,
        blank=True,
    )
    estado_observado = models.CharField(
        'estado observado',
        max_length=20,
        choices=Cohorte.EstadoCohorte.choices,
    )

    class Meta:
        db_table = 'observacion_cohorte'
        verbose_name = 'Observación de Cohorte'
        verbose_name_plural = 'Observaciones de Cohorte'
        ordering = ['-fecha_captura']

    def __str__(self) -> str:
        return f"Obs #{self.pk} — {self.cohorte} ({self.fecha_captura:%Y-%m-%d})"


class IncidenciaScraping(models.Model):
    """
    Tabla 13: Registro de errores técnicos ocurridos durante la extracción.
    En ejecuciones que no sean PRUEBA dispara alerta automática a desarrolladores.
    """

    ejecucion = models.ForeignKey(
        EjecucionScraping,
        on_delete=models.CASCADE,
        related_name='incidencias',
        verbose_name='ejecución',
    )
    institucion = models.ForeignKey(
        Institucion,
        on_delete=models.CASCADE,
        related_name='incidencias',
        verbose_name='institución',
    )
    url_afectada = models.URLField('URL afectada', max_length=500, blank=True, default='')
    mensaje_error = models.TextField('mensaje de error')
    traceback = models.TextField('traceback', blank=True, default='')
    resuelto = models.BooleanField('resuelto', default=False)

    class Meta:
        db_table = 'incidencia_scraping'
        verbose_name = 'Incidencia de Scraping'
        verbose_name_plural = 'Incidencias de Scraping'
        ordering = ['resuelto', '-id']

    def __str__(self) -> str:
        estado_txt = 'Resuelto' if self.resuelto else 'Pendiente'
        return f"[{self.institucion.nombre}] {estado_txt} — {self.mensaje_error[:60]}"
