from django.conf import settings
from django.core.serializers.json import DjangoJSONEncoder
from django.db import models


class Auditoria(models.Model):
    """Bitácora de todas las operaciones. Solo se agregan filas; no se editan."""

    class Operacion(models.TextChoices):
        LOGIN = "LOGIN", "Ingreso"
        INSERT = "INSERT", "Alta"
        UPDATE = "UPDATE", "Cambio"
        DELETE = "DELETE", "Baja"
        CONSULTA = "CONSULTA", "Consulta"

    usuario = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )
    tabla = models.CharField(max_length=40)
    operacion = models.CharField(max_length=8, choices=Operacion.choices)
    id_registro = models.PositiveIntegerField(null=True, blank=True)
    datos_anteriores = models.JSONField(null=True, blank=True, encoder=DjangoJSONEncoder)
    datos_nuevos = models.JSONField(null=True, blank=True, encoder=DjangoJSONEncoder)
    fecha_hora = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-fecha_hora", "-id"]
        indexes = [models.Index(fields=["tabla", "id_registro"])]
        verbose_name = "registro de auditoría"
        verbose_name_plural = "registros de auditoría"

    def __str__(self):
        return f"{self.fecha_hora:%d/%m/%Y %H:%M} {self.operacion} {self.tabla}"

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise ValueError("Los registros de auditoría no se pueden modificar.")
        super().save(*args, **kwargs)
