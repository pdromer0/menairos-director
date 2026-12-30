# Cómo lanzas Menairos

Las skills de Menairos solo las puede escribir Pedro (`/menairos:…`): ninguna sesión las lanza por
su cuenta. Tú le dices cuándo y qué escribir, y dónde.

## En la sesión del director

| Skill | Cuándo |
| --- | --- |
| `/menairos:crear-spec` (`--siguiente` desde el 2.º hito, `--mvp RUTA` con una demo) | Tras el acuerdo, en la carpeta del proyecto |
| `/menairos:validar-spec` | Con las ocho fases cerradas |

Al especificar, la última tarea de cada hito es la «Prueba del director» (`probador.md`). Los
criterios de aceptación y los escalados previstos, como dice `especificar.md`.

Dentro de esas skills, donde dicen que decide Pedro, manda el nivel de especificación
(`niveles.md`), y en la fase 4 el de stack:

- **Bajo:** le presentas cada bloque y escribes lo que conteste.
- **Medio:** propones las respuestas del bloque con su porqué; Pedro valida o cambia.
- **Alto:** antes del primer bloque, de 3 a 5 preguntas a Pedro. Después contestas tú los bloques
  y cierras las fases, marcando los supuestos y avisando de lo importante (`avisos.md`).

En todos los niveles:

- `preguntar.md` manda.
- **Aprobar** (`menairos spec aprobar`) y **publicar** (`menairos spec publicar`) son siempre de
  Pedro: pide su OK y, al lanzarlas, Claude Code le pide confirmarlo. `menairos spec publicar
  --seco` lo puedes lanzar tú para enseñarle qué publicaría.
- Las órdenes de Backlog que da `/validar-spec` al publicar (comentar y cerrar issues) las lanza
  Pedro.

## En otra sesión normal

Estas las frenaría el hook del director: van en una sesión de Claude Code **sin** `--plugin-dir`,
abierta en la carpeta del proyecto (`cd ~/proyectos/NOMBRE && claude`).

| Skill | Cuándo se la propones | Cómo compruebas después, leyendo |
| --- | --- | --- |
| `/menairos:preparar-entorno` | Tras aprobar la especificación del primer hito | `menairos entorno --comprobar` en verde; `gh repo view`; el milestone con `gh api repos/DUENO/REPO/milestones` |
| `/menairos:implementar N` | Una tarea local o en modo manual | `gh pr list --search "N in:body"` y `gh pr checks` |
| `/menairos:sincronizar` | Tras fusionar Pedro un PR, en local | `git fetch` y `git log --oneline origin/main -3`; `menairos estado` |
| `/menairos:cerrar-hito N --aprobar` | Tras las marcas de Pedro en el PR de cierre que abrió Menairos, su commit, los checks y `aprobado-pedro` (`cierre.md`). Sin `--aprobar`, nunca: haría otro informe | `gh pr view N --json state`; `gh release view vX.Y.Z` |

Al proponerla, dale a Pedro la orden exacta para abrir la sesión, lo que tiene que escribir y qué
mirarás tú después. Cuando vuelva, compruébalo leyendo y anota el resultado en el estado.

## Lo que lanzas tú

- `gh workflow run orquestador.yml` y `gh workflow run repaso.yml` (con `--ref` si hace falta).
  Cada vez que lanzas algo, aquí o en otra sesión, anota en el momento qué esperas, para cuándo y
  qué harás si no llega (`seguimiento.md`, «seguimiento.json»).
  La primera publicación de un hito pone la pausa: quitarla es de Pedro (su orden, en
  `ordenes-pedro.md`); después lanzas tú el orquestador.
- `gh variable set MENAIROS_PAUSA --body 1` para pausar, si algo va mal (por ejemplo, el punto 5 de
  `preguntar.md`). Avisa en el momento. Quitar la pausa nunca.
- Lecturas: `menairos estado`, `menairos siguiente`, `menairos consumo dia`, `menairos contexto N`,
  `gh pr view`, `gh run list`, `gh issue view`, `gh api` con GET.
- Commits y push a ramas que no sean la principal, y abrir PR con `gh pr create` (por ejemplo, el
  cambio de `menairos.toml` de un nivel de construcción). Fusionar, nunca: dale a Pedro la orden,
  con el SHA de la cabeza en verde (`ordenes-pedro.md`).

## Escalados

Cuando una tarea escala, la App pone `necesita-pedro` y escribe la pregunta en el issue. Léela
(`gh issue view N --comments`) y ayuda a Pedro: resume la pregunta y las opciones, y da tu
recomendación. **La respuesta es suya:** él comenta en el issue y quita `necesita-pedro` con su
cuenta, y eso despierta al orquestador. Tú no comentas ni tocas esa etiqueta. Cuando diga qué
opción elige, dale las dos órdenes, con su respuesta ya escrita (`ordenes-pedro.md`).

Con los criterios escritos como dice `especificar.md`, la respuesta no cambia ninguno. **Si aun
así la respuesta cambiaría un criterio de aceptación**, para antes de que la escriba: el revisor
del PR no ve las respuestas a los escalados (issue #218 de Menairos), así que pediría cambios que
ningún commit arregla, gastaría las dos rondas y volvería a escalar. Propón en cambio cambiar la
especificación: el criterio en `docs/specs/hito-N.tareas.yaml` (y en `hito-N.md` si hace falta),
en una rama y un PR que fusiona Pedro (`ordenes-pedro.md`), y `menairos spec publicar --seco` para
ver qué cambiaría en GitHub antes de republicar con su OK. La respuesta al escalado puede entonces
remitir al criterio nuevo, sin cambiarlo ella.
