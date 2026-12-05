from decimal import Decimal
from django.db import models


class Institucion(models.Model):
    """Tabla 1: Institución educativa monitoreada (PUCP, Cibertec y futuro UPC)."""

    nombre = models.CharField('nombre', max_length=150)
    slug = models.SlugField('slug', max_length=100, unique=True)
    url_base = models.URLField('URL base', max_length=500)
    activa = models.BooleanField('activa', default=True)

    class Meta:
        db_table = 'institucion'
        verbose_name = 'Institución'
        verbose_name_plural = 'Instituciones'
        ordering = ['nombre']

    def __str__(self) -> str:
        return self.nombre


class Categoria(models.Model):
    """Tabla 2: Jerarquía de categorías y subcategorías temáticas."""

    id_categoria = models.BigAutoField(primary_key=True)
    nombre = models.CharField('nombre', max_length=150)
    slug = models.SlugField('slug', max_length=160)
    id_categoria_padre = models.ForeignKey(
        'self',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        db_column='id_categoria_padre',
        related_name='subcategorias',
        verbose_name='categoría padre',
    )

    class Meta:
        db_table = 'categoria'
        verbose_name = 'Categoría'
        verbose_name_plural = 'Categorías'
        ordering = ['nombre']
        constraints = [
            models.UniqueConstraint(
                fields=['slug', 'id_categoria_padre'],
                name='uq_categoria_slug_padre',
            ),
            models.UniqueConstraint(
                fields=['slug'],
                condition=models.Q(id_categoria_padre__isnull=True),
                name='uq_categoria_slug_raiz',
            ),
        ]

    def __str__(self) -> str:
        if self.id_categoria_padre_id:
            return f"{self.id_categoria_padre.nombre} > {self.nombre}"
        return self.nombre


class Curso(models.Model):
    """Tabla 3: Producto académico agrupador de ediciones (cohortes)."""

    class EstadoPublicacion(models.TextChoices):
        PUBLICADO = 'PUBLICADO', 'Publicado'
        PROXIMAMENTE = 'PROXIMAMENTE', 'Próximamente'
        DESCONTINUADO = 'DESCONTINUADO', 'Descontinuado'

    institucion = models.ForeignKey(
        Institucion,
        on_delete=models.CASCADE,
        related_name='cursos',
        verbose_name='institución',
    )
    nombre_limpio = models.CharField('nombre limpio', max_length=300)
    slug_normalizado = models.SlugField('slug normalizado', max_length=300)
    estado_publicacion = models.CharField(
        'estado de publicación',
        max_length=20,
        choices=EstadoPublicacion.choices,
        default=EstadoPublicacion.PUBLICADO,
    )
    categorias = models.ManyToManyField(
        Categoria,
        through='CursoCategoria',
        related_name='cursos',
        verbose_name='categorías',
    )
    fecha_creacion = models.DateTimeField('fecha de creación', auto_now_add=True)
    fecha_actualizacion = models.DateTimeField('fecha de actualización', auto_now=True)

    class Meta:
        db_table = 'curso'
        verbose_name = 'Curso'
        verbose_name_plural = 'Cursos'
        ordering = ['institucion__nombre', 'nombre_limpio']
        constraints = [
            models.UniqueConstraint(
                fields=['institucion', 'slug_normalizado'],
                name='uq_curso_institucion_slug',
            ),
        ]

    def __str__(self) -> str:
        return f"[{self.institucion.nombre}] {self.nombre_limpio}"


class CursoCategoria(models.Model):
    """Tabla 4: Tabla intermedia N:M entre Curso y Categoria."""

    curso = models.ForeignKey(
        Curso,
        on_delete=models.CASCADE,
        related_name='curso_categorias',
        verbose_name='curso',
    )
    categoria = models.ForeignKey(
        Categoria,
        on_delete=models.CASCADE,
        db_column='id_categoria',
        related_name='categoria_cursos',
        verbose_name='categoría',
    )

    class Meta:
        db_table = 'curso_categoria'
        verbose_name = 'Categoría por Curso'
        verbose_name_plural = 'Categorías por Curso'
        constraints = [
            models.UniqueConstraint(
                fields=['curso', 'categoria'],
                name='uq_curso_categoria',
            ),
        ]

    def __str__(self) -> str:
        return f"{self.curso.nombre_limpio} — {self.categoria.nombre}"


class Contenido(models.Model):
    """Tabla 5: Sílabo / módulos estructurados de un Curso."""

    curso = models.ForeignKey(
        Curso,
        on_delete=models.CASCADE,
        related_name='contenidos',
        verbose_name='curso',
    )
    orden = models.PositiveIntegerField('orden', default=1)
    titulo_modulo = models.CharField('título del módulo', max_length=300)
    descripcion = models.TextField('descripción', blank=True, default='')

    class Meta:
        db_table = 'contenido'
        verbose_name = 'Contenido / Módulo'
        verbose_name_plural = 'Contenidos / Módulos'
        ordering = ['curso', 'orden']
        constraints = [
            models.UniqueConstraint(
                fields=['curso', 'orden'],
                name='uq_contenido_curso_orden',
            ),
        ]

    def __str__(self) -> str:
        return f"{self.orden}. {self.titulo_modulo} ({self.curso.nombre_limpio})"


class Modalidad(models.Model):
    """Tabla 6: Catálogo maestro de modalidades (Virtual, Presencial, Semipresencial)."""

    nombre = models.CharField('nombre', max_length=50, unique=True)
    slug = models.SlugField('slug', max_length=50, unique=True)

    class Meta:
        db_table = 'modalidad'
        verbose_name = 'Modalidad'
        verbose_name_plural = 'Modalidades'
        ordering = ['nombre']

    def __str__(self) -> str:
        return self.nombre


