from django.http import HttpResponse


def index_placeholder(request):
    return HttpResponse(
        '<h1>CEE — Plataforma de Inteligencia Competitiva</h1>'
        '<p>Estructura base activa. Panel administrativo disponible en <a href="/admin/">/admin/</a>.</p>'
    )
