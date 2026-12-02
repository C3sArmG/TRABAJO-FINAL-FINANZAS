from django.contrib.auth import views as auth_views
from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect, render

from auditoria.models import Auditoria
from auditoria.servicios import registrar

from .forms import LoginForm
from .models import Usuario
from .permisos import rol_requerido

PANEL_POR_ROL = {
    Usuario.Rol.ADMIN_SISTEMA: "cuentas:panel_sistema",
    Usuario.Rol.ADMIN_NEGOCIO: "cuentas:panel_negocio",
    Usuario.Rol.CLIENTE: "cuentas:panel_cliente",
}


class IngresarView(auth_views.LoginView):
    template_name = "cuentas/login.html"
    authentication_form = LoginForm
    redirect_authenticated_user = True

    def form_valid(self, form):
        # El enunciado exige registrar todas las operaciones, incluido cada ingreso.
        respuesta = super().form_valid(form)
        usuario = form.get_user()
        registrar(
            usuario,
            "usuario",
            Auditoria.Operacion.LOGIN,
            usuario.pk,
            despues={"usuario": usuario.username, "rol": usuario.rol},
        )
        return respuesta


@login_required
def inicio(request):
    """Lleva a cada usuario a su panel según el rol."""
    return redirect(PANEL_POR_ROL[request.user.rol])


@rol_requerido(Usuario.Rol.ADMIN_SISTEMA)
def panel_sistema(request):
    return render(request, "cuentas/panel_sistema.html")


@rol_requerido(Usuario.Rol.ADMIN_NEGOCIO)
def panel_negocio(request):
    return render(request, "cuentas/panel_negocio.html", {"tienda": request.tienda})


@rol_requerido(Usuario.Rol.CLIENTE)
def panel_cliente(request):
    return render(request, "cuentas/panel_cliente.html", {"tienda": request.tienda})
