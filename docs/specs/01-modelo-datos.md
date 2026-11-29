# 01 · Modelo de datos (t1)

Se implementa con modelos y migraciones de Django.

## Antes de la primera migración

El usuario es un modelo propio (`AbstractUser`) y `AUTH_USER_MODEL` se define desde el inicio. Cambiarlo después obliga a rehacer las migraciones. Coordinar con t3.

## Entidades

| Entidad | Campos (además de la clave primaria) |
|---|---|
| Tienda | ruc (11, único), nombre_comercial (100), giro, direccion (150), estado, fecha_alta |
| Usuario | tienda (nulo solo para admin del sistema), username (50, único), password (hash de Django), rol, is_active |
| Producto | tienda, codigo_producto (20, único por tienda), descripcion (150), marca (50), proveedor (100), unidad_medida, imagen, precio_contado, precio_lista, modalidad_venta, estado |
| Cliente | tienda, usuario (nulo), dni (8, único por tienda), nombres (60), apellidos (60), direccion (150), telefono (9), estado |
| CondicionCredito | cliente, moneda, tipo_tasa_c, periodo_c, valor_tasa_c, capitalizacion_c, tipo_tasa_m, periodo_m, valor_tasa_m, capitalizacion_m, limite_credito, max_cuotas, dia_corte, hora_corte, dia_pago, vigente_desde, vigente_hasta |
| Compra | cliente, condicion, estado_cuenta (nulo), fecha_hora_compra, modalidad_pago, n_cuotas, importe, tem, fecha_corte, fecha_pago, dias, capital_capitalizado, cuota_fija, interes_compensatorio, tcea, estado |
| DetalleCompra | compra, producto, cantidad (10,3), precio_lista, subtotal |
| Cuota | compra, estado_cuenta (nulo), numero, fecha_vencimiento, saldo_inicial, interes, amortizacion, cuota, saldo_final, estado |
| EstadoCuenta | cliente, fecha_corte, fecha_pago, total_capital, total_interes, total_a_pagar, estado, fecha_generacion |
| Pago | estado_cuenta (uno a uno), usuario, fecha_pago_efectiva, dias_mora, deuda_vencida, interes_moratorio, a_mora, a_interes, a_capital, monto_pagado, medio_pago |
| Auditoria | usuario, tabla (40), operacion, id_registro, datos_anteriores (JSON), datos_nuevos (JSON), fecha_hora |

Montos `DECIMAL(10,2)`. Tasas pactadas `DECIMAL(10,7)` guardadas como fracción (3 % = 0.0300000). `tem` y `tcea` `DECIMAL(12,7)`.

## Valores de los campos enumerados

| Campo | Valores |
|---|---|
| Tienda.giro | Bodega, Panadería, Carnicería, Pollería, Frutería, Pescadería, Bazar, Licorería, Peluquería, Spa, Otro |
| Tienda.estado | ACTIVA, BAJA |
| Usuario.rol | ADMIN_SISTEMA, ADMIN_NEGOCIO, CLIENTE |
| unidad_medida | UND, KG, G, L, ML, PAQ, DOC, SERVICIO |
| modalidad_venta | PAGO_UNICO, CUOTAS, AMBAS |
| Producto.estado, Cliente.estado | ACTIVO, BAJA |
| moneda | PEN, USD |
| tipo_tasa | EFECTIVA, NOMINAL |
| periodos (días) | 1, 15, 30, 60, 90, 120, 180, 360 |
| modalidad_pago | PAGO_UNICO, CUOTAS |
| Compra.estado (PROPUESTA) | PENDIENTE, PAGADA |
| Cuota.estado | PENDIENTE, VENCIDA, PAGADA |
| EstadoCuenta.estado (PROPUESTA) | POR_VENCER, EN_MORA, PAGADO |
| medio_pago | EFECTIVO, YAPE_PLIN, TRANSFERENCIA |
| Auditoria.operacion (PROPUESTA) | LOGIN, INSERT, UPDATE, DELETE, CONSULTA |

La "situación del cliente" (AL_DIA, POR_VENCER, EN_MORA, CANCELADO) se calcula, no se guarda. Ver [06](06-corte-pagos.md).

## Restricciones CHECK

- precio_contado > 0 y precio_lista ≥ precio_contado
- valor_tasa_c > 0, valor_tasa_m > 0, limite_credito > 0
- 1 ≤ max_cuotas ≤ 12
- 1 ≤ dia_corte < dia_pago ≤ 30
- cantidad > 0
- monto_pagado = a_mora + a_interes + a_capital

## Terminado cuando

- [ ] Las migraciones corren en una base PostgreSQL vacía.
- [ ] Las restricciones rechazan datos inválidos.
- [ ] Existe la tabla de auditoría.
