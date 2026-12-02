from datetime import date, datetime, timezone
from decimal import Decimal

from django.db import IntegrityError, transaction
from django.test import TestCase

from catalogo.models import Producto
from clientes.models import Cliente, CondicionCredito
from cuentas.models import Tienda, Usuario
from creditos.models import Compra, Cuota, DetalleCompra, EstadoCuenta, Pago

D = Decimal


class BaseCreditos(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.tienda = Tienda.objects.create(ruc="20123456789", nombre_comercial="A", direccion="X")
        cls.usuario = Usuario.objects.create_user(
            "negocio", password="Clave1234", rol=Usuario.Rol.ADMIN_NEGOCIO, tienda=cls.tienda
        )
        cls.cliente = Cliente.objects.create(
            tienda=cls.tienda, dni="45218890", nombres="Rosa", apellidos="Quispe",
            direccion="Jr. Los Olivos 234", telefono="987445210",
        )
        cls.condicion = CondicionCredito.objects.create(cliente=cls.cliente)
        cls.producto = Producto.objects.create(
            tienda=cls.tienda, descripcion="Arroz", precio_contado=D("4.00"), precio_lista=D("4.50")
        )

    def compra(self, **extra):
        datos = dict(
            cliente=self.cliente, condicion=self.condicion,
            fecha_hora_compra=datetime(2026, 10, 10, 15, 0, tzinfo=timezone.utc),
            modalidad_pago=Compra.Modalidad.CUOTAS, n_cuotas=4, importe=D("350.00"),
            tem=D("0.0300000"), fecha_corte=date(2026, 10, 20), fecha_pago=date(2026, 10, 26),
            dias=16, capital_capitalizado=D("355.56"), cuota_fija=D("95.66"),
        )
        datos.update(extra)
        return Compra.objects.create(**datos)

    def estado_cuenta(self, **extra):
        datos = dict(
            cliente=self.cliente, fecha_corte=date(2026, 11, 20), fecha_pago=date(2026, 11, 26),
            total_capital=D("84.99"), total_interes=D("10.67"), total_a_pagar=D("95.66"),
        )
        datos.update(extra)
        return EstadoCuenta.objects.create(**datos)


class CompraTests(BaseCreditos):
    def test_guarda_una_compra_en_cuotas_con_su_cronograma(self):
        compra = self.compra()
        DetalleCompra.objects.create(
            compra=compra, producto=self.producto, cantidad=D("0.500"),
            precio_lista=D("4.50"), subtotal=D("2.25"),
        )
        Cuota.objects.create(
            compra=compra, numero=1, fecha_vencimiento=date(2026, 11, 26),
            saldo_inicial=D("355.56"), interes=D("10.67"), amortizacion=D("84.99"),
            cuota=D("95.66"), saldo_final=D("270.57"),
        )
        self.assertEqual(compra.detalles.count(), 1)
        self.assertEqual(compra.cuotas.get().estado, Cuota.Estado.PENDIENTE)

    def test_cuotas_exigen_2_o_mas_y_pago_unico_no_lleva_cuotas(self):
        invalidas = [
            {"n_cuotas": 1},
            {"n_cuotas": None},
            {"modalidad_pago": Compra.Modalidad.PAGO_UNICO, "n_cuotas": 3},
        ]
        for extra in invalidas:
            with self.subTest(extra=extra), self.assertRaises(IntegrityError), transaction.atomic():
                self.compra(**extra)
        self.compra(modalidad_pago=Compra.Modalidad.PAGO_UNICO, n_cuotas=None)

    def test_importe_positivo_y_pago_despues_del_corte(self):
        for extra in ({"importe": D("0")}, {"fecha_pago": date(2026, 10, 20)}):
            with self.subTest(extra=extra), self.assertRaises(IntegrityError), transaction.atomic():
                self.compra(**extra)

    def test_numero_de_cuota_unico_por_compra(self):
        compra = self.compra()
        datos = dict(
            compra=compra, numero=1, fecha_vencimiento=date(2026, 11, 26),
            saldo_inicial=D("355.56"), interes=D("10.67"), amortizacion=D("84.99"),
            cuota=D("95.66"), saldo_final=D("270.57"),
        )
        Cuota.objects.create(**datos)
        with self.assertRaises(IntegrityError), transaction.atomic():
            Cuota.objects.create(**datos)

    def test_detalle_con_cantidad_no_positiva_se_rechaza(self):
        compra = self.compra()
        with self.assertRaises(IntegrityError), transaction.atomic():
            DetalleCompra.objects.create(
                compra=compra, producto=self.producto, cantidad=D("0"),
                precio_lista=D("4.50"), subtotal=D("0"),
            )


class EstadoCuentaYPagoTests(BaseCreditos):
    def pago(self, estado, **extra):
        datos = dict(
            estado_cuenta=estado, usuario=self.usuario, fecha_pago_efectiva=date(2026, 11, 30),
            dias_mora=4, deuda_vencida=D("95.66"), interes_moratorio=D("0.62"),
            interes_compensatorio_mora=D("0.38"),  # caso E: el compensatorio sigue en la mora
            a_mora=D("0.62"), a_interes=D("11.05"), a_capital=D("84.99"), monto_pagado=D("96.66"),
        )
        datos.update(extra)
        return Pago.objects.create(**datos)

    def test_un_estado_de_cuenta_por_cliente_y_fecha_de_corte(self):
        self.estado_cuenta()
        with self.assertRaises(IntegrityError), transaction.atomic():
            self.estado_cuenta()

    def test_el_pago_cabe_con_la_imputacion_del_ejemplo(self):
        pago = self.pago(self.estado_cuenta())
        self.assertEqual(pago.monto_pagado, pago.a_mora + pago.a_interes + pago.a_capital)

    def test_el_monto_pagado_debe_ser_igual_a_la_imputacion(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            self.pago(self.estado_cuenta(), monto_pagado=D("90.00"))

    def test_un_solo_pago_por_estado_de_cuenta(self):
        estado = self.estado_cuenta()
        self.pago(estado)
        with self.assertRaises(IntegrityError), transaction.atomic():
            self.pago(estado)
