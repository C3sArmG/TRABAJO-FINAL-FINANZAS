"""Compras, cortes y pagos. Ver docs/specs/05-compras-pantallas.md y 06-corte-pagos.md (t8, t9).

Aquí van los servicios de compras al fiado (t8); t9 agregará los de corte y pagos.

Todo el cálculo viene de `calculo.py`; aquí solo se validan las reglas del
negocio y se guarda. `simular_compra` no escribe nada y la usan tanto la vista
previa como `registrar_compra`, así lo que el usuario ve es lo que se guarda.
"""
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from decimal import Decimal, InvalidOperation
from typing import Optional

from django.db import transaction
from django.db.models import Min, OuterRef, Subquery, Sum
from django.utils import timezone

from auditoria.models import Auditoria
from auditoria.servicios import registrar
from catalogo.models import Producto
from clientes.models import Cliente, CondicionCredito

from .calculo import (
    asignar_ciclo,
    calcular_tcea,
    convertir_a_tem,
    dias360,
    generar_cronograma,
    interes_pago_unico,
    redondear_monto,
)
from .moneda import PEN, formatear_soles
from .models import Compra, Cuota, DetalleCompra, EstadoCuenta

CERO = Decimal("0")
MILESIMA = Decimal("0.001")
# Recomendación del equipo, pendiente de confirmar con el grupo (la spec no
# menciona las compras repetidas): una compra igual a otra del mismo cliente
# registrada hace menos de este tiempo pide confirmación en vez de guardarse sola.
MINUTOS_COMPRA_IDENTICA = 5
MENSAJE_SIN_REVISAR = (
    "Los datos cambiaron o no se revisó la vista previa. "
    "Revisa la vista previa antes de confirmar."
)
# Alcance mínimo (P1 del README de specs): el sistema solo trabaja en soles.
MENSAJE_SOLO_SOLES = "Compra rechazada: el sistema solo admite créditos en soles."
MENSAJE_PRODUCTO_AUSENTE = (
    "Un producto de la compra ya no existe. Revisa la lista de productos."
)


class CompraRechazada(Exception):
    """La compra no cumple una regla del negocio. El mensaje es para el usuario."""


class VistaPreviaDesactualizada(CompraRechazada):
    """Lo que la persona revisó ya no coincide con lo que se calcularía ahora."""


class CompraIdenticaReciente(CompraRechazada):
    """Ya hay una compra idéntica reciente (`previa`) y no se confirmó registrar otra."""

    def __init__(self, previa):
        super().__init__(mensaje_compra_identica(previa))
        self.previa = previa


@dataclass
class LineaSimulada:
    producto: Producto
    cantidad: Decimal
    precio_lista: Decimal
    subtotal: Decimal


@dataclass
class Simulacion:
    """Resultado de calcular una compra sin guardarla."""

    condicion: CondicionCredito
    modalidad: str
    n_cuotas: Optional[int]
    fecha_hora: datetime
    fecha_compra: date  # fecha local (Lima) de la compra
    lineas: list
    importe: Decimal  # Σ subtotales, en soles
    tem: Decimal
    fecha_corte: date
    fecha_pago: date
    dias: int
    capital_capitalizado: Decimal
    interes_gracia: Decimal  # parte del interés que corresponde al periodo de gracia
    cuota_fija: Optional[Decimal]
    interes_compensatorio: Decimal
    total_a_pagar: Decimal
    tcea: Decimal
    filas: list = field(default_factory=list)
    saldo_deudor: Decimal = CERO
    limite: Decimal = CERO
    disponible: Decimal = CERO  # límite - saldo, antes de esta compra
    # Compra idéntica reciente ya guardada (ver `buscar_identica_reciente`), para avisar.
    identica_reciente: Optional[Compra] = None
    # Solo en la vista previa con idéntica: la compra excede el límite, pero se avisa
    # de la idéntica en lugar de rechazar (ver `_verificar_limite`).
    excede_limite: bool = False

    @property
    def filas_visibles(self):
        """Cronograma con la fila de gracia delante, igual que la hoja resumen."""
        return filas_con_gracia(
            self.importe, self.capital_capitalizado, self.fecha_pago, self.filas
        )


