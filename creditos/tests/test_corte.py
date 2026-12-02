"""Pruebas de t9: corte, proceso diario, mora, pago e imputación. Spec 06.

Casos B, D y E de docs/specs/02-calculo.md (TEM 3 %, mora 5 %, corte 20 a las
23:59, pago 26). Se reutiliza la base de test_compras (reloj fijo el 01/12/2026).
"""
import io
from datetime import date
from decimal import Decimal

from django.core.management import call_command
from django.urls import reverse

from auditoria.models import Auditoria
from creditos.corte import (
    PagoRechazado,
    Situacion,
    calcular_deuda,
    generar_estado_cuenta,
    proceso_diario,
    registrar_pago,
    situacion_cliente,
)
from creditos.models import Compra, Cuota, EstadoCuenta, Pago
from creditos.servicios import CompraRechazada, simular_compra
from creditos.tests import test_compras as base
from cuentas.models import Usuario
from cuentas.tests import CLAVE

D = Decimal
lima = base.lima


class BaseCorte(base.BaseCompras):
    def compra_b(self):
        """Caso B: S/ 350 el 10/10/2026 en 4 cuotas (35 x S/ 10.00)."""
        return base.registrar_revisada(
            self.cliente, [(self.producto, D("35"))], "CUOTAS", 4, lima(2026, 10, 10), self.negocio
        )

    def compra_d(self):
        """Caso D: S/ 200 el 05/10/2026 en pago único (20 x S/ 10.00)."""
        return base.registrar_revisada(
            self.cliente, [(self.producto, D("20"))], "PAGO_UNICO", None, lima(2026, 10, 5), self.negocio
        )

    def estado_b(self):
        self.compra_b()
        proceso_diario(date(2026, 11, 20))
        return EstadoCuenta.objects.get(cliente=self.cliente, fecha_corte=date(2026, 11, 20))


class CasoE(BaseCorte):
    def test_mora_de_4_dias_sobre_95_66_con_el_compensatorio_que_sigue_corriendo(self):
        estado = EstadoCuenta.objects.create(
            cliente=self.cliente, fecha_corte=date(2026, 11, 20), fecha_pago=date(2026, 11, 26),
            total_capital=D("84.99"), total_interes=D("10.67"), total_a_pagar=D("95.66"),
        )
        deuda = calcular_deuda(estado, date(2026, 11, 30))
        # Spec 02: mora 0.62 (95.66 + 0.62 = 96.28). Material del curso: el compensatorio
        # también corre esos 4 días: 95.66 × (1.03^(4/30) − 1) = 0.38. Total 96.66.
        self.assertEqual((deuda.deuda_vencida, deuda.dias_mora, deuda.interes_mora), (D("95.66"), 4, D("0.62")))
        self.assertEqual((deuda.interes_compensatorio_mora, deuda.total), (D("0.38"), D("96.66")))
        a_tiempo = calcular_deuda(estado, date(2026, 11, 26))
        self.assertEqual(
            (a_tiempo.dias_mora, a_tiempo.interes_mora, a_tiempo.interes_compensatorio_mora, a_tiempo.total),
            (0, D("0.00"), D("0.00"), D("95.66")),
        )


