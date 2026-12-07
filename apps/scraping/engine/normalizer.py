"""
Funciones puras de limpieza, normalización semántica, parseo de fechas en español,
precios, horarios, certificaciones y generación determinista de hash_identidad.
"""
import hashlib
import math
import re
from datetime import date, time, timedelta
from decimal import Decimal, InvalidOperation
from typing import Literal

from django.utils import timezone
from django.utils.text import slugify

from .contracts import DescuentoDTO, HorarioDTO

MESES_ES = {
    'enero': 1, 'ene': 1,
    'febrero': 2, 'feb': 2,
    'marzo': 3, 'mar': 3,
    'abril': 4, 'abr': 4,
    'mayo': 5, 'may': 5,
    'junio': 6, 'jun': 6,
    'julio': 7, 'jul': 7,
    'agosto': 8, 'ago': 8,
    'septiembre': 9, 'setiembre': 9, 'sep': 9, 'set': 9,
    'octubre': 10, 'oct': 10,
    'noviembre': 11, 'nov': 11,
    'diciembre': 12, 'dic': 12,
}

ORDEN_DIAS = [
    'Lunes',
    'Martes',
    'Miércoles',
    'Jueves',
    'Viernes',
    'Sábado',
    'Domingo',
]

MAPA_DIAS = {
    'lunes': 'Lunes',
    'martes': 'Martes',
    'miercoles': 'Miércoles',
    'miércoles': 'Miércoles',
    'jueves': 'Jueves',
    'viernes': 'Viernes',
    'sabado': 'Sábado',
    'sábado': 'Sábado',
    'sabados': 'Sábado',
    'sábados': 'Sábado',
    'domingo': 'Domingo',
    'domingos': 'Domingo',
}


def limpiar_espacios(texto: str | None) -> str:
    if not texto:
        return ''
    return re.sub(r'\s+', ' ', str(texto)).strip()


def normalizar_nombre_curso(nombre: str, institucion_slug: str) -> str:
    limpio = limpiar_espacios(nombre)
    if institucion_slug.lower() == 'pucp':
        # Regla explícita: eliminar siempre el prefijo "Curso de " insensible a mayúsculas/minúsculas
        limpio = re.sub(r'^(?:curso\s+de\s+|curso\s+en\s+)', '', limpio, flags=re.IGNORECASE).strip()
    return limpio[:300]


def generar_slug_curso(nombre_limpio: str) -> str:
    s = slugify(nombre_limpio)
    return (s or 'curso-sin-nombre')[:300]


def normalizar_modalidad(texto: str | None) -> Literal['Virtual', 'Presencial', 'Semipresencial']:
    t = limpiar_espacios(texto).lower()
    if any(k in t for k in ('semipresencial', 'híbrido', 'hibrido', 'blended')):
        return 'Semipresencial'
    if 'presencial' in t and 'virtual' in t:
        return 'Semipresencial'
    if 'presencial' in t and 'semi' not in t:
        return 'Presencial'
    return 'Virtual'


def parsear_precio(texto: str | None) -> Decimal | None:
    if not texto:
        return None
    limpio = limpiar_espacios(texto)
    # Buscar monto precedido opcionalmente por S/ o numérico directo (soportando miles con o sin coma)
    m = re.search(r'(?:S/\s*|\b)((?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d{1,2})?)', limpio, re.IGNORECASE)
    if not m:
        return None
    num_str = m.group(1).replace(',', '')
    try:
        val = Decimal(num_str).quantize(Decimal('0.01'))
        return val if val >= Decimal('0.00') else None
    except InvalidOperation:
        return None


def parsear_fecha_es(texto: str | None, fecha_referencia: date | None = None) -> date | None:
    """
    Convierte expresiones como '14 de diciembre de 2026', 'Inicio 11 Dic.', '20 ENE.',
    '14 de Diciembre, 2026' a datetime.date. Retorna None si es Próximamente / inválido.
    """
    if not texto:
        return None
    t = limpiar_espacios(texto).lower()
    if any(
        k in t
        for k in (
            'próximamente',
            'proximamente',
            'por anunciar',
            'por definir',
            'consultar',
            'a tu ritmo',
        )
    ):
        return None

    t = re.sub(r'^inicio\s*:?\s*', '', t).strip()
    ref = fecha_referencia or timezone.localdate()

    # Patrón día + mes [+ año opcional]
    m = re.search(
        r'(\d{1,2})\s*(?:de\s+)?([a-záéíóú]{3,12})\.?(?:\s*(?:de|,)?\s*(20\d{2}))?',
        t,
        re.IGNORECASE,
    )
    if not m:
        return None

    dia = int(m.group(1))
    mes_txt = m.group(2).lower().rstrip('.')
    anio_txt = m.group(3)

    mes = MESES_ES.get(mes_txt) or MESES_ES.get(mes_txt[:3])
    if not mes:
        return None

    if anio_txt:
        anio = int(anio_txt)
    else:
        anio = ref.year
        try:
            candidata = date(anio, mes, dia)
            # Si la fecha sin año ya quedó más de 90 días atrás respecto a hoy, corresponde al próximo año
            if (ref - candidata).days > 90:
                anio += 1
        except ValueError:
            return None

    try:
        return date(anio, mes, dia)
    except ValueError:
        return None


