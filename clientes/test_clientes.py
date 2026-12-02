"""Pruebas de t7: clientes y condiciones de crédito. Spec 04."""
from datetime import date, timedelta
from decimal import Decimal

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from auditoria.models import Auditoria
from creditos.models import Compra
from cuentas.models import Usuario
from cuentas.tests import CLAVE, crear_tienda

from .models import Cliente, CondicionCredito

D = Decimal
NUEVO = reverse("clientes:nuevo_cliente")


def datos(**extra):
    base = {
        "dni": "00000011", "nombres": "Ana", "apellidos": "Ficticia Prueba",
        "direccion": "Calle Falsa 123", "telefono": "900000001",
        "cond-tipo_tasa_c": "EFECTIVA", "cond-periodo_c": "30", "cond-valor_tasa_c": "3",
        "cond-capitalizacion_c": "", "cond-tipo_tasa_m": "EFECTIVA", "cond-periodo_m": "30",
        "cond-valor_tasa_m": "5", "cond-capitalizacion_m": "", "cond-limite_credito": "500.00",
        "cond-max_cuotas": "6", "cond-dia_corte": "20", "cond-hora_corte": "23:59",
        "cond-dia_pago": "26", "acceso-username": "", "acceso-password1": "", "acceso-password2": "",
    }
    base.update(extra)
    return base


def condiciones(**extra):
    """Cuerpo del formulario de condiciones (sin prefijo)."""
    return {k[5:]: v for k, v in datos(**extra).items() if k.startswith("cond-")}


