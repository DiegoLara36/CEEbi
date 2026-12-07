import json
from datetime import date, datetime
from decimal import Decimal

from django.db import connection
from django.http import Http404, JsonResponse
from django.shortcuts import render


def _dictfetchall(cursor) -> list[dict]:
    columns = [col[0] for col in cursor.description]
    rows = []
    for row in cursor.fetchall():
        item = {}
        for col, val in zip(columns, row):
            if isinstance(val, Decimal):
                item[col] = float(val)
            elif isinstance(val, (date, datetime)):
                item[col] = val.isoformat()
            elif col in ('descuentos_json', 'beneficios_json') and isinstance(val, str):
                item[col] = json.loads(val)
            else:
                item[col] = val
        rows.append(item)
    return rows


def _promedio(valores: list[float | None]) -> float | None:
    limpios = [v for v in valores if v is not None]
    if not limpios:
        return None
    return round(sum(limpios) / len(limpios), 2)


def _delta_pct(a: float | None, b: float | None) -> float | None:
    if a is None or b is None or b == 0:
        return None
    return round(((a - b) / b) * 100.0, 2)


def dashboard_home(request):
    """Vista pública principal que aloja los 3 dashboards interactivos de CEE."""
    with connection.cursor() as cursor:
        cursor.execute(
            """
            SELECT
                curso_id,
                institucion_nombre,
                institucion_slug,
                curso_nombre,
                categoria_nombre
            FROM vw_bi_benchmarking
            ORDER BY institucion_nombre ASC, curso_nombre ASC
            """
        )
        catalogo_cursos = _dictfetchall(cursor)

        cursor.execute(
            """
            SELECT DISTINCT categoria_nombre
            FROM vw_bi_mercado_cursos
            ORDER BY categoria_nombre ASC
            """
        )
        categorias = [r[0] for r in cursor.fetchall() if r[0]]

        cursor.execute(
            """
            SELECT DISTINCT modalidad_principal
            FROM vw_bi_mercado_cursos
            WHERE modalidad_principal IS NOT NULL
            ORDER BY modalidad_principal ASC
            """
        )
        modalidades = [r[0] for r in cursor.fetchall() if r[0]]

    # Preseleccionar cursos representativos de PUCP y Cibertec (ej. Power BI) para Ficha y Benchmarking
    default_pucp_id = None
    default_cibertec_id = None
    for c in catalogo_cursos:
        nombre_low = c['curso_nombre'].lower()
        if c['institucion_slug'] == 'pucp':
            if default_pucp_id is None or 'power bi' in nombre_low:
                default_pucp_id = c['curso_id']
                if 'power bi essentials' in nombre_low:
                    break
    for c in catalogo_cursos:
        nombre_low = c['curso_nombre'].lower()
        if c['institucion_slug'] == 'cibertec':
            if default_cibertec_id is None or 'power bi' in nombre_low:
                default_cibertec_id = c['curso_id']
                if 'power bi intermedio' in nombre_low and 'ia' not in nombre_low:
                    break

    curso_inicial_ficha = default_pucp_id or (catalogo_cursos[0]['curso_id'] if catalogo_cursos else None)
    curso_a_default = default_pucp_id or curso_inicial_ficha
    curso_b_default = default_cibertec_id or (
        catalogo_cursos[-1]['curso_id'] if catalogo_cursos else None
    )

    return render(
        request,
        'analytics/dashboards.html',
        {
            'catalogo_cursos': catalogo_cursos,
            'categorias': categorias,
            'modalidades': modalidades,
            'curso_inicial_ficha': curso_inicial_ficha,
            'curso_a_default': curso_a_default,
            'curso_b_default': curso_b_default,
        },
    )