@dataclass
class ResumenCredito:
    """Lo que la pantalla muestra junto al cliente: límite, deuda y disponible."""

    limite: Decimal
    saldo_deudor: Decimal
    disponible: Decimal
    max_cuotas: int | None = None


@dataclass
class FilaVisible:
    """Una fila del cronograma tal como se muestra. La de gracia (`numero` None)
    es solo visual: no se guarda como Cuota."""

    numero: Optional[int]
    fecha_vencimiento: date
    saldo_inicial: Decimal
    interes: Decimal
    amortizacion: Decimal
    cuota: Decimal
    saldo_final: Decimal
    estado: str = ""
    es_gracia: bool = False


def filas_con_gracia(importe, capital_capitalizado, fecha_pago, filas):
    """Filas a mostrar: la de gracia y luego las cuotas (calculadas o guardadas).

    La gracia muestra cómo el importe (M) crece hasta el capital capitalizado
    (Cg) entre la compra y la fecha de pago: interés = Cg − M, sin amortización
    ni cuota. Sirve a la vista previa y a la hoja resumen, para que lo que se
    ve antes sea lo que se guarda. Sin cuotas (pago único) no hay filas.
    """
    if not filas:
        return []
    visibles = [
        FilaVisible(
            None, fecha_pago, importe, capital_capitalizado - importe, CERO, CERO,
            capital_capitalizado, es_gracia=True,
        )
    ]
    for fila in filas:
        # Solo las cuotas guardadas tienen estado; se muestra a la fecha de hoy.
        estado = getattr(fila, "estado_a_hoy_display", "")
        visibles.append(
            FilaVisible(
                fila.numero, fila.fecha_vencimiento, fila.saldo_inicial, fila.interes,
                fila.amortizacion, fila.cuota, fila.saldo_final, estado=estado,
            )
        )
    return visibles


def tea_equivalente(tem):
    """TEA equivalente a una TEM, como fracción sin redondear: (1 + TEM)^12 − 1.

    No se redondea aquí: redondear la fracción a 7 decimales antes de pasarla a
    porcentaje cambiaría la última cifra (42.5760900 en vez de 42.5760887 para 3 %).
    """
    return (Decimal(1) + Decimal(tem)) ** 12 - 1


@dataclass
class ResumenCompra:
    """Lo guardado de una compra, ordenado para la hoja resumen (sin recalcular nada)."""

    compra: Compra
    tea: Decimal  # fracción sin redondear, ver `tea_equivalente`
    interes_gracia: Decimal  # capital capitalizado − importe (0 en pago único)
    total_a_pagar: Decimal  # importe + interés compensatorio
    filas: list


def resumen_de_compra(compra):
    """Arma el resumen de una compra con lo que está guardado (compra, detalle, cuotas)."""
    cuotas = list(compra.cuotas.all())
    return ResumenCompra(
        compra=compra,
        tea=tea_equivalente(compra.tem),
        interes_gracia=compra.capital_capitalizado - compra.importe,
        total_a_pagar=compra.importe + compra.interes_compensatorio,
        filas=filas_con_gracia(
            compra.importe, compra.capital_capitalizado, compra.fecha_pago, cuotas
        ),
    )


def saldo_deudor(cliente):
    """Lo que el cliente debe de capital: pagos únicos pendientes más la
    amortización de las cuotas no pagadas (el interés futuro no cuenta contra
    el límite)."""
    unico = Compra.objects.filter(
        cliente=cliente,
        modalidad_pago=Compra.Modalidad.PAGO_UNICO,
        estado=Compra.Estado.PENDIENTE,
    ).aggregate(total=Sum("importe"))["total"]
    cuotas = (
        Cuota.objects.filter(compra__cliente=cliente)
        .exclude(estado=Cuota.Estado.PAGADA)
        .aggregate(total=Sum("amortizacion"))["total"]
    )
    return redondear_monto((unico or CERO) + (cuotas or CERO))


