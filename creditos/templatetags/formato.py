"""Filtros de plantilla para cifras (t8).

El texto se arma a mano, sin depender del idioma del navegador, para que
siempre salga igual: S/ 1,234.50 y tasas con 7 decimales.
"""
from decimal import ROUND_HALF_UP, Decimal

from django import template

from creditos.calculo import redondear_tasa
from creditos.moneda import formatear_soles

register = template.Library()


@register.filter
def soles(valor):
    """1234.5 -> 'S/ 1,234.50'."""
    if valor is None or valor == "":
        return "—"
    return formatear_soles(valor)


@register.filter
def tasa(valor):
    """Tasa como fracción con 7 decimales: 0.0300000."""
    if valor is None or valor == "":
        return "—"
    # Redondeo explícito "mitad hacia arriba": format() usaría mitad al par.
    return f"{redondear_tasa(valor):.7f}"


@register.filter
def porcentaje_guardado(valor):
    """Tasa guardada como porcentaje, con todos sus decimales: 0.4258795 -> '42.58795 %'.

    Las tasas se guardan como fracción con 7 decimales, que en porcentaje son 5:
    así no se pierde ni se inventa ninguna cifra (TEM 0.0300000 -> '3.00000 %')."""
    if valor is None or valor == "":
        return "—"
    # Mitad hacia arriba, como los montos; con 7 decimales guardados no hay nada que redondear.
    redondeado = (Decimal(valor) * 100).quantize(Decimal("0.00001"), rounding=ROUND_HALF_UP)
    return f"{redondeado:.5f} %"


@register.filter
def porcentaje7(valor):
    """Fracción como porcentaje con 7 decimales: 0.4257608868 -> '42.5760887 %'.

    Se multiplica la fracción completa y se redondea una sola vez al final."""
    if valor is None or valor == "":
        return "—"
    redondeado = (Decimal(valor) * 100).quantize(Decimal("0.0000001"), rounding=ROUND_HALF_UP)
    return f"{redondeado:.7f} %"


@register.filter
def cantidad(valor):
    """Cantidad con sus 3 decimales: 0.5 -> '0.500'."""
    if valor is None or valor == "":
        return "—"
    redondeada = Decimal(valor).quantize(Decimal("0.001"), rounding=ROUND_HALF_UP)
    return f"{redondeada:,.3f}"


@register.filter
def con_ayuda(campo):
    """Dibuja el campo enlazando su ayuda y sus errores con `aria-describedby`,
    para que el lector de pantalla los lea al enfocar el campo."""
    ids = []
    if campo.help_text:
        ids.append(f"{campo.auto_id}_ayuda")
    if campo.errors:
        ids.append(f"{campo.auto_id}_error")
    atributos = {"aria-describedby": " ".join(ids)} if ids else {}
    if campo.errors:
        atributos["aria-invalid"] = "true"
    return campo.as_widget(attrs=atributos)
