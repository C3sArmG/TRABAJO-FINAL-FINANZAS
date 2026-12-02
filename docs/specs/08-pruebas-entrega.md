# 08 · Pruebas, hosting y entrega (t13 a t16)

## Pruebas (t14, t16)

- Casos A a F de [02](02-calculo.md) desde las pantallas, con capturas.
- Mínimo 2 juegos de datos. El segundo: otra tienda de otro giro, con tasa nominal y condiciones distintas.
- **Hecho (t14):** [resultados](../pruebas/resultados.md). Juego 1 (Bodega Magaly, casos 1 a 3 del informe) y juego 2 (Panadería Don Lucho: TNA 24 % capitalizable diariamente, mora TEA 60 %, corte 15 a las 20:00, pago 25, límite S/ 300, 3 cuotas). Los 8 casos coinciden con el cálculo manual; automatizados en `creditos/tests/test_juego2.py`.
- **t16 (pruebas de usuario y ayuda):** no se pudo probar con personas reales; se hizo una evaluación con perfiles de usuario (dueña de bodega, dueño de panadería y clienta) y recorrido cognitivo sobre las pantallas reales, con el [guion](../pruebas/guion-usuarios.md). Salieron 8 hallazgos; los ajustes están en la spec 07 (textos marcados "(t16)") y en `creditos/tests/test_ayuda.py`: valores sugeridos en el alta de cliente, máximo de cuotas junto al crédito, explicación de la TEM y de la fecha de pago en cuotas, sin comandos técnicos en Corte y pagos, y "Lo próximo que vence" en Mi cuenta. Después se le mostraron los hallazgos a la dueña de Bodega Magaly, que los confirmó.

## Hosting (t13)

- Render con PostgreSQL. `SECRET_KEY`, `DATABASE_URL` y `DEBUG=False` como variables de entorno, nunca en el repo. **Hecho:** `render.yaml` + `build.sh`; pasos en el README.
- El disco de Render no es permanente por defecto: las imágenes subidas se pierden al volver a desplegar. **Decisión:** Django las sirve desde `media/` y se acepta que se pierdan al redesplegar; los productos de la demo no tienen imagen.
- Revisar los límites del plan gratuito para que la URL y la base sigan activas el día de la exposición. La base gratuita vence a los 30 días: crearla a menos de 30 días de la exposición.
- Sin consola ni cron en el plan gratuito: el primer administrador lo crea `crear_admin_inicial` (variables `DJANGO_SUPERUSER_*`) y el proceso diario se ejecuta desde la pantalla Corte y pagos.

## Base de datos e instalación (t15)

- Script SQL probado en una base limpia: [`bd/esquema.sql`](../../bd/esquema.sql), generado con `bd/generar_esquema.sh`. Se carga con `psql -v ON_ERROR_STOP=1` sin errores y después `migrate --check` no encuentra nada pendiente.
- `README.md`: requisitos, instalación, variables de entorno, migraciones o script SQL, primer usuario, datos de prueba (`cargar_demo`) y `proceso_diario`.

## Entrega

Un comprimido con:

- [ ] PowerPoint académico/comercial: herramientas, lenguajes, base de datos, hosting, URL y requisitos de hardware.
- [ ] Informe Word, con las correcciones.
- [ ] Anexos escaneados o como imágenes.
- [ ] Todo el código fuente.
- [ ] Video demostrativo de máximo 20 minutos (se sube antes de la primera clase de la semana 15).

Exposición de 25 minutos, vestimenta formal.
