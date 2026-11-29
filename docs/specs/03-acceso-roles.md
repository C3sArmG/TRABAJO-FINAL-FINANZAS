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

## Terminado cuando

- [ ] Cada rol entra y ve solo sus opciones.
- [ ] Escribir la URL de otra tienda o de otro cliente responde 403 o 404.
- [ ] Existe un comando para crear el primer administrador del sistema.
