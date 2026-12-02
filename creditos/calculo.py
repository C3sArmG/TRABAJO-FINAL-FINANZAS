"""Cálculo financiero del sistema (t2). Ver docs/specs/02-calculo.md.

Son funciones puras: no leen ni escriben en la base de datos. Así se pueden
probar con los casos del informe y reutilizar en compras, corte y pagos.

Convenciones del Anexo A del enunciado:
- Año de 360 días y mes de 30 (30/360).
- Montos redondeados a 2 decimales y tasas a 7, con `Decimal` (nunca `float`).
"""
import calendar
from dataclasses import dataclass, field
from datetime import date, datetime, time
from decimal import ROUND_HALF_UP, Decimal

from django.utils import timezone

CERO = Decimal("0")
UNO = Decimal("1")
TREINTA = Decimal("30")

EFECTIVA = "EFECTIVA"
NOMINAL = "NOMINAL"


# --- Redondeo ----------------------------------------------------------------

def redondear_monto(valor):
    """Monto a 2 decimales (S/ 0.005 sube a 0.01)."""
    return Decimal(valor).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def redondear_tasa(valor):
    """Tasa a 7 decimales."""
    return Decimal(valor).quantize(Decimal("0.0000001"), rounding=ROUND_HALF_UP)


def _factor(tasa, dias):
    """(1 + tasa)^(dias/30): cuánto crece S/ 1 en `dias` días con una tasa mensual."""
    return (UNO + Decimal(tasa)) ** (Decimal(dias) / TREINTA)


# --- Fechas ------------------------------------------------------------------

def dias360(f1, f2):
    """Días entre dos fechas con la convención 30/360 (el día 31 cuenta como 30)."""
    d1, d2 = min(f1.day, 30), min(f2.day, 30)
    return (f2.year - f1.year) * 360 + (f2.month - f1.month) * 30 + (d2 - d1)


def fecha_del_mes(anio, mes, dia):
    """Ese día del mes o, si no existe (30 de febrero), el último día del mes."""
    ultimo = calendar.monthrange(anio, mes)[1]
    return date(anio, mes, min(dia, ultimo))


