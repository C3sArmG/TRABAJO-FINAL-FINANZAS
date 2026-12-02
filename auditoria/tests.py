from django.test import TestCase

from cuentas.models import Usuario

from .models import Auditoria
from .servicios import registrar


class AuditoriaTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.usuario = Usuario.objects.create_user(
            "admin", password="Clave1234", rol=Usuario.Rol.ADMIN_SISTEMA
        )

    def test_registra_antes_y_despues(self):
        registro = registrar(
            self.usuario, "producto", Auditoria.Operacion.UPDATE, 7,
            antes={"precio": "1.00"}, despues={"precio": "2.00"},
        )
        registro.refresh_from_db()
        self.assertEqual(registro.datos_anteriores, {"precio": "1.00"})
        self.assertEqual(registro.datos_nuevos, {"precio": "2.00"})

    def test_nunca_guarda_contrasenas(self):
        registro = registrar(
            self.usuario, "usuario", Auditoria.Operacion.INSERT, 1,
            despues={"usuario": "ana", "password": "secreta", "datos": {"Contraseña": "x"}},
        )
        self.assertEqual(registro.datos_nuevos, {"usuario": "ana", "datos": {}})

    def test_los_registros_no_se_modifican(self):
        registro = registrar(self.usuario, "producto", Auditoria.Operacion.INSERT, 1)
        registro.tabla = "otra"
        with self.assertRaises(ValueError):
            registro.save()
