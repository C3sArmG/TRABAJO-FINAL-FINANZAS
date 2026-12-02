"""Formularios de la pantalla "Nueva compra" (t8).

Textos de ayuda: docs/specs/07-textos-ayuda.md.
"""
from decimal import Decimal

from django import forms
from django.forms import BaseFormSet, formset_factory
from django.utils import timezone

from catalogo.models import Producto
from clientes.models import Cliente
from cuentas.permisos import de_la_tienda

from .models import Compra, Pago
from .moneda import formatear_soles

FORMATO_FECHA_HORA = "%Y-%m-%dT%H:%M"  # el que envía <input type="datetime-local">


def _estilo_bootstrap(form):
    for campo in form.fields.values():
        clase = "form-select" if isinstance(campo.widget, forms.Select) else "form-control"
        campo.widget.attrs.setdefault("class", clase)


def _ahora_en_lima():
    """Hora actual de Lima sin segundos (el campo datetime-local no los usa)."""
    return timezone.localtime(timezone.now()).replace(second=0, microsecond=0, tzinfo=None)


class ProductoChoiceField(forms.ModelChoiceField):
    def label_from_instance(self, producto):
        precio = formatear_soles(producto.precio_lista)
        return f"{producto.codigo_producto} · {producto.descripcion} · {precio}"


class CompraForm(forms.Form):
    cliente = forms.ModelChoiceField(
        queryset=Cliente.objects.none(),
        help_text="Elige el cliente que compra al fiado.",
    )
    modalidad = forms.ChoiceField(
        label="Modalidad de pago",
        choices=Compra.Modalidad.choices,
        help_text="Un solo pago en la próxima fecha de pago, o en cuotas mensuales fijas.",
    )
    n_cuotas = forms.IntegerField(
        label="Número de cuotas",
        required=False,
        help_text="Desde 2 hasta el máximo pactado con el cliente, que ves junto a su crédito.",
    )
    fecha_hora = forms.DateTimeField(
        label="Fecha y hora",
        input_formats=[FORMATO_FECHA_HORA, "%Y-%m-%dT%H:%M:%S", "%Y-%m-%d %H:%M"],
        widget=forms.DateTimeInput(attrs={"type": "datetime-local"}, format=FORMATO_FECHA_HORA),
        help_text="Momento de la compra. No puede ser futura.",
    )

    def __init__(self, *args, request, **kwargs):
        super().__init__(*args, **kwargs)
        # Solo clientes activos de la tienda: uno de otra tienda es una opción inválida.
        self.fields["cliente"].queryset = de_la_tienda(
            Cliente.objects.filter(estado=Cliente.Estado.ACTIVO), request
        )
        self.fields["fecha_hora"].initial = _ahora_en_lima
        _estilo_bootstrap(self)

    def clean_fecha_hora(self):
        fecha_hora = self.cleaned_data["fecha_hora"]
        if fecha_hora > timezone.now():
            raise forms.ValidationError("La fecha y hora no pueden ser futuras.")
        return fecha_hora

    def clean(self):
        datos = super().clean()
        modalidad, n_cuotas = datos.get("modalidad"), datos.get("n_cuotas")
        sin_cuotas = n_cuotas is None and "n_cuotas" not in self.errors
        if modalidad == Compra.Modalidad.CUOTAS and sin_cuotas:
            self.add_error("n_cuotas", "Indica en cuántas cuotas se paga.")
        elif modalidad == Compra.Modalidad.PAGO_UNICO:
            # La pantalla muestra siempre el campo de cuotas: en pago único se ignora.
            datos["n_cuotas"] = None
        return datos


class LineaForm(forms.Form):
    producto = ProductoChoiceField(
        queryset=Producto.objects.none(),
        help_text="Elige el producto de la lista; cada opción empieza por su código.",
    )
    cantidad = forms.DecimalField(
        max_digits=10,
        decimal_places=3,
        min_value=Decimal("0.001"),
        help_text="Acepta hasta 3 decimales. Según la unidad del producto. Ejemplo: 2 unidades o 0.500 kg.",
    )

    def __init__(self, *args, request, **kwargs):
        super().__init__(*args, **kwargs)
        # Solo productos activos de la tienda (no se vende lo dado de baja).
        self.fields["producto"].queryset = de_la_tienda(
            Producto.objects.filter(estado=Producto.Estado.ACTIVO), request
        )
        _estilo_bootstrap(self)


class BaseLineasFormSet(BaseFormSet):
    def clean(self):
        super().clean()
        if any(self.errors):
            return
        # Las filas vacías se ignoran; debe quedar al menos una con producto.
        if not self.lineas():
            raise forms.ValidationError("Agrega al menos un producto a la compra.")

    def lineas(self):
        """Lista de (producto, cantidad) de las filas llenas."""
        return [
            (f.cleaned_data["producto"], f.cleaned_data["cantidad"])
            for f in self.forms
            if f.cleaned_data
        ]


LineasFormSet = formset_factory(LineaForm, formset=BaseLineasFormSet, extra=3)


class ProcesoDiarioForm(forms.Form):
    """Fecha a procesar con el botón del proceso diario (t9)."""

    fecha = forms.DateField(
        label="Fecha a procesar",
        widget=forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
        help_text="Genera los estados de cuenta si es día de corte y pasa a mora lo vencido. "
        "No puede ser futura.",
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["fecha"].initial = timezone.localdate
        _estilo_bootstrap(self)

    def clean_fecha(self):
        fecha = self.cleaned_data["fecha"]
        if fecha > timezone.localdate():
            raise forms.ValidationError("La fecha no puede ser futura.")
        return fecha


class PagoForm(forms.Form):
    """Pago total de un estado de cuenta (t9). No hay pagos parciales."""

    fecha_pago = forms.DateField(
        label="Fecha de pago",
        widget=forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
        help_text="Día en que el cliente paga. Si es después del vencimiento, se suma mora.",
    )
    monto = forms.DecimalField(
        label="Monto pagado",
        max_digits=10, decimal_places=2, required=False,
        help_text="Debe ser el total exacto; no se aceptan pagos parciales.",
    )
    medio_pago = forms.ChoiceField(
        label="Medio de pago",
        choices=Pago.Medio.choices,
        help_text="Efectivo, Yape/Plin o transferencia.",
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        _estilo_bootstrap(self)
