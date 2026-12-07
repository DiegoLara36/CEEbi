from django.contrib.auth.models import AbstractUser
from django.db import models


class Usuario(AbstractUser):
    """
    Tabla 10: Modelo de usuario institucional y destinatarios de notificaciones CEE.
    Extiende AbstractUser con correo electrónico obligatorio, roles diferenciados y control
    de notificaciones de scraping.
    """

    class Rol(models.TextChoices):
        ADMINISTRADOR = 'ADMINISTRADOR', 'Administrador'
        OPERADOR = 'OPERADOR', 'Operador'
        DESARROLLADOR = 'DESARROLLADOR', 'Desarrollador'
        DESTINATARIO = 'DESTINATARIO', 'Destinatario'

    email = models.EmailField('correo electrónico', unique=True)
    rol = models.CharField(
        'rol',
        max_length=20,
        choices=Rol.choices,
        default=Rol.OPERADOR,
    )
    recibe_alertas_tecnicas = models.BooleanField(
        'recibe alertas técnicas',
        default=False,
        help_text='Si está activo, recibe correos automáticos ante incidencias de scraping en producción.',
    )
    recibe_notificaciones = models.BooleanField(
        'recibe notificaciones de extracción',
        default=False,
        help_text='Si está activo, recibe el reporte por correo electrónico al finalizar cada proceso de extracción.',
    )

    REQUIRED_FIELDS = ['email']

    class Meta:
        db_table = 'usuario'
        verbose_name = 'Usuario'
        verbose_name_plural = 'Usuarios'
        ordering = ['username']

    def save(self, *args, **kwargs):
        if self._state.adding and self.rol == self.Rol.DESARROLLADOR and not self.recibe_alertas_tecnicas:
            self.recibe_alertas_tecnicas = True
        super().save(*args, **kwargs)

    @property
    def es_administrador(self) -> bool:
        return self.rol == self.Rol.ADMINISTRADOR or self.is_superuser

    @property
    def es_operador(self) -> bool:
        return self.rol in (self.Rol.OPERADOR, self.Rol.ADMINISTRADOR) or self.is_superuser

    @property
    def es_desarrollador(self) -> bool:
        return self.rol in (self.Rol.DESARROLLADOR, self.Rol.ADMINISTRADOR) or self.is_superuser

    @property
    def es_destinatario_activo(self) -> bool:
        return bool(self.is_active and self.recibe_notificaciones and self.email)

    def __str__(self) -> str:
        return f"{self.username} ({self.get_rol_display()})"
