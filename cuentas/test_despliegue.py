"""Pruebas de t13: lo que usa el despliegue en Render (build.sh)."""
import os
import shutil
import tempfile
from io import StringIO
from unittest import mock

from django.core.management import CommandError, call_command
from django.test import TestCase, override_settings

from cuentas.models import Tienda, Usuario

CLAVE = "Prueba2026x"


def ejecutar(comando, *args, **kwargs):
    salida = StringIO()
    call_command(comando, *args, stdout=salida, **kwargs)
    return salida.getvalue()


class CrearAdminInicial(TestCase):
    def entorno(self, **variables):
        return mock.patch.dict("os.environ", variables, clear=True)

    def test_crea_el_administrador_del_sistema(self):
        with self.entorno(DJANGO_SUPERUSER_USERNAME="admin", DJANGO_SUPERUSER_PASSWORD=CLAVE):
            ejecutar("crear_admin_inicial")
        admin = Usuario.objects.get(username="admin")
        self.assertEqual(admin.rol, Usuario.Rol.ADMIN_SISTEMA)
        self.assertTrue(admin.is_superuser)
        self.assertTrue(admin.check_password(CLAVE))

    def test_sin_variables_no_hace_nada(self):
        with self.entorno():
            self.assertIn("no se crea", ejecutar("crear_admin_inicial"))
        self.assertFalse(Usuario.objects.exists())

    def test_si_ya_existe_no_cambia_su_clave(self):
        Usuario.objects.create_superuser("admin", password="Original2026x")
        with self.entorno(DJANGO_SUPERUSER_USERNAME="admin", DJANGO_SUPERUSER_PASSWORD=CLAVE):
            self.assertIn("ya existe", ejecutar("crear_admin_inicial"))
        self.assertTrue(Usuario.objects.get(username="admin").check_password("Original2026x"))

    def test_rechaza_una_clave_debil(self):
        with self.entorno(DJANGO_SUPERUSER_USERNAME="admin", DJANGO_SUPERUSER_PASSWORD="corta"):
            with self.assertRaisesMessage(CommandError, "demasiado corta"):
                ejecutar("crear_admin_inicial")
        self.assertFalse(Usuario.objects.exists())


class CargarDemoEnCadaDespliegue(TestCase):
    def test_si_no_existen_no_falla_la_segunda_vez(self):
        ejecutar("cargar_demo", clave=CLAVE)
        self.assertIn("ya estaban cargados", ejecutar("cargar_demo", clave=CLAVE, si_no_existen=True))
        self.assertEqual(Tienda.objects.count(), 2)


class ImagenesEnProduccion(TestCase):
    def setUp(self):
        base = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, base)
        self.carpeta = f"{base}/media"
        os.mkdir(self.carpeta)
        with open(f"{self.carpeta}/foto.png", "wb") as archivo:
            archivo.write(b"\x89PNG\r\n\x1a\n")
        with open(f"{base}/secreto.txt", "w") as archivo:  # fuera de MEDIA_ROOT
            archivo.write("no se debe ver")

    def test_se_sirven_con_debug_false(self):
        with override_settings(DEBUG=False, MEDIA_ROOT=self.carpeta):
            respuesta = self.client.get("/media/foto.png")
            self.assertEqual(respuesta.status_code, 200)
            self.assertEqual(respuesta["Content-Type"], "image/png")
            self.assertEqual(self.client.get("/media/no-existe.png").status_code, 404)

    def test_no_se_sale_de_la_carpeta_de_imagenes(self):
        with override_settings(DEBUG=False, MEDIA_ROOT=self.carpeta):
            for ruta in ("/media/../secreto.txt", "/media/%2e%2e/secreto.txt"):
                respuesta = self.client.get(ruta)
                self.assertIn(respuesta.status_code, (400, 404), ruta)
                self.assertNotIn(b"no se debe ver", b"".join(getattr(respuesta, "streaming_content", [respuesta.content])))
