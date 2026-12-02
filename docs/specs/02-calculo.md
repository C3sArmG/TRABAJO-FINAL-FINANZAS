# 02 · Cálculo financiero (t2, t14)

Archivo `creditos/calculo.py`: **funciones puras**, sin base de datos ni pantallas.

## Funciones

| Firma | Qué hace |
|---|---|
| `dias360(f1, f2) -> int` | (A2−A1)·360 + (M2−M1)·30 + (min(D2,30) − min(D1,30)) |
| `fecha_del_mes(anio, mes, dia) -> date` | Ese día, o el último del mes si no existe |
| `sumar_meses(f, k, dia) -> date` | Día `dia`, k meses después de f |
| `convertir_a_tem(tipo, valor, periodo, capitalizacion=None) -> Decimal` | TEM con 7 decimales |
| `asignar_ciclo(fecha_hora_compra, dia_corte, hora_corte, dia_pago) -> (fc, fp)` | Corte y pago del ciclo |
| `interes_pago_unico(importe, tem, dias) -> Decimal` | importe × ((1+TEM)^(dias/30) − 1) |
| `generar_cronograma(importe, tem, dias_gracia, n, fecha_pago, dia_pago) -> Cronograma` | Capital capitalizado, cuota y filas |
| `dias_mora(fecha_pago, fecha_efectiva) -> int` | max(0, dias360) |
| `interes_moratorio(deuda_vencida, tem_mora, dias) -> Decimal` | DV × ((1+TEMm)^(dias/30) − 1) |
| `interes_compensatorio_mora(deuda_vencida, tem, dias) -> Decimal` | DV × ((1+TEM)^(dias/30) − 1): el compensatorio que sigue corriendo en la mora (t9) |
| `calcular_tcea(flujos) -> Decimal` | `flujos` = [(fecha, monto)]; el primero es −importe |

## Reglas

**Tasa.** Si es nominal: `m = periodo / capitalizacion`, `TEP = (1 + i/m)^m − 1`. Si es efectiva: `TEP = i`.
Luego `TEM = (1 + TEP)^(30/periodo) − 1`.

**Ciclo.** Si la compra es posterior al día y hora de corte del mes, pasa al mes siguiente. Comparar al minuto: con corte 23:59, las 23:59:30 todavía entran.

**Gracia.** Va de la compra a la **fecha de pago** (no a la de corte). El importe se capitaliza: `Cg = M × (1+TEM)^(dg/30)`.

**Cuota (francés vencido).** `R = Cg × TEM / (1 − (1+TEM)^−n)`.
La primera cuota vence **un mes después** de la fecha de pago del ciclo.
Cada fila: `I = saldo × TEM`, `A = R − I`, `saldo = saldo − A`. En la última, `A = saldo` y `cuota = A + I`.

**TCEA.** Bisección entre 0 y 1 (100 iteraciones) sobre `Σ monto_j / (1+t)^(dias360(f0, fecha_j)/30)`; resultado `(1+t)^12 − 1`.

## Casos de prueba

Tasa 3 % efectiva mensual, mora 5 % efectiva mensual, corte 20 a las 23:59, pago 26.

| Caso | Entrada | Resultado |
|---|---|---|
| A | S/ 480, compra 15/09/2026, 3 cuotas | dg 11, Cg 485.23, R 171.54; vence 26/10, 26/11, 26/12; última 171.56 |
| B | S/ 350, compra 10/10/2026, 4 cuotas | dg 16, Cg 355.56, R 95.66; 26/11/2026 a 26/02/2027; última 95.65; TCEA 0.4258795 |
| C (después del corte) | S/ 350, compra 22/10/2026, 4 cuotas | FC 20/11, FP 26/11, dg 34, Cg 361.92, R 97.37; primera 26/12; última 97.36 |
| D (pago único) | S/ 200, compra 05/10/2026 | FP 26/10, 21 días, interés 4.18, total 204.18 |
| E (mora) | Deuda 95.66 con FP 26/11, paga 30/11/2026 | 4 días, mora 0.62 (95.66 + 0.62 = 96.28). Con el compensatorio de los días de mora (0.38), el total a pagar es 96.66: ver [06](06-corte-pagos.md) |
| F (nominal) | TNA 36 %, periodo 360, capitalización 30 | TEM 0.0300000 |

Cronograma del caso B:

| N.º | Vence | Saldo inicial | Interés | Amortización | Cuota | Saldo final |
|---|---|---|---|---|---|---|
| 1 | 26/11/2026 | 355.56 | 10.67 | 84.99 | 95.66 | 270.57 |
| 2 | 26/12/2026 | 270.57 | 8.12 | 87.54 | 95.66 | 183.03 |
| 3 | 26/01/2027 | 183.03 | 5.49 | 90.17 | 95.66 | 92.86 |
| 4 | 26/02/2027 | 92.86 | 2.79 | 92.86 | 95.65 | 0.00 |

## Cómo usarlo desde otras tareas

```python
from creditos.calculo import asignar_ciclo, convertir_a_tem, dias360, generar_cronograma

tem = convertir_a_tem(cond.tipo_tasa_c, cond.valor_tasa_c, cond.periodo_c, cond.capitalizacion_c)
fc, fp = asignar_ciclo(fecha_hora_compra, cond.dia_corte, cond.hora_corte, cond.dia_pago)
dg = dias360(timezone.localtime(fecha_hora_compra).date(), fp)
cronograma = generar_cronograma(importe, tem, dg, n, fp, cond.dia_pago)  # .filas, .cuota_fija, .total_intereses
```

Para la TCEA: `calcular_tcea([(fecha_compra, -importe)] + [(f.fecha_vencimiento, f.cuota) for f in cronograma.filas])`. En pago único, el segundo flujo es `(fp, importe + interés)`.

## Terminado cuando

- [x] Hay pruebas automáticas de los casos A a F y pasan (`creditos/tests/test_calculo.py`). También reproducen las cifras del brochure del informe (Anexo C).
