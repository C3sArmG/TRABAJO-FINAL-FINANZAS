from django.urls import path

from . import views

app_name = "catalogo"

urlpatterns = [
    path("productos/", views.productos, name="productos"),
    path("productos/nuevo/", views.nuevo_producto, name="nuevo_producto"),
    path("productos/<int:pk>/editar/", views.editar_producto, name="editar_producto"),
    path("productos/<int:pk>/baja/", views.baja_producto, name="baja_producto"),
    path("productos/<int:pk>/reactivar/", views.reactivar_producto, name="reactivar_producto"),
]
