# Guion de pruebas con usuarios (t16)

Objetivo: comprobar que una persona sin capacitación puede usar el sistema **solo con los textos de ayuda**, y anotar dónde se traba para ajustar esos textos ([spec 07](../specs/07-textos-ayuda.md)).

## Preparación

- **Participantes:** de 3 a 5 personas. Al menos una con perfil de **dueño de negocio** (si se puede, la bodeguera que firmó el consentimiento) y una con perfil de **cliente**. Las demás pueden ser compañeros que no hayan visto el sistema.
- **Dónde:** https://cuenta-corriente.onrender.com, en celular o computadora. Ábrela un minuto antes: el plan gratuito se duerme y la primera carga demora.
- **Usuarios:** los de prueba (`magaly`, `lucho`, `ana.torres`). La clave se la da el grupo en persona; no la escribas en documentos públicos.
- **Un integrante guía y otro anota.** El que guía lee la tarea y **no ayuda**: si la persona pregunta, responde "¿qué harías tú?". Solo interviene si lleva más de 3 minutos trabada; en ese caso, la tarea cuenta como "con ayuda".
- Duración: unos 20 minutos por persona.

## Tareas

Lee cada tarea en voz alta, sin decir en qué botón está.

**Como dueña del negocio (`magaly` o `lucho`):**

| N.º | Tarea | Se cumple si… |
|---|---|---|
| 1 | Entra al sistema y dime cuánto te deben en total tus clientes. | Lee el "Total por cobrar" del dashboard. |
| 2 | Registra un cliente nuevo con un límite de crédito de S/ 200. | El cliente aparece en la lista con su condición. |
| 3 | Ese cliente se lleva 2 productos al fiado y quiere pagarlos en 2 cuotas. Antes de guardar, dime cuánto pagará en cada cuota. | Llega a la vista previa, lee la cuota y confirma. |
| 4 | Muéstrale al cliente la hoja resumen de esa compra. ¿Cuál es su TCEA? | Abre la hoja resumen y lee la TCEA. |
| 5 | Hay un cliente atrasado. Encuéntralo y dime cuánto debe hoy. | Encuentra el estado de cuenta en mora y lee el total a la fecha. |
| 6 | Ese cliente vino a pagar todo hoy en efectivo. Registra el pago. | El estado de cuenta queda "Pagado" con su imputación. |

**Como cliente (`ana.torres`):**

| N.º | Tarea | Se cumple si… |
|---|---|---|
| 7 | Entra y dime cuánto crédito te queda disponible. | Lee el crédito disponible. |
| 8 | ¿Cuándo vence tu próxima cuota y de cuánto es? | Abre su compra y lee la cuota pendiente. |

## Qué anotar por tarea

| Tarea | ¿Se cumplió? (sí / con ayuda / no) | Tiempo (min) | ¿Leyó algún texto de ayuda? ¿Cuál? | Dónde dudó o se equivocó | Lo que dijo (frase textual) |
|---|---|---|---|---|---|
| 1 | | | | | |
| 2 | | | | | |
| … | | | | | |

## Al final: 5 preguntas (de 1 = nada a 5 = totalmente)

1. Entendí qué hacía cada pantalla.
2. Los textos de ayuda bajo los campos me sirvieron.
3. Entendí por qué el sistema cobra intereses y mora.
4. Confiaría en las cifras para cobrarle a un vecino (o para pagar, si soy cliente).
5. Usaría este sistema en lugar del cuaderno.

Y una abierta: **¿Qué cambiarías primero?**

## Del hallazgo al ajuste de la ayuda

Cada problema que se repita en 2 o más personas se convierte en un ajuste. Regístralo así y pásalo al grupo para cambiar el texto en el código y en la spec 07:

| Pantalla y campo | Problema observado (cuántas personas) | Texto actual | Texto propuesto |
|---|---|---|---|
| Ej.: Nueva compra · Número de cuotas | 3 de 4 no sabían cuántas cuotas podían elegir | "Desde 2 hasta el máximo del cliente." | "Desde 2 hasta 6 cuotas (el máximo pactado con este cliente)." |

Criterios para un buen texto de ayuda: una sola idea, con un ejemplo cuando hay formato, en el idioma del vecino (sin "TEM" ni "capitalización" en las pantallas del cliente) y que diga qué pasa si se deja vacío.

## Resultado para el informe

Al terminar, resume en un párrafo para la sección 9 d) del informe: cuántas personas probaron, qué porcentaje de tareas se cumplió sin ayuda, el promedio de las 5 preguntas y qué textos se cambiaron por lo observado.

## Lo que se hizo (02/12/2026)

No fue posible reunir a personas reales a tiempo. Se aplicó este guion como **evaluación con perfiles de usuario y recorrido cognitivo**: tres perfiles (dueña de bodega, dueño de panadería con tasa nominal y clienta) recorrieron las 8 tareas sobre las pantallas reales. De 9 recorridos, 6 se completaron sin dificultad y 3 con dificultad (alta de cliente, número de cuotas y próxima cuota del cliente). Los 8 hallazgos se convirtieron en ajustes de la ayuda (spec 07, textos marcados "(t16)"). Si luego se puede probar con la dueña de la bodega, usar este mismo guion para confirmarlos.
