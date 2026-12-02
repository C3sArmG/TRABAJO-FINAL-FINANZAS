from django.db import models
from django.db.models import F, Q


class Producto(models.Model):
    """Producto o servicio que la tienda vende al contado o al fiado."""

    class UnidadMedida(models.TextChoices):
        UND = "UND", "Unidad"
        KG = "KG", "Kilogramo"
        G = "G", "Gramo"
        L = "L", "Litro"
        ML = "ML", "Mililitro"
        PAQ = "PAQ", "Paquete"
        DOC = "DOC", "Docena"
        SERVICIO = "SERVICIO", "Servicio"

    class ModalidadVenta(models.TextChoices):
        PAGO_UNICO = "PAGO_UNICO", "Pago único"
        CUOTAS = "CUOTAS", "En cuotas"
        AMBAS = "AMBAS", "Ambas"

    class Estado(models.TextChoices):
        ACTIVO = "ACTIVO", "Activo"
        BAJA = "BAJA", "Baja"

    tienda = models.ForeignKey(
        "cuentas.Tienda", on_delete=models.PROTECT, related_name="productos"
    )
    codigo_producto = models.CharField(
        "código",
        max_length=20,
        blank=True,
        help_text="Se genera solo; no puede repetirse en tu tienda.",
    )
    descripcion = models.CharField(
        "descripción",
        max_length=150,
        help_text="Nombre y detalle. Ejemplo: Arroz extra 1 kg.",
    )
    marca = models.CharField(max_length=50, blank=True, help_text="Opcional.")
    proveedor = models.CharField(max_length=100, blank=True, help_text="Opcional.")
    unidad_medida = models.CharField(
        "unidad de medida",
        max_length=8,
        choices=UnidadMedida.choices,
        default=UnidadMedida.UND,
        help_text="Cómo se vende: unidad, kilo, litro, paquete, servicio, etc.",
    )
    imagen = models.ImageField(
        upload_to="productos/",
        null=True,
        blank=True,
        help_text="JPG o PNG de hasta 2 MB.",
    )
    precio_contado = models.DecimalField(
        "precio al contado",
        max_digits=10,
        decimal_places=2,
        help_text="Precio si se paga al momento. Debe ser mayor que 0.",
    )
    precio_lista = models.DecimalField(
        "precio de lista (crédito)",
        max_digits=10,
        decimal_places=2,
        help_text="Precio al fiado. No puede ser menor que el de contado.",
    )
    modalidad_venta = models.CharField(
        "modalidad de venta",
        max_length=10,
        choices=ModalidadVenta.choices,
        default=ModalidadVenta.AMBAS,
        help_text="Si se puede fiar en un solo pago, en cuotas o de ambas formas.",
    )
    estado = models.CharField(
        max_length=6,
        choices=Estado.choices,
        default=Estado.ACTIVO,
        help_text="Un producto dado de baja no se puede vender.",
    )

    class Meta:
        ordering = ["descripcion"]
        constraints = [
            models.UniqueConstraint(
                fields=["tienda", "codigo_producto"], name="producto_codigo_unico_por_tienda"
            ),
            models.CheckConstraint(
                name="producto_precio_contado_positivo", condition=Q(precio_contado__gt=0)
            ),
            models.CheckConstraint(
                name="producto_precio_lista_no_menor_al_contado",
                condition=Q(precio_lista__gte=F("precio_contado")),
            ),
        ]

    def __str__(self):
        return f"{self.codigo_producto} {self.descripcion}".strip()

    def save(self, *args, **kwargs):
        # El informe define el código como autogenerado si no se escribe uno.
        if not self.codigo_producto:
            self.codigo_producto = self._generar_codigo()
        super().save(*args, **kwargs)

    def _generar_codigo(self):
        """P00001, P00002... el siguiente libre dentro de la tienda."""
        existentes = Producto.objects.filter(tienda=self.tienda).values_list(
            "codigo_producto", flat=True
        )
        numeros = [
            int(c[1:]) for c in existentes if c.startswith("P") and c[1:].isdigit()
        ]
        return f"P{(max(numeros) if numeros else 0) + 1:05d}"
