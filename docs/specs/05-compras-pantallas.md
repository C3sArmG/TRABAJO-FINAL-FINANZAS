# 05 · Compras, cronograma y dashboard (t8, t10)

## Servicios (`creditos/servicios.py`)

- `saldo_deudor(cliente) -> Decimal`: importe de compras de pago único pendientes + amortización de cuotas no pagadas.
- `registrar_compra(cliente, items, modalidad, n_cuotas, fecha_hora, usuario, *, huella_revisada, confirmar_identica=None) -> Compra`
- `resumen_de_compra(compra)` y `tea_equivalente(tem)`: la hoja resumen se arma con lo guardado.

t9 usa estas compras: acordar este servicio con Fressia al empezar.

## Registrar una compra

1. Se eligen **productos y cantidades** del catálogo (no un monto libre).
2. Cada producto debe estar activo y permitir la modalidad elegida.
3. `importe = Σ redondear(cantidad × precio_lista)`.
4. Si `saldo_deudor + capital que ocupa la compra > límite` (Cg en cuotas, importe en pago único): rechazar con "Compra rechazada: excede el límite de crédito. Disponible: S/ X". En cuotas el mensaje añade: "Esta compra en cuotas ocupa S/ Y (importe más el interés del periodo de gracia)."
5. En cuotas: `2 ≤ n ≤ max_cuotas` del cliente. Una sola vez es "pago único".
6. La fecha y hora son editables, por defecto ahora, nunca futuras (necesario para probar y para el video).
7. Calcular con [02](02-calculo.md) y guardar compra, detalle, cuotas, TEM, días y TCEA en una sola transacción.
8. Registrar en auditoría.

Antes de confirmar se muestra una vista previa con el cronograma o el interés, sin guardar. Con cuotas, el cronograma lleva delante una fila visual "Gracia" (ver "Hoja resumen").

### Pasos añadidos al flujo

- **Solo soles.** Si la condición vigente del cliente no está en soles, la compra se rechaza: "Compra rechazada: el sistema solo admite créditos en soles." (decisión 4).
- **Rechazo por deuda vencida.** Si el cliente tiene deuda vencida sin pagar, la compra se rechaza: "Compra rechazada: el cliente tiene deuda vencida sin pagar desde el <fecha>. Podrá volver a comprar cuando se ponga al día."
- **Aviso de compra idéntica.** Si hay otra compra del mismo cliente con el mismo importe, modalidad, cuotas y productos registrada hace 5 minutos o menos, la vista previa avisa (el tiempo se mide desde que se registró la compra anterior, según la auditoría del alta, no por la fecha de la compra, que es editable): "Ya se registró una compra idéntica hace X minutos (compra N.º k). ¿Registrar otra?". El botón pasa a "Sí, registrar otra" y envía el número de esa compra; sin esa confirmación explícita no se guarda. Un doble envío nunca crea dos compras: esa garantía está en `registrar_compra` (bloquea al cliente y comprueba que no haya una idéntica reciente antes de guardar). La vista previa muestra el aviso si la compra es válida o si solo excede el límite de crédito (en ese caso añade "Si registras otra, excederá el límite de crédito y no se guardará."); si falla por otra regla (crédito que no es en soles, deuda vencida, producto dado de baja), muestra ese rechazo y no el aviso.
- **Hoja resumen.** Tras confirmar se redirige a la hoja resumen de la compra (con el mensaje de éxito).

## Pantallas

| Pantalla | Contenido | Rol |
|---|---|---|
| Nueva compra | Cliente, productos, modalidad, cuotas, fecha, vista previa, disponible | ADMIN_NEGOCIO |
| Hoja resumen | Solo lectura, con lo guardado: cliente, compra, productos, importe (en soles), modalidad, TEM y TEA equivalente, tasa moratoria, fechas de corte y pago, cronograma con fila de gracia, intereses totales, total a pagar y TCEA. `compras/<id>/resumen/` | ADMIN_NEGOCIO |
| Cronograma | N.º, vence, saldo inicial, interés, amortización, cuota, saldo final, estado; total de intereses y TCEA. Es la hoja resumen: `compras/<id>/resumen/` (negocio) y `mi-cuenta/compras/<id>/` (cliente) | ADMIN_NEGOCIO, CLIENTE (la suya) |
| Estado de cuenta | Compras, cuotas, total a pagar, mora si hay, crédito disponible, situación. Negocio: ficha del cliente y `estados-cuenta/<id>/` (con el pago, t9). Cliente: "Mi cuenta" (`cliente/`) y `mi-cuenta/estados-cuenta/<id>/`, con lo que debe hoy y sin pago | ADMIN_NEGOCIO, CLIENTE (la suya) |
| Dashboard | Créditos activos, total por cobrar, capital por cobrar, clientes en mora (con lo que deben hoy), próximos vencimientos (30 días) y situación de los clientes. `dashboard/` | ADMIN_NEGOCIO |

