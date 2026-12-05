"""URLs centrales de la plataforma CEE."""
from django.contrib import admin
from django.urls import include, path

admin.site.site_header = 'CEE — Inteligencia Competitiva'
admin.site.site_title = 'Administración CEE'
admin.site.index_title = 'Gestión de Catálogo, Scraping y Usuarios'

urlpatterns = [
    path('admin/', admin.site.urls),
    path('usuarios/', include('apps.users.urls')),
    path('', include('apps.analytics.urls')),
]
