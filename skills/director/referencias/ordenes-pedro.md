# Las órdenes de Pedro

Lo que le toca a Pedro va siempre con la orden completa y lista para pegar, en un bloque de
código.

- **Valores reales:** el número del PR o del issue, `-R DUEÑO/REPO` (el `proyecto.repo` de
  `menairos.toml`), la rama y el SHA de verdad. Sin huecos que tenga que rellenar.
- **Si falta un dato que solo él sabe** (qué opción elige, qué versión), pregúntaselo primero. La
  orden va después, ya escrita.
- **Dónde la lanza:** con `!` delante, en esta sesión, o en su terminal, en la carpeta del
  proyecto.

El hook te deniega estas órdenes a ti. No las lances, ni las reformules (`limites.md`).

## Fusionar un PR

Antes, lee tres cosas: la rama por defecto del repo (no des por hecho que es `main`), si tiene
ruleset (una lista vacía es que no) y la cabeza del PR con sus checks:

```bash
gh api repos/DUEÑO/REPO --jq .default_branch
gh api repos/DUEÑO/REPO/rules/branches/RAMA --jq length
gh pr view N -R DUEÑO/REPO --json headRefOid,statusCheckRollup
```

El SHA es el de la cabeza que tiene **los checks en verde**. Si todavía corren o alguno falla, no
hay orden todavía.

Con ruleset:

```
gh pr merge 123 -R pdromer0/proyecto --squash --admin --delete-branch --match-head-commit 4f9c2a1b7e30d5c6a8b9f0e1d2c3b4a5f6e7d8c9
```

Sin ruleset, la misma sin `--admin`:

```
gh pr merge 123 -R pdromer0/proyecto --squash --delete-branch --match-head-commit 4f9c2a1b7e30d5c6a8b9f0e1d2c3b4a5f6e7d8c9
```

**Si la cabeza cambia** (un push, una corrección, «Update branch»), la orden anterior ya no vale:
`--match-head-commit` la rechazaría. Lee otra vez la cabeza y sus checks, y dale una orden nueva.

## `aprobado-pedro`

Para un PR retenido (`retenido`) o la cabeza final del cierre (`cierre.md`). Solo cuenta para la
cabeza que hay cuando la pone. Si la etiqueta ya estaba de una cabeza anterior, primero la quita:

```
gh pr edit 123 -R pdromer0/proyecto --remove-label aprobado-pedro
gh pr edit 123 -R pdromer0/proyecto --add-label aprobado-pedro
```

## Responder a un escalado

Cuando Pedro ha dicho qué opción elige (`menairos.md`, «Escalados»), dale la orden con su
respuesta ya escrita. Primero va el comentario y después se quita la etiqueta, que es lo que
despierta al orquestador:

```
gh issue comment 115 -R pdromer0/proyecto --body 'B: «Esa hora no vale: escribe un número del 0 al 23.»'
gh issue edit 115 -R pdromer0/proyecto --remove-label necesita-pedro
```

Si escribe una respuesta suya, va tal cual. Si lleva comillas simples, en un fichero con
`--body-file`.

## Cerrar la «Prueba del director»

```
gh issue close 116 -R pdromer0/proyecto
```

## Quitar la pausa

```
gh variable delete MENAIROS_PAUSA -R pdromer0/proyecto
```

Después lanzas tú el orquestador (`menairos.md`).
