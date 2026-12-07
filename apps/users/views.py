from functools import wraps
import threading

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import views as auth_views
from django.contrib.auth.decorators import login_required
from django.db import close_old_connections
from django.http import HttpResponseForbidden, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from apps.catalog.models import Institucion
from apps.scraping.engine.persistence import ejecutar_pipeline_scraping
from apps.scraping.models import EjecucionScraping, IncidenciaScraping

from .forms import (
    EmailOrUsernameAuthenticationForm,
    UsuarioDestinatarioCreateForm,
    UsuarioDestinatarioUpdateForm,
)
from .models import Usuario


def admin_panel_required(view_func):
    """
    Protege las rutas del panel administrativo exigiendo sesión activa y rol Administrador.
    """
    @login_required
    @wraps(view_func)
    def _wrapped(request, *args, **kwargs):
        if not getattr(request.user, 'es_administrador', False):
            return HttpResponseForbidden(
                'Acceso restringido: se requieren permisos de Administrador para gestionar usuarios y destinatarios.'
            )
        return view_func(request, *args, **kwargs)

    return _wrapped


class CustomLoginView(auth_views.LoginView):
    template_name = 'users/login.html'
    authentication_form = EmailOrUsernameAuthenticationForm
    redirect_authenticated_user = True

    def get_default_redirect_url(self):
        if self.request.user.is_authenticated and getattr(self.request.user, 'es_administrador', False):
            return reverse('users:administracion')
        return super().get_default_redirect_url()


def _lanzar_scraping_background(source: str, limit: int | None, usuario_id: int):
    close_old_connections()
    try:
        usuario = Usuario.objects.filter(pk=usuario_id).first()
        tipo = (
            EjecucionScraping.TipoEjecucion.PRUEBA
            if limit is not None
            else EjecucionScraping.TipoEjecucion.MANUAL
        )
        ejecutar_pipeline_scraping(
            source=source,
            limit=limit,
            dry_run=False,
            tipo_ejecucion=tipo,
            usuario=usuario,
            respetar_activas=(source == 'all'),
        )
    finally:
        close_old_connections()


@login_required
def panel_operaciones(request):
    instituciones = Institucion.objects.all().order_by('nombre')
    ejecuciones = (
        EjecucionScraping.objects.select_related('usuario')
        .all()
        .order_by('-fecha_inicio')[:20]
    )
    incidencias = (
        IncidenciaScraping.objects.select_related('institucion', 'ejecucion')
        .all()
        .order_by('resuelto', '-id')[:25]
    )
    hay_en_proceso = EjecucionScraping.objects.filter(
        estado=EjecucionScraping.EstadoEjecucion.EN_PROCESO
    ).exists()

    return render(
        request,
        'users/operaciones.html',
        {
            'instituciones': instituciones,
            'ejecuciones': ejecuciones,
            'incidencias': incidencias,
            'hay_en_proceso': hay_en_proceso,
        },
    )


@login_required
@require_POST
def alternar_institucion(request, institucion_id: int):
    if not request.user.es_operador:
        return HttpResponseForbidden('Solo el rol OPERADOR o ADMINISTRADOR puede modificar fuentes activas.')
    inst = get_object_or_404(Institucion, pk=institucion_id)
    inst.activa = not inst.activa
    inst.save(update_fields=['activa'])
    estado_txt = 'activada' if inst.activa else 'desactivada'
    messages.success(request, f"Fuente {inst.nombre} {estado_txt} correctamente.")
    return redirect('users:operaciones')


@login_required
@require_POST
def ejecutar_scraping_manual(request):
    if not request.user.es_operador:
        return HttpResponseForbidden('Solo el rol OPERADOR o ADMINISTRADOR puede lanzar ejecuciones manuales.')

    if EjecucionScraping.objects.filter(estado=EjecucionScraping.EstadoEjecucion.EN_PROCESO).exists():
        messages.warning(request, 'Ya existe una corrida de scraping en ejecución.')
        return redirect('users:operaciones')

    source = request.POST.get('source', 'all')
    if source not in ('all', 'pucp', 'cibertec', 'upc'):
        source = 'all'

    limit_raw = (request.POST.get('limit') or '').strip()
    limit = int(limit_raw) if limit_raw.isdigit() and int(limit_raw) > 0 else None

    hilo = threading.Thread(
        target=_lanzar_scraping_background,
        args=(source, limit, request.user.pk),
        daemon=True,
    )
    hilo.start()

    modo = f"prueba controlada ({limit} cursos)" if limit else 'completa'
    messages.success(
        request,
        f"Ejecución manual iniciada en segundo plano (alcance: {source.upper()}, modalidad: {modo}).",
    )
    return redirect('users:operaciones')


@login_required
@require_POST
def resolver_incidencia(request, incidencia_id: int):
    inc = get_object_or_404(IncidenciaScraping, pk=incidencia_id)
    inc.resuelto = not inc.resuelto
    inc.save(update_fields=['resuelto'])
    messages.success(request, f"Incidencia #{inc.pk} actualizada.")
    return redirect('users:operaciones')


