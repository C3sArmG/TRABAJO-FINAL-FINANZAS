# 07 · Textos de ayuda (t4)

**Cada campo** de las ventanas lleva ayuda. Van como `help_text` de los formularios.

## Acceso y tienda

| Campo | Texto |
|---|---|
| Usuario | Escribe tu nombre de usuario o correo. |
| Contraseña | Mínimo 8 caracteres, con letras y números. |
| Rol | Define qué opciones puede usar esta persona. |
| RUC | 11 dígitos, sin espacios ni guiones. |
| Nombre comercial | Nombre con el que los vecinos conocen el negocio. |
| Giro | Elige el tipo de negocio. |
| Dirección de la tienda | Calle, número y distrito del local. |
| Estado de la tienda | Una tienda dada de baja no puede ingresar al sistema. |
| Usuario del administrador | Con este usuario el dueño ingresa a su negocio. Letras, números y @ . + - _ |
| Repite la contraseña | Escríbela igual que arriba. |

## Producto

| Campo | Texto |
|---|---|
| Código | Se genera solo; no puede repetirse en tu tienda. |
| Descripción | Nombre y detalle. Ejemplo: Arroz extra 1 kg. |
| Marca | Opcional. |
| Proveedor | Opcional. |
| Unidad de medida | Cómo se vende: unidad, kilo, litro, paquete, servicio, etc. |
| Imagen | JPG o PNG de hasta 2 MB. |
| Precio contado | Precio si se paga al momento. Debe ser mayor que 0. |
| Precio de lista | Precio al fiado. No puede ser menor que el de contado. Si lo dejas vacío, es igual al de contado. |
| Modalidad de venta | Si se puede fiar en un solo pago, en cuotas o de ambas formas. |
| Estado | Un producto dado de baja no se puede vender. |

## Cliente y condiciones

Introducción del formulario "Nuevo cliente" (t16): "Las condiciones de crédito ya vienen llenas con valores sugeridos: tasa de 3 % mensual, mora de 5 %, corte el día 20 y pago el 26. Normalmente solo ajustas el límite de crédito."

| Campo | Texto |
|---|---|
| DNI | 8 dígitos. |
| Nombres / Apellidos | Como figuran en su DNI. |
| Dirección | Domicilio del cliente en la zona. |
| Teléfono | Celular de 9 dígitos que empieza con 9. |
| Moneda | Soles (PEN). El sistema solo trabaja en soles. |
| Tipo de tasa | Efectiva ya incluye la capitalización; nominal necesita indicar cada cuánto capitaliza. |
| Periodo de la tasa | A cuánto tiempo corresponde la tasa. Ejemplo: mensual. |
| Valor de la tasa | En porcentaje. Ejemplo: 3 para 3 %. |
| Capitalización | Solo para tasa nominal: cada cuánto se suman los intereses al capital. Déjala vacía si la tasa es efectiva. (t16) |
| Tasa moratoria | Se cobra solo por los días de atraso. |
| Límite de crédito | Deuda máxima que puede tener el cliente. |
| Máximo de cuotas | Entre 1 y 12. Con 1, el cliente solo puede comprar a pago único. (t16) |
| Día de corte | Día en que se cierran las compras del mes. |
| Hora de corte | Las compras posteriores pasan al mes siguiente. |
| Día de pago | Día de cada mes en que debe pagar. Debe ser posterior al corte. |
| Estado del cliente | No se puede dar de baja si tiene deuda. |
| Usuario del cliente | Opcional. Si lo llenas, el cliente podrá ingresar para ver su cuenta. |

## Compra

| Campo | Texto |
|---|---|
| Cliente | Elige el cliente que compra al fiado. |
| Fecha y hora | Momento de la compra. No puede ser futura. |
| Producto | Elige el producto de la lista; cada opción empieza por su código. |
| Cantidad | Acepta hasta 3 decimales. Según la unidad del producto. Ejemplo: 2 unidades o 0.500 kg. |
| Modalidad de pago | Un solo pago en la próxima fecha de pago, o en cuotas mensuales fijas. |
| Número de cuotas | Desde 2 hasta el máximo pactado con el cliente, que ves junto a su crédito. (t16: junto al crédito se muestra "Máximo de cuotas") |

## Compra: avisos y rechazos (t8)

