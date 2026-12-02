"""Clientes y sus condiciones de crédito (t7): lista, alta, edición, baja y condiciones."""
from datetime import timedelta

from django.contrib import messages
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from auditoria.models import Auditoria
from auditoria.servicios import instantanea, registrar
from creditos.corte import Situacion, situacion_cliente
from creditos.models import Compra
from creditos.servicios import resumen_de_credito
from cuentas.models import Usuario
from cuentas.permisos import de_la_tienda, rol_requerido

from .forms import AccesoClienteForm, ClienteForm, CondicionForm
from .models import Cliente, CondicionCredito

NEGOCIO = Usuario.Rol.ADMIN_NEGOCIO
CAMPOS_CLIENTE = ["tienda", "usuario", "dni", "nombres", "apellidos", "direccion", "telefono", "estado"]
CAMPOS_CONDICION = ["cliente", "moneda"] + CondicionForm.Meta.fields + ["vigente_desde", "vigente_hasta"]


def _situacion(cliente):
    codigo = situacion_cliente(cliente)
    return {"codigo": codigo, "etiqueta": Situacion.ETIQUETAS[codigo]}


def _clientes(request):
    return de_la_tienda(Cliente.objects.all(), request)


@rol_requerido(NEGOCIO)
def clientes(request):
    hoy = timezone.localdate()
    filas = [
        (cliente, resumen_de_credito(cliente, hoy), _situacion(cliente))
        for cliente in _clientes(request).order_by("estado", "apellidos", "nombres")
    ]
    return render(request, "clientes/clientes.html", {"filas": filas})


@rol_requerido(NEGOCIO)
def nuevo_cliente(request):
    """Alta del cliente con sus condiciones de crédito y, si se pide, su acceso."""
    datos = request.POST or None
    form = ClienteForm(datos, tienda=request.tienda)
    condicion = CondicionForm(datos, prefix="cond")
    acceso = AccesoClienteForm(datos, prefix="acceso")
    validos = [f.is_valid() for f in (form, condicion, acceso)]  # se validan los tres
    if request.method == "POST" and all(validos):
        with transaction.atomic():
            cliente = form.save()
            if acceso.pide_acceso:
                usuario = Usuario.objects.create_user(
                    acceso.cleaned_data["username"], password=acceso.cleaned_data["password1"],
                    rol=Usuario.Rol.CLIENTE, tienda=request.tienda,
                )
                cliente.usuario = usuario
                cliente.save(update_fields=["usuario"])
                registrar(
                    request.user, "usuario", Auditoria.Operacion.INSERT, usuario.pk,
                    despues={"usuario": usuario.username, "rol": usuario.rol,
                             "tienda": str(request.tienda.pk)},
                )
            nueva = condicion.save(commit=False)
            nueva.cliente = cliente
            nueva.vigente_desde = timezone.localdate()
            nueva.save()
            registrar(
                request.user, "cliente", Auditoria.Operacion.INSERT, cliente.pk,
                despues=instantanea(cliente, CAMPOS_CLIENTE),
            )
            registrar(
                request.user, "condicion_credito", Auditoria.Operacion.INSERT, nueva.pk,
                despues=instantanea(nueva, CAMPOS_CONDICION),
            )
        messages.success(request, f"Cliente «{cliente.nombre_completo}» registrado.")
        return redirect("clientes:detalle_cliente", pk=cliente.pk)
    return render(request, "formulario.html", {
        "titulo": "Nuevo cliente",
        "introduccion": "Las condiciones de crédito ya vienen llenas con valores sugeridos: tasa de 3 % "
        "mensual, mora de 5 %, corte el día 20 y pago el 26. Normalmente solo ajustas el límite de crédito.",
        "formularios": [
            ("Datos del cliente", form),
            ("Condiciones de crédito", condicion),
            ("Acceso del cliente (opcional)", acceso),
        ],
        "volver": reverse("clientes:clientes"),
        "boton": "Registrar cliente",
    })


@rol_requerido(NEGOCIO)
def detalle_cliente(request, pk):
    cliente = get_object_or_404(_clientes(request), pk=pk)
    hoy = timezone.localdate()
    return render(request, "clientes/detalle_cliente.html", {
        "cliente": cliente,
        "vigente": CondicionCredito.vigente_de(cliente, hoy),
        "historial": cliente.condiciones.order_by("-vigente_desde", "-id"),
        "credito": resumen_de_credito(cliente, hoy),
        "compras": cliente.compras.order_by("-fecha_hora_compra")[:20],
        "situacion": _situacion(cliente),
        "estados": cliente.estados_cuenta.order_by("-fecha_corte")[:12],
    })


