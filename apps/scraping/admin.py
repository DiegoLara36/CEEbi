from django.contrib import admin

from .models import EjecucionScraping, IncidenciaScraping, ObservacionCohorte


class IncidenciaInline(admin.TabularInline):
    model = IncidenciaScraping
    extra = 0
    readonly_fields = ('institucion', 'url_afectada', 'mensaje_error')
    fields = ('institucion', 'url_afectada', 'mensaje_error', 'resuelto')
    show_change_link = True


@admin.register(EjecucionScraping)
class EjecucionScrapingAdmin(admin.ModelAdmin):
    list_display = (
        'id',
        'alcance',
        'tipo_ejecucion',
        'estado',
        'usuario',
        'fecha_inicio',
        'fecha_fin',
        'total_observaciones',
        'total_incidencias',
    )
    list_filter = ('alcance', 'tipo_ejecucion', 'estado')
    readonly_fields = ('fecha_inicio', 'fecha_fin')
    inlines = [IncidenciaInline]

    @admin.display(description='Observaciones')
    def total_observaciones(self, obj: EjecucionScraping) -> int:
        return obj.observaciones.count()

    @admin.display(description='Incidencias')
    def total_incidencias(self, obj: EjecucionScraping) -> int:
        return obj.incidencias.count()


@admin.register(ObservacionCohorte)
class ObservacionCohorteAdmin(admin.ModelAdmin):
    list_display = (
        'id',
        'ejecucion',
        'cohorte',
        'fecha_captura',
        'precio_regular_obs',
        'precio_publico_desc_obs',
        'costo_hora_obs',
        'estado_observado',
    )
    list_filter = ('estado_observado', 'cohorte__curso__institucion')
    search_fields = ('cohorte__curso__nombre_limpio',)


@admin.register(IncidenciaScraping)
class IncidenciaScrapingAdmin(admin.ModelAdmin):
    list_display = (
        'id',
        'institucion',
        'ejecucion',
        'url_afectada',
        'mensaje_error_corto',
        'resuelto',
    )
    list_editable = ('resuelto',)
    list_filter = ('resuelto', 'institucion', 'ejecucion__tipo_ejecucion')
    search_fields = ('url_afectada', 'mensaje_error', 'traceback')

    @admin.display(description='Mensaje de error')
    def mensaje_error_corto(self, obj: IncidenciaScraping) -> str:
        return obj.mensaje_error[:80]
