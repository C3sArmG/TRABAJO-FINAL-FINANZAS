from datetime import date, time
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.test import TestCase

from cuentas.models import Tienda

from .models import Cliente, CondicionCredito


class ClienteTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.tienda = Tienda.objects.create(ruc="20123456789", nombre_comercial="A", direccion="X")
        cls.otra = Tienda.objects.create(ruc="20987654321", nombre_comercial="B", direccion="Y")

    def cliente(self, tienda=None, dni="45218890"):
        return Cliente.objects.create(
            tienda=tienda or self.tienda, dni=dni, nombres="Rosa", apellidos="Quispe",
            direccion="Jr. Los Olivos 234", telefono="987445210",
        )

    def test_dni_unico_por_tienda_pero_repetible_entre_tiendas(self):
        self.cliente()
        self.cliente(tienda=self.otra)
        with self.assertRaises(IntegrityError), transaction.atomic():
            self.cliente()

    def test_valida_dni_y_telefono(self):
        cliente = Cliente(
            tienda=self.tienda, dni="123", nombres="A", apellidos="B", direccion="C", telefono="12345",
        )
        with self.assertRaises(ValidationError) as ctx:
            cliente.full_clean()
        self.assertIn("dni", ctx.exception.message_dict)
        self.assertIn("telefono", ctx.exception.message_dict)


class CondicionCreditoTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        tienda = Tienda.objects.create(ruc="20123456789", nombre_comercial="A", direccion="X")
        cls.cliente = Cliente.objects.create(
            tienda=tienda, dni="45218890", nombres="Rosa", apellidos="Quispe",
            direccion="Jr. Los Olivos 234", telefono="987445210",
        )

    def condicion(self, **extra):
        return CondicionCredito.objects.create(cliente=self.cliente, **extra)

    def test_valores_por_defecto_son_los_del_proyecto(self):
        c = self.condicion()
        self.assertEqual(c.valor_tasa_c, Decimal("0.03"))
        self.assertEqual(c.valor_tasa_m, Decimal("0.05"))
        self.assertEqual(c.limite_credito, Decimal("500"))
        self.assertEqual((c.max_cuotas, c.dia_corte, c.dia_pago), (6, 20, 26))
        self.assertEqual(c.hora_corte, time(23, 59))

    def test_rechaza_valores_fuera_de_rango(self):
        invalidos = [
            {"valor_tasa_c": Decimal("0")},
            {"valor_tasa_m": Decimal("-1")},
            {"limite_credito": Decimal("0")},
            {"max_cuotas": 0},
            {"max_cuotas": 13},
            {"dia_corte": 26, "dia_pago": 26},
            {"dia_corte": 20, "dia_pago": 31},
            {"tipo_tasa_c": "NOMINAL"},
            {"tipo_tasa_c": "NOMINAL", "periodo_c": 30, "capitalizacion_c": 60},
        ]
        for extra in invalidos:
            with self.subTest(extra=extra), self.assertRaises(IntegrityError), transaction.atomic():
                self.condicion(**extra)

    def test_acepta_tasa_nominal_con_capitalizacion(self):
        self.condicion(tipo_tasa_c="NOMINAL", periodo_c=360, valor_tasa_c=Decimal("0.36"), capitalizacion_c=30)

    def test_clean_explica_los_errores_en_espanol(self):
        c = CondicionCredito(cliente=self.cliente, tipo_tasa_c="NOMINAL", dia_corte=26, dia_pago=20)
        with self.assertRaises(ValidationError) as ctx:
            c.clean()
        self.assertIn("capitalizacion_c", ctx.exception.message_dict)
        self.assertIn("dia_pago", ctx.exception.message_dict)

    def test_vigente_de_devuelve_la_condicion_de_cada_fecha(self):
        vieja = self.condicion(vigente_desde=date(2026, 1, 1), vigente_hasta=date(2026, 6, 30))
        nueva = self.condicion(vigente_desde=date(2026, 7, 1), limite_credito=Decimal("800"))
        self.assertEqual(CondicionCredito.vigente_de(self.cliente, date(2026, 3, 1)), vieja)
        self.assertEqual(CondicionCredito.vigente_de(self.cliente, date(2026, 12, 1)), nueva)
        self.assertIsNone(CondicionCredito.vigente_de(self.cliente, date(2025, 12, 31)))
