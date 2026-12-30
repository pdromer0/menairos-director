# El probador

El subagente `menairos-director:probador` usa el producto como Pedro, sin ver su código: tú le
das el encargo, él prueba y te devuelve los hallazgos. Un hook le impide leer el proyecto y su
copia de pruebas. Si gusta, si es cómodo y cómo suena lo juzga Pedro, no el probador.

## Cuándo

| Prueba | Cuándo | Qué devuelve |
| --- | --- | --- |
| Rápida | Tras cada tarea con algo visible, en cuanto llega su `tarea-fusionada` (`seguimiento.md`) | Solo lo alto |
| De romper | Tras cada tarea `critica`, también con su `tarea-fusionada`, y en la tarea «Prueba del director» | Todo |
| De usuario | En la tarea «Prueba del director», con cada caso de uso en móvil y ordenador | Todo, con capturas |
| De verificación | Tras fusionarse una corrección: solo lo corregido | Corregido o sigue |

## La copia que prueba

Nunca la carpeta de Pedro: una copia de `origin/main`, fuera de los repos, que se puede romper.

```bash
git fetch origin main
git worktree add --detach ~/.cache/menairos-director/pruebas/NOMBRE origin/main
git -C ~/.cache/menairos-director/pruebas/NOMBRE checkout --detach origin/main
```

La segunda orden, la primera vez; la tercera, para ponerla al día las siguientes. Si el
producto necesita instalar algo para arrancar, lo instalas tú en esa copia antes del encargo, y
le das al probador solo la orden de arranque.

## El encargo

Escríbelo entero en el prompt del subagente; el probador no lee ficheros del proyecto.

```
Prueba: rápida | de usuario | de romper | de verificación
Producto: el resumen aprobado del hito (de acuerdo.md)
Criterios: los ✅ y 👁 de hito-N.md, y los de la tarea si es una rápida
Cómo arrancarlo: carpeta, órdenes, URL (solo localhost o 127.0.0.1) y datos de prueba;
  en la de romper, qué ficheros de datos puede dañar
Qué mirar: los casos de uso, o los hallazgos a verificar
Ya conocido o descartado: H-01 …, H-04 … (todos los de hallazgos.md que no estén abiertos)
Capturas: ~/.local/share/menairos-director/capturas/PROYECTO/AAAA-MM-DD-HHMM-PRUEBA
  (como ruta absoluta, con la fecha y la hora de ahora: una carpeta nueva en cada prueba)
```

## Clasificar

El probador propone el impacto; tú lo confirmas con la misma regla. **En la duda, el más bajo.**

| Impacto | Qué es | Qué se hace |
| --- | --- | --- |
| Alto | Un caso de uso no funciona, se pierden datos o hay un fallo de seguridad | Se corrige ya, con un test que lo reproduce |
| Medio | Va mal, pero se puede usar | Una sola corrección agrupada en la tarea «Prueba del director» |
| Bajo | Detalles, textos, casos raros, gustos | No se corrige: a la lista que Pedro elige en el cierre |

Cada hallazgo va a `hallazgos.md` con su número (`H-01`, `H-02`…), en el momento, con su commit
(`estado.md`). Avisa a Pedro de los altos al momento; de los medios y bajos, en el resumen de la
tarea.

**El repo es público.** Un hallazgo de seguridad se apunta sin explicar cómo aprovecharlo:
«H-04 · alto · seguridad, en el formulario de alta». El detalle se lo das a Pedro en la
conversación. En la tarea de corrección va solo «un test reproduce H-04 y pasa tras el
arreglo», hasta que esté corregido.

## Sin bucles

1. **Ronda 1:** la prueba, y las correcciones que salgan.
2. Tras fusionarse cada corrección, **una de verificación**, solo de lo corregido.
3. **Ronda 2**, solo si queda algo alto: otra corrección y su verificación.
4. **Nunca una tercera.** Si sigue alto, para, avisa a Pedro y déjalo en `siguiente.md`:
   decide él.

El encargo lleva siempre lo ya conocido o descartado, para que no lo repita.

## De hallazgo a trabajo

No puedes crear issues. Un hallazgo que se corrige entra en la especificación como tarea nueva,
con el mismo camino que un criterio que cambia (`menairos.md`, «Escalados»):

1. En una rama `fix/hN-hallazgos`, añade a `docs/specs/hito-N.tareas.yaml` una tarea
   `T-NN`:
   - con el criterio «un test reproduce H-xx y pasa tras el arreglo»;
   - `critica: true` (con su `motivo_critica`) solo si es de seguridad;
   - **delante** de las pendientes, porque el orquestador coge la primera lista del YAML;
   - añadida al `depende_de` de la tarea «Prueba del director».
2. `menairos spec validar`, commit, push y `gh pr create`. **Pedro fusiona**, con la orden que le
   das (`ordenes-pedro.md`).
3. `menairos spec publicar --seco` para enseñárselo, y `menairos spec publicar` con su OK (el
   diálogo te lo pide). Republicar a mitad de hito no pone la pausa.
4. `gh workflow run orquestador.yml`.

Cada tarea nueva gasta sesiones: si pasa del límite del acuerdo, pregunta antes (punto 3 de
`preguntar.md`).

## La tarea «Prueba del director»

Cada hito dirigido acaba en esta tarea. Se escribe al especificar (`arranque.md`, `menairos.md`):

```yaml
- id: T-NN
  titulo: Prueba del director
  rama: chore/hN-prueba-director
  modo: manual
  depende_de: [T-01, T-02]   # todas las demás tareas del hito
  especificacion: ["hito-N.md"]
  criterios_aceptacion:
    - "Prueba de usuario y de romper sin hallazgos altos ni medios abiertos"
```

- Es manual: el orquestador no la lanza y no gasta sesión de Menairos. Mientras siga abierta, el
  hito no se cierra solo.
- Cuando tras una fusión solo queda ella abierta, tú haces en ella la prueba de usuario y la de
  romper: `tareas-hechas` no llega hasta que Pedro la cierra. Las correcciones (los altos, y los
  medios en una sola tarea) entran como tareas nuevas, por el camino de arriba.
- Ya limpia, dale a Pedro la orden para cerrarla, con su número y su repo (`ordenes-pedro.md`),
  y el cierre arranca solo (`cierre.md`):

  ```
  gh issue close 116 -R pdromer0/proyecto
  ```

## `hallazgos.md`

En `.director/docs/director/`, el más reciente arriba en cada hito:

```
## Hito N
Rondas: 1 (verificación hecha) · 2 (sin hacer)

### H-03 · medio · De usuario
- **Caso:** …
- **Observado:** … (sin cómo aprovecharlo, si es de seguridad)
- **Estado:** abierto | en T-NN | corregido | descartado | lista de Pedro
```

En el cierre, con el primer `cierre-listo` (`cierre.md`), enséñale a Pedro la lista de los bajos
y apunta los que elija.
