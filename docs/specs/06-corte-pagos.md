# 06 · Corte, pagos y mora (t9)

Servicios en `creditos/corte.py`. Pantallas: "Corte y pagos" (`cortes/`) y el estado de cuenta (`estados-cuenta/<id>/`), solo para ADMIN_NEGOCIO.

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

- `calcular_deuda(estado_cuenta, fecha) -> Deuda(deuda_vencida, interes_mora, interes_compensatorio_mora, dias_mora, total)`
- `registrar_pago(estado_cuenta, fecha_efectiva, monto, medio, usuario) -> Pago`

Reglas:

- Deuda vencida = total a pagar del estado de cuenta.
- Mora con la tasa moratoria del cliente, efectiva o nominal, de la condición vigente en la fecha de corte del estado de cuenta (P4, adoptada).
- Durante los días de atraso **también corre el interés compensatorio**, con la TEM de la misma condición y sobre la misma deuda vencida: DV × ((1+TEM)^(días/30) − 1). Lo cobra el material del curso (separata *Tasa descontada*, pp. 9–10: el valor entregado con mora incluye Im + Ic). Total = deuda vencida + mora + compensatorio de la mora.
- La mora se muestra como un **ítem separado**, "Intereses por mora", y el compensatorio de la mora en otra línea, "Interés compensatorio por los días de mora".
- El monto debe ser igual al total: no hay pagos parciales.
- Imputación: 1.º mora, 2.º interés compensatorio (el del estado de cuenta más el de los días de mora), 3.º capital.
- La fecha efectiva no puede ser anterior a las compras incluidas.
- Al pagar: compras de pago único y cuotas a PAGADA, estado de cuenta a PAGADO; la compra en cuotas pasa a PAGADA cuando se paga su última cuota. Registrar en auditoría.

## Situación del cliente (en este orden)

1. EN_MORA: tiene algún estado de cuenta en mora.
2. POR_VENCER: tiene algún estado de cuenta por vencer.
3. CANCELADO: ya pagó y su saldo deudor es 0.
4. AL_DIA: cualquier otro caso.

## Decisiones de la implementación (t9)

- **Qué entra en cada corte.** Las compras de pago único con esa fecha de corte (la guardan al registrarse) y las cuotas que vencen después de ese corte y hasta el siguiente. Así, si cambia el día de pago en las condiciones, ninguna cuota queda fuera. La fecha de pago del estado de cuenta es la de sus compras de pago único o, si solo hay cuotas, el día de pago de la condición vigente en ese mes.
- **Sin nada que pagar no hay estado de cuenta.** Un cliente sin compras ni cuotas en el ciclo no recibe listado.
- **Hora de corte.** El comando procesa el día completo. El botón, si la fecha es hoy, solo genera los listados después de la hora de corte (con corte a las 23:59, a esa hora aún se puede comprar en el ciclo). Una fecha pasada se procesa completa y no se admiten fechas futuras.
- **Mora.** Un estado POR_VENCER pasa a EN_MORA al día siguiente de su fecha de pago, y sus cuotas pendientes pasan a VENCIDA. Mientras tanto el cliente no puede comprar (t8, decisión 5).
- **Pago.**
  - La fecha no puede ser futura ni anterior a la última compra incluida.
  - El monto debe ser el total exacto a esa fecha.
  - Imputación: mora → `a_mora`, `total_interes` + compensatorio de la mora → `a_interes`, `total_capital` → `a_capital`. El pago guarda aparte `interes_moratorio` e `interes_compensatorio_mora` (migración `creditos/0003_compensatorio_en_mora`).
  - Una compra en cuotas pasa a PAGADA cuando se paga su última cuota.
  - Solo puede pagar un usuario de la tienda del cliente.
- **Pantalla del pago.** "Calcular a esa fecha" muestra la deuda vencida, los "Intereses por mora" como ítem separado, el interés compensatorio de los días de mora y el total, y propone ese monto. "Registrar pago" guarda.
- **Auditoría.** Tablas `estado_cuenta` (INSERT al generarlo; UPDATE al pasar a mora y al pagarse) y `pago` (INSERT).
- **Situación del cliente.** Se muestra en la lista y en la ficha de clientes (t7), en "Mi cuenta" y en el dashboard (t10). CANCELADO exige haber comprado alguna vez y tener saldo deudor 0. Un estado POR_VENCER cuya fecha de pago ya pasó cuenta como EN_MORA aunque el proceso diario no lo haya marcado todavía (`estados_vencidos`): es el mismo criterio con el que t8 bloquea las compras.
- **Compensatorio durante la mora (decidido).** Se sigue el material del curso: en la mora se cobran el moratorio y el compensatorio. **Norma del curso.**

## Terminado cuando

- [x] El caso E de [02](02-calculo.md) da mora 0.62; con el compensatorio de los 4 días (0.38), el total es 96.66 (`CasoE` en `creditos/tests/test_corte.py`).
- [x] Con la primera cuota del caso B, pagada el 30/11, la imputación es 0.62 mora, 11.05 interés (10.67 de la cuota + 0.38 de la mora) y 84.99 capital (`MoraYPago.test_imputacion_con_la_primera_cuota_del_caso_b`).
- [x] Un pago parcial se rechaza (`MoraYPago.test_un_pago_parcial_se_rechaza` y desde la pantalla).