def parsear_rango_fechas_pucp(
    texto_inicio: str | None,
    texto_fin: str | None,
    fecha_referencia: date | None = None,
) -> tuple[date | None, date | None]:
    ref = fecha_referencia or timezone.localdate()
    f_fin = parsear_fecha_es(texto_fin, fecha_referencia=ref)
    if f_fin and texto_inicio and not re.search(r'20\d{2}', texto_inicio):
        # Inferir año de inicio en función de fecha_fin (manejando cruce dic -> ene/feb)
        m_ini = re.search(r'(\d{1,2})\s*(?:de\s+)?([a-záéíóú]{3,12})', texto_inicio.lower())
        if m_ini:
            dia_i = int(m_ini.group(1))
            mes_t = m_ini.group(2).rstrip('.')
            mes_i = MESES_ES.get(mes_t) or MESES_ES.get(mes_t[:3])
            if mes_i:
                anio_i = f_fin.year - 1 if mes_i > f_fin.month else f_fin.year
                try:
                    return date(anio_i, mes_i, dia_i), f_fin
                except ValueError:
                    pass
    f_ini = parsear_fecha_es(texto_inicio, fecha_referencia=ref)
    if f_ini and f_fin and f_fin < f_ini:
        try:
            f_fin = date(f_ini.year + 1, f_fin.month, f_fin.day)
        except ValueError:
            pass
    return f_ini, f_fin


def parsear_duracion(
    texto: str | None,
    fecha_inicio: date | None = None,
    fecha_fin: date | None = None,
) -> tuple[int | None, int | None]:
    """Retorna (duracion_horas, duracion_semanas)."""
    horas = None
    semanas = None
    if texto:
        t = limpiar_espacios(texto).lower()
        m_horas = re.search(r'(\d{1,4})\s*(?:horas?|hrs?\.?)', t)
        if m_horas:
            horas = int(m_horas.group(1))
        m_sem = re.search(r'(\d{1,3})\s*semanas?', t)
        if m_sem:
            semanas = int(m_sem.group(1))
        elif m_mes := re.search(r'(\d{1,2})\s*mes(?:es)?\b', t):
            semanas = int(m_mes.group(1)) * 4
        elif m_dias := re.search(r'(\d{1,3})\s*d[ií]as?\b', t):
            semanas = max(1, math.ceil(int(m_dias.group(1)) / 7))

    if semanas is None and fecha_inicio and fecha_fin and fecha_fin >= fecha_inicio:
        dias = (fecha_fin - fecha_inicio).days
        if dias > 0:
            semanas = max(1, math.ceil(dias / 7))

    return horas, semanas


def _parsear_hora(texto_hora: str) -> time | None:
    t = texto_hora.strip().lower().replace('.', '')
    m = re.match(r'^(\d{1,2})(?::(\d{2}))?\s*(am|pm)?$', t)
    if not m:
        return None
    hh = int(m.group(1))
    mm = int(m.group(2) or 0)
    meridiano = m.group(3)
    if meridiano == 'pm' and hh < 12:
        hh += 12
    elif meridiano == 'am' and hh == 12:
        hh = 0
    if 0 <= hh <= 23 and 0 <= mm <= 59:
        return time(hh, mm)
    return None


