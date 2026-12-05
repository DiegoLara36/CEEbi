from django.db import migrations


def seed_catalog(apps, schema_editor):
    Institucion = apps.get_model('catalog', 'Institucion')
    Modalidad = apps.get_model('catalog', 'Modalidad')

    instituciones = [
        {
            'slug': 'pucp',
            'nombre': 'PUCP',
            'url_base': 'https://educacioncontinua.pucp.edu.pe/tipo-de-actividad/cursos/',
            'activa': True,
        },
        {
            'slug': 'cibertec',
            'nombre': 'Cibertec',
            'url_base': 'https://educacioncontinua.cibertec.edu.pe/buscador/',
            'activa': True,
        },
    ]
    for item in instituciones:
        Institucion.objects.update_or_create(slug=item['slug'], defaults=item)

    modalidades = [
        {'slug': 'virtual', 'nombre': 'Virtual'},
        {'slug': 'presencial', 'nombre': 'Presencial'},
        {'slug': 'semipresencial', 'nombre': 'Semipresencial'},
    ]
    for mod in modalidades:
        Modalidad.objects.update_or_create(slug=mod['slug'], defaults=mod)


def reverse_seed(apps, schema_editor):
    pass


class Migration(migrations.Migration):
    dependencies = [
        ('catalog', '0001_initial'),
    ]

    operations = [
        migrations.RunPython(seed_catalog, reverse_seed),
    ]
