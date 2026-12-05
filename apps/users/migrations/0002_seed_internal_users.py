from django.contrib.auth.hashers import make_password
from django.db import migrations


def seed_users(apps, schema_editor):
    Usuario = apps.get_model('users', 'Usuario')

    if not Usuario.objects.filter(username='operador').exists():
        Usuario.objects.create(
            username='operador',
            email='operador@cee.edu.pe',
            first_name='Operador',
            last_name='CEE',
            rol='OPERADOR',
            recibe_alertas_tecnicas=False,
            is_staff=True,
            is_active=True,
            password=make_password('CeeOperador2026!'),
        )

    if not Usuario.objects.filter(username='desarrollador').exists():
        Usuario.objects.create(
            username='desarrollador',
            email='desarrollador@cee.edu.pe',
            first_name='Desarrollador',
            last_name='CEE',
            rol='DESARROLLADOR',
            recibe_alertas_tecnicas=True,
            is_staff=True,
            is_active=True,
            password=make_password('CeeDev2026!'),
        )


def reverse_seed(apps, schema_editor):
    pass


class Migration(migrations.Migration):
    dependencies = [
        ('users', '0001_initial'),
    ]

    operations = [
        migrations.RunPython(seed_users, reverse_seed),
    ]
