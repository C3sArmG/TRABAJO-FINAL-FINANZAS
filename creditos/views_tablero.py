"""Dashboard del negocio (t10)."""
from django.shortcuts import render
from django.utils import timezone

from cuentas.models import Usuario
from cuentas.permisos import rol_requerido

from .tablero import DIAS_PROXIMOS, tablero


@rol_requerido(Usuario.Rol.ADMIN_NEGOCIO)
def dashboard(request):
    datos = tablero(request.tienda, timezone.localdate())
    return render(request, "creditos/dashboard.html", {"t": datos, "dias_proximos": DIAS_PROXIMOS})
