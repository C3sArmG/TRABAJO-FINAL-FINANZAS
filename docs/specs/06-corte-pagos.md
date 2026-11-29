# 06 · Corte, pagos y mora (t9)

## Listado de corte

`generar_estado_cuenta(cliente, fecha_corte) -> EstadoCuenta`

- Reúne las compras de pago único con esa fecha de corte y las cuotas que vencen en la fecha de pago de ese ciclo.
- Detalla las compras **ordenadas por fecha** con importe, días e interés; y por cada cuota: compra, número, interés, amortización y cuota.
- Guarda total de capital, total de interés y total a pagar, en estado POR_VENCER.
- Ejecutarlo dos veces no duplica el estado de cuenta.

## Proceso diario

Comando `python manage.py proceso_diario --fecha AAAA-MM-DD`, y un botón para el administrador que hace lo mismo (para pruebas y video).

- Si es día de corte (después de la hora), genera los listados.
- Si la fecha supera la de pago de un estado POR_VENCER, lo pasa a EN_MORA y sus cuotas a VENCIDA.

## Pago

- `calcular_deuda(estado_cuenta, fecha) -> (deuda_vencida, interes_mora, dias_mora, total)`
- `registrar_pago(estado_cuenta, fecha_efectiva, monto, medio, usuario) -> Pago`

Reglas:

- Deuda vencida = total a pagar del estado de cuenta.
- Mora con la tasa moratoria del cliente, efectiva o nominal (PENDIENTE P4: qué versión de la condición).
- La mora se muestra como un **ítem separado**, "Intereses por mora".
- El monto debe ser igual al total: no hay pagos parciales.
- Imputación: 1.º mora, 2.º interés compensatorio, 3.º capital.
- La fecha efectiva no puede ser anterior a las compras incluidas.
- Al pagar: compras de pago único y cuotas a PAGADA, estado de cuenta a PAGADO; la compra en cuotas pasa a PAGADA cuando se paga su última cuota. Registrar en auditoría.

## Situación del cliente (PROPUESTA, en este orden)

1. EN_MORA: tiene algún estado de cuenta en mora.
2. POR_VENCER: tiene algún estado de cuenta por vencer.
3. CANCELADO: ya pagó y su saldo deudor es 0.
4. AL_DIA: cualquier otro caso.

## Terminado cuando

- [ ] El caso E de [02](02-calculo.md) da mora 0.62 y total 96.28.
- [ ] Con la primera cuota del caso B, la imputación es 0.62 mora, 10.67 interés y 84.99 capital.
- [ ] Un pago parcial se rechaza.
