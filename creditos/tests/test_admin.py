"""El admin de Django solo muestra las compras: no las crea, cambia ni borra (t8).

Las compras se registran y modifican por los servicios, que calculan y auditan.
"""
from decimal import Decimal

from django.urls import reverse

from auditoria.models import Auditoria
from creditos.models import Compra, Cuota, DetalleCompra
from creditos.tests import test_compras as base
from cuentas.models import Usuario
from cuentas.tests import CLAVE

D = Decimal


class CompraDeSoloLecturaEnElAdmin(base.BaseCompras):
    def setUp(self):
        super().setUp()
        self.compra = base.registrar_revisada(
            self.cliente, [(self.producto, D("48"))], "CUOTAS", 3, base.lima(2026, 9, 15),
            self.negocio,
        )
        Usuario.objects.create_superuser("super", password=CLAVE)
        self.client.login(username="super", password=CLAVE)

    def test_la_lista_y_el_detalle_se_ven(self):
        lista = self.client.get(reverse("admin:creditos_compra_changelist"))
        self.assertEqual(lista.status_code, 200)
        detalle = self.client.get(reverse("admin:creditos_compra_change", args=[self.compra.pk]))
        self.assertEqual(detalle.status_code, 200)
        self.assertContains(detalle, "480.00")  # importe, solo para leer

    def test_no_hay_formulario_para_guardar_ni_botones_de_alta_o_baja(self):
        detalle = self.client.get(reverse("admin:creditos_compra_change", args=[self.compra.pk]))
        self.assertNotContains(detalle, 'name="_save"')
        self.assertNotContains(detalle, "deletelink")
        lista = self.client.get(reverse("admin:creditos_compra_changelist"))
        self.assertNotContains(lista, "/admin/creditos/compra/add/")

    def test_enviar_cambios_no_modifica_la_compra_ni_su_detalle_ni_sus_cuotas(self):
        antes = {
            "compra": Compra.objects.filter(pk=self.compra.pk).values().get(),
            "detalles": list(DetalleCompra.objects.order_by("pk").values()),
            "cuotas": list(Cuota.objects.order_by("pk").values()),
        }
        auditoria = Auditoria.objects.count()
        url = reverse("admin:creditos_compra_change", args=[self.compra.pk])
        self.client.post(url, {
            "importe": "1.00", "estado": "PAGADA", "_save": "Guardar",
            "detalles-TOTAL_FORMS": 0, "detalles-INITIAL_FORMS": 0,
            "cuotas-TOTAL_FORMS": 0, "cuotas-INITIAL_FORMS": 0,
        })
        self.assertEqual(Compra.objects.filter(pk=self.compra.pk).values().get(), antes["compra"])
        self.assertEqual(list(DetalleCompra.objects.order_by("pk").values()), antes["detalles"])
        self.assertEqual(list(Cuota.objects.order_by("pk").values()), antes["cuotas"])
        self.assertEqual(Auditoria.objects.count(), auditoria)

    def test_borrar_da_403_y_la_compra_sigue(self):
        url = reverse("admin:creditos_compra_delete", args=[self.compra.pk])
        self.assertEqual(self.client.get(url).status_code, 403)
        self.assertEqual(self.client.post(url, {"post": "yes"}).status_code, 403)
        self.assertTrue(Compra.objects.filter(pk=self.compra.pk).exists())
        self.assertEqual(self.compra.cuotas.count(), 3)

    def test_no_se_puede_agregar_una_compra(self):
        url = reverse("admin:creditos_compra_add")
        self.assertEqual(self.client.get(url).status_code, 403)
        self.assertEqual(self.client.post(url, {}).status_code, 403)
