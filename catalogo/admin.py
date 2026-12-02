from django.contrib import admin

from .models import Producto


@admin.register(Producto)
class ProductoAdmin(admin.ModelAdmin):
    list_display = ("codigo_producto", "descripcion", "tienda", "precio_contado", "precio_lista", "estado")
    list_filter = ("tienda", "estado", "modalidad_venta")
    search_fields = ("codigo_producto", "descripcion", "marca")
