# El estado del director

El estado vive en el repo del proyecto dirigido, no en la conversación, en un solo sitio desde el
principio:

- la rama huérfana `director`, que solo contiene `docs/director/`;
- vista en el worktree `.director/`, dentro del proyecto y excluido en `.git/info/exclude`, así que
  `git status` y `git add -A` del proyecto no lo ven;
- sin copia en `main` ni en la rama de trabajo, y **nunca en un PR**;
- con push de respaldo a `origin/director` cuando el proyecto tiene remoto.

Lo del vigilante (su cursor y su latido) no es estado del director: vive en
`.git/director-vigilante/`, fuera de todo commit (`seguimiento.md`).

**El repo será público:** nada personal ni claves en estos ficheros. Pedro es «Pedro»; nada de
correos, rutas de su máquina ni datos de terceros.

## Los ficheros

| Fichero | Qué guarda |
| --- | --- |
| `acuerdo.md` | El resumen aprobado de cada hito (`## Hito N`), con la fecha del OK |
| `niveles.md` | Los niveles por hito y ámbito, con desde cuándo valen (`niveles.md` de referencias) |
| `decisiones.md` | Una entrada por decisión, la más reciente arriba |
| `siguiente.md` | Un solo paso: el siguiente |
| `seguimiento.json` | Hito, límite de sesiones y esperas, que lee el vigilante (`seguimiento.md`) |
| `hallazgos.md` | Los hallazgos del probador, por hito (`probador.md`); se crea con el primero |

Una entrada de `decisiones.md`:

```
## AAAA-MM-DD · Título corto
- **Qué:** …
- **Por qué:** …
- **Quién:** Pedro | director
- **Peso:** importante | menor | supuesto
- **Se puede cambiar hasta:** …
```

`siguiente.md`:

```
# Siguiente paso
- **Qué:** …
- **Quién:** director | Pedro | Pedro, en otra sesión normal
- **Cómo:** la orden o la skill
- **Esperando a Pedro:** la pregunta (solo si hay una)
```

## Recuperar (al abrirte)

Desde la raíz del proyecto, en este orden; para en el primer paso que lo encuentre:

```bash
test -d .director/docs/director && echo encontrado               # 1. ya está
git worktree prune                                                # quita un worktree borrado
git branch --list director                                        # 2. rama local
git worktree add .director director
git ls-remote --heads origin director                             # 3. en el remoto
git fetch origin director
git worktree add --track -b director .director origin/director
```

Antes de cualquier `git worktree add`, la exclusión (es idempotente):

```bash
mkdir -p .git/info && { grep -qxF '/.director/' .git/info/exclude || echo '/.director/' >> .git/info/exclude; }
```

Si no está en ninguno de los tres sitios, es un proyecto nuevo: `arranque.md`.

## Crear (tras el OK del primer resumen)

El proyecto tiene que ser ya la carpeta que crea `menairos spec nuevo NOMBRE` (con `--en` si va
en otra carpeta): la carpeta, `git init`, `.menairos/estado-spec.toml` y el primer commit. Se
crea antes del resumen (`arranque.md`). Si se creó desde esta sesión, las órdenes de abajo van
con `cd NOMBRE &&` delante, y al terminar Pedro abre la sesión del director en esa carpeta.

```bash
mkdir -p .git/info && { grep -qxF '/.director/' .git/info/exclude || echo '/.director/' >> .git/info/exclude; }
git worktree add --orphan -b director .director
mkdir -p .director/docs/director
# escribe acuerdo.md, niveles.md, decisiones.md, siguiente.md y seguimiento.json
git -C .director add docs/director
git -C .director commit -m "director: acuerdo del hito 1"
```

## Cada cambio

Escribe en `.director/docs/director/` y haz commit en el momento, con un mensaje que diga qué
cambió (`director: construcción baja desde T-03`, `director: siguiente, publicar el hito`).
Siempre con `git -C .director`, nunca desde la raíz del proyecto.

Con remoto, después de cada commit, el respaldo (la primera vez con `-u`):

```bash
git -C .director push -u origin director
```

Si el push falla, sigue: el estado ya está en el commit local. Díselo a Pedro en el siguiente
aviso.
