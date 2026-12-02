"""python manage.py cargar_demo --clave CLAVE (t15, t14).

Carga datos de prueba ficticios para la demostración:

- Juego 1, Bodega Magaly: cinco clientes con la condición por defecto (TEM 3 %) y
  sus compras (casos A a E de la spec 02), con los cortes y pagos de setiembre a
  noviembre de 2026.
- Juego 2, Panadería Don Lucho: productos y cuatro clientes con tasa nominal
  (TNA 24 % capitalizable diariamente, mora TEA 60 %, corte 15 a las 20:00, pago 25,
  límite S/ 300, hasta 3 cuotas). Sin compras: se registran desde las pantallas
  (docs/pruebas/resultados.md).

Todos los usuarios de prueba usan la clave que se pasa con --clave (o la variable
de entorno DEMO_CLAVE). Solo se puede cargar una vez en cada base de datos.
"""
import os
from datetime import date, datetime, time
from decimal import Decimal as D
from zoneinfo import ZoneInfo

from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from catalogo.models import Producto
from clientes.models import Cliente, CondicionCredito
from creditos.corte import proceso_diario, registrar_pago
from creditos.models import EstadoCuenta
from creditos.servicios import huella, registrar_compra, simular_compra
from cuentas.models import Tienda, Usuario

LIMA = ZoneInfo("America/Lima")
RUC_BODEGA = "20600000001"
RUC_PANADERIA = "20600000002"

# Juego de datos 2 (t14, spec 08): otra tienda, de otro giro, con tasa nominal y
# condiciones distintas. Sus compras se registran desde las pantallas al probar.
PRODUCTOS_PANADERIA = [
    ("Torta de chocolate", "", "UND", "42.00", "45.00", "AMBAS"),
    ("Keke de naranja", "", "UND", "14.00", "15.00", "AMBAS"),
    ("Pan de yema", "", "UND", "0.50", "0.50", "AMBAS"),
    ("Bocaditos (ciento)", "", "UND", "55.00", "60.00", "CUOTAS"),
]

CLIENTES_PANADERIA = [
    ("71000001", "Pedro", "Quispe Ficticio", "900200001"),
    ("71000002", "Elena", "Vargas Ficticia", "900200002"),
    ("71000003", "Miguel", "Soto Ficticio", "900200003"),
    ("71000004", "Julia", "Mendoza Ficticia", "900200004"),
]

CONDICION_PANADERIA = {
    # Compensatoria: TNA 24 % con capitalización diaria.
    "tipo_tasa_c": "NOMINAL", "periodo_c": 360, "valor_tasa_c": D("0.2400000"), "capitalizacion_c": 1,
    # Moratoria: TEA 60 %.
    "tipo_tasa_m": "EFECTIVA", "periodo_m": 360, "valor_tasa_m": D("0.6000000"),
    "limite_credito": D("300.00"), "max_cuotas": 3,
    "dia_corte": 15, "hora_corte": time(20, 0), "dia_pago": 25,
}

PRODUCTOS_BODEGA = [
    # descripción, marca, unidad, precio contado, precio lista, modalidad
    ("Arroz extra 5 kg", "Costeño", "PAQ", "23.50", "25.00", "AMBAS"),
    ("Aceite vegetal 1 L", "Primor", "UND", "9.50", "10.00", "AMBAS"),
    ("Leche evaporada 400 g", "Gloria", "UND", "4.00", "4.20", "AMBAS"),
    ("Azúcar rubia 1 kg", "Cartavio", "UND", "4.30", "4.50", "AMBAS"),
    ("Fideos spaghetti 1 kg", "Don Vittorio", "PAQ", "5.80", "6.00", "PAGO_UNICO"),
    ("Detergente 2 kg", "Bolívar", "PAQ", "18.00", "20.00", "CUOTAS"),
]

