"""Pruebas de t10: dashboard del negocio y pantallas del cliente (cronograma y estados de cuenta).

Reloj fijo el 01/12/2026 (base de test_compras). Casos B y D de la spec 02.
"""
from datetime import date
from decimal import Decimal

from django.urls import reverse

from clientes.models import Cliente
from creditos.corte import calcular_deuda, proceso_diario, registrar_pago
from creditos.models import EstadoCuenta
from creditos.tablero import proximos_vencimientos, tablero, total_por_cobrar
from creditos.tests import test_compras as base
from cuentas.models import Usuario
from cuentas.tests import CLAVE

D = Decimal
lima = base.lima
HOY = date(2026, 12, 1)


class BaseT10(base.BaseCompras):
    def compra_b(self, cliente=None):
        return base.registrar_revisada(
            cliente or self.cliente, [(self.producto, D("35"))], "CUOTAS", 4, lima(2026, 10, 10), self.negocio
        )

    def compra_d(self, cliente=None):
        return base.registrar_revisada(
            cliente or self.cliente, [(self.producto, D("20"))], "PAGO_UNICO", None, lima(2026, 10, 5), self.negocio
        )

    def otro_cliente(self):
        return base.crear_cliente(self.tienda, dni="00000002")


class Tablero(BaseT10):
    def test_cifras_con_un_pago_unico_en_mora_y_una_compra_en_cuotas(self):
        otro = self.otro_cliente()
        self.compra_d()  # S/ 200 + 4.18, vence el 26/10
        self.compra_b(otro)  # 4 cuotas de 95.66 (la última 95.65)
        for dia in (date(2026, 10, 20), date(2026, 10, 27)):
            proceso_diario(dia)  # el pago único queda en mora
        t = tablero(self.tienda, HOY)
        self.assertEqual((t.creditos_activos, t.clientes_con_deuda), (2, 2))
        self.assertEqual(t.total_por_cobrar, D("204.18") + D("382.63"))
        self.assertEqual(t.capital_por_cobrar, D("200.00") + D("355.56"))
        self.assertEqual([m.cliente for m in t.clientes_en_mora], [self.cliente])
        estado = EstadoCuenta.objects.get(cliente=self.cliente)
        self.assertEqual(t.clientes_en_mora[0].deuda_a_hoy, calcular_deuda(estado, HOY).total)
        self.assertEqual(t.clientes_en_mora[0].dias_mora, 35)  # del 26/10 al 01/12 (30/360)
        self.assertEqual(t.situaciones["EN_MORA"][1], 1)
        self.assertEqual(t.situaciones["AL_DIA"][1], 1)

    def test_vencido_sin_proceso_diario_ya_cuenta_como_mora(self):
        self.compra_b()
        proceso_diario(date(2026, 11, 20))  # cuota 1, vence el 26/11; el proceso no corrió después
        t = tablero(self.tienda, HOY)
        self.assertEqual([(m.cliente, m.dias_mora) for m in t.clientes_en_mora], [(self.cliente, 5)])
        self.assertEqual(t.situaciones["EN_MORA"][1], 1)

    def test_proximos_vencimientos_en_30_dias(self):
        self.compra_b()
        proximos = proximos_vencimientos(self.tienda, HOY)
        self.assertEqual([(v.fecha, v.detalle, v.monto) for v in proximos],
                         [(date(2026, 12, 26), "Cuota 2 de 4", D("95.66"))])  # la 1.ª (26/11) ya pasó

    def test_lo_pagado_ya_no_se_cobra(self):
        self.compra_d()
        estado = proceso_diario(date(2026, 10, 20)).generados[0]
        registrar_pago(estado, date(2026, 10, 26), D("204.18"), "EFECTIVO", self.negocio)
        self.assertEqual(total_por_cobrar(self.tienda), D("0"))
        t = tablero(self.tienda, HOY)
        self.assertEqual((t.creditos_activos, t.situaciones["CANCELADO"][1]), (0, 1))

    def test_pantalla_y_acceso(self):
        self.compra_b()
        self.ingresar()
        self.assertContains(self.client.get(reverse("cuentas:panel_negocio")), reverse("creditos:dashboard"))
        pantalla = self.client.get(reverse("creditos:dashboard"))
        self.assertContains(pantalla, "Total por cobrar")
        self.assertContains(pantalla, "S/ 382.63")
        self.assertContains(pantalla, "Cuota 2 de 4")
        self.assertContains(pantalla, "Ningún cliente está en mora.")
        Usuario.objects.create_user("vecino3", password=CLAVE, rol=Usuario.Rol.CLIENTE, tienda=self.tienda)
        self.client.login(username="vecino3", password=CLAVE)
        self.assertEqual(self.client.get(reverse("creditos:dashboard")).status_code, 403)

    def test_cada_tienda_ve_solo_sus_cifras(self):
        self.compra_b()
        self.assertEqual(tablero(self.otra_tienda, HOY).total_por_cobrar, D("0"))


