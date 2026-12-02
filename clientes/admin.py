from django.contrib import admin

from .models import Cliente, CondicionCredito


@admin.register(Cliente)
class ClienteAdmin(admin.ModelAdmin):
    list_display = ("apellidos", "nombres", "dni", "tienda", "estado")
    list_filter = ("tienda", "estado")
    search_fields = ("dni", "nombres", "apellidos")


@admin.register(CondicionCredito)
class CondicionCreditoAdmin(admin.ModelAdmin):
    list_display = ("cliente", "limite_credito", "dia_corte", "dia_pago", "vigente_desde", "vigente_hasta")
    list_filter = ("moneda",)