class Cohorte(models.Model):
    """Tabla 7: Edición comercial concreta de un Curso para una Modalidad dada."""

    class TipoCertificacion(models.TextChoices):
        CERTIFICADO = 'CERTIFICADO', 'Certificado'
        CONSTANCIA = 'CONSTANCIA', 'Constancia'
        NO_ESPECIFICA = 'NO_ESPECIFICA', 'No especifica'

    class EstadoCohorte(models.TextChoices):
        POR_ANUNCIAR = 'POR_ANUNCIAR', 'Por anunciar'
        PROXIMA = 'PROXIMA', 'Próxima'
        ABIERTA = 'ABIERTA', 'Abierta'
        CERRADA = 'CERRADA', 'Cerrada'
        FINALIZADA = 'FINALIZADA', 'Finalizada'

    curso = models.ForeignKey(
        Curso,
        on_delete=models.CASCADE,
        related_name='cohortes',
        verbose_name='curso',
    )
    modalidad = models.ForeignKey(
        Modalidad,
        on_delete=models.PROTECT,
        related_name='cohortes',
        verbose_name='modalidad',
    )
    hash_identidad = models.CharField('hash de identidad', max_length=64, unique=True)
    url_origen = models.URLField('URL origen', max_length=500)
    url_brochure = models.URLField('URL brochure', max_length=500, null=True, blank=True)
    fecha_inicio = models.DateField('fecha de inicio', null=True, blank=True)
    fecha_fin = models.DateField('fecha de fin', null=True, blank=True)
    duracion_horas = models.PositiveIntegerField('duración (horas)', null=True, blank=True)
    duracion_semanas = models.PositiveIntegerField('duración (semanas)', null=True, blank=True)
    precio_regular = models.DecimalField(
        'precio regular',
        max_digits=10,
        decimal_places=2,
        null=True,
        blank=True,
    )
    moneda = models.CharField('moneda', max_length=3, default='PEN')
    tipo_certificacion = models.CharField(
        'tipo de certificación',
        max_length=20,
        choices=TipoCertificacion.choices,
        default=TipoCertificacion.NO_ESPECIFICA,
    )
    nombre_certificacion = models.CharField(
        'nombre de certificación',
        max_length=300,
        null=True,
        blank=True,
    )
    requisitos_certificacion = models.TextField(
        'requisitos de certificación',
        null=True,
        blank=True,
    )
    estado_cohorte = models.CharField(
        'estado de cohorte',
        max_length=20,
        choices=EstadoCohorte.choices,
        default=EstadoCohorte.POR_ANUNCIAR,
    )

    class Meta:
        db_table = 'cohorte'
        verbose_name = 'Cohorte'
        verbose_name_plural = 'Cohortes'
        ordering = ['fecha_inicio', 'id']

    @property
    def costo_por_hora_regular(self) -> Decimal | None:
        if self.precio_regular and self.duracion_horas and self.duracion_horas > 0:
            return (self.precio_regular / Decimal(self.duracion_horas)).quantize(Decimal('0.01'))
        return None

    def __str__(self) -> str:
        inicio = self.fecha_inicio.isoformat() if self.fecha_inicio else 'Próximamente'
        return f"{self.curso.nombre_limpio} | {self.modalidad.nombre} | {inicio}"


class DetalleHorario(models.Model):
    """Tabla 8: Horarios semanales detallados por cohorte."""

    cohorte = models.ForeignKey(
        Cohorte,
        on_delete=models.CASCADE,
        related_name='horarios',
        verbose_name='cohorte',
    )
    dia_semana = models.CharField('día de la semana', max_length=30)
    hora_inicio = models.TimeField('hora de inicio', null=True, blank=True)
    hora_fin = models.TimeField('hora de fin', null=True, blank=True)

    class Meta:
        db_table = 'detalle_horario'
        verbose_name = 'Detalle de Horario'
        verbose_name_plural = 'Detalles de Horario'
        ordering = ['id']

    def __str__(self) -> str:
        h_ini = self.hora_inicio.strftime('%H:%M') if self.hora_inicio else '--:--'
        h_fin = self.hora_fin.strftime('%H:%M') if self.hora_fin else '--:--'
        return f"{self.dia_semana} ({h_ini} - {h_fin})"


class Descuento(models.Model):
    """Tabla 9: Beneficios y descuentos comerciales asociados a una cohorte."""

    cohorte = models.ForeignKey(
        Cohorte,
        on_delete=models.CASCADE,
        related_name='descuentos',
        verbose_name='cohorte',
    )
    nombre_beneficio = models.CharField('nombre del beneficio', max_length=200)
    porcentaje = models.DecimalField('porcentaje (%)', max_digits=5, decimal_places=2)
    precio_con_descuento = models.DecimalField(
        'precio con descuento',
        max_digits=10,
        decimal_places=2,
        null=True,
        blank=True,
    )
    es_publico_general = models.BooleanField(
        'es público general',
        default=False,
        help_text='Marca el mejor descuento abierto al público general para evitar duplicación en métricas agregadas.',
    )

    class Meta:
        db_table = 'descuento'
        verbose_name = 'Descuento'
        verbose_name_plural = 'Descuentos'
        ordering = ['-es_publico_general', '-porcentaje']

    def __str__(self) -> str:
        return f"{self.nombre_beneficio} ({self.porcentaje}%)"
