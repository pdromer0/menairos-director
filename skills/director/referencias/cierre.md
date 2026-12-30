# El cierre del hito

En el modo automático, el cierre lo abre Menairos solo:

- en cuanto Pedro cierra la «Prueba del director» (`tareas-hechas`), la sesión `cerrar` escribe
  el informe en la rama `chore/hN-cierre`;
- el publicador abre su PR, `chore: cierre del hito N`, retenido por `politica`.

**Ya hay informe y PR:** nunca propongas `/menairos:cerrar-hito N` sin `--aprobar`, porque
generaría otro informe. Tú no marcas nada, no comentas y no pones etiquetas; guías a Pedro con las
órdenes completas (`ordenes-pedro.md`).

## Cada `cierre-listo`

El vigilante avisa una vez por cabeza del PR, cuando acaban sus checks. Puede haber varias:

- la del informe;
- la de la corrección que pide un «Request changes»;
- la de las marcas de Pedro;
- la de lo que suba `--aprobar`.

Mira qué commits tiene el PR para saber en qué paso estás:

```bash
gh pr view N --json headRefOid,labels,commits --jq '{cabeza: .headRefOid, etiquetas: [.labels[].name], commits: [.commits[] | .oid[:7] + " " + .messageHeadline]}'
gh pr diff N
```

La primera vez:

1. Resume el informe: cuántas decisiones hay que revisar, cuántas 👁, las ✅ en `falla` o
   `no-ejecutada` y los ajustes propuestos.
2. Enséñale a Pedro la lista de hallazgos bajos (`probador.md`) y apunta los que elija.

Después, en este orden.

### Antes, solo si hace falta: el «Request changes»

Lo pone Pedro en el PR, nunca tú. Hace falta solo en estos casos:

| En el informe | Marca | Cuándo |
| --- | --- | --- |
| Una ✅ `no-ejecutada` | `Vn: relanzar`, `Vn: pasa` o `Vn: falla` | **Siempre**: con una sin marca, `--aprobar` se para |
| Una ✅ en `falla` | `Vn: al siguiente hito` | Solo si Pedro no la quiere en el N.1. Sin marca entra sola en el N.1: díselo |
| Un ajuste `An` | `An: acepto` | Solo para aceptar alguno. El que no cite queda rechazado |

- **Todas en un único «Request changes»**, una por línea. Prepárale el texto entero para pegar.
- **Una marca mal escrita** (un `V9` que no existe, una línea que empieza por `V` o `A` y una
  cifra y no es una marca) hace que no se aplique ninguna. La App lo comenta en el PR, y toca otro.
- **Espera a que acabe la corrección** antes del paso a): sube commits a la misma rama. Su cabeza
  traerá otro `cierre-listo`.

Si no hace falta, ve directo al paso a).

### a) Las marcas y la versión, en la rama del PR

Pedro marca en la rama del PR que ya existe, no en una nueva. En `docs/specs/hito-N/informe.md`:

- la `Versión: X.Y.Z` (la etiqueta será `vX.Y.Z`; comprueba que no existe con
  `git ls-remote --tags origin vX.Y.Z`);
- cada 👁, con `[x]` (con un matiz, `nota: …` detrás), o con `[!]` y `fallo: …`;
- si hay decisiones marcadas, cada `Veredicto:`, con `aceptada`, `corregir` o `elevar-a-adr`.

Y sube la versión del paquete a la misma, si el proyecto la tiene:

- `pyproject.toml` y `uv.lock`, con `uv version X.Y.Z`;
- o `plugin.json`, a mano.

`--aprobar` para si no coinciden.

Las órdenes, con los valores reales (aquí, del hito 5 y la versión 0.4.0), en la carpeta del
proyecto, con `!` en esta sesión o en su terminal:

```
git fetch origin
git switch chore/h5-cierre
git pull --ff-only origin chore/h5-cierre
uv version 0.4.0
```

Y que edite el informe en su editor.

### b) Commit y push de Pedro, y esperar los checks

**Todo en un solo commit:** cada commit lanza una revisión, y cada revisión gasta una sesión.

```
git add docs/specs/hito-5/informe.md pyproject.toml uv.lock
git commit -m "docs: marcas de Pedro en el informe del hito 5"
git push origin chore/h5-cierre
```

Anota una espera de los checks de esa cabeza (`seguimiento.md`). Cuando acaben, llega otro
`cierre-listo`.

### c) `aprobado-pedro` sobre la cabeza final

Con el `cierre-listo` de la cabeza que tiene las marcas, comprueba que no hay commits después.
Dale a Pedro la orden para poner `aprobado-pedro`. Si ya estaba (de una cabeza anterior), primero
la quita (`ordenes-pedro.md`).

### d) `/menairos:cerrar-hito N --aprobar`, en otra sesión normal

En una sesión sin el plugin, en la carpeta del proyecto y en la rama del PR (`menairos.md`):

```
cd ~/proyectos/NOMBRE && claude
```

Allí escribe `/menairos:cerrar-hito 5 --aprobar`: enseña lo que hará y Pedro lo confirma. Anota
una espera del PR fusionado.

**Si para:**

- **`sin-aprobacion`**: si acaba de subir los veredictos o los ADR, es lo esperado. Vuelve a c)
  con la cabeza nueva y repite d).
- **Los demás motivos**: los explica la propia skill. Ayuda a Pedro a leerlos; no los arregles tú.

Después llega `hito-cerrado` (`seguimiento.md`).

Para comprobarlo, leyendo:

```bash
gh pr view N --json state,mergedAt
gh release view vX.Y.Z
```
