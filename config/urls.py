"""URLs centrales de la plataforma CEE."""
from django.contrib import admin
from django.templatetags.static import static
from django.urls import include, path
from django.views.generic.base import RedirectView

from apps.users import views as user_views

admin.site.site_header = 'CEE — Inteligencia Competitiva'
admin.site.site_title = 'Administración CEE'
admin.site.index_title = 'Gestión de Catálogo, Scraping y Usuarios'

urlpatterns = [
    path('favicon.ico', RedirectView.as_view(url=static('img/favicon.ico'), permanent=False)),
    path('admin/', admin.site.urls),
    path('panel/', user_views.panel_administracion, name='panel_administracion'),
    path('usuarios/', include('apps.users.urls')),
    path('', include('apps.analytics.urls')),
]
