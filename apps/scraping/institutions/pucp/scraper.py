"""
Scraper institucional para PUCP Educación Continua usando httpx + BeautifulSoup4.
Selectores migrados directamente desde notebooks/PruebaExtraccionpucp.ipynb.
"""
import re
import time
import traceback
from urllib.parse import urljoin

import httpx
from bs4 import BeautifulSoup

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
    parsear_descuentos_pucp,
    parsear_duracion,
    parsear_horarios,
    parsear_precio,
    parsear_rango_fechas_pucp,
)
from apps.scraping.institutions.base import BaseInstitutionScraper


class PucpScraper(BaseInstitutionScraper):
    slug = 'pucp'
    nombre = 'PUCP'
    url_base = 'https://educacioncontinua.pucp.edu.pe/tipo-de-actividad/cursos/'

    HEADERS = {
        'User-Agent': (
            'Mozilla/5.0 (Windows NT 10.0; Win64; x64) '
            'AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36'
        )
    }

    def extraer(
        self,
        limit: int | None = None,
    ) -> tuple[list[CursoExtraidoDTO], list[IncidenciaDTO]]:
        cursos_agrupados: dict[str, CursoExtraidoDTO] = {}
        incidencias: list[IncidenciaDTO] = []

        with httpx.Client(headers=self.HEADERS, timeout=30.0, follow_redirects=True) as client:
            try:
                listado = self._extraer_listado(client, limit=limit)
            except Exception as exc:
                incidencias.append(
                    IncidenciaDTO(
                        institucion_slug=self.slug,
                        url_afectada=self.url_base,
                        mensaje_error=f"Error al extraer catálogo PUCP: {exc}",
                        traceback=traceback.format_exc(),
                    )
                )
                return [], incidencias

            total_items = len(listado)
            self.log(f"[PUCP] {total_items} ediciones detectadas en el catálogo.")

            for idx, item in enumerate(listado, start=1):
                url = item['url']
                titulo_raw = item['curso']
                categoria_raw = item.get('categoria')
                self.log(f"[PUCP {idx}/{total_items}] Extrayendo detalle: {titulo_raw}")

                try:
                    dto = self._extraer_detalle_edicion(
                        client=client,
                        url=url,
                        titulo_catalogo=titulo_raw,
                        categoria_catalogo=categoria_raw,
                    )
                    existente = cursos_agrupados.get(dto.slug_normalizado)
                    if existente is None:
                        cursos_agrupados[dto.slug_normalizado] = dto
                    else:
                        # Agrupar ediciones bajo el mismo Curso evitando duplicar hash_identidad
                        hashes_previos = {c.hash_identidad for c in existente.cohortes}
                        for coh in dto.cohortes:
                            if coh.hash_identidad not in hashes_previos:
                                existente.cohortes.append(coh)
                                hashes_previos.add(coh.hash_identidad)
                        nombres_cat = {c.nombre.lower() for c in existente.categorias}
                        for cat in dto.categorias:
                            if cat.nombre.lower() not in nombres_cat:
                                existente.categorias.append(cat)
                        if not existente.contenidos and dto.contenidos:
                            existente.contenidos = dto.contenidos

                except Exception as exc:
                    self.log(f"  [!] Incidencia en {url}: {exc}")
                    incidencias.append(
                        IncidenciaDTO(
                            institucion_slug=self.slug,
                            url_afectada=url,
                            mensaje_error=str(exc),
                            traceback=traceback.format_exc(),
                        )
                    )

                if idx < total_items:
                    time.sleep(0.4)

        return list(cursos_agrupados.values()), incidencias

    def _extraer_listado(self, client: httpx.Client, limit: int | None = None) -> list[dict]:
        resp = client.get(self.url_base)
        resp.raise_for_status()
        soup = BeautifulSoup(resp.text, 'html.parser')

        grid = soup.select_one('.jet-listing-grid__items[data-pages]')
        total_paginas = int(grid.get('data-pages', 1)) if grid else 1
        self.log(f"[PUCP] Total de páginas detectadas: {total_paginas}")

        vistos_urls: set[str] = set()
        resultados: list[dict] = []

        for pagina in range(1, total_paginas + 1):
            if pagina == 1:
                url_pagina = self.url_base
                pagina_soup = soup
            else:
                url_pagina = f"{self.url_base}jsf/jet-engine/pagenum/{pagina}/"
                r = client.get(url_pagina)
                r.raise_for_status()
                pagina_soup = BeautifulSoup(r.text, 'html.parser')

            tarjetas = pagina_soup.select('.jet-listing-grid__item')
            for tarjeta in tarjetas:
                overlay = tarjeta.select_one('.jet-engine-listing-overlay-wrap[data-url]')
                if not overlay:
                    continue

                raw_url = (overlay.get('data-url') or '').strip()
                if '/cursos/' not in raw_url or '/tipo-de-actividad/' in raw_url:
                    continue

                full_url = urljoin(url_pagina, raw_url)
                if full_url in vistos_urls:
                    continue

                campo_categoria = overlay.select_one(
                    '.elementor-element-0cb3372 .jet-listing-dynamic-field__content'
                )
                categoria = (
                    limpiar_espacios(campo_categoria.get_text(' ', strip=True))
                    if campo_categoria
                    else None
                )

                campo_curso = overlay.select_one('.titul .jet-listing-dynamic-field__content')
                curso = (
                    limpiar_espacios(campo_curso.get_text(' ', strip=True))
                    if campo_curso
                    else None
                )

                if curso and full_url:
                    vistos_urls.add(full_url)
                    resultados.append(
                        {
                            'categoria': categoria,
                            'curso': curso,
                            'url': full_url,
                        }
                    )
                    if limit and len(resultados) >= limit:
                        return resultados

            if pagina < total_paginas:
                time.sleep(0.5)

        return resultados

    def _extraer_detalle_edicion(
        self,
        client: httpx.Client,
        url: str,
        titulo_catalogo: str,
        categoria_catalogo: str | None,
    ) -> CursoExtraidoDTO:
        resp = client.get(url)
        resp.raise_for_status()
        s = BeautifulSoup(resp.text, 'html.parser')

        selectores = [
            '.jet-listing-dynamic-field__content',
            '.jet-listing-dynamic-terms__link',
            '.jet-listing-dynamic-terms',
            '.elementor-widget-text-editor',
        ]
        bloques: list[str] = []
        bloques_multiline: list[str] = []

        for sel in selectores:
            for el in s.select(sel):
                txt_flat = limpiar_espacios(el.get_text(' ', strip=True))
                txt_lines = el.get_text('\n', strip=True).strip()
                if txt_flat and txt_flat not in bloques:
                    bloques.append(txt_flat)
                if txt_lines and txt_lines not in bloques_multiline:
                    bloques_multiline.append(txt_lines)

        # Unir bloques de fecha partidos ("Fecha: Del 16 de enero al" + "20 de febrero de 2027")
        bloques_unidos: list[str] = []
        i = 0
        while i < len(bloques):
            if re.search(r'(?i)^fecha\s*:\s*del\s+.+\s+al$', bloques[i]) and i + 1 < len(bloques):
                bloques_unidos.append(f"{bloques[i]} {bloques[i + 1]}")
                i += 2
            else:
                bloques_unidos.append(bloques[i])
                i += 1

        # 1. Modalidad
        modalidad_raw = ''
        for b in bloques_unidos:
            b_limpio = re.sub(r'(?i)^modalidad\s*:\s*', '', b).strip()
            if b_limpio.lower() in ('virtual', 'presencial', 'semipresencial', 'híbrido', 'hibrido'):
                modalidad_raw = b_limpio
                break
        if not modalidad_raw:
            texto_completo = ' '.join(bloques_unidos)
            if re.search(r'(?i)\b(semipresencial|h[íi]brido)\b', texto_completo):
                modalidad_raw = 'Semipresencial'
            elif re.search(r'(?i)\b(presencial|nos pucp|campus pucp)\b', texto_completo):
                modalidad_raw = 'Presencial'
            else:
                modalidad_raw = 'Virtual'
        modalidad = normalizar_modalidad(modalidad_raw)

        # 2. Fechas
        ini_txt, fin_txt = self._extraer_fechas_texto(bloques_unidos)
        fecha_inicio, fecha_fin = parsear_rango_fechas_pucp(ini_txt, fin_txt)

        # 3. Horario
        horario_txt = self._extraer_horario_texto(s, bloques_unidos)
        horarios = parsear_horarios(horario_txt)

        # 4. Duración
        duracion_txt = ''
        for b in bloques_unidos:
            m = re.search(r'(?i)^duraci[óo]n\s*:\s*(.+)', b)
            if m:
                duracion_txt = m.group(1).strip()
                break
        duracion_horas, duracion_semanas = parsear_duracion(duracion_txt, fecha_inicio, fecha_fin)
        fecha_fin = calcular_fecha_fin_estimada(fecha_inicio, fecha_fin, duracion_semanas)

        # 5. Inversión (Precio regular)
        monto_txt = ''
        for b in bloques_unidos:
            m = re.search(r'(?i)^inversi[óo]n\s*:\s*(.+)', b)
            if m:
                monto_txt = m.group(1).strip()
                break
        precio_regular = parsear_precio(monto_txt)

        # 6. Certificación
        cert_txt = ''
        for b in bloques_unidos:
            if re.search(
                r'(?i)^(certificaci[óo]n|certificado\s*:|constancia|al culminar el programa recibir[áa]s)',
                b,
            ):
                cert_txt = b
                break
        tipo_cert, nombre_cert, req_cert = normalizar_certificacion(cert_txt)

        # 7. Contenidos / Módulos
        contenidos = self._extraer_contenidos_estructurados(bloques_multiline)

        # 8. URL Brochure (.pdf)
        url_brochure = None
        for a in s.select('a[href]'):
            href = urljoin(url, a.get('href', ''))
            if href.lower().endswith('.pdf'):
                url_brochure = href
                break
        if not url_brochure:
            for b in bloques_unidos:
                m_pdf = re.search(r'(https?://[^\s]+\.pdf)', b, re.IGNORECASE)
                if m_pdf:
                    url_brochure = m_pdf.group(1)
                    break

        # 9. Descuentos (excluyendo tarjetas bancarias)
        descuentos_txt = self._limpiar_texto_descuentos(bloques_multiline)
        descuentos = parsear_descuentos_pucp(descuentos_txt, precio_regular)

        nombre_limpio = normalizar_nombre_curso(titulo_catalogo, self.slug)
        slug_curso = generar_slug_curso(nombre_limpio)
        estado_cohorte = determinar_estado_cohorte(fecha_inicio, fecha_fin)
        estado_pub = 'PROXIMAMENTE' if estado_cohorte == 'POR_ANUNCIAR' else 'PUBLICADO'

        hash_id = generar_hash_identidad(
            institucion_slug=self.slug,
            slug_curso=slug_curso,
            modalidad=modalidad,
            fecha_inicio=fecha_inicio,
            url_origen=url,
            horarios=horarios,
        )

        categorias = []
        if categoria_catalogo:
            categorias.append(CategoriaDTO(nombre=categoria_catalogo))

        cohorte = CohorteDTO(
            modalidad=modalidad,
            hash_identidad=hash_id,
            url_origen=url,
            url_brochure=url_brochure,
            fecha_inicio=fecha_inicio,
            fecha_fin=fecha_fin,
            duracion_horas=duracion_horas,
            duracion_semanas=duracion_semanas,
            precio_regular=precio_regular,
            moneda='PEN',
            tipo_certificacion=tipo_cert,
            nombre_certificacion=nombre_cert,
            requisitos_certificacion=req_cert,
            estado_cohorte=estado_cohorte,
            horarios=horarios,
            descuentos=descuentos,
        )

        return CursoExtraidoDTO(
            institucion_slug='pucp',
            nombre_original=titulo_catalogo,
            nombre_limpio=nombre_limpio,
            slug_normalizado=slug_curso,
            estado_publicacion=estado_pub,
            categorias=categorias,
            contenidos=contenidos,
            cohortes=[cohorte],
        )

    @staticmethod
    def _extraer_fechas_texto(bloques: list[str]) -> tuple[str, str]:
        texto_fecha = ''
        for b in bloques:
            if re.search(r'(?i)^fecha\s*:', b):
                texto_fecha = re.sub(r'(?i)^fecha\s*:\s*', '', b).strip()
                break
        if not texto_fecha:
            return '', ''

        match_rango = re.search(r'(?i)del\s+(.+?)\s+al\s+(.+)', texto_fecha)
        if match_rango:
            return match_rango.group(1).strip(), match_rango.group(2).strip()
        return texto_fecha, ''

    @staticmethod
    def _extraer_horario_texto(soup: BeautifulSoup, bloques: list[str]) -> str:
        cont_horario = soup.select_one('#horario .jet-listing-dynamic-field__content')
        if cont_horario:
            txt = limpiar_espacios(cont_horario.get_text(' ', strip=True))
            if txt:
                return txt

        for h in soup.select('h2, h3, h4'):
            if re.search(r'(?i)^horario\s*:?$', limpiar_espacios(h.get_text())):
                padre = h.find_parent(class_='e-con')
                if padre:
                    contenido = padre.select_one(
                        '.jet-listing-dynamic-field__content, .elementor-widget-text-editor'
                    )
                    if contenido:
                        return limpiar_espacios(contenido.get_text(' ', strip=True))

        for b in bloques:
            if re.search(
                r'(?i)\b(lunes|martes|mi[ée]rcoles|jueves|viernes|s[áa]bados?|domingos?)\b.*\d{1,2}\s*:\s*\d{2}',
                b,
            ):
                return b
        return ''

    @staticmethod
    def _limpiar_texto_descuentos(bloques_multiline: list[str]) -> str:
        candidatos: list[str] = []
        for b in bloques_multiline:
            if re.search(
                r'(?i)(descuentos especiales|dscto|descuento|pronto pago|comunidad pucp|tarifa general|corporativ)',
                b,
            ):
                limpio = re.split(
                    r'(?i)(facilidades de pago|cuotas sin intereses|convenio bbva|convenio scotiabank|\*consultar por los términos)',
                    b,
                )[0]
                lineas_utiles = [
                    ln.strip()
                    for ln in limpio.splitlines()
                    if ln.strip()
                    and not re.search(
                        r'(?i)(bbva|diners|scotiabank|tarjetas de cr[ée]dito|cuotas sin intereses)',
                        ln,
                    )
                ]
                if lineas_utiles:
                    candidatos.append(' ; '.join(lineas_utiles))
        return ' ; '.join(candidatos)

    @staticmethod
    def _extraer_contenidos_estructurados(bloques_multiline: list[str]) -> list[ContenidoDTO]:
        patron_inicio = re.compile(
            r'(?i)^(unidad\s*\d+|m[óo]dulo\s*\d+|tema\s*\d+|bloque\s*\d+|1[\.\)]\s*\w+|fundamentos\s+de|introducci[óo]n\s+a)'
        )
        for b in bloques_multiline:
            primera = limpiar_espacios(b.splitlines()[0]) if b.splitlines() else ''
            if patron_inicio.search(primera):
                lineas = [limpiar_espacios(ln) for ln in b.splitlines() if limpiar_espacios(ln)]
                if len(lineas) > 1:
                    return [
                        ContenidoDTO(orden=idx, titulo_modulo=ln[:295], descripcion='')
                        for idx, ln in enumerate(lineas[:20], start=1)
                    ]
                return [
                    ContenidoDTO(
                        orden=1,
                        titulo_modulo='Plan de Estudios',
                        descripcion=limpiar_espacios(b),
                    )
                ]
        return []
