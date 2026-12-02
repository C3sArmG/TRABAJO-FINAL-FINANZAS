"""Cifras del dashboard del negocio (t10). Ver docs/specs/05-compras-pantallas.md.

Todo sale de lo guardado (compras, cuotas y estados de cuenta) y del cálculo de
`corte.py`; aquí no se recalcula ningún cronograma.
"""
from collections import Counter
from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import Decimal

from django.db.models import F, Sum

from clientes.models import Cliente

from .corte import Situacion, calcular_deuda, estados_vencidos, situacion_cliente
from .models import Compra, Cuota, EstadoCuenta
from .servicios import saldo_deudor

CERO = Decimal("0")
DIAS_PROXIMOS = 30


@dataclass
class Vencimiento:
    """Algo que el cliente debe pagar pronto: una cuota o una compra de pago único."""

    fecha: date
    cliente: Cliente
    compra: Compra
    detalle: str
    monto: Decimal


@dataclass
class ClienteEnMora:
    cliente: Cliente
    dias_mora: int
    deuda_a_hoy: Decimal  # estados en mora + intereses de la mora a la fecha


@dataclass
class Tablero:
    fecha: date
    creditos_activos: int  # compras con algo por pagar
    clientes_con_deuda: int
    total_por_cobrar: Decimal  # cuotas no pagadas + pagos únicos pendientes, con su interés
    capital_por_cobrar: Decimal  # saldo deudor de todos los clientes
    clientes_en_mora: list = field(default_factory=list)
    proximos: list = field(default_factory=list)
    situaciones: dict = field(default_factory=dict)


def _clientes(tienda):
    return Cliente.objects.filter(tienda=tienda)


def total_por_cobrar(tienda):
    """Lo que los clientes deben devolver, sin mora: cuotas no pagadas (cuota completa)
    y compras de pago único pendientes (importe + interés)."""
    cuotas = (
        Cuota.objects.filter(compra__cliente__tienda=tienda)
        .exclude(estado=Cuota.Estado.PAGADA)
        .aggregate(t=Sum("cuota"))["t"]
    )
    unicos = (
        Compra.objects.filter(
            cliente__tienda=tienda, modalidad_pago=Compra.Modalidad.PAGO_UNICO,
            estado=Compra.Estado.PENDIENTE,
        ).aggregate(t=Sum(F("importe") + F("interes_compensatorio")))["t"]
    )
    return (cuotas or CERO) + (unicos or CERO)


def clientes_en_mora(tienda, hoy):
    """Clientes con algún estado de cuenta vencido y lo que deben hoy (con su mora)."""
    resultado = []
    estados = (
        estados_vencidos(EstadoCuenta.objects.filter(cliente__tienda=tienda), hoy)
        .select_related("cliente")
        .order_by("fecha_pago")
    )
    por_cliente = {}
    for estado in estados:
        por_cliente.setdefault(estado.cliente, []).append(estado)
    for cliente, lista in por_cliente.items():
        deudas = [calcular_deuda(e, hoy) for e in lista]
        resultado.append(ClienteEnMora(
            cliente, max(d.dias_mora for d in deudas), sum((d.total for d in deudas), CERO)
        ))
    return sorted(resultado, key=lambda c: (-c.dias_mora, c.cliente.apellidos))


def proximos_vencimientos(tienda, hoy, dias=DIAS_PROXIMOS):
    """Cuotas y pagos únicos sin pagar que vencen de hoy a `dias` días, por fecha."""
    hasta = hoy + timedelta(days=dias)
    items = [
        Vencimiento(
            c.fecha_vencimiento, c.compra.cliente, c.compra,
            f"Cuota {c.numero} de {c.compra.n_cuotas}", c.cuota,
        )
        for c in Cuota.objects.filter(
            compra__cliente__tienda=tienda, fecha_vencimiento__range=(hoy, hasta),
        ).exclude(estado=Cuota.Estado.PAGADA).select_related("compra__cliente")
    ]
    items += [
        Vencimiento(c.fecha_pago, c.cliente, c, "Pago único", c.importe + c.interes_compensatorio)
        for c in Compra.objects.filter(
            cliente__tienda=tienda, modalidad_pago=Compra.Modalidad.PAGO_UNICO,
            estado=Compra.Estado.PENDIENTE, fecha_pago__range=(hoy, hasta),
        ).select_related("cliente")
    ]
    return sorted(items, key=lambda v: (v.fecha, v.cliente.apellidos, v.compra.pk))


def tablero(tienda, hoy):
    clientes = list(_clientes(tienda))
    activos = Compra.objects.filter(cliente__tienda=tienda, estado=Compra.Estado.PENDIENTE)
    situaciones = Counter(situacion_cliente(c, hoy) for c in clientes)
    return Tablero(
        fecha=hoy,
        creditos_activos=activos.count(),
        clientes_con_deuda=activos.values("cliente").distinct().count(),
        total_por_cobrar=total_por_cobrar(tienda),
        capital_por_cobrar=sum((saldo_deudor(c) for c in clientes), CERO),
        clientes_en_mora=clientes_en_mora(tienda, hoy),
        proximos=proximos_vencimientos(tienda, hoy),
        situaciones={
            codigo: (Situacion.ETIQUETAS[codigo], situaciones.get(codigo, 0))
            for codigo in (Situacion.AL_DIA, Situacion.POR_VENCER, Situacion.EN_MORA, Situacion.CANCELADO)
        },
    )


def proximo_vencimiento_del_cliente(cliente, hoy):
    """Lo primero que el cliente debe pagar desde hoy: su próxima cuota o pago único
    sin pagar (t16: el cliente lo ve en su panel sin abrir el cronograma). None si nada."""
    cuota = (
        Cuota.objects.filter(compra__cliente=cliente, fecha_vencimiento__gte=hoy)
        .exclude(estado=Cuota.Estado.PAGADA).select_related("compra")
        .order_by("fecha_vencimiento", "compra_id", "numero").first()
    )
    unico = (
        Compra.objects.filter(
            cliente=cliente, modalidad_pago=Compra.Modalidad.PAGO_UNICO,
            estado=Compra.Estado.PENDIENTE, fecha_pago__gte=hoy,
        ).order_by("fecha_pago", "pk").first()
    )
    opciones = []
    if cuota:
        opciones.append(Vencimiento(
            cuota.fecha_vencimiento, cliente, cuota.compra,
            f"Cuota {cuota.numero} de {cuota.compra.n_cuotas}", cuota.cuota,
        ))
    if unico:
        opciones.append(Vencimiento(unico.fecha_pago, cliente, unico, "Pago único",
                                    unico.importe + unico.interes_compensatorio))
    return min(opciones, key=lambda v: (v.fecha, v.compra.pk), default=None)
