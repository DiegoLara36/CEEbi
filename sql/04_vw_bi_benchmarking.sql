-- =============================================================================
-- Vista 3: vw_bi_benchmarking (Dashboard 3 - Benchmarking 1 vs. 1)
-- Grano: 1 fila consolidada por Curso con métricas comparativas de costo/hora,
-- precio vigente, duración total, intensidad horaria (horas/semana) y matriz de beneficios.
-- =============================================================================

CREATE OR REPLACE VIEW vw_bi_benchmarking AS
WITH cte_categoria_principal AS (
    SELECT DISTINCT ON (cc.curso_id)
        cc.curso_id,
        cat.nombre AS categoria_nombre
    FROM curso_categoria cc
    JOIN categoria cat ON cat.id_categoria = cc.id_categoria
    ORDER BY cc.curso_id, (cat.id_categoria_padre IS NULL) ASC, cat.id_categoria ASC
),
cte_modulos AS (
    SELECT
        con.curso_id,
        COUNT(con.id)::int AS total_modulos
    FROM contenido con
    GROUP BY con.curso_id
),
cte_descuento_cohorte AS (
    SELECT
        d.cohorte_id,
        MIN(d.precio_con_descuento) FILTER (WHERE d.es_publico_general = TRUE) AS min_precio_publico,
        MAX(d.porcentaje) FILTER (WHERE d.es_publico_general = TRUE) AS max_pct_publico,
        BOOL_OR(d.es_publico_general = TRUE AND d.porcentaje > 0) AS tiene_descuento_publico
    FROM descuento d
    GROUP BY d.cohorte_id
),
cte_beneficios_curso AS (
    SELECT
        coh.curso_id,
        STRING_AGG(
            DISTINCT (d.nombre_beneficio || ' (' || TRIM(TO_CHAR(d.porcentaje, 'FM990.##')) || '%)'),
            ' | '
        ) AS resumen_descuentos,
        JSONB_AGG(
            DISTINCT JSONB_BUILD_OBJECT(
                'nombre_beneficio', d.nombre_beneficio,
                'porcentaje', d.porcentaje,
                'es_publico_general', d.es_publico_general
            )
        ) AS beneficios_json
    FROM cohorte coh
    JOIN descuento d ON d.cohorte_id = coh.id
    WHERE coh.estado_cohorte IN ('ABIERTA', 'PROXIMA', 'POR_ANUNCIAR')
    GROUP BY coh.curso_id
),
cte_cohortes_base AS (
    SELECT
        coh.id AS cohorte_id,
        coh.curso_id,
        m.nombre AS modalidad_nombre,
        coh.estado_cohorte,
        (coh.estado_cohorte IN ('ABIERTA', 'PROXIMA', 'POR_ANUNCIAR')) AS es_vigente,
        coh.fecha_inicio,
        coh.duracion_horas,
        coh.duracion_semanas,
        coh.precio_regular,
        COALESCE(dc.min_precio_publico, coh.precio_regular) AS precio_efectivo,
        CASE
            WHEN coh.duracion_horas > 0 AND coh.precio_regular IS NOT NULL
            THEN ROUND(coh.precio_regular / coh.duracion_horas::numeric, 2)
            ELSE NULL
        END AS costo_hora_regular,
        CASE
            WHEN coh.duracion_horas > 0 AND COALESCE(dc.min_precio_publico, coh.precio_regular) IS NOT NULL
            THEN ROUND(COALESCE(dc.min_precio_publico, coh.precio_regular) / coh.duracion_horas::numeric, 2)
            ELSE NULL
        END AS costo_hora_efectivo,
        CASE
            WHEN coh.duracion_semanas > 0 AND coh.duracion_horas > 0
            THEN ROUND(coh.duracion_horas::numeric / coh.duracion_semanas::numeric, 2)
            ELSE NULL
        END AS intensidad_horaria,
        coh.tipo_certificacion,
        coh.nombre_certificacion,
        coh.url_brochure,
        coh.url_origen,
        COALESCE(dc.tiene_descuento_publico, FALSE) AS tiene_descuento_publico,
        COALESCE(dc.max_pct_publico, 0::numeric) AS max_pct_publico
    FROM cohorte coh
    JOIN modalidad m ON m.id = coh.modalidad_id
    LEFT JOIN cte_descuento_cohorte dc ON dc.cohorte_id = coh.id
)
SELECT
    c.id AS curso_id,
    i.id AS institucion_id,
    i.nombre AS institucion_nombre,
    i.slug AS institucion_slug,
    c.nombre_limpio AS curso_nombre,
    c.slug_normalizado,
    c.estado_publicacion,
    COALESCE(cp.categoria_nombre, 'Sin categoría') AS categoria_nombre,
    STRING_AGG(DISTINCT cb.modalidad_nombre, ', ' ORDER BY cb.modalidad_nombre)
        FILTER (WHERE cb.es_vigente) AS modalidades_vigentes,
    COUNT(cb.cohorte_id) FILTER (WHERE cb.es_vigente)::int AS cohortes_vigentes,
    ROUND(COALESCE(AVG(cb.precio_regular) FILTER (WHERE cb.es_vigente), AVG(cb.precio_regular)), 2) AS precio_regular_promedio,
    ROUND(COALESCE(AVG(cb.precio_efectivo) FILTER (WHERE cb.es_vigente), AVG(cb.precio_efectivo)), 2) AS precio_efectivo_promedio,
    ROUND(COALESCE(AVG(cb.costo_hora_regular) FILTER (WHERE cb.es_vigente), AVG(cb.costo_hora_regular)), 2) AS costo_hora_regular,
    ROUND(COALESCE(AVG(cb.costo_hora_efectivo) FILTER (WHERE cb.es_vigente), AVG(cb.costo_hora_efectivo)), 2) AS costo_hora_efectivo,
    ROUND(COALESCE(AVG(cb.duracion_horas::numeric) FILTER (WHERE cb.es_vigente), AVG(cb.duracion_horas::numeric)), 1) AS duracion_horas_total,
    ROUND(COALESCE(AVG(cb.duracion_semanas::numeric) FILTER (WHERE cb.es_vigente), AVG(cb.duracion_semanas::numeric)), 1) AS duracion_semanas_total,
    ROUND(COALESCE(AVG(cb.intensidad_horaria) FILTER (WHERE cb.es_vigente), AVG(cb.intensidad_horaria)), 2) AS intensidad_horaria_semanal,
    MIN(cb.fecha_inicio) FILTER (WHERE cb.es_vigente AND cb.fecha_inicio >= CURRENT_DATE) AS proxima_apertura,
    MODE() WITHIN GROUP (ORDER BY cb.tipo_certificacion) AS tipo_certificacion,
    MAX(cb.nombre_certificacion) AS nombre_certificacion,
    COALESCE(BOOL_OR(cb.tiene_descuento_publico) FILTER (WHERE cb.es_vigente), FALSE) AS tiene_descuento_publico,
    ROUND(COALESCE(MAX(cb.max_pct_publico) FILTER (WHERE cb.es_vigente), 0::numeric), 2) AS max_porcentaje_publico,
    COALESCE(bc.resumen_descuentos, 'Sin descuentos registrados') AS resumen_descuentos,
    COALESCE(bc.beneficios_json, '[]'::jsonb) AS beneficios_json,
    COALESCE(cm.total_modulos, 0) AS total_modulos,
    MAX(cb.url_brochure) AS url_brochure,
    MAX(cb.url_origen) AS url_origen
FROM curso c
JOIN institucion i ON i.id = c.institucion_id
JOIN cte_cohortes_base cb ON cb.curso_id = c.id
LEFT JOIN cte_categoria_principal cp ON cp.curso_id = c.id
LEFT JOIN cte_modulos cm ON cm.curso_id = c.id
LEFT JOIN cte_beneficios_curso bc ON bc.curso_id = c.id
GROUP BY
    c.id,
    i.id,
    i.nombre,
    i.slug,
    c.nombre_limpio,
    c.slug_normalizado,
    c.estado_publicacion,
    cp.categoria_nombre,
    cm.total_modulos,
    bc.resumen_descuentos,
    bc.beneficios_json;
