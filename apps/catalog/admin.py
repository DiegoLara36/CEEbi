from django.contrib import admin

from .models import (
    Categoria,
    Cohorte,
    Contenido,
    Curso,
    CursoCategoria,
    Descuento,
    DetalleHorario,
    Institucion,
    Modalidad,
)


@admin.register(Institucion)
class InstitucionAdmin(admin.ModelAdmin):
    list_display = ('nombre', 'slug', 'url_base', 'activa')
    list_editable = ('activa',)
    list_filter = ('activa',)
    search_fields = ('nombre', 'slug')
    prepopulated_fields = {'slug': ('nombre',)}


@admin.register(Categoria)
class CategoriaAdmin(admin.ModelAdmin):
    list_display = ('id_categoria', 'nombre', 'slug', 'id_categoria_padre')
    list_filter = ('id_categoria_padre',)
    search_fields = ('nombre', 'slug')
    prepopulated_fields = {'slug': ('nombre',)}


class CursoCategoriaInline(admin.TabularInline):
    model = CursoCategoria
    extra = 1
    autocomplete_fields = ('categoria',)


class ContenidoInline(admin.TabularInline):
    model = Contenido
    extra = 0


class CohorteInline(admin.TabularInline):
    model = Cohorte
    extra = 0
    fields = (
        'modalidad',
        'fecha_inicio',
        'fecha_fin',
        'duracion_horas',
        'precio_regular',
        'estado_cohorte',
        'url_origen',
    )
    show_change_link = True


@admin.register(Curso)
class CursoAdmin(admin.ModelAdmin):
    list_display = (
        'nombre_limpio',
        'institucion',
        'estado_publicacion',
        'total_cohortes',
        'fecha_actualizacion',
    )
    list_filter = ('institucion', 'estado_publicacion')
    search_fields = ('nombre_limpio', 'slug_normalizado')
    inlines = [CursoCategoriaInline, ContenidoInline, CohorteInline]

    @admin.display(description='Cohortes')
    def total_cohortes(self, obj: Curso) -> int:
        return obj.cohortes.count()


@admin.register(CursoCategoria)
class CursoCategoriaAdmin(admin.ModelAdmin):
    list_display = ('curso', 'categoria')
    list_filter = ('curso__institucion', 'categoria')
    search_fields = ('curso__nombre_limpio', 'categoria__nombre')


@admin.register(Contenido)
class ContenidoAdmin(admin.ModelAdmin):
    list_display = ('curso', 'orden', 'titulo_modulo')
    list_filter = ('curso__institucion',)
    search_fields = ('curso__nombre_limpio', 'titulo_modulo', 'descripcion')


@admin.register(Modalidad)
class ModalidadAdmin(admin.ModelAdmin):
    list_display = ('nombre', 'slug')
    prepopulated_fields = {'slug': ('nombre',)}


class DetalleHorarioInline(admin.TabularInline):
    model = DetalleHorario
    extra = 0


class DescuentoInline(admin.TabularInline):
    model = Descuento
    extra = 0


@admin.register(Cohorte)
class CohorteAdmin(admin.ModelAdmin):
    list_display = (
        'curso',
        'modalidad',
        'fecha_inicio',
        'fecha_fin',
        'duracion_horas',
        'precio_regular',
        'moneda',
        'estado_cohorte',
        'tipo_certificacion',
    )
    list_filter = (
        'curso__institucion',
        'modalidad',
        'estado_cohorte',
        'tipo_certificacion',
    )
    search_fields = ('curso__nombre_limpio', 'url_origen', 'hash_identidad')
    inlines = [DetalleHorarioInline, DescuentoInline]


@admin.register(DetalleHorario)
class DetalleHorarioAdmin(admin.ModelAdmin):
    list_display = ('cohorte', 'dia_semana', 'hora_inicio', 'hora_fin')
    list_filter = ('dia_semana', 'cohorte__curso__institucion')
    search_fields = ('cohorte__curso__nombre_limpio',)


@admin.register(Descuento)
class DescuentoAdmin(admin.ModelAdmin):
    list_display = (
        'cohorte',
        'nombre_beneficio',
        'porcentaje',
        'precio_con_descuento',
        'es_publico_general',
    )
    list_filter = ('es_publico_general', 'cohorte__curso__institucion')
    search_fields = ('nombre_beneficio', 'cohorte__curso__nombre_limpio')