def api_mercado_cursos(request):
    """Endpoint JSON para Dashboard 1 (Panorama del Mercado) desde vw_bi_mercado_cursos."""
    institucion = (request.GET.get('institucion') or '').strip().lower()
    categoria = (request.GET.get('categoria') or '').strip()
    modalidad = (request.GET.get('modalidad') or '').strip()
    tipo_precio = (request.GET.get('tipo_precio') or 'efectivo').strip().lower()
    usar_regular = tipo_precio == 'regular'

    condiciones = []
    params = []

    if institucion in ('pucp', 'cibertec', 'upc'):
        condiciones.append('institucion_slug = %s')
        params.append(institucion)
    if categoria and categoria.lower() != 'all':
        condiciones.append('categoria_nombre = %s')
        params.append(categoria)
    if modalidad and modalidad.lower() != 'all':
        condiciones.append('modalidades_disponibles ILIKE %s')
        params.append(f"%{modalidad}%")

    where_sql = f"WHERE {' AND '.join(condiciones)}" if condiciones else ''

    with connection.cursor() as cursor:
        cursor.execute(
            f"""
            SELECT *
            FROM vw_bi_mercado_cursos
            {where_sql}
            ORDER BY institucion_nombre ASC, curso_nombre ASC
            """,
            params,
        )
        filas = _dictfetchall(cursor)

    campo_precio = 'precio_regular_promedio' if usar_regular else 'precio_publico_efectivo'
    campo_costo_h = 'costo_por_hora_regular' if usar_regular else 'costo_por_hora_efectivo'

    filas_pucp = [f for f in filas if f['institucion_slug'] == 'pucp']
    filas_cib = [f for f in filas if f['institucion_slug'] == 'cibertec']
    filas_upc = [f for f in filas if f['institucion_slug'] == 'upc']

    total_cursos = len(filas)
    con_descuento = sum(1 for f in filas if f.get('tiene_descuento_publico') or f.get('tiene_algun_descuento'))
    pct_con_descuento = round((con_descuento / total_cursos) * 100.0, 1) if total_cursos > 0 else 0.0
    proximas_30d = sum(int(f.get('cohortes_proximas_30d') or 0) for f in filas)

    kpis = {
        'total_cursos': total_cursos,
        'cursos_pucp': len(filas_pucp),
        'cursos_cibertec': len(filas_cib),
        'cursos_upc': len(filas_upc),
        'precio_promedio': _promedio([f.get(campo_precio) for f in filas]),
        'precio_promedio_pucp': _promedio([f.get(campo_precio) for f in filas_pucp]),
        'precio_promedio_cibertec': _promedio([f.get(campo_precio) for f in filas_cib]),
        'precio_promedio_upc': _promedio([f.get(campo_precio) for f in filas_upc]),
        'costo_hora_promedio': _promedio([f.get(campo_costo_h) for f in filas]),
        'costo_hora_pucp': _promedio([f.get(campo_costo_h) for f in filas_pucp]),
        'costo_hora_cibertec': _promedio([f.get(campo_costo_h) for f in filas_cib]),
        'costo_hora_upc': _promedio([f.get(campo_costo_h) for f in filas_upc]),
        'porcentaje_con_descuento': pct_con_descuento,
        'cohortes_proximas_30d': proximas_30d,
        'modo_precio': 'regular' if usar_regular else 'efectivo',
    }

    # Agrupación por Categoría
    mapa_cat: dict[str, dict] = {}
    for f in filas:
        cat = f['categoria_nombre']
        if cat not in mapa_cat:
            mapa_cat[cat] = {'categoria': cat, 'pucp': 0, 'cibertec': 0, 'upc': 0, 'precios': []}
        mapa_cat[cat][f['institucion_slug']] = mapa_cat[cat].get(f['institucion_slug'], 0) + 1
        if f.get(campo_precio) is not None:
            mapa_cat[cat]['precios'].append(f[campo_precio])

    por_categoria = sorted(
        [
            {
                'categoria': v['categoria'],
                'pucp': v['pucp'],
                'cibertec': v['cibertec'],
                'upc': v['upc'],
                'total': v['pucp'] + v['cibertec'] + v['upc'],
                'precio_promedio': _promedio(v['precios']),
            }
            for v in mapa_cat.values()
        ],
        key=lambda x: x['total'],
        reverse=True,
    )

    # Agrupación por Modalidad
    orden_mod = ['Virtual', 'Presencial', 'Semipresencial']
    mapa_mod = {m: {'modalidad': m, 'pucp': 0, 'cibertec': 0, 'upc': 0} for m in orden_mod}
    for f in filas:
        mod = f.get('modalidad_principal') or 'Virtual'
        if mod not in mapa_mod:
            mapa_mod[mod] = {'modalidad': mod, 'pucp': 0, 'cibertec': 0, 'upc': 0}
        mapa_mod[mod][f['institucion_slug']] = mapa_mod[mod].get(f['institucion_slug'], 0) + 1

    por_modalidad = [
        v for v in mapa_mod.values() if (v['pucp'] + v['cibertec'] + v['upc']) > 0
    ]

    # Serie Scatter / Burbujas
    scatter = []
    for f in filas:
        monto = f.get(campo_precio)
        duracion = f.get('duracion_horas')
        costo_h = f.get(campo_costo_h)
        if monto is not None and duracion is not None:
            scatter.append(
                {
                    'curso_id': f['curso_id'],
                    'curso_nombre': f['curso_nombre'],
                    'institucion_nombre': f['institucion_nombre'],
                    'institucion_slug': f['institucion_slug'],
                    'categoria_nombre': f['categoria_nombre'],
                    'modalidad_principal': f['modalidad_principal'],
                    'duracion_horas': duracion,
                    'monto': monto,
                    'precio_regular': f.get('precio_regular_promedio'),
                    'precio_efectivo': f.get('precio_publico_efectivo'),
                    'costo_por_hora': costo_h or round(monto / duracion, 2),
                    'max_porcentaje_publico': f.get('max_porcentaje_publico') or 0,
                    'cohortes_vigentes': f.get('cohortes_vigentes') or 0,
                    'proxima_apertura': f.get('proxima_apertura'),
                }
            )

    return JsonResponse(
        {
            'kpis': kpis,
            'por_categoria': por_categoria,
            'por_modalidad': por_modalidad,
            'scatter': scatter,
        }
    )