class ElClienteSoloVeLoSuyo(BaseT10):
    def setUp(self):
        super().setUp()
        self.usuario = Usuario.objects.create_user(
            "ana", password=CLAVE, rol=Usuario.Rol.CLIENTE, tienda=self.tienda
        )
        Cliente.objects.filter(pk=self.cliente.pk).update(usuario=self.usuario)
        self.otro = self.otro_cliente()
        self.mia = self.compra_b()
        self.ajena = self.compra_d(self.otro)
        proceso_diario(date(2026, 10, 20))  # estado de cuenta del otro (pago único)
        proceso_diario(date(2026, 11, 20))  # estado de cuenta propio (cuota 1)
        self.mi_estado = EstadoCuenta.objects.get(cliente=self.cliente)
        self.estado_ajeno = EstadoCuenta.objects.get(cliente=self.otro)
        self.client.login(username="ana", password=CLAVE)

    def test_mi_cuenta_muestra_solo_lo_propio(self):
        panel = self.client.get(reverse("cuentas:panel_cliente"))
        self.assertContains(panel, "Crédito disponible")
        self.assertContains(panel, reverse("creditos:mi_compra", args=[self.mia.pk]))
        self.assertContains(panel, reverse("creditos:mi_estado_cuenta", args=[self.mi_estado.pk]))
        self.assertNotContains(panel, reverse("creditos:mi_compra", args=[self.ajena.pk]))
        self.assertNotContains(panel, reverse("creditos:mi_estado_cuenta", args=[self.estado_ajeno.pk]))

    def test_cronograma_propio_con_estado_de_cada_cuota(self):
        pantalla = self.client.get(reverse("creditos:mi_compra", args=[self.mia.pk]))
        self.assertContains(pantalla, "Cronograma de 4 cuotas")
        self.assertContains(pantalla, "Vencida")  # la 1.ª venció el 26/11 y no se pagó
        self.assertContains(pantalla, "Pendiente")  # las demás aún no vencen
        self.assertContains(pantalla, "Volver a mi cuenta")
        self.assertNotContains(pantalla, "Registrar otra compra")

    def test_estado_de_cuenta_propio_con_la_deuda_a_hoy_y_sin_pago(self):
        pantalla = self.client.get(reverse("creditos:mi_estado_cuenta", args=[self.mi_estado.pk]))
        deuda = calcular_deuda(self.mi_estado, HOY)  # venció el 26/11: 5 días de atraso
        self.assertContains(pantalla, "Lo que debes al 01/12/2026")
        self.assertContains(pantalla, f"S/ {deuda.total}")
        self.assertNotContains(pantalla, 'name="accion"')
        self.assertContains(pantalla, reverse("creditos:mi_compra", args=[self.mia.pk]))

    def test_lo_de_otro_cliente_responde_404(self):
        for url in (
            reverse("creditos:mi_compra", args=[self.ajena.pk]),
            reverse("creditos:mi_estado_cuenta", args=[self.estado_ajeno.pk]),
        ):
            self.assertEqual(self.client.get(url).status_code, 404)

    def test_el_cliente_no_entra_a_las_pantallas_del_negocio(self):
        for url in (
            reverse("creditos:resumen_compra", args=[self.mia.pk]),
            reverse("creditos:estado_cuenta", args=[self.mi_estado.pk]),
            reverse("creditos:cortes"),
            reverse("clientes:clientes"),
        ):
            self.assertEqual(self.client.get(url).status_code, 403)

    def test_usuario_cliente_sin_ficha(self):
        Usuario.objects.create_user("sin_ficha", password=CLAVE, rol=Usuario.Rol.CLIENTE, tienda=self.tienda)
        self.client.login(username="sin_ficha", password=CLAVE)
        self.assertContains(self.client.get(reverse("cuentas:panel_cliente")), "aún no está ligado")
        self.assertEqual(self.client.get(reverse("creditos:mi_compra", args=[self.mia.pk])).status_code, 404)

    def test_el_negocio_no_usa_las_pantallas_del_cliente(self):
        self.ingresar()
        self.assertEqual(self.client.get(reverse("creditos:mi_compra", args=[self.mia.pk])).status_code, 403)
