"""
Scraper institucional para UPC Educación Continua usando Playwright (Chromium headless) + BS4.
Reutiliza y adapta la arquitectura interactiva de CibertecScraper junto con la extracción y
verificación de enlaces de brochures (modal / descarga / nueva pestaña) desde los notebooks
PruebaExtraccionUPC.ipynb y PruebaExtraccionCibertec.ipynb.
"""
import asyncio
import concurrent.futures
import re
import traceback
from urllib.parse import urljoin, urlparse

import httpx
from bs4 import BeautifulSoup
from playwright.async_api import Download, async_playwright

from apps.scraping.engine.contracts import (
    CategoriaDTO,
    CohorteDTO,
    ContenidoDTO,
    CursoExtraidoDTO,
    IncidenciaDTO,
)
from apps.scraping.engine.normalizer import (
    calcular_fecha_fin_estimada,
    determinar_estado_cohorte,
    generar_hash_identidad,
    generar_slug_curso,
    limpiar_espacios,
    normalizar_certificacion,
    normalizar_modalidad,
    normalizar_nombre_curso,
    parsear_descuento_upc,
    parsear_duracion,
    parsear_fecha_es,
    parsear_horarios,
    parsear_precio,
)
from apps.scraping.institutions.base import BaseInstitutionScraper


