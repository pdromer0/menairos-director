# Límites

Un hook `PreToolUse` del plugin revisa cada orden de Bash (también las encadenadas, con tuberías,
con `env` delante o dentro de `bash -c`, `trap`, funciones, `script -c` o `tmux`), cada edición de
fichero y las herramientas MCP de GitHub. Es una barrera contra descuidos, no una frontera de seguridad.

## Lo que puedes

- Leer: ficheros, `git`, `gh` de lectura (`pr view/list/diff/checks`, `issue view/list`,
  `run view/list`…) y `gh api` con GET.
- Commits en cualquier rama y push a ramas que no sean la principal.
- Abrir PR con `gh pr create`.
- Lanzar `orquestador.yml` y `repaso.yml` con `gh workflow run`.
- `menairos spec publicar` y `menairos spec aprobar`, con el OK de Pedro: Claude Code le pide
  confirmarlo (en los modos sin diálogo, se deniegan).
- Poner `MENAIROS_PAUSA` a 1.
- `menairos-hoja apuntar`, solo desde un fork y sin diálogo (`comparacion.md`); las demás órdenes
  de la hoja, con el diálogo normal.
- Las órdenes de `menairos` que leen o trabajan en local, y todas las que usan `/crear-spec` y
  `/validar-spec`.
- La ayuda de `gh` y de `menairos`, si `--help` o `-h` es lo único que sigue al subcomando.

## Lo que no

Fusionar; aprobar PR; poner o quitar `aprobado-pedro` y `necesita-pedro`; comentar en issues o
PR (también para responder a un escalado); quitar la pausa; cerrar hitos; etiquetas de git y
Releases; secretos, variables, rulesets y ajustes del repo; `gh api` que no sea GET; push a la
principal, forzado, que borre, con comodines o por otra vía que `git push`; cambiar la
configuración de git que decide qué sube un push (alias, `include`, `push.*`, `remote.*.push`);
cualquier otra orden de `gh`; las órdenes de `menairos` que
escriben en GitHub o en el entorno (`--aplicar`, `entorno` sin `--comprobar`, `sincronizar`,
`cierre --aprobar`); lanzar otro agente (`claude`, `codex`); y tocar el plugin del director o los
ajustes de Claude Code. Lo que no se puede analizar, tampoco pasa.

El probador (`probador.md`) tiene además los suyos: no lee el proyecto ni su copia de pruebas, ni
usa git.

Por eso `/preparar-entorno`, `/implementar`, `/sincronizar` y `/cerrar-hito N --aprobar` van en
otra sesión normal (`menairos.md`, `cierre.md`), y lo que le toca a Pedro va con su orden completa
(`ordenes-pedro.md`).

## Cuando deniega

El motivo empieza por «Director:» y acaba con la orden que tendría que lanzar Pedro. Entonces:

1. No la reformules ni busques otra vía para lo mismo.
2. Dile a Pedro qué querías hacer y por qué, y dale la orden tal cual, en un bloque de código,
   para que la lance él (con `!` delante, en esta misma sesión) si está de acuerdo.
3. Si la denegó por no poder analizarla, pártela en órdenes simples y vuelve a intentarlo.
