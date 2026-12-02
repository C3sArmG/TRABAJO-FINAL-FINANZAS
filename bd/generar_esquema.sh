#!/usr/bin/env bash
# Regenera bd/esquema.sql desde una base PostgreSQL recién migrada.
#
# Uso:  bd/generar_esquema.sh <base> [opciones de conexión de pg_dump]
# Ej.:  bd/generar_esquema.sh cuenta_corriente -h localhost -U postgres
#
# La base debe tener aplicadas todas las migraciones (python manage.py migrate)
# y no necesita datos.
set -euo pipefail

if [ $# -lt 1 ]; then
  echo "Uso: $0 <base> [opciones de conexión de pg_dump]" >&2
  exit 1
fi
base="$1"; shift
destino="$(dirname "$0")/esquema.sql"

{
cat <<'CABECERA'
-- =============================================================================
-- Control de cuenta corriente por créditos · Script de la base de datos
-- SI642 Finanzas e Ingeniería Económica · Trabajo final
--
-- Motor: PostgreSQL 16. Crea todas las tablas, restricciones (CHECK, UNIQUE,
-- llaves foráneas) e índices del sistema, y registra las migraciones de Django
-- como aplicadas. Equivale a ejecutar `python manage.py migrate`.
--
-- Uso, sobre una base de datos vacía:
--   createdb cuenta_corriente
--   psql -v ON_ERROR_STOP=1 -d cuenta_corriente -f bd/esquema.sql
--   python manage.py migrate     # no aplica nada; crea los tipos de contenido
--
-- Se genera con bd/generar_esquema.sh desde una base recién migrada.
-- No lo edites a mano: cambia el modelo, crea la migración y vuelve a generarlo.
-- =============================================================================

CABECERA
pg_dump "$@" --schema-only --no-owner --no-privileges "$base"
echo
echo "-- Migraciones de Django ya aplicadas por este script"
pg_dump "$@" --data-only --inserts --no-owner --no-privileges -t django_migrations "$base"
} | grep -v '^\\restrict\|^\\unrestrict' > "$destino"
# pg_dump 16.10+ agrega \restrict/\unrestrict; se quitan para que el script corra en cualquier psql 16.

echo "Generado $destino"