class BaseClientes(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.tienda = crear_tienda()
        cls.otra = crear_tienda(ruc="20987654321", nombre_comercial="Panadería Prueba", giro="PANADERIA")
        cls.negocio = Usuario.objects.create_user("negocio", password=CLAVE, rol=Usuario.Rol.ADMIN_NEGOCIO, tienda=cls.tienda)
        Usuario.objects.create_user("panadero", password=CLAVE, rol=Usuario.Rol.ADMIN_NEGOCIO, tienda=cls.otra)
        cls.ajeno = Cliente.objects.create(
            tienda=cls.otra, dni="00000099", nombres="Beto", apellidos="Ajeno Ficticio",
            direccion="X", telefono="900000099",
        )

    def setUp(self):
        self.client.login(username="negocio", password=CLAVE)

    def alta(self, **extra):
        return self.client.post(NUEVO, datos(**extra))


class AltaDeClientes(BaseClientes):
    def test_alta_con_condiciones_en_porcentaje_y_auditoria(self):
        respuesta = self.alta()
        cliente = Cliente.objects.get(tienda=self.tienda)
        self.assertRedirects(respuesta, reverse("clientes:detalle_cliente", args=[cliente.pk]))
        condicion = cliente.condiciones.get()
        self.assertEqual((condicion.valor_tasa_c, condicion.valor_tasa_m), (D("0.0300000"), D("0.0500000")))
        self.assertEqual(condicion.moneda, "PEN")
        self.assertEqual(condicion.vigente_desde, timezone.localdate())
        self.assertIsNone(condicion.vigente_hasta)
        self.assertEqual(
            set(Auditoria.objects.filter(operacion=Auditoria.Operacion.INSERT).values_list("tabla", flat=True)),
            {"cliente", "condicion_credito"},
        )
        detalle = self.client.get(reverse("clientes:detalle_cliente", args=[cliente.pk]))
        self.assertContains(detalle, "3.00000 %")
        self.assertContains(detalle, "Soles (PEN)")

    def test_el_formulario_muestra_la_moneda_fija_y_las_tasas_en_porcentaje(self):
        pantalla = self.client.get(NUEVO)
        self.assertContains(pantalla, 'id="moneda-fija"')
        self.assertContains(pantalla, "El sistema solo trabaja en soles.")
        self.assertContains(pantalla, 'value="3"')  # 3 % por defecto, no 0.03
        self.assertNotContains(pantalla, 'name="cond-moneda"')

    def test_con_acceso_crea_el_usuario_cliente(self):
        self.alta(**{"acceso-username": "ana_vecina", "acceso-password1": "ClaveVecina1", "acceso-password2": "ClaveVecina1"})
        usuario = Usuario.objects.get(username="ana_vecina")
        self.assertEqual((usuario.rol, usuario.tienda), (Usuario.Rol.CLIENTE, self.tienda))
        self.assertEqual(Cliente.objects.get(tienda=self.tienda).usuario, usuario)

    def test_validaciones(self):
        casos = {
            "dni corto": {"dni": "123"},
            "teléfono sin 9": {"telefono": "800000001"},
            "nominal sin capitalización": {"cond-tipo_tasa_c": "NOMINAL"},
            "capitalización mayor al periodo": {"cond-tipo_tasa_c": "NOMINAL", "cond-capitalizacion_c": "360"},
            "pago antes del corte": {"cond-dia_pago": "15"},
            "13 cuotas": {"cond-max_cuotas": "13"},
            "tasa cero": {"cond-valor_tasa_c": "0"},
            "acceso sin clave": {"acceso-username": "ana_vecina"},
        }
        for nombre, cambio in casos.items():
            with self.subTest(nombre):
                self.assertEqual(self.alta(**cambio).status_code, 200)
                self.assertFalse(Cliente.objects.filter(tienda=self.tienda).exists())

    def test_nominal_con_capitalizacion_se_acepta(self):
        self.alta(**{"cond-tipo_tasa_c": "NOMINAL", "cond-periodo_c": "360", "cond-capitalizacion_c": "30", "cond-valor_tasa_c": "36"})
        condicion = CondicionCredito.objects.get(cliente__tienda=self.tienda)
        self.assertEqual((condicion.valor_tasa_c, condicion.capitalizacion_c), (D("0.3600000"), 30))

    def test_dni_unico_por_tienda(self):
        self.alta(dni=self.ajeno.dni)  # en otra tienda sí se puede
        self.assertEqual(Cliente.objects.filter(dni=self.ajeno.dni).count(), 2)
        self.assertContains(self.alta(dni=self.ajeno.dni), "Ya hay un cliente con ese DNI")


class EdicionYCondiciones(BaseClientes):
    def setUp(self):
        super().setUp()
        self.alta()
        self.cliente = Cliente.objects.get(tienda=self.tienda)
        self.vieja = self.cliente.condiciones.get()
        self.vieja.vigente_desde = date(2026, 1, 1)
        self.vieja.save()

    def test_editar_datos_audita(self):
        url = reverse("clientes:editar_cliente", args=[self.cliente.pk])
        self.client.post(url, {k: v for k, v in datos(telefono="911111111").items() if "-" not in k})
        registro = Auditoria.objects.get(tabla="cliente", operacion=Auditoria.Operacion.UPDATE)
        self.assertEqual((registro.datos_anteriores["telefono"], registro.datos_nuevos["telefono"]), ("900000001", "911111111"))

    def test_nuevas_condiciones_crean_version_y_cierran_la_anterior(self):
        compra = Compra.objects.create(
            cliente=self.cliente, condicion=self.vieja, fecha_hora_compra=timezone.now(),
            modalidad_pago="PAGO_UNICO", importe=D("10.00"), tem=D("0.03"),
            fecha_corte=date(2026, 9, 20), fecha_pago=date(2026, 9, 26), dias=10,
            capital_capitalizado=D("10.00"),
        )
        url = reverse("clientes:condiciones_cliente", args=[self.cliente.pk])
        self.assertContains(self.client.get(url), 'value="3"')
        self.client.post(url, condiciones(**{"cond-valor_tasa_c": "2.5", "cond-limite_credito": "800.00"}))
        hoy = timezone.localdate()
        self.vieja.refresh_from_db()
        self.assertEqual(self.vieja.vigente_hasta, hoy - timedelta(days=1))
        nueva = CondicionCredito.vigente_de(self.cliente, hoy)
        self.assertNotEqual(nueva.pk, self.vieja.pk)
        self.assertEqual((nueva.valor_tasa_c, nueva.limite_credito, nueva.vigente_desde), (D("0.0250000"), D("800.00"), hoy))
        compra.refresh_from_db()
        self.assertEqual(compra.condicion, self.vieja)  # las compras ya registradas no cambian
        operaciones = list(Auditoria.objects.filter(tabla="condicion_credito").order_by("pk").values_list("operacion", flat=True))
        self.assertEqual(operaciones, ["INSERT", "UPDATE", "INSERT"])

    def test_baja_bloqueada_con_deuda_y_permitida_sin_ella(self):
        compra = Compra.objects.create(
            cliente=self.cliente, condicion=self.vieja, fecha_hora_compra=timezone.now(),
            modalidad_pago="PAGO_UNICO", importe=D("10.00"), tem=D("0.03"),
            fecha_corte=date(2026, 9, 20), fecha_pago=date(2026, 9, 26), dias=10,
            capital_capitalizado=D("10.00"),
        )
        url = reverse("clientes:baja_cliente", args=[self.cliente.pk])
        respuesta = self.client.post(url, follow=True)
        self.assertContains(respuesta, "tiene deuda pendiente")
        self.cliente.refresh_from_db()
        self.assertEqual(self.cliente.estado, Cliente.Estado.ACTIVO)
        compra.estado = Compra.Estado.PAGADA
        compra.save()
        self.client.post(url)
        self.cliente.refresh_from_db()
        self.assertEqual(self.cliente.estado, Cliente.Estado.BAJA)
        self.assertTrue(Auditoria.objects.filter(tabla="cliente", operacion=Auditoria.Operacion.UPDATE).exists())
        self.client.post(reverse("clientes:reactivar_cliente", args=[self.cliente.pk]))
        self.cliente.refresh_from_db()
        self.assertEqual(self.cliente.estado, Cliente.Estado.ACTIVO)


class DosTiendasConviven(BaseClientes):
    def test_cada_tienda_ve_solo_sus_clientes(self):
        self.alta()
        self.assertNotContains(self.client.get(reverse("clientes:clientes")), "Ajeno Ficticio")
        for nombre in ("detalle_cliente", "editar_cliente", "condiciones_cliente"):
            self.assertEqual(self.client.get(reverse(f"clientes:{nombre}", args=[self.ajeno.pk])).status_code, 404)
        self.assertEqual(self.client.post(reverse("clientes:baja_cliente", args=[self.ajeno.pk])).status_code, 404)
        self.client.login(username="panadero", password=CLAVE)
        lista = self.client.get(reverse("clientes:clientes"))
        self.assertContains(lista, "Ajeno Ficticio")
        self.assertNotContains(lista, "Ana")

    def test_el_administrador_del_sistema_no_ve_clientes(self):
        Usuario.objects.create_user("sistema", password=CLAVE, rol=Usuario.Rol.ADMIN_SISTEMA)
        self.client.login(username="sistema", password=CLAVE)
        self.assertEqual(self.client.get(reverse("clientes:clientes")).status_code, 403)
