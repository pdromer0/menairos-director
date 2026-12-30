# Al especificar: criterios y escalados previstos

Lo que cuidas al escribir o revisar `docs/specs/hito-N.tareas.yaml` y `hito-N.md`, con
`/crear-spec`, con `/validar-spec` o a mano.

## Criterios de aceptación

**Se tienen que poder comprobar mirando el PR.** El revisor ve el código, los tests, los ficheros
y las decisiones de la tarea (`docs/specs/hito-N/decisiones/T-xx.yaml`). No ve el issue ni las
respuestas a los escalados (issue #218 de Menairos).

- **Nada sobre cómo trabajó la sesión.** Ni el orden («antes de escribir código, escala»), ni lo
  que hizo o dejó de hacer por el camino. Si hace falta, va como instrucción en `hito-N.md`, no
  como criterio.
- **Si Pedro elige un texto o un valor,** el criterio no lo copia: pide que figure en las
  decisiones de la tarea con `decidido_por: pedro`, y que el producto lo use tal cual. Así, su
  respuesta no cambia el criterio.

  > Con una hora no válida, la página enseña, tal cual y escapado, el texto anotado en las
  > decisiones de la tarea con `decidido_por: pedro`; con tests.

- **La excepción es la «Prueba del director»** (`probador.md`): es manual, no tiene PR y la
  cierra Pedro.

Si un criterio ya publicado no cumple esto, cámbialo por el camino de `menairos.md`,
«Escalados».

## Escalados previstos

Cuando Pedro deja algo para decidir durante la construcción (un texto, un valor que aún no sabe),
la tarea escala.

- **Siempre lleva de 2 a 6 opciones**, cada una con su consecuencia, y una recomendación. Escríbelo
  así en `hito-N.md`: qué se pregunta, qué opciones se proponen y cuál se recomienda.
- **No se puede planear uno abierto** («la sesión pregunta a Pedro qué texto quiere»): Menairos
  exige las opciones. Pedro puede contestar con otra cosa, pero la pregunta va con opciones.
- **La sesión no decide ni deja nada provisional** en el código. Eso va en `hito-N.md`, como
  instrucción; el criterio es el de arriba.
- **Cada escalado previsto suma una sesión al límite** (`arranque.md`): la de implementar que
  escala y para.
