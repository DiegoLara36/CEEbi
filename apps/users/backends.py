"""
Backend de autenticación que permite iniciar sesión utilizando indistintamente
el nombre de usuario (username) o el correo electrónico (email).
"""
from django.contrib.auth import get_user_model
from django.contrib.auth.backends import ModelBackend
from django.db.models import Q

Usuario = get_user_model()


class EmailOrUsernameModelBackend(ModelBackend):
    def authenticate(self, request, username=None, password=None, **kwargs):
        identificador = (username or kwargs.get(Usuario.USERNAME_FIELD) or '').strip()
        if not identificador or password is None:
            return None

        usuario = (
            Usuario.objects.filter(
                Q(username__iexact=identificador) | Q(email__iexact=identificador)
            )
            .order_by('id')
            .first()
        )
        if usuario is None:
            # Ejecutar hash dummy para mitigar ataques de temporización
            Usuario().set_password(password)
            return None

        if usuario.check_password(password) and self.user_can_authenticate(usuario):
            return usuario
        return None
