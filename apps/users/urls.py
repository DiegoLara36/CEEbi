from django.contrib.auth import views as auth_views
from django.urls import path

from . import views

app_name = 'users'

urlpatterns = [
    path(
        'login/',
        auth_views.LoginView.as_view(
            template_name='users/login.html',
            redirect_authenticated_user=True,
        ),
        name='login',
    ),
    path(
        'logout/',
        auth_views.LogoutView.as_view(),
        name='logout',
    ),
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
]
