"""python manage.py crear_admin_inicial (t13).

Crea el primer administrador del sistema con DJANGO_SUPERUSER_USERNAME y
DJANGO_SUPERUSER_PASSWORD. Sirve en hostings sin consola, como el plan gratuito
de Render: `build.sh` lo ejecuta en cada despliegue.

No hace nada si faltan las variables o si el usuario ya existe (no cambia su clave).
"""
import os

from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError

from cuentas.models import Usuario


class Command(BaseCommand):
    help = "Crea el primer administrador del sistema desde variables de entorno, si no existe."

    def handle(self, *args, **opciones):
        nombre = os.environ.get("DJANGO_SUPERUSER_USERNAME", "").strip()
        clave = os.environ.get("DJANGO_SUPERUSER_PASSWORD", "")
        if not nombre or not clave:
            self.stdout.write("Sin DJANGO_SUPERUSER_USERNAME o DJANGO_SUPERUSER_PASSWORD: no se crea administrador.")
            return
        if Usuario.objects.filter(username=nombre).exists():
            self.stdout.write(f"El usuario {nombre} ya existe: no se modifica.")
            return
        try:
            validate_password(clave, Usuario(username=nombre))
        except ValidationError as error:
            raise CommandError(" ".join(error.messages)) from None
        Usuario.objects.create_superuser(nombre, password=clave)
        self.stdout.write(self.style.SUCCESS(f"Administrador del sistema {nombre} creado."))
