"""
Formularios de autenticación y gestión administrativa de usuarios y destinatarios
de notificaciones por correo electrónico.
"""
import re

from django import forms
from django.conf import settings
from django.contrib.auth.forms import AuthenticationForm
from django.contrib.auth.validators import UnicodeUsernameValidator

from .models import Usuario

username_validator = UnicodeUsernameValidator()


def _generar_username_unico(email: str, excluir_pk: int | None = None) -> str:
    prefijo = re.sub(r'[^a-z0-9_.-]', '_', email.split('@')[0].lower()).strip('_.-') or 'usuario'
    candidato = prefijo[:140]
    sufijo = 1
    qs = Usuario.objects.all()
    if excluir_pk is not None:
        qs = qs.exclude(pk=excluir_pk)
    while qs.filter(username__iexact=candidato).exists():
        sufijo += 1
        candidato = f"{prefijo[:130]}_{sufijo}"
    return candidato


def _validar_no_credencial_smtp(email: str, password: str) -> None:
    """
    Impide reutilizar las credenciales de la cuenta remitente SMTP (.env)
    como contraseña de acceso al panel administrativo.
    """
    if not password:
        return
    smtp_pwd = getattr(settings, 'EMAIL_APP_PASSWORD', '') or ''
    if smtp_pwd and password.replace(' ', '').strip() == smtp_pwd:
        raise forms.ValidationError(
            'Por seguridad, no se permite utilizar la contraseña de la cuenta remitente de correo como clave de acceso.'
        )
    smtp_addr = (getattr(settings, 'EMAIL_SENDER_ADDRESS', '') or '').lower()
    if smtp_addr and email.lower() == smtp_addr and smtp_pwd and password.strip() == smtp_pwd:
        raise forms.ValidationError(
            'No se permite utilizar las credenciales del correo remitente para acceder al panel.'
        )


class EmailOrUsernameAuthenticationForm(AuthenticationForm):
    username = forms.CharField(
        label='Usuario o correo electrónico',
        max_length=254,
        widget=forms.TextInput(
            attrs={
                'autofocus': True,
                'placeholder': 'Ej. admin o admin@cee.edu.pe',
                'autocomplete': 'username',
            }
        ),
    )
    password = forms.CharField(
        label='Contraseña',
        strip=False,
        widget=forms.PasswordInput(
            attrs={
                'placeholder': '••••••••••••',
                'autocomplete': 'current-password',
            }
        ),
    )


class UsuarioDestinatarioCreateForm(forms.Form):
    first_name = forms.CharField(
        label='Nombres',
        max_length=150,
        required=True,
    )
    last_name = forms.CharField(
        label='Apellidos',
        max_length=150,
        required=False,
    )
    email = forms.EmailField(
        label='Correo electrónico',
        max_length=254,
        required=True,
    )
    username = forms.CharField(
        label='Usuario (opcional para destinatarios)',
        max_length=150,
        required=False,
    )
    rol = forms.ChoiceField(
        label='Rol en el sistema',
        choices=Usuario.Rol.choices,
        initial=Usuario.Rol.DESTINATARIO,
    )
    password = forms.CharField(
        label='Contraseña (requerida si tendrá acceso al panel)',
        required=False,
        strip=False,
        widget=forms.PasswordInput(render_value=False),
    )
    recibe_notificaciones = forms.BooleanField(
        label='Recibe notificaciones de extracción',
        required=False,
        initial=True,
    )
    is_active = forms.BooleanField(
        label='Cuenta activa',
        required=False,
        initial=True,
    )

    def clean_first_name(self) -> str:
        val = (self.cleaned_data.get('first_name') or '').strip()
        if len(val) < 2:
            raise forms.ValidationError('Ingresa un nombre válido (mínimo 2 caracteres).')
        return val

    def clean_last_name(self) -> str:
        return (self.cleaned_data.get('last_name') or '').strip()

    def clean_email(self) -> str:
        email = (self.cleaned_data.get('email') or '').strip().lower()
        if Usuario.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError('Ya existe un usuario o destinatario registrado con este correo electrónico.')
        return email

    def clean_username(self) -> str:
        uname = (self.cleaned_data.get('username') or '').strip()
        if uname:
            username_validator(uname)
            if Usuario.objects.filter(username__iexact=uname).exists():
                raise forms.ValidationError('Este nombre de usuario ya está en uso.')
        return uname

    def clean(self):
        cleaned = super().clean()
        email = cleaned.get('email') or ''
        rol = cleaned.get('rol') or Usuario.Rol.DESTINATARIO
        pwd = cleaned.get('password') or ''
        uname = cleaned.get('username') or ''

        if not uname and email:
            cleaned['username'] = _generar_username_unico(email)

        if rol != Usuario.Rol.DESTINATARIO and not pwd:
            self.add_error(
                'password',
                'Debes asignar una contraseña segura para roles con acceso al sistema (mínimo 8 caracteres).',
            )
        if pwd and len(pwd) < 8:
            self.add_error('password', 'La contraseña debe tener al menos 8 caracteres.')

        if email and pwd:
            _validar_no_credencial_smtp(email, pwd)

        return cleaned

    def save(self) -> Usuario:
        data = self.cleaned_data
        rol = data['rol']
        usuario = Usuario(
            username=data['username'],
            email=data['email'],
            first_name=data['first_name'],
            last_name=data['last_name'],
            rol=rol,
            recibe_notificaciones=bool(data.get('recibe_notificaciones')),
            is_active=bool(data.get('is_active', True)),
            is_staff=(rol in (Usuario.Rol.ADMINISTRADOR, Usuario.Rol.OPERADOR, Usuario.Rol.DESARROLLADOR)),
            is_superuser=(rol == Usuario.Rol.ADMINISTRADOR),
        )
        pwd = data.get('password') or ''
        if pwd:
            usuario.set_password(pwd)
        else:
            usuario.set_unusable_password()
        usuario.save()
        return usuario


