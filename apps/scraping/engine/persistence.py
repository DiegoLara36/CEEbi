"""
Capa de persistencia transaccional y orquestación del motor de scraping hacia PostgreSQL.
Implementa deduplicación por hash_identidad, Regla 'Próximamente', historial ObservacionCohorte
y registro/notificación de IncidenciaScraping.
"""
import traceback
from dataclasses import dataclass
from decimal import Decimal
from typing import Callable

from django.db import transaction
from django.utils import timezone
from django.utils.text import slugify

from apps.catalog.models import (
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
from apps.scraping.engine.contracts import CursoExtraidoDTO, IncidenciaDTO
from apps.scraping.engine.notifier import (
    notificar_incidencia_desarrolladores,
    notificar_resumen_extraccion,
)
from apps.scraping.institutions.cibertec.scraper import CibertecScraper
from apps.scraping.institutions.pucp.scraper import PucpScraper
from apps.scraping.institutions.upc.scraper import UpcScraper
from apps.scraping.models import EjecucionScraping, IncidenciaScraping, ObservacionCohorte

SCRAPER_REGISTRY = {
    'pucp': PucpScraper,
    'cibertec': CibertecScraper,
    'upc': UpcScraper,
}


@dataclass
class ResultadoScraping:
    ejecucion_id: int | None
    cursos_validados: int
    cohortes_validadas: int
    incidencias_registradas: int
    estado_final: str
    dry_run: bool = False
    notificaciones_enviadas: int = 0


def obtener_o_crear_categoria(nombre: str, padre_nombre: str | None = None) -> Categoria:
    padre_obj = None
    if padre_nombre:
        slug_padre = slugify(padre_nombre)[:160] or 'general'
        padre_obj, _ = Categoria.objects.get_or_create(
            slug=slug_padre,
            id_categoria_padre=None,
            defaults={'nombre': padre_nombre[:150]},
        )

    slug_cat = slugify(nombre)[:160] or 'sin-categoria'
    cat_obj, _ = Categoria.objects.get_or_create(
        slug=slug_cat,
        id_categoria_padre=padre_obj,
        defaults={'nombre': nombre[:150]},
    )
    return cat_obj


@transaction.atomic
def persistir_curso_dto(
    dto: CursoExtraidoDTO,
    ejecucion: EjecucionScraping,
    institucion: Institucion,
) -> int:
    """
    Persiste un CursoExtraidoDTO completo y genera sus snapshots en ObservacionCohorte.
    Retorna la cantidad de cohortes procesadas.
    """
    curso, _ = Curso.objects.update_or_create(
        institucion=institucion,
        slug_normalizado=dto.slug_normalizado,
        defaults={
            'nombre_limpio': dto.nombre_limpio,
            'estado_publicacion': dto.estado_publicacion,
        },
    )

    for cat_dto in dto.categorias:
        cat_obj = obtener_o_crear_categoria(cat_dto.nombre, cat_dto.padre)
        CursoCategoria.objects.get_or_create(curso=curso, categoria=cat_obj)
        if cat_obj.id_categoria_padre_id:
            CursoCategoria.objects.get_or_create(
                curso=curso,
                categoria_id=cat_obj.id_categoria_padre_id,
            )

    if dto.contenidos:
        enes = [c.orden for c in dto.contenidos]
        for c_dto in dto.contenidos:
            Contenido.objects.update_or_create(
                curso=curso,
                orden=c_dto.orden,
                defaults={
                    'titulo_modulo': c_dto.titulo_modulo,
                    'descripcion': c_dto.descripcion,
                },
            )
        Contenido.objects.filter(curso=curso).exclude(orden__in=enes).delete()

    cohortes_procesadas = 0
    ahora = timezone.now()

    for coh_dto in dto.cohortes:
        slug_mod = slugify(coh_dto.modalidad)[:50] or 'virtual'
        modalidad_obj, _ = Modalidad.objects.get_or_create(
            slug=slug_mod,
            defaults={'nombre': coh_dto.modalidad},
        )

        cohorte = Cohorte.objects.filter(hash_identidad=coh_dto.hash_identidad).first()

        # Regla "Próximamente": si ahora llega fecha_inicio para un curso+modalidad que estaba sin fecha,
        # actualizar dicha cohorte existente en lugar de duplicarla.
        if cohorte is None and coh_dto.fecha_inicio is not None:
            pendientes_qs = Cohorte.objects.filter(
                curso=curso,
                modalidad=modalidad_obj,
                fecha_inicio__isnull=True,
            )
            cohorte = (
                pendientes_qs.filter(url_origen=coh_dto.url_origen).first()
                or pendientes_qs.first()
            )

        campos_cohorte = {
            'curso': curso,
            'modalidad': modalidad_obj,
            'hash_identidad': coh_dto.hash_identidad,
            'url_origen': coh_dto.url_origen,
            'url_brochure': coh_dto.url_brochure or (cohorte.url_brochure if cohorte else None),
            'fecha_inicio': coh_dto.fecha_inicio,
            'fecha_fin': coh_dto.fecha_fin,
            'duracion_horas': coh_dto.duracion_horas,
            'duracion_semanas': coh_dto.duracion_semanas,
            'precio_regular': (
                coh_dto.precio_regular
                if coh_dto.precio_regular is not None
                else (cohorte.precio_regular if cohorte else None)
            ),
            'moneda': coh_dto.moneda,
            'tipo_certificacion': coh_dto.tipo_certificacion,
            'nombre_certificacion': coh_dto.nombre_certificacion,
            'requisitos_certificacion': coh_dto.requisitos_certificacion,
            'estado_cohorte': coh_dto.estado_cohorte,
        }

        if cohorte is None:
            cohorte = Cohorte.objects.create(**campos_cohorte)
        else:
            for k, v in campos_cohorte.items():
                setattr(cohorte, k, v)
            cohorte.save()

        cohorte.horarios.all().delete()
        if coh_dto.horarios:
            DetalleHorario.objects.bulk_create(
                [
                    DetalleHorario(
                        cohorte=cohorte,
                        dia_semana=h.dia_semana,
                        hora_inicio=h.hora_inicio,
                        hora_fin=h.hora_fin,
                    )
                    for h in coh_dto.horarios
                ]
            )

        cohorte.descuentos.all().delete()
        if coh_dto.descuentos:
            Descuento.objects.bulk_create(
                [
                    Descuento(
                        cohorte=cohorte,
                        nombre_beneficio=d.nombre_beneficio,
                        porcentaje=d.porcentaje,
                        precio_con_descuento=d.precio_con_descuento,
                        es_publico_general=d.es_publico_general,
                    )
                    for d in coh_dto.descuentos
                ]
            )

        desc_publico = next((d for d in coh_dto.descuentos if d.es_publico_general), None)
        precio_pub_obs = desc_publico.precio_con_descuento if desc_publico else None
        precio_efectivo = precio_pub_obs if precio_pub_obs is not None else cohorte.precio_regular

        costo_hora_obs = None
        if precio_efectivo is not None and cohorte.duracion_horas and cohorte.duracion_horas > 0:
            costo_hora_obs = (precio_efectivo / Decimal(cohorte.duracion_horas)).quantize(
                Decimal('0.01')
            )

        ObservacionCohorte.objects.create(
            ejecucion=ejecucion,
            cohorte=cohorte,
            fecha_captura=ahora,
            precio_regular_obs=cohorte.precio_regular,
            precio_publico_desc_obs=precio_pub_obs,
            costo_hora_obs=costo_hora_obs,
            estado_observado=cohorte.estado_cohorte,
        )
        cohortes_procesadas += 1

    return cohortes_procesadas


def ejecutar_pipeline_scraping(
    source: str = 'all',
    limit: int | None = None,
    dry_run: bool = False,
    tipo_ejecucion: str | None = None,
    usuario=None,
    respetar_activas: bool = False,
    log_fn: Callable[[str], None] | None = None,
) -> ResultadoScraping:
    """
    Orquesta la extracción, validación Pydantic y persistencia/auditoría en PostgreSQL.
    """
    log = log_fn or (lambda msg: None)
    source_norm = source.lower().strip()

    if source_norm == 'all':
        alcance = EjecucionScraping.Alcance.TODAS
        fuentes = ['pucp', 'cibertec', 'upc']
    elif source_norm == 'pucp':
        alcance = EjecucionScraping.Alcance.PUCP
        fuentes = ['pucp']
    elif source_norm == 'cibertec':
        alcance = EjecucionScraping.Alcance.CIBERTEC
        fuentes = ['cibertec']
    elif source_norm == 'upc':
        alcance = EjecucionScraping.Alcance.UPC
        fuentes = ['upc']
    else:
        raise ValueError(f"Fuente no soportada: {source}")

    if limit is not None:
        tipo_real = EjecucionScraping.TipoEjecucion.PRUEBA
    else:
        tipo_real = tipo_ejecucion or EjecucionScraping.TipoEjecucion.PROGRAMADA

    if respetar_activas and not dry_run:
        activas = set(
            Institucion.objects.filter(slug__in=fuentes, activa=True).values_list('slug', flat=True)
        )
        fuentes = [f for f in fuentes if f in activas]

    ejecucion = None
    if not dry_run:
        ejecucion = EjecucionScraping.objects.create(
            usuario=usuario,
            alcance=alcance,
            tipo_ejecucion=tipo_real,
            estado=EjecucionScraping.EstadoEjecucion.EN_PROCESO,
        )

    total_cursos = 0
    total_cohortes = 0
    total_incidencias = 0
    fuentes_resumen: list[dict] = []

    for slug_fuente in fuentes:
        scraper_cls = SCRAPER_REGISTRY[slug_fuente]
        scraper = scraper_cls(log_fn=log)

        institucion_obj = None
        if not dry_run:
            institucion_obj, _ = Institucion.objects.get_or_create(
                slug=scraper.slug,
                defaults={
                    'nombre': scraper.nombre,
                    'url_base': scraper.url_base,
                    'activa': True,
                },
            )

        log(f"=== Iniciando extracción de {scraper.nombre} (limit={limit}, dry_run={dry_run}) ===")
        try:
            cursos_dto, incidencias_dto = scraper.extraer(limit=limit)
        except Exception as exc:
            cursos_dto = []
            incidencias_dto = [
                IncidenciaDTO(
                    institucion_slug=scraper.slug,
                    url_afectada=scraper.url_base,
                    mensaje_error=f"Fallo crítico en scraper {scraper.nombre}: {exc}",
                    traceback=traceback.format_exc(),
                )
            ]

        if dry_run:
            n_coh_dry = sum(len(c.cohortes) for c in cursos_dto)
            total_cursos += len(cursos_dto)
            total_cohortes += n_coh_dry
            total_incidencias += len(incidencias_dto)
            fuentes_resumen.append(
                {
                    'slug': scraper.slug,
                    'nombre': scraper.nombre,
                    'cursos': len(cursos_dto),
                    'cohortes': n_coh_dry,
                    'incidencias': len(incidencias_dto),
                }
            )
            for c_dto in cursos_dto:
                brochures_ok = sum(1 for coh in c_dto.cohortes if coh.url_brochure)
                log(
                    f"  [DRY-RUN OK] [{c_dto.institucion_slug.upper()}] {c_dto.nombre_limpio} "
                    f"| cohortes={len(c_dto.cohortes)} | módulos={len(c_dto.contenidos)} "
                    f"| brochures={brochures_ok}"
                )
            for inc_dto in incidencias_dto:
                log(f"  [DRY-RUN INCIDENCIA] {inc_dto.url_afectada} -> {inc_dto.mensaje_error}")
            continue

        cursos_fuente = 0
        cohortes_fuente = 0
        incidencias_fuente = 0

        for inc_dto in incidencias_dto:
            inc = IncidenciaScraping.objects.create(
                ejecucion=ejecucion,
                institucion=institucion_obj,
                url_afectada=inc_dto.url_afectada[:500],
                mensaje_error=inc_dto.mensaje_error,
                traceback=inc_dto.traceback,
            )
            notificar_incidencia_desarrolladores(inc)
            total_incidencias += 1
            incidencias_fuente += 1

        for c_dto in cursos_dto:
            try:
                n_coh = persistir_curso_dto(c_dto, ejecucion=ejecucion, institucion=institucion_obj)
                total_cursos += 1
                total_cohortes += n_coh
                cursos_fuente += 1
                cohortes_fuente += n_coh
            except Exception as exc:
                inc = IncidenciaScraping.objects.create(
                    ejecucion=ejecucion,
                    institucion=institucion_obj,
                    url_afectada=(c_dto.cohortes[0].url_origen if c_dto.cohortes else '')[:500],
                    mensaje_error=f"Error al persistir '{c_dto.nombre_limpio}': {exc}",
                    traceback=traceback.format_exc(),
                )
                notificar_incidencia_desarrolladores(inc)
                total_incidencias += 1
                incidencias_fuente += 1

        fuentes_resumen.append(
            {
                'slug': scraper.slug,
                'nombre': scraper.nombre,
                'cursos': cursos_fuente,
                'cohortes': cohortes_fuente,
                'incidencias': incidencias_fuente,
            }
        )

    if total_cursos > 0 and total_incidencias == 0:
        estado_final = EjecucionScraping.EstadoEjecucion.COMPLETADO
    elif total_cursos > 0 and total_incidencias > 0:
        estado_final = EjecucionScraping.EstadoEjecucion.PARCIAL
    else:
        estado_final = EjecucionScraping.EstadoEjecucion.FALLIDO

    notificaciones_enviadas = 0
    if ejecucion is not None:
        ejecucion.estado = estado_final
        ejecucion.fecha_fin = timezone.now()
        ejecucion.save(update_fields=['estado', 'fecha_fin'])

        notificaciones_enviadas = notificar_resumen_extraccion(
            ejecucion=ejecucion,
            fuentes_resumen=fuentes_resumen,
            total_cursos=total_cursos,
            total_cohortes=total_cohortes,
            total_incidencias=total_incidencias,
        )
        if notificaciones_enviadas > 0:
            log(f"[Correo] Notificación de extracción enviada a {notificaciones_enviadas} destinatario(s) activo(s).")
        else:
            log("[Correo] Sin destinatarios activos o notificación no enviada.")

    return ResultadoScraping(
        ejecucion_id=ejecucion.pk if ejecucion else None,
        cursos_validados=total_cursos,
        cohortes_validadas=total_cohortes,
        incidencias_registradas=total_incidencias,
        estado_final=estado_final,
        dry_run=dry_run,
        notificaciones_enviadas=notificaciones_enviadas,
    )
