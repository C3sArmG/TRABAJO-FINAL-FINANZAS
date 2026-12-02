"""python manage.py proceso_diario --fecha AAAA-MM-DD (t9, spec 06).

Genera los estados de cuenta de los clientes cuyo día de corte es esa fecha y
pasa a mora los estados cuya fecha de pago ya pasó. Sin --fecha usa la de hoy.
Se puede ejecutar varias veces: no duplica nada.
"""
from datetime import date

from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from creditos.corte import proceso_diario


class Command(BaseCommand):
    help = "Genera los listados del día de corte y pasa a mora lo vencido."

    def add_arguments(self, parser):
        parser.add_argument("--fecha", help="Día a procesar (AAAA-MM-DD). Por defecto, hoy.")

    def handle(self, *args, **opciones):
        try:
            fecha = date.fromisoformat(opciones["fecha"]) if opciones["fecha"] else timezone.localdate()
        except ValueError:
            raise CommandError("La fecha debe tener el formato AAAA-MM-DD.") from None
        resultado = proceso_diario(fecha)
        self.stdout.write(
            f"{fecha:%d/%m/%Y}: {len(resultado.generados)} estado(s) de cuenta generado(s), "
            f"{len(resultado.a_mora)} pasado(s) a mora."
        )
