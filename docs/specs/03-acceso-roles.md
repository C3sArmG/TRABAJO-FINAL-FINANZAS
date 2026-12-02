# 03 · Acceso y roles (t3)

Se usa `django.contrib.auth` con el usuario propio de [01](01-modelo-datos.md).

## Roles

| Rol | Puede |
|---|---|
| ADMIN_SISTEMA | Dar de alta y baja tiendas, con las credenciales de su administrador |
| ADMIN_NEGOCIO | De **su** tienda: productos, clientes y condiciones, compras, pagos, listados y reportes |
| CLIENTE | Solo consultar su propio estado de cuenta, cronograma y fechas de pago |

## Reglas

- Ninguna pantalla se ve sin iniciar sesión.
- Contraseña: mínimo 8 caracteres, con letras y números. Se guarda con hash.
- Tres intentos fallidos bloquean el acceso (PROPUESTA: 15 minutos).
- Un usuario inactivo, o de una tienda dada de baja, no puede entrar.
- Cada ingreso se registra en auditoría (`LOGIN`).
- Los permisos se validan en el servidor, no solo ocultando menús.
- PROPUESTA: sin autorregistro; el admin del sistema crea tiendas y sus administradores, y cada administrador crea los accesos de sus clientes.

## Herramientas listas para las demás tareas

| Herramienta | Para qué |
|---|---|
| `@rol_requerido(Usuario.Rol.ADMIN_NEGOCIO, ...)` (`cuentas/permisos.py`) | Exige sesión y rol; si no, 403 |
| `de_la_tienda(queryset, request, campo="tienda")` | Limita los datos a la tienda del usuario. Para una compra: `campo="cliente__tienda"` |
| `request.tienda` | Tienda del usuario (la pone `TiendaMiddleware`); `None` para el administrador del sistema |
| `get_object_or_404(de_la_tienda(...), pk=pk)` | Un registro de otra tienda responde 404 |
| `auditoria.servicios.registrar(...)` | Deja la operación en la bitácora (ver [04](04-crud-auditoria.md)) |

El primer administrador del sistema se crea con `python manage.py createsuperuser` (queda con rol ADMIN_SISTEMA y sin tienda).

## Terminado cuando

- [x] Cada rol entra y ve solo sus opciones.
- [x] Escribir la URL de otra tienda o de otro cliente responde 403 o 404. Lo usan t8 (clientes y productos de "Nueva compra" y la compra de la hoja resumen) y t7 (productos y clientes: `ProductosTests.test_cada_tienda_solo_ve_y_toca_sus_productos` y `DosTiendasConviven`). Las tiendas solo las ve el administrador del sistema.
- [x] Existe un comando para crear el primer administrador del sistema.
