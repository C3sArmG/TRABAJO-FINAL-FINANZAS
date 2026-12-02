"""Pruebas de t16: ajustes de la ayuda tras la evaluación con perfiles de usuario."""
from django.urls import reverse

from creditos.tablero import proximo_vencimiento_del_cliente
from creditos.tests import test_compras as base
from creditos.tests.test_tablero import HOY, BaseT10, D
from cuentas.models import Usuario
from cuentas.tests import CLAVE
from clientes.models import Cliente


class AyudaDelNegocio(base.BaseCompras):
    def setUp(self):
        super().setUp()
        self.ingresar()

    def test_nueva_compra_muestra_el_maximo_de_cuotas_junto_al_credito(self):
        respuesta = self.client.get(reverse("creditos:nueva_compra"), {"cliente": self.cliente.pk})
        self.assertContains(respuesta, "Máximo de cuotas")
        self.assertEqual(respuesta.context["credito"].max_cuotas, 6)
        self.assertContains(respuesta, "Desde 2 hasta el máximo pactado con el cliente, que ves junto a su crédito.")

    def test_la_vista_previa_explica_la_tem(self):
        respuesta = self.enviar()
        self.assertContains(respuesta, "Tasa efectiva mensual: el interés que se cobra por cada mes de deuda.")

    def test_corte_y_pagos_sin_comandos_tecnicos(self):
        respuesta = self.client.get(reverse("creditos:cortes"))
        self.assertNotContains(respuesta, "manage.py")
        self.assertContains(respuesta, "Si un día se te pasó, elige esa fecha.")

    def test_nuevo_cliente_explica_los_valores_sugeridos(self):
        respuesta = self.client.get(reverse("clientes:nuevo_cliente"))
        self.assertContains(respuesta, "Normalmente solo ajustas el límite de crédito.")
        self.assertContains(respuesta, "Déjala vacía si la tasa es efectiva.")
        self.assertContains(respuesta, "Con 1, el cliente solo puede comprar a pago único.")


class ProximoVencimientoDelCliente(BaseT10):
    def test_la_proxima_cuota_sin_pagar_desde_hoy(self):
        self.compra_b()  # cuota 1 venció el 26/11 (está en mora); la siguiente es la 2, el 26/12
        proximo = proximo_vencimiento_del_cliente(self.cliente, HOY)
        self.assertEqual((proximo.detalle, proximo.monto, proximo.fecha.isoformat()),
                         ("Cuota 2 de 4", D("95.66"), "2026-12-26"))

    def test_sin_deudas_no_hay_proximo(self):
        self.assertIsNone(proximo_vencimiento_del_cliente(self.cliente, HOY))

    def test_el_panel_del_cliente_lo_muestra(self):
        usuario = Usuario.objects.create_user("ana", password=CLAVE, rol=Usuario.Rol.CLIENTE, tienda=self.tienda)
        Cliente.objects.filter(pk=self.cliente.pk).update(usuario=usuario)
        self.compra_b()
        self.client.login(username="ana", password=CLAVE)
        panel = self.client.get(reverse("cuentas:panel_cliente"))
        self.assertContains(panel, "Lo próximo que vence:")
        self.assertContains(panel, "cuota 2 de 4")
        self.assertContains(panel, "26/12/2026")


class FechaDePagoEnCuotas(base.BaseCompras):
    def test_la_hoja_resumen_aclara_que_la_primera_cuota_es_un_mes_despues(self):
        self.ingresar()
        aviso = "En cuotas, aquí termina el periodo de gracia; la primera cuota vence un mes después."
        self.assertContains(self.enviar(), aviso)  # vista previa
        cuotas = base.registrar_revisada(self.cliente, [(self.producto, D("48"))], "CUOTAS", 3,
                                         base.lima(2026, 9, 15), self.negocio)
        self.assertContains(self.client.get(reverse("creditos:resumen_compra", args=[cuotas.pk])), aviso)
        unico = base.registrar_revisada(self.cliente, [(self.producto, D("1"))], "PAGO_UNICO", None,
                                        base.lima(2026, 9, 16), self.negocio)
        self.assertNotContains(self.client.get(reverse("creditos:resumen_compra", args=[unico.pk])), aviso)
