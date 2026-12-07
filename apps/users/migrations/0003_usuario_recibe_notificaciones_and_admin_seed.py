import os
import re

from django.contrib.auth.hashers import make_password
from django.core.validators import validate_email
from django.db import migrations, models


def seed_admin_and_test_recipient(apps, schema_editor):
    Usuario = apps.get_model('users', 'Usuario')

    # 1. Crear administrador inicial del panel (con credenciales independientes del remitente SMTP)
    admin_username = (os.getenv('ADMIN_INITIAL_USERNAME') or 'admin').strip()
    admin_email = (os.getenv('ADMIN_INITIAL_EMAIL') or 'admin@cee.edu.pe').strip().lower()
    admin_password = (os.getenv('ADMIN_INITIAL_PASSWORD') or 'CeeAdmin2026!').strip()

    if not Usuario.objects.filter(username=admin_username).exists() and not Usuario.objects.filter(email=admin_email).exists():
        Usuario.objects.create(
            username=admin_username,
            email=admin_email,
            first_name='Administrador',
            last_name='CEE',
            rol='ADMINISTRADOR',
            recibe_alertas_tecnicas=False,
            recibe_notificaciones=False,
            is_staff=True,
            is_superuser=True,
            is_active=True,
            password=make_password(admin_password),
        )

    # 2. Registrar el correo destinatario de prueba configurado en .env como destinatario activo
    correo_prueba_dest = (
        os.getenv('EMAIL_TEST_RECIPIENT') or os.getenv('correoaenviar') or ''
    ).strip().lower()

    if correo_prueba_dest:
        try:
            validate_email(correo_prueba_dest)
            email_valido = True
        except Exception:
            email_valido = False

        if email_valido:
            existente = Usuario.objects.filter(email__iexact=correo_prueba_dest).first()
            if existente is None:
                prefijo = re.sub(r'[^a-z0-9_]', '_', correo_prueba_dest.split('@')[0].lower()).strip('_') or 'destinatario'
                candidato = prefijo[:140]
                sufijo = 1
                while Usuario.objects.filter(username__iexact=candidato).exists():
                    sufijo += 1
                    candidato = f"{prefijo[:130]}_{sufijo}"

                Usuario.objects.create(
                    username=candidato,
                    email=correo_prueba_dest,
                    first_name='Destinatario',
                    last_name='Prueba',
                    rol='DESTINATARIO',
                    recibe_alertas_tecnicas=False,
                    recibe_notificaciones=True,
                    is_staff=False,
                    is_superuser=False,
                    is_active=True,
                    password=make_password(None),
                )
            elif not existente.recibe_notificaciones:
                existente.recibe_notificaciones = True
                existente.save(update_fields=['recibe_notificaciones'])


def reverse_seed(apps, schema_editor):
    pass


class Migration(migrations.Migration):
    dependencies = [
        ('users', '0002_seed_internal_users'),
    ]

    operations = [
        migrations.AddField(
            model_name='usuario',
            name='recibe_notificaciones',
            field=models.BooleanField(
                default=False,
                help_text='Si está activo, recibe el reporte por correo electrónico al finalizar cada proceso de extracción.',
                verbose_name='recibe notificaciones de extracción',
            ),
        ),
        migrations.AlterField(
            model_name='usuario',
            name='rol',
            field=models.CharField(
                choices=[
                    ('ADMINISTRADOR', 'Administrador'),
                    ('OPERADOR', 'Operador'),
                    ('DESARROLLADOR', 'Desarrollador'),
                    ('DESTINATARIO', 'Destinatario'),
                ],
                default='OPERADOR',
                max_length=20,
                verbose_name='rol',
            ),
        ),
        migrations.RunPython(seed_admin_and_test_recipient, reverse_seed),
    ]
