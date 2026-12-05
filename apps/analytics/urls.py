from django.urls import path

from . import views

app_name = 'analytics'

urlpatterns = [
    path('', views.dashboard_home, name='home'),
    path('api/mercado/', views.api_mercado_cursos, name='api_mercado'),
    path('api/cursos/<int:curso_id>/ficha/', views.api_ficha_curso, name='api_ficha_curso'),
    path('api/benchmarking/', views.api_benchmarking, name='api_benchmarking'),
]