def parsear_horarios(texto: str | None) -> list[HorarioDTO]:
    if not texto:
        return []
    t = limpiar_espacios(texto)
    # Extraer primer rango horario: "de 7:00 p.m. a 10:00 p.m." o "19:00 a 22:00"
    m_horas = re.search(
        r'(\d{1,2}(?::\d{2})?\s*(?:a\.?m\.?|p\.?m\.?)?)\s*(?:a|-|hasta)\s*(\d{1,2}(?::\d{2})?\s*(?:a\.?m\.?|p\.?m\.?)?)',
        t,
        re.IGNORECASE,
    )
    h_ini = _parsear_hora(m_horas.group(1)) if m_horas else None
    h_fin = _parsear_hora(m_horas.group(2)) if m_horas else None

    dias_encontrados: list[str] = []
    # Verificar rango tipo "Lunes a Viernes" / "Lunes a Domingo"
    m_rango_dias = re.search(
        r'\b(lunes|martes|mi[ée]rcoles|jueves|viernes|s[áa]bados?|domingos?)\s+a\s+(lunes|martes|mi[ée]rcoles|jueves|viernes|s[áa]bados?|domingos?)\b',
        t,
        re.IGNORECASE,
    )
    if m_rango_dias:
        d1 = MAPA_DIAS.get(m_rango_dias.group(1).lower())
        d2 = MAPA_DIAS.get(m_rango_dias.group(2).lower())
        if d1 in ORDEN_DIAS and d2 in ORDEN_DIAS:
            i1, i2 = ORDEN_DIAS.index(d1), ORDEN_DIAS.index(d2)
            if i1 <= i2:
                dias_encontrados = ORDEN_DIAS[i1 : i2 + 1]

    if not dias_encontrados:
        for token in re.findall(
            r'\b(lunes|martes|mi[ée]rcoles|jueves|viernes|s[áa]bados?|domingos?)\b',
            t,
            re.IGNORECASE,
        ):
            dia_norm = MAPA_DIAS.get(token.lower())
            if dia_norm and dia_norm not in dias_encontrados:
                dias_encontrados.append(dia_norm)

    return [
        HorarioDTO(dia_semana=d, hora_inicio=h_ini, hora_fin=h_fin)
        for d in dias_encontrados
    ]


def normalizar_certificacion(
    texto: str | None,
) -> tuple[Literal['CERTIFICADO', 'CONSTANCIA', 'NO_ESPECIFICA'], str | None, str | None]:
    if not texto:
        return 'NO_ESPECIFICA', None, None
    limpio = limpiar_espacios(texto)
    bajo = limpio.lower()
    if bajo in ('no especificado', 'no especifica', 'no', ''):
        return 'NO_ESPECIFICA', None, None

    if 'constancia' in bajo and 'certificado' not in bajo:
        tipo: Literal['CERTIFICADO', 'CONSTANCIA', 'NO_ESPECIFICA'] = 'CONSTANCIA'
    elif 'certifica' in bajo:
        tipo = 'CERTIFICADO'
    else:
        tipo = 'NO_ESPECIFICA'

    nombre = limpio[:295] if len(limpio) <= 300 else limpio[:292] + '...'
    requisitos = limpio if len(limpio) > 80 else None
    return tipo, nombre, requisitos


def parsear_descuento_cibertec(
    texto_dscto: str | None,
    precio_regular: Decimal | None,
    precio_actual: Decimal | None,
) -> list[DescuentoDTO]:
    porcentaje = Decimal('0.00')
    if texto_dscto:
        m = re.search(r'(\d{1,2}(?:\.\d{1,2})?)\s*%', texto_dscto)
        if m:
            porcentaje = Decimal(m.group(1)).quantize(Decimal('0.01'))

    if porcentaje <= Decimal('0.00') and precio_regular and precio_actual and precio_actual < precio_regular:
        porcentaje = (((precio_regular - precio_actual) / precio_regular) * Decimal('100')).quantize(
            Decimal('0.01')
        )

    if porcentaje <= Decimal('0.00'):
        return []

    precio_desc = precio_actual
    if precio_desc is None and precio_regular is not None:
        precio_desc = (precio_regular * (Decimal('1') - porcentaje / Decimal('100'))).quantize(
            Decimal('0.01')
        )

    return [
        DescuentoDTO(
            nombre_beneficio='Público general (Promoción web)',
            porcentaje=porcentaje,
            precio_con_descuento=precio_desc,
            es_publico_general=True,
        )
    ]


def parsear_descuento_upc(
    texto_dscto: str | None,
    precio_regular: Decimal | None,
    precio_actual: Decimal | None,
) -> list[DescuentoDTO]:
    """Reutiliza la normalización de promociones de catálogo web (Cibertec / UPC)."""
    return parsear_descuento_cibertec(
        texto_dscto=texto_dscto,
        precio_regular=precio_regular,
        precio_actual=precio_actual,
    )


