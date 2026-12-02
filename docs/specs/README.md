# Specs del segundo hito (BORRADOR)

Lo marcado como **PROPUESTA** o **PENDIENTE** lo debe confirmar el grupo.

## Archivos

| Archivo | Tareas del tablero | Responsable | Depende de |
|---|---|---|---|
| [00-base.md](00-base.md) | todas | todos | k1, k2 |
| [01-modelo-datos.md](01-modelo-datos.md) | t1 | Harrison | k1 |
| [02-calculo.md](02-calculo.md) | t2 | Abraham | k2 |
| [03-acceso-roles.md](03-acceso-roles.md) | t3 | Dsel | k1 |
| [04-crud-auditoria.md](04-crud-auditoria.md) | t7 | Cesar | t1, t3 |
| [05-compras-pantallas.md](05-compras-pantallas.md) | t8, t10 | Dsel | t2, t3, t4 |
| [06-corte-pagos.md](06-corte-pagos.md) | t9 | Fressia | t1, t2 |
| [07-textos-ayuda.md](07-textos-ayuda.md) | t4 | Henry | — |
| [08-pruebas-entrega.md](08-pruebas-entrega.md) | t13, t14, t15, t16 | Cesar, Abraham, Harrison, Dsel | t7, t8, t9, t10 |

Si cambian las asignaciones, manda el tablero.

## Orden de arranque

1. Esqueleto Django + usuario personalizado + modelos y primera migración (t1 y t3 **juntos**).
2. En paralelo: cálculo (t2), que no necesita base de datos.
3. CRUD (t7), compras (t8), corte y pagos (t9).

## Cómo trabajar (PROPUESTA)

- Una rama por tarea, desde `main`.
- Todo entra a `main` por PR.
- El repo es público: no subir claves, `.env`, datos personales ni documentos del curso.

## Pendiente de decidir

| # | Tema | Propuesta | Quién |
|---|---|---|---|
| P1 | Alcance mínimo (k2) | Todo lo de estas specs salvo USD y TCEA en pantalla de cliente. **Solo soles: confirmado** (t8 rechaza compras con condición en USD) | Harrison |
| P2 | Tope de tasa del BCRP | Falta el valor del tope. Conseguirlo o no validarlo | Abraham |
| P3 | Roles | Campo `rol` en el usuario. | Dsel |
| P4 | Condición usada para la mora | La vigente en la fecha de corte del estado de cuenta. **Adoptada en t9** | Abraham, Fressia |
| P5 | Registro de usuarios | Sin autorregistro: los crea el administrador | Dsel |
| P6 | Bloqueo por 3 intentos fallidos | 15 minutos | Dsel |
| P7 | Res. SBS 3274-2017 | Revisarla: es la norma de transparencia vigente que reemplazó a la 8181-2012 y no estaba en los materiales del curso | Grupo |

## Avisos

- **Exposición:** cada integrante debe poder explicar el trabajo. "En esa parte me ayudaron" no se acepta. Lean la spec completa de su parte y las reglas de cálculo, no solo el código.
