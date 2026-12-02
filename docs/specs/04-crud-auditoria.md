# 04 · Tiendas, productos, clientes y auditoría (t7)

Campos y valores en [01](01-modelo-datos.md).

## Pantallas

| Pantalla | Rol | Notas |
|---|---|---|
| Tiendas: lista, alta, edición, baja | ADMIN_SISTEMA | El alta crea también el administrador de la tienda. `tiendas/` |
| Productos: lista, alta, edición, baja | ADMIN_NEGOCIO | Con imagen, precio contado, precio de lista y modalidad. `productos/` |
| Clientes: lista, alta, edición, baja, condiciones | ADMIN_NEGOCIO | Datos generales + condiciones de crédito + acceso opcional del cliente. `clientes/` |

## Reglas

- La baja es lógica (cambia el estado); no se borran filas.
- No se da de baja un cliente con deuda pendiente.
- Las **condiciones son por cliente**: tasa compensatoria y moratoria (efectiva o nominal), moneda, límite, máximo de cuotas, día y hora de corte, día de pago.
- Los valores de la tienda de ejemplo (3 %, 5 %, 500, 6 cuotas, corte 20, pago 26) solo son valores por defecto.
- Editar condiciones crea una fila nueva y cierra la anterior (`vigente_hasta`). Las compras ya registradas no cambian.
- Solo soles (alcance mínimo P1): la pantalla no ofrece moneda; toda condición se guarda en PEN.
- La tasa se escribe en % y se guarda como fracción.
- Validaciones: RUC de 11 dígitos; DNI de 8; teléfono de 9 que empieza con 9; imagen JPG o PNG de hasta 2 MB; precio de lista por defecto igual al contado; `capitalizacion ≤ periodo`, solo si la tasa es nominal.

## Auditoría

`from auditoria.servicios import registrar` → `registrar(usuario, tabla, operacion, id_registro, antes=None, despues=None)`

Ya está disponible (se creó con t3 para registrar los ingresos). `operacion` es una de `Auditoria.Operacion` (LOGIN, INSERT, UPDATE, DELETE, CONSULTA). La usan todas las tareas que escriben datos (t7, t8, t9). Nunca guarda contraseñas ni claves.

## Decisiones de la implementación (t7)

- **Baja y reactivación.** Las tres entidades tienen "Dar de baja" y "Reactivar" (solo por POST). Ninguna fila se borra.
- **Alta de tienda.** Crea la tienda y su administrador del negocio (usuario y contraseña con las reglas de [03](03-acceso-roles.md)) en una sola transacción: si algo falla, no se crea nada. La auditoría guarda la tienda y el usuario, nunca la contraseña.
- **Precio de lista vacío** = precio al contado. La imagen se comprueba por su contenido (JPG o PNG) y por su peso (hasta 2 MB).
- **Acceso del cliente (opcional).** En el alta del cliente se puede crear su usuario de rol CLIENTE (propuesta P5 de [03](03-acceso-roles.md)): lo usará t10.
- **Condiciones.** Las tasas se escriben en % y se guardan como fracción con 7 decimales (3 → 0.0300000). Las nuevas condiciones rigen desde hoy y la anterior queda vigente hasta ayer. Si la anterior también empezó hoy, las dos comparten el día y manda la más reciente. Las compras ya registradas conservan su condición.
- **Baja del cliente** bloqueada si tiene alguna compra PENDIENTE.
- **Auditoría.** `auditoria.servicios.instantanea(objeto, campos)` arma `antes` y `despues` como texto; las claves foráneas van como id. Tablas: `tienda`, `usuario`, `producto`, `cliente`, `condicion_credito`.

## Terminado cuando

- [x] Alta, edición y baja funcionan para las tres entidades (`cuentas/test_tiendas.py`, `catalogo/test_productos.py`, `clientes/test_clientes.py`).
- [x] Cada operación deja una fila de auditoría con datos anteriores y nuevos.
- [x] Dos tiendas de giros distintos conviven sin ver datos de la otra (`DosTiendasConviven`, `ProductosTests.test_cada_tienda_solo_ve_y_toca_sus_productos`).
