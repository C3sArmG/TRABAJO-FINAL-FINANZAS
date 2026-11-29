# 08 · Pruebas, hosting y entrega (t13 a t16)

## Pruebas (t14, t16)

- Casos A a F de [02](02-calculo.md) desde las pantallas, con capturas.
- Mínimo 2 juegos de datos. El segundo: otra tienda de otro giro, con tasa nominal y condiciones distintas.

## Hosting (t13)

- Render con PostgreSQL. `SECRET_KEY`, `DATABASE_URL` y `DEBUG=False` como variables de entorno, nunca en el repo.
- El disco de Render no es permanente por defecto: las imágenes subidas se pierden al volver a desplegar. Decidir dónde guardarlas.
- Revisar los límites del plan gratuito para que la URL y la base sigan activas el día de la exposición.

## Base de datos e instalación (t15)

- Script SQL probado en una base limpia.
- `README.md`: requisitos, instalación, variables de entorno, migraciones, primer usuario, datos de prueba y `proceso_diario`.

## Entrega

Un comprimido con:

- [ ] PowerPoint académico/comercial: herramientas, lenguajes, base de datos, hosting, URL y requisitos de hardware.
- [ ] Informe Word, con las correcciones.
- [ ] Anexos escaneados o como imágenes.
- [ ] Todo el código fuente.
- [ ] Video demostrativo de máximo 20 minutos (se sube antes de la primera clase de la semana 15).

Exposición de 25 minutos, vestimenta formal.
