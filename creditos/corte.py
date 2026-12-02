"""Corte, pagos y mora (t9). Ver docs/specs/06-corte-pagos.md.

- `generar_estado_cuenta(cliente, fecha_corte)`: el listado de la fecha de corte.
- `proceso_diario(fecha, ...)`: genera los listados del día de corte y pasa a
  mora lo que venció. Lo usan el comando `proceso_diario` y el botón de la pantalla.
- `calcular_deuda(estado_cuenta, fecha)` y `registrar_pago(...)`: el pago total
  con su interés moratorio y la imputación mora → interés → capital.
- `situacion_cliente(cliente)`: EN_MORA, POR_VENCER, CANCELADO o AL_DIA.

Todo el cálculo viene de `calculo.py`; aquí solo se aplican las reglas y se guarda.
"""
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal

from django.db import transaction
from django.db.models import Max, Q
from django.utils import timezone

from auditoria.models import Auditoria
from auditoria.servicios import registrar
from clientes.models import Cliente, CondicionCredito

from .calculo import (
    convertir_a_tem,
    dias_mora,
    interes_compensatorio_mora,
    fecha_del_mes,
    interes_moratorio,
    redondear_monto,
    sumar_meses,
)
from .models import Compra, Cuota, EstadoCuenta, Pago
from .moneda import formatear_soles
from .servicios import saldo_deudor

CERO = Decimal("0")


class PagoRechazado(Exception):
    """El pago no cumple una regla. El mensaje es para el usuario."""


class Situacion:
    """Situación del cliente (spec 06), en orden de prioridad."""

    EN_MORA = "EN_MORA"
    POR_VENCER = "POR_VENCER"
    CANCELADO = "CANCELADO"
    AL_DIA = "AL_DIA"

    ETIQUETAS = {
        EN_MORA: "En mora",
        POR_VENCER: "Por vencer",
        CANCELADO: "Cancelado",
        AL_DIA: "Al día",
    }


# --- Listado de corte --------------------------------------------------------

def condicion_del_corte(cliente, fecha_corte):
    """Condición que rige un estado de cuenta: la vigente en su fecha de corte
    (propuesta P4 del README de specs). También da la tasa moratoria."""
    return CondicionCredito.vigente_de(cliente, fecha_corte)


def _pendientes_del_corte(cliente, fecha_corte, siguiente_corte):
    """Compras de pago único de ese corte y cuotas que vencen en ese ciclo, aún sin listar.

    Las compras de pago único guardan su propia fecha de corte. Las cuotas vencen
    el día de pago de cada mes: entran las que vencen después de este corte y hasta
    el siguiente (así un cambio de día de pago en las condiciones no deja cuotas fuera).
    """
    compras = Compra.objects.filter(
        cliente=cliente, modalidad_pago=Compra.Modalidad.PAGO_UNICO,
        estado=Compra.Estado.PENDIENTE, estado_cuenta__isnull=True, fecha_corte=fecha_corte,
    ).order_by("fecha_hora_compra", "pk")
    cuotas = Cuota.objects.filter(
        compra__cliente=cliente, estado_cuenta__isnull=True,
        fecha_vencimiento__gt=fecha_corte, fecha_vencimiento__lte=siguiente_corte,
    ).exclude(estado=Cuota.Estado.PAGADA).select_related("compra").order_by(
        "compra__fecha_hora_compra", "compra_id", "numero"
    )
    return list(compras), list(cuotas)


