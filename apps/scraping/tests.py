from datetime import date
from decimal import Decimal
from unittest.mock import patch

from django.conf import settings
from django.core import mail
from django.test import TestCase

from apps.catalog.models import Cohorte, Contenido, Curso, Institucion
from apps.scraping.engine.contracts import (
    CategoriaDTO,
    CohorteDTO,
    ContenidoDTO,
    CursoExtraidoDTO,
    DescuentoDTO,
    HorarioDTO,
    IncidenciaDTO,
)
from apps.scraping.engine.normalizer import (
    generar_hash_identidad,
    generar_slug_curso,
    normalizar_modalidad,
    normalizar_nombre_curso,
    parsear_descuento_upc,
    parsear_descuentos_pucp,
    parsear_duracion,
    parsear_fecha_es,
    parsear_horarios,
    parsear_precio,
    parsear_rango_fechas_pucp,
)
from apps.scraping.engine.notifier import (
    notificar_incidencia_desarrolladores,
    notificar_resumen_extraccion,
    obtener_destinatarios_notificacion_activos,
)
from apps.scraping.engine.persistence import ejecutar_pipeline_scraping, persistir_curso_dto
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

    def test_normalizacion_y_persistencia_upc_con_brochure(self):
        upc = Institucion.objects.get(slug='upc')
        self.assertTrue(upc.activa)

        # Casos específicos del catálogo UPC (meses, 'Inicio A Tu Ritmo', modalidad mixta)
        horas, semanas = parsear_duracion('4 meses (22 hrs.)')
        self.assertEqual(horas, 22)
        self.assertEqual(semanas, 16)
        self.assertIsNone(parsear_fecha_es('Inicio A Tu Ritmo'))
        self.assertEqual(normalizar_modalidad('Presencial / Virtual'), 'Semipresencial')
        self.assertEqual(normalizar_modalidad('Virtual asíncrono'), 'Virtual')

        descs_upc = parsear_descuento_upc('35% de Dscto', Decimal('1900.00'), Decimal('1235.00'))
        self.assertEqual(len(descs_upc), 1)
        self.assertEqual(descs_upc[0].porcentaje, Decimal('35.00'))
        self.assertTrue(descs_upc[0].es_publico_general)

        ejec = EjecucionScraping.objects.create(
            alcance=EjecucionScraping.Alcance.UPC,
            tipo_ejecucion=EjecucionScraping.TipoEjecucion.MANUAL,
            estado=EjecucionScraping.EstadoEjecucion.COMPLETADO,
        )
        url_curso = 'https://educacioncontinua.upc.edu.pe/cursos-de-especializacion/derecho/legislacion-laboral/'
        url_brochure = 'https://educacioncontinua.upc.edu.pe/api/brochures/f53242e8-8ae6-425f-adff-15428560185c?index=0'
        slug = generar_slug_curso('Legislación laboral')
        horarios = parsear_horarios('Viernes de 6:30 p.m. a 10:30 p.m.')

        dto_upc = CursoExtraidoDTO(
            institucion_slug='upc',
            nombre_original='Legislación laboral',
            nombre_limpio='Legislación laboral',
            slug_normalizado=slug,
            estado_publicacion='PUBLICADO',
            categorias=[CategoriaDTO(nombre='Derecho', padre='Cursos De Especialización')],
            contenidos=[
                ContenidoDTO(orden=1, titulo_modulo='Contratación laboral', descripcion='- Contratos'),
                ContenidoDTO(orden=2, titulo_modulo='Extinción del vínculo', descripcion='- Liquidación'),
            ],
            cohortes=[
                CohorteDTO(
                    modalidad='Virtual',
                    hash_identidad=generar_hash_identidad(
                        'upc', slug, 'Virtual', date(2027, 2, 12), url_curso, horarios
                    ),
                    url_origen=url_curso,
                    url_brochure=url_brochure,
                    fecha_inicio=date(2027, 2, 12),
                    duracion_horas=24,
                    duracion_semanas=6,
                    precio_regular=Decimal('1900.00'),
                    tipo_certificacion='CERTIFICADO',
                    nombre_certificacion='Certificado de EPG | UPC',
                    estado_cohorte='ABIERTA',
                    horarios=horarios,
                    descuentos=descs_upc,
                )
            ],
        )
        n_coh = persistir_curso_dto(dto_upc, ejecucion=ejec, institucion=upc)
        self.assertEqual(n_coh, 1)
        curso_db = Curso.objects.get(institucion=upc, slug_normalizado=slug)
        coh_db = curso_db.cohortes.first()
        self.assertEqual(coh_db.url_brochure, url_brochure)
        self.assertEqual(Contenido.objects.filter(curso=curso_db).count(), 2)
        self.assertEqual(coh_db.horarios.count(), 1)
        self.assertEqual(coh_db.descuentos.count(), 1)

    def test_notificacion_fin_extraccion_solo_a_destinatarios_activos_y_con_errores(self):
        # Limpiar destinatarios previos de semilla para aislar la prueba
        Usuario.objects.update(recibe_notificaciones=False)

        u_activo = Usuario.objects.create_user(
            username='dest_activo',
            email='activo@ejemplo.pe',
            password='PasswordSegura123!',
            rol=Usuario.Rol.DESTINATARIO,
            recibe_notificaciones=True,
            is_active=True,
        )
        Usuario.objects.create_user(
            username='dest_inactivo_notif',
            email='pausado@ejemplo.pe',
            password='PasswordSegura123!',
            rol=Usuario.Rol.DESTINATARIO,
            recibe_notificaciones=False,
            is_active=True,
        )
        Usuario.objects.create_user(
            username='dest_cuenta_inactiva',
            email='deshabilitado@ejemplo.pe',
            password='PasswordSegura123!',
            rol=Usuario.Rol.DESTINATARIO,
            recibe_notificaciones=True,
            is_active=False,
        )

        activos = obtener_destinatarios_notificacion_activos()
        self.assertEqual(activos, [u_activo.email])

        # Verificar que las variables del .env alimentan la configuración de correo sin exponer credenciales en código
        self.assertTrue(bool(settings.DEFAULT_FROM_EMAIL))
        self.assertIn('default', settings.MAILERS)

        url_c = 'https://educacioncontinua.upc.edu.pe/cursos-de-especializacion/derecho/legislacion-laboral/'
        slug = 'legislacion-laboral'
        dto_fake = CursoExtraidoDTO(
            institucion_slug='upc',
            nombre_original='Legislación laboral',
            nombre_limpio='Legislación laboral',
            slug_normalizado=slug,
            estado_publicacion='PUBLICADO',
            cohortes=[
                CohorteDTO(
                    modalidad='Virtual',
                    hash_identidad=generar_hash_identidad('upc', slug, 'Virtual', date(2027, 2, 12), url_c, []),
                    url_origen=url_c,
                    url_brochure='https://educacioncontinua.upc.edu.pe/api/brochures/test-id?index=0',
                    fecha_inicio=date(2027, 2, 12),
                    duracion_horas=24,
                    precio_regular=Decimal('1900.00'),
                    estado_cohorte='ABIERTA',
                )
            ],
        )
        inc_fake = IncidenciaDTO(
            institucion_slug='upc',
            url_afectada='https://educacioncontinua.upc.edu.pe/cursos/roto/',
            mensaje_error='Timeout al cargar detalle de curso',
        )

        # 1. Extracción parcial (con curso extraído + incidencia) -> debe enviar a activo@ejemplo.pe únicamente
        with patch(
            'apps.scraping.institutions.upc.scraper.UpcScraper.extraer',
            return_value=([dto_fake], [inc_fake]),
        ):
            res = ejecutar_pipeline_scraping(source='upc', limit=2, dry_run=False)

        self.assertEqual(res.estado_final, EjecucionScraping.EstadoEjecucion.PARCIAL)
        self.assertEqual(res.cursos_validados, 1)
        self.assertEqual(res.incidencias_registradas, 1)
        self.assertEqual(len(mail.outbox), 1)

        mensaje = mail.outbox[0]
        self.assertEqual(mensaje.to, ['activo@ejemplo.pe'])
        self.assertNotIn('pausado@ejemplo.pe', mensaje.to)
        self.assertNotIn('deshabilitado@ejemplo.pe', mensaje.to)
        self.assertIn('UPC', mensaje.subject)
        self.assertIn('PARCIAL', mensaje.subject)
        self.assertIn('Timeout al cargar detalle de curso', mensaje.body)
        self.assertIn('Cursos procesados      : 1', mensaje.body)

        # 2. Resiliencia ante fallo del servidor SMTP: el scraping NO debe fallar si falla el correo
        with patch(
            'apps.scraping.institutions.upc.scraper.UpcScraper.extraer',
            return_value=([dto_fake], []),
        ), patch(
            'django.core.mail.EmailMultiAlternatives.send',
            side_effect=RuntimeError('SMTP connection refused'),
        ):
            res_resiliente = ejecutar_pipeline_scraping(source='upc', limit=1, dry_run=False)

        self.assertEqual(res_resiliente.estado_final, EjecucionScraping.EstadoEjecucion.COMPLETADO)
        self.assertEqual(res_resiliente.cursos_validados, 1)
        self.assertEqual(res_resiliente.notificaciones_enviadas, 0)
