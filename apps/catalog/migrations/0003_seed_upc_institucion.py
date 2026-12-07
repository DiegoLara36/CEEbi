from django.db import migrations


def seed_upc(apps, schema_editor):
    Institucion = apps.get_model('catalog', 'Institucion')
    Institucion.objects.update_or_create(
        slug='upc',
        defaults={
            'nombre': 'UPC',
            'url_base': 'https://educacioncontinua.upc.edu.pe/buscador/',
            'activa': True,
        },
    )


def reverse_seed_upc(apps, schema_editor):
    pass


class Migration(migrations.Migration):
    dependencies = [
        ('catalog', '0002_seed_catalog'),
    ]

    operations = [
        migrations.RunPython(seed_upc, reverse_seed_upc),
    ]