class ListadoDeCorte(BaseCorte):
    def test_caso_b_la_primera_cuota_entra_en_el_corte_de_noviembre(self):
        self.compra_b()
        self.assertEqual(proceso_diario(date(2026, 10, 20)).generados, [])  # en octubre no vence nada
        resultado = proceso_diario(date(2026, 11, 20))
        self.assertEqual(len(resultado.generados), 1)
        estado = resultado.generados[0]
        self.assertEqual((estado.fecha_corte, estado.fecha_pago), (date(2026, 11, 20), date(2026, 11, 26)))
        self.assertEqual((estado.total_capital, estado.total_interes, estado.total_a_pagar),
                         (D("84.99"), D("10.67"), D("95.66")))
        self.assertEqual(list(estado.cuotas.values_list("numero", flat=True)), [1])
        self.assertEqual(estado.estado, EstadoCuenta.Estado.POR_VENCER)
        self.assertTrue(Auditoria.objects.filter(tabla="estado_cuenta", operacion="INSERT").exists())

    def test_caso_d_pago_unico_en_el_corte_de_octubre(self):
        compra = self.compra_d()
        estado = proceso_diario(date(2026, 10, 20)).generados[0]
        self.assertEqual((estado.fecha_pago, estado.total_capital, estado.total_interes, estado.total_a_pagar),
                         (date(2026, 10, 26), D("200.00"), D("4.18"), D("204.18")))
        compra.refresh_from_db()
        self.assertEqual(compra.estado_cuenta, estado)

    def test_repetir_el_proceso_no_duplica(self):
        self.compra_d()
        proceso_diario(date(2026, 10, 20))
        segundo = proceso_diario(date(2026, 10, 20))
        self.assertEqual(segundo.generados, [])
        self.assertEqual(EstadoCuenta.objects.count(), 1)
        mismo = generar_estado_cuenta(self.cliente, date(2026, 10, 20))
        self.assertEqual(EstadoCuenta.objects.count(), 1)
        self.assertEqual(mismo.total_a_pagar, D("204.18"))

    def test_un_dia_que_no_es_de_corte_no_genera_nada(self):
        self.compra_d()
        self.assertEqual(proceso_diario(date(2026, 10, 19)).generados, [])
        self.assertFalse(EstadoCuenta.objects.exists())

    def test_el_boton_respeta_la_hora_de_corte(self):
        self.compra_d()
        antes = proceso_diario(date(2026, 10, 20), momento=lima(2026, 10, 20, 23, 59))
        self.assertEqual(antes.generados, [])  # a las 23:59 aún se puede comprar en este ciclo
        despues = proceso_diario(date(2026, 10, 20), momento=lima(2026, 10, 21, 0, 5))
        self.assertEqual(len(despues.generados), 1)

    def test_el_comando(self):
        self.compra_d()
        salida = io.StringIO()
        call_command("proceso_diario", "--fecha", "2026-10-20", stdout=salida)
        self.assertIn("20/10/2026: 1 estado(s) de cuenta generado(s), 0 pasado(s) a mora.", salida.getvalue())