@rol_requerido(NEGOCIO)
def editar_cliente(request, pk):
    cliente = get_object_or_404(_clientes(request), pk=pk)
    antes = instantanea(cliente, CAMPOS_CLIENTE)
    form = ClienteForm(request.POST or None, instance=cliente, tienda=request.tienda)
    if request.method == "POST" and form.is_valid():
        with transaction.atomic():
            form.save()
            registrar(
                request.user, "cliente", Auditoria.Operacion.UPDATE, cliente.pk,
                antes=antes, despues=instantanea(cliente, CAMPOS_CLIENTE),
            )
        messages.success(request, "Datos del cliente actualizados.")
        return redirect("clientes:detalle_cliente", pk=cliente.pk)
    return render(request, "formulario.html", {
        "titulo": f"Editar a {cliente.nombre_completo}",
        "formularios": [("", form)],
        "volver": reverse("clientes:detalle_cliente", args=[cliente.pk]),
    })


@rol_requerido(NEGOCIO)
def condiciones_cliente(request, pk):
    """Nuevas condiciones: se crea otra versión y se cierra la vigente (spec 04).

    Las compras ya registradas guardan la condición con la que se calcularon, así
    que no cambian. La nueva rige desde hoy; la anterior queda vigente hasta ayer
    (si también empezó hoy, comparten el día y manda la más reciente).
    """
    cliente = get_object_or_404(_clientes(request), pk=pk)
    hoy = timezone.localdate()
    vigente = CondicionCredito.vigente_de(cliente, hoy)
    base = CondicionCredito(cliente=cliente)
    if vigente is not None:  # se parte de lo pactado hoy
        for campo in CondicionForm.Meta.fields:
            setattr(base, campo, getattr(vigente, campo))
    form = CondicionForm(request.POST or None, instance=base)
    if request.method == "POST" and form.is_valid():
        with transaction.atomic():
            if vigente is not None:
                antes = instantanea(vigente, CAMPOS_CONDICION)
                vigente.vigente_hasta = max(hoy - timedelta(days=1), vigente.vigente_desde)
                vigente.save(update_fields=["vigente_hasta"])
                registrar(
                    request.user, "condicion_credito", Auditoria.Operacion.UPDATE, vigente.pk,
                    antes=antes, despues=instantanea(vigente, CAMPOS_CONDICION),
                )
            nueva = form.save(commit=False)
            nueva.vigente_desde = hoy
            nueva.save()
            registrar(
                request.user, "condicion_credito", Auditoria.Operacion.INSERT, nueva.pk,
                despues=instantanea(nueva, CAMPOS_CONDICION),
            )
        messages.success(request, "Condiciones actualizadas. Rigen desde hoy para las compras nuevas.")
        return redirect("clientes:detalle_cliente", pk=cliente.pk)
    return render(request, "formulario.html", {
        "titulo": f"Condiciones de crédito de {cliente.nombre_completo}",
        "introduccion": "Las compras ya registradas no cambian: guardan las condiciones con "
        "las que se calcularon. Las nuevas condiciones rigen desde hoy.",
        "formularios": [("", form)],
        "volver": reverse("clientes:detalle_cliente", args=[cliente.pk]),
        "boton": "Guardar condiciones",
    })


def tiene_deuda(cliente):
    """Deuda pendiente: alguna compra sin pagar (pago único o cuotas)."""
    return Compra.objects.filter(cliente=cliente, estado=Compra.Estado.PENDIENTE).exists()


def _cambiar_estado(request, cliente, estado, mensaje):
    antes = instantanea(cliente, CAMPOS_CLIENTE)
    with transaction.atomic():
        cliente.estado = estado
        cliente.save(update_fields=["estado"])
        registrar(
            request.user, "cliente", Auditoria.Operacion.UPDATE, cliente.pk,
            antes=antes, despues=instantanea(cliente, CAMPOS_CLIENTE),
        )
    messages.success(request, mensaje)


@require_POST
@rol_requerido(NEGOCIO)
def baja_cliente(request, pk):
    cliente = get_object_or_404(_clientes(request), pk=pk)
    if cliente.estado == Cliente.Estado.BAJA:
        messages.info(request, "El cliente ya estaba dado de baja.")
    elif tiene_deuda(cliente):
        messages.error(request, "No se puede dar de baja: el cliente tiene deuda pendiente.")
    else:
        _cambiar_estado(
            request, cliente, Cliente.Estado.BAJA,
            f"Cliente «{cliente.nombre_completo}» dado de baja: ya no puede comprar.",
        )
    return redirect("clientes:detalle_cliente", pk=cliente.pk)


@require_POST
@rol_requerido(NEGOCIO)
def reactivar_cliente(request, pk):
    cliente = get_object_or_404(_clientes(request), pk=pk)
    if cliente.estado != Cliente.Estado.ACTIVO:
        _cambiar_estado(
            request, cliente, Cliente.Estado.ACTIVO, f"Cliente «{cliente.nombre_completo}» reactivado."
        )
    return redirect("clientes:detalle_cliente", pk=cliente.pk)