class UsuarioDestinatarioUpdateForm(forms.Form):
    first_name = forms.CharField(label='Nombres', max_length=150, required=True)
    last_name = forms.CharField(label='Apellidos', max_length=150, required=False)
    email = forms.EmailField(label='Correo electrónico', max_length=254, required=True)
    username = forms.CharField(label='Nombre de usuario', max_length=150, required=True)
    rol = forms.ChoiceField(label='Rol en el sistema', choices=Usuario.Rol.choices)
    nueva_password = forms.CharField(
        label='Nueva contraseña (dejar en blanco para mantener la actual)',
        required=False,
        strip=False,
        widget=forms.PasswordInput(render_value=False),
    )
    recibe_notificaciones = forms.BooleanField(
        label='Recibe notificaciones de extracción',
        required=False,
    )
    is_active = forms.BooleanField(
        label='Cuenta activa',
        required=False,
    )

    def __init__(self, *args, instance: Usuario, current_user: Usuario | None = None, **kwargs):
        self.instance = instance
        self.current_user = current_user
        initial = kwargs.setdefault('initial', {})
        if not args:
            initial.setdefault('first_name', instance.first_name)
            initial.setdefault('last_name', instance.last_name)
            initial.setdefault('email', instance.email)
            initial.setdefault('username', instance.username)
            initial.setdefault('rol', instance.rol)
            initial.setdefault('recibe_notificaciones', instance.recibe_notificaciones)
            initial.setdefault('is_active', instance.is_active)
        super().__init__(*args, **kwargs)

    def clean_first_name(self) -> str:
        val = (self.cleaned_data.get('first_name') or '').strip()
        if len(val) < 2:
            raise forms.ValidationError('Ingresa un nombre válido (mínimo 2 caracteres).')
        return val

    def clean_last_name(self) -> str:
        return (self.cleaned_data.get('last_name') or '').strip()

    def clean_email(self) -> str:
        email = (self.cleaned_data.get('email') or '').strip().lower()
        if Usuario.objects.exclude(pk=self.instance.pk).filter(email__iexact=email).exists():
            raise forms.ValidationError('Otro usuario o destinatario ya utiliza este correo electrónico.')
        return email

    def clean_username(self) -> str:
        uname = (self.cleaned_data.get('username') or '').strip()
        username_validator(uname)
        if Usuario.objects.exclude(pk=self.instance.pk).filter(username__iexact=uname).exists():
            raise forms.ValidationError('Otro usuario ya utiliza este nombre de usuario.')
        return uname

    def clean(self):
        cleaned = super().clean()
        email = cleaned.get('email') or ''
        rol = cleaned.get('rol') or self.instance.rol
        pwd = cleaned.get('nueva_password') or ''
        is_active = bool(cleaned.get('is_active'))

        if self.current_user and self.current_user.pk == self.instance.pk:
            if not is_active:
                self.add_error('is_active', 'No puedes desactivar tu propia cuenta de administrador en sesión.')
            if rol != Usuario.Rol.ADMINISTRADOR and not self.instance.is_superuser:
                self.add_error('rol', 'No puedes quitarte el rol de Administrador a ti mismo.')

        if rol != Usuario.Rol.DESTINATARIO and not self.instance.has_usable_password() and not pwd:
            self.add_error(
                'nueva_password',
                'Este usuario no tenía contraseña de acceso. Asigna una contraseña de al menos 8 caracteres.',
            )

        if pwd and len(pwd) < 8:
            self.add_error('nueva_password', 'La nueva contraseña debe tener al menos 8 caracteres.')

        if email and pwd:
            _validar_no_credencial_smtp(email, pwd)

        return cleaned

    def save(self) -> Usuario:
        data = self.cleaned_data
        u = self.instance
        u.first_name = data['first_name']
        u.last_name = data['last_name']
        u.email = data['email']
        u.username = data['username']
        u.rol = data['rol']
        u.recibe_notificaciones = bool(data.get('recibe_notificaciones'))
        u.is_active = bool(data.get('is_active'))
        if u.rol == Usuario.Rol.ADMINISTRADOR:
            u.is_staff = True
            u.is_superuser = True
        elif u.rol in (Usuario.Rol.OPERADOR, Usuario.Rol.DESARROLLADOR):
            u.is_staff = True
        pwd = data.get('nueva_password') or ''
        if pwd:
            u.set_password(pwd)
        u.save()
        return u
