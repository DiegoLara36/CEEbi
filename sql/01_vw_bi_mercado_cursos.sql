-- =============================================================================
-- Vista 1: vw_bi_mercado_cursos (Dashboard 1 - Panorama del Mercado)
-- Grano: 1 fila por Curso con al menos una cohorte vigente (ABIERTA, PROXIMA, POR_ANUNCIAR).
-- Garantiza CERO duplicación de filas por Descuento o Categoría.
-- =============================================================================

CREATE OR REPLACE VIEW vw_bi_mercado_cursos AS
WITH cte_descuento_cohorte AS (
    SELECT
        d.cohorte_id,
        MAX(d.porcentaje) FILTER (WHERE d.es_publico_general = TRUE) AS max_pct_publico,
        MIN(d.precio_con_descuento) FILTER (WHERE d.es_publico_general = TRUE) AS min_precio_publico,
        BOOL_OR(d.porcentaje > 0) AS tiene_algun_descuento,
        BOOL_OR(d.es_publico_general = TRUE AND d.porcentaje > 0) AS tiene_descuento_publico
    FROM descuento d
    GROUP BY d.cohorte_id
),
cte_categoria_principal AS (
    SELECT DISTINCT ON (cc.curso_id)
        cc.curso_id,
        cat.nombre AS categoria_nombre,
        COALESCE(padre.nombre, cat.nombre) AS categoria_raiz
    FROM curso_categoria cc
    JOIN categoria cat ON cat.id_categoria = cc.id_categoria
    LEFT JOIN categoria padre ON padre.id_categoria = cat.id_categoria_padre
    ORDER BY cc.curso_id, (cat.id_categoria_padre IS NULL) ASC, cat.id_categoria ASC
),
cte_cohortes_vigentes AS (
    SELECT
        coh.id AS cohorte_id,
        coh.curso_id,
        m.nombre AS modalidad_nombre,
        coh.estado_cohorte,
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
        COALESCE(dc.tiene_descuento_publico, FALSE) AS tiene_descuento_publico,
        COALESCE(dc.tiene_algun_descuento, FALSE) AS tiene_algun_descuento,
        COALESCE(dc.max_pct_publico, 0::numeric) AS max_pct_publico,
        (
            coh.fecha_inicio IS NOT NULL
            AND coh.fecha_inicio BETWEEN CURRENT_DATE AND (CURRENT_DATE + INTERVAL '30 days')::date
        ) AS inicia_en_30_dias
    FROM cohorte coh
    JOIN modalidad m ON m.id = coh.modalidad_id
    LEFT JOIN cte_descuento_cohorte dc ON dc.cohorte_id = coh.id
    WHERE coh.estado_cohorte IN ('ABIERTA', 'PROXIMA', 'POR_ANUNCIAR')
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
    COALESCE(cp.categoria_raiz, 'Sin categoría') AS categoria_raiz,
    MODE() WITHIN GROUP (ORDER BY cv.modalidad_nombre) AS modalidad_principal,
    STRING_AGG(DISTINCT cv.modalidad_nombre, ', ' ORDER BY cv.modalidad_nombre) AS modalidades_disponibles,
    COUNT(cv.cohorte_id)::int AS cohortes_vigentes,
    COUNT(cv.cohorte_id) FILTER (WHERE cv.inicia_en_30_dias)::int AS cohortes_proximas_30d,
    MIN(cv.fecha_inicio) FILTER (WHERE cv.fecha_inicio >= CURRENT_DATE) AS proxima_apertura,
    ROUND(AVG(cv.precio_regular), 2) AS precio_regular_promedio,
    ROUND(AVG(cv.precio_efectivo), 2) AS precio_publico_efectivo,
    ROUND(AVG(cv.duracion_horas::numeric), 1) AS duracion_horas,
    ROUND(AVG(cv.duracion_semanas::numeric), 1) AS duracion_semanas,
    ROUND(AVG(cv.costo_hora_regular), 2) AS costo_por_hora_regular,
    ROUND(AVG(cv.costo_hora_efectivo), 2) AS costo_por_hora_efectivo,
    BOOL_OR(cv.tiene_descuento_publico) AS tiene_descuento_publico,
    BOOL_OR(cv.tiene_algun_descuento) AS tiene_algun_descuento,
    ROUND(MAX(cv.max_pct_publico), 2) AS max_porcentaje_publico
FROM curso c
JOIN institucion i ON i.id = c.institucion_id
JOIN cte_cohortes_vigentes cv ON cv.curso_id = c.id
LEFT JOIN cte_categoria_principal cp ON cp.curso_id = c.id
WHERE i.activa = TRUE
GROUP BY
    c.id,
    i.id,
    i.nombre,
    i.slug,
    c.nombre_limpio,
    c.slug_normalizado,
    c.estado_publicacion,
    cp.categoria_nombre,
    cp.categoria_raiz;
