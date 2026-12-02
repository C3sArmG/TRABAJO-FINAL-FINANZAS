from django.urls import path

from . import views, views_cliente, views_corte, views_tablero

app_name = "creditos"

urlpatterns = [
    path("compras/nueva/", views.nueva_compra, name="nueva_compra"),
    path("compras/<int:pk>/resumen/", views.resumen_compra, name="resumen_compra"),
    path("cortes/", views_corte.cortes, name="cortes"),
    path("estados-cuenta/<int:pk>/", views_corte.estado_cuenta, name="estado_cuenta"),
    path("dashboard/", views_tablero.dashboard, name="dashboard"),
    path("mi-cuenta/compras/<int:pk>/", views_cliente.mi_compra, name="mi_compra"),
    path("mi-cuenta/estados-cuenta/<int:pk>/", views_cliente.mi_estado_cuenta, name="mi_estado_cuenta"),
]
