/**
 * Controlador interactivo de los 3 Dashboards CEE con Apache ECharts v5.
 * Paleta institucional:
 *   - Acento / Carga CEE: #7d1e23
 *   - Serie PUCP:         #a33ef2
 *   - Serie Cibertec:     #68e1bb
 *   - Serie UPC:          #D50000
 */
(function () {
    'use strict';

    const COLOR_CEE = '#7d1e23';
    const COLOR_TEXT = '#111111';
    const COLORS_INST = {
        pucp: '#a33ef2',
        cibertec: '#68e1bb',
        upc: '#D50000',
    };

    const LOADING_OPTS = {
        text: 'Cargando métricas...',
        color: COLOR_CEE,
        textColor: COLOR_CEE,
        maskColor: 'rgba(255, 255, 255, 0.82)',
        zlevel: 0,
    };

    const charts = {};
    const loadedTabs = {
        'panel-mercado': false,
        'panel-ficha': false,
        'panel-benchmarking': false,
    };

    function getChart(domId) {
        if (!charts[domId]) {
            const el = document.getElementById(domId);
            if (!el) return null;
            charts[domId] = echarts.init(el);
        }
        return charts[domId];
    }

    function resizeAllCharts() {
        Object.values(charts).forEach((ch) => {
            if (ch) ch.resize();
        });
    }

    window.addEventListener('resize', resizeAllCharts);

    function setGlobalLoading(active) {
        const loader = document.getElementById('global-loader');
        if (loader) {
            loader.classList.toggle('visible', Boolean(active));
        }
    }

    function fmtSoles(val) {
        if (val === null || val === undefined || Number.isNaN(Number(val))) return '—';
        return 'S/ ' + Number(val).toLocaleString('es-PE', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
    }

    function fmtNum(val, dec = 1) {
        if (val === null || val === undefined || Number.isNaN(Number(val))) return '—';
        return Number(val).toLocaleString('es-PE', { minimumFractionDigits: dec, maximumFractionDigits: dec });
    }

    function fmtDeltaHtml(val) {
        if (val === null || val === undefined || Number.isNaN(Number(val))) {
            return '<span class="badge badge-neutral">N/A</span>';
        }
        const n = Number(val);
        const sign = n > 0 ? '+' : '';
        const cls = n > 0 ? 'delta-pos' : (n < 0 ? 'delta-neg' : '');
        return `<span class="${cls}">${sign}${n.toFixed(1)}%</span>`;
    }

    function escHtml(str) {
        if (str === null || str === undefined) return '';
        return String(str)
            .replace(/&/g, '&amp;')
            .replace(/</g, '&lt;')
            .replace(/>/g, '&gt;')
            .replace(/"/g, '&quot;');
    }

    // =========================================================================
    // NAVEGACIÓN DE PESTAÑAS SPA SIN RECARGAR PÁGINA
    // =========================================================================
    function activarTab(tabId) {
        document.querySelectorAll('.cee-tab-btn').forEach((btn) => {
            btn.classList.toggle('active', btn.dataset.tab === tabId);
        });
        document.querySelectorAll('.dashboard-panel').forEach((panel) => {
            panel.classList.toggle('active', panel.id === tabId);
        });

        setTimeout(resizeAllCharts, 40);

        if (!loadedTabs[tabId]) {
            if (tabId === 'panel-mercado') cargarMercado();
            if (tabId === 'panel-ficha') cargarFicha();
            if (tabId === 'panel-benchmarking') cargarBenchmarking();
        }
    }

    document.querySelectorAll('.cee-tab-btn').forEach((btn) => {
        btn.addEventListener('click', () => activarTab(btn.dataset.tab));
    });

    // =========================================================================
    // DASHBOARD 1: PANORAMA DEL MERCADO
    // =========================================================================
    async function cargarMercado() {
        const inst = document.getElementById('f-merc-inst').value;
        const cat = document.getElementById('f-merc-cat').value;
        const mod = document.getElementById('f-merc-mod').value;
        const tipoPrecio = document.getElementById('f-merc-precio').value;

        const chCat = getChart('chart-merc-categorias');
        const chMod = getChart('chart-merc-modalidades');
        const chScat = getChart('chart-merc-scatter');
        [chCat, chMod, chScat].forEach((c) => c && c.showLoading('default', LOADING_OPTS));
        setGlobalLoading(true);

        const qs = new URLSearchParams({
            institucion: inst,
            categoria: cat,
            modalidad: mod,
            tipo_precio: tipoPrecio,
        });

        try {
            const resp = await fetch(`/api/mercado/?${qs.toString()}`);
            const data = await resp.json();
            loadedTabs['panel-mercado'] = true;

            const k = data.kpis;
            document.getElementById('kpi-m-total').textContent = k.total_cursos;
            document.getElementById('kpi-m-pucp').textContent = k.cursos_pucp;
            document.getElementById('kpi-m-cib').textContent = k.cursos_cibertec;
            const elUpc = document.getElementById('kpi-m-upc');
            if (elUpc) elUpc.textContent = k.cursos_upc ?? 0;
            document.getElementById('lbl-m-precio').textContent =
                k.modo_precio === 'regular' ? 'Precio Promedio (Regular)' : 'Precio Promedio (Efectivo)';
            document.getElementById('kpi-m-precio').textContent = fmtSoles(k.precio_promedio);
            document.getElementById('kpi-m-precio-pucp').textContent = fmtSoles(k.precio_promedio_pucp);
            document.getElementById('kpi-m-precio-cib').textContent = fmtSoles(k.precio_promedio_cibertec);
            const elPrecioUpc = document.getElementById('kpi-m-precio-upc');
            if (elPrecioUpc) elPrecioUpc.textContent = fmtSoles(k.precio_promedio_upc);
            document.getElementById('kpi-m-costoh').textContent = fmtSoles(k.costo_hora_promedio);
            document.getElementById('kpi-m-costoh-pucp').textContent = fmtSoles(k.costo_hora_pucp);
            document.getElementById('kpi-m-costoh-cib').textContent = fmtSoles(k.costo_hora_cibertec);
            const elCostoUpc = document.getElementById('kpi-m-costoh-upc');
            if (elCostoUpc) elCostoUpc.textContent = fmtSoles(k.costo_hora_upc);
            document.getElementById('kpi-m-pctdesc').textContent = `${fmtNum(k.porcentaje_con_descuento, 1)}%`;
            document.getElementById('kpi-m-prox30').textContent = k.cohortes_proximas_30d;

            renderMercadoCategorias(chCat, data.por_categoria);
            renderMercadoModalidades(chMod, data.por_modalidad);
            renderMercadoScatter(chScat, data.scatter, k.modo_precio);
        } finally {
            [chCat, chMod, chScat].forEach((c) => c && c.hideLoading());
            setGlobalLoading(false);
        }
    }

    function renderMercadoCategorias(chart, items) {
        if (!chart) return;
        const cats = items.map((d) => d.categoria);
        chart.setOption(
            {
                tooltip: {
                    trigger: 'axis',
                    axisPointer: { type: 'shadow' },
                    formatter: (params) => {
                        const idx = params[0]?.dataIndex ?? 0;
                        const row = items[idx];
                        let html = `<strong>${escHtml(row?.categoria || '')}</strong><br/>`;
                        params.forEach((p) => {
                            html += `${p.marker} ${escHtml(p.seriesName)}: <strong>${p.value}</strong> cursos<br/>`;
                        });
                        html += `Precio promedio cat.: <strong>${fmtSoles(row?.precio_promedio)}</strong>`;
                        return html;
                    },
                },
                legend: { top: 0, textStyle: { color: COLOR_TEXT } },
                grid: { left: 16, right: 24, top: 38, bottom: 20, containLabel: true },
                xAxis: { type: 'value', minInterval: 1 },
                yAxis: {
                    type: 'category',
                    data: cats.slice().reverse(),
                    axisLabel: { width: 155, overflow: 'truncate', color: COLOR_TEXT },
                },
                series: [
                    {
                        name: 'PUCP',
                        type: 'bar',
                        stack: 'total',
                        itemStyle: { color: COLORS_INST.pucp },
                        data: items.map((d) => d.pucp).reverse(),
                    },
                    {
                        name: 'Cibertec',
                        type: 'bar',
                        stack: 'total',
                        itemStyle: { color: COLORS_INST.cibertec },
                        data: items.map((d) => d.cibertec).reverse(),
                    },
                    {
                        name: 'UPC',
                        type: 'bar',
                        stack: 'total',
                        itemStyle: { color: COLORS_INST.upc },
                        data: items.map((d) => d.upc || 0).reverse(),
                    },
                ],
            },
            true
        );
    }

    function renderMercadoModalidades(chart, items) {
        if (!chart) return;
        chart.setOption(
            {
                tooltip: { trigger: 'axis', axisPointer: { type: 'shadow' } },
                legend: { top: 0, textStyle: { color: COLOR_TEXT } },
                grid: { left: 24, right: 24, top: 42, bottom: 28, containLabel: true },
                xAxis: {
                    type: 'category',
                    data: items.map((d) => d.modalidad),
                    axisLabel: { color: COLOR_TEXT, fontWeight: 600 },
                },
                yAxis: { type: 'value', minInterval: 1, name: 'Cursos' },
                series: [
                    {
                        name: 'PUCP',
                        type: 'bar',
                        barMaxWidth: 44,
                        itemStyle: { color: COLORS_INST.pucp, borderRadius: [4, 4, 0, 0] },
                        data: items.map((d) => d.pucp),
                    },
                    {
                        name: 'Cibertec',
                        type: 'bar',
                        barMaxWidth: 44,
                        itemStyle: { color: COLORS_INST.cibertec, borderRadius: [4, 4, 0, 0] },
                        data: items.map((d) => d.cibertec),
                    },
                    {
                        name: 'UPC',
                        type: 'bar',
                        barMaxWidth: 44,
                        itemStyle: { color: COLORS_INST.upc, borderRadius: [4, 4, 0, 0] },
                        data: items.map((d) => d.upc || 0),
                    },
                ],
            },
            true
        );
    }

    function renderMercadoScatter(chart, puntos, modoPrecio) {
        if (!chart) return;
        const seriePucp = puntos
            .filter((p) => p.institucion_slug === 'pucp')
            .map((p) => ({
                value: [p.duracion_horas, p.monto, p.costo_por_hora],
                meta: p,
            }));
        const serieCib = puntos
            .filter((p) => p.institucion_slug === 'cibertec')
            .map((p) => ({
                value: [p.duracion_horas, p.monto, p.costo_por_hora],
                meta: p,
            }));
        const serieUpc = puntos
            .filter((p) => p.institucion_slug === 'upc')
            .map((p) => ({
                value: [p.duracion_horas, p.monto, p.costo_por_hora],
                meta: p,
            }));

        const calcSize = (val) => {
            const ch = Number(val[2] || 15);
            return Math.max(12, Math.min(48, Math.sqrt(ch) * 4.6));
        };

        chart.off('click');
        chart.on('click', (params) => {
            const meta = params?.data?.meta;
            if (meta && meta.curso_id) {
                const sel = document.getElementById('f-ficha-curso');
                const selInst = document.getElementById('f-ficha-inst');
                if (selInst) {
                    selInst.value = 'all';
                    filtrarSelectorFicha();
                }
                if (sel) {
                    sel.value = String(meta.curso_id);
                    loadedTabs['panel-ficha'] = false;
                    activarTab('panel-ficha');
                }
            }
        });

        chart.setOption(
            {
                tooltip: {
                    trigger: 'item',
                    formatter: (params) => {
                        const m = params.data.meta;
                        return (
                            `<div style="max-width:310px;white-space:normal;">` +
                            `<strong>${escHtml(m.curso_nombre)}</strong><br/>` +
                            `<span style="color:#6b7280;">${escHtml(m.institucion_nombre)} · ${escHtml(m.categoria_nombre)}</span><hr style="border:none;border-top:1px solid #e5e7eb;margin:5px 0;"/>` +
                            `Duración: <strong>${fmtNum(m.duracion_horas, 1)} h</strong><br/>` +
                            `Monto (${modoPrecio === 'regular' ? 'Regular' : 'Público efectivo'}): <strong>${fmtSoles(m.monto)}</strong><br/>` +
                            `Costo por hora: <strong>${fmtSoles(m.costo_por_hora)}/h</strong><br/>` +
                            `Dscto. público máx.: <strong>${fmtNum(m.max_porcentaje_publico, 0)}%</strong> · Cohortes vigentes: <strong>${m.cohortes_vigentes}</strong><br/>` +
                            `<em style="color:${COLOR_CEE};font-size:11px;">Clic para inspeccionar Ficha del Curso</em>` +
                            `</div>`
                        );
                    },
                },
                legend: { top: 0, textStyle: { color: COLOR_TEXT } },
                grid: { left: 56, right: 36, top: 44, bottom: 64 },
                dataZoom: [
                    { type: 'inside', xAxisIndex: 0 },
                    { type: 'slider', xAxisIndex: 0, height: 20, bottom: 12, borderColor: '#e5e7eb' },
                ],
                xAxis: {
                    type: 'value',
                    name: 'Duración Académica (Horas)',
                    nameLocation: 'middle',
                    nameGap: 30,
                    splitLine: { lineStyle: { type: 'dashed' } },
                },
                yAxis: {
                    type: 'value',
                    name: modoPrecio === 'regular' ? 'Precio Regular (S/)' : 'Precio Público Efectivo (S/)',
                    splitLine: { lineStyle: { type: 'dashed' } },
                },
                series: [
                    {
                        name: 'PUCP',
                        type: 'scatter',
                        symbolSize: calcSize,
                        itemStyle: { color: COLORS_INST.pucp, opacity: 0.84, borderColor: '#ffffff', borderWidth: 1.5 },
                        data: seriePucp,
                    },
                    {
                        name: 'Cibertec',
                        type: 'scatter',
                        symbolSize: calcSize,
                        itemStyle: { color: COLORS_INST.cibertec, opacity: 0.86, borderColor: '#111111', borderWidth: 1 },
                        data: serieCib,
                    },
                    {
                        name: 'UPC',
                        type: 'scatter',
                        symbolSize: calcSize,
                        itemStyle: { color: COLORS_INST.upc, opacity: 0.84, borderColor: '#ffffff', borderWidth: 1.5 },
                        data: serieUpc,
                    },
                ],
            },
            true
        );
    }

    ['f-merc-inst', 'f-merc-cat', 'f-merc-mod', 'f-merc-precio'].forEach((id) => {
        const el = document.getElementById(id);
        if (el) el.addEventListener('change', cargarMercado);
    });
    const btnResetMerc = document.getElementById('btn-reset-mercado');
    if (btnResetMerc) {
        btnResetMerc.addEventListener('click', () => {
            document.getElementById('f-merc-inst').value = '';
            document.getElementById('f-merc-cat').value = 'all';
            document.getElementById('f-merc-mod').value = 'all';
            document.getElementById('f-merc-precio').value = 'efectivo';
            cargarMercado();
        });
    }

    // =========================================================================
    // DASHBOARD 2: FICHA DE CURSO
    // =========================================================================
    function filtrarSelectorFicha() {
        const inst = document.getElementById('f-ficha-inst').value;
        const sel = document.getElementById('f-ficha-curso');
        let firstVisible = null;
        Array.from(sel.options).forEach((opt) => {
            const visible = inst === 'all' || opt.dataset.inst === inst;
            opt.hidden = !visible;
            if (visible && !firstVisible) firstVisible = opt;
        });
        const actual = sel.options[sel.selectedIndex];
        if (actual && actual.hidden && firstVisible) {
            sel.value = firstVisible.value;
        }
    }

    async function cargarFicha() {
        const sel = document.getElementById('f-ficha-curso');
        if (!sel || !sel.value) return;

        const chHist = getChart('chart-ficha-historial');
        const chGantt = getChart('chart-ficha-gantt');
        [chHist, chGantt].forEach((c) => c && c.showLoading('default', LOADING_OPTS));
        setGlobalLoading(true);

        try {
            const resp = await fetch(`/api/cursos/${sel.value}/ficha/`);
            const data = await resp.json();
            loadedTabs['panel-ficha'] = true;

            const k = data.kpis;
            const colorSerie = COLORS_INST[k.institucion_slug] || COLOR_CEE;

            document.getElementById('kpi-f-precio').textContent = fmtSoles(k.precio_efectivo_promedio);
            document.getElementById('kpi-f-precioreg').textContent = fmtSoles(k.precio_regular_promedio);
            document.getElementById('kpi-f-duracion').textContent =
                k.duracion_horas ? `${fmtNum(k.duracion_horas, 0)} horas` : '—';
            document.getElementById('kpi-f-semanas').textContent =
                k.duracion_semanas ? `${fmtNum(k.duracion_semanas, 0)} semanas` : 'No especifica';
            document.getElementById('kpi-f-costoh').textContent =
                k.costo_hora_efectivo ? `${fmtSoles(k.costo_hora_efectivo)}/h` : '—';
            const elInstCat = document.getElementById('kpi-f-instcat');
            if (k.institucion_slug === 'upc') {
                elInstCat.innerHTML = `<i class="cee-dot cee-dot-upc"></i><span style="color:#D50000;font-weight:700;">${escHtml(k.institucion_nombre)}</span> · ${escHtml(k.categoria_nombre)}`;
            } else {
                elInstCat.textContent = `${k.institucion_nombre} · ${k.categoria_nombre}`;
            }
            document.getElementById('kpi-f-cohortes').textContent = `${k.cohortes_activas} activas (${k.total_cohortes} total)`;
            document.getElementById('kpi-f-estado').textContent = k.estado_publicacion;
            document.getElementById('kpi-f-apertura').textContent = k.proxima_apertura || 'Por anunciar';

            const btnBrochure = document.getElementById('btn-ficha-brochure');
            const btnWeb = document.getElementById('btn-ficha-web');
            if (k.url_brochure) {
                btnBrochure.href = k.url_brochure;
                btnBrochure.style.display = 'inline-flex';
                document.getElementById('kpi-f-brochure-txt').textContent = 'Brochure oficial disponible';
            } else {
                btnBrochure.style.display = 'none';
                document.getElementById('kpi-f-brochure-txt').textContent = 'Brochure web no publicado';
            }
            if (k.url_origen) {
                btnWeb.href = k.url_origen;
                btnWeb.style.display = 'inline-flex';
            } else {
                btnWeb.style.display = 'none';
            }

            renderFichaHistorial(chHist, data.historial, colorSerie, k.institucion_nombre);
            renderFichaGantt(chGantt, data.cohortes, colorSerie);
            renderTablasFicha(data.cohortes, data.descuentos_especiales, data.contenidos);
        } finally {
            [chHist, chGantt].forEach((c) => c && c.hideLoading());
            setGlobalLoading(false);
        }
    }

    function renderFichaHistorial(chart, historial, colorSerie, instNombre) {
        if (!chart) return;
        const puntos = historial.map((h) => ({
            ts: h.fecha_captura.slice(0, 16).replace('T', ' '),
            val: h.costo_hora_obs,
            meta: h,
        }));

        chart.setOption(
            {
                tooltip: {
                    trigger: 'axis',
                    formatter: (params) => {
                        const p = params[0];
                        if (!p) return '';
                        const m = p.data.meta;
                        return (
                            `<strong>Captura: ${escHtml(p.name)}</strong><br/>` +
                            `Cohorte #${m.cohorte_id} (${escHtml(m.fecha_inicio_cohorte || 'Por anunciar')})<br/>` +
                            `Costo/hora obs.: <strong>${fmtSoles(m.costo_hora_obs)}/h</strong><br/>` +
                            `Precio regular: ${fmtSoles(m.precio_regular_obs)} · Público: ${fmtSoles(m.precio_publico_desc_obs)}<br/>` +
                            `Estado observado: <strong>${escHtml(m.estado_observado)}</strong>`
                        );
                    },
                },
                grid: { left: 54, right: 24, top: 30, bottom: 62 },
                dataZoom: [
                    { type: 'inside' },
                    { type: 'slider', height: 18, bottom: 10 },
                ],
                xAxis: {
                    type: 'category',
                    data: puntos.map((p) => p.ts),
                    axisLabel: { rotate: 18, fontSize: 11 },
                },
                yAxis: {
                    type: 'value',
                    name: 'Costo/Hora (S/)',
                    scale: true,
                },
                series: [
                    {
                        name: `Costo/Hora (${instNombre})`,
                        type: 'line',
                        step: 'end',
                        symbolSize: 8,
                        lineStyle: { width: 3, color: colorSerie },
                        itemStyle: { color: colorSerie },
                        areaStyle: { color: colorSerie, opacity: 0.12 },
                        data: puntos.map((p) => ({ value: p.val, meta: p.meta })),
                    },
                ],
            },
            true
        );
    }

    function renderFichaGantt(chart, cohortes, colorSerie) {
        if (!chart) return;
        const conFechas = cohortes.filter((c) => c.fecha_inicio);
        if (conFechas.length === 0) {
            chart.setOption(
                {
                    title: {
                        text: 'Cohortes en estado "Por anunciar" (sin fechas definidas aún)',
                        left: 'center',
                        top: 'middle',
                        textStyle: { color: '#6b7280', fontSize: 13, fontWeight: 500 },
                    },
                    xAxis: { show: false },
                    yAxis: { show: false },
                    series: [],
                },
                true
            );
            return;
        }

        const categoriasY = conFechas.map(
            (c, i) => `Ed. ${i + 1} (${c.modalidad_nombre} · ${c.fecha_inicio})`
        );
        const datosGantt = conFechas.map((c, idx) => {
            const ini = new Date(c.fecha_inicio + 'T00:00:00').getTime();
            const finStr = c.fecha_fin || c.fecha_inicio;
            let fin = new Date(finStr + 'T00:00:00').getTime();
            if (fin <= ini) fin = ini + 7 * 24 * 3600 * 1000;
            return {
                name: categoriasY[idx],
                value: [idx, ini, fin, c.duracion_horas || 0],
                meta: c,
            };
        });

        chart.setOption(
            {
                title: { show: false },
                tooltip: {
                    formatter: (params) => {
                        const c = params.data.meta;
                        return (
                            `<strong>${escHtml(c.modalidad_nombre)} — ${escHtml(c.estado_cohorte)}</strong><br/>` +
                            `Inicio: <strong>${escHtml(c.fecha_inicio)}</strong> · Fin: <strong>${escHtml(c.fecha_fin || 'Estimado')}</strong><br/>` +
                            `Duración: ${c.duracion_horas || '—'} h (${c.duracion_semanas || '—'} sem.)<br/>` +
                            `Horario: ${escHtml(c.horario_resumen)}`
                        );
                    },
                },
                grid: { left: 16, right: 24, top: 24, bottom: 42, containLabel: true },
                xAxis: {
                    type: 'time',
                    axisLabel: { color: COLOR_TEXT },
                },
                yAxis: {
                    type: 'category',
                    data: categoriasY,
                    axisLabel: { color: COLOR_TEXT, width: 175, overflow: 'truncate' },
                },
                series: [
                    {
                        type: 'custom',
                        renderItem: function (params, api) {
                            const categoryIndex = api.value(0);
                            const start = api.coord([api.value(1), categoryIndex]);
                            const end = api.coord([api.value(2), categoryIndex]);
                            const height = Math.min(api.size([0, 1])[1] * 0.55, 28);
                            const width = Math.max(end[0] - start[0], 8);
                            return {
                                type: 'rect',
                                shape: {
                                    x: start[0],
                                    y: start[1] - height / 2,
                                    width: width,
                                    height: height,
                                    r: 4,
                                },
                                style: api.style({ fill: colorSerie, opacity: 0.9 }),
                            };
                        },
                        encode: { x: [1, 2], y: 0 },
                        data: datosGantt,
                    },
                ],
            },
            true
        );
    }

    function renderTablasFicha(cohortes, descuentos, contenidos) {
        const tbCoh = document.querySelector('#tbl-ficha-cohortes tbody');
        tbCoh.innerHTML = cohortes
            .map((c) => {
                const links = [];
                if (c.url_origen) links.push(`<a href="${escHtml(c.url_origen)}" target="_blank" rel="noopener" style="color:${COLOR_CEE};font-weight:600;">Web ↗</a>`);
                if (c.url_brochure) links.push(`<a href="${escHtml(c.url_brochure)}" target="_blank" rel="noopener" style="color:${COLOR_CEE};">PDF ↗</a>`);
                return `<tr>
                    <td><strong>${escHtml(c.modalidad_nombre)}</strong></td>
                    <td>${escHtml(c.fecha_inicio || 'Por anunciar')}</td>
                    <td>${escHtml(c.fecha_fin || '—')}</td>
                    <td>${c.duracion_horas || '—'} h / ${c.duracion_semanas || '—'} sem.</td>
                    <td>${escHtml(c.horario_resumen)}</td>
                    <td>${fmtSoles(c.precio_regular)}</td>
                    <td><strong>${fmtSoles(c.precio_publico_efectivo)}</strong></td>
                    <td>${c.costo_hora_efectivo ? fmtSoles(c.costo_hora_efectivo) + '/h' : '—'}</td>
                    <td><span class="badge badge-neutral">${escHtml(c.tipo_certificacion)}</span></td>
                    <td><span class="badge ${c.es_vigente ? 'badge-ok' : 'badge-neutral'}">${escHtml(c.estado_cohorte)}</span></td>
                    <td>${links.join(' · ') || '—'}</td>
                </tr>`;
            })
            .join('');

        const tbDesc = document.querySelector('#tbl-ficha-descuentos tbody');
        if (descuentos.length === 0) {
            tbDesc.innerHTML = '<tr><td colspan="5">No se registran descuentos especiales para este curso.</td></tr>';
        } else {
            tbDesc.innerHTML = descuentos
                .map(
                    (d) => `<tr>
                    <td>${escHtml(d.fecha_inicio)}</td>
                    <td><strong>${escHtml(d.nombre_beneficio)}</strong></td>
                    <td>${fmtNum(d.porcentaje, 1)}%</td>
                    <td>${fmtSoles(d.precio_con_descuento)}</td>
                    <td>${
                        d.es_publico_general
                            ? '<span class="badge badge-guinda">Sí (Público)</span>'
                            : '<span class="badge badge-neutral">Segmentado / Convenio</span>'
                    }</td>
                </tr>`
                )
                .join('');
        }

        const tbCont = document.querySelector('#tbl-ficha-contenidos tbody');
        if (contenidos.length === 0) {
            tbCont.innerHTML = '<tr><td colspan="3">Sílabo detallado disponible únicamente en brochure externo.</td></tr>';
        } else {
            tbCont.innerHTML = contenidos
                .map(
                    (m) => `<tr>
                    <td><strong>${m.orden}</strong></td>
                    <td><strong>${escHtml(m.titulo_modulo)}</strong></td>
                    <td style="white-space:pre-line;font-size:0.81rem;color:#374151;">${escHtml(m.descripcion || '—')}</td>
                </tr>`
                )
                .join('');
        }
    }

    const selFichaInst = document.getElementById('f-ficha-inst');
    const selFichaCurso = document.getElementById('f-ficha-curso');
    if (selFichaInst) {
        selFichaInst.addEventListener('change', () => {
            filtrarSelectorFicha();
            cargarFicha();
        });
    }
    if (selFichaCurso) {
        selFichaCurso.addEventListener('change', cargarFicha);
    }

    // =========================================================================
    // DASHBOARD 3: BENCHMARKING 1 VS. 1
    // =========================================================================
    async function cargarBenchmarking() {
        const idA = document.getElementById('f-bench-a').value;
        const idB = document.getElementById('f-bench-b').value;
        const tipoPrecio = document.getElementById('f-bench-precio').value;
        if (!idA || !idB) return;

        const chBarras = getChart('chart-bench-barras');
        const chHist = getChart('chart-bench-historial');
        [chBarras, chHist].forEach((c) => c && c.showLoading('default', LOADING_OPTS));
        setGlobalLoading(true);

        const qs = new URLSearchParams({
            curso_a: idA,
            curso_b: idB,
            tipo_precio: tipoPrecio,
        });

        try {
            const resp = await fetch(`/api/benchmarking/?${qs.toString()}`);
            const data = await resp.json();
            loadedTabs['panel-benchmarking'] = true;

            const a = data.curso_a;
            const b = data.curso_b;
            const ma = a.metricas_activas;
            const mb = b.metricas_activas;
            const br = data.brechas;

            document.getElementById('kpi-b-costoh').textContent = `${fmtSoles(ma.costo_por_hora)} vs ${fmtSoles(mb.costo_por_hora)}`;
            document.getElementById('kpi-b-delta-costoh').innerHTML = fmtDeltaHtml(br.costo_hora_delta_pct);

            document.getElementById('kpi-b-precio').textContent = `${fmtSoles(ma.precio_vigente)} vs ${fmtSoles(mb.precio_vigente)}`;
            document.getElementById('kpi-b-delta-precio').innerHTML = fmtDeltaHtml(br.precio_delta_pct);

            document.getElementById('kpi-b-horas').textContent = `${fmtNum(ma.duracion_horas, 0)}h vs ${fmtNum(mb.duracion_horas, 0)}h`;
            document.getElementById('kpi-b-delta-horas').innerHTML = fmtDeltaHtml(br.duracion_delta_pct);

            document.getElementById('kpi-b-intensidad').textContent = `${fmtNum(ma.intensidad_horaria, 1)} vs ${fmtNum(mb.intensidad_horaria, 1)} h/sem`;
            document.getElementById('kpi-b-delta-int').innerHTML = fmtDeltaHtml(br.intensidad_delta_pct);

            const colorA = COLORS_INST[a.institucion_slug] || COLORS_INST.pucp;
            let colorB = COLORS_INST[b.institucion_slug] || COLORS_INST.cibertec;
            if (colorA === colorB) {
                colorB = COLOR_CEE; // Diferenciar visualmente cuando se comparan 2 cursos de la misma institución
            }

            renderBenchmarkBarras(chBarras, a, b, colorA, colorB);
            renderBenchmarkHistorial(chHist, a, b, data.historial, colorA, colorB, data.modo_precio);
            renderBenchmarkMatriz(a, b);
        } finally {
            [chBarras, chHist].forEach((c) => c && c.hideLoading());
            setGlobalLoading(false);
        }
    }

    function renderBenchmarkBarras(chart, a, b, colorA, colorB) {
        if (!chart) return;
        const ma = a.metricas_activas;
        const mb = b.metricas_activas;
        const nombreA = `[${a.institucion_nombre}] ${a.curso_nombre}`;
        const nombreB = `[${b.institucion_nombre}] ${b.curso_nombre}`;

        chart.setOption(
            {
                tooltip: { trigger: 'axis', axisPointer: { type: 'shadow' } },
                legend: { top: 0, textStyle: { color: COLOR_TEXT } },
                grid: { left: 48, right: 48, top: 48, bottom: 32, containLabel: true },
                xAxis: {
                    type: 'category',
                    data: ['Costo/Hora (S/)', 'Duración (Horas)', 'Intensidad (h/sem)', 'Precio Vigente (÷10 S/)'],
                    axisLabel: { color: COLOR_TEXT, interval: 0, fontSize: 11 },
                },
                yAxis: { type: 'value' },
                series: [
                    {
                        name: nombreA.slice(0, 42),
                        type: 'bar',
                        barMaxWidth: 38,
                        itemStyle: { color: colorA, borderRadius: [4, 4, 0, 0] },
                        data: [
                            ma.costo_por_hora || 0,
                            ma.duracion_horas || 0,
                            ma.intensidad_horaria || 0,
                            ma.precio_vigente ? +(ma.precio_vigente / 10).toFixed(2) : 0,
                        ],
                    },
                    {
                        name: nombreB.slice(0, 42),
                        type: 'bar',
                        barMaxWidth: 38,
                        itemStyle: { color: colorB, borderRadius: [4, 4, 0, 0] },
                        data: [
                            mb.costo_por_hora || 0,
                            mb.duracion_horas || 0,
                            mb.intensidad_horaria || 0,
                            mb.precio_vigente ? +(mb.precio_vigente / 10).toFixed(2) : 0,
                        ],
                    },
                ],
            },
            true
        );
    }

    function renderBenchmarkHistorial(chart, a, b, historial, colorA, colorB, modoPrecio) {
        if (!chart) return;
        const campo = modoPrecio === 'regular' ? 'precio_regular_prom' : 'precio_efectivo_prom';
        const fechasSet = new Set();
        historial.curso_a.forEach((x) => fechasSet.add(x.momento_captura));
        historial.curso_b.forEach((x) => fechasSet.add(x.momento_captura));
        const ejeX = Array.from(fechasSet).sort();

        const mapA = Object.fromEntries(historial.curso_a.map((x) => [x.momento_captura, x[campo]]));
        const mapB = Object.fromEntries(historial.curso_b.map((x) => [x.momento_captura, x[campo]]));

        chart.setOption(
            {
                tooltip: { trigger: 'axis' },
                legend: { top: 0, textStyle: { color: COLOR_TEXT } },
                grid: { left: 54, right: 24, top: 44, bottom: 62 },
                dataZoom: [
                    { type: 'inside' },
                    { type: 'slider', height: 18, bottom: 10 },
                ],
                xAxis: {
                    type: 'category',
                    data: ejeX,
                    axisLabel: { rotate: 18, fontSize: 11 },
                },
                yAxis: {
                    type: 'value',
                    name: 'Precio Promedio (S/)',
                    scale: true,
                },
                series: [
                    {
                        name: `[${a.institucion_nombre}] ${a.curso_nombre}`.slice(0, 38),
                        type: 'line',
                        connectNulls: true,
                        symbolSize: 8,
                        lineStyle: { width: 3, color: colorA },
                        itemStyle: { color: colorA },
                        data: ejeX.map((f) => (mapA[f] !== undefined ? mapA[f] : null)),
                    },
                    {
                        name: `[${b.institucion_nombre}] ${b.curso_nombre}`.slice(0, 38),
                        type: 'line',
                        connectNulls: true,
                        symbolSize: 8,
                        lineStyle: { width: 3, color: colorB },
                        itemStyle: { color: colorB },
                        data: ejeX.map((f) => (mapB[f] !== undefined ? mapB[f] : null)),
                    },
                ],
            },
            true
        );
    }

    function renderBenchmarkMatriz(a, b) {
        document.getElementById('th-bench-a').innerHTML =
            `<span class="badge badge-${escHtml(a.institucion_slug)}">${escHtml(a.institucion_nombre)}</span> ${escHtml(a.curso_nombre)}`;
        document.getElementById('th-bench-b').innerHTML =
            `<span class="badge badge-${escHtml(b.institucion_slug)}">${escHtml(b.institucion_nombre)}</span> ${escHtml(b.curso_nombre)}`;

        const filas = [
            ['Categoría Temática', escHtml(a.categoria_nombre), escHtml(b.categoria_nombre)],
            ['Modalidades Vigentes', escHtml(a.modalidades_vigentes || '—'), escHtml(b.modalidades_vigentes || '—')],
            ['Cohortes Vigentes / Próxima Apertura', `${a.cohortes_vigentes} (${escHtml(a.proxima_apertura || 'Por anunciar')})`, `${b.cohortes_vigentes} (${escHtml(b.proxima_apertura || 'Por anunciar')})`],
            ['Precio Regular vs. Público Efectivo', `${fmtSoles(a.precio_regular_promedio)} → <strong>${fmtSoles(a.precio_efectivo_promedio)}</strong>`, `${fmtSoles(b.precio_regular_promedio)} → <strong>${fmtSoles(b.precio_efectivo_promedio)}</strong>`],
            ['Costo por Hora (Regular / Efectivo)', `${fmtSoles(a.costo_hora_regular)}/h → <strong>${fmtSoles(a.costo_hora_efectivo)}/h</strong>`, `${fmtSoles(b.costo_hora_regular)}/h → <strong>${fmtSoles(b.costo_hora_efectivo)}/h</strong>`],
            ['Duración e Intensidad Horaria', `${fmtNum(a.duracion_horas_total, 0)} h en ${fmtNum(a.duracion_semanas_total, 0)} sem. (${fmtNum(a.intensidad_horaria_semanal, 1)} h/sem)`, `${fmtNum(b.duracion_horas_total, 0)} h en ${fmtNum(b.duracion_semanas_total, 0)} sem. (${fmtNum(b.intensidad_horaria_semanal, 1)} h/sem)`],
            ['Tipo y Detalle de Certificación', `<span class="badge badge-ok">${escHtml(a.tipo_certificacion)}</span><br/><small>${escHtml(a.nombre_certificacion || '')}</small>`, `<span class="badge badge-ok">${escHtml(b.tipo_certificacion)}</span><br/><small>${escHtml(b.nombre_certificacion || '')}</small>`],
            ['Módulos del Sílabo Extraídos', `${a.total_modulos} módulos`, `${b.total_modulos} módulos`],
            ['Descuento Público General Máximo', a.tiene_descuento_publico ? `<span class="badge badge-guinda">${fmtNum(a.max_porcentaje_publico, 1)}% Dscto.</span>` : 'Sin descuento público', b.tiene_descuento_publico ? `<span class="badge badge-guinda">${fmtNum(b.max_porcentaje_publico, 1)}% Dscto.</span>` : 'Sin descuento público'],
            ['Matriz de Descuentos y Convenios', escHtml(a.resumen_descuentos), escHtml(b.resumen_descuentos)],
        ];

        document.querySelector('#tbl-bench-matriz tbody').innerHTML = filas
            .map(
                ([titulo, va, vb]) =>
                    `<tr><td><strong>${titulo}</strong></td><td>${va}</td><td>${vb}</td></tr>`
            )
            .join('');
    }

    ['f-bench-a', 'f-bench-b', 'f-bench-precio'].forEach((id) => {
        const el = document.getElementById(id);
        if (el) el.addEventListener('change', cargarBenchmarking);
    });
    const btnSwap = document.getElementById('btn-bench-swap');
    if (btnSwap) {
        btnSwap.addEventListener('click', () => {
            const selA = document.getElementById('f-bench-a');
            const selB = document.getElementById('f-bench-b');
            const tmp = selA.value;
            selA.value = selB.value;
            selB.value = tmp;
            cargarBenchmarking();
        });
    }

    // Carga inicial del Dashboard 1 al abrir la plataforma
    document.addEventListener('DOMContentLoaded', () => {
        cargarMercado();
    });
})();
