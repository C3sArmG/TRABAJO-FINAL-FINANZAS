"""Pruebas de t14: juego de datos 2 desde las pantallas (docs/pruebas/resultados.md).

Panadería Don Lucho (otro giro), con condiciones distintas a las de la bodega:
TNA 24 % capitalizable diariamente, mora TEA 60 %, corte el 15 a las 20:00,
pago el 25, límite S/ 300 y hasta 3 cuotas. Las cifras esperadas se calcularon
aparte, a mano con las fórmulas del informe (sección 6.3), no con este código.
"""
from datetime import date, datetime
from decimal import Decimal
from io import StringIO
from unittest import mock
from zoneinfo import ZoneInfo

from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse

from catalogo.models import Producto
from clientes.models import Cliente
from creditos.calculo import convertir_a_tem
from creditos.models import Compra, EstadoCuenta, Pago

D = Decimal
AHORA = datetime(2026, 12, 1, 12, 0, tzinfo=ZoneInfo("America/Lima"))
CLAVE = "Prueba2026x"
NUEVA = reverse("creditos:nueva_compra")


class JuegoDos(TestCase):
    def setUp(self):
        reloj = mock.patch("django.utils.timezone.now", return_value=AHORA)
        reloj.start()
        self.addCleanup(reloj.stop)
        call_command("cargar_demo", clave=CLAVE, stdout=StringIO())
        self.client.login(username="lucho", password=CLAVE)

    def cliente(self, nombre):
        return Cliente.objects.get(tienda__ruc="20600000002", nombres=nombre)

    def producto(self, descripcion):
        return Producto.objects.get(tienda__ruc="20600000002", descripcion=descripcion)

    def datos(self, accion, cliente, lineas, modalidad, n_cuotas, fecha):
        datos = {
            "accion": accion, "cliente": self.cliente(cliente).pk, "modalidad": modalidad,
            "n_cuotas": n_cuotas, "fecha_hora": fecha,
            "lineas-TOTAL_FORMS": len(lineas), "lineas-INITIAL_FORMS": 0,
            "lineas-MIN_NUM_FORMS": 0, "lineas-MAX_NUM_FORMS": 1000,
        }
        for i, (descripcion, cantidad) in enumerate(lineas):
            datos[f"lineas-{i}-producto"] = self.producto(descripcion).pk
            datos[f"lineas-{i}-cantidad"] = cantidad
        return datos

    def comprar(self, *args):
        """Vista previa y confirmación, como en la pantalla. Devuelve (previa, compra)."""
        previa = self.client.post(NUEVA, self.datos("previsualizar", *args))
        self.assertEqual(previa.status_code, 200)
        confirmada = self.client.post(NUEVA, self.datos("confirmar", *args))
        self.assertEqual(confirmada.status_code, 302)
        return previa, Compra.objects.order_by("-pk").first()

    def test_tasa_nominal_convertida_a_tem(self):
        condicion = self.cliente("Pedro").condiciones.get()
        self.assertEqual(
            convertir_a_tem(condicion.tipo_tasa_c, condicion.valor_tasa_c, condicion.periodo_c,
                            condicion.capitalizacion_c),
            D("0.0201945"),
        )
        self.assertEqual(
            convertir_a_tem(condicion.tipo_tasa_m, condicion.valor_tasa_m, condicion.periodo_m),
            D("0.0399441"),
        )

    def test_g1_cuotas_antes_del_corte(self):
        previa, compra = self.comprar(
            "Pedro", [("Torta de chocolate", "2"), ("Keke de naranja", "2")], "CUOTAS", "3", "2026-11-03T10:00"
        )
        for cifra in ("121.77", "42.24", "42.25", "25/12/2026", "25/02/2027"):
            self.assertContains(previa, cifra)
        self.assertEqual(
            (compra.importe, compra.fecha_corte, compra.fecha_pago, compra.dias, compra.capital_capitalizado),
            (D("120.00"), date(2026, 11, 15), date(2026, 11, 25), 22, D("121.77")),
        )
        cuotas = [(c.fecha_vencimiento, c.interes, c.amortizacion, c.cuota, c.saldo_final) for c in compra.cuotas.order_by("numero")]
        self.assertEqual(cuotas, [
            (date(2026, 12, 25), D("2.46"), D("39.78"), D("42.24"), D("81.99")),
            (date(2027, 1, 25), D("1.66"), D("40.58"), D("42.24"), D("41.41")),
            (date(2027, 2, 25), D("0.84"), D("41.41"), D("42.25"), D("0.00")),
        ])
        self.assertEqual(compra.tcea, D("0.2714297"))

    def test_g2_despues_de_la_hora_de_corte_pasa_al_ciclo_siguiente(self):
        previa, compra = self.comprar(
            "Elena", [("Torta de chocolate", "1"), ("Keke de naranja", "1")], "PAGO_UNICO", "", "2026-11-15T20:30"
        )
        self.assertContains(previa, "61.62")
        self.assertEqual(
            (compra.fecha_corte, compra.fecha_pago, compra.dias, compra.interes_compensatorio),
            (date(2026, 12, 15), date(2026, 12, 25), 40, D("1.62")),
        )

    def test_g3_pago_unico_con_mora_tea(self):
        self.comprar("Miguel", [("Pan de yema", "100")], "PAGO_UNICO", "", "2026-10-01T09:00")
        corte = self.client.post(reverse("creditos:cortes"), {"fecha": "2026-10-15"}, follow=True)
        self.assertContains(corte, "1 estado(s) de cuenta generado(s)")
        estado = EstadoCuenta.objects.get(cliente=self.cliente("Miguel"))
        self.assertEqual((estado.fecha_pago, estado.total_a_pagar), (date(2026, 10, 25), D("50.81")))
        url = reverse("creditos:estado_cuenta", args=[estado.pk])
        calculo = self.client.post(url, {"accion": "calcular", "fecha_pago": "2026-11-02", "medio_pago": "EFECTIVO"})
        self.assertContains(calculo, "7 días de atraso")
        self.assertContains(calculo, 'value="51.52"')
        pago = self.client.post(
            url, {"accion": "pagar", "fecha_pago": "2026-11-02", "monto": "51.52", "medio_pago": "EFECTIVO"}, follow=True
        )
        self.assertContains(pago, "1.º mora S/ 0.47 · 2.º interés S/ 1.05 · 3.º capital S/ 50.00")
        registrado = Pago.objects.get(estado_cuenta=estado)
        self.assertEqual(
            (registrado.interes_moratorio, registrado.interes_compensatorio_mora, registrado.dias_mora),
            (D("0.47"), D("0.24"), 7),
        )

    def test_g4_rechazo_por_limite_con_el_capital_con_gracia(self):
        lineas = [("Torta de chocolate", "5"), ("Keke de naranja", "5")]  # S/ 300 = límite
        respuesta = self.client.post(NUEVA, self.datos("previsualizar", "Julia", lineas, "CUOTAS", "3", "2026-11-03T10:00"))
        self.assertContains(respuesta, "Compra rechazada: excede el límite de crédito")
        self.assertContains(respuesta, "S/ 304.43")
        self.assertFalse(Compra.objects.filter(cliente=self.cliente("Julia")).exists())

    def test_no_admite_mas_cuotas_que_el_maximo(self):
        respuesta = self.client.post(
            NUEVA, self.datos("previsualizar", "Pedro", [("Keke de naranja", "2")], "CUOTAS", "4", "2026-11-03T10:00")
        )
        self.assertIsNone(respuesta.context.get("simulacion"))  # no llega ni a la vista previa
        self.assertContains(respuesta, "El número de cuotas debe estar entre 2 y 3.")
        self.assertFalse(Compra.objects.filter(cliente=self.cliente("Pedro")).exists())
