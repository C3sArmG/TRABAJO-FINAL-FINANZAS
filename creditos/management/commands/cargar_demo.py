"""python manage.py cargar_demo --clave CLAVE (t15).

Carga datos de prueba ficticios para la demostración: dos tiendas, sus usuarios,
productos, cinco clientes de Bodega Magaly y sus compras (casos A a E de la
spec 02), con los cortes y pagos de setiembre a noviembre de 2026.

Todos los usuarios de prueba usan la clave que se pasa con --clave (o la variable
de entorno DEMO_CLAVE). Solo se puede cargar una vez en cada base de datos.
"""
import os
from datetime import date, datetime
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
    help = "Carga datos de prueba ficticios (Bodega Magaly y Panadería Don Lucho)."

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
        if Tienda.objects.filter(ruc=RUC_BODEGA).exists():
            if opciones["si_no_existen"]:
                self.stdout.write("Los datos de prueba ya estaban cargados: no se cambia nada.")
                return
            raise CommandError("Los datos de prueba ya están cargados en esta base de datos.")

        with transaction.atomic():
            self._cargar(clave)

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
            ruc="20600000002", nombre_comercial="Panadería Don Lucho", giro="PANADERIA",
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
