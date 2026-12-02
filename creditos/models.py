from django.conf import settings
from django.db import models
from django.db.models import F, Q


class EstadoCuenta(models.Model):
    """Listado que se genera en la fecha de corte: lo que el cliente debe pagar
    en la fecha de pago."""

    class Estado(models.TextChoices):
        POR_VENCER = "POR_VENCER", "Por vencer"
        EN_MORA = "EN_MORA", "En mora"
        PAGADO = "PAGADO", "Pagado"

    cliente = models.ForeignKey(
        "clientes.Cliente", on_delete=models.PROTECT, related_name="estados_cuenta"
    )
    fecha_corte = models.DateField()
    fecha_pago = models.DateField()
    total_capital = models.DecimalField(max_digits=10, decimal_places=2)
    total_interes = models.DecimalField(max_digits=10, decimal_places=2)
    total_a_pagar = models.DecimalField(max_digits=10, decimal_places=2)
    estado = models.CharField(
        max_length=10, choices=Estado.choices, default=Estado.POR_VENCER
    )
    fecha_generacion = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-fecha_corte", "cliente"]
        verbose_name = "estado de cuenta"
        verbose_name_plural = "estados de cuenta"
        constraints = [
            # Si el proceso diario se ejecuta dos veces, no se duplica el listado.
            models.UniqueConstraint(
                fields=["cliente", "fecha_corte"], name="estado_cuenta_unico_por_corte"
            ),
            models.CheckConstraint(
                name="estado_cuenta_pago_despues_del_corte",
                condition=Q(fecha_pago__gt=F("fecha_corte")),
            ),
        ]

    def __str__(self):
        return f"Estado de cuenta de {self.cliente} al {self.fecha_corte:%d/%m/%Y}"

    @property
    def estado_a_hoy(self):
        """El estado a la fecha de hoy: uno POR_VENCER cuya fecha de pago ya pasó está
        EN_MORA aunque el proceso diario aún no lo haya marcado (ver corte.estados_vencidos)."""
        from django.utils import timezone

        if self.estado == self.Estado.POR_VENCER and self.fecha_pago < timezone.localdate():
            return self.Estado.EN_MORA
        return self.estado

    @property
    def estado_a_hoy_display(self):
        return self.Estado(self.estado_a_hoy).label


class Compra(models.Model):
    """Fiado registrado. Guarda los valores calculados (TEM, días, capital
    capitalizado, cuota, TCEA) para poder reconstruir y auditar el cálculo."""

    class Modalidad(models.TextChoices):
        PAGO_UNICO = "PAGO_UNICO", "Pago único"
        CUOTAS = "CUOTAS", "En cuotas"

    class Estado(models.TextChoices):
        PENDIENTE = "PENDIENTE", "Pendiente"
        PAGADA = "PAGADA", "Pagada"

    cliente = models.ForeignKey(
        "clientes.Cliente", on_delete=models.PROTECT, related_name="compras"
    )
    condicion = models.ForeignKey(
        "clientes.CondicionCredito",
        on_delete=models.PROTECT,
        related_name="compras",
        help_text="Condición con la que se calculó esta compra.",
    )
    # Las compras en cuotas no se ligan aquí: cada cuota se liga al estado de
    # cuenta del mes en que vence (ver Cuota.estado_cuenta).
    estado_cuenta = models.ForeignKey(
        EstadoCuenta,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="compras",
        help_text="Solo las compras de pago único se incluyen directamente.",
    )
    fecha_hora_compra = models.DateTimeField(
        "fecha y hora de la compra",
        help_text="Momento de la compra. No puede ser futura.",
    )
    modalidad_pago = models.CharField(
        "modalidad de pago",
        max_length=10,
        choices=Modalidad.choices,
        default=Modalidad.PAGO_UNICO,
        help_text="Un solo pago en la próxima fecha de pago, o en cuotas mensuales fijas.",
    )
    n_cuotas = models.PositiveSmallIntegerField(
        "número de cuotas",
        null=True,
        blank=True,
        help_text="Desde 2 hasta el máximo del cliente.",
    )
    # En soles: el alcance mínimo (P1) solo admite créditos en soles.
    importe = models.DecimalField(max_digits=10, decimal_places=2)
    tem = models.DecimalField(max_digits=12, decimal_places=7)
    fecha_corte = models.DateField()
    fecha_pago = models.DateField()
    dias = models.PositiveSmallIntegerField(help_text="Días de la compra a la fecha de pago (30/360).")
    capital_capitalizado = models.DecimalField(max_digits=10, decimal_places=2)
    cuota_fija = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    interes_compensatorio = models.DecimalField(
        max_digits=10, decimal_places=2, null=True, blank=True
    )
    tcea = models.DecimalField(max_digits=12, decimal_places=7, null=True, blank=True)
    estado = models.CharField(
        max_length=10, choices=Estado.choices, default=Estado.PENDIENTE
    )

    class Meta:
        ordering = ["-fecha_hora_compra", "-id"]
        constraints = [
            models.CheckConstraint(name="compra_importe_positivo", condition=Q(importe__gt=0)),
            models.CheckConstraint(
                name="compra_cuotas_segun_modalidad",
                # `n_cuotas__isnull=False` es necesario: un CHECK con NULL no falla.
                condition=Q(modalidad_pago="PAGO_UNICO", n_cuotas__isnull=True)
                | Q(modalidad_pago="CUOTAS", n_cuotas__isnull=False, n_cuotas__gte=2),
            ),
            models.CheckConstraint(
                name="compra_pago_despues_del_corte",
                condition=Q(fecha_pago__gt=F("fecha_corte")),
            ),
        ]

    def __str__(self):
        return f"Compra {self.pk} de {self.cliente} por S/ {self.importe}"