def api_ficha_curso(request, curso_id: int):
    """Endpoint JSON para Dashboard 2 (Ficha de Curso) desde vw_bi_detalle_curso y vw_bi_historial_curso."""
    with connection.cursor() as cursor:
        cursor.execute(
            """
            SELECT *
            FROM vw_bi_detalle_curso
            WHERE curso_id = %s
            ORDER BY es_vigente DESC, fecha_inicio ASC NULLS LAST, cohorte_id ASC
            """,
            [curso_id],
        )
        cohortes = _dictfetchall(cursor)

        if not cohortes:
            raise Http404('Curso no encontrado en las vistas analíticas.')

        cursor.execute(
            """
            SELECT *
            FROM vw_bi_historial_curso
            WHERE curso_id = %s
            ORDER BY fecha_captura ASC, cohorte_id ASC
            """,
            [curso_id],
        )
        historial = _dictfetchall(cursor)

        cursor.execute(
            """
            SELECT orden, titulo_modulo, descripcion
            FROM contenido
            WHERE curso_id = %s
            ORDER BY orden ASC
            """,
            [curso_id],
        )
        contenidos = _dictfetchall(cursor)

    cabecera = cohortes[0]
    vigentes = [c for c in cohortes if c.get('es_vigente')]
    base_kpi = vigentes if vigentes else cohortes

    hoy_iso = date.today().isoformat()
    fechas_futuras = sorted(
        [c['fecha_inicio'] for c in vigentes if c.get('fecha_inicio') and c['fecha_inicio'] >= hoy_iso]
    )
    brochure = next((c['url_brochure'] for c in cohortes if c.get('url_brochure')), None)
    url_origen = next((c['url_origen'] for c in cohortes if c.get('url_origen')), None)

    kpis = {
        'curso_id': cabecera['curso_id'],
        'curso_nombre': cabecera['curso_nombre'],
        'institucion_nombre': cabecera['institucion_nombre'],
        'institucion_slug': cabecera['institucion_slug'],
        'categoria_nombre': cabecera['categoria_nombre'],
        'estado_publicacion': cabecera['estado_publicacion'],
        'cohortes_activas': len(vigentes),
        'total_cohortes': len(cohortes),
        'precio_efectivo_promedio': _promedio([c.get('precio_publico_efectivo') for c in base_kpi]),
        'precio_regular_promedio': _promedio([c.get('precio_regular') for c in base_kpi]),
        'duracion_horas': _promedio([c.get('duracion_horas') for c in base_kpi]),
        'duracion_semanas': _promedio([c.get('duracion_semanas') for c in base_kpi]),
        'costo_hora_efectivo': _promedio([c.get('costo_hora_efectivo') for c in base_kpi]),
        'proxima_apertura': fechas_futuras[0] if fechas_futuras else None,
        'url_brochure': brochure,
        'url_origen': url_origen,
    }

    descuentos_especiales = []
    for c in cohortes:
        lista_desc = c.get('descuentos_json') or []
        for d in lista_desc:
            descuentos_especiales.append(
                {
                    'cohorte_id': c['cohorte_id'],
                    'modalidad_nombre': c['modalidad_nombre'],
                    'fecha_inicio': c.get('fecha_inicio') or 'Por anunciar',
                    'precio_regular': c.get('precio_regular'),
                    'nombre_beneficio': d.get('nombre_beneficio'),
                    'porcentaje': float(d['porcentaje']) if d.get('porcentaje') is not None else 0.0,
                    'precio_con_descuento': (
                        float(d['precio_con_descuento'])
                        if d.get('precio_con_descuento') is not None
                        else None
                    ),
                    'es_publico_general': bool(d.get('es_publico_general')),
                }
            )

    return JsonResponse(
        {
            'kpis': kpis,
            'cohortes': cohortes,
            'descuentos_especiales': descuentos_especiales,
            'historial': historial,
            'contenidos': contenidos,
        }
    )


