from datetime import time
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.core.validators import RegexValidator
from django.db import models
from django.db.models import F, Q
from django.utils import timezone

PERIODOS_DIAS = [
    (1, "Diaria (1)"),
    (15, "Quincenal (15)"),
    (30, "Mensual (30)"),
    (60, "Bimestral (60)"),
    (90, "Trimestral (90)"),
    (120, "Cuatrimestral (120)"),
    (180, "Semestral (180)"),
    (360, "Anual (360)"),
]


class Cliente(models.Model):
    """Vecino al que la tienda le vende al fiado."""

    class Estado(models.TextChoices):
        ACTIVO = "ACTIVO", "Activo"
        BAJA = "BAJA", "Baja"

    tienda = models.ForeignKey(
        "cuentas.Tienda", on_delete=models.PROTECT, related_name="clientes"
    )
    usuario = models.OneToOneField(
        "cuentas.Usuario",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="cliente",
        help_text="Acceso del cliente para consultar su cuenta (opcional).",
    )
    dni = models.CharField(
        "DNI",
        max_length=8,
        validators=[RegexValidator(r"^\d{8}$", "El DNI debe tener 8 dígitos.")],
        help_text="8 dígitos.",
    )
    nombres = models.CharField(
        max_length=60, help_text="Como figuran en su DNI."
    )
    apellidos = models.CharField(
        max_length=60, help_text="Como figuran en su DNI."
    )
    direccion = models.CharField(
        "dirección",
        max_length=150,
        help_text="Domicilio del cliente en la zona.",
    )
    telefono = models.CharField(
        "teléfono",
        max_length=9,
        validators=[
            RegexValidator(r"^9\d{8}$", "El celular debe tener 9 dígitos y empezar con 9.")
        ],
        help_text="Celular de 9 dígitos que empieza con 9.",
    )
    estado = models.CharField(
        max_length=6,
        choices=Estado.choices,
        default=Estado.ACTIVO,
        help_text="No se puede dar de baja si tiene deuda.",
    )

    class Meta:
        ordering = ["apellidos", "nombres"]
        constraints = [
            models.UniqueConstraint(
                fields=["tienda", "dni"], name="cliente_dni_unico_por_tienda"
            ),
        ]

    def __str__(self):
        return f"{self.apellidos}, {self.nombres}"

    @property
    def nombre_completo(self):
        return f"{self.nombres} {self.apellidos}"


