"""Pruebas de t7: productos de la tienda. Spec 04."""
import io
import shutil
import tempfile
from decimal import Decimal

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from PIL import Image

from auditoria.models import Auditoria
from cuentas.models import Usuario
from cuentas.tests import CLAVE, crear_tienda

from .models import Producto

D = Decimal
NUEVO = reverse("catalogo:nuevo_producto")
MEDIA = tempfile.mkdtemp()


def imagen(formato="PNG", nombre="foto.png", relleno=0):
    buffer = io.BytesIO()
    Image.new("RGB", (10, 10), "red").save(buffer, formato)
    return SimpleUploadedFile(nombre, buffer.getvalue() + b"\0" * relleno)


def datos(**extra):
    base = {
        "codigo_producto": "", "descripcion": "Arroz extra 1 kg", "marca": "", "proveedor": "",
        "unidad_medida": "UND", "precio_contado": "4.00", "precio_lista": "4.50",
        "modalidad_venta": "AMBAS",
    }
    base.update(extra)
    return base


@override_settings(MEDIA_ROOT=MEDIA)
class ProductosTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.tienda = crear_tienda()
        cls.otra = crear_tienda(ruc="20987654321", nombre_comercial="Panadería Prueba", giro="PANADERIA")
        cls.negocio = Usuario.objects.create_user("negocio", password=CLAVE, rol=Usuario.Rol.ADMIN_NEGOCIO, tienda=cls.tienda)
        Usuario.objects.create_user("panadero", password=CLAVE, rol=Usuario.Rol.ADMIN_NEGOCIO, tienda=cls.otra)
        Usuario.objects.create_user("vecino", password=CLAVE, rol=Usuario.Rol.CLIENTE, tienda=cls.tienda)
        cls.ajeno = Producto.objects.create(tienda=cls.otra, descripcion="Pan francés", precio_contado=D("0.20"), precio_lista=D("0.20"))

    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(MEDIA, ignore_errors=True)

    def setUp(self):
        self.client.login(username="negocio", password=CLAVE)

    def test_alta_con_codigo_automatico_y_auditoria(self):
        self.assertRedirects(self.client.post(NUEVO, datos()), reverse("catalogo:productos"))
        producto = Producto.objects.get(tienda=self.tienda)
        self.assertEqual(producto.codigo_producto, "P00001")
        registro = Auditoria.objects.get(tabla="producto", operacion=Auditoria.Operacion.INSERT)
        self.assertEqual(registro.datos_nuevos["descripcion"], "Arroz extra 1 kg")
        self.assertEqual(registro.datos_nuevos["tienda"], str(self.tienda.pk))

    def test_precio_de_lista_vacio_es_el_de_contado(self):
        self.client.post(NUEVO, datos(precio_lista=""))
        self.assertEqual(Producto.objects.get(tienda=self.tienda).precio_lista, D("4.00"))

    def test_validaciones_de_precio_y_codigo(self):
        Producto.objects.create(tienda=self.tienda, codigo_producto="ARR", descripcion="X", precio_contado=D("1"), precio_lista=D("1"))
        casos = {
            "lista menor": ({"precio_lista": "3.00"}, "no puede ser menor que el de contado"),
            "contado cero": ({"precio_contado": "0"}, "debe ser mayor que 0"),
            "código repetido": ({"codigo_producto": "ARR"}, "Ya hay un producto con ese código"),
        }
        for nombre, (cambio, mensaje) in casos.items():
            with self.subTest(nombre):
                self.assertContains(self.client.post(NUEVO, datos(**cambio)), mensaje)
        self.assertEqual(Producto.objects.filter(tienda=self.tienda).count(), 1)

    def test_codigo_de_otra_tienda_no_choca(self):
        self.client.post(NUEVO, datos(codigo_producto=self.ajeno.codigo_producto))
        self.assertTrue(Producto.objects.filter(tienda=self.tienda, codigo_producto=self.ajeno.codigo_producto).exists())

    def test_imagen_jpg_o_png_de_hasta_2_mb(self):
        self.client.post(NUEVO, datos(imagen=imagen()))
        self.assertTrue(Producto.objects.get(tienda=self.tienda).imagen.name.startswith("productos/"))
        gif = self.client.post(NUEVO, datos(descripcion="B", imagen=imagen("GIF", "a.gif")))
        self.assertContains(gif, "JPG o PNG")
        grande = self.client.post(NUEVO, datos(descripcion="C", imagen=imagen(relleno=2 * 1024 * 1024)))
        self.assertContains(grande, "más de 2 MB")
        self.assertEqual(Producto.objects.filter(tienda=self.tienda).count(), 1)

    def test_edicion_y_baja_con_auditoria(self):
        self.client.post(NUEVO, datos())
        producto = Producto.objects.get(tienda=self.tienda)
        self.client.post(reverse("catalogo:editar_producto", args=[producto.pk]), datos(codigo_producto=producto.codigo_producto, precio_lista="5.00"))
        cambio = Auditoria.objects.get(tabla="producto", operacion=Auditoria.Operacion.UPDATE)
        self.assertEqual((cambio.datos_anteriores["precio_lista"], cambio.datos_nuevos["precio_lista"]), ("4.50", "5.00"))
        self.client.post(reverse("catalogo:baja_producto", args=[producto.pk]))
        producto.refresh_from_db()
        self.assertEqual(producto.estado, Producto.Estado.BAJA)
        self.assertEqual(Auditoria.objects.filter(tabla="producto", operacion=Auditoria.Operacion.UPDATE).count(), 2)
        self.client.post(reverse("catalogo:reactivar_producto", args=[producto.pk]))
        producto.refresh_from_db()
        self.assertEqual(producto.estado, Producto.Estado.ACTIVO)

    def test_cada_tienda_solo_ve_y_toca_sus_productos(self):
        lista = self.client.get(reverse("catalogo:productos"))
        self.assertNotContains(lista, "Pan francés")
        for nombre in ("editar_producto", "baja_producto"):
            url = reverse(f"catalogo:{nombre}", args=[self.ajeno.pk])
            respuesta = self.client.post(url, datos()) if nombre == "editar_producto" else self.client.post(url)
            self.assertEqual(respuesta.status_code, 404)
        self.ajeno.refresh_from_db()
        self.assertEqual((self.ajeno.descripcion, self.ajeno.estado), ("Pan francés", "ACTIVO"))
        self.client.login(username="panadero", password=CLAVE)
        self.assertContains(self.client.get(reverse("catalogo:productos")), "Pan francés")

    def test_el_cliente_no_entra(self):
        self.client.login(username="vecino", password=CLAVE)
        self.assertEqual(self.client.get(reverse("catalogo:productos")).status_code, 403)
