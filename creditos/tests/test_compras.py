"""Pruebas de t8: servicios de compra y pantalla "Nueva compra".

Los casos A a D salen de docs/specs/02-calculo.md y se reproducen desde la
pantalla (POST con el cliente de pruebas ya logueado).
"""
import json
import threading
import time as reloj_de_pared
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from unittest import mock, skipUnless
from zoneinfo import ZoneInfo

from django.db import connection
from django.test import TestCase, TransactionTestCase
from django.urls import reverse

from auditoria.models import Auditoria
from catalogo.models import Producto
from clientes.models import Cliente, CondicionCredito
from creditos.models import Compra, Cuota, DetalleCompra, EstadoCuenta
from creditos.servicios import (
    MENSAJE_SOLO_SOLES,
    CompraIdenticaReciente,
    CompraRechazada,
    VistaPreviaDesactualizada,
    deuda_vencida,
    huella,
    mensaje_compra_identica,
    registrar_compra,
    saldo_deudor,
    simular_compra,
)
from creditos.templatetags.formato import cantidad, porcentaje_guardado, soles, tasa
from cuentas.models import Usuario
from cuentas.tests import CLAVE, crear_tienda

D = Decimal
LIMA = ZoneInfo("America/Lima")
# "Hoy" fijo para que las pruebas no dependan del reloj de la máquina.
AHORA = datetime(2026, 12, 1, 12, 0, tzinfo=LIMA)
URL = reverse("creditos:nueva_compra")


def lima(anio, mes, dia, hora=10, minuto=0):
    return datetime(anio, mes, dia, hora, minuto, tzinfo=LIMA)


def registrar_revisada(cliente, items, modalidad, n_cuotas, fecha_hora, usuario, **kwargs):
    """Registra como lo hace la pantalla: con la huella de la vista previa recién calculada.

    `registrar_compra` exige `huella_revisada`; este atajo la obtiene de `simular_compra`
    con los mismos datos y luego llama al servicio.
    """
    revisada = huella(simular_compra(cliente, items, modalidad, n_cuotas, fecha_hora))
    return registrar_compra(
        cliente, items, modalidad, n_cuotas, fecha_hora, usuario, huella_revisada=revisada, **kwargs
    )


def crear_cliente(tienda, dni="00000001", limite="1000.00", **extra):
    cliente = Cliente.objects.create(
        tienda=tienda, dni=dni, nombres="Cliente", apellidos="Prueba",
        direccion="Calle Falsa 123", telefono="900000000", **extra,
    )
    CondicionCredito.objects.create(
        cliente=cliente, valor_tasa_c=D("0.03"), periodo_c=30, valor_tasa_m=D("0.05"),
        dia_corte=20, hora_corte=time(23, 59), dia_pago=26, limite_credito=D(limite),
        max_cuotas=6, vigente_desde=date(2026, 1, 1),
    )
    return cliente


