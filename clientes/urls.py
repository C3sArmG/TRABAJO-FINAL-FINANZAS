from django.urls import path

from . import views

app_name = "clientes"

urlpatterns = [
    path("clientes/", views.clientes, name="clientes"),
    path("clientes/nuevo/", views.nuevo_cliente, name="nuevo_cliente"),
    path("clientes/<int:pk>/", views.detalle_cliente, name="detalle_cliente"),
    path("clientes/<int:pk>/editar/", views.editar_cliente, name="editar_cliente"),
    path("clientes/<int:pk>/condiciones/", views.condiciones_cliente, name="condiciones_cliente"),
    path("clientes/<int:pk>/baja/", views.baja_cliente, name="baja_cliente"),
    path("clientes/<int:pk>/reactivar/", views.reactivar_cliente, name="reactivar_cliente"),
]
