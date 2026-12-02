from django.contrib import messages
from django.contrib.auth import views as auth_views
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from auditoria.models import Auditoria
from auditoria.servicios import instantanea, registrar

from .forms import AdministradorTiendaForm, LoginForm, TiendaForm
from .models import Tienda, Usuario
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
    """"Mi cuenta" del cliente (t10): solo sus propios datos."""
    from creditos.views_cliente import contexto_mi_cuenta  # evita una importación circular

    return render(
        request, "cuentas/panel_cliente.html", {"tienda": request.tienda, **contexto_mi_cuenta(request)}
    )


# --- Tiendas (t7): solo el administrador del sistema -------------------------

CAMPOS_TIENDA = ["ruc", "nombre_comercial", "giro", "direccion", "estado"]


@rol_requerido(Usuario.Rol.ADMIN_SISTEMA)
def tiendas(request):
    lista = Tienda.objects.prefetch_related("usuarios").order_by("nombre_comercial")
    return render(request, "cuentas/tiendas.html", {"tiendas": lista})


@rol_requerido(Usuario.Rol.ADMIN_SISTEMA)
def nueva_tienda(request):
    """Alta de la tienda junto con su administrador del negocio (todo o nada)."""
    form = TiendaForm(request.POST or None)
    admin = AdministradorTiendaForm(request.POST or None, prefix="admin")
    if request.method == "POST" and form.is_valid() and admin.is_valid():
        with transaction.atomic():
            tienda = form.save()
            usuario = Usuario.objects.create_user(
                admin.cleaned_data["username"],
                password=admin.cleaned_data["password1"],
                rol=Usuario.Rol.ADMIN_NEGOCIO,
                tienda=tienda,
            )
            registrar(
                request.user, "tienda", Auditoria.Operacion.INSERT, tienda.pk,
                despues=instantanea(tienda, CAMPOS_TIENDA),
            )
            registrar(
                request.user, "usuario", Auditoria.Operacion.INSERT, usuario.pk,
                despues={"usuario": usuario.username, "rol": usuario.rol, "tienda": str(tienda.pk)},
            )
        messages.success(
            request, f"Tienda «{tienda}» registrada con su administrador «{usuario.username}»."
        )
        return redirect("cuentas:tiendas")
    return render(request, "formulario.html", {
        "titulo": "Nueva tienda",
        "introduccion": "Se crea la tienda y, a la vez, el usuario de su administrador.",
        "formularios": [("Datos de la tienda", form), ("Administrador del negocio", admin)],
        "volver": reverse("cuentas:tiendas"),
        "boton": "Registrar tienda",
    })


@rol_requerido(Usuario.Rol.ADMIN_SISTEMA)
def editar_tienda(request, pk):
    tienda = get_object_or_404(Tienda, pk=pk)
    antes = instantanea(tienda, CAMPOS_TIENDA)
    form = TiendaForm(request.POST or None, instance=tienda)
    if request.method == "POST" and form.is_valid():
        with transaction.atomic():
            form.save()
            registrar(
                request.user, "tienda", Auditoria.Operacion.UPDATE, tienda.pk,
                antes=antes, despues=instantanea(tienda, CAMPOS_TIENDA),
            )
        messages.success(request, f"Tienda «{tienda}» actualizada.")
        return redirect("cuentas:tiendas")
    return render(request, "formulario.html", {
        "titulo": f"Editar tienda «{tienda}»",
        "formularios": [("", form)],
        "volver": reverse("cuentas:tiendas"),
    })


def _cambiar_estado(request, objeto, tabla, campos, estado, mensaje):
    """Baja o reactivación lógica: cambia el estado y lo deja en la auditoría."""
    antes = instantanea(objeto, campos)
    with transaction.atomic():
        objeto.estado = estado
        objeto.save(update_fields=["estado"])
        registrar(
            request.user, tabla, Auditoria.Operacion.UPDATE, objeto.pk,
            antes=antes, despues=instantanea(objeto, campos),
        )
    messages.success(request, mensaje)


@require_POST
@rol_requerido(Usuario.Rol.ADMIN_SISTEMA)
def baja_tienda(request, pk):
    tienda = get_object_or_404(Tienda, pk=pk)
    if tienda.estado == Tienda.Estado.BAJA:
        messages.info(request, f"La tienda «{tienda}» ya estaba dada de baja.")
    else:
        _cambiar_estado(
            request, tienda, "tienda", CAMPOS_TIENDA, Tienda.Estado.BAJA,
            f"Tienda «{tienda}» dada de baja. Sus usuarios ya no pueden ingresar.",
        )
    return redirect("cuentas:tiendas")


@require_POST
@rol_requerido(Usuario.Rol.ADMIN_SISTEMA)
def reactivar_tienda(request, pk):
    tienda = get_object_or_404(Tienda, pk=pk)
    if tienda.estado != Tienda.Estado.ACTIVA:
        _cambiar_estado(
            request, tienda, "tienda", CAMPOS_TIENDA, Tienda.Estado.ACTIVA,
            f"Tienda «{tienda}» reactivada.",
        )
    return redirect("cuentas:tiendas")
