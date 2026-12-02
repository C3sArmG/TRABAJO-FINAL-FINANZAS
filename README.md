# Control de cuenta corriente por créditos

Sistema web para que pequeños negocios (bodegas, panaderías, carnicerías y otros) controlen lo que venden al fiado: compras, cuotas, fechas de corte y pago, e intereses por mora.

Trabajo final de SI642 Finanzas e Ingeniería Económica.

## Qué hace

- Varias tiendas de distintos giros en la misma plataforma.
- Acceso con usuario y contraseña: administrador del sistema, administrador del negocio y cliente.
- Gestión de tiendas, productos, clientes y condiciones de crédito por cliente.
- Compras a pago único o en cuotas (método francés vencido), con tasas efectivas o nominales.
- Listado de pago en la fecha de corte, registro de pagos e intereses moratorios.
- Registro de todas las operaciones.

## Tecnologías

Python, Django, PostgreSQL, Bootstrap, Render.

## Estructura

| Carpeta | Contenido |
|---|---|
| `config/` | Configuración del proyecto Django |
| `cuentas/` | Tiendas, usuarios y acceso |
| `catalogo/` | Productos |
| `clientes/` | Clientes y condiciones de crédito |
| `creditos/` | Cálculo financiero, compras, cortes y pagos |
| `auditoria/` | Registro de operaciones |
| `templates/`, `static/` | Plantillas y archivos comunes |
| `docs/specs/` | Especificaciones por tarea |

## Instalación

### Requisitos

- Python 3.10 o superior (probado con 3.13).
- PostgreSQL 16 para producción. Para probar en tu computadora basta SQLite, que viene con Python.
- Git.

### Pasos

```bash
git clone <url-del-repositorio>
cd <carpeta-del-repositorio>

python3 -m venv .venv
source .venv/bin/activate          # en Windows: .venv\Scripts\activate
pip install -r requirements.txt

cp .env.example .env               # en Windows: copy .env.example .env
python manage.py migrate           # crea las tablas
python manage.py createsuperuser   # primer administrador del sistema
python manage.py runserver
```

Abre http://127.0.0.1:8000/ e ingresa con el usuario que creaste.

### Variables de entorno

Se leen del archivo `.env` (en tu computadora) o del panel del hosting. El archivo `.env` no se sube al repositorio.

| Variable | Para qué sirve | Valor en desarrollo | Valor en producción |
|---|---|---|---|
| `DEBUG` | Muestra los errores en detalle | `True` | `False` |
| `SECRET_KEY` | Firma las sesiones y los formularios | Cualquiera | Una clave larga y secreta |
| `DATABASE_URL` | Conexión a la base de datos | Vacía: usa SQLite (`db.sqlite3`) | `postgres://usuario:clave@servidor:5432/base` |
| `ALLOWED_HOSTS` | Dominios desde los que se puede entrar, separados por coma | Vacía | El dominio de la aplicación |
| `CSRF_TRUSTED_ORIGINS` | Los mismos dominios, con `https://` | Vacía | `https://` + el dominio |
| `DEMO_CLAVE` | Clave de los usuarios de prueba (opcional) | La que quieras | No la definas en producción real |

En Render no hace falta `ALLOWED_HOSTS` ni `CSRF_TRUSTED_ORIGINS`: el sistema toma el dominio de la variable `RENDER_EXTERNAL_HOSTNAME`, que Render define solo.

## Base de datos

El esquema se crea de dos formas equivalentes. Usa **una**.

**Con las migraciones de Django** (recomendado):

```bash
python manage.py migrate
```

**Con el script SQL** [`bd/esquema.sql`](bd/esquema.sql), en PostgreSQL 16 y sobre una base vacía:

```bash
createdb cuenta_corriente
psql -v ON_ERROR_STOP=1 -d cuenta_corriente -f bd/esquema.sql
DATABASE_URL=postgres://usuario:clave@localhost:5432/cuenta_corriente python manage.py migrate
```

El script crea las 20 tablas (las 11 entidades del sistema y las de Django), con sus restricciones `CHECK`, llaves foráneas e índices, y marca las migraciones como aplicadas. El `migrate` del final no crea tablas; solo registra los tipos de contenido que usa Django.

Si cambia un modelo, se crea la migración y se vuelve a generar el script desde una base recién migrada y sin datos:

```bash
bd/generar_esquema.sh cuenta_corriente -h localhost -U postgres
```

## Primer usuario y datos de prueba

`createsuperuser` crea el **administrador del sistema**. Desde su pantalla se dan de alta las tiendas y sus administradores de negocio, y cada negocio registra a sus clientes. No hay autorregistro.

Para la demostración hay datos de prueba ficticios: Bodega Magaly con cinco clientes y las compras de los casos A a E de la [spec 02](docs/specs/02-calculo.md), y Panadería Don Lucho como segunda tienda.

```bash
python manage.py cargar_demo --clave <clave-de-prueba>
```

La clave debe tener al menos 8 caracteres, con letras y números, y la usan todos los usuarios de prueba:

| Usuario | Rol |
|---|---|
| `sistema` | Administrador del sistema |
| `magaly` | Administrador de Bodega Magaly |
| `lucho` | Administrador de Panadería Don Lucho |
| `ana.torres` | Cliente de Bodega Magaly |

Los datos se cargan una sola vez por base. No los cargues en una base con datos reales.

## Proceso diario (corte y mora)

Cada día hay que generar los estados de cuenta de los clientes cuyo día de corte es hoy (después de las 23:59) y pasar a mora lo que venció. Se hace de dos formas:

- **Desde la pantalla:** el negocio entra a **Corte y pagos** y pulsa **Ejecutar proceso diario**. Así no hace falta ningún programador de tareas.
- **Por comando**, por ejemplo con `cron`:

```bash
python manage.py proceso_diario                  # procesa hoy
python manage.py proceso_diario --fecha 2026-11-20
```

Se puede ejecutar varias veces sin duplicar nada. Un estado de cuenta ya generado se muestra "En mora" en cuanto vence, aunque el proceso no haya corrido ese día; lo que sí necesita el proceso es generar los estados de cuenta de cada corte.

## Pruebas automáticas

```bash
python manage.py test
```

Con SQLite se omiten las pruebas de concurrencia (`ComprasConcurrentes`): SQLite no admite el bloqueo de filas (`select_for_update`) que esas pruebas comprueban. Para correrlas hace falta PostgreSQL (con un usuario que pueda crear la base de pruebas):

```bash
DATABASE_URL=postgres://usuario:clave@localhost:5432/cuenta_corriente python manage.py test
```

## Estado

Ya están el modelo de datos, el ingreso con roles y auditoría, el cálculo financiero (`creditos/calculo.py`), los CRUD de tiendas, productos y clientes (t7), las compras en soles con vista previa y hoja resumen (t8), el corte, los pagos y la mora (t9), el cronograma, el dashboard y la cuenta del cliente (t10), y el script SQL, los datos de prueba y esta guía de instalación (t15).

## Cómo trabajar

Antes de programar, lee el [índice de specs](docs/specs/README.md) y la spec de tu tarea.
