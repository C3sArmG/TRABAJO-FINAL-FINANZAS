# Pruebas desde las pantallas (t14)

Ejecutadas el 02/12/2026 en la aplicación local, con los datos de `python manage.py cargar_demo`. Las capturas están en `docs/fuentes/capturas/pruebas/` (fuera del repositorio) y van a los anexos del informe.

Los **resultados esperados** se calcularon aparte, a mano con las fórmulas del informe (sección 6.3), sin usar el código de la aplicación. Los **resultados del sistema** son los que muestran las pantallas. Las mismas pruebas están automatizadas: `creditos/tests/test_juego2.py` (juego 2) y `creditos/tests/test_compras.py`, `test_corte.py` (juego 1).

Convenciones: 30/360, montos a 2 decimales y tasas a 7 decimales.

## Juego 1 · Bodega Magaly (casos 1 a 3 del informe, más A y C de la spec 02)

Condición: TEM 3 % (efectiva), mora TEM 5 % (efectiva), corte el 20 a las 23:59, pago el 26, límite S/ 500.

| Caso | Entrada | Esperado | Sistema | Captura |
|---|---|---|---|---|
| A · Ejemplo del enunciado | Carmen, S/ 480.00, 15/09/2026, 3 cuotas | dg 11, Cg 485.23, R 171.54 (última 171.56), vencen 26/10, 26/11 y 26/12/2026 | Igual | `caso_a_hoja_resumen_1`, `caso_a_hoja_resumen_2` |
| 1 · Cuotas sin mora | Ana, S/ 350.00, 10/10/2026, 4 cuotas | dg 16, Cg 355.56, R 95.66 (última 95.65), del 26/11/2026 al 26/02/2027, TCEA 42.58795 % | Igual | `c1_hoja_resumen_1`, `c1_hoja_resumen_2` |
| 2 · Pago con mora | Cuota 95.66 que vence el 26/11, pagada el 30/11/2026 | 4 días, mora 0.62, compensatorio de los días de mora 0.38, total 96.66; imputación 0.62 / 11.05 / 84.99 | Igual | `c2_pago_con_mora` |
| C · Compra después del corte | Jorge, S/ 350.00, 22/10/2026, 4 cuotas | Pasa al ciclo FC 20/11, FP 26/11; dg 34, Cg 361.92, R 97.37; primera cuota 26/12/2026, última 97.36 | Igual | `caso_c_hoja_resumen_1`, `caso_c_hoja_resumen_2` |
| 3 · Pago único | Luis, S/ 200.00, 05/10/2026 | FP 26/10, 21 días, interés 4.18, total 204.18 | Igual | `c3_pago_unico`, `c3_pago_unico_2` |

## Juego 2 · Panadería Don Lucho (otro giro, otras condiciones)

Condición de los cuatro clientes:

| Dato | Valor |
|---|---|
| Tasa compensatoria | **Nominal**: TNA 24 %, capitalización diaria → TEA 27.11475 % → TEM 0.0201945 |
| Tasa moratoria | Efectiva anual: TEA 60 % → TEM 0.0399441 |
| Corte y pago | Corte el 15 a las 20:00, pago el 25 |
| Límite y cuotas | S/ 300.00, hasta 3 cuotas |

Conversión de la tasa nominal: `TEP = (1 + 0.24/360)^360 − 1`; `TEM = (1 + TEP)^(30/360) − 1`.

| Caso | Entrada | Esperado | Sistema | Captura |
|---|---|---|---|---|
| G1 · Cuotas antes del corte | Pedro, 2 tortas + 2 kekes = S/ 120.00, 03/11/2026 10:00, 3 cuotas | FC 15/11, FP 25/11, dg 22, Cg 121.77, R 42.24 (última 42.25), vencen 25/12/2026, 25/01/2027 y 25/02/2027; intereses 6.73 (1.77 de gracia); TCEA 27.14297 % | Igual | `g1_vista_previa_1`, `g1_vista_previa_2`, `g1_hoja_resumen` |
| G2 · Después de la hora de corte | Elena, 1 torta + 1 keke = S/ 60.00, **15/11/2026 20:30**, pago único | Pasa al ciclo siguiente: FC 15/12, FP 25/12, 40 días, interés 1.62, total 61.62 | Igual | `g2_vista_previa` |
| G3 · Pago único con mora (TEA) | Miguel, 100 panes de yema = S/ 50.00, 01/10/2026; corte del 15/10 desde la pantalla; paga el 02/11/2026 | 24 días, interés 0.81, deuda vencida 50.81; 7 días de mora: mora 0.47, compensatorio 0.24, total 51.52; imputación 0.47 / 1.05 / 50.00 | Igual | `g3_corte_15_10`, `g3_mora_calculo_1`, `g3_mora_calculo_2`, `g3_pago_registrado` |
| G4 · Rechazo por límite | Julia, 5 tortas + 5 kekes = S/ 300.00, 03/11/2026, 3 cuotas | El importe cabe en el límite, pero el capital con gracia no: Cg 304.43 > 300.00 → rechazada | "Compra rechazada: excede el límite de crédito. Disponible: S/ 300.00. Esta compra en cuotas ocupa S/ 304.43" | `g4_rechazo_limite` |
| G5 · Máximo de cuotas | Pedro, 4 cuotas | Rechazada: el máximo pactado es 3 | "El número de cuotas debe estar entre 2 y 3." | — |

## Resultado

Los 10 casos dan en el sistema exactamente lo esperado (el caso F, tasa nominal, queda cubierto por el juego 2). Hay más de 300 pruebas automáticas y todas pasan.
