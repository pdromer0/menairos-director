# menairos-director

Director de Menairos: versión de prueba para el ensayo.

Un plugin de Claude Code que convierte una sesión en el director de un proyecto hecho con
[Menairos](https://github.com/pdromer0/menairos) v3.2.1. Conversa contigo sobre la idea, acuerda
un resumen y unos niveles de autonomía, lanza Menairos y te informa. Un hook frena lo que no le
toca. Menairos no se modifica: el director solo lo usa.

## Cómo se abre

Nunca se instala: se carga solo en la sesión que lo pide, así que su hook no afecta a tus otras
sesiones.

```bash
cd ~/proyectos/MI-PROYECTO          # la carpeta del proyecto (o la que lo contendrá)
claude --plugin-dir ~/proyectos/menairos-director
```

Dentro, escribe `/menairos-director:director` (o di «sigamos»: la skill también se carga sola).

Requisitos: los de Menairos (CLI y plugin v3.2.1 instalados, `gh` con sesión abierta), `uv` con
Python 3.14, que ejecuta el hook, el vigilante y la hoja, y para el probador `npx` y el Chromium
de Playwright, una vez (unos 200 MB, en `~/.cache/ms-playwright`; no hace falta Chrome):

```bash
npx -y @playwright/mcp@0.0.88 install-browser chromium --no-shell
```

## Qué hace

- **Arranque:** discute la idea contigo y te da un resumen corto (objetivo, qué queda fuera,
  riesgos, tamaño y límite de sesiones del hito) con los niveles propuestos. El resumen lo
  apruebas tú siempre.
- **Niveles de autonomía** (alto, medio, bajo) por hito y por ámbito: especificación, stack y
  construcción. Se cambian a mitad cuando lo pidas.
- **Pregunta siempre** si algo cuesta dinero o pide una cuenta nueva, es irreversible o sale
  fuera, cambia lo acordado, abre dos productos distintos, o lleva dos intentos sin avanzar. Tu
  silencio nunca es un sí.
- **Avisa** de las decisiones importantes en el momento (qué, por qué, hasta cuándo se puede
  cambiar) y de las menores en un resumen por tarea.
- **Probador:** un subagente que usa el producto como tú, sin ver su código (el hook no le deja
  leerlo), en un navegador de móvil y otro de ordenador que solo abren `localhost`. Prueba rápida
  tras cada tarea visible, de romper en las críticas, y de usuario y de romper en la última tarea
  de cada hito, «Prueba del director», que es manual y no deja que el hito se cierre solo.
  Clasifica por impacto: lo alto se corrige ya con un test, lo medio en una corrección al final y
  lo bajo va a una lista que eliges tú. Sin bucles: como mucho dos rondas.
- **Hoja de comparación (ensayo):** en unas 10 decisiones importantes, el director apunta la suya
  antes de preguntarte, en un fork y sin que la veas; tú ves solo una huella. Después se revela y
  se compara. Vive en `~/.local/share/menairos-director/comparacion/`, fuera de los repos, y
  nota cualquier cambio. `menairos-hoja resumen` da la coincidencia, las graves equivocadas y las
  preguntas que sobraban; `menairos-hoja apagar` la apaga.
- **Estado en el repo del proyecto**, no en la conversación: la rama huérfana `director`, en el
  worktree `.director/` (excluido en `.git/info/exclude`), con `docs/director/` (acuerdo, niveles,
  decisiones y siguiente paso). Al abrirse, la skill lo lee y continúa.

- **Seguimiento:** un vigilante sin modelo (`vigilante/vigilante.py`) lee GitHub cada 5 minutos
  con `gh api` de solo lectura y despierta al director solo cuando hay novedad (escalado, PR
  retenido, cierre listo, fusiones, fallos, paradas, esperas vencidas, presupuesto). Lo detallan
  `skills/director/referencias/seguimiento.md` y la sección «Seguimiento» de abajo.

`/crear-spec` y `/validar-spec` van en la sesión del director; `/preparar-entorno`,
`/implementar`, `/sincronizar` y `/cerrar-hito N --aprobar`, en otra sesión normal: el director te
dice cuándo abrirla y qué escribir, y después comprueba el resultado.

- **El cierre:** el PR de cierre lo abre Menairos solo, con el informe. El director te guía:
  - si hace falta, tu «Request changes»;
  - las marcas y la versión en esa rama, con un solo commit tuyo;
  - los checks;
  - `aprobado-pedro` en la cabeza final;
  - `/menairos:cerrar-hito N --aprobar`.
- **Lo que te toca:** el director te lo da con la orden completa, lista para pegar: fusionar (con
  `--admin` si el repo tiene ruleset y el SHA de la cabeza en verde), `aprobado-pedro`, responder
  a un escalado o quitar la pausa.

El detalle está en `skills/director/SKILL.md` y sus referencias.

## Seguimiento

El director lanza el vigilante con Bash en segundo plano. El vigilante duerme mientras no pasa
nada y, al tener una novedad que despierta, escribe sus líneas (JSON) y termina. Claude Code
despierta entonces a la sesión, aunque esté ociosa, y el director atiende la novedad y lo vuelve a
lanzar.

- **Sin gasto en reposo:** no hay turnos con modelo mientras no pasa nada. El Monitor de Claude
  Code caduca a los 30 minutos y obligaría a rearmarlo 48 veces al día.
- **Sin repetir:** su estado va en `.git/director-vigilante/`, fuera del repo, y al reiniciarse
  sigue donde lo dejó. Lo ocurrido con la sesión cerrada se cuenta al abrirla.
- **Cortes de red:** reintenta sin inventar nada y, tras 30 minutos, avisa una vez.
- **Esperas:** al lanzar algo, el director anota en `.director/docs/director/seguimiento.json` qué
  espera, para cuándo y qué hará si no llega. A la segunda vez que vence, te avisa y no insiste.
- **Ping de cada hora:** compara lo esperado con GitHub y solo avisa si algo no cuadra.
- **Entre hitos:** con el hito cerrado (te llega al móvil), no se arma hasta que se publique el
  siguiente.
- **Presupuesto:** las sesiones del hito (las de Menairos por sus marcas, más las del director)
  frente al límite del acuerdo. Avisa al 80 % y al 100 %. La parte del gasto que es del director
  es aproximada: sale de las transcripciones locales de Claude Code a precio de lista.
- **Llamadas a la API:** unas 75–120 por hora, entre el 1,5 % y el 2,4 % del límite de `gh`.

**Avisos al móvil.** Al momento, solo lo que te toca o una parada; lo demás, en un resumen al
día (a las 21:00 por defecto). Para recibirlos:

1. Instala la app de Claude en el móvil, entra con la misma cuenta que Claude Code y permite sus
   notificaciones.
2. En la sesión del director, `/remote-control`, o en `/config`, «Enable Remote Control for all
   sessions». Hace falta haber entrado con `/login` de claude.ai, no con una clave de API.
3. En `/config`, activa «Push when Claude decides» y «Push when actions required».
4. Deja el ordenador encendido con la sesión abierta: la sesión sigue corriendo en local.

Para probarlo a mano, solo leyendo:

```bash
uv run --no-project --python 3.14 --quiet vigilante/vigilante.py --proyecto ~/proyectos/X --una-vez
```

## Los límites

El hook (`hooks/guard.py`, solo con la biblioteca estándar) revisa cada orden de Bash y de
Monitor, cada edición de fichero y las herramientas MCP de GitHub. En `gh` solo pasa una lista de
órdenes permitidas; lo que no se puede analizar, se deniega. Mira también las órdenes
encadenadas, con tuberías, con `env` u otros envoltorios delante, dentro de `bash -c`, `eval`,
`trap`, funciones, `coproc`, `script -c` o `tmux`, y las sustituciones `$(...)`.

- **Puede:** leer; commits, y push a ramas que no sean la principal; abrir PR; lanzar
  `orquestador.yml` y `repaso.yml`; `menairos spec aprobar` y `spec publicar` con tu OK (Claude
  Code te pide confirmarlo); poner `MENAIROS_PAUSA` a 1; `menairos-hoja apuntar`, solo desde un
  fork, como orden simple y sin diálogo (un diálogo enseñaría la decisión).
- **No puede:** fusionar; aprobar PR; tocar `aprobado-pedro` o `necesita-pedro`; comentar en
  issues (tampoco para responder a un escalado); quitar la pausa; cerrar hitos; etiquetas de git y
  Releases; secretos, variables, rulesets y ajustes del repo; `gh api` que no sea GET; push a la
  principal, forzado, con comodines o por otra vía que `git push`; cambiar la configuración de git
  que decide qué sube un push (alias, `include`, `push.*`, `remote.*.push`); las órdenes de `menairos` que escriben en GitHub; lanzar otro agente; ni
  editar el propio plugin o los ajustes de Claude Code.
- **El probador**, además, no puede leer el proyecto ni su copia de pruebas, ni usar git.
- **Al denegar**, te dice qué orden tienes que lanzar tú.

**Es una barrera contra descuidos, no una frontera de seguridad.** No ve lo que hacen los scripts
que se ejecutan (`bash script.sh`, `python -c …`), los alias y funciones de tu perfil de shell, ni
lo que hagan las tareas programadas o las sesiones remotas. Y la CLI de Menairos escribe en GitHub
con su propio `gh`: por eso el hook solo deja pasar sus órdenes de lectura y las locales.

## Desarrollo

```bash
uv sync
uv run ruff check . && uv run ruff format --check .
uv run pytest -q
claude plugin validate .
```

La tabla de órdenes permitidas y denegadas, con los intentos de esquivar el hook, está en
`tests/test_guard_table.py`.
