"""Pruebas del cálculo financiero con las cifras de docs/specs/02-calculo.md
y del brochure del informe (Anexo C)."""
from datetime import date, datetime, time
from datetime import timezone as tz
from decimal import Decimal as D

from django.test import SimpleTestCase

from creditos.calculo import (
    asignar_ciclo,
    calcular_tcea,
    convertir_a_tem,
    dias360,
    dias_mora,
    fecha_del_mes,
    generar_cronograma,
    interes_compensatorio_mora,
    interes_moratorio,
    interes_pago_unico,
    sumar_meses,
)

TEM = D("0.0300000")  # 3 % efectiva mensual
TEM_MORA = D("0.0500000")  # 5 % efectiva mensual
CORTE, HORA_CORTE, PAGO = 20, time(23, 59), 26


def compra_en_cuotas(importe, fecha_hora, n):
    """Lo que hará el registro de una compra: ciclo, días de gracia y cronograma."""
    fc, fp = asignar_ciclo(fecha_hora, CORTE, HORA_CORTE, PAGO)
    dg = dias360(fecha_hora.date(), fp)
    return fc, fp, dg, generar_cronograma(D(importe), TEM, dg, n, fp, PAGO)


def flujos_de(fecha_compra, importe, cronograma):
    return [(fecha_compra, -D(importe))] + [(f.fecha_vencimiento, f.cuota) for f in cronograma.filas]


class CasosDeLaSpecTests(SimpleTestCase):
    def test_caso_a_ejemplo_del_enunciado(self):
        fc, fp, dg, cr = compra_en_cuotas("480", datetime(2026, 9, 15, 10, 0), 3)
        self.assertEqual((fc, fp, dg), (date(2026, 9, 20), date(2026, 9, 26), 11))
        self.assertEqual((cr.capital_capitalizado, cr.cuota_fija), (D("485.23"), D("171.54")))
        self.assertEqual(
            [f.fecha_vencimiento for f in cr.filas],
            [date(2026, 10, 26), date(2026, 11, 26), date(2026, 12, 26)],
        )
        self.assertEqual(cr.filas[-1].cuota, D("171.56"))

    def test_caso_b_cronograma_completo_y_tcea(self):
        fc, fp, dg, cr = compra_en_cuotas("350", datetime(2026, 10, 10, 12, 0), 4)
        self.assertEqual((fc, fp, dg), (date(2026, 10, 20), date(2026, 10, 26), 16))
        self.assertEqual((cr.capital_capitalizado, cr.cuota_fija), (D("355.56"), D("95.66")))
        esperado = [
            (1, date(2026, 11, 26), "355.56", "10.67", "84.99", "95.66", "270.57"),
            (2, date(2026, 12, 26), "270.57", "8.12", "87.54", "95.66", "183.03"),
            (3, date(2027, 1, 26), "183.03", "5.49", "90.17", "95.66", "92.86"),
            (4, date(2027, 2, 26), "92.86", "2.79", "92.86", "95.65", "0.00"),
        ]
        obtenido = [
            (f.numero, f.fecha_vencimiento, str(f.saldo_inicial), str(f.interes),
             str(f.amortizacion), str(f.cuota), str(f.saldo_final))
            for f in cr.filas
        ]
        self.assertEqual(obtenido, esperado)
        self.assertEqual(cr.total_intereses, D("27.07"))
        tcea = calcular_tcea(flujos_de(date(2026, 10, 10), "350", cr))
        self.assertEqual(tcea, D("0.4258795"))

    def test_caso_c_compra_despues_del_corte(self):
        fc, fp, dg, cr = compra_en_cuotas("350", datetime(2026, 10, 22, 9, 0), 4)
        self.assertEqual((fc, fp, dg), (date(2026, 11, 20), date(2026, 11, 26), 34))
        self.assertEqual((cr.capital_capitalizado, cr.cuota_fija), (D("361.92"), D("97.37")))
        self.assertEqual(cr.filas[0].fecha_vencimiento, date(2026, 12, 26))
        self.assertEqual(cr.filas[-1].cuota, D("97.36"))

    def test_caso_d_pago_unico(self):
        fc, fp = asignar_ciclo(datetime(2026, 10, 5, 11, 0), CORTE, HORA_CORTE, PAGO)
        dias = dias360(date(2026, 10, 5), fp)
        interes = interes_pago_unico(D("200"), TEM, dias)
        self.assertEqual((fp, dias, interes), (date(2026, 10, 26), 21, D("4.18")))
        self.assertEqual(D("200") + interes, D("204.18"))

    def test_caso_e_mora(self):
        dias = dias_mora(date(2026, 11, 26), date(2026, 11, 30))
        mora = interes_moratorio(D("95.66"), TEM_MORA, dias)
        self.assertEqual((dias, mora), (4, D("0.62")))
        # Material del curso: en la mora también corre el compensatorio (0.38).
        compensatorio = interes_compensatorio_mora(D("95.66"), TEM, dias)
        self.assertEqual(D("95.66") + mora + compensatorio, D("96.66"))

    def test_caso_e_compensatorio_durante_la_mora(self):
        # Material del curso: el compensatorio sigue corriendo en los días de atraso.
        self.assertEqual(interes_compensatorio_mora(D("95.66"), D("0.03"), 4), D("0.38"))
        self.assertEqual(interes_compensatorio_mora(D("95.66"), D("0.03"), 0), D("0.00"))

    def test_caso_f_tasa_nominal(self):
        self.assertEqual(convertir_a_tem("NOMINAL", D("0.36"), 360, 30), D("0.0300000"))


