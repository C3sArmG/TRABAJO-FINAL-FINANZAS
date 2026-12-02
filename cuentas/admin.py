from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .models import Tienda, Usuario


@admin.register(Tienda)
class TiendaAdmin(admin.ModelAdmin):
    list_display = ("nombre_comercial", "ruc", "giro", "estado", "fecha_alta")
    list_filter = ("giro", "estado")
    search_fields = ("nombre_comercial", "ruc")


@admin.register(Usuario)
class UsuarioAdmin(UserAdmin):
    list_display = ("username", "rol", "tienda", "is_active")
    list_filter = ("rol", "is_active", "tienda")
    fieldsets = UserAdmin.fieldsets + (
        ("Tienda y rol", {"fields": ("tienda", "rol", "intentos_fallidos", "bloqueado_hasta")}),
    )
    add_fieldsets = UserAdmin.add_fieldsets + (
        ("Tienda y rol", {"fields": ("tienda", "rol")}),
    )
