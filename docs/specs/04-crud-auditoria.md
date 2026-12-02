# 04 · Tiendas, productos, clientes y auditoría (t7)

Campos y valores en [01](01-modelo-datos.md).

## Pantallas

| Pantalla | Rol | Notas |
|---|---|---|
| Tiendas: lista, alta, edición, baja | ADMIN_SISTEMA | El alta crea también el administrador de la tienda |
| Productos: lista, alta, edición, baja | ADMIN_NEGOCIO | Con imagen, precio contado, precio de lista y modalidad |
| Clientes: lista, alta, edición, baja, condiciones | ADMIN_NEGOCIO | Datos generales + condiciones de crédito |

## Reglas

- La baja es lógica (cambia el estado); no se borran filas.
- No se da de baja un cliente con deuda pendiente.
- Las **condiciones son por cliente**: tasa compensatoria y moratoria (efectiva o nominal), moneda, límite, máximo de cuotas, día y hora de corte, día de pago.
- Los valores de la tienda de ejemplo (3 %, 5 %, 500, 6 cuotas, corte 20, pago 26) solo son valores por defecto.
- Editar condiciones crea una fila nueva y cierra la anterior (`vigente_hasta`). Las compras ya registradas no cambian.
- Una sola moneda por cliente.
- La tasa se escribe en % y se guarda como fracción.
- Validaciones: RUC de 11 dígitos; DNI de 8; teléfono de 9 que empieza con 9; imagen JPG o PNG de hasta 2 MB; precio de lista por defecto igual al contado; `capitalizacion ≤ periodo`, solo si la tasa es nominal.

## Auditoría

`from auditoria.servicios import registrar` → `registrar(usuario, tabla, operacion, id_registro, antes=None, despues=None)`

Ya está disponible (se creó con t3 para registrar los ingresos). `operacion` es una de `Auditoria.Operacion` (LOGIN, INSERT, UPDATE, DELETE, CONSULTA). La usan todas las tareas que escriben datos (t7, t8, t9). Nunca guarda contraseñas ni claves.

## Terminado cuando

- [ ] Alta, edición y baja funcionan para las tres entidades.
- [ ] Cada operación deja una fila de auditoría con datos anteriores y nuevos.
- [ ] Dos tiendas de giros distintos conviven sin ver datos de la otra.
