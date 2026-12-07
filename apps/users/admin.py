from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .models import Usuario


@admin.register(Usuario)
class UsuarioAdmin(UserAdmin):
    list_display = (
        'username',
        'email',
        'first_name',
        'last_name',
        'rol',
        'recibe_notificaciones',
        'recibe_alertas_tecnicas',
        'is_staff',
        'is_active',
    )
    list_filter = ('rol', 'recibe_notificaciones', 'recibe_alertas_tecnicas', 'is_staff', 'is_active')
    search_fields = ('username', 'email', 'first_name', 'last_name')
    fieldsets = UserAdmin.fieldsets + (
        (
            'Perfil Operativo y Notificaciones CEE',
            {
                'fields': ('rol', 'recibe_notificaciones', 'recibe_alertas_tecnicas'),
            },
        ),
    )
    add_fieldsets = UserAdmin.add_fieldsets + (
        (
            'Perfil Operativo y Notificaciones CEE',
            {
                'classes': ('wide',),
                'fields': ('email', 'rol', 'recibe_notificaciones', 'recibe_alertas_tecnicas'),
            },
        ),
    )