@transaction.atomic
def generar_estado_cuenta(cliente, fecha_corte, usuario=None):
    """Arma el estado de cuenta del cliente para `fecha_corte`, o devuelve el que ya existe.

    Reúne las compras de pago único de ese corte y las cuotas que vencen en ese
    ciclo; guarda el total de capital, de interés y a pagar, en estado POR_VENCER.
    Ejecutarlo dos veces no duplica el estado de cuenta. Devuelve None si el
    cliente no tiene nada que pagar en ese ciclo.
    """
    cliente = Cliente.objects.select_for_update().get(pk=cliente.pk)
    existente = EstadoCuenta.objects.filter(cliente=cliente, fecha_corte=fecha_corte).first()
    if existente is not None:
        return existente

    condicion = condicion_del_corte(cliente, fecha_corte)
    if condicion is None:
        return None
    siguiente = sumar_meses(fecha_corte, 1, condicion.dia_corte)
    compras, cuotas = _pendientes_del_corte(cliente, fecha_corte, siguiente)
    if not compras and not cuotas:
        return None

    # Las compras de pago único traen su fecha de pago; si solo hay cuotas, es la
    # fecha de pago del ciclo según la condición vigente.
    fecha_pago = (
        compras[0].fecha_pago if compras
        else fecha_del_mes(fecha_corte.year, fecha_corte.month, condicion.dia_pago)
    )
    capital = sum((c.importe for c in compras), CERO) + sum((c.amortizacion for c in cuotas), CERO)
    interes = sum((c.interes_compensatorio for c in compras), CERO) + sum((c.interes for c in cuotas), CERO)
    estado = EstadoCuenta.objects.create(
        cliente=cliente, fecha_corte=fecha_corte, fecha_pago=fecha_pago,
        total_capital=redondear_monto(capital), total_interes=redondear_monto(interes),
        total_a_pagar=redondear_monto(capital + interes),
    )
    Compra.objects.filter(pk__in=[c.pk for c in compras]).update(estado_cuenta=estado)
    Cuota.objects.filter(pk__in=[c.pk for c in cuotas]).update(estado_cuenta=estado)
    registrar(
        usuario, "estado_cuenta", Auditoria.Operacion.INSERT, estado.pk,
        despues=_datos_estado(estado) | {
            "compras": [str(c.pk) for c in compras],
            "cuotas": [f"{c.compra_id}-{c.numero}" for c in cuotas],
        },
    )
    return estado


def _datos_estado(estado):
    return {
        "cliente": str(estado.cliente_id),
        "fecha_corte": estado.fecha_corte.isoformat(),
        "fecha_pago": estado.fecha_pago.isoformat(),
        "total_capital": str(estado.total_capital),
        "total_interes": str(estado.total_interes),
        "total_a_pagar": str(estado.total_a_pagar),
        "estado": estado.estado,
    }


@dataclass
class LineaCompra:
    """Una compra de pago único en el listado: importe, días e interés."""

    compra: Compra
    importe: Decimal
    dias: int
    interes: Decimal

    @property
    def total(self):
        return self.importe + self.interes


def detalle_estado(estado):
    """Compras (ordenadas por fecha) y cuotas del estado de cuenta, para mostrarlo."""
    compras = [
        LineaCompra(c, c.importe, c.dias, c.interes_compensatorio)
        for c in estado.compras.order_by("fecha_hora_compra", "pk")
    ]
    cuotas = list(
        estado.cuotas.select_related("compra").order_by("compra__fecha_hora_compra", "compra_id", "numero")
    )
    return compras, cuotas


# --- Proceso diario ----------------------------------------------------------

def es_dia_de_corte(condicion, fecha):
    return fecha_del_mes(fecha.year, fecha.month, condicion.dia_corte) == fecha


@dataclass
class ResultadoProceso:
    generados: list
    a_mora: list


def proceso_diario(fecha, *, tienda=None, momento=None, usuario=None):
    """Lo que pasa cada día (spec 06). `tienda` limita el proceso a una tienda (el botón).

    1. Si `fecha` es día de corte de un cliente y ya pasó la hora de corte, genera
       su estado de cuenta. `momento` es la hora actual (el botón la pasa: antes de
       la hora de corte no se genera); el comando, sin `momento`, procesa el día completo.
    2. Los estados POR_VENCER cuya fecha de pago ya pasó pasan a EN_MORA, y sus
       cuotas pendientes a VENCIDA.
    """
    clientes = Cliente.objects.all()
    if tienda is not None:
        clientes = clientes.filter(tienda=tienda)

    generados = []
    for cliente in clientes.order_by("pk"):
        condicion = CondicionCredito.vigente_de(cliente, fecha)
        if condicion is None or not es_dia_de_corte(condicion, fecha):
            continue
        if momento is not None and _antes_del_corte(momento, fecha, condicion):
            continue
        if EstadoCuenta.objects.filter(cliente=cliente, fecha_corte=fecha).exists():
            continue  # ya se generó: el proceso se puede repetir sin duplicar
        estado = generar_estado_cuenta(cliente, fecha, usuario=usuario)
        if estado is not None:
            generados.append(estado)

    a_mora = _pasar_a_mora(fecha, clientes, usuario)
    return ResultadoProceso(generados, a_mora)