def sumar_meses(fecha, meses, dia):
    """El día `dia` del mes que está `meses` meses después de `fecha`."""
    total = fecha.year * 12 + (fecha.month - 1) + meses
    return fecha_del_mes(total // 12, total % 12 + 1, dia)


def asignar_ciclo(fecha_hora_compra, dia_corte, hora_corte, dia_pago):
    """Devuelve (fecha de corte, fecha de pago) del ciclo al que pertenece la compra.

    Si la compra es posterior al día y hora de corte del mes, pasa al mes
    siguiente. Se compara al minuto: con corte 23:59, las 23:59:30 aún entran.
    """
    if timezone.is_aware(fecha_hora_compra):
        # El corte es a la hora de Lima, no a la hora UTC en que se guarda.
        fecha_hora_compra = timezone.localtime(fecha_hora_compra).replace(tzinfo=None)
    momento = fecha_hora_compra.replace(second=0, microsecond=0)

    anio, mes = momento.year, momento.month
    corte = datetime.combine(fecha_del_mes(anio, mes, dia_corte), _al_minuto(hora_corte))
    if momento > corte:
        anio, mes = (anio + 1, 1) if mes == 12 else (anio, mes + 1)
    return fecha_del_mes(anio, mes, dia_corte), fecha_del_mes(anio, mes, dia_pago)


def _al_minuto(hora):
    return time(hora.hour, hora.minute)


# --- Tasas -------------------------------------------------------------------

def convertir_a_tem(tipo, valor, periodo, capitalizacion=None):
    """Convierte la tasa pactada en tasa efectiva mensual (TEM), con 7 decimales.

    `valor` es la tasa como fracción (3 % = 0.03); `periodo` y `capitalizacion`
    están en días (30 = mensual, 360 = anual).
    """
    valor = Decimal(valor)
    if tipo == NOMINAL:
        if not capitalizacion:
            raise ValueError("La tasa nominal necesita el periodo de capitalización.")
        m = Decimal(periodo) / Decimal(capitalizacion)  # capitalizaciones en el periodo
        tep = (UNO + valor / m) ** m - UNO
    elif tipo == EFECTIVA:
        tep = valor
    else:
        raise ValueError(f"Tipo de tasa desconocido: {tipo}")
    # Tasa equivalente de 30 días: (1 + TEP)^(30/periodo) − 1.
    return redondear_tasa((UNO + tep) ** (TREINTA / Decimal(periodo)) - UNO)


# --- Pago único --------------------------------------------------------------

def interes_pago_unico(importe, tem, dias):
    """Interés compensatorio de una compra que se paga de una vez en la fecha de pago."""
    return redondear_monto(Decimal(importe) * (_factor(tem, dias) - UNO))


# --- Cuotas (método francés vencido simple ordinario) ------------------------

@dataclass(frozen=True)
class FilaCronograma:
    numero: int
    fecha_vencimiento: date
    saldo_inicial: Decimal
    interes: Decimal
    amortizacion: Decimal
    cuota: Decimal
    saldo_final: Decimal


@dataclass(frozen=True)
class Cronograma:
    capital_capitalizado: Decimal  # importe más el interés de los días de gracia
    cuota_fija: Decimal
    filas: list = field(default_factory=list)

    @property
    def total_intereses(self):
        return sum((f.interes for f in self.filas), CERO)


def generar_cronograma(importe, tem, dias_gracia, n, fecha_pago, dia_pago):
    """Capitaliza la deuda por los días de gracia y genera las n cuotas fijas.

    La primera cuota vence un mes después de la fecha de pago del ciclo. La
    última se ajusta para que el saldo termine exactamente en 0.
    """
    importe, tem = Decimal(importe), Decimal(tem)
    if n < 1:
        raise ValueError("El número de cuotas debe ser al menos 1.")
    if importe <= 0 or tem < 0 or dias_gracia < 0:
        raise ValueError("Importe positivo, tasa y días de gracia no negativos.")

    capital = redondear_monto(importe * _factor(tem, dias_gracia))
    if tem == 0:
        cuota = redondear_monto(capital / n)
    else:
        # R = Cg × TEM / (1 − (1 + TEM)^−n)
        cuota = redondear_monto(capital * tem / (UNO - (UNO + tem) ** -n))

    filas = []
    saldo = capital
    for k in range(1, n + 1):
        interes = redondear_monto(saldo * tem)
        if k == n:
            # Ajuste por redondeo: la última cuota amortiza todo lo que queda.
            amortizacion = saldo
            monto = redondear_monto(amortizacion + interes)
        else:
            amortizacion = redondear_monto(cuota - interes)
            monto = cuota
        saldo_final = redondear_monto(saldo - amortizacion)
        filas.append(FilaCronograma(
            numero=k,
            fecha_vencimiento=sumar_meses(fecha_pago, k, dia_pago),
            saldo_inicial=saldo,
            interes=interes,
            amortizacion=amortizacion,
            cuota=monto,
            saldo_final=saldo_final,
        ))
        saldo = saldo_final
    return Cronograma(capital_capitalizado=capital, cuota_fija=cuota, filas=filas)


# --- Mora --------------------------------------------------------------------

def dias_mora(fecha_pago, fecha_efectiva):
    """Días de atraso (30/360). Si paga a tiempo o antes, 0."""
    return max(0, dias360(fecha_pago, fecha_efectiva))


def interes_compensatorio_mora(deuda_vencida, tem, dias):
    """Interés compensatorio que sigue corriendo durante los días de atraso.

    Según el material del curso (separata Tasa descontada, pp. 9–10), en la mora
    se cobran el interés moratorio y también el compensatorio, sobre la misma deuda
    vencida y por los mismos días: DV × ((1 + TEM)^(dias/30) − 1).
    """
    if dias <= 0:
        return redondear_monto(CERO)
    return redondear_monto(Decimal(deuda_vencida) * (_factor(tem, dias) - UNO))


def interes_moratorio(deuda_vencida, tem_mora, dias):
    """Interés por mora sobre la deuda que debió pagarse en la fecha de pago."""
    if dias <= 0:
        return redondear_monto(CERO)
    return redondear_monto(Decimal(deuda_vencida) * (_factor(tem_mora, dias) - UNO))


# --- TCEA --------------------------------------------------------------------

def calcular_tcea(flujos, iteraciones=100):
    """Tasa de costo efectivo anual de una operación.

    `flujos` es una lista de (fecha, monto): el primero es el importe recibido
    en negativo y los demás, lo que se paga. Busca por bisección la tasa
    mensual que hace cero el valor actual y la convierte a anual.
    """
    if len(flujos) < 2:
        raise ValueError("Se necesitan al menos dos flujos.")
    fecha_inicial = flujos[0][0]
    plazos = [(Decimal(dias360(fecha_inicial, f)), Decimal(m)) for f, m in flujos]

    def valor_actual(tasa):
        return sum((m / (UNO + tasa) ** (d / TREINTA) for d, m in plazos), CERO)

    inferior, superior = CERO, UNO
    for _ in range(iteraciones):
        tasa = (inferior + superior) / 2
        # Si el valor actual sigue positivo, la tasa real es mayor.
        if valor_actual(tasa) > 0:
            inferior = tasa
        else:
            superior = tasa
    return redondear_tasa((UNO + tasa) ** 12 - UNO)
