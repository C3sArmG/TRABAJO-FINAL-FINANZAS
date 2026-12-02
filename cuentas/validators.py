import re

from django.core.exceptions import ValidationError
from django.core.validators import RegexValidator

validar_ruc = RegexValidator(r"^\d{11}$", "El RUC debe tener exactamente 11 dígitos.")


class LetrasYNumerosValidator:
    """La contraseña debe tener al menos una letra y al menos un número."""

    def validate(self, password, user=None):
        tiene_letra = re.search(r"[^\W\d_]", password) is not None
        tiene_numero = re.search(r"\d", password) is not None
        if not (tiene_letra and tiene_numero):
            raise ValidationError(
                self.get_help_text(), code="password_sin_letras_y_numeros"
            )

    def get_help_text(self):
        return "La contraseña debe combinar letras y números."
