-- =============================================================================
-- Vista 2A: vw_bi_detalle_curso (Dashboard 2 - Ficha de Curso / Cohortes y Beneficios)
-- Grano: 1 fila plana por Cohorte, empaquetando horarios y descuentos sin multiplicar filas.
-- =============================================================================

CREATE OR REPLACE VIEW vw_bi_detalle_curso AS
WITH cte_categoria_principal AS (
    SELECT DISTINCT ON (cc.curso_id)
        cc.curso_id,
        cat.nombre AS categoria_nombre
    FROM curso_categoria cc
    JOIN categoria cat ON cat.id_categoria = cc.id_categoria
    ORDER BY cc.curso_id, (cat.id_categoria_padre IS NULL) ASC, cat.id_categoria ASC
),
cte_horarios AS (
    SELECT
        dh.cohorte_id,
        STRING_AGG(
            dh.dia_semana ||
            CASE
                WHEN dh.hora_inicio IS NOT NULL AND dh.hora_fin IS NOT NULL
                THEN ' (' || TO_CHAR(dh.hora_inicio, 'HH24:MI') || '-' || TO_CHAR(dh.hora_fin, 'HH24:MI') || ')'
                ELSE ''
            END,
            ', '
            ORDER BY dh.id
        ) AS horario_resumen
    FROM detalle_horario dh
    GROUP BY dh.cohorte_id
),
cte_descuentos AS (
    SELECT
        d.cohorte_id,
        MIN(d.precio_con_descuento) FILTER (WHERE d.es_publico_general = TRUE) AS precio_publico_desc,
        MAX(d.porcentaje) FILTER (WHERE d.es_publico_general = TRUE) AS porcentaje_publico,
        COUNT(d.id)::int AS cantidad_descuentos,
        JSONB_AGG(
            JSONB_BUILD_OBJECT(
                'id', d.id,
                'nombre_beneficio', d.nombre_beneficio,
                'porcentaje', d.porcentaje,
                'precio_con_descuento', d.precio_con_descuento,
                'es_publico_general', d.es_publico_general
            )
            ORDER BY d.es_publico_general DESC, d.porcentaje DESC
        ) AS descuentos_json
    FROM descuento d
    GROUP BY d.cohorte_id
)
SELECT
    coh.id AS cohorte_id,
    c.id AS curso_id,
    c.nombre_limpio AS curso_nombre,
    c.slug_normalizado,
    c.estado_publicacion,
    i.id AS institucion_id,
    i.nombre AS institucion_nombre,
    i.slug AS institucion_slug,
    COALESCE(cp.categoria_nombre, 'Sin categoría') AS categoria_nombre,
    m.nombre AS modalidad_nombre,
    coh.estado_cohorte,
    (coh.estado_cohorte IN ('ABIERTA', 'PROXIMA', 'POR_ANUNCIAR')) AS es_vigente,
    coh.fecha_inicio,
    coh.fecha_fin,
    coh.duracion_horas,
    coh.duracion_semanas,
    coh.precio_regular,
    COALESCE(cd.precio_publico_desc, coh.precio_regular) AS precio_publico_efectivo,
    COALESCE(cd.porcentaje_publico, 0::numeric) AS porcentaje_publico,
    CASE
        WHEN coh.duracion_horas > 0 AND coh.precio_regular IS NOT NULL
        THEN ROUND(coh.precio_regular / coh.duracion_horas::numeric, 2)
        ELSE NULL
    END AS costo_hora_regular,
    CASE
        WHEN coh.duracion_horas > 0 AND COALESCE(cd.precio_publico_desc, coh.precio_regular) IS NOT NULL
        THEN ROUND(COALESCE(cd.precio_publico_desc, coh.precio_regular) / coh.duracion_horas::numeric, 2)
        ELSE NULL
    END AS costo_hora_efectivo,
    coh.moneda,
    coh.tipo_certificacion,
    coh.nombre_certificacion,
    coh.requisitos_certificacion,
    coh.url_origen,
    coh.url_brochure,
    COALESCE(ch.horario_resumen, 'Por definir') AS horario_resumen,
    COALESCE(cd.cantidad_descuentos, 0) AS cantidad_descuentos,
    COALESCE(cd.descuentos_json, '[]'::jsonb) AS descuentos_json
FROM cohorte coh
JOIN curso c ON c.id = coh.curso_id
JOIN institucion i ON i.id = c.institucion_id
JOIN modalidad m ON m.id = coh.modalidad_id
LEFT JOIN cte_categoria_principal cp ON cp.curso_id = c.id
LEFT JOIN cte_horarios ch ON ch.cohorte_id = coh.id
LEFT JOIN cte_descuentos cd ON cd.cohorte_id = coh.id;
