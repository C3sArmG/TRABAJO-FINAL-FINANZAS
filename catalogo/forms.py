"""Formulario de productos (t7). Textos de ayuda: docs/specs/07-textos-ayuda.md."""
from django import forms

from cuentas.forms import estilo_bootstrap

from .models import Producto

MAX_IMAGEN = 2 * 1024 * 1024  # 2 MB
FORMATOS_IMAGEN = {"JPEG", "PNG"}


class ProductoForm(forms.ModelForm):
    class Meta:
        model = Producto
        fields = [
            "codigo_producto", "descripcion", "marca", "proveedor", "unidad_medida",
            "precio_contado", "precio_lista", "modalidad_venta", "imagen",
        ]
        widgets = {"imagen": forms.ClearableFileInput(attrs={"accept": "image/jpeg,image/png"})}

    def __init__(self, *args, tienda, **kwargs):
        super().__init__(*args, **kwargs)
        self.tienda = tienda
        self.instance.tienda = tienda
        # Si se deja vacío, el precio de lista es el de contado (spec 04).
        self.fields["precio_lista"].required = False
        self.fields["precio_lista"].help_text = (
            "Precio al fiado. No puede ser menor que el de contado. Si lo dejas vacío, "
            "es igual al de contado."
        )
        estilo_bootstrap(self)

    def clean_codigo_producto(self):
        codigo = self.cleaned_data["codigo_producto"].strip()
        repetido = (
            Producto.objects.filter(tienda=self.tienda, codigo_producto=codigo)
            .exclude(pk=self.instance.pk)
            .exists()
        )
        if codigo and repetido:
            raise forms.ValidationError("Ya hay un producto con ese código en tu tienda.")
        return codigo

    def clean_imagen(self):
        imagen = self.cleaned_data.get("imagen")
        nueva = getattr(imagen, "image", None)  # solo los archivos recién subidos la tienen
        if nueva is None:
            return imagen
        if imagen.size > MAX_IMAGEN:
            raise forms.ValidationError("La imagen pesa más de 2 MB.")
        if nueva.format not in FORMATOS_IMAGEN:
            raise forms.ValidationError("La imagen debe ser JPG o PNG.")
        return imagen

    def clean(self):
        datos = super().clean()
        contado, lista = datos.get("precio_contado"), datos.get("precio_lista")
        if contado is not None and contado <= 0:
            self.add_error("precio_contado", "El precio al contado debe ser mayor que 0.")
        if contado is not None and lista is None and "precio_lista" not in self.errors:
            datos["precio_lista"] = contado
            self.instance.precio_lista = contado
        elif contado is not None and lista is not None and lista < contado:
            self.add_error("precio_lista", "El precio de lista no puede ser menor que el de contado.")
        return datos