class BrochureDelInformeTests(SimpleTestCase):
    """Cifras publicadas para los vecinos en el Anexo C: deben salir del sistema."""

    def test_compra_de_350_en_2_3_4_y_6_cuotas(self):
        esperado = {2: ("185.82", "371.64"), 3: ("125.70", "377.11"),
                    4: ("95.66", "382.63"), 6: ("65.64", "393.82")}
        for n, (cuota, total) in esperado.items():
            with self.subTest(cuotas=n):
                *_, cr = compra_en_cuotas("350", datetime(2026, 10, 10, 12, 0), n)
                self.assertEqual(cr.cuota_fija, D(cuota))
                self.assertEqual(sum(f.cuota for f in cr.filas), D(total))

    def test_ejemplo_3_si_pagas_tarde(self):
        # Cuota de S/ 95.66 pagada con 5 días de atraso: mora 0.78 + interés 0.47 = S/ 96.91.
        mora = interes_moratorio(D("95.66"), TEM_MORA, 5)
        compensatorio = interes_compensatorio_mora(D("95.66"), TEM, 5)
        self.assertEqual((mora, compensatorio), (D("0.78"), D("0.47")))
        self.assertEqual(D("95.66") + mora + compensatorio, D("96.91"))

    def test_interes_por_cada_100_soles_segun_el_dia_de_compra(self):
        esperado = {1: (25, "2.49"), 10: (16, "1.59"), 20: (6, "0.59"), 21: (35, "3.51")}
        for dia, (dias, interes) in esperado.items():
            with self.subTest(dia=dia):
                _, fp = asignar_ciclo(datetime(2026, 10, dia, 12, 0), CORTE, HORA_CORTE, PAGO)
                d = dias360(date(2026, 10, dia), fp)
                self.assertEqual((d, interes_pago_unico(D("100"), TEM, d)), (dias, D(interes)))


class FechasTests(SimpleTestCase):
    def test_dias360(self):
        self.assertEqual(dias360(date(2026, 10, 10), date(2026, 10, 26)), 16)
        self.assertEqual(dias360(date(2026, 12, 26), date(2027, 1, 26)), 30)
        self.assertEqual(dias360(date(2026, 1, 31), date(2026, 3, 1)), 31)  # el 31 cuenta como 30

    def test_fecha_del_mes_ajusta_meses_cortos(self):
        self.assertEqual(fecha_del_mes(2026, 2, 30), date(2026, 2, 28))
        self.assertEqual(fecha_del_mes(2028, 2, 30), date(2028, 2, 29))

    def test_sumar_meses_cruza_el_anio_y_ajusta_febrero(self):
        self.assertEqual(sumar_meses(date(2026, 11, 26), 2, 26), date(2027, 1, 26))
        self.assertEqual(sumar_meses(date(2026, 1, 30), 1, 30), date(2026, 2, 28))


