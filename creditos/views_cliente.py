"""Pantallas del cliente (t10): su cuenta, su cronograma y sus estados de cuenta.

Un cliente solo ve lo suyo: todo se filtra por el Cliente ligado a su usuario
(`usuario.cliente`); lo de otro cliente, aunque sea de su tienda, responde 404.
"""
from django.http import Http404
from django.shortcuts import get_object_or_404, render
from django.utils import timezone

from clientes.models import Cliente
from cuentas.models import Usuario
from cuentas.permisos import rol_requerido

from .corte import Situacion, calcular_deuda, detalle_estado, situacion_cliente
from .models import Compra, EstadoCuenta
from .servicios import resumen_de_compra, resumen_de_credito
from .tablero import proximo_vencimiento_del_cliente

CLIENTE = Usuario.Rol.CLIENTE


def cliente_de(request):
    """El cliente ligado al usuario, de su misma tienda, o None si aún no tiene ficha."""
    try:
        cliente = request.user.cliente
    except Cliente.DoesNotExist:
        return None
    return cliente if cliente.tienda_id == request.user.tienda_id else None


def _cliente_o_404(request):
    cliente = cliente_de(request)
    if cliente is None:
        raise Http404("El usuario no está ligado a un cliente.")
    return cliente


def contexto_mi_cuenta(request):
    """Lo que ve el cliente en su panel: situación, crédito, estados de cuenta y compras."""
    cliente = cliente_de(request)
    if cliente is None:
        return {"cliente": None}
    hoy = timezone.localdate()
    codigo = situacion_cliente(cliente, hoy)
    estados = []
    for estado in cliente.estados_cuenta.order_by("-fecha_corte")[:12]:
        deuda = None if estado.estado == EstadoCuenta.Estado.PAGADO else calcular_deuda(estado, hoy)
        estados.append((estado, deuda))
    return {
        "cliente": cliente,
        "situacion": {"codigo": codigo, "etiqueta": Situacion.ETIQUETAS[codigo]},
        "credito": resumen_de_credito(cliente, hoy),
        "proximo": proximo_vencimiento_del_cliente(cliente, hoy),
        "estados": estados,
        "compras": cliente.compras.order_by("-fecha_hora_compra")[:20],
        "hoy": hoy,
    }


@rol_requerido(CLIENTE)
def mi_compra(request, pk):
    """Cronograma (hoja resumen) de una compra del propio cliente, en solo lectura."""
    compra = get_object_or_404(
        Compra.objects.select_related("cliente", "condicion"), pk=pk, cliente=_cliente_o_404(request)
    )
    return render(request, "creditos/resumen_compra.html", {
        "resumen": resumen_de_compra(compra), "para_cliente": True,
    })


@rol_requerido(CLIENTE)
def mi_estado_cuenta(request, pk):
    """Estado de cuenta del propio cliente, con su deuda a hoy (mora incluida). Sin pago."""
    estado = get_object_or_404(
        EstadoCuenta.objects.select_related("cliente"), pk=pk, cliente=_cliente_o_404(request)
    )
    pagado = estado.estado == EstadoCuenta.Estado.PAGADO
    hoy = timezone.localdate()
    compras, cuotas = detalle_estado(estado)
    return render(request, "creditos/estado_cuenta.html", {
        "estado": estado, "compras": compras, "cuotas": cuotas,
        "deuda": None if pagado else calcular_deuda(estado, hoy), "fecha": hoy, "form": None,
        "pago": getattr(estado, "pago", None) if pagado else None, "para_cliente": True,
    })
