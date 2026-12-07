from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ('scraping', '0002_initial'),
    ]

    operations = [
        migrations.AlterField(
            model_name='ejecucionscraping',
            name='alcance',
            field=models.CharField(
                choices=[
                    ('TODAS', 'Todas'),
                    ('PUCP', 'PUCP'),
                    ('CIBERTEC', 'Cibertec'),
                    ('UPC', 'UPC'),
                ],
                default='TODAS',
                max_length=20,
                verbose_name='alcance',
            ),
        ),
    ]