def _antes_del_corte(momento, fecha, condicion):
    local = timezone.localtime(momento) if timezone.is_aware(momento) else momento
    if local.date() > fecha:
        return False
    hora = local.time().replace(second=0, microsecond=0)
    return local.date() < fecha or hora <= condicion.hora_corte.replace(second=0, microsecond=0)


@transaction.atomic
def _pasar_a_mora(fecha, clientes, usuario):
    vencidos = list(
        EstadoCuenta.objects.select_for_update().filter(
            cliente__in=clientes, estado=EstadoCuenta.Estado.POR_VENCER, fecha_pago__lt=fecha,
        )
    )
    for estado in vencidos:
        antes = _datos_estado(estado)
        estado.estado = EstadoCuenta.Estado.EN_MORA
        estado.save(update_fields=["estado"])
        estado.cuotas.filter(estado=Cuota.Estado.PENDIENTE).update(estado=Cuota.Estado.VENCIDA)
        registrar(
            usuario, "estado_cuenta", Auditoria.Operacion.UPDATE, estado.pk,
            antes=antes, despues=_datos_estado(estado),
        )
    return vencidos


# --- Pago --------------------------------------------------------------------

@dataclass
class Deuda:
    deuda_vencida: Decimal
    interes_mora: Decimal  # interés moratorio
    interes_compensatorio_mora: Decimal  # el compensatorio que sigue corriendo en la mora
    dias_mora: int
    total: Decimal


def _tems_del_estado(estado):
    """(TEM compensatoria, TEM moratoria) de la condición vigente en el corte (P4)."""
    c = condicion_del_corte(estado.cliente, estado.fecha_corte)
    return (
        convertir_a_tem(c.tipo_tasa_c, c.valor_tasa_c, c.periodo_c, c.capitalizacion_c),
        convertir_a_tem(c.tipo_tasa_m, c.valor_tasa_m, c.periodo_m, c.capitalizacion_m),
    )


def calcular_deuda(estado, fecha):
    """Lo que se debe pagar el día `fecha`: el total del estado de cuenta y, por los
    días de atraso, el interés moratorio y el compensatorio que sigue corriendo
    (material del curso: separata Tasa descontada, pp. 9–10). A tiempo, ambos son 0."""
    dias = dias_mora(estado.fecha_pago, fecha)
    tem, tem_mora = _tems_del_estado(estado)
    mora = interes_moratorio(estado.total_a_pagar, tem_mora, dias)
    compensatorio = interes_compensatorio_mora(estado.total_a_pagar, tem, dias)
    return Deuda(
        estado.total_a_pagar, mora, compensatorio, dias, estado.total_a_pagar + mora + compensatorio
    )