def resumen_de_credito(cliente, fecha):
    """Límite, saldo deudor y disponible del cliente según su condición vigente
    en `fecha` (fecha local). None si no tiene condiciones vigentes ese día."""
    condicion = CondicionCredito.vigente_de(cliente, fecha)
    if condicion is None:
        return None
    saldo = saldo_deudor(cliente)
    # Si el límite se bajó por debajo de la deuda, el disponible es 0, no negativo.
    disponible = max(condicion.limite_credito - saldo, CERO)
    return ResumenCredito(condicion.limite_credito, saldo, disponible, condicion.max_cuotas)


def _cantidad_valida(producto, cantidad):
    """Convierte la cantidad a Decimal y comprueba que sea > 0 y de hasta 3 decimales."""
    nombre = f"«{producto.descripcion}»"
    try:
        # Se pasa por str: así un float como 0.1 no arrastra su error binario.
        valor = Decimal(str(cantidad))
        if not valor.is_finite():
            raise InvalidOperation
        con_tres_decimales = valor.quantize(MILESIMA)
    except InvalidOperation:
        raise CompraRechazada(f"La cantidad de {nombre} no es un número válido.") from None
    if valor <= 0:
        raise CompraRechazada(f"La cantidad de {nombre} debe ser mayor que 0.")
    if valor != con_tres_decimales:
        raise CompraRechazada(f"La cantidad de {nombre} admite hasta 3 decimales.")
    return valor


def _validar_lineas(items):
    """Devuelve las líneas como (producto, cantidad Decimal) ya validadas."""
    if not items:
        raise CompraRechazada("Agrega al menos un producto a la compra.")
    return [(producto, _cantidad_valida(producto, cantidad)) for producto, cantidad in items]


def _lineas(cliente, items, modalidad):
    """Comprueba cada producto y calcula su subtotal. Devuelve (líneas, importe)."""
    lineas = []
    for producto, cantidad in items:
        if producto.tienda_id != cliente.tienda_id:
            raise CompraRechazada("El producto no pertenece a la tienda del cliente.")
        if producto.estado != Producto.Estado.ACTIVO:
            raise CompraRechazada(f"El producto «{producto.descripcion}» está dado de baja.")
        if producto.modalidad_venta not in (Producto.ModalidadVenta.AMBAS, modalidad):
            raise CompraRechazada(
                f"El producto «{producto.descripcion}» no se vende en la modalidad elegida."
            )
        subtotal = redondear_monto(cantidad * producto.precio_lista)
        lineas.append(LineaSimulada(producto, cantidad, producto.precio_lista, subtotal))

    # Se redondea cada línea y luego se suma: así el total coincide con el detalle impreso.
    importe = sum((linea.subtotal for linea in lineas), CERO)
    if importe <= 0:
        raise CompraRechazada("El importe de la compra debe ser mayor que 0.")
    return lineas, importe


def _financiamiento(modalidad, importe, tem, dias, n_cuotas, fecha_compra, fecha_pago, dia_pago):
    """Calcula lo que se paga y los flujos para la TCEA.

    Devuelve (capital_capitalizado, cuota_fija, interes_compensatorio, total, filas, flujos).

    interes_compensatorio = total a pagar − importe: todo lo que el cliente paga
    de más. En cuotas es la suma de las cuotas menos el importe, e incluye el
    interés del periodo de gracia (que la spec capitaliza: capital_capitalizado −
    importe, ver `Simulacion.interes_gracia`); en pago único es el interés de los
    días hasta la fecha de pago. capital_capitalizado es el capital sobre el que
    se arma el cronograma (cuotas) o el importe mismo (pago único, donde el
    interés se paga y no se capitaliza).
    """
    if modalidad == Compra.Modalidad.PAGO_UNICO:
        interes = interes_pago_unico(importe, tem, dias)
        total = importe + interes
        flujos = [(fecha_compra, -importe), (fecha_pago, total)]
        return importe, None, interes, total, [], flujos

    cronograma = generar_cronograma(importe, tem, dias, n_cuotas, fecha_pago, dia_pago)
    filas = list(cronograma.filas)
    total = sum((f.cuota for f in filas), CERO)
    flujos = [(fecha_compra, -importe)] + [(f.fecha_vencimiento, f.cuota) for f in filas]
    return (
        cronograma.capital_capitalizado, cronograma.cuota_fija, total - importe,
        total, filas, flujos,
    )


