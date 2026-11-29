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

## Estado

En desarrollo. Están las especificaciones y la estructura de carpetas; el proyecto todavía no se puede ejecutar. Las instrucciones de instalación se agregarán aquí.

## Cómo trabajar

Antes de programar, lee el [índice de specs](docs/specs/README.md) y la spec de tu tarea.