class MoraYPago(BaseCorte):
    def test_pasa_a_mora_y_bloquea_compras(self):
        estado = self.estado_b()
        proceso_diario(date(2026, 11, 26))  # el día de pago aún no está en mora
        estado.refresh_from_db()
        self.assertEqual(estado.estado, EstadoCuenta.Estado.POR_VENCER)
        self.assertEqual(situacion_cliente(self.cliente, date(2026, 11, 26)), Situacion.POR_VENCER)
        # Pasada la fecha de pago ya está en mora, aunque el proceso diario no haya corrido.
        self.assertEqual(situacion_cliente(self.cliente, date(2026, 11, 27)), Situacion.EN_MORA)
        resultado = proceso_diario(date(2026, 11, 27))
        self.assertEqual(resultado.a_mora, [estado])
        estado.refresh_from_db()
        self.assertEqual(estado.estado, EstadoCuenta.Estado.EN_MORA)
        self.assertEqual(estado.cuotas.get().estado, Cuota.Estado.VENCIDA)
        self.assertEqual(situacion_cliente(self.cliente), Situacion.EN_MORA)
        with self.assertRaisesMessage(CompraRechazada, "deuda vencida"):
            simular_compra(self.cliente, [(self.producto, D("1"))], "PAGO_UNICO", None, lima(2026, 11, 28))

    def test_imputacion_con_la_primera_cuota_del_caso_b(self):
        estado = self.estado_b()
        proceso_diario(date(2026, 11, 27))
        pago = registrar_pago(estado, date(2026, 11, 30), D("96.66"), "EFECTIVO", self.negocio)
        self.assertEqual((pago.dias_mora, pago.interes_moratorio, pago.interes_compensatorio_mora),
                         (4, D("0.62"), D("0.38")))
        # 1.º mora 0.62; 2.º interés 10.67 de la cuota + 0.38 de los días de mora; 3.º capital.
        self.assertEqual((pago.a_mora, pago.a_interes, pago.a_capital, pago.monto_pagado),
                         (D("0.62"), D("11.05"), D("84.99"), D("96.66")))
        estado.refresh_from_db()
        self.assertEqual(estado.estado, EstadoCuenta.Estado.PAGADO)
        cuota = estado.cuotas.get()
        self.assertEqual(cuota.estado, Cuota.Estado.PAGADA)
        self.assertEqual(cuota.compra.estado, Compra.Estado.PENDIENTE)  # le quedan 3 cuotas
        self.assertEqual(situacion_cliente(self.cliente), Situacion.AL_DIA)
        self.assertEqual(
            set(Auditoria.objects.filter(tabla__in=["pago", "estado_cuenta"]).values_list("tabla", "operacion")),
            {("pago", "INSERT"), ("estado_cuenta", "INSERT"), ("estado_cuenta", "UPDATE")},
        )
        # Ya al día, puede volver a comprar.
        simular_compra(self.cliente, [(self.producto, D("1"))], "PAGO_UNICO", None, lima(2026, 11, 30, 12))

    def test_un_pago_parcial_se_rechaza(self):
        estado = self.estado_b()
        for monto in ("96.00", "95.66", "96.28", "100.00"):
            with self.subTest(monto=monto), self.assertRaisesMessage(PagoRechazado, "No se aceptan pagos parciales"):
                registrar_pago(estado, date(2026, 11, 30), D(monto), "EFECTIVO", self.negocio)
        self.assertFalse(Pago.objects.exists())
        estado.refresh_from_db()
        self.assertNotEqual(estado.estado, EstadoCuenta.Estado.PAGADO)

    def test_pago_unico_a_tiempo_cancela_al_cliente(self):
        compra = self.compra_d()
        estado = proceso_diario(date(2026, 10, 20)).generados[0]
        pago = registrar_pago(estado, date(2026, 10, 26), D("204.18"), "YAPE_PLIN", self.negocio)
        self.assertEqual((pago.a_mora, pago.a_interes, pago.a_capital), (D("0.00"), D("4.18"), D("200.00")))
        compra.refresh_from_db()
        self.assertEqual(compra.estado, Compra.Estado.PAGADA)
        self.assertEqual(situacion_cliente(self.cliente), Situacion.CANCELADO)

    def test_la_compra_en_cuotas_queda_pagada_con_su_ultima_cuota(self):
        estado = self.estado_b()
        compra = estado.cuotas.get().compra
        registrar_pago(estado, date(2026, 11, 26), D("95.66"), "EFECTIVO", self.negocio)
        self.assertEqual(Compra.objects.get(pk=compra.pk).estado, Compra.Estado.PENDIENTE)
        # Las cuotas 2 y 3 ya se pagaron en sus cortes; falta la 4.ª (26/02/2027).
        compra.cuotas.filter(numero__in=[2, 3]).update(estado=Cuota.Estado.PAGADA)
        with base.mock.patch("django.utils.timezone.now", return_value=lima(2027, 3, 1)):
            ultimo = proceso_diario(date(2027, 2, 20)).generados[0]
            self.assertEqual(ultimo.total_a_pagar, D("95.65"))
            registrar_pago(ultimo, date(2027, 2, 26), D("95.65"), "EFECTIVO", self.negocio)
        compra.refresh_from_db()
        self.assertEqual(compra.estado, Compra.Estado.PAGADA)

    def test_reglas_de_la_fecha_y_del_estado(self):
        estado = self.estado_b()
        casos = {
            "anterior a la compra": (date(2026, 10, 9), "anterior a las compras incluidas"),
            "futura": (date(2026, 12, 2), "no puede ser futura"),
        }
        for nombre, (fecha, mensaje) in casos.items():
            with self.subTest(nombre), self.assertRaisesMessage(PagoRechazado, mensaje):
                registrar_pago(estado, fecha, D("95.66"), "EFECTIVO", self.negocio)
        registrar_pago(estado, date(2026, 11, 26), D("95.66"), "EFECTIVO", self.negocio)
        with self.assertRaisesMessage(PagoRechazado, "ya está pagado"):
            registrar_pago(estado, date(2026, 11, 26), D("95.66"), "EFECTIVO", self.negocio)

    def test_otra_tienda_no_puede_registrar_el_pago(self):
        estado = self.estado_b()
        otro = Usuario.objects.create_user(
            "otro", password=CLAVE, rol=Usuario.Rol.ADMIN_NEGOCIO, tienda=self.otra_tienda
        )
        with self.assertRaisesMessage(PagoRechazado, "No tienes permiso"):
            registrar_pago(estado, date(2026, 11, 26), D("95.66"), "EFECTIVO", otro)


