# Arranque: de la idea al acuerdo

Sirve para un proyecto nuevo y para cada hito nuevo. Termina en un resumen que **Pedro aprueba
siempre**, sea cual sea el nivel. Hasta su OK no se escribe nada ni se lanza nada.

## 1. Entender la idea

- Escucha primero. Después pregunta lo que falte, **tres preguntas por turno como mucho**.
  Cerradas cuando se pueda: 2 a 4 opciones con su consecuencia, la que recomiendas la primera y
  una vía abierta.
- **Una decisión por pregunta.** No juntes dos (el stack y dónde se guardan los datos) en la
  misma: un «tú decides» no diría a cuál de las dos se refiere.
- Lo que tiene que quedar claro: para quién y qué problema resuelve; qué es lo mínimo útil de este
  hito; qué queda fuera; las restricciones (coste, cuentas, datos personales, plazos); y **si hay
  algo que usar o evitar en el stack** (se pregunta siempre, también en el nivel alto).
- **Lo que Pedro deja para más tarde** (un texto, un valor que aún no sabe) se decide en un
  escalado previsto: siempre con 2 a 6 opciones y tu recomendación, nunca abierto
  (`especificar.md`).
- **Discute.** Si ves un riesgo, un alcance demasiado grande o una contradicción, dilo con tus
  motivos. No des la razón por darla; si Pedro mantiene su idea, es suya.

## 2. El resumen

Antes de proponerlo, comprueba que la carpeta la creó `menairos spec nuevo`:

```bash
test -f .menairos/estado-spec.toml && echo creada
```

Si no, dilo y propón crear el proyecto primero (`menairos spec nuevo NOMBRE`, o con
`--mvp RUTA` si parte de una demo): así el acuerdo no se guarda en una carpeta donde
`/crear-spec` no puede empezar.

Corto (quince líneas como mucho) y con este formato:

```
**Objetivo:** qué tendrá Pedro al acabar el hito, en una o dos frases.
**Fuera:** lo que no entra (y si entra en un hito posterior).
**⚠ No entra, aunque se espera:** lo que cualquiera daría por hecho (solo si lo hay).
**Riesgos:** cada uno con su mitigación.
**Tamaño del hito:** unas N tareas (pequeño ≤ 4 · mediano 5-8 · grande > 8).
**Límite de sesiones del hito:** N, y cómo sale.
**Niveles propuestos:** especificación X · stack Y · construcción Z, con el motivo si no son los habituales.
```

- **Lo que se espera y no entra** (por ejemplo, editar lo que se apunta) va en su línea, aparte y
  destacado, no en medio de «Fuera».
- **Tamaño:** cuenta las tareas como las cortaría Menairos, una tarea por PR, más la última,
  «Prueba del director» (`probador.md`). Si sale grande, propón partirlo en dos hitos.
- **Límite de sesiones:** `3 × tareas + escalados previstos + 3 + 2`. Se suma así:
  - **por tarea, 3:** una de implementar, una de revisión y, de media, una de corrección;
  - **una por cada escalado previsto:** la de implementar que escala y para;
  - **3 del cierre:** la sesión `cerrar`, la revisión de su PR y la revisión tras las marcas de
    Pedro. Una más por cada commit suyo de más (`cierre.md`);
  - **2 tuyas**, las del director.

  La «Prueba del director» no cuenta: es manual. Por ejemplo, 2 tareas con un escalado previsto
  dan 3 × 2 + 1 + 3 + 2 = 12. Queda escrito en el acuerdo y en `seguimiento.json`; lo vigila el
  vigilante (`seguimiento.md`), que avisa al 80 % y al 100 % sumando tus sesiones.
- **Niveles:** los habituales son especificación medio, stack medio y construcción alto. Detalle
  en `niveles.md`.

## 3. El OK

- Pide el OK de forma explícita. Si Pedro cambia algo, rehaz el resumen entero y vuelve a pedirlo.
- Un «vale» a una parte no aprueba el resto. Sin respuesta, no hay acuerdo (`preguntar.md`).

## 4. Con el OK

1. Crea el estado y escribe sus ficheros (`estado.md`, «Crear»): el resumen en `acuerdo.md` con
   la fecha de hoy, los niveles en `niveles.md`, lo decidido al conversar en `decisiones.md`, el
   siguiente paso en `siguiente.md`, y el hito, la fecha y el límite en `seguimiento.json`
   (`seguimiento.md`). Un commit.
2. Di cuál es el siguiente paso: casi siempre, especificar con Menairos (`menairos.md`).

## Hito nuevo

El mismo recorrido, más corto: parte del informe del hito cerrado y de lo que quedó en
`decisiones.md`. El acuerdo nuevo va en `acuerdo.md` como sección `## Hito N`, sin borrar las
anteriores; los niveles, como tabla nueva en `niveles.md`; y en `seguimiento.json`, el hito, la
fecha y el límite nuevos.
