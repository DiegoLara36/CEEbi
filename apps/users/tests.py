from django.conf import settings
from django.test import TestCase
from django.urls import reverse

from apps.scraping.engine.notifier import obtener_destinatarios_notificacion_activos
from apps.users.models import Usuario


class PanelAdministrativoTests(TestCase):
    def setUp(self):
        self.admin = Usuario.objects.get(username='admin')
        self.operador = Usuario.objects.get(username='operador')

    def test_acceso_protegido_panel_administrativo(self):
        # 1. Usuario anónimo es redirigido al login
        resp_anon = self.client.get(reverse('users:administracion'))
        self.assertEqual(resp_anon.status_code, 302)
        self.assertIn(reverse('users:login'), resp_anon['Location'])

        resp_panel_alias = self.client.get(reverse('panel_administracion'))
        self.assertEqual(resp_panel_alias.status_code, 302)

        # 2. Rol no-administrador (Operador) recibe 403 Forbidden
        self.client.force_login(self.operador)
        resp_op = self.client.get(reverse('users:administracion'))
        self.assertEqual(resp_op.status_code, 403)
        self.client.logout()

    def test_login_por_usuario_o_correo_y_logout(self):
        # La contraseña inicial debe estar almacenada mediante hash seguro PBKDF2
        self.assertTrue(self.admin.password.startswith('pbkdf2_sha256$'))

        # Credenciales inválidas rechazadas
        resp_bad = self.client.post(
            reverse('users:login'),
            {'username': 'admin', 'password': 'ClaveIncorrecta999'},
        )
        self.assertEqual(resp_bad.status_code, 200)
        self.assertContains(resp_bad, 'Credenciales inválidas')

        # Inicio de sesión con nombre de usuario
        resp_ok_user = self.client.post(
            reverse('users:login'),
            {'username': 'admin', 'password': 'CeeAdmin2026!'},
        )
        self.assertEqual(resp_ok_user.status_code, 302)
        self.assertEqual(resp_ok_user['Location'], reverse('users:administracion'))

        resp_panel = self.client.get(reverse('users:administracion'))
        self.assertEqual(resp_panel.status_code, 200)
        # No debe exponer la contraseña SMTP del .env en el HTML
        if settings.EMAIL_APP_PASSWORD:
            self.assertNotContains(resp_panel, settings.EMAIL_APP_PASSWORD)

        # Cierre de sesión
        resp_logout = self.client.post(reverse('users:logout'))
        self.assertEqual(resp_logout.status_code, 302)
        resp_post_logout = self.client.get(reverse('users:administracion'))
        self.assertEqual(resp_post_logout.status_code, 302)

        # Inicio de sesión usando correo electrónico del administrador
        resp_ok_email = self.client.post(
            reverse('users:login'),
            {'username': 'admin@cee.edu.pe', 'password': 'CeeAdmin2026!'},
        )
        self.assertEqual(resp_ok_email.status_code, 302)

    def test_crud_completo_y_toggle_destinatarios(self):
        self.client.force_login(self.admin)

        # 1. Registrar nuevo destinatario de notificaciones (sin contraseña de login)
        resp_crear = self.client.post(
            reverse('users:crear_usuario'),
            {
                'first_name': 'Carlos',
                'last_name': 'Mendoza',
                'email': 'carlos.mendoza@ejemplo.pe',
                'username': '',
                'rol': Usuario.Rol.DESTINATARIO,
                'password': '',
                'recibe_notificaciones': 'on',
                'is_active': 'on',
            },
        )
        self.assertEqual(resp_crear.status_code, 302)
        dest = Usuario.objects.get(email='carlos.mendoza@ejemplo.pe')
        self.assertTrue(dest.es_destinatario_activo)
        self.assertFalse(dest.has_usable_password())
        self.assertIn('carlos.mendoza@ejemplo.pe', obtener_destinatarios_notificacion_activos())

        # 2. Registrar un usuario Operador con contraseña hasheada
        resp_crear_op = self.client.post(
            reverse('users:crear_usuario'),
            {
                'first_name': 'Lucía',
                'last_name': 'Rojas',
                'email': 'lucia.rojas@ejemplo.pe',
                'username': 'lucia_op',
                'rol': Usuario.Rol.OPERADOR,
                'password': 'LuciaPassword2026!',
                'recibe_notificaciones': 'on',
                'is_active': 'on',
            },
        )
        self.assertEqual(resp_crear_op.status_code, 302)
        u_lucia = Usuario.objects.get(username='lucia_op')
        self.assertTrue(u_lucia.check_password('LuciaPassword2026!'))
        self.assertTrue(u_lucia.password.startswith('pbkdf2_sha256$'))

        # 3. Editar datos del destinatario
        resp_editar = self.client.post(
            reverse('users:editar_usuario', args=[dest.id]),
            {
                'first_name': 'Carlos Alberto',
                'last_name': 'Mendoza Ruiz',
                'email': 'carlos.ruiz@ejemplo.pe',
                'username': dest.username,
                'rol': Usuario.Rol.DESTINATARIO,
                'nueva_password': '',
                'recibe_notificaciones': 'on',
                'is_active': 'on',
            },
        )
        self.assertEqual(resp_editar.status_code, 302)
        dest.refresh_from_db()
        self.assertEqual(dest.first_name, 'Carlos Alberto')
        self.assertEqual(dest.email, 'carlos.ruiz@ejemplo.pe')

        # 4. Desactivar y reactivar notificaciones del destinatario
        resp_off = self.client.post(reverse('users:toggle_destinatario', args=[dest.id]))
        self.assertEqual(resp_off.status_code, 302)
        dest.refresh_from_db()
        self.assertFalse(dest.es_destinatario_activo)
        self.assertNotIn('carlos.ruiz@ejemplo.pe', obtener_destinatarios_notificacion_activos())

        resp_on = self.client.post(reverse('users:toggle_destinatario', args=[dest.id]))
        self.assertEqual(resp_on.status_code, 302)
        dest.refresh_from_db()
        self.assertTrue(dest.es_destinatario_activo)
        self.assertIn('carlos.ruiz@ejemplo.pe', obtener_destinatarios_notificacion_activos())

        # 5. Eliminar destinatario y verificar protección contra auto-eliminación del admin
        resp_self_del = self.client.post(reverse('users:eliminar_usuario', args=[self.admin.id]))
        self.assertEqual(resp_self_del.status_code, 302)
        self.assertTrue(Usuario.objects.filter(pk=self.admin.id).exists())

        resp_del = self.client.post(reverse('users:eliminar_usuario', args=[dest.id]))
        self.assertEqual(resp_del.status_code, 302)
        self.assertFalse(Usuario.objects.filter(pk=dest.id).exists())
