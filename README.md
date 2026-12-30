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

Requisitos: los de Menairos (CLI y plugin v3.2.1 instalados, `gh` con sesión abierta) y `uv` con
Python 3.14, que ejecuta el hook.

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
- **Estado en el repo del proyecto**, no en la conversación: la rama huérfana `director`, en el
  worktree `.director/` (excluido en `.git/info/exclude`), con `docs/director/` (acuerdo, niveles,
  decisiones y siguiente paso). Al abrirse, la skill lo lee y continúa.

`/crear-spec` y `/validar-spec` van en la sesión del director; `/preparar-entorno`,
`/implementar`, `/sincronizar` y `/cerrar-hito`, en otra sesión normal: el director te dice
cuándo abrirla y qué escribir, y después comprueba el resultado.

El detalle está en `skills/director/SKILL.md` y sus referencias.

## Los límites

El hook (`hooks/guard.py`, solo con la biblioteca estándar) revisa cada orden de Bash y de
Monitor, cada edición de fichero y las herramientas MCP de GitHub. En `gh` solo pasa una lista de
órdenes permitidas; lo que no se puede analizar, se deniega. Mira también las órdenes
encadenadas, con tuberías, con `env` u otros envoltorios delante, dentro de `bash -c`, `eval`,
`trap`, funciones, `coproc`, `script -c` o `tmux`, y las sustituciones `$(...)`.

- **Puede:** leer; commits, y push a ramas que no sean la principal; abrir PR; lanzar
  `orquestador.yml` y `repaso.yml`; `menairos spec aprobar` y `spec publicar` con tu OK (Claude
  Code te pide confirmarlo); poner `MENAIROS_PAUSA` a 1.
- **No puede:** fusionar; aprobar PR; tocar `aprobado-pedro` o `necesita-pedro`; comentar en
  issues (tampoco para responder a un escalado); quitar la pausa; cerrar hitos; etiquetas de git y
  Releases; secretos, variables, rulesets y ajustes del repo; `gh api` que no sea GET; push a la
  principal, forzado, con comodines o por otra vía que `git push`; cambiar la configuración de git
  que decide qué sube un push (alias, `include`, `push.*`, `remote.*.push`); las órdenes de `menairos` que escriben en GitHub; lanzar otro agente; ni
  editar el propio plugin o los ajustes de Claude Code.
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