def _mensaje_excede_limite(modalidad, ocupa, disponible):
    """Texto del rechazo por límite. En cuotas explica por qué ocupa más que su importe."""
    mensaje = (
        "Compra rechazada: excede el límite de crédito. "
        f"Disponible: {formatear_soles(max(disponible, CERO))}"
    )
    if modalidad == Compra.Modalidad.CUOTAS:
        mensaje += (
            f". Esta compra en cuotas ocupa {formatear_soles(ocupa)} "
            "(importe más el interés del periodo de gracia)."
        )
    return mensaje


def deuda_vencida(cliente, fecha):
    """Fecha de vencimiento más antigua de lo que el cliente debe y ya venció, o None.

    Una deuda vence al día siguiente de su fecha de pago: ese mismo día aún no
    está vencida. Cuenta como vencido (a) lo que el proceso diario ya marcó
    (cuota VENCIDA, estado de cuenta EN_MORA) y (b) lo pendiente cuya fecha ya
    pasó respecto de `fecha`, aunque el proceso diario no haya corrido todavía.
    Solo consulta: marcar estados es de t9. `fecha` es la fecha local de la compra.
    """
    cuotas = Cuota.objects.filter(compra__cliente=cliente)
    candidatas = [
        cuotas.filter(estado=Cuota.Estado.VENCIDA).aggregate(f=Min("fecha_vencimiento"))["f"],
        cuotas.filter(estado=Cuota.Estado.PENDIENTE, fecha_vencimiento__lt=fecha)
        .aggregate(f=Min("fecha_vencimiento"))["f"],
        Compra.objects.filter(
            cliente=cliente, modalidad_pago=Compra.Modalidad.PAGO_UNICO,
            estado=Compra.Estado.PENDIENTE, fecha_pago__lt=fecha,
        ).aggregate(f=Min("fecha_pago"))["f"],
        EstadoCuenta.objects.filter(cliente=cliente, estado=EstadoCuenta.Estado.EN_MORA)
        .aggregate(f=Min("fecha_pago"))["f"],
    ]
    return min((f for f in candidatas if f is not None), default=None)


def buscar_identica_reciente(cliente, importe, modalidad, n_cuotas, lineas):
    """La compra ya guardada que sea idéntica a la pedida y reciente, o None.

    Idéntica = mismo cliente, mismo importe, misma
    modalidad y n.º de cuotas, y mismas líneas (producto, cantidad, precio de
    lista, comparadas como multiconjunto ordenado). Reciente = registrada hace
    no más de MINUTOS_COMPRA_IDENTICA minutos.

    El tiempo se mide desde que se registró la compra (la fecha y hora de su
    fila INSERT en la auditoría), no desde `fecha_hora_compra`: esa fecha es
    editable y el formulario la fija al abrirse, no al enviarse, así que no dice
    cuándo se hizo el registro. La más reciente queda en `registrada_en`, que
    usa `mensaje_compra_identica`. Una compra sin fila de auditoría (no pasó por
    `registrar_compra`) no tiene `registrada_en` y no cuenta.

    La compra y su auditoría se escriben en la misma transacción, bajo el bloqueo
    del cliente: en READ COMMITTED (PostgreSQL) quien lee ve las dos cosas juntas
    o ninguna, nunca una compra sin su hora de registro.
    """
    desde = timezone.now() - timedelta(minutes=MINUTOS_COMPRA_IDENTICA)
    pedidas = sorted((linea.producto.pk, linea.cantidad, linea.precio_lista) for linea in lineas)
    alta = Auditoria.objects.filter(
        tabla="compra", operacion=Auditoria.Operacion.INSERT, id_registro=OuterRef("pk"),
    ).order_by("fecha_hora").values("fecha_hora")[:1]
    candidatas = (
        Compra.objects.filter(
            cliente=cliente, importe=importe, modalidad_pago=modalidad, n_cuotas=n_cuotas,
        )
        .annotate(registrada_en=Subquery(alta))
        .filter(registrada_en__gte=desde)
        .order_by("-registrada_en", "-pk")
    )
    for compra in candidatas:
        guardadas = sorted(
            compra.detalles.values_list("producto_id", "cantidad", "precio_lista")
        )
        if guardadas == pedidas:
            return compra
    return None