CLIENTES_BODEGA = [
    # DNI, nombres, apellidos, teléfono
    ("70000001", "Ana", "Torres Ficticia", "900100001"),
    ("70000002", "Luis", "Ramos Ficticio", "900100002"),
    ("70000003", "Carmen", "Díaz Ficticia", "900100003"),
    ("70000004", "Jorge", "Huamán Ficticio", "900100004"),
    ("70000005", "Rosa", "Flores Ficticia", "900100005"),
]


class Command(BaseCommand):
    help = "Carga datos de prueba ficticios (juego 1: Bodega Magaly; juego 2: Panadería Don Lucho)."

    def add_arguments(self, parser):
        parser.add_argument(
            "--clave",
            help="Clave de todos los usuarios de prueba. Por defecto, la variable DEMO_CLAVE.",
        )
        parser.add_argument(
            "--si-no-existen",
            action="store_true",
            help="Si los datos ya están cargados, no hace nada en lugar de dar error "
            "(para build.sh, que corre en cada despliegue).",
        )

    def handle(self, *args, **opciones):
        clave = opciones["clave"] or os.environ.get("DEMO_CLAVE")
        if not clave:
            raise CommandError("Indica la clave de los usuarios de prueba con --clave o DEMO_CLAVE.")
        try:
            validate_password(clave)
        except ValidationError as error:
            raise CommandError(" ".join(error.messages)) from None
        bodega_cargada = Tienda.objects.filter(ruc=RUC_BODEGA).exists()
        juego2_cargado = Cliente.objects.filter(tienda__ruc=RUC_PANADERIA).exists()
        if bodega_cargada and juego2_cargado:
            if opciones["si_no_existen"]:
                self.stdout.write("Los datos de prueba ya estaban cargados: no se cambia nada.")
                return
            raise CommandError("Los datos de prueba ya están cargados en esta base de datos.")

        # El juego 2 se agregó después (t14): en una base con la bodega ya cargada solo
        # se completa la panadería.
        with transaction.atomic():
            if not bodega_cargada:
                self._cargar(clave)
            self._cargar_juego2()

        self.stdout.write(self.style.SUCCESS(
            "Datos de prueba cargados. Usuarios: sistema (administrador del sistema), "
            "magaly y lucho (negocios), ana.torres (cliente)."
        ))

    def _cargar(self, clave):
        if not Usuario.objects.filter(username="sistema").exists():
            Usuario.objects.create_user("sistema", password=clave, rol=Usuario.Rol.ADMIN_SISTEMA)

        bodega = Tienda.objects.create(
            ruc=RUC_BODEGA, nombre_comercial="Bodega Magaly", giro="BODEGA",
            direccion="Jr. Los Pinos 145, San Juan de Lurigancho",
        )
        panaderia = Tienda.objects.create(
            ruc=RUC_PANADERIA, nombre_comercial="Panadería Don Lucho", giro="PANADERIA",
            direccion="Av. Próceres 820, San Juan de Lurigancho",
        )
        magaly = Usuario.objects.create_user(
            "magaly", password=clave, rol=Usuario.Rol.ADMIN_NEGOCIO, tienda=bodega
        )
        Usuario.objects.create_user("lucho", password=clave, rol=Usuario.Rol.ADMIN_NEGOCIO, tienda=panaderia)

        productos = {
            desc: Producto.objects.create(
                tienda=bodega, descripcion=desc, marca=marca, unidad_medida=unidad,
                precio_contado=D(contado), precio_lista=D(lista), modalidad_venta=modalidad,
            )
            for desc, marca, unidad, contado, lista, modalidad in PRODUCTOS_BODEGA
        }
        Producto.objects.create(
            tienda=panaderia, descripcion="Pan francés", unidad_medida="UND",
            precio_contado=D("0.20"), precio_lista=D("0.20"),
        )

        usuario_ana = Usuario.objects.create_user(
            "ana.torres", password=clave, rol=Usuario.Rol.CLIENTE, tienda=bodega
        )
        clientes = {}
        for dni, nombres, apellidos, telefono in CLIENTES_BODEGA:
            cliente = Cliente.objects.create(
                tienda=bodega, dni=dni, nombres=nombres, apellidos=apellidos,
                direccion="Jr. Los Pinos, San Juan de Lurigancho", telefono=telefono,
                usuario=usuario_ana if dni == "70000001" else None,
            )
            # Condición por defecto de la spec 01: TEM 3 %, mora 5 %, corte 20, pago 26.
            CondicionCredito.objects.create(
                cliente=cliente, limite_credito=D("500.00"), vigente_desde=date(2026, 8, 1)
            )
            clientes[nombres] = cliente

        def compra(nombre, items, modalidad, cuotas, momento):
            datos = (clientes[nombre], [(productos[d], D(q)) for d, q in items], modalidad, cuotas, momento)
            return registrar_compra(*datos, usuario=magaly, huella_revisada=huella(simular_compra(*datos)))

        def lima(anio, mes, dia, hora, minuto):
            return datetime(anio, mes, dia, hora, minuto, tzinfo=LIMA)

        # Casos de la spec 02.
        compra("Carmen", [("Arroz extra 5 kg", "16"), ("Aceite vegetal 1 L", "8")],
               "CUOTAS", 3, lima(2026, 9, 15, 10, 0))  # caso A: S/ 480, 3 cuotas
        compra("Luis", [("Arroz extra 5 kg", "8")],
               "PAGO_UNICO", None, lima(2026, 10, 5, 18, 30))  # caso D: S/ 200, pago único
        compra("Ana", [("Arroz extra 5 kg", "10"), ("Aceite vegetal 1 L", "10")],
               "CUOTAS", 4, lima(2026, 10, 10, 11, 15))  # caso B: S/ 350 antes del corte
        compra("Jorge", [("Detergente 2 kg", "10"), ("Aceite vegetal 1 L", "15")],
               "CUOTAS", 4, lima(2026, 10, 22, 9, 40))  # caso C: S/ 350 después del corte

        for dia in (date(2026, 9, 20), date(2026, 10, 20)):
            proceso_diario(dia)
        estado = EstadoCuenta.objects.get(cliente=clientes["Carmen"], fecha_corte=date(2026, 10, 20))
        registrar_pago(estado, date(2026, 10, 26), estado.total_a_pagar, "YAPE_PLIN", magaly)  # a tiempo

        for dia in (date(2026, 10, 27), date(2026, 11, 20), date(2026, 11, 27)):
            proceso_diario(dia)  # Luis queda en mora con su pago único
        estado = EstadoCuenta.objects.get(cliente=clientes["Ana"], fecha_corte=date(2026, 11, 20))
        registrar_pago(estado, date(2026, 11, 30), D("96.66"), "EFECTIVO", magaly)  # caso E: 4 días tarde

        compra("Rosa", [("Leche evaporada 400 g", "12"), ("Azúcar rubia 1 kg", "6"),
                        ("Fideos spaghetti 1 kg", "5")], "PAGO_UNICO", None, lima(2026, 11, 28, 17, 5))

    def _cargar_juego2(self):
        """Panadería Don Lucho: productos, clientes y su condición nominal, sin compras."""
        panaderia = Tienda.objects.get(ruc=RUC_PANADERIA)
        for desc, marca, unidad, contado, lista, modalidad in PRODUCTOS_PANADERIA:
            Producto.objects.create(
                tienda=panaderia, descripcion=desc, marca=marca, unidad_medida=unidad,
                precio_contado=D(contado), precio_lista=D(lista), modalidad_venta=modalidad,
            )
        for dni, nombres, apellidos, telefono in CLIENTES_PANADERIA:
            cliente = Cliente.objects.create(
                tienda=panaderia, dni=dni, nombres=nombres, apellidos=apellidos,
                direccion="Av. Próceres, San Juan de Lurigancho", telefono=telefono,
            )
            CondicionCredito.objects.create(
                cliente=cliente, vigente_desde=date(2026, 8, 1), **CONDICION_PANADERIA
            )
