from decimal import Decimal

from django.db import IntegrityError, transaction
from django.test import TestCase

from cuentas.models import Tienda

from .models import Producto


class ProductoTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.tienda = Tienda.objects.create(ruc="20123456789", nombre_comercial="A", direccion="X")
        cls.otra = Tienda.objects.create(ruc="20987654321", nombre_comercial="B", direccion="Y")

    def producto(self, **extra):
        datos = dict(
            tienda=self.tienda, descripcion="Arroz 1 kg",
            precio_contado=Decimal("4.00"), precio_lista=Decimal("4.50"),
        )
        datos.update(extra)
        return Producto.objects.create(**datos)

    def test_genera_el_codigo_siguiente_dentro_de_la_tienda(self):
        self.assertEqual(self.producto().codigo_producto, "P00001")
        self.assertEqual(self.producto(descripcion="Azúcar").codigo_producto, "P00002")
        self.assertEqual(self.producto(tienda=self.otra).codigo_producto, "P00001")

    def test_codigo_unico_por_tienda(self):
        self.producto(codigo_producto="ARR-1")
        with self.assertRaises(IntegrityError), transaction.atomic():
            self.producto(codigo_producto="ARR-1")

    def test_precio_de_lista_no_puede_ser_menor_al_contado(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            self.producto(precio_lista=Decimal("3.00"))

    def test_precio_de_contado_debe_ser_positivo(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            self.producto(precio_contado=Decimal("0"), precio_lista=Decimal("1.00"))
