# 00 · Base común

## Stack

Python, Django, PostgreSQL, plantillas Django + Bootstrap, autenticación de Django, Render, GitHub.
Fijar versiones en `requirements.txt`.

## Estructura (PROPUESTA)

| App | Contiene | Tarea |
|---|---|---|
| `cuentas` | Tienda, Usuario, login, permisos | t1, t3 |
| `catalogo` | Producto | t7 |
| `clientes` | Cliente, CondicionCredito | t7 |
| `creditos` | `calculo.py`, `servicios.py`, Compra, Cuota, EstadoCuenta, Pago | t2, t8, t9 |
| `auditoria` | Auditoria, `registrar()` en `servicios.py` | t7 |

Además: `config/` (proyecto Django), `templates/` (plantillas comunes), `static/` y `creditos/management/commands/` (para `proceso_diario`).

Las carpetas ya están creadas, pero **todavía no es un proyecto que arranque**: faltan `manage.py`, `config/settings.py`, `config/urls.py`, `requirements.txt` y los modelos.

## Reglas que cumple todo el sistema

- Plataforma **multi-tienda y de cualquier giro**. Cada consulta filtra por la tienda del usuario: nadie ve datos de otra tienda.
- Login y contraseña obligatorios.
- Todas las operaciones quedan registradas en la base de datos.
- Año de 360 días, mes de 30 días (30/360).
- Montos con 2 decimales; tasas con 7. Usar `Decimal`, nunca `float`. Redondeo `ROUND_HALF_UP`.
- No hay pagos parciales. No se permite una compra que exceda el límite de crédito.
- Interfaz en español. Montos como `S/ #,##0.00`, fechas `dd/mm/aaaa`. Zona horaria `America/Lima`.
- Cada campo de formulario muestra su texto de ayuda ([07](07-textos-ayuda.md)).

## Fuera de alcance

Inventario o stock, impuesto a la renta e impuesto a las ventas.

## Interfaces compartidas

Las firmas de [02](02-calculo.md) y los servicios de [05](05-compras-pantallas.md) y [06](06-corte-pagos.md) permiten trabajar en paralelo.
Quien necesite cambiar una, avisa antes y actualiza la spec en el mismo PR.

## Repositorio público

No subir claves, `.env`, datos reales de la bodega o de clientes, ni los PDF del curso. Usar datos inventados.
