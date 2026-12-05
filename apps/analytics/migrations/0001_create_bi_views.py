from pathlib import Path
from django.conf import settings
from django.db import migrations


def aplicar_vistas_sql(apps, schema_editor):
    sql_dir = Path(settings.BASE_DIR) / 'sql'
    archivos = [
        '01_vw_bi_mercado_cursos.sql',
        '02_vw_bi_detalle_curso.sql',
        '03_vw_bi_historial_curso.sql',
        '04_vw_bi_benchmarking.sql',
    ]
    with schema_editor.connection.cursor() as cursor:
        for nombre in archivos:
            ruta = sql_dir / nombre
            cursor.execute(ruta.read_text(encoding='utf-8'))


def eliminar_vistas_sql(apps, schema_editor):
    with schema_editor.connection.cursor() as cursor:
        cursor.execute('DROP VIEW IF EXISTS vw_bi_benchmarking CASCADE;')
        cursor.execute('DROP VIEW IF EXISTS vw_bi_historial_curso CASCADE;')
        cursor.execute('DROP VIEW IF EXISTS vw_bi_detalle_curso CASCADE;')
        cursor.execute('DROP VIEW IF EXISTS vw_bi_mercado_cursos CASCADE;')


class Migration(migrations.Migration):
    initial = True

    dependencies = [
        ('catalog', '0002_seed_catalog'),
        ('scraping', '0002_initial'),
    ]

    operations = [
        migrations.RunPython(aplicar_vistas_sql, eliminar_vistas_sql),
    ]
