from django.contrib.auth import views as auth_views
from django.urls import path

from . import views

app_name = 'users'

urlpatterns = [
    path('login/', views.CustomLoginView.as_view(), name='login'),
    path('logout/', auth_views.LogoutView.as_view(), name='logout'),
    path('operaciones/', views.panel_operaciones, name='operaciones'),
    path(
        'operaciones/institucion/<int:institucion_id>/toggle/',
        views.alternar_institucion,
        name='toggle_institucion',
    ),
    path('operaciones/ejecutar/', views.ejecutar_scraping_manual, name='ejecutar_scraping'),
    path(
        'operaciones/incidencia/<int:incidencia_id>/resolver/',
        views.resolver_incidencia,
        name='resolver_incidencia',
    ),
    path('operaciones/estado/', views.api_estado_ejecuciones, name='estado_ejecuciones'),
    # Panel administrativo de usuarios y destinatarios de notificaciones
    path('administracion/', views.panel_administracion, name='administracion'),
    path('administracion/crear/', views.crear_usuario_destinatario, name='crear_usuario'),
    path(
        'administracion/<int:usuario_id>/editar/',
        views.editar_usuario_destinatario,
        name='editar_usuario',
    ),
    path(
        'administracion/<int:usuario_id>/toggle-notificacion/',
        views.alternar_destinatario_notificacion,
        name='toggle_destinatario',
    ),
    path(
        'administracion/<int:usuario_id>/eliminar/',
        views.eliminar_usuario_destinatario,
        name='eliminar_usuario',
    ),
]
