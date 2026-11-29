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
| Precio de lista | Precio al fiado. No puede ser menor que el de contado. |
| Modalidad de venta | Si se puede fiar en un solo pago, en cuotas o de ambas formas. |
| Estado | Un producto dado de baja no se puede vender. |

## Cliente y condiciones

| Campo | Texto |
|---|---|
| DNI | 8 dígitos. |
| Nombres / Apellidos | Como figuran en su DNI. |
| Dirección | Domicilio del cliente en la zona. |
| Teléfono | Celular de 9 dígitos que empieza con 9. |
| Moneda | Soles o dólares; una sola por cliente. |
| Tipo de tasa | Efectiva ya incluye la capitalización; nominal necesita indicar cada cuánto capitaliza. |
| Periodo de la tasa | A cuánto tiempo corresponde la tasa. Ejemplo: mensual. |
| Valor de la tasa | En porcentaje. Ejemplo: 3 para 3 %. |
| Capitalización | Solo para tasa nominal; no puede ser mayor que el periodo. |
| Tasa moratoria | Se cobra solo por los días de atraso. |
| Límite de crédito | Deuda máxima que puede tener el cliente. |
| Máximo de cuotas | Entre 1 y 12. |
| Día de corte | Día en que se cierran las compras del mes. |
| Hora de corte | Las compras posteriores pasan al mes siguiente. |
| Día de pago | Día de cada mes en que debe pagar. Debe ser posterior al corte. |
| Estado del cliente | No se puede dar de baja si tiene deuda. |

## Compra

| Campo | Texto |
|---|---|
| Fecha y hora | Momento de la compra. No puede ser futura. |
| Producto | Busca por código o descripción. |
| Cantidad | Acepta hasta 3 decimales. Ejemplo: 0.500 kg. |
| Modalidad de pago | Un solo pago en la próxima fecha de pago, o en cuotas mensuales fijas. |
| Número de cuotas | Desde 2 hasta el máximo del cliente. |

## Pago

| Campo | Texto |
|---|---|
| Fecha de pago | Día en que el cliente paga. Si es después del vencimiento, se suma mora. |
| Monto | Debe ser el total exacto; no se aceptan pagos parciales. |
| Medio de pago | Efectivo, Yape/Plin o transferencia. |

## Terminado cuando

- [ ] Henry revisó y ajustó los textos.
- [ ] Todos los campos de las pantallas finales tienen ayuda (se revisa en t16).