| Dónde | Texto |
|---|---|
| Aviso de compra idéntica | Ya se registró una compra idéntica hace X minutos (compra N.º k). ¿Registrar otra? (con menos de un minuto: "hace menos de un minuto"; con uno: "hace 1 minuto") |
| Botón con compra idéntica | Sí, registrar otra |
| Aviso junto a ese botón, si la idéntica además excede el límite | Si registras otra, excederá el límite de crédito y no se guardará. |
| Rechazo por límite | Compra rechazada: excede el límite de crédito. Disponible: S/ X |
| Rechazo por límite, en cuotas (se añade) | Esta compra en cuotas ocupa S/ Y (importe más el interés del periodo de gracia). |
| Rechazo por deuda vencida | Compra rechazada: el cliente tiene deuda vencida sin pagar desde el 26/09/2026. Podrá volver a comprar cuando se ponga al día. |
| Rechazo por crédito que no es en soles | Compra rechazada: el sistema solo admite créditos en soles. |
| Rechazo por producto borrado entre la vista previa y el registro | Un producto de la compra ya no existe. Revisa la lista de productos. |
| Vista previa no revisada | Los datos cambiaron o no se revisó la vista previa. Revisa la vista previa antes de confirmar. |

Las fechas de los ejemplos cambian con cada compra.

## Hoja resumen y vista previa (t8)

La hoja resumen es solo lectura y no tiene campos. Estas ayudas explican sus cifras:

| Cifra | Texto |
|---|---|
| Fecha de pago (compra en cuotas) | En cuotas, aquí termina el periodo de gracia; la primera cuota vence un mes después. (t16) |
| TEM | Tasa efectiva mensual: el interés que se cobra por cada mes de deuda. (t16) |
| TEA equivalente | Tasa efectiva anual: lo que crece la deuda en 12 meses con la TEM de esta compra. |
| TCEA | Costo efectivo anual del crédito: incluye todo lo que el cliente paga de más. Sirve para comparar con otros créditos. |
| Fila "Gracia" | La fila «Gracia» muestra cómo el importe crece con el interés hasta la fecha de pago. Ese interés se suma al capital y no se paga aparte; no es una cuota. |

La vista previa muestra la TCEA con su ayuda y, con cuotas, la fila de gracia con su ayuda.

## Pago

| Campo | Texto |
|---|---|
| Fecha de pago | Día en que el cliente paga. Si es después del vencimiento, se suma mora. |
| Monto | Debe ser el total exacto; no se aceptan pagos parciales. |
| Medio de pago | Efectivo, Yape/Plin o transferencia. |

## Corte y pagos (t9)

| Dónde | Texto |
|---|---|
| Fecha a procesar | Genera los estados de cuenta si es día de corte y pasa a mora lo vencido. No puede ser futura. |
| Bajo el botón del proceso diario | Ejecútalo cada día, después de la hora de corte o al día siguiente. Si un día se te pasó, elige esa fecha. Puedes repetirlo: no duplica nada. (t16: se quitó el comando técnico) |
| Bajo el formulario de pago | Se imputa en este orden: 1.º mora, 2.º interés compensatorio, 3.º capital. Durante la mora el interés compensatorio sigue corriendo, además del moratorio. |
| Rechazo por pago parcial | El pago debe ser el total: S/ X. No se aceptan pagos parciales. |
| Rechazo por fecha anterior | La fecha de pago no puede ser anterior a las compras incluidas (dd/mm/aaaa). |

## Dashboard (t10)

| Cifra | Texto |
|---|---|
| Créditos activos | Compras con algo por pagar, de N clientes. |
| Total por cobrar | Cuotas sin pagar y pagos únicos pendientes, con su interés. Sin mora. |
| Capital por cobrar | Suma de los saldos deudores: lo que ocupa el límite de crédito de tus clientes. |
| Clientes en mora | Con algún estado de cuenta vencido sin pagar. No pueden comprar hasta ponerse al día. |
| Debe hoy | Incluye la deuda vencida, los intereses por mora y el interés compensatorio de los días de atraso. |
| Próximos vencimientos | Cuotas y pagos únicos sin pagar que vencen de hoy a 30 días. |
| Situación | En mora: tiene un estado de cuenta vencido. Por vencer: tiene un estado de cuenta por pagar. Cancelado: ya pagó todo lo que compró. Al día: cualquier otro caso. |

## Mi cuenta (cliente, t10)

| Cifra | Texto |
|---|---|
| Límite de crédito | Deuda máxima que puedes tener en la bodega. |
| Saldo deudor | Capital que aún debes, sin los intereses futuros. |
| Crédito disponible | Lo que todavía puedes comprar al fiado. |
| Aviso bajo el crédito (t16) | Lo próximo que vence: cuota N de M de la compra N.º X, el dd/mm/aaaa, por S/ monto. |
| A pagar hoy | Suma la mora si ya pasó la fecha de pago. Se paga el total, sin pagos parciales. |
| Bajo "Lo que debes" | Paga el total en la bodega: no se aceptan pagos parciales. Si pagas hasta la fecha de pago, no hay mora. |

## Terminado cuando

- [x] El responsable de t4 revisó y ajustó los textos.
- [x] Todos los campos de las pantallas finales tienen ayuda. Revisado en t16 con una evaluación con perfiles de usuario; los textos marcados "(t16)" salieron de esa revisión.
