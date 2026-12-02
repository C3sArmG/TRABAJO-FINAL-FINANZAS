"""Pruebas de t7: tiendas (solo el administrador del sistema). Spec 04."""
from django.test import TestCase
from django.urls import reverse

from auditoria.models import Auditoria

from .models import Tienda, Usuario
from .tests import CLAVE, crear_tienda

NUEVA = reverse("cuentas:nueva_tienda")


def datos_tienda(**extra):
    datos = {
        "ruc": "20111111111", "nombre_comercial": "Panadería Ficticia", "giro": "PANADERIA",
        "direccion": "Jr. Ficticio 456", "admin-username": "dueno_pan",
        "admin-password1": "ClaveSegura1", "admin-password2": "ClaveSegura1",
    }
    datos.update(extra)
    return datos


class TiendasTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.sistema = Usuario.objects.create_user("sistema", password=CLAVE, rol=Usuario.Rol.ADMIN_SISTEMA)
        cls.tienda = crear_tienda()
        cls.negocio = Usuario.objects.create_user(
            "negocio", password=CLAVE, rol=Usuario.Rol.ADMIN_NEGOCIO, tienda=cls.tienda
        )

    def setUp(self):
        self.client.login(username="sistema", password=CLAVE)

    def test_lista_y_enlace_desde_el_panel(self):
        self.assertContains(self.client.get(reverse("cuentas:panel_sistema")), reverse("cuentas:tiendas"))
        respuesta = self.client.get(reverse("cuentas:tiendas"))
        self.assertContains(respuesta, "Bodega Prueba")
        self.assertContains(respuesta, "negocio")  # su administrador

    def test_solo_el_administrador_del_sistema(self):
        self.client.login(username="negocio", password=CLAVE)
        for url in (reverse("cuentas:tiendas"), NUEVA, reverse("cuentas:editar_tienda", args=[self.tienda.pk])):
            self.assertEqual(self.client.get(url).status_code, 403)

    def test_alta_crea_la_tienda_y_su_administrador_con_auditoria(self):
        respuesta = self.client.post(NUEVA, datos_tienda())
        self.assertRedirects(respuesta, reverse("cuentas:tiendas"))
        tienda = Tienda.objects.get(ruc="20111111111")
        admin = Usuario.objects.get(username="dueno_pan")
        self.assertEqual((admin.rol, admin.tienda), (Usuario.Rol.ADMIN_NEGOCIO, tienda))
        self.assertTrue(admin.check_password("ClaveSegura1"))
        alta = Auditoria.objects.get(tabla="tienda", operacion=Auditoria.Operacion.INSERT)
        self.assertEqual(alta.datos_nuevos["ruc"], "20111111111")
        self.assertEqual(alta.usuario, self.sistema)
        usuario = Auditoria.objects.get(tabla="usuario", operacion=Auditoria.Operacion.INSERT)
        self.assertNotIn("ClaveSegura1", str(usuario.datos_nuevos))
        self.client.logout()
        self.assertTrue(self.client.login(username="dueno_pan", password="ClaveSegura1"))

    def test_alta_con_errores_no_crea_nada(self):
        casos = {
            "ruc corto": {"ruc": "2011"},
            "ruc repetido": {"ruc": self.tienda.ruc},
            "usuario repetido": {"admin-username": "negocio"},
            "claves distintas": {"admin-password2": "OtraClave1"},
            "clave sin números": {"admin-password1": "solamente", "admin-password2": "solamente"},
        }
        for nombre, cambio in casos.items():
            with self.subTest(nombre):
                respuesta = self.client.post(NUEVA, datos_tienda(**cambio))
                self.assertEqual(respuesta.status_code, 200)
                self.assertFalse(Tienda.objects.filter(nombre_comercial="Panadería Ficticia").exists())
                self.assertFalse(Usuario.objects.filter(username="dueno_pan").exists())
        self.assertFalse(Auditoria.objects.filter(tabla="tienda").exists())

    def test_edicion_audita_antes_y_despues(self):
        url = reverse("cuentas:editar_tienda", args=[self.tienda.pk])
        respuesta = self.client.post(url, {
            "ruc": self.tienda.ruc, "nombre_comercial": "Bodega Renombrada", "giro": "BODEGA",
            "direccion": "Av. Lima 123",
        })
        self.assertRedirects(respuesta, reverse("cuentas:tiendas"))
        registro = Auditoria.objects.get(tabla="tienda", operacion=Auditoria.Operacion.UPDATE)
        self.assertEqual(registro.datos_anteriores["nombre_comercial"], "Bodega Prueba")
        self.assertEqual(registro.datos_nuevos["nombre_comercial"], "Bodega Renombrada")

    def test_baja_logica_impide_el_ingreso_y_se_puede_reactivar(self):
        self.assertEqual(self.client.get(reverse("cuentas:baja_tienda", args=[self.tienda.pk])).status_code, 405)
        self.client.post(reverse("cuentas:baja_tienda", args=[self.tienda.pk]))
        self.tienda.refresh_from_db()
        self.assertEqual(self.tienda.estado, Tienda.Estado.BAJA)
        registro = Auditoria.objects.get(tabla="tienda", operacion=Auditoria.Operacion.UPDATE)
        self.assertEqual((registro.datos_anteriores["estado"], registro.datos_nuevos["estado"]), ("ACTIVA", "BAJA"))
        otro = self.client_class()
        respuesta = otro.post(reverse("cuentas:login"), {"username": "negocio", "password": CLAVE})
        self.assertContains(respuesta, "dada de baja")
        self.client.post(reverse("cuentas:reactivar_tienda", args=[self.tienda.pk]))
        self.tienda.refresh_from_db()
        self.assertEqual(self.tienda.estado, Tienda.Estado.ACTIVA)
        self.assertTrue(Tienda.objects.filter(pk=self.tienda.pk).exists())  # nunca se borra
