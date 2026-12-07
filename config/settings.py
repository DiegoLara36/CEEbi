"""
Configuración central de Django para la plataforma de Inteligencia Competitiva CEE.
"""
import os
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / '.env')

SECRET_KEY = os.getenv(
    'DJANGO_SECRET_KEY',
    'django-insecure-fxm^0l9+pvs-d-m9he^c3ld3(%&=_f*#zb!fxt0ei-#&4(y@#d',
)

DEBUG = os.getenv('DJANGO_DEBUG', 'True').lower() in ('1', 'true', 'yes')

ALLOWED_HOSTS = [
    h.strip()
    for h in os.getenv(
        'DJANGO_ALLOWED_HOSTS',
        'localhost,127.0.0.1,testserver,.trycloudflare.com'
    ).split(',')
    if h.strip()
]

INSTALLED_APPS = [
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
    'apps.users',
    'apps.catalog',
    'apps.scraping',
    'apps.analytics',
]

MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
]

ROOT_URLCONF = 'config.urls'

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [BASE_DIR / 'templates'],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
            ],
        },
    },
]

WSGI_APPLICATION = 'config.wsgi.application'

DATABASES = {
    'default': {
        'ENGINE': 'django.db.backends.postgresql',
        'NAME': os.getenv('DB_NAME', 'ceebi'),
        'USER': os.getenv('DB_USER', 'postgres'),
        'PASSWORD': os.getenv('DB_PASSWORD', ''),
        'HOST': os.getenv('DB_HOST', 'localhost'),
        'PORT': os.getenv('DB_PORT', '5432'),
    }
}

AUTH_USER_MODEL = 'users.Usuario'

AUTHENTICATION_BACKENDS = [
    'apps.users.backends.EmailOrUsernameModelBackend',
    'django.contrib.auth.backends.ModelBackend',
]

AUTH_PASSWORD_VALIDATORS = [
    {'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator'},
    {'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator'},
    {'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator'},
    {'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator'},
]

LANGUAGE_CODE = 'es-pe'
TIME_ZONE = 'America/Lima'
USE_I18N = True
USE_TZ = True

STATIC_URL = '/static/'
STATICFILES_DIRS = [BASE_DIR / 'static']
STATIC_ROOT = BASE_DIR / 'staticfiles'

DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'

LOGIN_URL = '/usuarios/login/'
LOGIN_REDIRECT_URL = '/'
LOGOUT_REDIRECT_URL = '/'

# Configuración de correo electrónico desde variables de entorno (.env)
# Soporta tanto variables estándar EMAIL_* como las variables de prueba configuradas en .env
EMAIL_SENDER_NAME = (os.getenv('EMAIL_SENDER_NAME') or os.getenv('nombre') or 'CEE Scraping').strip()
EMAIL_SENDER_ADDRESS = (os.getenv('EMAIL_HOST_USER') or os.getenv('Correo_prueba') or '').strip()
_raw_email_password = os.getenv('EMAIL_HOST_PASSWORD') or os.getenv('pwd_prueba') or ''
EMAIL_APP_PASSWORD = _raw_email_password.replace(' ', '').strip()
EMAIL_TEST_RECIPIENT = (os.getenv('EMAIL_TEST_RECIPIENT') or os.getenv('correoaenviar') or '').strip()

_email_host = (
    os.getenv('EMAIL_HOST', '').strip()
    or ('smtp.gmail.com' if EMAIL_SENDER_ADDRESS and EMAIL_APP_PASSWORD else '')
)
_email_port = int(os.getenv('EMAIL_PORT', '587'))
_email_use_tls = os.getenv('EMAIL_USE_TLS', 'True').lower() in ('1', 'true', 'yes')
_email_timeout = int(os.getenv('EMAIL_TIMEOUT', '20'))

if os.getenv('DEFAULT_FROM_EMAIL'):
    DEFAULT_FROM_EMAIL = os.getenv('DEFAULT_FROM_EMAIL', '').strip()
elif EMAIL_SENDER_ADDRESS:
    DEFAULT_FROM_EMAIL = (
        f"{EMAIL_SENDER_NAME} <{EMAIL_SENDER_ADDRESS}>"
        if EMAIL_SENDER_NAME
        else EMAIL_SENDER_ADDRESS
    )
else:
    DEFAULT_FROM_EMAIL = 'alertas-scraping@cee.edu.pe'

EMAIL_SMTP_CONFIGURED = bool(_email_host and EMAIL_SENDER_ADDRESS and EMAIL_APP_PASSWORD)

if EMAIL_SMTP_CONFIGURED:
    MAILERS = {
        'default': {
            'BACKEND': 'django.core.mail.backends.smtp.EmailBackend',
            'OPTIONS': {
                'host': _email_host,
                'port': _email_port,
                'username': EMAIL_SENDER_ADDRESS,
                'password': EMAIL_APP_PASSWORD,
                'use_tls': _email_use_tls,
                'timeout': _email_timeout,
            },
        }
    }
else:
    MAILERS = {
        'default': {
            'BACKEND': 'django.core.mail.backends.console.EmailBackend',
        }
    }

# Parámetros opcionales para rama de integración Metabase (JWT Embedding)
METABASE_SITE_URL = os.getenv('METABASE_SITE_URL', 'http://localhost:3000')
METABASE_SECRET_KEY = os.getenv('METABASE_SECRET_KEY', '')
