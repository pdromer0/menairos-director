# Seguimiento: el vigilante

Que ningún proyecto se quede parado sin que nadie se entere, sin gastar cuota mientras no pasa
nada.

## Qué es

`vigilante/vigilante.py`, del plugin: un programa **sin modelo** que lee GitHub cada 5 minutos con
`gh api` de solo lectura. Cuando hay algo que te despierta, escribe sus líneas y **termina**.

- Lo lanzas con Bash **en segundo plano** (`run_in_background`), con la orden de `SKILL.md`.
- Mientras no pasa nada, no hay turnos. Al terminar, Claude Code te despierta con lo que
  escribió, aunque la sesión esté ociosa.
- Su estado vive en `.git/director-vigilante/`, fuera del repo y de `.director/`. Por eso no
  repite novedades al relanzarlo, y lo ocurrido con la sesión cerrada sale al volver.
- Solo cree comentarios de la App de Menairos con su marca en la primera línea. Nunca te pasa
  texto del modelo: el `texto` de cada línea lo escribe él con frases fijas. Para el detalle, lee
  el issue o el PR.
- Un corte de red no lo mata ni inventa nada: reintenta y, tras 30 minutos, avisa una vez.

## Cuándo se arma

- **Desde que se publica la especificación del hito**, con `seguimiento.json` escrito. Antes no
  hay nada que vigilar.
- **Al abrirte**, como dice `SKILL.md`: primero `--una-vez` en primer plano, para contar lo
  ocurrido, y después el bucle en segundo plano. La primera vez, mira también el control remoto
  («Avisos al móvil»).
- **Cada vez que termina**, en el mismo turno en que lo atiendes. Es la regla que más importa:
  un vigilante sin relanzar es un proyecto sin vigilar.
- **La excepción: entre un hito cerrado y la publicación del siguiente no se arma.** Ni tras
  `hito-cerrado`, ni al arrancar, ni al retomar: no hay nada que vigilar. Díselo a Pedro una vez.
  El hito de `seguimiento.json` está cerrado si su PR de cierre está fusionado:

  ```bash
  gh pr list --state merged --head chore/hN-cierre --json number,mergedAt
  ```

  Con el siguiente hito publicado (y `seguimiento.json` al día, `arranque.md`), se vuelve a armar.

## Cuando termina

| Cómo acaba | Qué haces |
| --- | --- |
| Código 0, con líneas | Atiende cada línea (tabla de abajo) y relánzalo |
| Código 0 sin líneas, u otro código (por ejemplo, 143: lo mataron) | Relánzalo una vez. Si vuelve a morir en menos de 10 minutos, avisa a Pedro con un push y no insistas |
| 2 | `seguimiento.json` falta o no vale: la línea dice qué. Arréglalo y relánzalo |
| 3 | Ya hay otro vigilante (otra sesión del director abierta en el proyecto): no lances otro y díselo a Pedro |
| 4 (solo `--una-vez`) | GitHub no responde: dilo y arma el bucle igualmente, que avisará si sigue así |

**Red de seguridad:** si en un turno ves que `.git/director-vigilante/latido` tiene más de
15 minutos, el vigilante no está vivo: relánzalo.

## Las líneas

Cada línea es un JSON con estos campos:

- `novedad`;
- `despierta`;
- `aviso`, que vale `ya` o `resumen`;
- `texto`, corto y sin Markdown;
- los datos: `issue`, `pr`, `tarea`, `url`, `vez`, `motivo`, `codigo`…

**Al móvil:**

- Con `aviso: ya`, manda en el momento un `PushNotification` con el `texto`.
- Con `resumen`, nada: entra en el resumen del día.
- Las que llegan con `despierta: false` se acumularon desde el último despertar (PR abierto,
  intento fallido, pausa). Solo anótalas si cambian algo.