def api_benchmarking(request):
    """Endpoint JSON para Dashboard 3 (Benchmarking 1 vs. 1) desde vw_bi_benchmarking y vw_bi_historial_curso."""
    try:
        curso_a_id = int(request.GET.get('curso_a', '0'))
        curso_b_id = int(request.GET.get('curso_b', '0'))
    except ValueError:
        return JsonResponse({'error': 'Parámetros curso_a y curso_b inválidos.'}, status=400)

    tipo_precio = (request.GET.get('tipo_precio') or 'efectivo').strip().lower()
    usar_regular = tipo_precio == 'regular'

    with connection.cursor() as cursor:
        cursor.execute(
            """
            SELECT *
            FROM vw_bi_benchmarking
            WHERE curso_id IN (%s, %s)
            """,
            [curso_a_id, curso_b_id],
        )
        filas = _dictfetchall(cursor)

        cursor.execute(
            """
            SELECT
                curso_id,
                TO_CHAR(fecha_captura AT TIME ZONE 'America/Lima', 'YYYY-MM-DD HH24:MI') AS momento_captura,
                ROUND(AVG(precio_regular_obs), 2) AS precio_regular_prom,
                ROUND(AVG(precio_efectivo_obs), 2) AS precio_efectivo_prom,
                ROUND(AVG(costo_hora_obs), 2) AS costo_hora_prom
            FROM vw_bi_historial_curso
            WHERE curso_id IN (%s, %s)
            GROUP BY curso_id, TO_CHAR(fecha_captura AT TIME ZONE 'America/Lima', 'YYYY-MM-DD HH24:MI')
            ORDER BY momento_captura ASC
            """,
            [curso_a_id, curso_b_id],
        )
        historial_raw = _dictfetchall(cursor)

    por_id = {f['curso_id']: f for f in filas}
    curso_a = por_id.get(curso_a_id)
    curso_b = por_id.get(curso_b_id)
    if not curso_a or not curso_b:
        raise Http404('Uno o ambos cursos seleccionados no existen.')

    campo_precio = 'precio_regular_promedio' if usar_regular else 'precio_efectivo_promedio'
    campo_costo_h = 'costo_hora_regular' if usar_regular else 'costo_hora_efectivo'

    metricas_a = {
        'precio_vigente': curso_a.get(campo_precio),
        'costo_por_hora': curso_a.get(campo_costo_h),
        'duracion_horas': curso_a.get('duracion_horas_total'),
        'intensidad_horaria': curso_a.get('intensidad_horaria_semanal'),
    }
    metricas_b = {
        'precio_vigente': curso_b.get(campo_precio),
        'costo_por_hora': curso_b.get(campo_costo_h),
        'duracion_horas': curso_b.get('duracion_horas_total'),
        'intensidad_horaria': curso_b.get('intensidad_horaria_semanal'),
    }

    brechas = {
        'precio_delta_pct': _delta_pct(metricas_a['precio_vigente'], metricas_b['precio_vigente']),
        'costo_hora_delta_pct': _delta_pct(metricas_a['costo_por_hora'], metricas_b['costo_por_hora']),
        'duracion_delta_pct': _delta_pct(metricas_a['duracion_horas'], metricas_b['duracion_horas']),
        'intensidad_delta_pct': _delta_pct(
            metricas_a['intensidad_horaria'], metricas_b['intensidad_horaria']
        ),
    }

    hist_a = [h for h in historial_raw if h['curso_id'] == curso_a_id]
    hist_b = [h for h in historial_raw if h['curso_id'] == curso_b_id]

    return JsonResponse(
        {
            'modo_precio': 'regular' if usar_regular else 'efectivo',
            'curso_a': {**curso_a, 'metricas_activas': metricas_a},
            'curso_b': {**curso_b, 'metricas_activas': metricas_b},
            'brechas': brechas,
            'historial': {
                'curso_a': hist_a,
                'curso_b': hist_b,
            },
        }
    )