class DetalleCompra(models.Model):
    compra = models.ForeignKey(Compra, on_delete=models.CASCADE, related_name="detalles")
    producto = models.ForeignKey(
        "catalogo.Producto", on_delete=models.PROTECT, related_name="detalles"
    )
    cantidad = models.DecimalField(
        max_digits=10,
        decimal_places=3,
        help_text="Acepta hasta 3 decimales. Ejemplo: 0.500 kg.",
    )
    precio_lista = models.DecimalField(
        max_digits=10, decimal_places=2, help_text="Precio de lista al momento de la compra."
    )
    subtotal = models.DecimalField(max_digits=10, decimal_places=2)

    class Meta:
        verbose_name = "detalle de compra"
        verbose_name_plural = "detalles de compra"
        constraints = [
            models.CheckConstraint(name="detalle_cantidad_positiva", condition=Q(cantidad__gt=0)),
            models.CheckConstraint(
                name="detalle_precio_positivo", condition=Q(precio_lista__gt=0)
            ),
            models.CheckConstraint(
                name="detalle_subtotal_no_negativo", condition=Q(subtotal__gte=0)
            ),
        ]

    def __str__(self):
        return f"{self.cantidad} x {self.producto}"


class Cuota(models.Model):
    """Fila del cronograma de una compra en cuotas (método francés vencido)."""

    class Estado(models.TextChoices):
        PENDIENTE = "PENDIENTE", "Pendiente"
        VENCIDA = "VENCIDA", "Vencida"
        PAGADA = "PAGADA", "Pagada"

    compra = models.ForeignKey(Compra, on_delete=models.CASCADE, related_name="cuotas")
    # Vacío hasta el corte del mes en que vence la cuota.
    estado_cuenta = models.ForeignKey(
        EstadoCuenta,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="cuotas",
    )
    numero = models.PositiveSmallIntegerField("n.º")
    fecha_vencimiento = models.DateField()
    saldo_inicial = models.DecimalField(max_digits=10, decimal_places=2)
    interes = models.DecimalField(max_digits=10, decimal_places=2)
    amortizacion = models.DecimalField(max_digits=10, decimal_places=2)
    cuota = models.DecimalField(max_digits=10, decimal_places=2)
    saldo_final = models.DecimalField(max_digits=10, decimal_places=2)
    estado = models.CharField(
        max_length=10, choices=Estado.choices, default=Estado.PENDIENTE
    )

    class Meta:
        ordering = ["compra", "numero"]
        constraints = [
            models.UniqueConstraint(fields=["compra", "numero"], name="cuota_numero_unico_por_compra"),
            models.CheckConstraint(name="cuota_numero_positivo", condition=Q(numero__gte=1)),
            models.CheckConstraint(name="cuota_monto_positivo", condition=Q(cuota__gt=0)),
        ]

    def __str__(self):
        return f"Cuota {self.numero} de la compra {self.compra_id}"

    @property
    def estado_a_hoy_display(self):
        """Pendiente con el vencimiento ya pasado se muestra como vencida, aunque el
        proceso diario aún no la haya marcado (mismo criterio que el bloqueo de t8)."""
        from django.utils import timezone

        if self.estado == self.Estado.PENDIENTE and self.fecha_vencimiento < timezone.localdate():
            return self.Estado.VENCIDA.label
        return self.get_estado_display()


class Pago(models.Model):
    """Pago total de un estado de cuenta. No hay pagos parciales."""

    class Medio(models.TextChoices):
        EFECTIVO = "EFECTIVO", "Efectivo"
        YAPE_PLIN = "YAPE_PLIN", "Yape / Plin"
        TRANSFERENCIA = "TRANSFERENCIA", "Transferencia"

    # Uno a uno: sin pagos parciales, cada estado de cuenta se paga una sola vez.
    estado_cuenta = models.OneToOneField(
        EstadoCuenta, on_delete=models.PROTECT, related_name="pago"
    )
    usuario = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="pagos_registrados",
        help_text="Quien registró el pago.",
    )
    fecha_pago_efectiva = models.DateField(
        "fecha de pago",
        help_text="Día en que el cliente paga. Si es después del vencimiento, se suma mora.",
    )
    dias_mora = models.PositiveSmallIntegerField(default=0)
    deuda_vencida = models.DecimalField(max_digits=10, decimal_places=2)
    interes_moratorio = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    interes_compensatorio_mora = models.DecimalField(
        "interés compensatorio por los días de mora",
        max_digits=10, decimal_places=2, default=0,
        help_text="El compensatorio sigue corriendo durante el atraso, junto con el moratorio.",
    )
    a_mora = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    a_interes = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    a_capital = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    monto_pagado = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        help_text="Debe ser el total exacto; no se aceptan pagos parciales.",
    )
    medio_pago = models.CharField(
        "medio de pago",
        max_length=13,
        choices=Medio.choices,
        default=Medio.EFECTIVO,
        help_text="Efectivo, Yape/Plin o transferencia.",
    )

    class Meta:
        ordering = ["-fecha_pago_efectiva", "-id"]
        constraints = [
            models.CheckConstraint(
                name="pago_monto_igual_a_la_imputacion",
                condition=Q(monto_pagado=F("a_mora") + F("a_interes") + F("a_capital")),
            ),
            models.CheckConstraint(
                name="pago_montos_no_negativos",
                condition=Q(a_mora__gte=0, a_interes__gte=0, a_capital__gte=0, monto_pagado__gt=0),
            ),
        ]

    def __str__(self):
        return f"Pago de {self.estado_cuenta}"
