from django.urls import path

from . import views, views_corte

app_name = "creditos"

urlpatterns = [
    path("compras/nueva/", views.nueva_compra, name="nueva_compra"),
    path("compras/<int:pk>/resumen/", views.resumen_compra, name="resumen_compra"),
    path("cortes/", views_corte.cortes, name="cortes"),
    path("estados-cuenta/<int:pk>/", views_corte.estado_cuenta, name="estado_cuenta"),
]