class CondicionCredito(models.Model):
    """Condiciones pactadas con un cliente. Se versionan: al cambiarlas se crea
    otra fila y se cierra la anterior (`vigente_hasta`), así las compras ya
    registradas no se alteran."""

    class Moneda(models.TextChoices):
        PEN = "PEN", "Soles (PEN)"
        USD = "USD", "Dólares (USD)"

    class TipoTasa(models.TextChoices):
        EFECTIVA = "EFECTIVA", "Efectiva"
        NOMINAL = "NOMINAL", "Nominal"

    cliente = models.ForeignKey(
        Cliente, on_delete=models.PROTECT, related_name="condiciones"
    )
    moneda = models.CharField(
        max_length=3,
        choices=Moneda.choices,
        default=Moneda.PEN,
        # El modelo admite USD, pero el alcance mínimo (P1) es solo soles: las
        # pantallas no ofrecen la moneda y las compras en USD se rechazan (t8).
        help_text="Soles (PEN). El sistema solo trabaja en soles.",
    )

    # Las tasas se guardan como fracción (3 % = 0.0300000). Los formularios (t7)
    # las piden en porcentaje y las dividen entre 100 antes de guardar.

    # Tasa compensatoria (por el uso del dinero)
    tipo_tasa_c = models.CharField(
        "tipo de tasa compensatoria",
        max_length=8,
        choices=TipoTasa.choices,
        default=TipoTasa.EFECTIVA,
        help_text="Efectiva ya incluye la capitalización; nominal necesita indicar "
        "cada cuánto capitaliza.",
    )
    periodo_c = models.PositiveSmallIntegerField(
        "periodo de la tasa compensatoria",
        choices=PERIODOS_DIAS,
        default=30,
        help_text="A cuánto tiempo corresponde la tasa. Ejemplo: mensual.",
    )
    valor_tasa_c = models.DecimalField(
        "valor de la tasa compensatoria",
        max_digits=10,
        decimal_places=7,
        default=Decimal("0.0300000"),
        help_text="En porcentaje. Ejemplo: 3 para 3 %.",
    )
    capitalizacion_c = models.PositiveSmallIntegerField(
        "capitalización compensatoria",
        choices=PERIODOS_DIAS,
        null=True,
        blank=True,
        help_text="Solo para tasa nominal: cada cuánto se suman los intereses al capital. "
        "Déjala vacía si la tasa es efectiva.",
    )

    # Tasa moratoria (por pagar tarde)
    tipo_tasa_m = models.CharField(
        "tipo de tasa moratoria",
        max_length=8,
        choices=TipoTasa.choices,
        default=TipoTasa.EFECTIVA,
        help_text="Efectiva ya incluye la capitalización; nominal necesita indicar "
        "cada cuánto capitaliza.",
    )
    periodo_m = models.PositiveSmallIntegerField(
        "periodo de la tasa moratoria",
        choices=PERIODOS_DIAS,
        default=30,
        help_text="A cuánto tiempo corresponde la tasa. Ejemplo: mensual.",
    )
    valor_tasa_m = models.DecimalField(
        "valor de la tasa moratoria",
        max_digits=10,
        decimal_places=7,
        default=Decimal("0.0500000"),
        help_text="Se cobra solo por los días de atraso. En porcentaje: 5 para 5 %.",
    )
    capitalizacion_m = models.PositiveSmallIntegerField(
        "capitalización moratoria",
        choices=PERIODOS_DIAS,
        null=True,
        blank=True,
        help_text="Solo para tasa nominal: cada cuánto se suman los intereses al capital. "
        "Déjala vacía si la tasa es efectiva.",
    )

    limite_credito = models.DecimalField(
        "límite de crédito",
        max_digits=10,
        decimal_places=2,
        default=Decimal("500.00"),
        help_text="Deuda máxima que puede tener el cliente.",
    )
    max_cuotas = models.PositiveSmallIntegerField(
        "máximo de cuotas",
        default=6,
        help_text="Entre 1 y 12. Con 1, el cliente solo puede comprar a pago único.",
    )
    dia_corte = models.PositiveSmallIntegerField(
        "día de corte",
        default=20,
        help_text="Día en que se cierran las compras del mes.",
    )
    hora_corte = models.TimeField(
        "hora de corte",
        default=time(23, 59),
        help_text="Las compras posteriores pasan al mes siguiente.",
    )
    dia_pago = models.PositiveSmallIntegerField(
        "día de pago",
        default=26,
        help_text="Día de cada mes en que debe pagar. Debe ser posterior al corte.",
    )
    vigente_desde = models.DateField("vigente desde", default=timezone.localdate)
    vigente_hasta = models.DateField("vigente hasta", null=True, blank=True)

    class Meta:
        ordering = ["cliente", "-vigente_desde", "-id"]
        verbose_name = "condición de crédito"
        verbose_name_plural = "condiciones de crédito"
        constraints = [
            models.CheckConstraint(
                name="condicion_tasa_compensatoria_positiva", condition=Q(valor_tasa_c__gt=0)
            ),
            models.CheckConstraint(
                name="condicion_tasa_moratoria_positiva", condition=Q(valor_tasa_m__gt=0)
            ),
            models.CheckConstraint(
                name="condicion_limite_positivo", condition=Q(limite_credito__gt=0)
            ),
            models.CheckConstraint(
                name="condicion_max_cuotas_entre_1_y_12",
                condition=Q(max_cuotas__gte=1, max_cuotas__lte=12),
            ),
            models.CheckConstraint(
                name="condicion_corte_antes_del_pago",
                condition=Q(dia_corte__gte=1, dia_corte__lt=F("dia_pago"), dia_pago__lte=30),
            ),
            models.CheckConstraint(
                name="condicion_capitalizacion_c_no_mayor_al_periodo",
                condition=Q(capitalizacion_c__isnull=True)
                | Q(capitalizacion_c__lte=F("periodo_c")),
            ),
            models.CheckConstraint(
                name="condicion_capitalizacion_m_no_mayor_al_periodo",
                condition=Q(capitalizacion_m__isnull=True)
                | Q(capitalizacion_m__lte=F("periodo_m")),
            ),
            models.CheckConstraint(
                name="condicion_nominal_c_exige_capitalizacion",
                condition=Q(tipo_tasa_c="EFECTIVA") | Q(capitalizacion_c__isnull=False),
            ),
            models.CheckConstraint(
                name="condicion_nominal_m_exige_capitalizacion",
                condition=Q(tipo_tasa_m="EFECTIVA") | Q(capitalizacion_m__isnull=False),
            ),
        ]

    def __str__(self):
        return f"Condiciones de {self.cliente} desde {self.vigente_desde:%d/%m/%Y}"

    def clean(self):
        errores = {}
        for sufijo in ("c", "m"):
            tipo = getattr(self, f"tipo_tasa_{sufijo}")
            cap = getattr(self, f"capitalizacion_{sufijo}")
            periodo = getattr(self, f"periodo_{sufijo}")
            if tipo == self.TipoTasa.NOMINAL and cap is None:
                errores[f"capitalizacion_{sufijo}"] = (
                    "La tasa nominal necesita indicar cada cuánto capitaliza."
                )
            elif cap is not None and periodo is not None and cap > periodo:
                errores[f"capitalizacion_{sufijo}"] = (
                    "La capitalización no puede ser mayor que el periodo de la tasa."
                )
        if self.dia_corte and self.dia_pago and self.dia_corte >= self.dia_pago:
            errores["dia_pago"] = "El día de pago debe ser posterior al día de corte."
        if errores:
            raise ValidationError(errores)

    @classmethod
    def vigente_de(cls, cliente, fecha=None):
        """Condición vigente de un cliente en una fecha (por defecto, hoy)."""
        fecha = fecha or timezone.localdate()
        return (
            cls.objects.filter(cliente=cliente, vigente_desde__lte=fecha)
            .filter(Q(vigente_hasta__isnull=True) | Q(vigente_hasta__gte=fecha))
            .order_by("-vigente_desde", "-id")
            .first()
        )
