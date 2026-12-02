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

## Cómo ejecutarlo

Requiere Python 3.10 o superior.

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

cp .env.example .env          # ajusta los valores si hace falta
python manage.py migrate
python manage.py createsuperuser   # primer administrador del sistema
python manage.py runserver
```

Abre http://127.0.0.1:8000/. Sin `DATABASE_URL` usa SQLite; para PostgreSQL define `DATABASE_URL` en `.env` (ejemplo en `.env.example`).

Pruebas automáticas:

```bash
python manage.py test
```

Con SQLite se omiten las pruebas de concurrencia (`ComprasConcurrentes`): SQLite no admite el bloqueo de filas (`select_for_update`) que esas pruebas comprueban. Para correrlas hace falta PostgreSQL (con un usuario que pueda crear la base de pruebas):

```bash
DATABASE_URL=postgres://usuario:clave@localhost:5432/cuenta_corriente python manage.py test
```

## Estado

Ya están el modelo de datos, el ingreso con roles y auditoría, el cálculo financiero (`creditos/calculo.py`), los CRUD de tiendas, productos y clientes (t7), las compras en soles con vista previa y hoja resumen (t8), el corte, los pagos y la mora (t9, `python manage.py proceso_diario`), y el cronograma, el dashboard y la cuenta del cliente (t10).

## Cómo trabajar

Antes de programar, lee el [índice de specs](docs/specs/README.md) y la spec de tu tarea.
