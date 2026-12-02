#!/usr/bin/env bash
# Construcción en Render (t13). Render lo ejecuta en cada despliegue.
set -o errexit

pip install -r requirements.txt
python manage.py collectstatic --no-input
python manage.py migrate --no-input

# Primer administrador del sistema, si se definieron DJANGO_SUPERUSER_USERNAME y
# DJANGO_SUPERUSER_PASSWORD. No hace nada si ya existe.
python manage.py crear_admin_inicial

# Datos de prueba de la demostración, solo si se definió DEMO_CLAVE.
if [ -n "${DEMO_CLAVE:-}" ]; then
  python manage.py cargar_demo --si-no-existen
fi
