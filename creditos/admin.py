from django.contrib import admin

from .models import Compra, Cuota, DetalleCompra, EstadoCuenta, Pago


class DetalleInline(admin.TabularInline):
    model = DetalleCompra
    extra = 0


class CuotaInline(admin.TabularInline):
    model = Cuota
    extra = 0


@admin.register(Compra)
class CompraAdmin(admin.ModelAdmin):
    list_display = ("id", "cliente", "fecha_hora_compra", "modalidad_pago", "importe", "estado")
    list_filter = ("modalidad_pago", "estado")
    inlines = [DetalleInline, CuotaInline]


@admin.register(EstadoCuenta)
class EstadoCuentaAdmin(admin.ModelAdmin):
    list_display = ("cliente", "fecha_corte", "fecha_pago", "total_a_pagar", "estado")
    list_filter = ("estado",)


admin.site.register(Pago)
