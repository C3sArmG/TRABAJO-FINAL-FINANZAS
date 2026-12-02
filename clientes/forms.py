"""Formularios de clientes y condiciones (t7). Textos de ayuda: docs/specs/07-textos-ayuda.md."""
from decimal import ROUND_HALF_UP, Decimal

from django import forms
from django.contrib.auth.password_validation import validate_password
from django.contrib.auth.validators import UnicodeUsernameValidator

from cuentas.forms import estilo_bootstrap
from cuentas.models import Usuario

from .models import Cliente, CondicionCredito

CIEN = Decimal("100")
SIETE_DECIMALES = Decimal("0.0000001")


class ClienteForm(forms.ModelForm):
    class Meta:
        model = Cliente
        fields = ["dni", "nombres", "apellidos", "direccion", "telefono"]

    def __init__(self, *args, tienda, **kwargs):
        super().__init__(*args, **kwargs)
        self.tienda = tienda
        self.instance.tienda = tienda
        estilo_bootstrap(self)

    def clean_dni(self):
        dni = self.cleaned_data["dni"]
        repetido = (
            Cliente.objects.filter(tienda=self.tienda, dni=dni).exclude(pk=self.instance.pk).exists()
        )
        if repetido:
            raise forms.ValidationError("Ya hay un cliente con ese DNI en tu tienda.")
        return dni


class TasaPorcentajeField(forms.DecimalField):
    """La tasa se escribe en % (3 para 3 %) y se guarda como fracción (0.0300000)."""

    def __init__(self, **kwargs):
        super().__init__(max_digits=12, decimal_places=5, min_value=Decimal("0.00001"), **kwargs)

    def clean(self, value):
        porcentaje = super().clean(value)
        if porcentaje is None:
            return None
        return (porcentaje / CIEN).quantize(SIETE_DECIMALES, rounding=ROUND_HALF_UP)


class CondicionForm(forms.ModelForm):
    """Condiciones de crédito pactadas con el cliente. Solo soles (alcance P1)."""

    # La plantilla muestra la moneda fija (no es un campo): solo soles.
    moneda_fija = CondicionCredito.Moneda.PEN.label

    valor_tasa_c = TasaPorcentajeField(
        label="Tasa compensatoria (%)", help_text="En porcentaje. Ejemplo: 3 para 3 %."
    )
    valor_tasa_m = TasaPorcentajeField(
        label="Tasa moratoria (%)",
        help_text="Se cobra solo por los días de atraso. En porcentaje: 5 para 5 %.",
    )

    class Meta:
        model = CondicionCredito
        fields = [
            "tipo_tasa_c", "periodo_c", "valor_tasa_c", "capitalizacion_c",
            "tipo_tasa_m", "periodo_m", "valor_tasa_m", "capitalizacion_m",
            "limite_credito", "max_cuotas", "dia_corte", "hora_corte", "dia_pago",
        ]
        widgets = {"hora_corte": forms.TimeInput(attrs={"type": "time"}, format="%H:%M")}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Se muestran en porcentaje las tasas guardadas como fracción (o las de por defecto).
        for campo in ("valor_tasa_c", "valor_tasa_m"):
            fraccion = getattr(self.instance, campo, None)
            if fraccion is not None and campo not in self.data:
                self.initial[campo] = (fraccion * CIEN).normalize()
        self.instance.moneda = CondicionCredito.Moneda.PEN
        self.fields["max_cuotas"].min_value = 1
        self.fields["max_cuotas"].max_value = 12
        estilo_bootstrap(self)

    def clean(self):
        datos = super().clean()
        for sufijo in ("c", "m"):  # la capitalización solo aplica a la tasa nominal
            if datos.get(f"tipo_tasa_{sufijo}") == CondicionCredito.TipoTasa.EFECTIVA:
                datos[f"capitalizacion_{sufijo}"] = None
        limite = datos.get("limite_credito")
        if limite is not None and limite <= 0:
            self.add_error("limite_credito", "El límite de crédito debe ser mayor que 0.")
        dia_corte, dia_pago = datos.get("dia_corte"), datos.get("dia_pago")
        if dia_corte is not None and not 1 <= dia_corte <= 29:
            self.add_error("dia_corte", "El día de corte debe estar entre 1 y 29.")
        if dia_pago is not None and not 2 <= dia_pago <= 30:
            self.add_error("dia_pago", "El día de pago debe estar entre 2 y 30.")
        return datos


class AccesoClienteForm(forms.Form):
    """Acceso opcional del cliente para consultar su cuenta (rol CLIENTE)."""

    username = forms.CharField(
        label="Usuario del cliente",
        max_length=50,
        required=False,
        help_text="Opcional. Si lo llenas, el cliente podrá ingresar para ver su cuenta.",
    )
    password1 = forms.CharField(
        label="Contraseña", widget=forms.PasswordInput, required=False,
        help_text="Mínimo 8 caracteres, con letras y números.",
    )
    password2 = forms.CharField(
        label="Repite la contraseña", widget=forms.PasswordInput, required=False,
        help_text="Escríbela igual que arriba.",
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        estilo_bootstrap(self)

    @property
    def pide_acceso(self):
        return bool(self.cleaned_data.get("username"))

    def clean(self):
        datos = super().clean()
        username = datos.get("username")
        clave, repetida = datos.get("password1"), datos.get("password2")
        if not username:
            if clave or repetida:
                self.add_error("username", "Escribe el usuario o deja la contraseña vacía.")
            return datos
        try:
            UnicodeUsernameValidator()(username)
        except forms.ValidationError as error:
            self.add_error("username", error)
        if Usuario.objects.filter(username__iexact=username).exists():
            self.add_error("username", "Ya existe un usuario con ese nombre.")
        if not clave:
            self.add_error("password1", "Escribe la contraseña del cliente.")
        elif clave != repetida:
            self.add_error("password2", "Las contraseñas no coinciden.")
        else:
            try:
                validate_password(clave, Usuario(username=username, rol=Usuario.Rol.CLIENTE))
            except forms.ValidationError as error:
                self.add_error("password1", error)
        return datos
