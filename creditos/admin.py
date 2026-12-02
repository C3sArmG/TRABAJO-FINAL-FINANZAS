from django.contrib import admin

from .models import Compra, Cuota, DetalleCompra, EstadoCuenta, Pago


class SoloLecturaInline(admin.TabularInline):
    """Inline que solo muestra: el detalle y las cuotas no se editan a mano."""
    extra = 0

    def has_add_permission(self, request, obj=None):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


class DetalleInline(SoloLecturaInline):
    model = DetalleCompra


class CuotaInline(SoloLecturaInline):
    model = Cuota


@admin.register(Compra)
class CompraAdmin(admin.ModelAdmin):
    list_display = ("id", "cliente", "fecha_hora_compra", "modalidad_pago", "importe", "estado")
    list_filter = ("modalidad_pago", "estado")
    inlines = [DetalleInline, CuotaInline]

    # Solo lectura: las compras se registran y modifican únicamente por los servicios,
    # que calculan y dejan la fila de auditoría (t9 cambiará los estados con su propio
    # servicio). Desde aquí se saltarían el límite, la deuda vencida y la auditoría.
    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(EstadoCuenta)
class EstadoCuentaAdmin(admin.ModelAdmin):
    list_display = ("cliente", "fecha_corte", "fecha_pago", "total_a_pagar", "estado")
    list_filter = ("estado",)


admin.site.register(Pago)

