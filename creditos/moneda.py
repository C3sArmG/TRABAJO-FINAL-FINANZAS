"""Formato de montos en soles (t8).

El alcance mínimo del trabajo (P1 del README de specs) es solo soles: no hay
otras monedas ni tipo de cambio. Vive aparte de `templatetags` para que los
servicios no dependan de la capa de plantillas. El texto se arma a mano, sin
depender del idioma del navegador.
"""
from .calculo import redondear_monto

PEN = "PEN"


def formatear_soles(valor):
    """1234.5 -> 'S/ 1,234.50'."""
    return f"S/ {redondear_monto(valor):,.2f}"