| Novedad | Qué haces |
| --- | --- |
| `escalado`, `recordatorio` | Lee la pregunta (`gh issue view N --comments`) y ayuda a Pedro como dice `menairos.md`, «Escalados». La respuesta es suya |
| `retenido` | El PR espera `aprobado-pedro` (lo retiene `politica`). Dile qué PR es, por qué lo retiene y, si le parece bien, su orden (`ordenes-pedro.md`) |
| `cierre-listo` | Una cabeza del PR de cierre con sus checks hechos. Guía a Pedro por el paso que toque de `cierre.md`. Nunca `/menairos:cerrar-hito N` sin `--aprobar`: el informe ya está |
| `tarea-fusionada` | Marca como `cumplida` la espera que la esperaba y pon al día `siguiente.md` si cambia. En el momento, la prueba rápida si la tarea tiene algo visible, y la de romper si es `critica` (`probador.md`). Si solo queda abierta la «Prueba del director», toca hacerla |
| `tareas-hechas` | Salta cuando Pedro cierra la «Prueba del director», no antes. Menairos lanza solo el cierre, y su PR lo abre la App: anota una espera del PR de cierre (`cierre.md`) |
| `hito-cerrado` | Push con el `texto` y, si sigue puesta, la pausa. Anótalo en el estado y propón el hito nuevo (`arranque.md`). El vigilante no se relanza hasta publicarlo (arriba) |
| `orquestador-sin-recuperar` | Falló el orquestador y en 10 minutos no se relanzó ni escaló nada. Mira `gh run view ID --log-failed` y la issue. Si te toca, actúa; si no, va en el resumen. Sin push |
| `repaso-fallido` (despierta) | Hay una sesión fallida que nadie recoge hasta el siguiente cron. Lanza `gh workflow run repaso.yml` **una vez** y anota una espera de 15 minutos con su `tarea`. Si vence otra vez, la `vez` 2 va al móvil |
| `intento-fallido` con `cuota-agotada` o `sin-arrancar` | Push. Si es la cuota, `preguntar.md` punto 5. Si es `sin-arrancar`, la credencial de la sesión caducó, y la renueva Pedro |
| `aviso-menairos` | Lee el aviso en la issue de seguimiento (`codigo`: `parado`, `local`, `credencial`, `presupuesto`…) y dile a Pedro lo que pida |
| `parada` | Compáralo con `menairos siguiente` y `gh run list`. Si relanzar te toca a ti, hazlo y anota una espera; si no, explícale a Pedro qué falta |
| `espera-vencida` | En la `vez` 1, haz lo de `si_no` y pon un `para` nuevo. En la `vez` 2, avisa a Pedro, pon `estado: avisada` y no insistas |
| `presupuesto` (80) | Push con las cifras (sesiones de Menairos y tuyas frente al límite) |
| `presupuesto` (100) | Lo empezado termina y no se lanza nada nuevo: pon la pausa (abajo), avisa y pregunta (`preguntar.md` punto 5) |
| `pausa-ilegible` | Push: `MENAIROS_PAUSA` tiene un valor que no es `1`, y Menairos lo trata como pausa |
| `sin-conexion`, `conexion-recuperada` | Nada que hacer: sigue armado. `gh-sin-sesion` va al móvil: Pedro tiene que entrar en `gh` |
| `gasto-director` | Ponlo en el resumen: pasas del 25 % del gasto del hito |
| `resumen-dia` | Un solo push con el `texto` |
| `linea-base` | Primer arranque: cuéntaselo a Pedro. Si trae algo esperando, va al móvil |
| `seguimiento-ilegible` | Arregla `seguimiento.json` como dice el `texto` |

La pausa, si toca ponerla:

```bash
gh variable set MENAIROS_PAUSA --body 1
```

Qué hace la pausa (manual de Menairos, «La pausa del modo automático»):

- **Lo empezado termina:** `ci`, la revisión, `politica`, la fusión de un PR abierto con sus
  correcciones y el cierre siguen.
- **Solo esperan** las sesiones nuevas de `implementar`, la corrección que se debe tras responder
  a un escalado y las recuperaciones (con ellas, la red de seguridad de la fusión).
- **No es un freno de emergencia.** Para que no se fusione nada, Pedro desactiva los workflows o
  suspende la App.

Díselo a Pedro al ponerla, con la orden para quitarla cuando quiera (`ordenes-pedro.md`).

## seguimiento.json

En `.director/docs/director/`, con commit como el resto del estado (`estado.md`).

- **Lo creas con el OK del acuerdo**, con `hito`, `desde` (la fecha del OK) y `limite_sesiones`.
- **En cada hito nuevo**, cambias esos tres campos y vacías `esperas`.

