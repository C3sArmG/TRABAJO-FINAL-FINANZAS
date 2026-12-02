from django.contrib import admin

from .models import Auditoria


@admin.register(Auditoria)
class AuditoriaAdmin(admin.ModelAdmin):
    list_display = ("fecha_hora", "usuario", "operacion", "tabla", "id_registro")
    list_filter = ("operacion", "tabla")
    date_hierarchy = "fecha_hora"

    # La bitácora es solo de lectura.
    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
