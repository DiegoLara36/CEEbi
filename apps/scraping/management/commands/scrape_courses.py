"""
Comando CLI: python manage.py scrape_courses
Soporta --source (pucp, cibertec, upc, all), --limit <N> y --dry-run.
"""
from django.core.management.base import BaseCommand

from apps.scraping.engine.persistence import ejecutar_pipeline_scraping
from apps.scraping.models import EjecucionScraping


class Command(BaseCommand):
    help = 'Extrae y normaliza la oferta de cursos de educación continua de PUCP, Cibertec y UPC.'

    def add_arguments(self, parser):
        parser.add_argument(
            '--source',
            choices=['pucp', 'cibertec', 'upc', 'all'],
            default='all',
            help='Fuente institucional a extraer: pucp, cibertec, upc o all (por defecto: all).',
        )
        parser.add_argument(
            '--limit',
            type=int,
            default=None,
            help='Extrae máximo N cursos por fuente como prueba controlada.',
        )
        parser.add_argument(
            '--dry-run',
            action='store_true',
            help='Extrae y valida contratos con Pydantic sin escribir registros en PostgreSQL.',
        )

    def handle(self, *args, **options):
        source = options['source']
        limit = options['limit']
        dry_run = options['dry_run']

        tipo_ejecucion = (
            EjecucionScraping.TipoEjecucion.PRUEBA
            if limit is not None
            else EjecucionScraping.TipoEjecucion.PROGRAMADA
        )

        resultado = ejecutar_pipeline_scraping(
            source=source,
            limit=limit,
            dry_run=dry_run,
            tipo_ejecucion=tipo_ejecucion,
            log_fn=lambda msg: self.stdout.write(msg),
        )

        modo_str = 'DRY-RUN (sin escritura en BD)' if resultado.dry_run else f"Ejecución #{resultado.ejecucion_id}"
        resumen = (
            f"\n[{modo_str}] Estado: {resultado.estado_final} | "
            f"Cursos procesados: {resultado.cursos_validados} | "
            f"Cohortes: {resultado.cohortes_validadas} | "
            f"Incidencias: {resultado.incidencias_registradas} | "
            f"Notificaciones: {resultado.notificaciones_enviadas}"
        )
        if resultado.estado_final == EjecucionScraping.EstadoEjecucion.COMPLETADO:
            self.stdout.write(self.style.SUCCESS(resumen))
        elif resultado.estado_final == EjecucionScraping.EstadoEjecucion.PARCIAL:
            self.stdout.write(self.style.WARNING(resumen))
        else:
            self.stdout.write(self.style.ERROR(resumen))