@login_required
def api_estado_ejecuciones(request):
    ejecuciones = list(
        EjecucionScraping.objects.order_by('-fecha_inicio')[:10].values(
            'id', 'alcance', 'tipo_ejecucion', 'estado', 'fecha_inicio', 'fecha_fin'
        )
    )
    en_proceso = any(e['estado'] == EjecucionScraping.EstadoEjecucion.EN_PROCESO for e in ejecuciones)
    return JsonResponse({'en_proceso': en_proceso, 'ejecuciones': ejecuciones})


# =============================================================================
# PANEL DE ADMINISTRACIÓN DE USUARIOS Y DESTINATARIOS DE NOTIFICACIONES
# =============================================================================
def _contexto_panel_administracion(form_crear: UsuarioDestinatarioCreateForm | None = None) -> dict:
    usuarios = list(Usuario.objects.all().order_by('-recibe_notificaciones', '-is_active', 'username'))
    destinatarios_activos = [u for u in usuarios if u.es_destinatario_activo]
    destinatarios_inactivos = [
        u for u in usuarios if not u.es_destinatario_activo
    ]

    remitente_nombre = getattr(settings, 'EMAIL_SENDER_NAME', 'CEE Scraping')
    smtp_activo = bool(getattr(settings, 'EMAIL_SMTP_CONFIGURED', False))

    return {
        'usuarios': usuarios,
        'destinatarios_activos': destinatarios_activos,
        'total_usuarios': len(usuarios),
        'total_destinatarios_activos': len(destinatarios_activos),
        'total_destinatarios_inactivos': len(destinatarios_inactivos),
        'smtp_activo': smtp_activo,
        'remitente_nombre': remitente_nombre,
        'form_crear': form_crear or UsuarioDestinatarioCreateForm(),
    }


@admin_panel_required
def panel_administracion(request):
    return render(
        request,
        'users/administracion.html',
        _contexto_panel_administracion(),
    )


@admin_panel_required
@require_POST
def crear_usuario_destinatario(request):
    form = UsuarioDestinatarioCreateForm(request.POST)
    if form.is_valid():
        nuevo = form.save()
        estado_notif = 'recibirá notificaciones' if nuevo.es_destinatario_activo else 'notificaciones desactivadas'
        messages.success(
            request,
            f"Usuario / destinatario '{nuevo.email}' ({nuevo.get_rol_display()}) registrado correctamente ({estado_notif}).",
        )
        return redirect('users:administracion')

    messages.error(request, 'Revisa los errores del formulario antes de guardar.')
    return render(
        request,
        'users/administracion.html',
        _contexto_panel_administracion(form_crear=form),
        status=400,
    )


@admin_panel_required
def editar_usuario_destinatario(request, usuario_id: int):
    objetivo = get_object_or_404(Usuario, pk=usuario_id)
    if request.method == 'POST':
        form = UsuarioDestinatarioUpdateForm(
            request.POST,
            instance=objetivo,
            current_user=request.user,
        )
        if form.is_valid():
            actualizado = form.save()
            messages.success(
                request,
                f"Datos de '{actualizado.email}' actualizados correctamente.",
            )
            return redirect('users:administracion')
        messages.error(request, 'Corrige los errores señalados en el formulario.')
        return render(
            request,
            'users/editar_usuario.html',
            {'form': form, 'objetivo': objetivo},
            status=400,
        )

    form = UsuarioDestinatarioUpdateForm(instance=objetivo, current_user=request.user)
    return render(
        request,
        'users/editar_usuario.html',
        {'form': form, 'objetivo': objetivo},
    )


@admin_panel_required
@require_POST
def alternar_destinatario_notificacion(request, usuario_id: int):
    objetivo = get_object_or_404(Usuario, pk=usuario_id)
    if objetivo.es_destinatario_activo:
        objetivo.recibe_notificaciones = False
        objetivo.save(update_fields=['recibe_notificaciones'])
        messages.success(
            request,
            f"Destinatario '{objetivo.email}' desactivado para el envío de notificaciones.",
        )
    else:
        campos = ['recibe_notificaciones']
        objetivo.recibe_notificaciones = True
        if not objetivo.is_active:
            objetivo.is_active = True
            campos.append('is_active')
        objetivo.save(update_fields=campos)
        messages.success(
            request,
            f"Destinatario '{objetivo.email}' activado para recibir notificaciones de extracción.",
        )
    return redirect('users:administracion')


@admin_panel_required
@require_POST
def eliminar_usuario_destinatario(request, usuario_id: int):
    objetivo = get_object_or_404(Usuario, pk=usuario_id)
    if objetivo.pk == request.user.pk:
        messages.error(request, 'Por seguridad, no puedes eliminar tu propia cuenta en sesión.')
        return redirect('users:administracion')

    correo_eliminado = objetivo.email
    objetivo.delete()
    messages.success(request, f"Registro '{correo_eliminado}' eliminado del sistema.")
    return redirect('users:administracion')