class PantallasDeCorte(BaseCorte):
    def setUp(self):
        super().setUp()
        self.ingresar()

    def test_el_boton_genera_y_lista_los_estados(self):
        self.compra_d()
        respuesta = self.client.post(reverse("creditos:cortes"), {"fecha": "2026-10-20"}, follow=True)
        self.assertContains(respuesta, "1 estado(s) de cuenta generado(s)")
        self.assertContains(respuesta, "S/ 204.18")
        self.assertContains(self.client.get(reverse("cuentas:panel_negocio")), reverse("creditos:cortes"))

    def test_fecha_futura_rechazada_en_el_boton(self):
        respuesta = self.client.post(reverse("creditos:cortes"), {"fecha": "2026-12-05"})
        self.assertContains(respuesta, "La fecha no puede ser futura.")

    def test_pagar_desde_la_pantalla_con_mora_como_item_separado(self):
        estado = self.estado_b()
        url = reverse("creditos:estado_cuenta", args=[estado.pk])
        calculo = self.client.post(url, {"accion": "calcular", "fecha_pago": "2026-11-30", "medio_pago": "EFECTIVO"})
        self.assertContains(calculo, "Intereses por mora")
        self.assertContains(calculo, "S/ 0.62")
        self.assertContains(calculo, "4 días de atraso")
        self.assertContains(calculo, "S/ 0.38")
        self.assertContains(calculo, "Interés compensatorio por los días de mora")
        self.assertContains(calculo, 'value="96.66"')
        parcial = self.client.post(url, {"accion": "pagar", "fecha_pago": "2026-11-30", "monto": "90.00", "medio_pago": "EFECTIVO"})
        self.assertContains(parcial, "No se aceptan pagos parciales")
        pago = self.client.post(url, {"accion": "pagar", "fecha_pago": "2026-11-30", "monto": "96.66", "medio_pago": "EFECTIVO"}, follow=True)
        self.assertContains(pago, "Pago registrado.")
        self.assertContains(pago, "1.º mora S/ 0.62 · 2.º interés S/ 11.05 · 3.º capital S/ 84.99")

    def test_otra_tienda_y_el_cliente_no_entran(self):
        estado = self.estado_b()
        Usuario.objects.create_user("otro", password=CLAVE, rol=Usuario.Rol.ADMIN_NEGOCIO, tienda=self.otra_tienda)
        self.client.login(username="otro", password=CLAVE)
        self.assertEqual(self.client.get(reverse("creditos:estado_cuenta", args=[estado.pk])).status_code, 404)
        self.assertNotContains(self.client.get(reverse("creditos:cortes")), "Prueba, Cliente")
        Usuario.objects.create_user("vecino2", password=CLAVE, rol=Usuario.Rol.CLIENTE, tienda=self.tienda)
        self.client.login(username="vecino2", password=CLAVE)
        self.assertEqual(self.client.get(reverse("creditos:cortes")).status_code, 403)

    def test_la_ficha_del_cliente_muestra_situacion_y_estados(self):
        self.estado_b()
        ficha = self.client.get(reverse("clientes:detalle_cliente", args=[self.cliente.pk]))
        # Al 01/12 la cuota del 26/11 ya venció: se ve "En mora" aunque el proceso diario no corrió.
        self.assertContains(ficha, "En mora")
        self.assertNotContains(ficha, "Por vencer</span>")
        self.assertContains(ficha, reverse("creditos:estado_cuenta", args=[EstadoCuenta.objects.get().pk]))
