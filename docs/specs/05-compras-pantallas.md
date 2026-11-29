# 05 · Compras, cronograma y dashboard (t8, t10)

## Servicios (`creditos/servicios.py`)

- `saldo_deudor(cliente) -> Decimal`: importe de compras de pago único pendientes + amortización de cuotas no pagadas.
- `registrar_compra(cliente, items, modalidad, n_cuotas, fecha_hora, usuario) -> Compra`

t9 usa estas compras: acordar este servicio con Fressia al empezar.

## Registrar una compra

1. Se eligen **productos y cantidades** del catálogo (no un monto libre).
2. Cada producto debe estar activo y permitir la modalidad elegida.
3. `importe = Σ redondear(cantidad × precio_lista)`.
4. Si `saldo_deudor + importe > límite`: rechazar con "Compra rechazada: excede el límite de crédito. Disponible: S/ …".
5. En cuotas: `2 ≤ n ≤ max_cuotas` del cliente. Una sola vez es "pago único".
6. La fecha y hora son editables, por defecto ahora, nunca futuras (necesario para probar y para el video).
7. Calcular con [02](02-calculo.md) y guardar compra, detalle, cuotas, TEM, días y TCEA en una sola transacción.
8. Registrar en auditoría.

Antes de confirmar se muestra una vista previa con el cronograma o el interés, sin guardar.

## Pantallas

| Pantalla | Contenido | Rol |
|---|---|---|
| Nueva compra | Cliente, productos, modalidad, cuotas, fecha, vista previa, disponible | ADMIN_NEGOCIO |
| Cronograma | N.º, vence, saldo inicial, interés, amortización, cuota, saldo final, estado; total de intereses y TCEA | ADMIN_NEGOCIO, CLIENTE (la suya) |
| Estado de cuenta | Compras, cuotas, total a pagar, mora si hay, crédito disponible, situación | ADMIN_NEGOCIO, CLIENTE (la suya) |
| Dashboard | Créditos activos, total por cobrar, clientes en mora, próximos vencimientos | ADMIN_NEGOCIO |

El sistema se enfoca en el punto de vista del comercio. Los colores y la disposición siguen el diseño de Figma; las cifras salen siempre del cálculo.

Cada campo lleva su ayuda de [07](07-textos-ayuda.md).

## Terminado cuando

- [ ] Los casos A, B, C y D de [02](02-calculo.md) se reproducen desde la pantalla.
- [ ] Una compra sobre el límite se rechaza.
- [ ] Un cliente solo ve lo suyo.