def parsear_descuentos_pucp(
    texto_desc: str | None,
    precio_regular: Decimal | None,
) -> list[DescuentoDTO]:
    """
    Extrae múltiples descuentos de PUCP (Pronto pago / Público general, Comunidad PUCP,
    Estudiantil, Corporativo). Marca únicamente Pronto Pago / Público General como es_publico_general=True.
    """
    if not texto_desc or texto_desc.strip().lower() in ('no', ''):
        return []

    patrones_categorias = [
        ('Pronto Pago (Público general)', True, r'(pronto\s+pago|preventa|p[úu]blico\s+(?:en\s+)?general|tarifa\s+general)'),
        ('Comunidad PUCP / Egresados', False, r'(comunidad\s+pucp|egresad[oa]s|graduad[oa]s|docentes\s+pucp)'),
        ('Tarifa Estudiantil', False, r'(estudiant(?:il|es)|alumnos\s+(?:de\s+)?pregrado|otras\s+universidades)'),
        ('Asociado Hábil (ASOCEGRE)', False, r'(asocegre|asociado\s+h[áa]bil)'),
        ('Convenio Institucional / Educativo', False, r'(instituciones\s+educativas|convenio\s+educativo)'),
        ('Tarifa Corporativa / Empresas', False, r'(corporativ[oa]|empresas\s+en\s+convenio|3\s+a\s+m[áa]s|grupos?)'),
    ]

    encontrados: list[DescuentoDTO] = []
    publico_asignado = False

    # Dividir en fragmentos por punto y coma, viñetas o saltos de línea
    fragmentos = re.split(r'(?:[•●▪]|;\s*|\n+)', texto_desc)
    for frag in fragmentos:
        frag_l = limpiar_espacios(frag)
        if len(frag_l) < 5:
            continue

        m_pct = re.search(r'(\d{1,2}(?:\.\d{1,2})?)\s*%', frag_l)
        m_soles = re.search(
            r'S/\s*((?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d{1,2})?)',
            frag_l,
            re.IGNORECASE,
        )

        if not m_pct and not m_soles:
            continue

        pct: Decimal | None = None
        precio_d: Decimal | None = None

        if m_soles:
            precio_d = Decimal(m_soles.group(1).replace(',', '')).quantize(Decimal('0.01'))
            if precio_regular and precio_d >= precio_regular:
                continue

        if m_pct:
            pct = Decimal(m_pct.group(1)).quantize(Decimal('0.01'))

        if pct is None and precio_d is not None and precio_regular and precio_regular > 0:
            pct = (((precio_regular - precio_d) / precio_regular) * Decimal('100')).quantize(Decimal('0.01'))
        elif precio_d is None and pct is not None and precio_regular is not None:
            precio_d = (precio_regular * (Decimal('1') - pct / Decimal('100'))).quantize(Decimal('0.01'))

        if pct is None or pct <= Decimal('0.00') or pct >= Decimal('100.00'):
            continue

        etiqueta = 'Descuento Especial'
        es_pub = False
        for nombre_cat, flag_pub, regex_cat in patrones_categorias:
            if re.search(regex_cat, frag_l, re.IGNORECASE):
                etiqueta = nombre_cat
                es_pub = flag_pub and not publico_asignado
                break

        if any(d.nombre_beneficio == etiqueta for d in encontrados):
            continue

        if es_pub:
            publico_asignado = True

        encontrados.append(
            DescuentoDTO(
                nombre_beneficio=etiqueta,
                porcentaje=pct,
                precio_con_descuento=precio_d,
                es_publico_general=es_pub,
            )
        )

    return encontrados


def determinar_estado_cohorte(
    fecha_inicio: date | None,
    fecha_fin: date | None = None,
    fecha_referencia: date | None = None,
) -> Literal['POR_ANUNCIAR', 'PROXIMA', 'ABIERTA', 'CERRADA', 'FINALIZADA']:
    if fecha_inicio is None:
        return 'POR_ANUNCIAR'
    hoy = fecha_referencia or timezone.localdate()
    if fecha_fin and fecha_fin < hoy:
        return 'FINALIZADA'
    if fecha_inicio < hoy:
        return 'CERRADA'
    if (fecha_inicio - hoy).days <= 30:
        return 'PROXIMA'
    return 'ABIERTA'


def generar_hash_identidad(
    institucion_slug: str,
    slug_curso: str,
    modalidad: str,
    fecha_inicio: date | None,
    url_origen: str,
    horarios: list[HorarioDTO],
) -> str:
    """
    Genera un SHA-256 determinista a partir de curso + modalidad + fecha_inicio/url/horarios
    para evitar duplicados en re-extracciones.
    """
    fecha_str = fecha_inicio.isoformat() if fecha_inicio else 'POR_ANUNCIAR'
    horario_firma = ','.join(
        f"{h.dia_semana}:{h.hora_inicio or ''}-{h.hora_fin or ''}" for h in horarios
    )
    # En PUCP cada edición tiene su propia URL; en Cibertec múltiples cohortes comparten URL y varían por fecha/horario
    url_norm = url_origen.rstrip('/').lower()
    semilla = f"{institucion_slug.lower()}|{slug_curso}|{modalidad.lower()}|{fecha_str}|{horario_firma}|{url_norm}"
    return hashlib.sha256(semilla.encode('utf-8')).hexdigest()


def calcular_fecha_fin_estimada(
    fecha_inicio: date | None,
    fecha_fin: date | None,
    duracion_semanas: int | None,
) -> date | None:
    if fecha_fin:
        return fecha_fin
    if fecha_inicio and duracion_semanas and duracion_semanas > 0:
        return fecha_inicio + timedelta(days=duracion_semanas * 7)
    return None