El sistema se enfoca en el punto de vista del comercio. Los colores y la disposición siguen el diseño de Figma; las cifras salen siempre del cálculo.

Cada campo lleva su ayuda de [07](07-textos-ayuda.md).

## Terminado cuando

- [x] Los casos A, B, C y D de [02](02-calculo.md) se reproducen desde la pantalla (`CasosDeLaSpecDesdeLaPantalla` en `creditos/tests/test_compras.py`).
- [x] Una compra sobre el límite se rechaza (`LimiteDeCredito.test_sobre_el_limite_se_rechaza_con_el_mensaje_exacto`, en `test_compras.py`).
- [x] Un cliente solo ve lo suyo: sus pantallas filtran por el cliente ligado a su usuario, y lo de otro cliente (aunque sea de su tienda) responde 404; las pantallas del negocio le responden 403 (`ElClienteSoloVeLoSuyo` en `creditos/tests/test_tablero.py`).
- [x] El dashboard muestra créditos activos, total por cobrar, clientes en mora y próximos vencimientos de la propia tienda (`Tablero` en `test_tablero.py`).
- [x] Un cliente con crédito que no es en soles no puede comprar (`SoloSolesTests` en `creditos/tests/test_compras.py` y `SoloSoles` en `creditos/tests/test_pantallas.py`).
- [x] La hoja resumen reproduce los casos B y D con la fila de gracia (`HojaResumen.test_caso_b_cronograma_con_la_fila_visual_de_gracia_y_las_cuatro_cuotas` y `test_caso_d_pago_unico_sin_fila_de_gracia`, en `creditos/tests/test_pantallas.py`).

## Decisiones

Cada decisión indica su fuente y si es **norma del curso** (la fija el material) o **recomendación adoptada** (el material no la fija; la adoptó el equipo).

### Hoja resumen: contenido

Cliente (nombres, apellidos, DNI), n.º de compra, fecha y hora; productos; importe y moneda (siempre soles, PEN); modalidad y n.º de cuotas; TEM y TEA equivalente; tasa moratoria (valor, tipo efectiva/nominal, periodo y, si es nominal, capitalización); fechas de corte y de pago; cronograma; "Intereses totales: X, de los cuales Y corresponden al periodo de gracia"; total a pagar y TCEA.

- TEA equivalente = (1 + TEM)^12 − 1, calculada con la TEM guardada y redondeada una sola vez, al mostrarla como porcentaje con 7 decimales. TEM 0.0300000 → "42.5760887 %" (redondear antes la fracción a 7 decimales daría 42.5760900).
- La TCEA, la TEM y la tasa moratoria se muestran como porcentaje con la precisión guardada (7 decimales de la fracción, es decir 5 decimales en porcentaje): TCEA del caso B 0.4258795 → 42.58795 %; TEM 0.0300000 → 3.00000 %. La TEA, que no se guarda sino que se calcula, se redondea una sola vez a 7 decimales en porcentaje.
- Fila visual de gracia, antes de las cuotas: "Gracia" (sin número), vence = fecha de pago, saldo inicial = importe (M), interés = Cg − M, amortización 0.00, cuota 0.00, saldo final = Cg. **No se guarda como Cuota**; la vista previa muestra la misma fila.
- Caso B: gracia 26/10/2026 · 350.00 · 5.56 · 0.00 · 0.00 · 355.56; intereses totales 32.63, de los cuales 5.56 de gracia; total a pagar 382.63.
- Caso D (pago único): importe 200.00, interés 4.18, total 204.18, fecha de pago 26/10/2026; sin fila de gracia.

### 1. Interés compensatorio guardado