@transaction.atomic
def registrar_pago(estado, fecha_efectiva, monto, medio, usuario):
    """Registra el pago total del estado de cuenta e imputa mora → interés → capital.

    No hay pagos parciales: `monto` debe ser exactamente el total a la fecha.
    Marca como PAGADA cada compra de pago único y cada cuota del estado; una compra
    en cuotas queda PAGADA cuando se paga su última cuota.
    """
    estado = EstadoCuenta.objects.select_for_update().select_related("cliente").get(pk=estado.pk)
    if usuario is None or getattr(usuario, "tienda_id", None) != estado.cliente.tienda_id:
        raise PagoRechazado("No tienes permiso para registrar pagos de este cliente.")
    if estado.estado == EstadoCuenta.Estado.PAGADO or Pago.objects.filter(estado_cuenta=estado).exists():
        raise PagoRechazado("Este estado de cuenta ya está pagado.")
    if not isinstance(fecha_efectiva, date) or isinstance(fecha_efectiva, datetime):
        raise PagoRechazado("La fecha de pago no es válida.")
    if fecha_efectiva > timezone.localdate():
        raise PagoRechazado("La fecha de pago no puede ser futura.")
    ultima_compra = _ultima_compra_incluida(estado)
    if ultima_compra is not None and fecha_efectiva < ultima_compra:
        raise PagoRechazado(
            f"La fecha de pago no puede ser anterior a las compras incluidas ({ultima_compra:%d/%m/%Y})."
        )
    if medio not in Pago.Medio.values:
        raise PagoRechazado("Elige un medio de pago válido.")

    deuda = calcular_deuda(estado, fecha_efectiva)
    monto = redondear_monto(Decimal(str(monto)))
    if monto != deuda.total:
        raise PagoRechazado(
            f"El pago debe ser el total: {formatear_soles(deuda.total)}. "
            "No se aceptan pagos parciales."
        )

    # Imputación (spec 06): 1.º mora, 2.º interés compensatorio (el del estado de
    # cuenta más el que corrió durante la mora), 3.º capital.
    pago = Pago.objects.create(
        estado_cuenta=estado, usuario=usuario, fecha_pago_efectiva=fecha_efectiva,
        dias_mora=deuda.dias_mora, deuda_vencida=deuda.deuda_vencida,
        interes_moratorio=deuda.interes_mora,
        interes_compensatorio_mora=deuda.interes_compensatorio_mora,
        a_mora=deuda.interes_mora,
        a_interes=estado.total_interes + deuda.interes_compensatorio_mora,
        a_capital=estado.total_capital,
        monto_pagado=monto, medio_pago=medio,
    )
    antes = _datos_estado(estado)
    estado.estado = EstadoCuenta.Estado.PAGADO
    estado.save(update_fields=["estado"])
    estado.compras.update(estado=Compra.Estado.PAGADA)
    estado.cuotas.update(estado=Cuota.Estado.PAGADA)
    _cerrar_compras_en_cuotas(estado)

    registrar(usuario, "pago", Auditoria.Operacion.INSERT, pago.pk, despues=_datos_pago(pago))
    registrar(
        usuario, "estado_cuenta", Auditoria.Operacion.UPDATE, estado.pk,
        antes=antes, despues=_datos_estado(estado),
    )
    return pago


def _ultima_compra_incluida(estado):
    fechas = [
        estado.compras.aggregate(f=Max("fecha_hora_compra"))["f"],
        Compra.objects.filter(cuotas__estado_cuenta=estado).aggregate(f=Max("fecha_hora_compra"))["f"],
    ]
    fechas = [timezone.localtime(f).date() for f in fechas if f is not None]
    return max(fechas, default=None)


def _cerrar_compras_en_cuotas(estado):
    for compra in Compra.objects.filter(cuotas__estado_cuenta=estado).distinct():
        if not compra.cuotas.exclude(estado=Cuota.Estado.PAGADA).exists():
            compra.estado = Compra.Estado.PAGADA
            compra.save(update_fields=["estado"])


def _datos_pago(pago):
    return {
        "estado_cuenta": str(pago.estado_cuenta_id),
        "fecha_pago_efectiva": pago.fecha_pago_efectiva.isoformat(),
        "dias_mora": str(pago.dias_mora),
        "deuda_vencida": str(pago.deuda_vencida),
        "interes_moratorio": str(pago.interes_moratorio),
        "interes_compensatorio_mora": str(pago.interes_compensatorio_mora),
        "a_mora": str(pago.a_mora),
        "a_interes": str(pago.a_interes),
        "a_capital": str(pago.a_capital),
        "monto_pagado": str(pago.monto_pagado),
        "medio_pago": pago.medio_pago,
    }


# --- Situación del cliente ---------------------------------------------------

def estados_vencidos(qs, hoy):
    """Estados de cuenta en mora a la fecha `hoy`: los EN_MORA y también los POR_VENCER
    cuya fecha de pago ya pasó (vencidos aunque el proceso diario aún no los marcó).
    Es el mismo criterio con el que t8 bloquea las compras (`deuda_vencida`)."""
    return qs.filter(
        Q(estado=EstadoCuenta.Estado.EN_MORA)
        | Q(estado=EstadoCuenta.Estado.POR_VENCER, fecha_pago__lt=hoy)
    )


def situacion_cliente(cliente, hoy=None):
    """EN_MORA, POR_VENCER, CANCELADO o AL_DIA, en ese orden (spec 06), a la fecha `hoy`."""
    hoy = hoy or timezone.localdate()
    if estados_vencidos(cliente.estados_cuenta.all(), hoy).exists():
        return Situacion.EN_MORA
    if cliente.estados_cuenta.filter(estado=EstadoCuenta.Estado.POR_VENCER).exists():
        return Situacion.POR_VENCER
    if cliente.compras.exists() and saldo_deudor(cliente) == CERO:
        return Situacion.CANCELADO
    return Situacion.AL_DIA