class CicloTests(SimpleTestCase):
    def ciclo(self, momento):
        return asignar_ciclo(momento, CORTE, HORA_CORTE, PAGO)

    def test_se_compara_al_minuto_con_la_hora_de_corte(self):
        dentro = (date(2026, 10, 20), date(2026, 10, 26))
        siguiente = (date(2026, 11, 20), date(2026, 11, 26))
        self.assertEqual(self.ciclo(datetime(2026, 10, 20, 23, 59, 30)), dentro)
        self.assertEqual(self.ciclo(datetime(2026, 10, 21, 0, 0)), siguiente)

    def test_diciembre_pasa_a_enero_del_anio_siguiente(self):
        self.assertEqual(self.ciclo(datetime(2026, 12, 25, 8, 0)), (date(2027, 1, 20), date(2027, 1, 26)))

    def test_usa_la_hora_de_lima_aunque_la_fecha_venga_en_utc(self):
        # 04:30 UTC del 21 son las 23:30 del 20 en Lima: todavía entra al corte del 20.
        self.assertEqual(
            self.ciclo(datetime(2026, 10, 21, 4, 30, tzinfo=tz.utc)),
            (date(2026, 10, 20), date(2026, 10, 26)),
        )


class TasasTests(SimpleTestCase):
    def test_tasa_efectiva_mensual_y_anual(self):
        self.assertEqual(convertir_a_tem("EFECTIVA", D("0.03"), 30), D("0.0300000"))
        self.assertEqual(convertir_a_tem("EFECTIVA", D("0.4257609"), 360), D("0.0300000"))

    def test_errores_de_tasa(self):
        with self.assertRaises(ValueError):
            convertir_a_tem("NOMINAL", D("0.36"), 360)
        with self.assertRaises(ValueError):
            convertir_a_tem("OTRA", D("0.03"), 30)


class CronogramaTests(SimpleTestCase):
    def test_el_saldo_siempre_termina_en_cero(self):
        for importe in ("1.00", "99.99", "350", "500"):
            for n in range(1, 13):
                with self.subTest(importe=importe, n=n):
                    cr = generar_cronograma(D(importe), TEM, 16, n, date(2026, 10, 26), 26)
                    self.assertEqual(cr.filas[-1].saldo_final, D("0.00"))
                    self.assertEqual(sum(f.amortizacion for f in cr.filas), cr.capital_capitalizado)

    def test_sin_dias_de_gracia_no_se_capitaliza(self):
        cr = generar_cronograma(D("350"), TEM, 0, 4, date(2026, 10, 26), 26)
        self.assertEqual(cr.capital_capitalizado, D("350.00"))

    def test_rechaza_datos_invalidos(self):
        for args in ((D("350"), TEM, 16, 0), (D("0"), TEM, 16, 4), (D("350"), D("-0.01"), 16, 4)):
            with self.subTest(args=args), self.assertRaises(ValueError):
                generar_cronograma(*args, date(2026, 10, 26), 26)


class MoraYTceaTests(SimpleTestCase):
    def test_sin_atraso_no_hay_mora(self):
        self.assertEqual(dias_mora(date(2026, 11, 26), date(2026, 11, 26)), 0)
        self.assertEqual(dias_mora(date(2026, 11, 26), date(2026, 11, 20)), 0)
        self.assertEqual(interes_moratorio(D("95.66"), TEM_MORA, 0), D("0.00"))

    def test_tcea_del_caso_a(self):
        *_, cr = compra_en_cuotas("480", datetime(2026, 9, 15, 10, 0), 3)
        self.assertEqual(calcular_tcea(flujos_de(date(2026, 9, 15), "480", cr)), D("0.4258758"))

    def test_tcea_necesita_dos_flujos(self):
        with self.assertRaises(ValueError):
            calcular_tcea([(date(2026, 10, 10), D("-350"))])
