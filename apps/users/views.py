import threading

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import close_old_connections
from django.http import HttpResponseForbidden, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from apps.catalog.models import Institucion
from apps.scraping.engine.persistence import ejecutar_pipeline_scraping
from apps.scraping.models import EjecucionScraping, IncidenciaScraping


def _lanzar_scraping_background(source: str, limit: int | None, usuario_id: int):
    close_old_connections()
    try:
        from apps.users.models import Usuario

        usuario = Usuario.objects.filter(pk=usuario_id).first()
        tipo = (
            EjecucionScraping.TipoEjecucion.PRUEBA
            if limit is not None
            else EjecucionScraping.TipoEjecucion.MANUAL
        )
        ejecutar_pipeline_scraping(
            source=source,
            limit=limit,
            dry_run=False,
            tipo_ejecucion=tipo,
            usuario=usuario,
            respetar_activas=(source == 'all'),
        )
    finally:
        close_old_connections()


@login_required
def panel_operaciones(request):
    instituciones = Institucion.objects.all().order_by('nombre')
    ejecuciones = (
        EjecucionScraping.objects.select_related('usuario')
        .all()
        .order_by('-fecha_inicio')[:20]
    )
    incidencias = (
        IncidenciaScraping.objects.select_related('institucion', 'ejecucion')
        .all()
        .order_by('resuelto', '-id')[:25]
    )
    hay_en_proceso = EjecucionScraping.objects.filter(
        estado=EjecucionScraping.EstadoEjecucion.EN_PROCESO
    ).exists()

    return render(
        request,
        'users/operaciones.html',
        {
            'instituciones': instituciones,
            'ejecuciones': ejecuciones,
            'incidencias': incidencias,
            'hay_en_proceso': hay_en_proceso,
        },
    )


@login_required
@require_POST
def alternar_institucion(request, institucion_id: int):
    if not request.user.es_operador:
        return HttpResponseForbidden('Solo el rol OPERADOR puede modificar fuentes activas.')
    inst = get_object_or_404(Institucion, pk=institucion_id)
    inst.activa = not inst.activa
    inst.save(update_fields=['activa'])
    estado_txt = 'activada' if inst.activa else 'desactivada'
    messages.success(request, f"Fuente {inst.nombre} {estado_txt} correctamente.")
    return redirect('users:operaciones')


@login_required
@require_POST
def ejecutar_scraping_manual(request):
    if not request.user.es_operador:
        return HttpResponseForbidden('Solo el rol OPERADOR puede lanzar ejecuciones manuales.')

    if EjecucionScraping.objects.filter(estado=EjecucionScraping.EstadoEjecucion.EN_PROCESO).exists():
        messages.warning(request, 'Ya existe una corrida de scraping en ejecución.')
        return redirect('users:operaciones')

    source = request.POST.get('source', 'all')
    if source not in ('all', 'pucp', 'cibertec'):
        source = 'all'

    limit_raw = (request.POST.get('limit') or '').strip()
    limit = int(limit_raw) if limit_raw.isdigit() and int(limit_raw) > 0 else None

    hilo = threading.Thread(
        target=_lanzar_scraping_background,
        args=(source, limit, request.user.pk),
        daemon=True,
    )
    hilo.start()

    modo = f"prueba rápida ({limit} cursos)" if limit else 'completa'
    messages.success(
        request,
        f"Ejecución manual iniciada en segundo plano (alcance: {source.upper()}, modalidad: {modo}).",
    )
    return redirect('users:operaciones')


@login_required
@require_POST
def resolver_incidencia(request, incidencia_id: int):
    inc = get_object_or_404(IncidenciaScraping, pk=incidencia_id)
    inc.resuelto = not inc.resuelto
    inc.save(update_fields=['resuelto'])
    messages.success(request, f"Incidencia #{inc.pk} actualizada.")
    return redirect('users:operaciones')


@login_required
def api_estado_ejecuciones(request):
    ejecuciones = list(
        EjecucionScraping.objects.order_by('-fecha_inicio')[:10].values(
            'id', 'alcance', 'tipo_ejecucion', 'estado', 'fecha_inicio', 'fecha_fin'
        )
    )
    en_proceso = any(e['estado'] == EjecucionScraping.EstadoEjecucion.EN_PROCESO for e in ejecuciones)
    return JsonResponse({'en_proceso': en_proceso, 'ejecuciones': ejecuciones})