class BaseCompras(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.tienda = crear_tienda()
        cls.otra_tienda = crear_tienda(ruc="20987654321", nombre_comercial="Otra")
        cls.negocio = Usuario.objects.create_user(
            "negocio", password=CLAVE, rol=Usuario.Rol.ADMIN_NEGOCIO, tienda=cls.tienda
        )
        cls.cliente = crear_cliente(cls.tienda)
        cls.producto = Producto.objects.create(  # S/ 10.00: 48 unidades = S/ 480
            tienda=cls.tienda, descripcion="Aceite", precio_contado=D("9.00"), precio_lista=D("10.00")
        )

    def setUp(self):
        reloj = mock.patch("django.utils.timezone.now", return_value=AHORA)
        reloj.start()
        self.addCleanup(reloj.stop)

    def ingresar(self):
        self.client.login(username="negocio", password=CLAVE)

    def datos(self, accion="previsualizar", cliente=None, lineas=None, modalidad="CUOTAS",
              n_cuotas="3", fecha="2026-09-15T10:00"):
        """Cuerpo del POST del formulario con su formset de líneas."""
        lineas = lineas if lineas is not None else [(self.producto, "48")]
        datos = {
            "accion": accion,
            "cliente": (cliente or self.cliente).pk,
            "modalidad": modalidad,
            "n_cuotas": n_cuotas,
            "fecha_hora": fecha,
            "lineas-TOTAL_FORMS": len(lineas) + 1,  # una fila vacía de sobra: se ignora
            "lineas-INITIAL_FORMS": 0,
            "lineas-MIN_NUM_FORMS": 0,
            "lineas-MAX_NUM_FORMS": 1000,
        }
        for i, (producto, unidades) in enumerate(lineas):
            datos[f"lineas-{i}-producto"] = producto.pk
            datos[f"lineas-{i}-cantidad"] = unidades
        return datos

    def enviar(self, **kwargs):
        return self.client.post(URL, self.datos(**kwargs))

    def assertRedirigeAlResumen(self, respuesta):
        """Tras registrar, se redirige a la hoja resumen de la compra recién creada."""
        compra = Compra.objects.order_by("-pk").first()
        self.assertIsNotNone(compra)
        destino = reverse("creditos:resumen_compra", args=[compra.pk])
        self.assertRedirects(respuesta, destino, fetch_redirect_response=False)

    def sin_compras(self):
        self.assertEqual(Compra.objects.count(), 0)
        self.assertEqual(DetalleCompra.objects.count(), 0)
        self.assertEqual(Cuota.objects.count(), 0)

    def previsualizar(self, **kwargs):
        """Primer paso obligatorio: sin vista previa no se puede confirmar."""
        respuesta = self.enviar(accion="previsualizar", **kwargs)
        self.assertEqual(respuesta.status_code, 200)
        self.assertIsNotNone(respuesta.context["simulacion"])
        return respuesta

    def confirmar_con_previa(self, **kwargs):
        """Previsualiza y luego confirma los mismos datos; devuelve la respuesta."""
        self.previsualizar(**kwargs)
        return self.enviar(accion="confirmar", **kwargs)


class CasosDeLaSpecDesdeLaPantalla(BaseCompras):
    def setUp(self):
        super().setUp()
        self.ingresar()

    def confirmar(self, **kwargs):
        respuesta = self.confirmar_con_previa(**kwargs)
        self.assertRedirigeAlResumen(respuesta)
        return Compra.objects.get()

    def fechas(self, compra):
        return [c.fecha_vencimiento for c in compra.cuotas.all()]

    def test_caso_a_vista_previa_y_confirmacion(self):
        previa = self.enviar()
        self.assertContains(previa, "485.23")  # capital capitalizado
        self.assertContains(previa, "171.54")  # cuota fija
        self.assertContains(previa, "26/10/2026")
        self.assertContains(previa, "26/12/2026")
        self.sin_compras()  # la vista previa no guarda

        compra = self.confirmar()
        self.assertEqual(compra.tcea, D("0.4258758"))
        self.assertEqual(compra.interes_compensatorio, D("34.64"))  # 514.64 - 480.00
        self.assertEqual(compra.importe, D("480.00"))
        self.assertEqual(compra.fecha_corte, date(2026, 9, 20))
        self.assertEqual(compra.fecha_pago, date(2026, 9, 26))
        self.assertEqual(compra.dias, 11)
        self.assertEqual(compra.capital_capitalizado, D("485.23"))
        self.assertEqual(compra.cuota_fija, D("171.54"))
        self.assertEqual(compra.tem, D("0.0300000"))
        self.assertEqual(self.fechas(compra), [date(2026, 10, 26), date(2026, 11, 26), date(2026, 12, 26)])
        self.assertEqual(compra.cuotas.last().cuota, D("171.56"))
        self.assertEqual(compra.estado, Compra.Estado.PENDIENTE)
        detalle = compra.detalles.get()
        self.assertEqual((detalle.cantidad, detalle.precio_lista, detalle.subtotal),
                         (D("48.000"), D("10.00"), D("480.00")))

    def test_caso_b_con_tcea(self):
        datos = dict(lineas=[(self.producto, "35")], n_cuotas="4", fecha="2026-10-10T10:00")
        previa = self.enviar(**datos)
        self.assertContains(previa, "355.56")
        self.assertContains(previa, "95.66")
        self.assertContains(previa, "0.4258795")
        self.sin_compras()

        compra = self.confirmar(**datos)
        self.assertEqual(compra.dias, 16)
        self.assertEqual(compra.capital_capitalizado, D("355.56"))
        self.assertEqual(compra.cuota_fija, D("95.66"))
        self.assertEqual(self.fechas(compra)[0], date(2026, 11, 26))
        self.assertEqual(self.fechas(compra)[-1], date(2027, 2, 26))
        self.assertEqual(compra.cuotas.last().cuota, D("95.65"))
        self.assertEqual(compra.tcea, D("0.4258795"))
        self.assertEqual(compra.interes_compensatorio, D("32.63"))  # 382.63 - 350.00
        self.assertEqual(compra.cuotas.count(), 4)
        # Cronograma completo de la spec.
        primera = compra.cuotas.first()
        self.assertEqual((primera.saldo_inicial, primera.interes, primera.amortizacion, primera.saldo_final),
                         (D("355.56"), D("10.67"), D("84.99"), D("270.57")))

    def test_caso_c_compra_despues_del_corte(self):
        datos = dict(lineas=[(self.producto, "35")], n_cuotas="4", fecha="2026-10-22T10:00")
        self.assertContains(self.enviar(**datos), "361.92")
        self.sin_compras()
        compra = self.confirmar(**datos)
        self.assertEqual(compra.fecha_corte, date(2026, 11, 20))
        self.assertEqual(compra.fecha_pago, date(2026, 11, 26))
        self.assertEqual(compra.dias, 34)
        self.assertEqual(compra.capital_capitalizado, D("361.92"))
        self.assertEqual(compra.cuota_fija, D("97.37"))
        self.assertEqual(self.fechas(compra)[0], date(2026, 12, 26))
        self.assertEqual(compra.cuotas.last().cuota, D("97.36"))
        self.assertEqual(compra.tcea, D("0.4257792"))
        self.assertEqual(compra.interes_compensatorio, D("39.47"))  # 389.47 - 350.00

    def test_caso_d_pago_unico(self):
        datos = dict(lineas=[(self.producto, "20")], modalidad="PAGO_UNICO", n_cuotas="",
                     fecha="2026-10-05T10:00")
        previa = self.enviar(**datos)
        self.assertContains(previa, "204.18")
        self.assertContains(previa, "26/10/2026")
        self.sin_compras()
        compra = self.confirmar(**datos)
        self.assertEqual(compra.dias, 21)
        self.assertEqual(compra.interes_compensatorio, D("4.18"))
        self.assertEqual(compra.importe + compra.interes_compensatorio, D("204.18"))
        self.assertEqual(compra.fecha_pago, date(2026, 10, 26))
        self.assertIsNone(compra.n_cuotas)
        self.assertIsNone(compra.cuota_fija)
        self.assertEqual(compra.capital_capitalizado, D("200.00"))
        self.assertEqual(compra.tcea, D("0.4256003"))
        self.assertEqual(compra.cuotas.count(), 0)

    def test_pago_unico_ignora_el_numero_de_cuotas_escrito(self):
        compra = self.confirmar(lineas=[(self.producto, "20")], modalidad="PAGO_UNICO",
                                n_cuotas="3", fecha="2026-10-05T10:00")
        self.assertIsNone(compra.n_cuotas)

    def test_confirmar_muestra_mensaje_con_numero_importe_y_cuota(self):
        self.previsualizar()
        respuesta = self.client.post(URL, self.datos(accion="confirmar"), follow=True)
        compra = Compra.objects.get()
        self.assertContains(respuesta, f"Compra N.º {compra.pk} registrada")
        self.assertContains(respuesta, "S/ 480.00")
        self.assertContains(respuesta, "3 cuotas de S/ 171.54")

    def test_varias_lineas_suman_el_importe_redondeando_cada_una(self):
        medio = Producto.objects.create(
            tienda=self.tienda, descripcion="Arroz", precio_contado=D("3.00"), precio_lista=D("3.35")
        )
        # 0.5 x 3.35 = 1.675 -> 1.68 y 2 x 10.00 = 20.00
        compra = self.confirmar(lineas=[(medio, "0.500"), (self.producto, "2")],
                                modalidad="PAGO_UNICO", n_cuotas="")
        self.assertEqual(compra.importe, D("21.68"))
        self.assertEqual(compra.detalles.count(), 2)

    def test_fila_vacia_se_ignora_y_sin_productos_se_rechaza(self):
        self.assertContains(self.enviar(lineas=[]), "Agrega al menos un producto a la compra.")
        self.sin_compras()

    def test_registra_auditoria_insert_de_la_compra(self):
        compra = self.confirmar()
        registro = Auditoria.objects.get(tabla="compra")
        self.assertEqual(registro.operacion, Auditoria.Operacion.INSERT)
        self.assertEqual(registro.id_registro, compra.pk)
        self.assertEqual(registro.usuario, self.negocio)
        self.assertEqual(registro.datos_nuevos["importe"], "480.00")
        self.assertEqual(registro.datos_nuevos["cuota_fija"], "171.54")
        self.assertEqual(registro.datos_nuevos["capital_capitalizado"], "485.23")
        self.assertEqual(registro.datos_nuevos["interes_compensatorio"], "34.64")
        self.assertEqual(registro.datos_nuevos["condicion"], str(compra.condicion_id))
        self.assertEqual(registro.datos_nuevos["estado"], Compra.Estado.PENDIENTE)

    def test_la_vista_previa_no_audita(self):
        self.enviar()
        self.assertFalse(Auditoria.objects.filter(tabla="compra").exists())

    def test_get_muestra_el_formulario_con_ayudas(self):
        respuesta = self.client.get(URL)
        for texto in ("Momento de la compra. No puede ser futura.",
                      "Elige el producto de la lista; cada opción empieza por su código.",
                      "Acepta hasta 3 decimales. Según la unidad del producto. "
                      "Ejemplo: 2 unidades o 0.500 kg.",
                      "Desde 2 hasta el máximo pactado con el cliente, que ves junto a su crédito.",
                      "Elige el cliente que compra al fiado.",
                      "Un solo pago en la próxima fecha de pago, o en cuotas mensuales fijas."):
            self.assertContains(respuesta, texto)
        self.assertContains(respuesta, 'value="2026-12-01T12:00"')  # ahora, en hora de Lima

    def test_la_ayuda_se_enlaza_con_aria_describedby_tambien_en_las_filas(self):
        respuesta = self.client.get(URL)
        for campo in ("id_cliente", "id_lineas-0-producto", "id_lineas-1-cantidad"):
            self.assertContains(respuesta, f'aria-describedby="{campo}_ayuda"')
            self.assertContains(respuesta, f'id="{campo}_ayuda"')


class LimiteDeCredito(BaseCompras):
    def setUp(self):
        super().setUp()
        self.ingresar()

    def deuda_previa(self, importe):
        return Compra.objects.create(
            cliente=self.cliente, condicion=self.cliente.condiciones.get(),
            fecha_hora_compra=lima(2026, 9, 1), modalidad_pago="PAGO_UNICO", importe=D(importe),
            tem=D("0.03"), fecha_corte=date(2027, 1, 20), fecha_pago=date(2027, 1, 26),
            dias=25, capital_capitalizado=D(importe),
        )

    def test_sobre_el_limite_se_rechaza_con_el_mensaje_exacto(self):
        self.deuda_previa("700.00")
        for accion in ("previsualizar", "confirmar"):
            respuesta = self.enviar(accion=accion, lineas=[(self.producto, "30.001")],
                                    modalidad="PAGO_UNICO", n_cuotas="")
            self.assertContains(
                respuesta, "Compra rechazada: excede el límite de crédito. Disponible: S/ 300.00"
            )
        self.assertEqual(Compra.objects.count(), 1)  # solo la deuda previa
        self.assertEqual(DetalleCompra.objects.count(), 0)
        self.assertFalse(Auditoria.objects.filter(tabla="compra").exists())

    def test_mensaje_con_separador_de_miles(self):
        Compra.objects.all().delete()
        condicion = self.cliente.condiciones.get()
        condicion.limite_credito = D("2000.00")
        condicion.save()
        self.deuda_previa("765.50")
        with self.assertRaises(CompraRechazada) as ctx:
            simular_compra(self.cliente, [(self.producto, D("124"))], "PAGO_UNICO", None, lima(2026, 10, 5))
        self.assertEqual(
            str(ctx.exception), "Compra rechazada: excede el límite de crédito. Disponible: S/ 1,234.50"
        )

    def test_justo_igual_al_limite_se_acepta(self):
        self.deuda_previa("700.00")
        respuesta = self.confirmar_con_previa(lineas=[(self.producto, "30")],
                                              modalidad="PAGO_UNICO", n_cuotas="")
        self.assertRedirigeAlResumen(respuesta)
        self.assertEqual(Compra.objects.count(), 2)

    def cambiar_limite(self, limite):
        condicion = self.cliente.condiciones.get()
        condicion.limite_credito = D(limite)
        condicion.save()

    def test_cuotas_se_comparan_con_el_capital_capitalizado_y_no_con_el_importe(self):
        # 499 en 2 cuotas el 15/09/2026 (11 días de gracia): Cg = 504.44 > límite 500.
        # Por importe cabría (499 <= 500), pero el saldo quedaría en 504.44 sobre el límite.
        self.cambiar_limite("500.00")
        datos = dict(lineas=[(self.producto, "49.9")], modalidad="CUOTAS", n_cuotas="2",
                     fecha="2026-09-15T10:00")
        for accion in ("previsualizar", "confirmar"):
            respuesta = self.enviar(accion=accion, **datos)
            self.assertContains(respuesta, "Compra rechazada: excede el límite de crédito. "
                                           "Disponible: S/ 500.00")
            self.assertContains(respuesta, "Esta compra en cuotas ocupa S/ 504.44 "
                                           "(importe más el interés del periodo de gracia).")
        self.sin_compras()
        self.assertFalse(Auditoria.objects.filter(tabla="compra").exists())

    def producto_de(self, precio):
        """Producto del catálogo con ese precio de lista: el importe sale de precio × cantidad."""
        return Producto.objects.create(
            tienda=self.tienda, descripcion=f"Producto {precio}",
            precio_contado=D(precio) - D("1.00"), precio_lista=D(precio),
        )

    def comprar_en_2_cuotas(self, precio, accion):
        """Una unidad del producto de ese precio el 15/09/2026 (11 días de gracia), en 2 cuotas."""
        return self.enviar(
            accion=accion, lineas=[(self.producto_de(precio), "1")], modalidad="CUOTAS",
            n_cuotas="2", fecha="2026-09-15T10:00",
        )

    def test_ejemplo_de_la_spec_el_importe_maximo_en_cuotas_es_494_61(self):
        # Disponible 500, 2 cuotas, TEM 3 %, 11 días de gracia: con 494.61 el Cg es 500.00
        # (justo el disponible) y se acepta; con 494.62 el Cg es 500.01 y se rechaza.
        self.cambiar_limite("500.00")
        fecha = lima(2026, 9, 15)
        cabe = self.producto_de("494.61")
        sim = simular_compra(self.cliente, [(cabe, D("1"))], "CUOTAS", 2, fecha)
        self.assertEqual(sim.capital_capitalizado, D("500.00"))
        previa = self.comprar_en_2_cuotas("494.61", "previsualizar")
        self.assertNotContains(previa, "Compra rechazada")  # Cg justo en el límite: cabe
        compra = registrar_revisada(self.cliente, [(cabe, D("1"))], "CUOTAS", 2, fecha, self.negocio)
        self.assertEqual(compra.importe, D("494.61"))
        self.assertEqual(compra.capital_capitalizado, D("500.00"))
        self.assertEqual(saldo_deudor(self.cliente), D("500.00"))

    def test_ejemplo_de_la_spec_494_62_en_cuotas_se_rechaza(self):
        self.cambiar_limite("500.00")
        casi = self.producto_de("494.62")
        for accion in ("previsualizar", "confirmar"):
            respuesta = self.comprar_en_2_cuotas("494.62", accion)
            self.assertContains(respuesta, "Compra rechazada: excede el límite de crédito. "
                                           "Disponible: S/ 500.00")
            self.assertContains(respuesta, "Esta compra en cuotas ocupa S/ 500.01 "
                                           "(importe más el interés del periodo de gracia).")
        with self.assertRaises(CompraRechazada) as ctx:
            simular_compra(self.cliente, [(casi, D("1"))], "CUOTAS", 2, lima(2026, 9, 15))
        self.assertEqual(
            str(ctx.exception),
            "Compra rechazada: excede el límite de crédito. Disponible: S/ 500.00. "
            "Esta compra en cuotas ocupa S/ 500.01 (importe más el interés del periodo de gracia).",
        )
        self.sin_compras()

    def test_el_saldo_nunca_supera_el_limite_aunque_el_importe_quepa(self):
        self.cambiar_limite("500.00")
        with self.assertRaises(CompraRechazada):
            registrar_revisada(self.cliente, [(self.producto, D("49.9"))], "CUOTAS", 2,
                               lima(2026, 9, 15), self.negocio)
        self.assertEqual(saldo_deudor(self.cliente), D("0.00"))

    def test_cuotas_con_capital_capitalizado_justo_igual_al_disponible_se_acepta(self):
        fecha = lima(2026, 9, 15)
        items = [(self.producto, D("49.9"))]
        capital = simular_compra(self.cliente, items, "CUOTAS", 2, fecha).capital_capitalizado
        self.assertEqual(capital, D("504.44"))
        self.cambiar_limite(str(capital))  # justo: se acepta y el saldo queda en el límite
        compra = registrar_revisada(self.cliente, items, "CUOTAS", 2, fecha, self.negocio)
        self.assertEqual(saldo_deudor(self.cliente), compra.capital_capitalizado)
        self.assertEqual(saldo_deudor(self.cliente), D("504.44"))
        Compra.objects.all().delete()
        self.cambiar_limite(str(capital - D("0.01")))  # un centavo menos: se rechaza
        with self.assertRaises(CompraRechazada) as ctx:
            simular_compra(self.cliente, items, "CUOTAS", 2, fecha)
        self.assertIn("Esta compra en cuotas ocupa S/ 504.44", str(ctx.exception))

    def test_pago_unico_se_compara_con_el_importe_y_el_mensaje_no_menciona_cuotas(self):
        self.cambiar_limite("499.00")
        with self.assertRaises(CompraRechazada) as ctx:
            simular_compra(self.cliente, [(self.producto, D("49.91"))], "PAGO_UNICO", None,
                           lima(2026, 9, 15))
        self.assertEqual(
            str(ctx.exception), "Compra rechazada: excede el límite de crédito. Disponible: S/ 499.00"
        )
        # Justo al límite se acepta: en pago único el interés se paga, no se capitaliza.
        simular_compra(self.cliente, [(self.producto, D("49.9"))], "PAGO_UNICO", None,
                       lima(2026, 9, 15))

    def test_la_amortizacion_pendiente_cuenta_contra_el_limite(self):
        # Las amortizaciones suman el capital capitalizado (incluye el interés de gracia).
        self.confirmar_con_previa(lineas=[(self.producto, "90")], n_cuotas="3")
        compra = Compra.objects.get()
        self.assertEqual(saldo_deudor(self.cliente), compra.capital_capitalizado)
        respuesta = self.enviar(lineas=[(self.producto, "10.001")], modalidad="PAGO_UNICO", n_cuotas="")
        self.assertContains(respuesta, f"Disponible: {soles(D('1000.00') - compra.capital_capitalizado)}")

    def test_disponible_visible_junto_al_selector_con_get(self):
        self.deuda_previa("700.00")
        respuesta = self.client.get(URL, {"cliente": self.cliente.pk})
        credito = respuesta.context["credito"]
        self.assertEqual((credito.limite, credito.saldo_deudor, credito.disponible),
                         (D("1000.00"), D("700.00"), D("300.00")))
        self.assertContains(respuesta, 'id="credito-cliente"')
        self.assertContains(respuesta, "S/ 300.00")
        self.assertContains(respuesta, f'<option value="{self.cliente.pk}" selected>')

    def test_disponible_visible_aunque_la_compra_se_rechace(self):
        self.deuda_previa("700.00")
        respuesta = self.enviar(accion="confirmar", lineas=[(self.producto, "40")],
                                modalidad="PAGO_UNICO", n_cuotas="")
        self.assertContains(respuesta, "excede el límite de crédito")
        self.assertEqual(respuesta.context["credito"].disponible, D("300.00"))
        self.assertContains(respuesta, 'id="credito-cliente"')

    def test_disponible_visible_con_errores_en_otros_campos(self):
        respuesta = self.enviar(lineas=[(self.producto, "-1")], n_cuotas="abc")
        self.assertTrue(respuesta.context["form"].errors)
        self.assertEqual(respuesta.context["credito"].disponible, D("1000.00"))
        self.assertContains(respuesta, 'id="credito-cliente"')

    def test_disponible_usa_la_condicion_de_la_fecha_del_formulario(self):
        antigua = self.cliente.condiciones.get()
        antigua.vigente_hasta = date(2026, 6, 30)
        antigua.save()
        CondicionCredito.objects.create(
            cliente=self.cliente, valor_tasa_c=D("0.03"), periodo_c=30, valor_tasa_m=D("0.05"),
            dia_corte=20, hora_corte=time(23, 59), dia_pago=26, limite_credito=D("400.00"),
            max_cuotas=6, vigente_desde=date(2026, 7, 1),
        )
        respuesta = self.enviar(fecha="2026-06-15T10:00")
        self.assertEqual(respuesta.context["credito"].limite, D("1000.00"))
        respuesta = self.enviar(fecha="2026-07-15T10:00")
        self.assertEqual(respuesta.context["credito"].limite, D("400.00"))

    def test_get_sin_cliente_o_con_id_invalido_no_muestra_el_resumen(self):
        for parametros in ({}, {"cliente": "abc"}, {"cliente": "999999"}):
            respuesta = self.client.get(URL, parametros)
            self.assertEqual(respuesta.status_code, 200)
            self.assertIsNone(respuesta.context["credito"])
            self.assertNotContains(respuesta, 'id="credito-cliente"')


class SaldoDeudorTests(BaseCompras):
    def compra(self, cliente=None, **extra):
        cliente = cliente or self.cliente
        datos = dict(
            cliente=cliente, condicion=cliente.condiciones.get(), fecha_hora_compra=lima(2026, 9, 1),
            modalidad_pago="PAGO_UNICO", importe=D("100.00"), tem=D("0.03"),
            fecha_corte=date(2026, 9, 20), fecha_pago=date(2026, 9, 26), dias=25,
            capital_capitalizado=D("100.00"),
        )
        datos.update(extra)
        return Compra.objects.create(**datos)

    def cuota(self, compra, numero, amortizacion, estado):
        return Cuota.objects.create(
            compra=compra, numero=numero, fecha_vencimiento=date(2026, 10, numero),
            saldo_inicial=D("100.00"), interes=D("5.00"), amortizacion=D(amortizacion),
            cuota=D(amortizacion) + D("5.00"), saldo_final=D("0.00"), estado=estado,
        )

    def test_cliente_sin_compras_no_debe_nada(self):
        self.assertEqual(saldo_deudor(self.cliente), D("0.00"))

    def test_suma_pago_unico_pendiente_y_amortizacion_de_cuotas_no_pagadas(self):
        self.compra(importe=D("100.00"))
        self.compra(importe=D("40.00"), estado=Compra.Estado.PAGADA)  # no cuenta
        en_cuotas = self.compra(modalidad_pago="CUOTAS", n_cuotas=3, importe=D("300.00"),
                                cuota_fija=D("105.00"))
        self.cuota(en_cuotas, 1, "80.50", Cuota.Estado.PENDIENTE)
        self.cuota(en_cuotas, 2, "20.25", Cuota.Estado.VENCIDA)
        self.cuota(en_cuotas, 3, "70.00", Cuota.Estado.PAGADA)  # no cuenta
        self.assertEqual(saldo_deudor(self.cliente), D("200.75"))

    def test_no_mezcla_clientes(self):
        otro = crear_cliente(self.tienda, dni="11111111")
        self.compra(cliente=otro, importe=D("999.00"))
        self.assertEqual(saldo_deudor(self.cliente), D("0.00"))


class Seguridad(BaseCompras):
    def test_anonimo_va_al_login(self):
        for respuesta in (self.client.get(URL), self.client.post(URL, self.datos(accion="confirmar"))):
            self.assertEqual(respuesta.status_code, 302)
            self.assertTrue(respuesta.url.startswith(reverse("cuentas:login")))
        self.sin_compras()

    def test_cliente_y_admin_del_sistema_reciben_403(self):
        Usuario.objects.create_user("vecino", password=CLAVE, rol=Usuario.Rol.CLIENTE, tienda=self.tienda)
        Usuario.objects.create_user("sistema", password=CLAVE, rol=Usuario.Rol.ADMIN_SISTEMA)
        for usuario in ("vecino", "sistema"):
            with self.subTest(usuario=usuario):
                self.client.logout()
                self.client.login(username=usuario, password=CLAVE)
                self.assertEqual(self.client.get(URL).status_code, 403)
                self.assertEqual(self.client.post(URL, self.datos(accion="confirmar")).status_code, 403)
        self.sin_compras()

    def test_cliente_de_otra_tienda_no_es_opcion_valida(self):
        ajeno = crear_cliente(self.otra_tienda, dni="22222222")
        self.ingresar()
        respuesta = self.enviar(accion="confirmar", cliente=ajeno)
        self.assertEqual(respuesta.status_code, 200)
        self.assertIn("cliente", respuesta.context["form"].errors)
        self.sin_compras()
        self.assertNotContains(self.client.get(URL), "22222222")

    def test_disponible_de_cliente_de_otra_tienda_se_ignora(self):
        ajeno = crear_cliente(self.otra_tienda, dni="22222222", limite="7777.00")
        self.ingresar()
        for respuesta in (
            self.client.get(URL, {"cliente": ajeno.pk}),
            self.enviar(cliente=ajeno),
        ):
            self.assertIsNone(respuesta.context["credito"])
            self.assertNotContains(respuesta, 'id="credito-cliente"')
            self.assertNotContains(respuesta, "7,777.00")
            self.assertNotContains(respuesta, "22222222")

    def test_producto_de_otra_tienda_no_es_opcion_valida(self):
        ajeno = Producto.objects.create(
            tienda=self.otra_tienda, descripcion="Ajeno", precio_contado=D("1.00"), precio_lista=D("1.00")
        )
        self.ingresar()
        respuesta = self.enviar(accion="confirmar", lineas=[(ajeno, "1")])
        self.assertEqual(respuesta.status_code, 200)
        self.assertTrue(any(respuesta.context["lineas"].errors))
        self.sin_compras()

    def test_cliente_dado_de_baja_no_es_opcion_valida(self):
        baja = crear_cliente(self.tienda, dni="33333333", estado=Cliente.Estado.BAJA)
        self.ingresar()
        self.enviar(accion="confirmar", cliente=baja)
        self.sin_compras()

    def test_servicio_rechaza_producto_de_otra_tienda_aunque_la_vista_no_lo_filtre(self):
        ajeno = Producto.objects.create(
            tienda=self.otra_tienda, descripcion="Ajeno", precio_contado=D("1.00"), precio_lista=D("1.00")
        )
        with self.assertRaises(CompraRechazada):
            registrar_revisada(self.cliente, [(ajeno, D("1"))], "PAGO_UNICO", None, lima(2026, 10, 5),
                             self.negocio)
        self.sin_compras()

    def test_servicio_rechaza_usuario_de_otra_tienda_y_usuario_nulo(self):
        otro = Usuario.objects.create_user(
            "otro", password=CLAVE, rol=Usuario.Rol.ADMIN_NEGOCIO, tienda=self.otra_tienda
        )
        for usuario in (otro, None):
            with self.subTest(usuario=usuario):
                with self.assertRaises(CompraRechazada):
                    registrar_revisada(self.cliente, [(self.producto, D("1"))], "PAGO_UNICO", None,
                                     lima(2026, 10, 5), usuario)
                self.sin_compras()
        self.assertFalse(Auditoria.objects.filter(tabla="compra").exists())


class ValidacionesDeLaCompra(BaseCompras):
    def setUp(self):
        super().setUp()
        self.ingresar()

    def rechazada(self, texto=None, **kwargs):
        respuesta = self.enviar(accion="confirmar", **kwargs)
        self.assertEqual(respuesta.status_code, 200)
        self.sin_compras()
        if texto:
            self.assertContains(respuesta, texto)
        return respuesta

    def test_fecha_futura_rechazada(self):
        self.rechazada("no pueden ser futuras", fecha="2026-12-02T10:00")

    def test_fecha_futura_rechazada_por_el_servicio(self):
        with self.assertRaisesMessage(CompraRechazada, "futuras"):
            simular_compra(self.cliente, [(self.producto, D("1"))], "PAGO_UNICO", None, lima(2026, 12, 2))

    def test_fecha_naive_rechazada_por_el_servicio(self):
        with self.assertRaises(CompraRechazada):
            simular_compra(self.cliente, [(self.producto, D("1"))], "PAGO_UNICO", None,
                           datetime(2026, 10, 5, 10, 0))

    def test_una_cuota_y_mas_del_maximo_rechazados(self):
        self.rechazada("entre 2 y 6", n_cuotas="1")
        self.rechazada("entre 2 y 6", n_cuotas="7")

    def test_cuotas_sin_numero_rechazado(self):
        self.rechazada("Indica en cuántas cuotas", n_cuotas="")

    def test_el_maximo_de_cuotas_es_aceptado(self):
        self.confirmar_con_previa(n_cuotas="6")
        self.assertEqual(Compra.objects.get().cuotas.count(), 6)

    def test_producto_de_baja_rechazado(self):
        baja = Producto.objects.create(
            tienda=self.tienda, descripcion="Viejo", precio_contado=D("1.00"),
            precio_lista=D("1.00"), estado=Producto.Estado.BAJA,
        )
        self.rechazada(lineas=[(baja, "1")])
        with self.assertRaisesMessage(CompraRechazada, "dado de baja"):  # y el servicio también
            simular_compra(self.cliente, [(baja, D("1"))], "PAGO_UNICO", None, lima(2026, 10, 5))

    def test_producto_que_no_admite_la_modalidad_rechazado(self):
        solo_unico = Producto.objects.create(
            tienda=self.tienda, descripcion="Solo único", precio_contado=D("1.00"),
            precio_lista=D("10.00"), modalidad_venta=Producto.ModalidadVenta.PAGO_UNICO,
        )
        self.rechazada("no se vende en la modalidad elegida", lineas=[(solo_unico, "1")],
                       modalidad="CUOTAS", n_cuotas="3")
        # En su modalidad sí se vende.
        self.confirmar_con_previa(lineas=[(solo_unico, "1")], modalidad="PAGO_UNICO", n_cuotas="")
        self.assertEqual(Compra.objects.count(), 1)

    def test_cantidad_con_cuatro_decimales_rechazada(self):
        self.rechazada("decimales", lineas=[(self.producto, "1.2345")])
        with self.assertRaises(CompraRechazada):
            simular_compra(self.cliente, [(self.producto, D("1.2345"))], "PAGO_UNICO", None,
                           lima(2026, 10, 5))

    def test_cantidad_cero_o_negativa_rechazada(self):
        self.rechazada(lineas=[(self.producto, "0")])
        self.rechazada(lineas=[(self.producto, "-2")])

    def test_cliente_sin_condicion_vigente_en_la_fecha_rechazado(self):
        # Las condiciones del cliente rigen desde 2026-01-01: antes no hay ninguna.
        self.rechazada("condiciones de crédito vigentes", fecha="2025-12-15T10:00")

    def test_cantidad_que_redondea_a_importe_cero_rechazada(self):
        barato = Producto.objects.create(
            tienda=self.tienda, descripcion="Caramelo", precio_contado=D("3.00"), precio_lista=D("4.00")
        )
        # 0.001 x 4.00 = 0.004 -> S/ 0.00: no se vende nada que cueste cero.
        self.rechazada("El importe de la compra debe ser mayor que 0.", lineas=[(barato, "0.001")],
                       modalidad="PAGO_UNICO", n_cuotas="")
        with self.assertRaisesMessage(CompraRechazada, "importe de la compra debe ser mayor que 0"):
            registrar_revisada(self.cliente, [(barato, D("0.001"))], "PAGO_UNICO", None,
                             lima(2026, 10, 5), self.negocio)
        self.sin_compras()

    def test_cantidad_no_numerica_rechazada_por_el_servicio_con_mensaje(self):
        for valor in ("abc", None, "NaN", "Infinity"):
            with self.subTest(valor=valor):
                with self.assertRaisesMessage(CompraRechazada, "no es un número válido"):
                    simular_compra(self.cliente, [(self.producto, valor)], "PAGO_UNICO", None,
                                   lima(2026, 10, 5))

    def test_n_cuotas_no_numerico_es_error_del_formulario_no_error_500(self):
        for accion in ("previsualizar", "confirmar"):
            respuesta = self.enviar(accion=accion, n_cuotas="abc")
            self.assertEqual(respuesta.status_code, 200)
            self.assertIn("n_cuotas", respuesta.context["form"].errors)
        self.sin_compras()

    def test_fecha_igual_a_ahora_es_aceptada(self):
        self.confirmar_con_previa(fecha="2026-12-01T12:00")
        compra = Compra.objects.get()
        self.assertEqual(compra.fecha_hora_compra, AHORA)
        # Y también directo en el servicio, con el reloj fijado.
        simular_compra(self.cliente, [(self.producto, D("1"))], "PAGO_UNICO", None, AHORA)

    def test_formato_de_soles(self):
        self.assertEqual(soles(D("1234.5")), "S/ 1,234.50")
        self.assertEqual(soles(D("0")), "S/ 0.00")
        self.assertEqual(soles(D("1234567.891")), "S/ 1,234,567.89")

    def test_formato_de_tasa_y_cantidad_redondean_hacia_arriba_en_la_mitad(self):
        # format() usaría mitad al par (…66|65 -> …66); aquí sube siempre.
        self.assertEqual(tasa(D("0.12345665")), "0.1234567")
        self.assertEqual(tasa(D("0.12345675")), "0.1234568")
        self.assertEqual(tasa(D("0.03")), "0.0300000")
        self.assertEqual(cantidad(D("0.0005")), "0.001")
        self.assertEqual(cantidad(D("0.0015")), "0.002")
        self.assertEqual(cantidad(D("1234.5")), "1,234.500")

    def test_porcentaje_guardado_muestra_los_5_decimales_de_la_fraccion_de_7(self):
        self.assertEqual(porcentaje_guardado(D("0.4258795")), "42.58795 %")  # TCEA del caso B
        self.assertEqual(porcentaje_guardado(D("0.0300000")), "3.00000 %")  # TEM
        self.assertEqual(porcentaje_guardado(D("0.0500000")), "5.00000 %")  # moratoria
        self.assertEqual(porcentaje_guardado(D("0.0000001")), "0.00001 %")  # lo mínimo guardado
        self.assertEqual(porcentaje_guardado(None), "—")

    def test_porcentaje_guardado_redondea_hacia_arriba_en_la_mitad(self):
        self.assertEqual(porcentaje_guardado(D("0.00000005")), "0.00001 %")  # 0.000005 % -> mitad arriba
        self.assertEqual(porcentaje_guardado(D("0.00000004")), "0.00000 %")


class TodoONada(BaseCompras):
    def test_si_falla_al_guardar_no_queda_nada(self):
        with mock.patch("creditos.servicios.registrar", side_effect=RuntimeError("falla")):
            with self.assertRaises(RuntimeError):
                registrar_revisada(self.cliente, [(self.producto, D("48"))], "CUOTAS", 3,
                                 lima(2026, 9, 15), self.negocio)
        self.sin_compras()


class InteresCompensatorioYTcea(BaseCompras):
    """Lo guardado en la compra es lo que dice la spec, y cuadra con las cuotas."""

    def setUp(self):
        super().setUp()
        self.ingresar()

    def test_interes_compensatorio_y_tcea_guardados_por_caso(self):
        casos = {
            "A": (dict(), "34.64", "0.4258758"),
            "B": (dict(lineas=[(self.producto, "35")], n_cuotas="4", fecha="2026-10-10T10:00"),
                  "32.63", "0.4258795"),
            "C": (dict(lineas=[(self.producto, "35")], n_cuotas="4", fecha="2026-10-22T10:00"),
                  "39.47", "0.4257792"),
        }
        for nombre, (datos, interes, tcea) in casos.items():
            with self.subTest(caso=nombre):
                Compra.objects.all().delete()
                self.confirmar_con_previa(**datos)
                compra = Compra.objects.get()
                self.assertEqual(compra.interes_compensatorio, D(interes))
                self.assertEqual(compra.tcea, D(tcea))
                # importe + interés compensatorio = total que se paga (suma de las cuotas)
                total_cuotas = sum(c.cuota for c in compra.cuotas.all())
                self.assertEqual(compra.importe + compra.interes_compensatorio, total_cuotas)
                # La gracia queda dentro del capital capitalizado: amortizaciones = capital capitalizado.
                self.assertEqual(sum(c.amortizacion for c in compra.cuotas.all()),
                                 compra.capital_capitalizado)

    def test_total_e_interes_de_gracia_por_caso(self):
        # (unidades, modalidad, cuotas, fecha) -> importe, total = Σ cuotas,
        # interés = total - importe, gracia = capital capitalizado - importe.
        casos = {
            "A": ("48", "CUOTAS", 3, lima(2026, 9, 15), "480.00", "514.64", "34.64", "5.23"),
            "B": ("35", "CUOTAS", 4, lima(2026, 10, 10), "350.00", "382.63", "32.63", "5.56"),
            "C": ("35", "CUOTAS", 4, lima(2026, 10, 22), "350.00", "389.47", "39.47", "11.92"),
            "D": ("20", "PAGO_UNICO", None, lima(2026, 10, 5), "200.00", "204.18", "4.18", "0.00"),
        }
        for nombre, (unidades, modalidad, cuotas, fecha, importe, total, interes, gracia) in casos.items():
            with self.subTest(caso=nombre):
                sim = simular_compra(self.cliente, [(self.producto, D(unidades))], modalidad, cuotas, fecha)
                self.assertEqual(sim.importe, D(importe))
                self.assertEqual(sim.total_a_pagar, D(total))
                self.assertEqual(sim.interes_compensatorio, D(interes))
                self.assertEqual(sim.interes_gracia, D(gracia))
                self.assertEqual(sim.importe + sim.interes_compensatorio, sim.total_a_pagar)

    def test_caso_d_pago_unico_guarda_tcea_y_el_interes_se_paga(self):
        self.confirmar_con_previa(lineas=[(self.producto, "20")], modalidad="PAGO_UNICO",
                                  n_cuotas="", fecha="2026-10-05T10:00")
        compra = Compra.objects.get()
        self.assertEqual(compra.tcea, D("0.4256003"))
        self.assertEqual(compra.capital_capitalizado, compra.importe)  # no se capitaliza
        self.assertEqual(compra.interes_compensatorio, D("4.18"))


class CondicionYCicloPorFechaDeLima(BaseCompras):
    def test_la_condicion_se_busca_por_el_dia_de_lima_no_el_de_utc(self):
        anterior = self.cliente.condiciones.get()
        anterior.vigente_hasta = date(2026, 9, 15)  # día D
        anterior.save()
        CondicionCredito.objects.create(  # desde D+1, con otra tasa y un límite que rechazaría
            cliente=self.cliente, valor_tasa_c=D("0.05"), periodo_c=30, valor_tasa_m=D("0.05"),
            dia_corte=20, hora_corte=time(23, 59), dia_pago=26, limite_credito=D("100.00"),
            max_cuotas=6, vigente_desde=date(2026, 9, 16),
        )
        noche = lima(2026, 9, 15, 20, 0)
        self.assertEqual(noche.astimezone(ZoneInfo("UTC")).date(), date(2026, 9, 16))  # ya es D+1 en UTC

        # Ya pasada la medianoche de Lima rige la condición nueva (límite 100: rechaza).
        with self.assertRaisesMessage(CompraRechazada, "excede el límite"):
            simular_compra(self.cliente, [(self.producto, D("48"))], "CUOTAS", 3, lima(2026, 9, 16, 0, 1))

        compra = registrar_revisada(self.cliente, [(self.producto, D("48"))], "CUOTAS", 3, noche,
                                  self.negocio)
        self.assertEqual(compra.condicion, anterior)
        self.assertEqual(compra.tem, D("0.0300000"))

    def test_corte_al_minuto_en_hora_de_lima(self):
        antes = registrar_revisada(
            self.cliente, [(self.producto, D("20"))], "PAGO_UNICO", None,
            datetime(2026, 10, 20, 23, 59, 30, tzinfo=LIMA), self.negocio,
        )
        self.assertEqual((antes.fecha_corte, antes.fecha_pago), (date(2026, 10, 20), date(2026, 10, 26)))
        despues = registrar_revisada(
            self.cliente, [(self.producto, D("21"))], "PAGO_UNICO", None, lima(2026, 10, 21, 0, 0),
            self.negocio,
        )
        self.assertEqual((despues.fecha_corte, despues.fecha_pago), (date(2026, 11, 20), date(2026, 11, 26)))


class VistaPreviaObligatoria(BaseCompras):
    """No se guarda nada que la persona no haya visto en la vista previa."""

    TEXTO = "Revisa la vista previa antes de confirmar."

    def setUp(self):
        super().setUp()
        self.ingresar()

    def test_confirmar_sin_vista_previa_no_guarda(self):
        respuesta = self.enviar(accion="confirmar")
        self.assertEqual(respuesta.status_code, 200)
        self.assertContains(respuesta, "Los datos cambiaron o no se revisó la vista previa. " + self.TEXTO)
        self.sin_compras()
        self.assertFalse(Auditoria.objects.filter(tabla="compra").exists())
        # Se muestra la vista previa actual: confirmar sin cambios ya sí guarda.
        self.assertContains(respuesta, "Vista previa")
        self.assertRedirigeAlResumen(self.enviar(accion="confirmar"))
        self.assertEqual(Compra.objects.count(), 1)

    def test_cambiar_un_campo_despues_de_la_vista_previa_no_guarda(self):
        cambios = {
            "cantidad": dict(lineas=[(self.producto, "47")]),
            "cuotas": dict(n_cuotas="4"),
            "modalidad": dict(modalidad="PAGO_UNICO", n_cuotas=""),
            "fecha": dict(fecha="2026-09-16T10:00"),
        }
        for nombre, cambio in cambios.items():
            with self.subTest(cambio=nombre):
                self.previsualizar()
                respuesta = self.enviar(accion="confirmar", **cambio)
                self.assertContains(respuesta, self.TEXTO)
                self.sin_compras()

    def test_cambiar_el_cliente_despues_de_la_vista_previa_no_guarda(self):
        otro = crear_cliente(self.tienda, dni="11111111")
        self.previsualizar()
        self.assertContains(self.enviar(accion="confirmar", cliente=otro), self.TEXTO)
        self.sin_compras()

    def test_si_cambia_el_precio_tras_la_vista_previa_no_guarda(self):
        self.previsualizar()
        Producto.objects.filter(pk=self.producto.pk).update(precio_lista=D("11.00"))
        self.assertContains(self.enviar(accion="confirmar"), self.TEXTO)
        self.sin_compras()

    def test_doble_confirmacion_crea_una_sola_compra(self):
        self.previsualizar()
        primera = self.enviar(accion="confirmar")
        self.assertRedirigeAlResumen(primera)
        segunda = self.enviar(accion="confirmar")  # el segundo clic
        self.assertEqual(segunda.status_code, 200)
        self.assertContains(segunda, "Ya se registró una compra idéntica")
        self.assertNotContains(segunda, self.TEXTO)
        self.assertEqual(Compra.objects.count(), 1)
        self.assertEqual(Auditoria.objects.filter(tabla="compra").count(), 1)

    def test_doble_clic_con_el_limite_justo_dice_ya_registrada_y_no_excede_el_limite(self):
        # Límite 1000: la compra de 600 cabe sola; ya registrada, repetirla excedería.
        datos = dict(lineas=[(self.producto, "60")], modalidad="PAGO_UNICO", n_cuotas="")
        self.previsualizar(**datos)
        primera = self.enviar(accion="confirmar", **datos)
        self.assertRedirigeAlResumen(primera)
        compra = Compra.objects.get()
        segunda = self.enviar(accion="confirmar", **datos)
        self.assertEqual(segunda.status_code, 200)
        self.assertContains(
            segunda,
            f"Ya se registró una compra idéntica hace menos de un minuto (compra N.º {compra.pk}). "
            "¿Registrar otra?",
        )
        self.assertNotContains(segunda, "excede el límite")
        self.assertNotContains(segunda, self.TEXTO)
        self.assertEqual(Compra.objects.count(), 1)
        self.assertEqual(Auditoria.objects.filter(tabla="compra").count(), 1)

    def test_confirmar_sin_vista_previa_una_compra_nueva_sigue_pidiendo_revisarla(self):
        self.enviar(accion="previsualizar", lineas=[(self.producto, "60")], modalidad="PAGO_UNICO",
                    n_cuotas="")
        self.client.get(URL)  # retira la vista previa
        respuesta = self.enviar(accion="confirmar", lineas=[(self.producto, "60")],
                                modalidad="PAGO_UNICO", n_cuotas="")
        self.assertContains(respuesta, self.TEXTO)
        self.assertNotContains(respuesta, "compra idéntica")

    def test_el_boton_confirmar_solo_aparece_con_una_vista_previa_valida(self):
        boton = 'value="confirmar"'
        self.assertNotContains(self.client.get(URL), boton)
        self.assertContains(self.previsualizar(), boton)
        # Una compra rechazada no deja botón de confirmar.
        rechazada = self.enviar(lineas=[(self.producto, "1000")])
        self.assertContains(rechazada, "excede el límite de crédito")
        self.assertNotContains(rechazada, boton)
        # Ni un formulario con errores.
        self.assertNotContains(self.enviar(n_cuotas="abc"), boton)


class IdenticasYHuella(BaseCompras):
    """Defensas del servicio: compra idéntica reciente y vista previa desactualizada."""

    def registrar(self, unidades="48", fecha=None, modalidad="CUOTAS", n_cuotas=3,
                  huella_revisada=None, confirmar_identica=None):
        """Sin `huella_revisada` explícita, usa la huella actual (vista previa al día)."""
        items = [(self.producto, D(unidades))]
        fecha = fecha or lima(2026, 9, 15)
        if huella_revisada is None:
            huella_revisada = huella(simular_compra(self.cliente, items, modalidad, n_cuotas, fecha))
        return registrar_compra(
            self.cliente, items, modalidad, n_cuotas, fecha, self.negocio,
            huella_revisada=huella_revisada, confirmar_identica=confirmar_identica,
        )

    def huella_actual(self, unidades="48", fecha=None):
        sim = simular_compra(
            self.cliente, [(self.producto, D(unidades))], "CUOTAS", 3, fecha or lima(2026, 9, 15)
        )
        return huella(sim)

    def test_huella_con_la_vista_previa_correcta_guarda(self):
        compra = self.registrar(huella_revisada=self.huella_actual())
        self.assertEqual(Compra.objects.get(), compra)

    def test_huella_sobrevive_al_viaje_por_json_de_la_sesion(self):
        actual = self.huella_actual()
        self.assertEqual(json.loads(json.dumps(actual)), actual)
        self.registrar(huella_revisada=json.loads(json.dumps(actual)))

    def test_huella_incluye_la_identica_reciente(self):
        self.assertEqual(self.huella_actual()["identica_reciente"], "")
        previa = self.registrar()
        self.assertEqual(self.huella_actual()["identica_reciente"], str(previa.pk))

    def test_huella_cubre_las_cifras_de_la_vista_previa(self):
        actual = self.huella_actual()
        for clave in ("identica_reciente",
                      "importe", "tem", "fecha_corte", "fecha_pago", "dias", "capital_capitalizado",
                      "cuota_fija", "interes_compensatorio", "total_a_pagar", "tcea",
                      "saldo_deudor", "limite", "disponible", "cliente", "modalidad", "n_cuotas",
                      "fecha_hora", "lineas", "cronograma"):
            self.assertIn(clave, actual)
        self.assertEqual(actual["lineas"][0][1], str(self.producto))  # con su descripción
        self.assertEqual(len(actual["cronograma"]), 3)
        self.assertEqual(len(actual["cronograma"][0]), 7)  # número, fecha y 5 importes

    def test_cambiar_el_precio_tras_simular_no_guarda(self):
        revisada = self.huella_actual()
        Producto.objects.filter(pk=self.producto.pk).update(precio_lista=D("11.00"))
        with self.assertRaises(VistaPreviaDesactualizada):
            self.registrar(huella_revisada=revisada)
        self.sin_compras()
        # Con la huella nueva, sí.
        self.producto.refresh_from_db()
        self.registrar(huella_revisada=self.huella_actual())
        self.assertEqual(Compra.objects.count(), 1)

    def test_producto_borrado_tras_simular_se_rechaza_sin_guardar(self):
        # Sin compras que lo usen, el producto se puede borrar entre la vista previa y el registro.
        revisada = self.huella_actual()
        Producto.objects.filter(pk=self.producto.pk).delete()
        with self.assertRaisesMessage(
            CompraRechazada, "Un producto de la compra ya no existe. Revisa la lista de productos."
        ):
            self.registrar(huella_revisada=revisada)
        self.sin_compras()
        self.assertFalse(Auditoria.objects.filter(tabla="compra").exists())

    def test_producto_dado_de_baja_o_sin_la_modalidad_tras_simular_se_rechaza(self):
        # Ya lo cubre `simular_compra` con el producto releído bajo el bloqueo.
        revisada = self.huella_actual()
        Producto.objects.filter(pk=self.producto.pk).update(estado=Producto.Estado.BAJA)
        with self.assertRaisesMessage(CompraRechazada, "dado de baja"):
            self.registrar(huella_revisada=revisada)
        Producto.objects.filter(pk=self.producto.pk).update(
            estado=Producto.Estado.ACTIVO, modalidad_venta=Producto.ModalidadVenta.PAGO_UNICO
        )
        with self.assertRaisesMessage(CompraRechazada, "no se vende en la modalidad elegida"):
            self.registrar(huella_revisada=revisada)
        self.sin_compras()

    def test_cambiar_el_saldo_tras_simular_no_guarda(self):
        revisada = self.huella_actual()
        self.registrar(unidades="10", modalidad="PAGO_UNICO", n_cuotas=None)  # sube el saldo
        with self.assertRaises(CompraRechazada):
            self.registrar(huella_revisada=revisada)
        self.assertEqual(Compra.objects.count(), 1)  # solo la otra compra

    def test_huella_de_otra_compra_no_vale(self):
        revisada = self.huella_actual("47")
        with self.assertRaises(VistaPreviaDesactualizada):
            self.registrar("48", huella_revisada=revisada)
        self.sin_compras()

    def test_sin_huella_el_servicio_no_guarda(self):
        args = (self.cliente, [(self.producto, D("48"))], "CUOTAS", 3, lima(2026, 9, 15), self.negocio)
        # La huella es obligatoria: no hay forma de guardar sin vista previa revisada.
        with self.assertRaises(TypeError):
            registrar_compra(*args)
        # Y una huella vacía o de otra cosa tampoco sirve.
        for falsa in (None, {}, "abc"):
            with self.subTest(huella=falsa), self.assertRaises(VistaPreviaDesactualizada):
                registrar_compra(*args, huella_revisada=falsa)
        self.sin_compras()
        self.assertFalse(Auditoria.objects.filter(tabla="compra").exists())


class CompraIdenticaRecienteTests(BaseCompras):
    """Una compra igual a otra registrada hace pocos minutos pide confirmación antes de guardarse.

    "Hace pocos minutos" se mide desde la hora de registro (la fila INSERT de la
    auditoría), no desde la fecha de la compra, que es editable. Por eso las
    pruebas mueven el reloj (`en`) y no la fecha de la compra.
    """

    def registrar(self, unidades="20", fecha=None, modalidad="CUOTAS", n_cuotas=3,
                  confirmar_identica=None, cliente=None, producto=None):
        return registrar_revisada(
            cliente or self.cliente, [(producto or self.producto, D(unidades))], modalidad,
            n_cuotas, fecha or lima(2026, 9, 15), self.negocio,
            confirmar_identica=confirmar_identica,
        )

    def en(self, minutos=0, segundos=0):
        """Mueve el reloj a AHORA + `minutos` (también el de la auditoría, que usa timezone.now)."""
        return mock.patch(
            "django.utils.timezone.now",
            return_value=AHORA + timedelta(minutes=minutos, seconds=segundos),
        )

    def registrada_hace(self, compra, **kwargs):
        """Cambia la hora de registro de `compra` (su fila de auditoría) a `kwargs` antes de ahora."""
        Auditoria.objects.filter(tabla="compra", id_registro=compra.pk).update(
            fecha_hora=AHORA - timedelta(**kwargs)
        )

    def buscar(self, unidades="20", modalidad="CUOTAS", n_cuotas=3):
        sim = simular_compra(
            self.cliente, [(self.producto, D(unidades))], modalidad, n_cuotas, lima(2026, 9, 15)
        )
        return sim.identica_reciente

    def test_identica_sin_confirmar_lanza_con_la_previa_y_no_guarda(self):
        previa = self.registrar()
        with self.en(3), self.assertRaises(CompraIdenticaReciente) as ctx:
            self.registrar()
        self.assertEqual(ctx.exception.previa, previa)
        self.assertEqual(
            str(ctx.exception),
            f"Ya se registró una compra idéntica hace 3 minutos (compra N.º {previa.pk}). "
            "¿Registrar otra?",
        )
        self.assertIsInstance(ctx.exception, CompraRechazada)
        self.assertEqual(Compra.objects.count(), 1)
        self.assertEqual(Auditoria.objects.filter(tabla="compra").count(), 1)

    def test_con_confirmar_identica_igual_a_la_previa_se_registra(self):
        previa = self.registrar()
        otra = self.registrar(confirmar_identica=previa.pk)
        self.assertNotEqual(otra.pk, previa.pk)
        self.assertEqual(Compra.objects.count(), 2)

    def test_doble_envio_de_la_confirmacion_vuelve_a_preguntar(self):
        previa = self.registrar()
        otra = self.registrar(confirmar_identica=previa.pk)
        # Segundo clic: lleva el pk de la primera previa, pero ahora la más reciente es `otra`.
        with self.assertRaises(CompraIdenticaReciente) as ctx:
            self.registrar(confirmar_identica=previa.pk)
        self.assertEqual(ctx.exception.previa, otra)
        self.assertEqual(Compra.objects.count(), 2)
        # Confirmar sobre la última sí deja registrar una tercera.
        self.registrar(confirmar_identica=otra.pk)
        self.assertEqual(Compra.objects.count(), 3)

    def test_confirmar_con_el_pk_de_otra_compra_no_vale(self):
        self.registrar()
        with self.assertRaises(CompraIdenticaReciente):
            self.registrar(confirmar_identica=999999)
        self.assertEqual(Compra.objects.count(), 1)

    def test_a_los_cinco_minutos_de_registrada_es_identica_y_a_los_seis_no(self):
        self.registrar()
        with self.en(5), self.assertRaises(CompraIdenticaReciente):
            self.registrar()
        with self.en(6):
            self.registrar()  # sin excepción
        self.assertEqual(Compra.objects.count(), 2)

    def test_compra_antigua_con_fecha_de_compra_cercana_no_avisa(self):
        # Registrada hace 7 días, pero con una fecha de compra a 3 minutos de la nueva:
        # medir por la fecha de compra daría un falso aviso.
        antigua = self.registrar(fecha=lima(2026, 9, 15, 10, 0))
        self.registrada_hace(antigua, days=7)
        self.registrar(fecha=lima(2026, 9, 15, 10, 3))  # sin excepción
        self.assertEqual(Compra.objects.count(), 2)

    def test_misma_compra_con_otra_fecha_registrada_hace_un_minuto_avisa(self):
        # Fechas de compra a 6 horas una de otra (fuera de cualquier ventana por fecha),
        # pero registrada hace solo 1 minuto: es un doble registro y debe avisar.
        previa = self.registrar(fecha=lima(2026, 9, 15, 4, 0))
        self.registrada_hace(previa, minutes=1)
        with self.assertRaises(CompraIdenticaReciente) as ctx:
            self.registrar(fecha=lima(2026, 9, 15, 10, 0))
        self.assertIn("hace 1 minuto (compra", str(ctx.exception))
        self.assertEqual(Compra.objects.count(), 1)

    def test_la_fecha_de_la_compra_no_cambia_la_ventana(self):
        previa = self.registrar(fecha=lima(2026, 9, 15, 10, 3))
        # Con la fecha de la nueva antes o después de la previa, avisa por igual.
        for fecha in (lima(2026, 9, 15, 10, 0), lima(2026, 9, 15, 10, 6), lima(2026, 9, 20)):
            with self.subTest(fecha=fecha), self.assertRaises(CompraIdenticaReciente) as ctx:
                self.registrar(fecha=fecha)
            self.assertEqual(ctx.exception.previa, previa)
            self.assertIn("hace menos de un minuto", str(ctx.exception))

    def test_textos_del_aviso(self):
        self.registrar()
        previa = self.buscar()  # con `registrada_en`, como la entrega la búsqueda
        casos = [  # (minutos, segundos después del registro, texto)
            (0, 0, "hace menos de un minuto"),
            (0, 59, "hace menos de un minuto"),
            (1, 0, "hace 1 minuto"),
            (4, 59, "hace 4 minutos"),
        ]
        for minutos, segundos, texto in casos:
            with self.subTest(texto=texto), self.en(minutos, segundos):
                self.assertIn(texto, mensaje_compra_identica(previa))
                self.assertNotIn("diferencia", mensaje_compra_identica(previa))

    def test_otra_cantidad_importe_modalidad_cuotas_o_cliente_no_es_identica(self):
        self.registrar("10")
        self.registrar("11")                       # otra cantidad (y otro importe)
        self.registrar("10", modalidad="PAGO_UNICO", n_cuotas=None)  # otra modalidad
        self.registrar("10", n_cuotas=4)           # otras cuotas
        otro = crear_cliente(self.tienda, dni="11111111")
        self.registrar("10", cliente=otro)         # otro cliente
        self.assertEqual(Compra.objects.count(), 5)

    def test_mismo_importe_con_otras_lineas_no_es_identica(self):
        # Todas suman S/ 200.00 en la misma fecha, hora y modalidad.
        caro = Producto.objects.create(
            tienda=self.tienda, descripcion="Detergente", precio_contado=D("18.00"),
            precio_lista=D("20.00"),
        )
        fecha = lima(2026, 9, 15)
        compras = [
            [(self.producto, D("20"))],
            [(caro, D("10"))],                                   # otro producto
            [(self.producto, D("10")), (caro, D("5"))],          # varias líneas
            [(self.producto, D("15")), (self.producto, D("5"))],  # misma suma, otras líneas
        ]
        for lineas in compras:
            registrar_revisada(self.cliente, lineas, "PAGO_UNICO", None, fecha, self.negocio)
        self.assertEqual(Compra.objects.count(), 4)
        # La misma lista de líneas, aunque en otro orden, sí es idéntica.
        with self.assertRaises(CompraIdenticaReciente):
            registrar_revisada(
                self.cliente, [(caro, D("5")), (self.producto, D("10"))], "PAGO_UNICO", None,
                fecha, self.negocio,
            )
        self.assertEqual(Compra.objects.count(), 4)

    def test_un_precio_distinto_en_el_detalle_no_es_identica(self):
        self.registrar()
        DetalleCompra.objects.update(precio_lista=D("9.50"))
        self.registrar()  # el detalle guardado ya no coincide: se acepta
        self.assertEqual(Compra.objects.count(), 2)

    def test_una_compra_sin_auditoria_no_cuenta_como_reciente(self):
        # Sin fila INSERT no hay hora de registro: no se puede decir que sea reciente.
        self.registrar()
        Auditoria.objects.filter(tabla="compra").delete()
        self.assertIsNone(self.buscar())

    def test_la_identica_se_explica_aunque_ya_no_quepa_en_el_limite(self):
        self.registrar("60", modalidad="PAGO_UNICO", n_cuotas=None)  # S/ 600 de S/ 1000
        # Ya no hay vista previa válida (excedería el límite), así que no hay huella que
        # calcular; no se llega a compararla: la idéntica se explica antes que el límite.
        with self.assertRaises(CompraIdenticaReciente):
            registrar_compra(
                self.cliente, [(self.producto, D("60"))], "PAGO_UNICO", None, lima(2026, 9, 15),
                self.negocio, huella_revisada={},
            )
        self.assertEqual(Compra.objects.count(), 1)

    def test_devuelve_la_mas_reciente_por_hora_de_registro(self):
        primera = self.registrar()
        with self.en(2):
            segunda = self.registrar(confirmar_identica=primera.pk)
        # Desde el minuto 3 ambas están dentro de la ventana: gana la registrada después.
        with self.en(3):
            self.assertEqual(self.buscar(), segunda)
        # Registradas en el mismo instante, desempata el pk más alto.
        with self.en(2):
            copia = self.registrar(confirmar_identica=segunda.pk)
            self.assertEqual(self.buscar(), copia)

    def test_la_simulacion_devuelve_la_identica_o_none(self):
        self.assertIsNone(self.buscar())
        compra = self.registrar()
        self.assertEqual(self.buscar(), compra)
        self.assertIsNone(self.buscar("19"))  # otra cantidad: no es idéntica
        self.assertIsNone(self.buscar(n_cuotas=4))  # otras cuotas: tampoco
        with self.en(6):  # fuera de la ventana de 5 minutos
            self.assertIsNone(self.buscar())

    def test_simular_no_lanza_y_avisa_en_identica_reciente(self):
        # La vista previa de una compra repetida sigue funcionando: solo avisa.
        args = (self.cliente, [(self.producto, D("20"))], "CUOTAS", 3, lima(2026, 9, 15))
        self.assertIsNone(simular_compra(*args).identica_reciente)
        previa = self.registrar()
        self.assertEqual(simular_compra(*args).identica_reciente, previa)


class DeudaVencidaTests(BaseCompras):
    """Un cliente con deuda vencida sin pagar no puede comprar (D5).

    Las compras de prueba se hacen el 05/10/2026. La deuda vence al día siguiente
    de su fecha de pago.
    """

    FECHA = lima(2026, 10, 5)

    def compra(self, cliente=None, **extra):
        cliente = cliente or self.cliente
        datos = dict(
            cliente=cliente, condicion=cliente.condiciones.get(), fecha_hora_compra=lima(2026, 8, 1),
            modalidad_pago="PAGO_UNICO", importe=D("100.00"), tem=D("0.03"),
            fecha_corte=date(2026, 9, 20), fecha_pago=date(2026, 9, 26), dias=25,
            capital_capitalizado=D("100.00"),
        )
        datos.update(extra)
        return Compra.objects.create(**datos)

    def cuota(self, vence, estado, cliente=None):
        compra = self.compra(cliente, modalidad_pago="CUOTAS", n_cuotas=2)
        return Cuota.objects.create(
            compra=compra, numero=1, fecha_vencimiento=vence, saldo_inicial=D("100.00"),
            interes=D("5.00"), amortizacion=D("50.00"), cuota=D("55.00"),
            saldo_final=D("50.00"), estado=estado,
        )

    def estado_cuenta(self, estado, pago=date(2026, 9, 26)):
        return EstadoCuenta.objects.create(
            cliente=self.cliente, fecha_corte=pago - timedelta(days=6), fecha_pago=pago,
            total_capital=D("100.00"), total_interes=D("5.00"), total_a_pagar=D("105.00"),
            estado=estado,
        )

    def simular(self, **extra):
        return simular_compra(
            self.cliente, [(self.producto, D("1"))], "PAGO_UNICO", None, self.FECHA, **extra
        )

    def assertBloquea(self, desde):
        with self.assertRaises(CompraRechazada) as ctx:
            self.simular()
        self.assertEqual(
            str(ctx.exception),
            f"Compra rechazada: el cliente tiene deuda vencida sin pagar desde el {desde}. "
            "Podrá volver a comprar cuando se ponga al día.",
        )

    def test_sin_deudas_no_bloquea(self):
        self.assertIsNone(deuda_vencida(self.cliente, date(2026, 10, 5)))
        self.simular()

    def test_cuota_vencida_bloquea(self):
        self.cuota(date(2026, 9, 26), Cuota.Estado.VENCIDA)
        self.assertBloquea("26/09/2026")

    def test_cuota_pendiente_con_vencimiento_pasado_bloquea(self):
        self.cuota(date(2026, 10, 4), Cuota.Estado.PENDIENTE)
        self.assertBloquea("04/10/2026")

    def test_cuota_que_vence_el_dia_de_la_compra_no_bloquea(self):
        self.cuota(date(2026, 10, 5), Cuota.Estado.PENDIENTE)
        self.simular()

    def test_pago_unico_pendiente_vencido_bloquea(self):
        self.compra(fecha_pago=date(2026, 10, 4))
        self.assertBloquea("04/10/2026")

    def test_pago_unico_que_vence_el_dia_de_la_compra_no_bloquea(self):
        self.compra(fecha_pago=date(2026, 10, 5), fecha_corte=date(2026, 9, 30))
        self.simular()

    def test_estado_de_cuenta_en_mora_bloquea(self):
        self.estado_cuenta(EstadoCuenta.Estado.EN_MORA)
        self.assertBloquea("26/09/2026")

    def test_estado_de_cuenta_por_vencer_o_pagado_no_bloquea(self):
        self.estado_cuenta(EstadoCuenta.Estado.POR_VENCER)
        self.simular()
        EstadoCuenta.objects.update(estado=EstadoCuenta.Estado.PAGADO)
        self.simular()

    def test_lo_pagado_no_bloquea(self):
        self.cuota(date(2026, 9, 26), Cuota.Estado.PAGADA)
        self.compra(fecha_pago=date(2026, 9, 26), estado=Compra.Estado.PAGADA)
        self.simular()

    def test_la_deuda_de_otro_cliente_no_bloquea(self):
        otro = crear_cliente(self.tienda, dni="11111111")
        self.cuota(date(2026, 9, 26), Cuota.Estado.VENCIDA, cliente=otro)
        self.simular()

    def test_devuelve_la_fecha_mas_antigua(self):
        self.cuota(date(2026, 9, 30), Cuota.Estado.VENCIDA)
        self.compra(fecha_pago=date(2026, 9, 10), fecha_corte=date(2026, 9, 5))
        self.estado_cuenta(EstadoCuenta.Estado.EN_MORA, pago=date(2026, 9, 20))
        self.assertEqual(deuda_vencida(self.cliente, date(2026, 10, 5)), date(2026, 9, 10))

    def test_bloquea_aunque_la_compra_lleve_lineas_y_no_guarda_nada_nuevo(self):
        self.cuota(date(2026, 9, 26), Cuota.Estado.VENCIDA)
        antes = (Compra.objects.count(), DetalleCompra.objects.count(), Cuota.objects.count())
        with self.assertRaisesMessage(CompraRechazada, "deuda vencida sin pagar desde el 26/09/2026"):
            registrar_revisada(
                self.cliente, [(self.producto, D("2")), (self.producto, D("3"))], "CUOTAS", 3,
                self.FECHA, self.negocio,
            )
        self.assertEqual(
            (Compra.objects.count(), DetalleCompra.objects.count(), Cuota.objects.count()), antes
        )
        self.assertFalse(Auditoria.objects.filter(tabla="compra").exists())

    def test_se_muestra_en_la_pantalla_y_se_desbloquea_al_pagar(self):
        cuota = self.cuota(date(2026, 9, 26), Cuota.Estado.VENCIDA)
        self.ingresar()
        datos = dict(lineas=[(self.producto, "1")], modalidad="PAGO_UNICO", n_cuotas="",
                     fecha="2026-10-05T10:00")
        respuesta = self.enviar(accion="previsualizar", **datos)
        self.assertContains(respuesta, "deuda vencida sin pagar desde el 26/09/2026")
        self.assertIsNone(respuesta.context["simulacion"])
        # Cuando t9 la marque como pagada, vuelve a comprar.
        Cuota.objects.filter(pk=cuota.pk).update(estado=Cuota.Estado.PAGADA)
        Compra.objects.update(estado=Compra.Estado.PAGADA)
        self.assertIsNotNone(self.enviar(accion="previsualizar", **datos).context["simulacion"])


class SoloSolesTests(BaseCompras):
    """Alcance mínimo (P1): solo créditos en soles. El modelo admite USD, pero una
    condición vigente en dólares no puede comprar. Compras del 10/10/2026 (caso B)."""

    FECHA = lima(2026, 10, 10)

    def setUp(self):
        super().setUp()
        # Versiona la condición: la de soles termina el 30/09 y desde el 01/10 rige una en dólares.
        vieja = self.cliente.condiciones.get(vigente_hasta__isnull=True)
        vieja.vigente_hasta = date(2026, 9, 30)
        vieja.save()
        CondicionCredito.objects.create(
            cliente=self.cliente, moneda="USD", valor_tasa_c=D("0.03"), periodo_c=30,
            valor_tasa_m=D("0.05"), dia_corte=20, hora_corte=time(23, 59), dia_pago=26,
            limite_credito=D("1000.00"), max_cuotas=6, vigente_desde=date(2026, 10, 1),
        )

    def test_condicion_en_dolares_se_rechaza_al_simular(self):
        with self.assertRaisesMessage(CompraRechazada, MENSAJE_SOLO_SOLES):
            simular_compra(self.cliente, [(self.producto, D("35"))], "CUOTAS", 4, self.FECHA)

    def test_condicion_en_dolares_no_guarda_nada(self):
        with self.assertRaisesMessage(CompraRechazada, MENSAJE_SOLO_SOLES):
            registrar_compra(
                self.cliente, [(self.producto, D("35"))], "CUOTAS", 4, self.FECHA, self.negocio,
                huella_revisada={},
            )
        self.assertEqual(Compra.objects.count(), 0)

    def test_con_la_condicion_anterior_en_soles_si_se_puede(self):
        sim = simular_compra(
            self.cliente, [(self.producto, D("35"))], "CUOTAS", 4, lima(2026, 9, 15)
        )
        self.assertEqual(sim.condicion.moneda, "PEN")

    def test_el_rechazo_se_muestra_en_la_pantalla(self):
        self.ingresar()
        respuesta = self.enviar(
            lineas=[(self.producto, "35")], n_cuotas="4", fecha="2026-10-10T10:00"
        )
        self.assertContains(respuesta, MENSAJE_SOLO_SOLES)
        self.assertIsNone(respuesta.context["simulacion"])


class ConfirmacionDesdeLaPantalla(BaseCompras):
    def setUp(self):
        super().setUp()
        self.ingresar()

    def test_si_cambia_el_saldo_tras_la_vista_previa_no_guarda(self):
        self.previsualizar()
        Compra.objects.create(
            cliente=self.cliente, condicion=self.cliente.condiciones.get(),
            fecha_hora_compra=lima(2026, 9, 1), modalidad_pago="PAGO_UNICO", importe=D("10.00"),
            tem=D("0.03"), fecha_corte=date(2026, 9, 20), fecha_pago=date(2026, 9, 26),
            dias=25, capital_capitalizado=D("10.00"),
        )
        respuesta = self.enviar(accion="confirmar")
        self.assertContains(respuesta, "Revisa la vista previa antes de confirmar.")
        self.assertContains(respuesta, "Vista previa")  # se muestra la vista previa nueva
        self.assertEqual(Compra.objects.count(), 1)  # solo la deuda previa

    def test_un_get_retira_la_vista_previa_guardada(self):
        self.previsualizar()
        self.client.get(URL)
        respuesta = self.enviar(accion="confirmar")
        self.assertContains(respuesta, "Revisa la vista previa antes de confirmar.")
        self.sin_compras()

    def test_duplicada_desde_la_pantalla_muestra_el_mensaje(self):
        self.confirmar_con_previa()
        self.previsualizar()
        respuesta = self.enviar(accion="confirmar")
        self.assertContains(respuesta, "Ya se registró una compra idéntica")
        self.assertEqual(Compra.objects.count(), 1)  # sin confirmar, no se guarda otra


@skipUnless(connection.vendor == "postgresql", "El bloqueo por fila solo se prueba en PostgreSQL.")
class ComprasConcurrentes(TransactionTestCase):
    """Dos hilos reales, cada uno con su conexión y su transacción.

    Se usa TransactionTestCase porque cada hilo debe ver lo que el otro confirma;
    en un TestCase todo viviría en una transacción sin confirmar.
    """

    def setUp(self):
        reloj = mock.patch("django.utils.timezone.now", return_value=AHORA)
        reloj.start()
        self.addCleanup(reloj.stop)
        self.tienda = crear_tienda()
        self.negocio = Usuario.objects.create_user(
            "negocio", password=CLAVE, rol=Usuario.Rol.ADMIN_NEGOCIO, tienda=self.tienda
        )
        self.cliente = crear_cliente(self.tienda)
        self.producto = Producto.objects.create(
            tienda=self.tienda, descripcion="Aceite", precio_contado=D("9.00"),
            precio_lista=D("10.00"),
        )

    def lanzar_a_la_vez(self, *compras):
        """Cada compra es (unidades, fecha) o (unidades, fecha, confirmar_identica).
        Devuelve el resultado de cada hilo: la Compra creada o la CompraRechazada recibida."""
        salida = [None] * len(compras)
        barrera = threading.Barrier(len(compras), timeout=30)
        original = simular_compra

        def simular_despacio(*args, **kwargs):
            # Corre con el cliente ya bloqueado: el que gana retiene el bloqueo un
            # momento y el otro tiene que esperar de verdad, no llegar después.
            resultado = original(*args, **kwargs)
            reloj_de_pared.sleep(0.5)
            return resultado

        def hilo(i, unidades, fecha, confirmar=None):
            try:
                barrera.wait()
                try:
                    salida[i] = registrar_revisada(
                        self.cliente, [(self.producto, D(unidades))], "PAGO_UNICO", None,
                        fecha, self.negocio, confirmar_identica=confirmar,
                    )
                except Exception as error:  # el resultado se revisa en la prueba
                    salida[i] = error
            finally:
                connection.close()

        with mock.patch("creditos.servicios.simular_compra", side_effect=simular_despacio):
            hilos = [
                threading.Thread(target=hilo, args=(i, *compra))
                for i, compra in enumerate(compras)
            ]
            for h in hilos:
                h.start()
            for h in hilos:
                h.join(timeout=60)
        self.assertFalse(any(h.is_alive() for h in hilos), "un hilo quedó colgado")
        return salida

    def test_doble_confirmacion_simultanea_crea_una_sola_compra(self):
        fecha = lima(2026, 9, 15)
        resultados = self.lanzar_a_la_vez(("10", fecha), ("10", fecha))
        creadas = [r for r in resultados if isinstance(r, Compra)]
        rechazos = [r for r in resultados if isinstance(r, CompraRechazada)]
        self.assertEqual((len(creadas), len(rechazos)), (1, 1), resultados)
        self.assertIsInstance(rechazos[0], CompraIdenticaReciente)
        self.assertIn("compra idéntica", str(rechazos[0]))
        self.assertEqual(Compra.objects.count(), 1)
        self.assertEqual(Auditoria.objects.filter(tabla="compra").count(), 1)

    def test_doble_clic_en_registrar_otra_crea_solo_una_mas(self):
        # Ya existe una compra; dos confirmaciones simultáneas de "registrar otra"
        # llevan el pk de esa previa. La segunda encuentra como más reciente la que
        # acaba de crear la primera (otro pk) y vuelve a preguntar.
        fecha = lima(2026, 9, 15)
        previa = registrar_revisada(
            self.cliente, [(self.producto, D("10"))], "PAGO_UNICO", None, fecha, self.negocio
        )
        resultados = self.lanzar_a_la_vez(("10", fecha, previa.pk), ("10", fecha, previa.pk))
        creadas = [r for r in resultados if isinstance(r, Compra)]
        rechazos = [r for r in resultados if isinstance(r, CompraIdenticaReciente)]
        self.assertEqual((len(creadas), len(rechazos)), (1, 1), resultados)
        self.assertEqual(rechazos[0].previa, creadas[0])
        self.assertEqual(Compra.objects.count(), 2)

    def test_dos_compras_distintas_que_juntas_pasan_el_limite_solo_guardan_una(self):
        # Límite S/ 1000: cada una (S/ 600 y S/ 610) cabe sola, las dos juntas no.
        # Las unidades difieren a propósito: la ventana de "compra idéntica" se mide
        # por la hora de registro, así que dos compras iguales se rechazarían por
        # idénticas y no por el límite, que es lo que se quiere probar aquí.
        resultados = self.lanzar_a_la_vez(
            ("60", lima(2026, 9, 15)), ("61", lima(2026, 9, 16))
        )
        creadas = [r for r in resultados if isinstance(r, Compra)]
        rechazos = [r for r in resultados if isinstance(r, CompraRechazada)]
        self.assertEqual((len(creadas), len(rechazos)), (1, 1), resultados)
        self.assertIn("excede el límite de crédito", str(rechazos[0]))
        self.assertEqual(Compra.objects.count(), 1)
        # Puede ganar cualquiera de las dos: el saldo es el importe de la creada.
        saldo = saldo_deudor(self.cliente)
        self.assertIn(saldo, (D("600.00"), D("610.00")))
        self.assertEqual(saldo, creadas[0].importe)
        self.assertLessEqual(saldo, D("1000.00"))
