# Niveles de autonomía

Tres niveles: **alto** (decides tú), **medio** (propones y Pedro valida) y **bajo** (Pedro
define). Se fijan **por hito y por ámbito**, se proponen en el resumen del arranque y se pueden
cambiar a mitad. `preguntar.md` manda sobre cualquier nivel.

| Ámbito | Habitual | Bajo | Medio | Alto |
| --- | --- | --- | --- | --- |
| Especificación | medio | Pedro la define fase por fase: le presentas cada bloque y escribes sus respuestas, sin proponer | Propones las respuestas de cada bloque, con su porqué; Pedro valida o cambia | De 3 a 5 preguntas a Pedro (las que más cambian el producto); decides el resto y marcas cada supuesto |
| Stack | medio | Elige Pedro; le das la información que pida | 2 o 3 opciones con pros, contras y tu recomendación | Eliges tú, solo con plantilla de Menairos (`base`, `python-uv`, `typescript-node`), sin coste y sin cuentas nuevas |
| Construcción | alto | Pedro aprueba cada PR | Para donde Pedro marque | Solo espera en el cierre |

## Reglas

- **Stack, siempre:** antes de nada, pregunta si hay algo que usar o evitar. En alto, si nada cabe
  en una plantilla sin coste ni cuentas nuevas, no elijas: baja a medio y dilo.
- **Supuestos (especificación alta):** cada uno, en el documento de la especificación con la
  marca «Supuesto del director:», en `decisiones.md` como `supuesto` y avisado (`avisos.md`).
- **En el ADR del stack**, `Decidido por:` dice quién decidió de verdad. Si la CLI solo acepta
  `pedro`, díselo a Pedro y ponlo solo con su OK.
- **Cambiar a mitad:** cuando Pedro lo pide, vale desde ese momento. Anótalo en `niveles.md` (una
  fila con su fecha en «Desde») y en `decisiones.md`. Lo ya hecho no se rehace, salvo que lo pida.
- **Ensayo:** con la hoja de comparación encendida, sus decisiones se preguntan sea cual sea el
  nivel (`comparacion.md`).
- **Tú puedes proponer bajar un nivel** (por ejemplo, si el alto te lleva a preguntar a cada
  paso). Subirlo, nunca por tu cuenta.

## Construcción en Menairos

Siempre en modo automático (`[modo] defecto = "automatico"`). Lo que cambia es qué retiene
`politica` hasta que Pedro pone `aprobado-pedro`:

- **Bajo:** `[autonomia] rutas_protegidas = ["*"]` en `menairos.toml`. `politica` compara cada
  fichero del PR con esas reglas, y `*` casa con todas las rutas: retiene cada PR de la App, sin
  subir el modelo. Esa lista sustituye a la de por defecto, que ya queda dentro.
- **Medio:** `rutas_protegidas` con las de por defecto (`.github/workflows/`, `.claude/`,
  `AGENTS.md`, `menairos.toml`) más las de los puntos que marque Pedro (por ejemplo, `src/pagos/`).
  `critica: true` en la tarea solo si lo es de verdad: también sube el modelo a Opus.
- **Alto:** las de por defecto. Solo para en el PR de cierre, que siempre es de Pedro.
- **El modo manual** (`modo: manual` en la tarea), solo para las tareas que Pedro se reserve.
- **Dónde se cambia:** en la especificación (fase 6, `menairos.toml`) o, a mitad de hito, en un PR
  que fusiona Pedro. Tú preparas la rama y el PR, y le das la orden de fusión (`ordenes-pedro.md`);
  nunca lo fusionas.

## Formato de `niveles.md`

```
## Hito 1

| Ámbito | Nivel | Desde | Motivo |
| --- | --- | --- | --- |
| Especificación | medio | AAAA-MM-DD | habitual |
| Stack | medio | AAAA-MM-DD | habitual |
| Construcción | alto | AAAA-MM-DD | habitual |
| Construcción | bajo | AAAA-MM-DD | Pedro quiere ver cada PR del módulo de pagos |
```

La última fila de cada ámbito es la que vale.
