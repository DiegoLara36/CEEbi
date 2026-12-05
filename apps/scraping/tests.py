from datetime import date
from decimal import Decimal

from django.core import mail
from django.test import TestCase

from apps.catalog.models import Cohorte, Curso, Institucion
from apps.scraping.engine.contracts import (
    CategoriaDTO,
    CohorteDTO,
    CursoExtraidoDTO,
    DescuentoDTO,
)
from apps.scraping.engine.normalizer import (
    generar_hash_identidad,
    generar_slug_curso,
    normalizar_nombre_curso,
    parsear_descuentos_pucp,
    parsear_duracion,
    parsear_horarios,
    parsear_precio,
    parsear_rango_fechas_pucp,
)
from apps.scraping.engine.notifier import notificar_incidencia_desarrolladores
from apps.scraping.engine.persistence import persistir_curso_dto
from apps.scraping.models import EjecucionScraping, IncidenciaScraping
from apps.users.models import Usuario


class ScrapingEngineTests(TestCase):
    def setUp(self):
        self.pucp = Institucion.objects.get(slug='pucp')

    def test_normalizar_nombre_curso_pucp_elimina_prefijo(self):
        self.assertEqual(
            normalizar_nombre_curso('CURSO DE Planeamiento Financiero', 'pucp'),
            'Planeamiento Financiero',
        )
        self.assertEqual(
            normalizar_nombre_curso('curso de Power BI Essentials', 'pucp'),
            'Power BI Essentials',
        )
        self.assertEqual(parsear_precio('S/ 1900'), Decimal('1900.00'))
        self.assertEqual(parsear_precio('S/ 1,543.75'), Decimal('1543.75'))
        descs = parsear_descuentos_pucp(
            'S/ 1900 ; Dscto especial por preventa exclusiva',
            Decimal('1900.00'),
        )
        self.assertEqual(descs, [])

    def test_parseo_fechas_cruce_anio_y_horarios(self):
        ini, fin = parsear_rango_fechas_pucp(
            '14 de diciembre',
            '15 de febrero de 2027',
            fecha_referencia=date(2026, 12, 5),
        )
        self.assertEqual(ini, date(2026, 12, 14))
        self.assertEqual(fin, date(2027, 2, 15))

        horas, semanas = parsear_duracion('3 semanas (40 hrs.)')
        self.assertEqual(horas, 40)
        self.assertEqual(semanas, 3)

        horarios = parsear_horarios('Lunes, Miércoles y Viernes de 7:00 p.m. a 10:00 p.m.')
        self.assertEqual(len(horarios), 3)
        self.assertEqual(horarios[0].dia_semana, 'Lunes')
        self.assertEqual(horarios[0].hora_inicio.hour, 19)
        self.assertEqual(horarios[0].hora_fin.hour, 22)

    def test_regla_proximamente_actualiza_cohorte_sin_duplicar(self):
        ejec1 = EjecucionScraping.objects.create(
            alcance=EjecucionScraping.Alcance.PUCP,
            tipo_ejecucion=EjecucionScraping.TipoEjecucion.PRUEBA,
            estado=EjecucionScraping.EstadoEjecucion.COMPLETADO,
        )
        url = 'https://educacioncontinua.pucp.edu.pe/cursos/finanzas-corporativas/'
        slug = generar_slug_curso('Finanzas Corporativas')

        dto_prox = CursoExtraidoDTO(
            institucion_slug='pucp',
            nombre_original='Curso de Finanzas Corporativas',
            nombre_limpio='Finanzas Corporativas',
            slug_normalizado=slug,
            estado_publicacion='PROXIMAMENTE',
            categorias=[CategoriaDTO(nombre='Contabilidad y Finanzas')],
            cohortes=[
                CohorteDTO(
                    modalidad='Virtual',
                    hash_identidad=generar_hash_identidad('pucp', slug, 'Virtual', None, url, []),
                    url_origen=url,
                    fecha_inicio=None,
                    duracion_horas=24,
                    precio_regular=Decimal('600.00'),
                    estado_cohorte='POR_ANUNCIAR',
                )
            ],
        )
        persistir_curso_dto(dto_prox, ejecucion=ejec1, institucion=self.pucp)
        self.assertEqual(Cohorte.objects.count(), 1)

        ejec2 = EjecucionScraping.objects.create(
            alcance=EjecucionScraping.Alcance.PUCP,
            tipo_ejecucion=EjecucionScraping.TipoEjecucion.PROGRAMADA,
            estado=EjecucionScraping.EstadoEjecucion.COMPLETADO,
        )
        nueva_fecha = date(2027, 2, 10)
        dto_pub = CursoExtraidoDTO(
            institucion_slug='pucp',
            nombre_original='Curso de Finanzas Corporativas',
            nombre_limpio='Finanzas Corporativas',
            slug_normalizado=slug,
            estado_publicacion='PUBLICADO',
            categorias=[CategoriaDTO(nombre='Contabilidad y Finanzas')],
            cohortes=[
                CohorteDTO(
                    modalidad='Virtual',
                    hash_identidad=generar_hash_identidad(
                        'pucp', slug, 'Virtual', nueva_fecha, url, []
                    ),
                    url_origen=url,
                    fecha_inicio=nueva_fecha,
                    duracion_horas=24,
                    precio_regular=Decimal('600.00'),
                    estado_cohorte='ABIERTA',
                    descuentos=[
                        DescuentoDTO(
                            nombre_beneficio='Pronto Pago',
                            porcentaje=Decimal('10.00'),
                            precio_con_descuento=Decimal('540.00'),
                            es_publico_general=True,
                        ),
                        DescuentoDTO(
                            nombre_beneficio='Segundo Público',
                            porcentaje=Decimal('5.00'),
                            precio_con_descuento=Decimal('570.00'),
                            es_publico_general=True,
                        ),
                    ],
                )
            ],
        )
        persistir_curso_dto(dto_pub, ejecucion=ejec2, institucion=self.pucp)

        # No debe haberse duplicado la cohorte; debe haberse actualizado y tener 2 observaciones históricas
        self.assertEqual(Curso.objects.count(), 1)
        self.assertEqual(Cohorte.objects.count(), 1)
        coh = Cohorte.objects.first()
        self.assertEqual(coh.fecha_inicio, nueva_fecha)
        self.assertEqual(coh.observaciones.count(), 2)
        self.assertEqual(coh.descuentos.filter(es_publico_general=True).count(), 1)

    def test_alertas_correo_solo_fuera_de_prueba(self):
        Usuario.objects.create_user(
            username='dev1',
            email='dev1@cee.edu.pe',
            password='secret',
            rol=Usuario.Rol.DESARROLLADOR,
        )

        ejec_prueba = EjecucionScraping.objects.create(
            alcance=EjecucionScraping.Alcance.PUCP,
            tipo_ejecucion=EjecucionScraping.TipoEjecucion.PRUEBA,
            estado=EjecucionScraping.EstadoEjecucion.PARCIAL,
        )
        inc_prueba = IncidenciaScraping.objects.create(
            ejecucion=ejec_prueba,
            institucion=self.pucp,
            url_afectada='https://educacioncontinua.pucp.edu.pe/cursos/test/',
            mensaje_error='404 Not Found',
        )
        notificar_incidencia_desarrolladores(inc_prueba)
        self.assertEqual(len(mail.outbox), 0)

        ejec_prod = EjecucionScraping.objects.create(
            alcance=EjecucionScraping.Alcance.PUCP,
            tipo_ejecucion=EjecucionScraping.TipoEjecucion.PROGRAMADA,
            estado=EjecucionScraping.EstadoEjecucion.PARCIAL,
        )
        inc_prod = IncidenciaScraping.objects.create(
            ejecucion=ejec_prod,
            institucion=self.pucp,
            url_afectada='https://educacioncontinua.pucp.edu.pe/cursos/test/',
            mensaje_error='Selector roto',
        )
        notificar_incidencia_desarrolladores(inc_prod)
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn('dev1@cee.edu.pe', mail.outbox[0].recipients())