def _plural_minutos(minutos):
    return "1 minuto" if minutos == 1 else f"{minutos} minutos"


def mensaje_compra_identica(previa):
    """Aviso de que `previa` (con `registrada_en`, ver `buscar_identica_reciente`)
    es idéntica a la compra que se quiere registrar ahora."""
    minutos = max(int((timezone.now() - previa.registrada_en).total_seconds() // 60), 0)
    cuando = "hace menos de un minuto" if minutos == 0 else f"hace {_plural_minutos(minutos)}"
    return (
        f"Ya se registró una compra idéntica {cuando} (compra N.º {previa.pk}). "
        "¿Registrar otra?"
    )


def _validar_contexto(cliente, fecha_hora):
    """Reglas que no dependen de lo que se compra: devuelve (fecha_compra, condicion).

    Cliente activo, fecha válida y no futura, condición vigente ese día y en
    soles, y sin deuda vencida. Lanza CompraRechazada si falla alguna.
    """
    # Recomendación del equipo, pendiente de confirmar con el grupo: solo se vende
    # a clientes activos; un cliente dado de baja no puede comprar más.
    if cliente.estado != Cliente.Estado.ACTIVO:
        raise CompraRechazada("El cliente está dado de baja y no puede comprar.")

    if fecha_hora is None or timezone.is_naive(fecha_hora):
        raise CompraRechazada("La fecha y hora de la compra no son válidas.")
    if fecha_hora > timezone.now():
        raise CompraRechazada("La fecha y hora de la compra no pueden ser futuras.")
    # El ciclo y la condición dependen del día en Lima, no del día en UTC.
    fecha_compra = timezone.localtime(fecha_hora).date()

    condicion = CondicionCredito.vigente_de(cliente, fecha_compra)
    if condicion is None:
        raise CompraRechazada("El cliente no tiene condiciones de crédito vigentes en esa fecha.")
    # El modelo admite USD, pero el alcance mínimo del trabajo es solo soles.
    if condicion.moneda != PEN:
        raise CompraRechazada(MENSAJE_SOLO_SOLES)

    # Un cliente moroso no compra más hasta ponerse al día (se desbloquea solo
    # cuando t9 marca sus deudas como pagadas).
    vencida_desde = deuda_vencida(cliente, fecha_compra)
    if vencida_desde is not None:
        raise CompraRechazada(
            "Compra rechazada: el cliente tiene deuda vencida sin pagar desde el "
            f"{vencida_desde:%d/%m/%Y}. Podrá volver a comprar cuando se ponga al día."
        )
    return fecha_compra, condicion


def _validar_cuotas(modalidad, n_cuotas, condicion):
    """En cuotas, de 2 a `max_cuotas` de la condición; el pago único no lleva cuotas."""
    if modalidad == Compra.Modalidad.CUOTAS:
        if n_cuotas is None or not 2 <= n_cuotas <= condicion.max_cuotas:
            raise CompraRechazada(
                f"El número de cuotas debe estar entre 2 y {condicion.max_cuotas}."
            )
    elif n_cuotas is not None:
        raise CompraRechazada("El pago único no lleva número de cuotas.")


def _comprobar_identica(
    cliente, importe, modalidad, n_cuotas, lineas, exigir_confirmacion, confirmar_identica
):
    """Devuelve la compra idéntica reciente (o None) y, si se exige confirmación,
    lanza CompraIdenticaReciente cuando la persona no confirmó justo esa compra."""
    identica = buscar_identica_reciente(cliente, importe, modalidad, n_cuotas, lineas)
    if exigir_confirmacion and identica is not None and confirmar_identica != identica.pk:
        raise CompraIdenticaReciente(identica)
    return identica


def _verificar_limite(modalidad, ocupa, disponible, *, avisar_identica):
    """Rechaza la compra si el capital que ocupa (`ocupa`) supera el disponible.
    Devuelve True solo si excede y no se rechazó por `avisar_identica` (ver abajo).

    Excepción: en la vista previa con una compra idéntica reciente (`avisar_identica`)
    no se rechaza. Ahí el aviso de la idéntica tiene prioridad: un doble envío debe
    explicarse como "ya se registró" y no como "excede el límite" (la primera ya
    ocupó el cupo). Si la persona confirma "Sí, registrar otra", `registrar_compra`
    vuelve a simular sin esa excepción y entonces sí se rechaza por el límite.
    """
    if ocupa <= disponible:  # equivale a saldo + capital ocupado <= límite
        return False
    if avisar_identica:
        return True
    raise CompraRechazada(_mensaje_excede_limite(modalidad, ocupa, disponible))


def simular_compra(
    cliente, items, modalidad, n_cuotas, fecha_hora, *,
    exigir_confirmacion_identica=False, confirmar_identica=None,
):
    """Valida y calcula una compra sin escribir en la base de datos.

    `items` es una lista de (producto, cantidad). Lanza CompraRechazada con un
    mensaje claro si no se cumple alguna regla. Todo va en soles.

    La compra idéntica reciente (si hay) queda en `identica_reciente` para que la
    vista previa avise. `exigir_confirmacion_identica` solo lo usa
    `registrar_compra` (con el cliente ya bloqueado): si hay una idéntica reciente
    y `confirmar_identica` no es su pk, lanza CompraIdenticaReciente. Se comprueba
    antes del límite para que se explique como tal y no como "excede el límite".
    Por la misma razón, sin esa exigencia (vista previa) la idéntica también tiene
    prioridad sobre el rechazo por límite (ver `_verificar_limite`).
    """
    items = _validar_lineas(items)
    fecha_compra, condicion = _validar_contexto(cliente, fecha_hora)

    if modalidad not in (Compra.Modalidad.PAGO_UNICO, Compra.Modalidad.CUOTAS):
        raise CompraRechazada("Elige una modalidad de pago válida.")

    lineas, importe = _lineas(cliente, items, modalidad)
    _validar_cuotas(modalidad, n_cuotas, condicion)

    identica = _comprobar_identica(
        cliente, importe, modalidad, n_cuotas, lineas,
        exigir_confirmacion_identica, confirmar_identica,
    )

    saldo = saldo_deudor(cliente)
    disponible = condicion.limite_credito - saldo

    tem = convertir_a_tem(
        condicion.tipo_tasa_c, condicion.valor_tasa_c,
        condicion.periodo_c, condicion.capitalizacion_c,
    )
    fecha_corte, fecha_pago = asignar_ciclo(
        fecha_hora, condicion.dia_corte, condicion.hora_corte, condicion.dia_pago
    )
    dias = dias360(fecha_compra, fecha_pago)
    capital_capitalizado, cuota_fija, interes_compensatorio, total, filas, flujos = (
        _financiamiento(
            modalidad, importe, tem, dias, n_cuotas, fecha_compra, fecha_pago, condicion.dia_pago
        )
    )

    # El límite se compara con el capital que la compra ocupa: en cuotas es el capital
    # capitalizado (importe + interés de gracia), porque `saldo_deudor` suma las
    # amortizaciones, que juntas valen eso; en pago único es el importe. Así el saldo
    # nunca queda por encima del límite. Por eso va después de calcular el financiamiento.
    excede_limite = _verificar_limite(
        modalidad, capital_capitalizado, disponible,
        avisar_identica=identica is not None and not exigir_confirmacion_identica,
    )

    return Simulacion(
        condicion=condicion, modalidad=modalidad, n_cuotas=n_cuotas,
        fecha_hora=fecha_hora, fecha_compra=fecha_compra, lineas=lineas, importe=importe,
        tem=tem, fecha_corte=fecha_corte, fecha_pago=fecha_pago, dias=dias,
        capital_capitalizado=capital_capitalizado,
        # Interés del periodo de gracia: el capital crece de `importe` a `capital_capitalizado`
        # entre la compra y la fecha de pago (0 en pago único, donde no se capitaliza).
        interes_gracia=capital_capitalizado - importe,
        cuota_fija=cuota_fija, interes_compensatorio=interes_compensatorio,
        total_a_pagar=total, tcea=calcular_tcea(flujos), filas=filas, saldo_deudor=saldo,
        limite=condicion.limite_credito, disponible=disponible, identica_reciente=identica,
        excede_limite=excede_limite,
    )


def huella(simulacion):
    """Resumen estable de lo que la persona ve en la vista previa: los datos de
    entrada y todas las cifras calculadas. Solo texto y listas, para guardarlo en
    la sesión y compararlo con `==` tras el viaje a JSON. Si algo cambia entre la
    vista previa y la confirmación (precios, deuda, condiciones), la huella difiere.
    """
    return {
        "cliente": str(simulacion.condicion.cliente_id),
        "condicion": str(simulacion.condicion.pk),
        "lineas": [
            [str(linea.producto.pk), str(linea.producto), f"{linea.cantidad:.3f}",
             str(linea.precio_lista), str(linea.subtotal)]
            for linea in simulacion.lineas
        ],
        "modalidad": simulacion.modalidad,
        "n_cuotas": str(simulacion.n_cuotas),
        "fecha_hora": simulacion.fecha_hora.isoformat(),
        "importe": str(simulacion.importe),
        "tem": str(simulacion.tem),
        "fecha_corte": simulacion.fecha_corte.isoformat(),
        "fecha_pago": simulacion.fecha_pago.isoformat(),
        "dias": str(simulacion.dias),
        "capital_capitalizado": str(simulacion.capital_capitalizado),
        "cuota_fija": str(simulacion.cuota_fija),
        "interes_compensatorio": str(simulacion.interes_compensatorio),
        "total_a_pagar": str(simulacion.total_a_pagar),
        "tcea": str(simulacion.tcea),
        "saldo_deudor": str(simulacion.saldo_deudor),
        "limite": str(simulacion.limite),
        "disponible": str(simulacion.disponible),
        "identica_reciente": (
            str(simulacion.identica_reciente.pk) if simulacion.identica_reciente else ""
        ),
        "cronograma": [
            [str(fila.numero), fila.fecha_vencimiento.isoformat(), str(fila.saldo_inicial),
             str(fila.interes), str(fila.amortizacion), str(fila.cuota), str(fila.saldo_final)]
            for fila in simulacion.filas
        ],
    }


@transaction.atomic
def registrar_compra(
    cliente, items, modalidad, n_cuotas, fecha_hora, usuario, *,
    huella_revisada, confirmar_identica=None,
):
    """Calcula con `simular_compra` y guarda compra, detalle y cuotas: todo o nada.

    `huella_revisada` es obligatoria (sin valor por defecto): la `huella` de la
    vista previa que vio la persona. Solo se guarda si el cálculo actual, hecho
    bajo el bloqueo del cliente, produce exactamente esa huella; así el servicio
    no permite guardar una compra sin vista previa revisada. Si difiere (o no es
    una huella), lanza VistaPreviaDesactualizada.

    Si ya hay una compra idéntica reciente, lanza CompraIdenticaReciente salvo
    que `confirmar_identica` sea el pk de esa compra (la que la persona vio al
    confirmar "registrar otra").
    """
    # Defensa en profundidad: la vista ya filtra por tienda, pero el servicio no
    # debe registrar una compra de otra tienda ni sin usuario responsable.
    if usuario is None or getattr(usuario, "tienda_id", None) != cliente.tienda_id:
        raise CompraRechazada("No tienes permiso para registrar compras de este cliente.")

    # Se bloquea al cliente hasta terminar: dos compras simultáneas leerían el
    # mismo saldo y podrían superar el límite juntas. Todo lo que sigue (la
    # simulación, la comparación con lo revisado y la búsqueda de la compra
    # idéntica) se lee ya con el bloqueo tomado, así que ve lo que la transacción
    # anterior confirmó (en PostgreSQL, READ COMMITTED).
    #
    # Por qué no se crean dos compras por doble clic en "registrar otra": esa
    # confirmación lleva el pk de la idéntica que la persona vio (`confirmar_identica`).
    # La segunda petición, ya con el bloqueo, encuentra como idéntica más reciente la
    # compra que acaba de crear la primera, cuyo pk es distinto, y vuelve a preguntar.
    cliente = Cliente.objects.select_for_update().get(pk=cliente.pk)
    # Los productos también se releen bajo el bloqueo: un precio cambiado desde que
    # se leyeron no debe colarse en la compra sin que la huella lo note.
    actuales = Producto.objects.in_bulk([producto.pk for producto, _ in items])
    if any(producto.pk not in actuales for producto, _ in items):
        # Se borró entre la vista previa y el bloqueo; no se usa el objeto viejo. Que esté
        # inactivo o ya no se venda en la modalidad lo rechaza `simular_compra` (`_lineas`).
        raise CompraRechazada(MENSAJE_PRODUCTO_AUSENTE)
    items = [(actuales[producto.pk], cant) for producto, cant in items]
    sim = simular_compra(
        cliente, items, modalidad, n_cuotas, fecha_hora,
        exigir_confirmacion_identica=True, confirmar_identica=confirmar_identica,
    )
    if huella_revisada != huella(sim):
        raise VistaPreviaDesactualizada(MENSAJE_SIN_REVISAR)

    compra = _guardar_compra(cliente, sim)

    registrar(
        usuario, "compra", Auditoria.Operacion.INSERT, compra.pk,
        despues=_datos_auditoria_compra(sim, compra),
    )
    return compra


def _guardar_compra(cliente, sim):
    """Escribe la compra, su detalle y sus cuotas a partir de la simulación.

    Debe llamarse dentro de la transacción de `registrar_compra`: todo o nada.
    """
    compra = Compra.objects.create(
        cliente=cliente, condicion=sim.condicion, fecha_hora_compra=sim.fecha_hora,
        modalidad_pago=sim.modalidad, n_cuotas=sim.n_cuotas, importe=sim.importe,
        tem=sim.tem, fecha_corte=sim.fecha_corte,
        fecha_pago=sim.fecha_pago, dias=sim.dias,
        capital_capitalizado=sim.capital_capitalizado, cuota_fija=sim.cuota_fija,
        interes_compensatorio=sim.interes_compensatorio, tcea=sim.tcea,
        estado=Compra.Estado.PENDIENTE,
    )
    DetalleCompra.objects.bulk_create(
        DetalleCompra(
            compra=compra, producto=linea.producto, cantidad=linea.cantidad,
            precio_lista=linea.precio_lista, subtotal=linea.subtotal,
        )
        for linea in sim.lineas
    )
    Cuota.objects.bulk_create(
        Cuota(
            compra=compra, numero=f.numero, fecha_vencimiento=f.fecha_vencimiento,
            saldo_inicial=f.saldo_inicial, interes=f.interes, amortizacion=f.amortizacion,
            cuota=f.cuota, saldo_final=f.saldo_final, estado=Cuota.Estado.PENDIENTE,
        )
        for f in sim.filas
    )
    return compra


def _datos_auditoria_compra(sim, compra):
    """Lo que queda en la bitácora al registrar una compra (todo como texto)."""
    return {
        "cliente": str(compra.cliente_id),
        "modalidad_pago": sim.modalidad,
        "n_cuotas": str(sim.n_cuotas) if sim.n_cuotas else "",
        "fecha_hora_compra": sim.fecha_hora.isoformat(),
        "importe": str(sim.importe),
        "tem": str(sim.tem),
        "fecha_corte": sim.fecha_corte.isoformat(),
        "fecha_pago": sim.fecha_pago.isoformat(),
        "dias": str(sim.dias),
        "total_a_pagar": str(sim.total_a_pagar),
        "cuota_fija": str(sim.cuota_fija) if sim.cuota_fija is not None else "",
        "tcea": str(sim.tcea),
        "capital_capitalizado": str(sim.capital_capitalizado),
        "interes_compensatorio": str(sim.interes_compensatorio),
        "condicion": str(sim.condicion.pk),
        "estado": str(compra.estado),
        "productos": [
            {
                "producto": str(linea.producto.pk),
                "cantidad": str(linea.cantidad),
                "subtotal": str(linea.subtotal),
            }
            for linea in sim.lineas
        ],
    }