`interes_compensatorio` en cuotas = Σ cuotas − importe (B: 382.63 − 350.00 = 32.63). En pago único es el interés (D: 4.18). `capital_capitalizado` sigue siendo Cg (B: 355.56).
Fuentes: Enunciado p. 3, punto 6 (llama "intereses" a lo acumulado entre la compra y la fecha de pago); Planes de Pago, diapositiva 23 (en la gracia total el interés va en la columna Interés y se capitaliza); Res. SBS 8181-2012, art. 18 m.2 (total a pagar = principal + intereses + comisiones); Res. SBS 8181-2012, art. 6 (el principal es lo efectivamente recibido: 350).
**Norma del curso.**

### 2. Saldo deudor y disponible

Sin cambios. `saldo_deudor` suma el importe de las compras de pago único pendientes y la amortización de las cuotas no pagadas (pendientes o vencidas); la suma de las amortizaciones de una compra en cuotas es Cg. Al comprar se ocupa Cg y con cada pago se libera solo la amortización: los intereses no liberan línea. El disponible es `límite − saldo` (nunca negativo al mostrarse).
Por coherencia con "se ocupa Cg", el límite se valida con Cg, no con el importe: en cuotas el importe máximo es algo menor que el disponible (ejemplo: disponible S/ 500.00, compra el 15/09/2026 con 11 días de gracia y 2 cuotas → importe máximo S/ 494.61, cuyo Cg es 500.00; con 494.62 el Cg es 500.01 y se rechaza). En pago único el importe es lo que se ocupa.
Otro ejemplo, con límite 500 y sin deuda previa: una compra de 499 en 2 cuotas (misma fecha, TEM 3 %, 11 días de gracia) tiene Cg 504.44; por importe cabría (499 ≤ 500), pero se rechaza porque el saldo quedaría en 504.44. Confirmado por el usuario.
Fuente: regla del curso "ninguna compra sobre el límite" y esta decisión; criterio fijado por el juez del equipo. **Recomendación adoptada.**

### 3. TCEA

Sin cambios: días 30/360, base 360, `(1 + t)^12 − 1`.
Fuentes: Res. SBS 8181-2012, art. 4 y Anexo 1; separata Tasa descontada, p. 3–6 (el caso D coincide con (VE/VR)^(360/td) − 1).
**Norma del curso.**

### 4. Solo soles

El alcance mínimo del trabajo (P1 del [README](README.md), de Harrison) es **solo soles**, y el informe lo fija en la sección 1.1 ("Moneda: Soles (PEN)"). El modelo de t1 admite PEN y USD en la condición, pero t8 rechaza la compra si la condición vigente no está en PEN: "Compra rechazada: el sistema solo admite créditos en soles." No hay tipo de cambio ni conversión, y todos los montos se muestran con "S/".
Antes, t8 implementó dólares con tipo de cambio del día; se quitó (código, migración y pantalla) para respetar el alcance mínimo. Ninguna parte de eso llegó a `main`.
Fuente: alcance mínimo del grupo (P1). **Decisión del grupo.**

### 5. Cliente con deuda vencida no compra

No compra el cliente con alguna cuota VENCIDA o pendiente con vencimiento pasado, un pago único pendiente vencido, o un estado de cuenta EN_MORA. Se desbloquea al ponerse al día. Una deuda vence al día siguiente de su fecha de pago.
Fuente: el material no lo define. Depende de los estados de t9 ([06](06-corte-pagos.md)). **Recomendación adoptada.**

### 6. Hoja resumen tras registrar

Al confirmar se muestra la hoja resumen descrita arriba, con lo guardado y la fila visual de gracia (no guardada).
Fuente: Res. SBS 8181-2012, art. 18 (hoja resumen con las condiciones del crédito). **Recomendación adoptada**, basada en la norma.

### 7. Compras idénticas

