"""Pruebas de t15: comando `cargar_demo` (datos de prueba de la demostración)."""
from datetime import date, datetime
from decimal import Decimal
from io import StringIO
from unittest import mock
from zoneinfo import ZoneInfo

from django.core.management import CommandError, call_command
from django.test import TestCase

from catalogo.models import Producto
from clientes.models import Cliente, CondicionCredito
from creditos.models import Compra, EstadoCuenta, Pago
from cuentas.models import Tienda, Usuario

D = Decimal
# "Hoy" fijo: el 01/12/2026, después de todos los movimientos de la demostración.
AHORA = datetime(2026, 12, 1, 12, 0, tzinfo=ZoneInfo("America/Lima"))
CLAVE = "Prueba2026x"


class CargarDemo(TestCase):
    def setUp(self):
        reloj = mock.patch("django.utils.timezone.now", return_value=AHORA)
        reloj.start()
        self.addCleanup(reloj.stop)

    def cargar(self, *args, **kwargs):
        call_command("cargar_demo", *args, stdout=StringIO(), **kwargs)

    def test_carga_los_casos_de_la_spec_02(self):
        self.cargar(clave=CLAVE)
        self.assertEqual(Tienda.objects.count(), 2)
        self.assertEqual(Cliente.objects.filter(tienda__ruc="20600000001").count(), 5)
        self.assertEqual(Cliente.objects.filter(tienda__ruc="20600000002").count(), 4)  # juego 2
        self.assertEqual(Compra.objects.count(), 5)  # el juego 2 no trae compras
        carmen = Compra.objects.get(cliente__nombres="Carmen")  # caso A
        self.assertEqual((carmen.importe, carmen.cuotas.first().cuota), (D("480.00"), D("171.54")))
        pago = Pago.objects.get(estado_cuenta__cliente__nombres="Ana")  # caso E
        self.assertEqual((pago.a_mora, pago.a_interes, pago.a_capital), (D("0.62"), D("11.05"), D("84.99")))
        luis = EstadoCuenta.objects.get(cliente__nombres="Luis")  # caso D, sin pagar
        self.assertEqual((luis.estado, luis.total_a_pagar), (EstadoCuenta.Estado.EN_MORA, D("204.18")))
        self.assertEqual(
            EstadoCuenta.objects.get(cliente__nombres="Ana", fecha_corte=date(2026, 11, 20)).estado,
            EstadoCuenta.Estado.PAGADO,
        )

    def test_usuarios_con_la_clave_indicada(self):
        self.cargar(clave=CLAVE)
        for nombre, rol in [
            ("sistema", Usuario.Rol.ADMIN_SISTEMA),
            ("magaly", Usuario.Rol.ADMIN_NEGOCIO),
            ("lucho", Usuario.Rol.ADMIN_NEGOCIO),
            ("ana.torres", Usuario.Rol.CLIENTE),
        ]:
            usuario = Usuario.objects.get(username=nombre)
            self.assertEqual(usuario.rol, rol)
            self.assertTrue(usuario.check_password(CLAVE))
        self.assertEqual(Cliente.objects.get(usuario__username="ana.torres").dni, "70000001")

    def test_la_clave_tambien_puede_venir_del_entorno(self):
        with mock.patch.dict("os.environ", {"DEMO_CLAVE": CLAVE}):
            self.cargar()
        self.assertTrue(Usuario.objects.get(username="magaly").check_password(CLAVE))

    def test_exige_una_clave_valida(self):
        with mock.patch.dict("os.environ", {}, clear=True):
            with self.assertRaisesMessage(CommandError, "--clave"):
                self.cargar()
        with self.assertRaisesMessage(CommandError, "demasiado corta"):
            self.cargar(clave="corta")
        self.assertFalse(Tienda.objects.exists())

    def test_completa_el_juego_2_en_una_base_que_solo_tiene_la_bodega(self):
        """Así queda Render, donde los datos se cargaron antes de que existiera el juego 2."""
        self.cargar(clave=CLAVE)
        panaderia = Cliente.objects.filter(tienda__ruc="20600000002")
        CondicionCredito.objects.filter(cliente__in=panaderia).delete()
        panaderia.delete()
        Producto.objects.filter(tienda__ruc="20600000002").exclude(descripcion="Pan francés").delete()
        self.cargar(clave=CLAVE, si_no_existen=True)
        self.assertEqual(Cliente.objects.filter(tienda__ruc="20600000002").count(), 4)
        self.assertEqual(Cliente.objects.filter(tienda__ruc="20600000001").count(), 5)  # no se duplica
        self.assertEqual(Tienda.objects.count(), 2)

    def test_no_se_carga_dos_veces(self):
        self.cargar(clave=CLAVE)
        with self.assertRaisesMessage(CommandError, "ya están cargados"):
            self.cargar(clave=CLAVE)
        self.assertEqual(Tienda.objects.count(), 2)
