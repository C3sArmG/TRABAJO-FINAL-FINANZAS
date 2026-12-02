"""Pruebas de las pantallas de t8: hoja resumen, aviso de compra idéntica y
montos en soles (el alcance mínimo solo admite créditos en soles).

Casos B y D: docs/specs/02-calculo.md. Se reutiliza la base de test_compras.
"""
import re
from datetime import date
from decimal import Decimal

from django.test import SimpleTestCase
from django.urls import reverse

from auditoria.models import Auditoria
from creditos.models import Compra, Cuota, EstadoCuenta
from creditos.servicios import MENSAJE_SOLO_SOLES, tea_equivalente
from creditos.templatetags.formato import porcentaje7
from creditos.tests import test_compras as base
from cuentas.models import Usuario
from cuentas.tests import CLAVE

D = Decimal
lima = base.lima
URL = base.URL
CASO_B = dict(lineas=None, n_cuotas="4", fecha="2026-10-10T10:00")  # 35 x S/ 10.00
CASO_D = dict(modalidad="PAGO_UNICO", n_cuotas="", fecha="2026-10-05T10:00")  # 20 x S/ 10.00


def texto_de_celdas(fila_html):
    """Textos de las celdas <td> de una fila, sin etiquetas ni espacios sobrantes."""
    celdas = re.findall(r"<td[^>]*>(.*?)</td>", fila_html, re.S)
    return [re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", c)).strip() for c in celdas]


def filas_del_cronograma(html):
    """Lista de textos de celdas de cada fila del cuerpo del cronograma."""
    cuerpo = re.search(r"<tbody>(.*?)</tbody>", html[html.index("Saldo inicial"):], re.S).group(1)
    return [texto_de_celdas(f) for f in re.findall(r"<tr[^>]*>(.*?)</tr>", cuerpo, re.S)]


class PantallasBase(base.BaseCompras):
    def setUp(self):
        super().setUp()
        self.ingresar()

    def caso_b(self):
        return dict(CASO_B, lineas=[(self.producto, "35")])

    def caso_d(self):
        return dict(CASO_D, lineas=[(self.producto, "20")])

    def registrar(self, **datos):
        """Previsualiza y confirma; devuelve la compra creada, con la hoja resumen ya cargada."""
        respuesta = self.confirmar_con_previa(**datos)
        self.assertEqual(respuesta.status_code, 302)
        return Compra.objects.order_by("-pk").first()

    def hacer_usd(self):
        condicion = self.cliente.condiciones.get()
        condicion.moneda = "USD"
        condicion.save()

class FuncionesPuras(SimpleTestCase):
    def test_tea_equivalente_de_3_por_ciento_mensual(self):
        tea = tea_equivalente(D("0.0300000"))
        self.assertEqual(tea, D("1.03") ** 12 - 1)
        # Redondear la fracción a 7 decimales antes de pasarla a porcentaje daría 42.5760900.
        self.assertEqual(tea.quantize(D("0.0000001")), D("0.4257609"))
        self.assertEqual(porcentaje7(tea), "42.5760887 %")

    def test_filtro_porcentaje7(self):
        self.assertEqual(porcentaje7(D("0.05")), "5.0000000 %")
        self.assertEqual(porcentaje7(D("0.00000005")), "0.0000050 %")
        self.assertEqual(porcentaje7(D("0.123456785")), "12.3456785 %")
        self.assertEqual(porcentaje7(D("0.000000000050")), "0.0000000 %")
        self.assertEqual(porcentaje7(D("0.0000000005")), "0.0000001 %")  # mitad hacia arriba
        self.assertEqual(porcentaje7(None), "—")



class HojaResumen(PantallasBase):
    def resumen(self, compra):
        return self.client.get(reverse("creditos:resumen_compra", args=[compra.pk]))

    def test_tras_confirmar_redirige_a_la_hoja_resumen_con_el_mensaje_de_exito(self):
        self.previsualizar(**self.caso_b())
        respuesta = self.enviar(accion="confirmar", **self.caso_b())
        compra = Compra.objects.get()
        self.assertRedirects(
            respuesta, reverse("creditos:resumen_compra", args=[compra.pk]),
            fetch_redirect_response=False,
        )
        pantalla = self.client.get(respuesta["Location"])
        self.assertContains(pantalla, f"Compra N.º {compra.pk} registrada")
        self.assertContains(pantalla, f"Hoja resumen de la compra N.º {compra.pk}")

    def test_caso_b_muestra_datos_tasas_gracia_e_intereses(self):
        compra = self.registrar(**self.caso_b())
        pantalla = self.resumen(compra)
        for texto in (
            "Cliente Prueba (DNI 00000001)", f"Compra N.º {compra.pk}", "10/10/2026 10:00",
            "Soles (PEN)", "S/ 350.00", "(4 cuotas)",
            "0.0300000 (3.00000 %)", "42.5760887 %",
            "5.00000 % · tasa efectiva · periodo mensual (30)",
            "20/10/2026", "26/10/2026",
            "0.4258795 (42.58795 %)",  # TCEA, mismo formato que la vista previa
            "Total a pagar:</strong> S/ 382.63",
            "Intereses totales:</strong> S/ 32.63, de los cuales S/ 5.56 corresponden al periodo de gracia.",
            "Aceite", "S/ 10.00",  # detalle en soles del catálogo
        ):
            self.assertContains(pantalla, texto)
        self.assertNotContains(pantalla, "Tipo de cambio compra")

    def test_caso_b_cronograma_con_la_fila_visual_de_gracia_y_las_cuatro_cuotas(self):
        compra = self.registrar(**self.caso_b())
        filas = filas_del_cronograma(self.resumen(compra).content.decode())
        self.assertEqual(filas, [
            ["Gracia", "26/10/2026", "S/ 350.00", "S/ 5.56", "S/ 0.00", "S/ 0.00", "S/ 355.56", ""],
            # Reloj de prueba: 01/12/2026. La 1.ª cuota (26/11) ya venció sin pagarse.
            ["1", "26/11/2026", "S/ 355.56", "S/ 10.67", "S/ 84.99", "S/ 95.66", "S/ 270.57", "Vencida"],
            ["2", "26/12/2026", "S/ 270.57", "S/ 8.12", "S/ 87.54", "S/ 95.66", "S/ 183.03", "Pendiente"],
            ["3", "26/01/2027", "S/ 183.03", "S/ 5.49", "S/ 90.17", "S/ 95.66", "S/ 92.86", "Pendiente"],
            ["4", "26/02/2027", "S/ 92.86", "S/ 2.79", "S/ 92.86", "S/ 95.65", "S/ 0.00", "Pendiente"],
        ])
        # La fila de gracia es solo visual: no se guarda como cuota.
        self.assertEqual(compra.cuotas.count(), 4)
        self.assertEqual(sum(c.interes for c in compra.cuotas.all()) + D("5.56"), D("32.63"))

    def test_la_vista_previa_muestra_la_misma_fila_de_gracia_que_se_guarda(self):
        previa = self.enviar(**self.caso_b())
        filas_previa = filas_del_cronograma(previa.content.decode())
        self.assertEqual(filas_previa[0][:7], [
            "Gracia", "26/10/2026", "S/ 350.00", "S/ 5.56", "S/ 0.00", "S/ 0.00", "S/ 355.56",
        ])
        compra = self.registrar(**self.caso_b())
        filas_guardadas = filas_del_cronograma(self.resumen(compra).content.decode())
        # Lo que se ve antes es lo que se guarda (salvo el estado, que solo existe al guardar).
        self.assertEqual([f[:7] for f in filas_previa], [f[:7] for f in filas_guardadas])

    def test_caso_d_pago_unico_sin_fila_de_gracia(self):
        compra = self.registrar(**self.caso_d())
        pantalla = self.resumen(compra)
        for texto in ("Pago único", "S/ 200.00", "S/ 4.18", "26/10/2026"):
            self.assertContains(pantalla, texto)
        self.assertContains(pantalla, "Total a pagar:</strong> S/ 204.18")
        self.assertContains(pantalla, "0.4256003 (42.56003 %)")
        self.assertNotContains(pantalla, "Gracia")
        self.assertNotContains(pantalla, "Saldo inicial")  # sin cronograma
        self.assertNotContains(pantalla, "periodo de gracia")

    def test_la_hoja_indica_que_el_credito_es_en_soles(self):
        pantalla = self.resumen(self.registrar(**self.caso_b()))
        self.assertContains(pantalla, "Soles (PEN)")
        self.assertNotContains(pantalla, "US$")
        self.assertNotContains(pantalla, "Tipo de cambio")

    def test_la_hoja_usa_lo_guardado_y_no_recalcula(self):
        compra = self.registrar(**self.caso_b())
        # Aunque la condición cambie después, la hoja muestra lo de la compra.
        condicion = compra.condicion
        condicion.valor_tasa_c = D("0.10")
        condicion.save()
        Cuota.objects.filter(compra=compra, numero=1).update(interes=D("11.11"), amortizacion=D("84.55"))
        filas = filas_del_cronograma(self.resumen(compra).content.decode())
        self.assertEqual(filas[1][3:5], ["S/ 11.11", "S/ 84.55"])
        self.assertContains(self.resumen(compra), "0.0300000 (3.00000 %)")

    def test_tasa_moratoria_nominal_muestra_la_capitalizacion(self):
        condicion = self.cliente.condiciones.get()
        condicion.tipo_tasa_m, condicion.periodo_m = "NOMINAL", 360
        condicion.valor_tasa_m, condicion.capitalizacion_m = D("0.36"), 30
        condicion.save()
        compra = self.registrar(**self.caso_d())
        self.assertContains(
            self.resumen(compra),
            "36.00000 % · tasa nominal · periodo anual (360) · capitalización mensual (30)",
        )

    def test_compra_de_otra_tienda_da_404(self):
        compra = self.registrar(**self.caso_d())
        Usuario.objects.create_user(
            "otro", password=CLAVE, rol=Usuario.Rol.ADMIN_NEGOCIO, tienda=self.otra_tienda
        )
        self.client.logout()
        self.client.login(username="otro", password=CLAVE)
        self.assertEqual(self.resumen(compra).status_code, 404)
        self.assertEqual(self.client.get(reverse("creditos:resumen_compra", args=[99999])).status_code, 404)

    def test_cliente_recibe_403_y_el_anonimo_va_al_login(self):
        compra = self.registrar(**self.caso_d())
        destino = reverse("creditos:resumen_compra", args=[compra.pk])
        Usuario.objects.create_user(
            "vecino", password=CLAVE, rol=Usuario.Rol.CLIENTE, tienda=self.tienda
        )
        self.client.logout()
        self.client.login(username="vecino", password=CLAVE)
        self.assertEqual(self.client.get(destino).status_code, 403)
        self.client.logout()
        self.assertRedirects(
            self.client.get(destino), f"{reverse('cuentas:login')}?next={destino}",
            fetch_redirect_response=False,
        )

    def test_la_hoja_es_de_solo_lectura(self):
        compra = self.registrar(**self.caso_d())
        respuesta = self.client.post(reverse("creditos:resumen_compra", args=[compra.pk]), {})
        self.assertEqual(respuesta.status_code, 200)  # no hay formulario ni acción: solo se muestra
        self.assertEqual(Compra.objects.count(), 1)
        self.assertNotContains(self.resumen(compra), 'name="accion"')


class SoloSoles(PantallasBase):
    def test_vista_previa_en_soles_sin_conversion(self):
        previa = self.enviar(**self.caso_b())
        self.assertNotContains(previa, "Tipo de cambio")
        self.assertNotContains(previa, "US$")
        self.assertContains(previa, "S/ 1,000.00")  # el límite

    def test_cliente_con_credito_en_dolares_se_rechaza_en_la_pantalla(self):
        self.hacer_usd()
        for accion in ("previsualizar", "confirmar"):
            respuesta = self.enviar(accion=accion, **self.caso_b())
            self.assertContains(respuesta, MENSAJE_SOLO_SOLES)
            self.assertNotContains(respuesta, 'value="confirmar"')
        self.sin_compras()

    def test_mensaje_de_exito_en_soles(self):
        self.previsualizar(**self.caso_b())
        respuesta = self.client.post(URL, self.datos(accion="confirmar", **self.caso_b()), follow=True)
        self.assertContains(respuesta, "importe S/ 350.00")
        self.assertContains(respuesta, "4 cuotas de S/ 95.66")

    def test_deuda_vencida_se_ve_en_la_pantalla_al_previsualizar_y_al_confirmar(self):
        compra = Compra.objects.create(
            cliente=self.cliente, condicion=self.cliente.condiciones.get(),
            fecha_hora_compra=lima(2026, 8, 1), modalidad_pago="PAGO_UNICO", importe=D("100.00"),
            tem=D("0.03"), fecha_corte=date(2026, 9, 20), fecha_pago=date(2026, 9, 26), dias=25,
            capital_capitalizado=D("100.00"),
        )
        for accion in ("previsualizar", "confirmar"):
            respuesta = self.enviar(accion=accion, **dict(CASO_B, lineas=[(self.producto, "1")]))
            self.assertContains(
                respuesta,
                "Compra rechazada: el cliente tiene deuda vencida sin pagar desde el 26/09/2026. "
                "Podrá volver a comprar cuando se ponga al día.",
            )
            self.assertNotContains(respuesta, 'value="confirmar"')
        self.assertEqual(Compra.objects.get(), compra)


class AvisoDeCompraIdentica(PantallasBase):
    """Una compra igual a otra de hace pocos minutos pide confirmación explícita."""

    AVISO = (
        "Ya se registró una compra idéntica hace menos de un minuto "
        "(compra N.º {pk}). ¿Registrar otra?"
    )

    def setUp(self):
        super().setUp()
        self.datos_d = self.caso_d()
        self.primera = self.registrar(**self.datos_d)

    def confirmar_identica(self, pk):
        cuerpo = self.datos(accion="confirmar", **self.datos_d)
        cuerpo["confirmar_identica"] = pk
        return self.client.post(URL, cuerpo)

    def test_la_vista_previa_avisa_y_pide_confirmar_con_el_pk_de_la_previa(self):
        previa = self.enviar(**self.datos_d)
        self.assertContains(previa, self.AVISO.format(pk=self.primera.pk))
        self.assertContains(previa, 'role="alert"')
        self.assertContains(previa, "Sí, registrar otra")
        self.assertContains(previa, f'name="confirmar_identica" value="{self.primera.pk}"')
        self.assertNotContains(previa, "Confirmar compra")
        self.assertEqual(Compra.objects.count(), 1)

    def test_sin_compra_identica_el_boton_es_el_normal_y_no_hay_campo_oculto(self):
        previa = self.enviar(**dict(self.datos_d, lineas=[(self.producto, "21")]))
        self.assertContains(previa, "Confirmar compra")
        self.assertNotContains(previa, "confirmar_identica")
        self.assertNotContains(previa, "compra idéntica")
        self.assertNotContains(previa, "Sí, registrar otra")

    def test_confirmar_sin_confirmar_identica_no_guarda_y_vuelve_a_avisar(self):
        self.previsualizar(**self.datos_d)
        respuesta = self.enviar(accion="confirmar", **self.datos_d)
        self.assertEqual(respuesta.status_code, 200)
        self.assertContains(respuesta, self.AVISO.format(pk=self.primera.pk))
        self.assertContains(respuesta, "Sí, registrar otra")
        self.assertContains(respuesta, "Vista previa")
        self.assertEqual(Compra.objects.count(), 1)
        self.assertEqual(Auditoria.objects.filter(tabla="compra").count(), 1)
        # Se guardó la nueva huella: ahora sí se puede confirmar "registrar otra".
        self.assertRedirigeAlResumen(self.confirmar_identica(self.primera.pk))
        self.assertEqual(Compra.objects.count(), 2)

    def test_con_confirmar_identica_correcto_guarda_la_segunda(self):
        self.previsualizar(**self.datos_d)
        self.assertRedirigeAlResumen(self.confirmar_identica(self.primera.pk))
        self.assertEqual(Compra.objects.count(), 2)
        self.assertEqual(Auditoria.objects.filter(tabla="compra").count(), 2)

    def test_repetir_el_mismo_post_de_confirmacion_no_crea_una_tercera(self):
        self.previsualizar(**self.datos_d)
        self.assertRedirigeAlResumen(self.confirmar_identica(self.primera.pk))
        segundo = self.confirmar_identica(self.primera.pk)  # doble envío: la huella ya se retiró
        self.assertEqual(segundo.status_code, 200)
        segunda = Compra.objects.order_by("-pk").first()
        self.assertContains(segundo, f"(compra N.º {segunda.pk})")
        self.assertContains(segundo, "Sí, registrar otra")
        self.assertEqual(Compra.objects.count(), 2)

    def test_confirmar_sin_huella_con_identica_avisa_sin_guardar_ni_pedir_revisar(self):
        self.client.get(URL)  # no hay vista previa en sesión
        respuesta = self.enviar(accion="confirmar", **self.datos_d)
        self.assertEqual(respuesta.status_code, 200)
        self.assertContains(respuesta, self.AVISO.format(pk=self.primera.pk))
        self.assertContains(respuesta, "Sí, registrar otra")
        self.assertNotContains(respuesta, "Revisa la vista previa antes de confirmar.")
        self.assertEqual(Compra.objects.count(), 1)

    def test_confirmar_identica_no_numerico_se_ignora_sin_romper(self):
        for valor in ("abc", "", "1.5", "99999999999999999999999"):
            with self.subTest(valor=valor):
                self.previsualizar(**self.datos_d)
                respuesta = self.confirmar_identica(valor)
                self.assertEqual(respuesta.status_code, 200)
                self.assertContains(respuesta, "Sí, registrar otra")
        self.assertEqual(Compra.objects.count(), 1)

    def test_confirmar_identica_de_otra_compra_no_vale(self):
        self.previsualizar(**self.datos_d)
        respuesta = self.confirmar_identica(self.primera.pk + 100)
        self.assertEqual(respuesta.status_code, 200)
        self.assertContains(respuesta, self.AVISO.format(pk=self.primera.pk))
        self.assertEqual(Compra.objects.count(), 1)

    def test_con_identica_y_deuda_vencida_la_vista_previa_muestra_el_rechazo(self):
        # La idéntica se registró antes de la mora; si ahora falla por otra regla, se muestra
        # ese rechazo y no un aviso de "registrar otra" que nunca podría guardarse.
        EstadoCuenta.objects.create(
            cliente=self.cliente, fecha_corte=date(2026, 9, 20), fecha_pago=date(2026, 9, 26),
            total_capital=D("100.00"), total_interes=D("5.00"), total_a_pagar=D("105.00"),
            estado=EstadoCuenta.Estado.EN_MORA,
        )
        previa = self.enviar(**self.datos_d)
        self.assertContains(previa, "Compra rechazada: el cliente tiene deuda vencida")
        self.assertNotContains(previa, "compra idéntica")
        self.assertNotContains(previa, "Sí, registrar otra")
        self.assertEqual(Compra.objects.count(), 1)

    def test_aparece_una_identica_despues_de_la_vista_previa(self):
        # Se previsualiza una compra nueva (sin idéntica) y, antes de confirmar, otra persona
        # registra la misma: no se guarda y se vuelve a mostrar la vista previa con el aviso.
        datos = dict(self.datos_d, lineas=[(self.producto, "21")])
        previa = self.previsualizar(**datos)
        self.assertNotContains(previa, "compra idéntica")
        competidora = base.registrar_revisada(
            self.cliente, [(self.producto, D("21"))], "PAGO_UNICO", None, lima(2026, 10, 5),
            self.negocio,
        )
        respuesta = self.enviar(accion="confirmar", **datos)
        self.assertEqual(respuesta.status_code, 200)
        self.assertContains(respuesta, self.AVISO.format(pk=competidora.pk))
        self.assertContains(respuesta, "Sí, registrar otra")
        self.assertEqual(Compra.objects.count(), 2)  # la primera y la competidora; ninguna nueva
        # Con el aviso a la vista, confirmar "registrar otra" ya guarda.
        cuerpo = self.datos(accion="confirmar", **datos)
        cuerpo["confirmar_identica"] = competidora.pk
        self.assertRedirigeAlResumen(self.client.post(URL, cuerpo))
        self.assertEqual(Compra.objects.count(), 3)

    def llenar_el_limite(self):
        """El límite igual al importe: la idéntica ya ocupó el cupo y otra igual no cabe."""
        condicion = self.cliente.condiciones.get()
        condicion.limite_credito = D("200.00")
        condicion.save()

    def test_vista_previa_con_identica_que_excede_el_limite_avisa_la_identica(self):
        # La idéntica tiene prioridad sobre el rechazo por límite en la vista previa:
        # un doble envío se explica como "ya se registró", no como "excede el límite".
        self.llenar_el_limite()
        previa = self.enviar(**self.datos_d)
        self.assertContains(previa, self.AVISO.format(pk=self.primera.pk))
        self.assertContains(previa, "Sí, registrar otra")
        self.assertNotContains(previa, "excede el límite")
        self.assertEqual(previa.context["simulacion"].identica_reciente, self.primera)
        self.assertEqual(Compra.objects.count(), 1)

    def test_aviso_de_que_otra_excedera_el_limite_solo_con_identica_y_exceso(self):
        AVISO_EXCESO = "Si registras otra, excederá el límite de crédito y no se guardará."
        # Idéntica que cabe en el límite: no hay aviso de exceso.
        previa = self.enviar(**self.datos_d)
        self.assertFalse(previa.context["simulacion"].excede_limite)
        self.assertNotContains(previa, AVISO_EXCESO)
        # Idéntica que además excede el límite: aparece junto a "Sí, registrar otra".
        self.llenar_el_limite()
        previa = self.enviar(**self.datos_d)
        self.assertTrue(previa.context["simulacion"].excede_limite)
        self.assertContains(previa, AVISO_EXCESO)
        self.assertContains(previa, "Sí, registrar otra")
        # Sin idéntica no hay aviso, aunque la compra se pase del límite (se rechaza).
        otra = self.enviar(**dict(self.datos_d, lineas=[(self.producto, "5000")]))
        self.assertNotContains(otra, AVISO_EXCESO)

    def test_confirmar_la_identica_que_excede_el_limite_rechaza_por_limite_sin_guardar(self):
        self.llenar_el_limite()
        self.previsualizar(**self.datos_d)
        respuesta = self.confirmar_identica(self.primera.pk)
        self.assertEqual(respuesta.status_code, 200)
        self.assertContains(
            respuesta, "Compra rechazada: excede el límite de crédito. Disponible: S/ 0.00"
        )
        self.assertNotContains(respuesta, "Sí, registrar otra")  # sin vista previa válida
        self.assertEqual(Compra.objects.count(), 1)
        self.assertEqual(Auditoria.objects.filter(tabla="compra").count(), 1)

    def test_confirmar_sin_huella_con_identica_que_llena_el_limite_avisa_la_identica(self):
        # El aviso no depende de que quepa en el límite: la idéntica ya ocupa el crédito.
        self.llenar_el_limite()
        self.client.get(URL)
        respuesta = self.enviar(accion="confirmar", **self.datos_d)
        self.assertContains(respuesta, self.AVISO.format(pk=self.primera.pk))
        self.assertNotContains(respuesta, "excede el límite")
        self.assertEqual(Compra.objects.count(), 1)
