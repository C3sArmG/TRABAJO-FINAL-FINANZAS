from django.contrib import messages
from django.contrib.auth import logout
from django.shortcuts import redirect

from .models import Tienda


class TiendaMiddleware:
    """Pone `request.tienda` y cierra la sesión si la tienda fue dada de baja."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        request.tienda = None
        usuario = request.user
        if usuario.is_authenticated:
            tienda = usuario.tienda
            if tienda is not None and tienda.estado == Tienda.Estado.BAJA:
                # Una sesión ya abierta tampoco sobrevive a la baja de la tienda.
                logout(request)
                messages.error(request, "La tienda de este usuario está dada de baja.")
                return redirect("cuentas:login")
            request.tienda = tienda
        return self.get_response(request)
