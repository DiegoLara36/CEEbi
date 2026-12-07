from datetime import date
from decimal import Decimal

from django.test import TestCase
from django.urls import reverse

from apps.catalog.models import Cohorte, Curso, Descuento, Institucion, Modalidad
from apps.scraping.models import EjecucionScraping, ObservacionCohorte
from apps.users.models import Usuario


class AnalyticsDashboardsTests(TestCase):
    def setUp(self):
        self.pucp = Institucion.objects.get(slug='pucp')
        self.cibertec = Institucion.objects.get(slug='cibertec')
        self.virtual = Modalidad.objects.get(slug='virtual')

        self.curso_pucp = Curso.objects.create(
            institucion=self.pucp,
            nombre_limpio='Power BI Essentials',
            slug_normalizado='power-bi-essentials',
            estado_publicacion='PUBLICADO',
        )
        self.coh_pucp = Cohorte.objects.create(
            curso=self.curso_pucp,
            modalidad=self.virtual,
            hash_identidad='a' * 64,
            url_origen='https://educacioncontinua.pucp.edu.pe/cursos/power-bi-essentials/',
            fecha_inicio=date(2027, 1, 15),
            fecha_fin=date(2027, 2, 15),
            duracion_horas=24,
            duracion_semanas=4,
            precio_regular=Decimal('600.00'),
            tipo_certificacion='CERTIFICADO',
            estado_cohorte='ABIERTA',
        )
        Descuento.objects.create(
            cohorte=self.coh_pucp,
            nombre_beneficio='Pronto Pago',
            porcentaje=Decimal('10.00'),
            precio_con_descuento=Decimal('540.00'),
            es_publico_general=True,
        )
        Descuento.objects.create(
            cohorte=self.coh_pucp,
            nombre_beneficio='Comunidad PUCP',
            porcentaje=Decimal('20.00'),
            precio_con_descuento=Decimal('480.00'),
            es_publico_general=False,
        )

        self.curso_cib = Curso.objects.create(
            institucion=self.cibertec,
            nombre_limpio='POWER BI INTERMEDIO',
            slug_normalizado='power-bi-intermedio',
            estado_publicacion='PUBLICADO',
        )
        self.coh_cib = Cohorte.objects.create(
            curso=self.curso_cib,
            modalidad=self.virtual,
            hash_identidad='b' * 64,
            url_origen='https://educacioncontinua.cibertec.edu.pe/cursos-cortos/tecnologia/power-bi-intermedio/',
            fecha_inicio=date(2027, 1, 18),
            fecha_fin=date(2027, 2, 8),
            duracion_horas=40,
            duracion_semanas=3,
            precio_regular=Decimal('970.00'),
            tipo_certificacion='CERTIFICADO',
            estado_cohorte='ABIERTA',
        )
        Descuento.objects.create(
            cohorte=self.coh_cib,
            nombre_beneficio='Público general',
            porcentaje=Decimal('30.00'),
            precio_con_descuento=Decimal('679.00'),
            es_publico_general=True,
        )

        ejec = EjecucionScraping.objects.create(
            alcance='TODAS',
            tipo_ejecucion='PRUEBA',
            estado='COMPLETADO',
        )
        ObservacionCohorte.objects.create(
            ejecucion=ejec,
            cohorte=self.coh_pucp,
            precio_regular_obs=Decimal('600.00'),
            precio_publico_desc_obs=Decimal('540.00'),
            costo_hora_obs=Decimal('22.50'),
            estado_observado='ABIERTA',
        )
        ObservacionCohorte.objects.create(
            ejecucion=ejec,
            cohorte=self.coh_cib,
            precio_regular_obs=Decimal('970.00'),
            precio_publico_desc_obs=Decimal('679.00'),
            costo_hora_obs=Decimal('16.98'),
            estado_observado='ABIERTA',
        )

    def test_acceso_publico_dashboards_sin_login(self):
        resp = self.client.get(reverse('analytics:home'))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'Iniciar sesión')
        self.assertContains(resp, 'Panorama del Mercado')

    def test_api_mercado_sin_duplicacion_por_descuentos(self):
        resp = self.client.get(reverse('analytics:api_mercado'))
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertEqual(data['kpis']['total_cursos'], 2)
        self.assertEqual(len(data['scatter']), 2)

        resp_reg = self.client.get(reverse('analytics:api_mercado'), {'tipo_precio': 'regular'})
        data_reg = resp_reg.json()
        self.assertEqual(data_reg['kpis']['modo_precio'], 'regular')
        self.assertGreater(data_reg['kpis']['precio_promedio'], data['kpis']['precio_promedio'])

    def test_api_ficha_curso_y_benchmarking(self):
        resp_ficha = self.client.get(
            reverse('analytics:api_ficha_curso', args=[self.curso_pucp.id])
        )
        self.assertEqual(resp_ficha.status_code, 200)
        ficha = resp_ficha.json()
        self.assertEqual(len(ficha['descuentos_especiales']), 2)
        self.assertEqual(len(ficha['historial']), 1)

        resp_bench = self.client.get(
            reverse('analytics:api_benchmarking'),
            {'curso_a': self.curso_pucp.id, 'curso_b': self.curso_cib.id},
        )
        self.assertEqual(resp_bench.status_code, 200)
        bench = resp_bench.json()
        self.assertIn('costo_hora_delta_pct', bench['brechas'])

    def test_panel_operaciones_requiere_login_y_rol_operador(self):
        resp_anon = self.client.get(reverse('users:operaciones'))
        self.assertEqual(resp_anon.status_code, 302)

        op = Usuario.objects.get(username='operador')
        self.client.force_login(op)
        resp_op = self.client.get(reverse('users:operaciones'))
        self.assertEqual(resp_op.status_code, 200)
        self.assertContains(resp_op, 'UPC')

    def test_integracion_upc_en_vistas_bi_y_api(self):
        upc = Institucion.objects.get(slug='upc')
        curso_upc = Curso.objects.create(
            institucion=upc,
            nombre_limpio='Trade Marketing',
            slug_normalizado='trade-marketing',
            estado_publicacion='PUBLICADO',
        )
        Cohorte.objects.create(
            curso=curso_upc,
            modalidad=self.virtual,
            hash_identidad='c' * 64,
            url_origen='https://educacioncontinua.upc.edu.pe/cursos-de-especializacion/marketing/trade-marketing/',
            url_brochure='https://educacioncontinua.upc.edu.pe/api/brochures/0afe4f25?index=0',
            fecha_inicio=date(2027, 2, 15),
            fecha_fin=date(2027, 3, 29),
            duracion_horas=24,
            duracion_semanas=6,
            precio_regular=Decimal('1900.00'),
            tipo_certificacion='CERTIFICADO',
            estado_cohorte='ABIERTA',
        )

        resp_all = self.client.get(reverse('analytics:api_mercado'))
        self.assertEqual(resp_all.status_code, 200)
        data_all = resp_all.json()
        self.assertEqual(data_all['kpis']['total_cursos'], 3)
        self.assertEqual(data_all['kpis']['cursos_upc'], 1)

        resp_upc = self.client.get(reverse('analytics:api_mercado'), {'institucion': 'upc'})
        self.assertEqual(resp_upc.status_code, 200)
        self.assertEqual(resp_upc.json()['kpis']['total_cursos'], 1)

        resp_ficha = self.client.get(reverse('analytics:api_ficha_curso', args=[curso_upc.id]))
        self.assertEqual(resp_ficha.status_code, 200)
        self.assertEqual(
            resp_ficha.json()['kpis']['url_brochure'],
            'https://educacioncontinua.upc.edu.pe/api/brochures/0afe4f25?index=0',
        )
