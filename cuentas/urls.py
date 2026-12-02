from django.contrib.auth import views as auth_views
from django.urls import path

from . import views

app_name = "cuentas"

urlpatterns = [
    path("", views.inicio, name="inicio"),
    path("ingresar/", views.IngresarView.as_view(), name="login"),
    path("salir/", auth_views.LogoutView.as_view(), name="logout"),
    path("sistema/", views.panel_sistema, name="panel_sistema"),
    path("negocio/", views.panel_negocio, name="panel_negocio"),
    path("cliente/", views.panel_cliente, name="panel_cliente"),
]
