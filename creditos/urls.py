from django.urls import path

from . import views

app_name = "creditos"

urlpatterns = [
    path("compras/nueva/", views.nueva_compra, name="nueva_compra"),
    path("compras/<int:pk>/resumen/", views.resumen_compra, name="resumen_compra"),
]