class UpcScraper(BaseInstitutionScraper):
    slug = 'upc'
    nombre = 'UPC'
    url_base = 'https://educacioncontinua.upc.edu.pe/buscador/'
    dominio_base = 'https://educacioncontinua.upc.edu.pe'

    USER_AGENT = (
        'Mozilla/5.0 (Windows NT 10.0; Win64; x64) '
        'AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36'
    )

    DATOS_MODAL_BROCHURE = {
        '#nameFull': 'Juan',
        '#firstSurname': 'Perez',
        '#secondSurname': 'Gomez',
        '#phone': '987654321',
        '#mail': 'juan.perez.test@gmail.com',
    }
    DNI_MODAL_BROCHURE = '71234567'

    def extraer(
        self,
        limit: int | None = None,
    ) -> tuple[list[CursoExtraidoDTO], list[IncidenciaDTO]]:
        # Ejecutar corrutina Playwright en un hilo aislado para evitar conflictos con loops o Django ORM
        with concurrent.futures.ThreadPoolExecutor(max_workers=1) as executor:
            fut = executor.submit(asyncio.run, self._extraer_async(limit=limit))
            return fut.result()

    async def _extraer_async(
        self,
        limit: int | None = None,
    ) -> tuple[list[CursoExtraidoDTO], list[IncidenciaDTO]]:
        cursos: list[CursoExtraidoDTO] = []
        incidencias: list[IncidenciaDTO] = []

        async with async_playwright() as p:
            browser = await p.chromium.launch(headless=True)
            context = await browser.new_context(user_agent=self.USER_AGENT)
            page = await context.new_page()

            try:
                catalogo = await self._extraer_catalogo(page, limit=limit)
            except Exception as exc:
                incidencias.append(
                    IncidenciaDTO(
                        institucion_slug=self.slug,
                        url_afectada=self.url_base,
                        mensaje_error=f"Error al extraer catálogo UPC: {exc}",
                        traceback=traceback.format_exc(),
                    )
                )
                await browser.close()
                return [], incidencias

            total = len(catalogo)
            self.log(f"[UPC] {total} cursos detectados en el catálogo.")

            async with httpx.AsyncClient(
                headers={'User-Agent': self.USER_AGENT},
                follow_redirects=True,
                timeout=12.0,
            ) as http_client:
                for idx, item in enumerate(catalogo, start=1):
                    url_curso = item.get('url_curso')
                    titulo_cat = item.get('titulo') or 'Curso UPC'
                    self.log(f"[UPC {idx}/{total}] Extrayendo detalle y brochure: {titulo_cat}")

                    if not url_curso:
                        continue

                    try:
                        dto = await self._extraer_detalle_curso(page, http_client, item)
                        cursos.append(dto)
                    except Exception as exc:
                        self.log(f"  [!] Incidencia en {url_curso}: {exc}")
                        incidencias.append(
                            IncidenciaDTO(
                                institucion_slug=self.slug,
                                url_afectada=url_curso,
                                mensaje_error=str(exc),
                                traceback=traceback.format_exc(),
                            )
                        )

                    if idx < total:
                        await asyncio.sleep(0.4)

            await browser.close()

        return cursos, incidencias

    @staticmethod
    async def _aceptar_cookies_si_existe(page) -> None:
        try:
            btn_cookie = page.locator("button:has-text('Aceptar')").first
            if await btn_cookie.count() > 0 and await btn_cookie.is_visible():
                await btn_cookie.click(timeout=1500)
                await page.wait_for_timeout(150)
        except Exception:
            pass

    async def _extraer_catalogo(self, page, limit: int | None = None) -> list[dict]:
        await page.goto(self.url_base, wait_until='networkidle', timeout=45000)
        await page.wait_for_selector('#catalog-cursos article', timeout=20000)
        await self._aceptar_cookies_si_existe(page)

        total_paginas = 11
        try:
            indicador = page.locator("#catalog-cursos div:text-matches('/^\\d+\\s*\\/\\s*\\d+$/')")
            if await indicador.count() > 0:
                txt = (await indicador.first.inner_text()).strip()
                m = re.search(r'\d+\s*/\s*(\d+)', txt)
                if m:
                    total_paginas = int(m.group(1))
        except Exception:
            total_paginas = 11

        self.log(f"[UPC] Total de páginas detectadas: {total_paginas}")
        cursos_capturados: dict[str, dict] = {}

        for pag in range(1, total_paginas + 1):
            html = await page.content()
            soup = BeautifulSoup(html, 'html.parser')
            contenedor = soup.find('section', id='catalog-cursos')
            articulos = contenedor.find_all('article') if contenedor else []

            for art in articulos:
                h3 = art.find('h3')
                titulo = limpiar_espacios(h3.get_text(strip=True)) if h3 else ''
                if not titulo:
                    continue

                span_sm = art.find('span', string=re.compile(r'Saber\s+m[aá]s', re.I))
                if span_sm:
                    a_tag = span_sm.find_parent('a')
                    href = a_tag.get('href', '').strip() if a_tag else ''
                else:
                    a_tag = h3.find_parent('a')
                    href = a_tag.get('href', '').strip() if a_tag else ''

                if not href:
                    continue

                url_curso = (
                    href
                    if href.startswith('http')
                    else f"{self.dominio_base}/{href.lstrip('/')}"
                )
                if url_curso in cursos_capturados:
                    continue

                # En UPC el badge superior de tarjeta ('tipo') se usa como banner o pista de modalidad
                # (ej. 'CURSO', 'Virtual asíncrono'); la categoría real se toma del Breadcrumb en detalle.
                banner_tag = art.find('span', class_=lambda c: c and 'uppercase' in c and 'font-bold' in c)
                dscto_p = art.find('p', string=re.compile(r'Dscto', re.I))
                inicio_p = art.find('p', string=re.compile(r'Inicio', re.I))
                duracion_span = art.find(
                    'span',
                    string=re.compile(r'semanas?|hrs?\.?|horas?|mes(?:es)?|d[ií]as?', re.I),
                )

                precio_ant_tag = art.find('span', class_='line-through')
                precio_regular_txt = precio_ant_tag.get_text(strip=True) if precio_ant_tag else None

                precio_actual_txt = None
                for tag_precio in art.find_all(['p', 'span']):
                    clases = tag_precio.get('class') or []
                    if 'line-through' in clases:
                        continue
                    txt_p = tag_precio.get_text(strip=True)
                    if re.search(r'S/\s*\d+', txt_p) and 'antes' not in txt_p.lower():
                        precio_actual_txt = txt_p
                        break

                if not precio_regular_txt and precio_actual_txt:
                    precio_regular_txt = precio_actual_txt

                cursos_capturados[url_curso] = {
                    'titulo': titulo,
                    'banner_tipo': limpiar_espacios(banner_tag.get_text(strip=True)) if banner_tag else None,
                    'descuento': limpiar_espacios(dscto_p.get_text(strip=True)) if dscto_p else None,
                    'inicio': limpiar_espacios(inicio_p.get_text(strip=True)) if inicio_p else None,
                    'duracion': limpiar_espacios(duracion_span.get_text(strip=True)) if duracion_span else None,
                    'precio_actual': precio_actual_txt,
                    'precio_regular': precio_regular_txt,
                    'url_curso': url_curso,
                }

                if limit and len(cursos_capturados) >= limit:
                    return list(cursos_capturados.values())[:limit]

            if pag < total_paginas:
                btn_sig = page.locator('button[aria-label="Ver cursos posteriores"]')
                if await btn_sig.count() == 0:
                    break
                primer_previo = (
                    articulos[0].find('h3').get_text(strip=True)
                    if articulos and articulos[0].find('h3')
                    else ''
                )
                await btn_sig.click()
                try:
                    await page.wait_for_function(
                        """(prev) => {
                            const cur = document.querySelector('#catalog-cursos article h3');
                            return cur && cur.innerText.trim() !== prev;
                        }""",
                        arg=primer_previo,
                        timeout=5000,
                    )
                except Exception:
                    await page.wait_for_timeout(1000)

        return list(cursos_capturados.values())

    async def _extraer_detalle_curso(
        self,
        page,
        http_client: httpx.AsyncClient,
        item_catalogo: dict,
    ) -> CursoExtraidoDTO:
        url_curso = item_catalogo['url_curso']
        await page.goto(url_curso, wait_until='networkidle', timeout=35000)
        try:
            await page.wait_for_selector("nav[aria-label='Breadcrumb']", timeout=10000)
            await page.wait_for_selector('li.shadow-base-shadow-subtle p', timeout=6000)
        except Exception:
            if not await page.query_selector('h1'):
                raise RuntimeError(f"La página del curso UPC no cargó el elemento h1: {url_curso}")

        await self._aceptar_cookies_si_existe(page)

        html_inicial = await page.content()
        soup = BeautifulSoup(html_inicial, 'html.parser')

        # 1. Breadcrumb (Tipo de programa -> padre, Categoría temática -> hija)
        tipo_bc = None
        cat_bc = None
        nav_bc = soup.find('nav', attrs={'aria-label': 'Breadcrumb'})
        if nav_bc:
            links_bc = nav_bc.find_all('a')
            if len(links_bc) > 1:
                tipo_bc = limpiar_espacios(links_bc[1].get_text(strip=True))
            if len(links_bc) > 2:
                cat_bc = limpiar_espacios(links_bc[2].get_text(strip=True))

        # Respaldo por segmentos de URL si alguna página carece de Breadcrumb
        if not cat_bc and not tipo_bc:
            partes_ruta = [s for s in urlparse(url_curso).path.split('/') if s]
            if len(partes_ruta) >= 2:
                tipo_bc = partes_ruta[0].replace('-', ' ').title()
                cat_bc = partes_ruta[1].replace('-', ' ').title()

        h1 = soup.find('h1')
        titulo_real = limpiar_espacios(h1.get_text(strip=True)) if h1 else item_catalogo['titulo']

        # 2. Badges de cabecera (Modalidad y Certificación)
        modalidad_raw = None
        certificacion_raw = None
        badges_items = soup.find_all('li', class_=lambda c: c and 'shadow-base-shadow-subtle' in c)
        for b in badges_items:
            p_tag = b.find('p')
            txt = limpiar_espacios(p_tag.get_text(strip=True) if p_tag else b.get_text(strip=True))
            low = txt.lower()
            if any(
                k in low
                for k in (
                    'virtual',
                    'presencial',
                    'autoinstructivo',
                    'asíncrono',
                    'asincrono',
                    'semipresencial',
                    'híbrido',
                    'hibrido',
                )
            ):
                modalidad_raw = txt
            elif 'certifica' in low or 'constancia' in low or 'diploma' in low:
                certificacion_raw = txt

        modalidad = normalizar_modalidad(modalidad_raw or item_catalogo.get('banner_tipo'))
        tipo_cert, nombre_cert, req_cert = normalizar_certificacion(certificacion_raw)

        # 3. Estructura curricular dinámica (pestañas 'Módulo N', 'Curso N' o 'Unidad N')
        contenidos = await self._extraer_modulos_dinamicos(page)

        # 4. Precios y descuento público desde el catálogo (con respaldo en la página de detalle)
        precio_regular = parsear_precio(item_catalogo.get('precio_regular'))
        precio_actual = parsear_precio(item_catalogo.get('precio_actual'))
        if precio_regular is None:
            precio_ant_det = soup.find('span', class_='line-through')
            if precio_ant_det:
                precio_regular = parsear_precio(precio_ant_det.get_text(strip=True))
            for tag_p in soup.find_all(['p', 'span']):
                if 'line-through' in (tag_p.get('class') or []):
                    continue
                txt_p = tag_p.get_text(strip=True)
                if re.search(r'S/\s*\d+', txt_p) and 'antes' not in txt_p.lower():
                    precio_actual = precio_actual or parsear_precio(txt_p)
                    break
            if precio_regular is None and precio_actual is not None:
                precio_regular = precio_actual

        descuentos = parsear_descuento_upc(
            item_catalogo.get('descuento'),
            precio_regular=precio_regular,
            precio_actual=precio_actual,
        )

        # 5. Cohortes dinámicas o única en #pdp-schedules-section
        cohortes_crudas: list[dict] = []
        sec_schedules = soup.find('div', id='pdp-schedules-section')
        labels_fechas = page.locator('#pdp-schedules-section div.grid label:has(span)')
        num_fechas = await labels_fechas.count()

        patron_duracion = re.compile(
            r'\bsemanas?\b|\bhrs?\.?\b|\bhoras?\b|\bmes(?:es)?\b|\bd[ií]as?\b',
            re.I,
        )
        patron_horario = re.compile(
            r'(?:de\s+)?\d{1,2}:\d{2}\s*(?:a\.?m\.?|p\.?m\.?)',
            re.I,
        )

        if num_fechas > 0:
            for idx in range(num_fechas):
                lbl = labels_fechas.nth(idx)
                fecha_txt = limpiar_espacios(await lbl.locator('span').inner_text())
                await lbl.click()
                await page.wait_for_timeout(250)

                html_coh = await page.content()
                soup_c = BeautifulSoup(html_coh, 'html.parser')
                sec_c = soup_c.find('div', id='pdp-schedules-section') or soup_c

                span_dur = sec_c.find('span', string=patron_duracion)
                dur_txt = limpiar_espacios(span_dur.get_text(strip=True)) if span_dur else None

                span_hor = sec_c.find('span', string=patron_horario)
                hor_txt = limpiar_espacios(span_hor.get_text(strip=True)) if span_hor else None

                cohortes_crudas.append(
                    {
                        'fecha_inicio': fecha_txt,
                        'duracion': dur_txt,
                        'horario': hor_txt,
                        'modalidad_override': (
                            normalizar_modalidad(fecha_txt)
                            if any(k in fecha_txt.lower() for k in ('presencial', 'virtual'))
                            else None
                        ),
                    }
                )
        elif sec_schedules:
            cohorte_u = {'fecha_inicio': None, 'duracion': None, 'horario': None}
            for li in sec_schedules.find_all('li'):
                etiqueta_span = li.find(
                    'span',
                    string=re.compile(r'Fecha de inicio|Horario|Duración', re.I),
                )
                if etiqueta_span:
                    etq = etiqueta_span.get_text(strip=True).lower()
                    div_cont = etiqueta_span.find_parent('div')
                    val_span = div_cont.find_next_sibling('span') if div_cont else None
                    val_txt = limpiar_espacios(val_span.get_text(strip=True)) if val_span else None
                    if 'fecha de inicio' in etq:
                        cohorte_u['fecha_inicio'] = val_txt
                    elif 'horario' in etq:
                        cohorte_u['horario'] = val_txt
                    elif 'duración' in etq:
                        cohorte_u['duracion'] = val_txt
            if any(cohorte_u.values()):
                cohortes_crudas.append(cohorte_u)

        if not cohortes_crudas:
            cohortes_crudas.append(
                {
                    'fecha_inicio': item_catalogo.get('inicio'),
                    'duracion': item_catalogo.get('duracion'),
                    'horario': None,
                }
            )

        # 6. Extracción y validación del enlace de brochure del curso
        url_brochure = await self._extraer_y_validar_brochure(
            page=page,
            http_client=http_client,
            soup=soup,
            url_curso=url_curso,
        )

        nombre_limpio = normalizar_nombre_curso(titulo_real, self.slug)
        slug_curso = generar_slug_curso(nombre_limpio)

        cohortes_dto: list[CohorteDTO] = []
        hashes_vistos: set[str] = set()

        for c_raw in cohortes_crudas:
            mod_cohorte = c_raw.get('modalidad_override') or modalidad
            f_ini = (
                parsear_fecha_es(c_raw.get('fecha_inicio'))
                or parsear_fecha_es(item_catalogo.get('inicio'))
                or parsear_fecha_es(c_raw.get('horario'))
            )
            dur_horas, dur_semanas = parsear_duracion(
                c_raw.get('duracion') or item_catalogo.get('duracion'),
                fecha_inicio=f_ini,
            )
            f_fin = calcular_fecha_fin_estimada(f_ini, None, dur_semanas)
            horarios = parsear_horarios(c_raw.get('horario'))
            estado_cohorte = determinar_estado_cohorte(f_ini, f_fin)

            hash_id = generar_hash_identidad(
                institucion_slug=self.slug,
                slug_curso=slug_curso,
                modalidad=mod_cohorte,
                fecha_inicio=f_ini,
                url_origen=url_curso,
                horarios=horarios,
            )
            if hash_id in hashes_vistos:
                continue
            hashes_vistos.add(hash_id)

            cohortes_dto.append(
                CohorteDTO(
                    modalidad=mod_cohorte,
                    hash_identidad=hash_id,
                    url_origen=url_curso,
                    url_brochure=url_brochure,
                    fecha_inicio=f_ini,
                    fecha_fin=f_fin,
                    duracion_horas=dur_horas,
                    duracion_semanas=dur_semanas,
                    precio_regular=precio_regular,
                    moneda='PEN',
                    tipo_certificacion=tipo_cert,
                    nombre_certificacion=nombre_cert,
                    requisitos_certificacion=req_cert,
                    estado_cohorte=estado_cohorte,
                    horarios=horarios,
                    descuentos=[d.model_copy() for d in descuentos],
                )
            )

        categorias: list[CategoriaDTO] = []
        if cat_bc:
            categorias.append(
                CategoriaDTO(
                    nombre=cat_bc.title(),
                    padre=tipo_bc.title() if tipo_bc else None,
                )
            )
        elif tipo_bc:
            categorias.append(CategoriaDTO(nombre=tipo_bc.title(), padre=None))

        todas_por_anunciar = all(c.estado_cohorte == 'POR_ANUNCIAR' for c in cohortes_dto)
        estado_pub = 'PROXIMAMENTE' if todas_por_anunciar else 'PUBLICADO'

        return CursoExtraidoDTO(
            institucion_slug='upc',
            nombre_original=titulo_real,
            nombre_limpio=nombre_limpio,
            slug_normalizado=slug_curso,
            estado_publicacion=estado_pub,
            categorias=categorias,
            contenidos=contenidos,
            cohortes=cohortes_dto,
        )

    async def _extraer_modulos_dinamicos(self, page) -> list[ContenidoDTO]:
        contenidos: list[ContenidoDTO] = []
        botones = page.locator('button').filter(
            has_text=re.compile(r'^(?:M[óo]dulo|Curso|Unidad)\s+\d+$', re.I)
        )
        num_modulos = await botones.count()

        for idx in range(num_modulos):
            btn = botones.nth(idx)
            nombre_btn = limpiar_espacios(await btn.inner_text())
            try:
                await btn.click()
                await page.wait_for_timeout(250)
                box_modulo = page.locator('div.border-base-color-secondary-60:has(h3)')
                if await box_modulo.count() > 0:
                    html_mod = await box_modulo.first.inner_html()
                    soup_m = BeautifulSoup(html_mod, 'html.parser')
                    h3_m = soup_m.find('h3')
                    titulo_m = limpiar_espacios(h3_m.get_text(strip=True)) if h3_m else nombre_btn
                    temas = [
                        limpiar_espacios(li.get_text(strip=True))
                        for li in soup_m.find_all('li')
                    ]
                    if not temas:
                        temas = [
                            limpiar_espacios(p.get_text(strip=True))
                            for p in soup_m.find_all('p')
                            if limpiar_espacios(p.get_text(strip=True))
                        ]
                    contenidos.append(
                        ContenidoDTO(
                            orden=idx + 1,
                            titulo_modulo=(titulo_m or nombre_btn)[:295],
                            descripcion='\n'.join(f"- {t}" for t in temas if t),
                        )
                    )
            except Exception:
                continue

        return contenidos

    async def _extraer_y_validar_brochure(
        self,
        page,
        http_client: httpx.AsyncClient,
        soup: BeautifulSoup,
        url_curso: str,
    ) -> str | None:
        """
        Obtiene el enlace del brochure del curso (enlace PDF directo o interacción con el modal
        de descarga adaptado de PruebaExtraccionCibertec.ipynb) y verifica que sea accesible.
        """
        url_candidata: str | None = None

        # 1. Verificar si existe un enlace directo a PDF / brochure en el HTML
        for a_tag in soup.select('a[href]'):
            href = urljoin(url_curso, (a_tag.get('href') or '').strip())
            low = href.lower()
            if low.endswith('.pdf') or '/api/brochures/' in low:
                url_candidata = href
                break

        # 2. Interacción con el modal de brochure si no hay enlace directo
        if not url_candidata:
            url_candidata = await self._extraer_url_brochure_modal(page, url_curso=url_curso)

        if not url_candidata:
            return None

        url_candidata = urljoin(url_curso, url_candidata.strip())
        es_valida = await self._verificar_url_brochure(http_client, url_candidata)
        if not es_valida:
            self.log(f"  [!] Brochure inválido o inaccesible descartado: {url_candidata}")
            return None

        self.log(f"  [✓] Brochure verificado: {url_candidata}")
        return url_candidata[:500]

    async def _extraer_url_brochure_modal(self, page, url_curso: str) -> str | None:
        btn_abrir = page.locator(
            "button:has-text('Descargar brochure'), button:has-text('Descargar malla')"
        ).first
        if await btn_abrir.count() == 0:
            return None

        popup_task = None
        download_task = None
        try:
            await btn_abrir.scroll_into_view_if_needed()
            await btn_abrir.click()

            modal = page.locator(
                "div[role='dialog'][aria-labelledby='brochure-modal-title'], div[role='dialog']"
            ).first
            await modal.wait_for(state='visible', timeout=5000)

            for selector, valor in self.DATOS_MODAL_BROCHURE.items():
                inp = modal.locator(selector)
                if await inp.count() > 0:
                    await inp.click()
                    await inp.fill('')
                    await inp.press_sequentially(valor, delay=12)

            if await modal.locator('#typeDocument').count() > 0:
                await modal.locator('#typeDocument').click()
                await page.wait_for_timeout(180)
                opcion_dni = modal.locator("ul li:has-text('DNI')").first
                if await opcion_dni.count() > 0:
                    await opcion_dni.click(force=True)

                inp_doc = modal.locator('#documentNumber')
                if await inp_doc.count() > 0:
                    await inp_doc.click()
                    await inp_doc.fill('')
                    await inp_doc.press_sequentially(self.DNI_MODAL_BROCHURE, delay=12)
                    await inp_doc.blur()

            chk_legal = modal.locator('#combined_legal_docs')
            if await chk_legal.count() > 0:
                await chk_legal.scroll_into_view_if_needed()
                if not await chk_legal.is_checked():
                    await chk_legal.click(force=True)

            btn_submit = modal.locator("button[type='submit']").first
            await btn_submit.wait_for(state='visible', timeout=5000)
            await btn_submit.scroll_into_view_if_needed()
            await page.wait_for_timeout(350)

            if await btn_submit.is_disabled():
                self.log(f"  [!] Botón submit de brochure deshabilitado en {url_curso}")
                await self._cerrar_modal_brochure(page, modal)
                return None

            popup_task = asyncio.create_task(page.wait_for_event('popup', timeout=12000))
            download_task = asyncio.create_task(page.wait_for_event('download', timeout=12000))

            await btn_submit.click()

            done, pending = await asyncio.wait(
                [popup_task, download_task],
                return_when=asyncio.FIRST_COMPLETED,
            )
            for task in pending:
                task.cancel()
            if pending:
                await asyncio.gather(*pending, return_exceptions=True)

            url_brochure: str | None = None
            for task in done:
                if task.cancelled():
                    continue
                exc = task.exception()
                if exc is not None:
                    continue
                evento = task.result()
                if isinstance(evento, Download):
                    url_brochure = evento.url
                    try:
                        await evento.cancel()
                    except Exception:
                        pass
                else:
                    try:
                        await evento.wait_for_load_state('domcontentloaded', timeout=10000)
                    except Exception:
                        pass
                    url_brochure = evento.url
                    try:
                        await evento.close()
                    except Exception:
                        pass

            await self._cerrar_modal_brochure(page, modal)
            return url_brochure

        except Exception as exc:
            for t in (popup_task, download_task):
                if t and not t.done():
                    t.cancel()
            self.log(f"  [-] No se pudo extraer brochure en {url_curso}: {type(exc).__name__}")
            await self._cerrar_modal_brochure(page)
            return None

    @staticmethod
    async def _cerrar_modal_brochure(page, modal=None) -> None:
        try:
            contenedor = modal or page
            btn_seguir = contenedor.locator("button:has-text('SEGUIR NAVEGANDO')").first
            if await btn_seguir.count() > 0 and await btn_seguir.is_visible():
                await btn_seguir.click(timeout=2000)
                return
            btn_cerrar = page.locator("button[aria-label='Cerrar modal de brochure']").first
            if await btn_cerrar.count() > 0 and await btn_cerrar.is_visible():
                await btn_cerrar.click(timeout=2000)
        except Exception:
            pass

    @staticmethod
    async def _verificar_url_brochure(
        http_client: httpx.AsyncClient,
        url_brochure: str,
    ) -> bool:
        """
        Verifica que el enlace del brochure tenga esquema HTTP(S) válido y responda con estado
        satisfactorio (< 400) sin descargar todo el archivo en memoria.
        """
        parsed = urlparse(url_brochure)
        if parsed.scheme not in ('http', 'https') or not parsed.netloc:
            return False

        try:
            async with http_client.stream(
                'GET',
                url_brochure,
                headers={'Range': 'bytes=0-1023'},
            ) as resp:
                return 200 <= resp.status_code < 400
        except Exception:
            return False
