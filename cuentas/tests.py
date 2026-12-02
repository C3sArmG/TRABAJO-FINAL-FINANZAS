from datetime import timedelta

from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.core.exceptions import PermissionDenied
from django.test import RequestFactory, TestCase
from django.urls import reverse
from django.utils import timezone

from auditoria.models import Auditoria

from .models import Tienda, Usuario
from .permisos import de_la_tienda

CLAVE = "Clave1234"


def crear_tienda(**extra):
    datos = dict(ruc="20123456789", nombre_comercial="Bodega Prueba", direccion="Av. Lima 123")
    datos.update(extra)
    return Tienda.objects.create(**datos)


class BaseAcceso(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.tienda = crear_tienda()
        cls.otra_tienda = crear_tienda(ruc="20987654321", nombre_comercial="Panadería Prueba")
        cls.sistema = Usuario.objects.create_user("sistema", password=CLAVE, rol=Usuario.Rol.ADMIN_SISTEMA)
        cls.negocio = Usuario.objects.create_user(
            "negocio", password=CLAVE, rol=Usuario.Rol.ADMIN_NEGOCIO, tienda=cls.tienda
        )
        cls.cliente = Usuario.objects.create_user(
            "vecino", password=CLAVE, rol=Usuario.Rol.CLIENTE, tienda=cls.tienda
        )

    def ingresar(self, usuario, clave=CLAVE):
        return self.client.post(reverse("cuentas:login"), {"username": usuario, "password": clave})


class IngresoTests(BaseAcceso):
    def test_cada_rol_llega_a_su_panel(self):
        casos = {
            "sistema": "cuentas:panel_sistema",
            "negocio": "cuentas:panel_negocio",
            "vecino": "cuentas:panel_cliente",
        }
        for usuario, panel in casos.items():
            with self.subTest(usuario=usuario):
                self.client.logout()
                respuesta = self.ingresar(usuario)
                self.assertRedirects(respuesta, reverse("cuentas:inicio"), fetch_redirect_response=False)
                self.assertRedirects(self.client.get(reverse("cuentas:inicio")), reverse(panel))

    def test_el_ingreso_queda_en_auditoria(self):
        self.ingresar("negocio")
        registro = Auditoria.objects.get(operacion=Auditoria.Operacion.LOGIN)
        self.assertEqual(registro.usuario, self.negocio)
        self.assertEqual(registro.tabla, "usuario")
        self.assertNotIn("password", str(registro.datos_nuevos).lower())

    def test_clave_incorrecta_muestra_error_y_no_ingresa(self):
        respuesta = self.ingresar("negocio", "Otra12345")
        self.assertContains(respuesta, "Usuario o contraseña incorrectos.")
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_tres_fallos_bloquean_aunque_la_clave_sea_correcta(self):
        for _ in range(3):
            self.ingresar("negocio", "Otra12345")
        respuesta = self.ingresar("negocio", CLAVE)
        self.assertContains(respuesta, "Acceso bloqueado")
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_pasado_el_bloqueo_se_puede_ingresar_y_se_limpian_los_fallos(self):
        for _ in range(3):
            self.ingresar("negocio", "Otra12345")
        Usuario.objects.filter(pk=self.negocio.pk).update(
            bloqueado_hasta=timezone.now() - timedelta(minutes=1)
        )
        self.ingresar("negocio", CLAVE)
        self.assertIn("_auth_user_id", self.client.session)
        self.negocio.refresh_from_db()
        self.assertIsNone(self.negocio.bloqueado_hasta)
        self.assertEqual(self.negocio.intentos_fallidos, 0)

    def test_usuario_inactivo_no_ingresa(self):
        Usuario.objects.filter(pk=self.cliente.pk).update(is_active=False)
        self.ingresar("vecino")
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_tienda_dada_de_baja_no_ingresa(self):
        Tienda.objects.filter(pk=self.tienda.pk).update(estado=Tienda.Estado.BAJA)
        respuesta = self.ingresar("negocio")
        self.assertContains(respuesta, "dada de baja")
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_sesion_abierta_se_cierra_si_la_tienda_se_da_de_baja(self):
        self.client.force_login(self.negocio)
        Tienda.objects.filter(pk=self.tienda.pk).update(estado=Tienda.Estado.BAJA)
        respuesta = self.client.get(reverse("cuentas:panel_negocio"))
        self.assertRedirects(respuesta, reverse("cuentas:login"))
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_salir_cierra_la_sesion(self):
        self.client.force_login(self.negocio)
        self.client.post(reverse("cuentas:logout"))
        self.assertNotIn("_auth_user_id", self.client.session)


class PermisosPorRolTests(BaseAcceso):
    def test_sin_sesion_se_redirige_al_ingreso(self):
        for nombre in ("panel_sistema", "panel_negocio", "panel_cliente", "inicio"):
            with self.subTest(vista=nombre):
                url = reverse(f"cuentas:{nombre}")
                self.assertRedirects(
                    self.client.get(url), f"{reverse('cuentas:login')}?next={url}"
                )

    def test_cada_rol_solo_entra_a_su_panel(self):
        permitido = {
            self.sistema: "panel_sistema",
            self.negocio: "panel_negocio",
            self.cliente: "panel_cliente",
        }
        for usuario, propio in permitido.items():
            self.client.force_login(usuario)
            for panel in ("panel_sistema", "panel_negocio", "panel_cliente"):
                with self.subTest(usuario=usuario.username, panel=panel):
                    estado = self.client.get(reverse(f"cuentas:{panel}")).status_code
                    self.assertEqual(estado, 200 if panel == propio else 403)


class UsuarioModeloTests(TestCase):
    def test_usuario_de_negocio_exige_tienda(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            Usuario.objects.create_user("x", password=CLAVE, rol=Usuario.Rol.ADMIN_NEGOCIO)

    def test_admin_del_sistema_no_puede_tener_tienda(self):
        tienda = crear_tienda()
        with self.assertRaises(IntegrityError), transaction.atomic():
            Usuario.objects.create_user(
                "x", password=CLAVE, rol=Usuario.Rol.ADMIN_SISTEMA, tienda=tienda
            )

    def test_createsuperuser_crea_al_administrador_del_sistema(self):
        usuario = Usuario.objects.create_superuser("raiz", password=CLAVE)
        self.assertEqual(usuario.rol, Usuario.Rol.ADMIN_SISTEMA)
        self.assertIsNone(usuario.tienda)

    def test_usuario_unico(self):
        Usuario.objects.create_user("repetido", password=CLAVE, rol=Usuario.Rol.ADMIN_SISTEMA)
        with self.assertRaises(IntegrityError), transaction.atomic():
            Usuario.objects.create_user("repetido", password=CLAVE, rol=Usuario.Rol.ADMIN_SISTEMA)


class TiendaModeloTests(TestCase):
    def test_ruc_unico(self):
        crear_tienda()
        with self.assertRaises(IntegrityError), transaction.atomic():
            crear_tienda(nombre_comercial="Otra")

    def test_ruc_debe_tener_11_digitos(self):
        tienda = Tienda(ruc="123", nombre_comercial="X", direccion="Y")
        with self.assertRaises(ValidationError) as ctx:
            tienda.full_clean()
        self.assertIn("ruc", ctx.exception.message_dict)


class ContrasenaTests(TestCase):
    def test_rechaza_claves_invalidas(self):
        for clave in ("abc123", "abcdefgh", "12345678"):
            with self.subTest(clave=clave), self.assertRaises(ValidationError):
                validate_password(clave)

    def test_acepta_8_caracteres_con_letras_y_numeros(self):
        validate_password("abc12345")


class AislamientoPorTiendaTests(BaseAcceso):
    """`de_la_tienda` es lo que impide ver datos de otra tienda."""

    def peticion(self, usuario):
        request = RequestFactory().get("/")
        request.user = usuario
        request.tienda = usuario.tienda
        return request

    def test_solo_devuelve_los_usuarios_de_la_tienda_del_pedido(self):
        ajeno = Usuario.objects.create_user(
            "ajeno", password=CLAVE, rol=Usuario.Rol.CLIENTE, tienda=self.otra_tienda
        )
        visibles = de_la_tienda(Usuario.objects.all(), self.peticion(self.negocio))
        self.assertIn(self.cliente, visibles)
        self.assertNotIn(ajeno, visibles)

    def test_el_administrador_del_sistema_no_ve_datos_de_negocio(self):
        with self.assertRaises(PermissionDenied):
            de_la_tienda(Usuario.objects.all(), self.peticion(self.sistema))
