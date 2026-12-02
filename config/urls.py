from django.conf import settings
from django.contrib import admin
from django.urls import include, path, re_path
from django.views.static import serve


def imagen(request, path):
    return serve(request, path, document_root=settings.MEDIA_ROOT)


urlpatterns = [
    path("admin/", admin.site.urls),
    path("", include("cuentas.urls")),
    path("", include("creditos.urls")),
    path("", include("catalogo.urls")),
    path("", include("clientes.urls")),
    # Imágenes de productos. Django las sirve también en producción porque el plan de
    # Render no tiene un servidor aparte para archivos; son pocas, JPG o PNG de hasta
    # 2 MB, y `serve` no deja salir de MEDIA_ROOT. Ver docs/specs/08 (disco no permanente).
    re_path(rf"^{settings.MEDIA_URL.strip('/')}/(?P<path>.*)$", imagen),
]
