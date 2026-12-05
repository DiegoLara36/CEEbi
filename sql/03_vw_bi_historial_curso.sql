-- =============================================================================
-- Vista 2B: vw_bi_historial_curso (Dashboard 2 y 3 - Evolución Histórica por Captura)
-- Grano: 1 fila por ObservacionCohorte vinculada a su Cohorte, Curso e Institución.
-- =============================================================================

CREATE OR REPLACE VIEW vw_bi_historial_curso AS
SELECT
    obs.id AS observacion_id,
    obs.ejecucion_id,
    ej.tipo_ejecucion,
    ej.estado AS estado_ejecucion,
    obs.fecha_captura,
    DATE(obs.fecha_captura AT TIME ZONE 'America/Lima') AS fecha_captura_dia,
    coh.id AS cohorte_id,
    c.id AS curso_id,
    c.nombre_limpio AS curso_nombre,
    i.id AS institucion_id,
    i.nombre AS institucion_nombre,
    i.slug AS institucion_slug,
    m.nombre AS modalidad_nombre,
    coh.fecha_inicio AS fecha_inicio_cohorte,
    coh.duracion_horas,
    obs.precio_regular_obs,
    obs.precio_publico_desc_obs,
    COALESCE(obs.precio_publico_desc_obs, obs.precio_regular_obs) AS precio_efectivo_obs,
    obs.costo_hora_obs,
    obs.estado_observado
FROM observacion_cohorte obs
JOIN ejecucion_scraping ej ON ej.id = obs.ejecucion_id
JOIN cohorte coh ON coh.id = obs.cohorte_id
JOIN curso c ON c.id = coh.curso_id
JOIN institucion i ON i.id = c.institucion_id
JOIN modalidad m ON m.id = coh.modalidad_id;