Una compra igual a otra del mismo cliente registrada hace 5 minutos o menos (constante `MINUTOS_COMPRA_IDENTICA`) muestra un aviso y exige confirmación explícita. El tiempo se mide desde que se registró la compra anterior (la fila de alta en la auditoría), no por la fecha de la compra, que es editable (confirmado por el usuario). El doble envío nunca crea dos compras.
El aviso de idéntica tiene prioridad sobre el rechazo por límite en la vista previa: si la idéntica ya ocupó el cupo, la vista previa muestra el aviso (no "excede el límite"); si la persona confirma "Sí, registrar otra", entonces se rechaza por límite y no se guarda nada. Si la compra falla por otra regla (crédito que no es en soles, deuda vencida, producto dado de baja), la vista previa muestra ese rechazo, no el aviso. La garantía de que un doble envío no crea dos compras está en `registrar_compra`, no en la vista previa. Para no engañar, junto al botón "Sí, registrar otra" la vista previa añade un aviso cuando la idéntica además excede el límite (`Simulacion.excede_limite`); sin exceder, no aparece.
`registrar_compra` exige la huella de la vista previa revisada (`huella_revisada` sin valor por defecto): el servicio no guarda sin vista previa.
Fuente: el material no lo define. **Recomendación adoptada.**

### 8. Sin cambios

- El cliente de baja no compra (el material recomienda que pueda seguir pagando).
- El pago único es una modalidad propia; en cuotas, de 2 a `max_cuotas` de la condición.
- Fecha y hora editables, por defecto ahora, nunca futuras.

### 9. Firma de `registrar_compra` y rechazos

`registrar_compra(cliente, items, modalidad, n_cuotas, fecha_hora, usuario, *, huella_revisada, confirmar_identica=None)`:

- `huella_revisada` es obligatoria, sin valor por defecto: es la huella de la vista previa que vio la persona. Si lo que se calcula al guardar no coincide, no se guarda y se pide revisar de nuevo la vista previa (`VistaPreviaDesactualizada`).
- `confirmar_identica` es el número de la compra idéntica que la persona vio y aceptó repetir. Si hay una idéntica reciente y este número no es el suyo (o falta), no se guarda (`CompraIdenticaReciente`); si no hay idéntica, se ignora.
- El usuario debe ser de la tienda del cliente; si no, se rechaza.
- Rechazos que el servicio añade al flujo, todos con mensaje para el usuario (`CompraRechazada`): crédito que no es en soles, deuda vencida, compra idéntica reciente sin confirmar y producto borrado entre la vista previa y el registro.
- Se bloquea al cliente mientras se guarda: dos compras a la vez no pueden pasar juntas el límite.

Fuente: el material no lo define. **Recomendación adoptada.**

### 10. Admin de Django

- Las compras son de solo lectura en el admin (`CompraAdmin` y sus inlines de detalle y cuotas no permiten agregar, cambiar ni borrar; solo se pueden ver): una compra creada o modificada ahí se saltaría el límite, la deuda vencida, la vista previa y la auditoría. Las compras se registran y modifican solo por los servicios, que calculan y auditan (t9 cambiará los estados con su propio servicio). La lista y el detalle de una compra siguen disponibles.

Fuente: el material no lo define. **Recomendación adoptada.**

### 11. Pantallas de t10

- **Cronograma = hoja resumen.** Se reutiliza la hoja resumen de t8, que ya trae el cronograma con la fila de gracia, el estado de cada cuota, el total de intereses y la TCEA. El cliente la ve en solo lectura y sin las acciones del negocio.
- **Cuenta del cliente.** El panel del rol CLIENTE muestra su situación, su límite, su saldo deudor y su crédito disponible, sus estados de cuenta (con "a pagar hoy", que incluye la mora si ya venció) y sus compras con enlace al cronograma. Su estado de cuenta muestra lo que debe hoy, pero no permite pagar: el pago lo registra la bodega.
- **Dashboard** (`creditos/tablero.py`):
  - *Créditos activos* = compras PENDIENTE.
  - *Total por cobrar* = cuotas no pagadas (cuota completa) + pagos únicos pendientes (importe + interés), sin mora.
  - *Capital por cobrar* = suma de los saldos deudores.
  - *Clientes en mora* = con algún estado de cuenta EN_MORA, con lo que deben hoy (`calcular_deuda`).
  - *Próximos vencimientos* = cuotas y pagos únicos sin pagar que vencen de hoy a 30 días.
- Cada cifra lleva su ayuda ([07](07-textos-ayuda.md)).

Fuente: el material no lo define. **Recomendación adoptada.**

### Pendiente

Revisar la Res. SBS 3274-2017 (norma de transparencia vigente que reemplazó a la 8181-2012), que no estaba entre los materiales del curso.
