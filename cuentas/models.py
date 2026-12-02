import math
from datetime import timedelta

from django.contrib.auth.models import AbstractUser, UserManager
from django.contrib.auth.validators import UnicodeUsernameValidator
from django.db import models
from django.db.models import F, Q
from django.utils import timezone

from .validators import validar_ruc


class Tienda(models.Model):
    """Negocio afiliado a la plataforma (bodega, panadería, etc.)."""

    class Giro(models.TextChoices):
        BODEGA = "BODEGA", "Bodega"
        PANADERIA = "PANADERIA", "Panadería"
        CARNICERIA = "CARNICERIA", "Carnicería"
        POLLERIA = "POLLERIA", "Pollería"
        FRUTERIA = "FRUTERIA", "Frutería"
        PESCADERIA = "PESCADERIA", "Pescadería"
        BAZAR = "BAZAR", "Bazar"
        LICORERIA = "LICORERIA", "Licorería"
        PELUQUERIA = "PELUQUERIA", "Peluquería"
        SPA = "SPA", "Spa"
        OTRO = "OTRO", "Otro"

    class Estado(models.TextChoices):
        ACTIVA = "ACTIVA", "Activa"
        BAJA = "BAJA", "Baja"

    ruc = models.CharField(
        "RUC",
        max_length=11,
        unique=True,
        validators=[validar_ruc],
        help_text="11 dígitos, sin espacios ni guiones.",
    )
    nombre_comercial = models.CharField(
        "nombre comercial",
        max_length=100,
        help_text="Nombre con el que los vecinos conocen el negocio.",
    )
    giro = models.CharField(
        max_length=12,
        choices=Giro.choices,
        default=Giro.BODEGA,
        help_text="Elige el tipo de negocio.",
    )
    direccion = models.CharField(
        "dirección",
        max_length=150,
        help_text="Calle, número y distrito del local.",
    )
    estado = models.CharField(
        max_length=6,
        choices=Estado.choices,
        default=Estado.ACTIVA,
        help_text="Una tienda dada de baja no puede ingresar al sistema.",
    )
    fecha_alta = models.DateTimeField("fecha de alta", auto_now_add=True)

    class Meta:
        ordering = ["nombre_comercial"]

    def __str__(self):
        return self.nombre_comercial

    @property
    def esta_activa(self):
        return self.estado == self.Estado.ACTIVA


class UsuarioManager(UserManager):
    def create_superuser(self, username, email=None, password=None, **extra_fields):
        # `createsuperuser` crea al administrador del sistema (sin tienda).
        extra_fields.setdefault("rol", "ADMIN_SISTEMA")
        return super().create_superuser(username, email, password, **extra_fields)


class Usuario(AbstractUser):
    """Credenciales y rol. El estado ACTIVO/BAJA del informe es `is_active`."""

    class Rol(models.TextChoices):
        ADMIN_SISTEMA = "ADMIN_SISTEMA", "Administrador del sistema"
        ADMIN_NEGOCIO = "ADMIN_NEGOCIO", "Administrador del negocio"
        CLIENTE = "CLIENTE", "Cliente"

    # Se redefine para limitarlo a 50 caracteres, como en el análisis de datos (6.1).
    username = models.CharField(
        "usuario",
        max_length=50,
        unique=True,
        validators=[UnicodeUsernameValidator()],
        error_messages={"unique": "Ya existe un usuario con ese nombre."},
        help_text="Escribe tu nombre de usuario o correo.",
    )
    tienda = models.ForeignKey(
        Tienda,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="usuarios",
        help_text="El administrador del sistema no pertenece a ninguna tienda.",
    )
    rol = models.CharField(
        max_length=13,
        choices=Rol.choices,
        default=Rol.CLIENTE,
        help_text="Define qué opciones puede usar esta persona.",
    )
    # Bloqueo tras 3 intentos fallidos. Se guarda en la base porque cada intento
    # es una petición distinta y la sesión del navegador se puede borrar.
    intentos_fallidos = models.PositiveSmallIntegerField(default=0)
    bloqueado_hasta = models.DateTimeField(null=True, blank=True)

    objects = UsuarioManager()

    REQUIRED_FIELDS = []  # createsuperuser solo pide usuario y contraseña

    class Meta:
        ordering = ["username"]
        constraints = [
            models.CheckConstraint(
                name="usuario_tienda_segun_rol",
                condition=(
                    Q(rol="ADMIN_SISTEMA", tienda__isnull=True)
                    | (~Q(rol="ADMIN_SISTEMA") & Q(tienda__isnull=False))
                ),
                violation_error_message=(
                    "Solo el administrador del sistema puede quedar sin tienda."
                ),
            ),
        ]

    def __str__(self):
        return self.username

    # --- Bloqueo por intentos fallidos -------------------------------------

    def esta_bloqueado(self):
        return self.bloqueado_hasta is not None and self.bloqueado_hasta > timezone.now()

    def minutos_de_bloqueo(self):
        segundos = (self.bloqueado_hasta - timezone.now()).total_seconds()
        return max(1, math.ceil(segundos / 60))

    def registrar_fallo(self, max_intentos, minutos):
        """Suma un intento fallido y bloquea al llegar al máximo."""
        # F() suma dentro de la base: dos intentos simultáneos no se pisan.
        Usuario.objects.filter(pk=self.pk).update(
            intentos_fallidos=F("intentos_fallidos") + 1
        )
        self.refresh_from_db(fields=["intentos_fallidos"])
        if self.intentos_fallidos >= max_intentos:
            self.bloqueado_hasta = timezone.now() + timedelta(minutes=minutos)
            self.intentos_fallidos = 0
            self.save(update_fields=["bloqueado_hasta", "intentos_fallidos"])

    def limpiar_fallos(self):
        if self.intentos_fallidos or self.bloqueado_hasta:
            self.intentos_fallidos = 0
            self.bloqueado_hasta = None
            self.save(update_fields=["intentos_fallidos", "bloqueado_hasta"])