```json
{
  "version": 1,
  "hito": 2,
  "desde": "2026-12-30",
  "limite_sesiones": 14,
  "resumen_diario": "21:00",
  "esperas": [
    {
      "id": "orq-T-03",
      "que": "PR de T-03",
      "para": "2026-12-30T18:00:00Z",
      "si_no": "mirar gh run list del orquestador y relanzarlo",
      "estado": "activa",
      "tarea": "T-03"
    }
  ]
}
```

**Una espera por cada cosa que lanzas** (el orquestador, el repaso, una skill en otra sesión),
en el momento:

- **qué** esperas;
- **para cuándo**: en UTC, con la `Z`. Lo que suele tardar, con margen: una tarea, 1 h 30 min;
  el repaso, 15 min; una skill de Pedro, lo que te diga él;
- **qué harás si no llega**;
- **`tarea`**, si la hay: así el ping no la cuenta como parada mientras esperas.

Cuando llega lo esperado, pon `estado: cumplida`. Tras la segunda vez que vence, `avisada`. Nunca
borres una espera: así queda la historia.

```bash
git -C .director add docs/director/seguimiento.json
git -C .director commit -m "director: espera del PR de T-03"
```

## El ping de cada hora

Lo hace el vigilante, sin modelo. Solo escribe `parada` si algo no cuadra y sigue sin cuadrar
10 minutos después:

- una tarea `en-curso` sin PR abierto y cuya ejecución ya no vive;
- tareas listas, sin pausa y sin nada en marcha.

No cuenta como parada lo que está en su ventana de recuperación ni lo que tiene una espera
activa.

## Presupuesto

- **El límite**: `limite_sesiones` del acuerdo (`arranque.md`).
- **La cuenta**:
  - las sesiones de Menairos del hito, por sus marcas (las mismas que la columna «Sesiones» de
    su issue de seguimiento);
  - **más** tus sesiones, las de Claude Code en esta carpeta que cargaron el plugin.
- **Los avisos**: llegan al 80 % y al 100 %, una sola vez cada uno.
- **Las cifras al momento** salen con `--resumen` (la orden de `SKILL.md`):
  - las sesiones;
  - la parte del gasto que es tuya (`parte_director`, con el objetivo de quedar en el 25 % como
    mucho).

**Tu parte es una aproximación, y así se dice siempre:**

- lo de Menairos sale de sus comentarios de métricas, que son exactos;
- lo tuyo sale de las transcripciones locales de Claude Code, que tienen un formato interno que
  cambia entre versiones;
- los dos se ponderan con el precio de lista de cada modelo, que no es la cuota de Max.

## Avisos al móvil

- **Al momento**, solo lo que toca a Pedro o una parada (`aviso: ya`).
- **El resto**, en el resumen del día (`resumen_diario`, por defecto a las 21:00 en hora local).
  Si no pasó nada, no hay resumen.
- **Si Pedro está delante del terminal**, `PushNotification` no lo manda: es lo esperado.

**El control remoto, al armar el vigilante por primera vez en la sesión.** Claude Code
(2.1.199 o posterior) solo pone esta variable mientras está conectado:

```bash
test -n "$CLAUDE_CODE_BRIDGE_SESSION_ID" && echo conectado || echo sin-control-remoto
```

Si no lo está, díselo a Pedro una vez, con el paso 2 de abajo: sin él, los avisos se quedan en
el terminal. No lo repitas en cada aviso ni al relanzar.

**Lo que tiene que hacer Pedro una vez** (también está en el README):

1. Instalar la app de Claude en el móvil, entrar con la misma cuenta que Claude Code y permitir
   sus notificaciones.
2. En la sesión del director, `/remote-control`, o en `/config`, activar «Enable Remote Control
   for all sessions». Hace falta haber entrado con `/login` de claude.ai, no con una clave de
   API.
3. En `/config`, activar «Push when Claude decides» (tus avisos) y «Push when actions required»
   (por ejemplo, los diálogos de `spec aprobar` y `spec publicar`).
4. Dejar el ordenador encendido con la sesión abierta: la sesión sigue corriendo en local.
