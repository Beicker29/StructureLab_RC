---
name: huellas
description: Regenera las huellas de los ejemplos de StructureLab_RC, clasifica qué cambió en cada uno (diseño, resultado, memoria con la cartilla o dibujo), muestra el diff contra una referencia de git por el mismo camino que la huella y redacta el párrafo de huellas para docs/decisions.md.
disable-model-invocation: true
argument-hint: "[patrón -k de los ejemplos] [--base <ref>]"
---

# Huellas de los ejemplos

Las huellas (`tests/fingerprints.json`, calculadas por `tests/test_fingerprints.py`) son el hash del `resultado.json`,
la memoria en texto (`memoria.txt`, que incluye la cartilla, D-125) y `<nombre>_drawing.json` de cada copia congelada
(`examples/**/pruebas/`), y en los ejemplos de diseño (`diseno_*`), también del proyecto diseñado (`proyecto.json`); sin
fecha y nunca sobre el DXF ni el PDF (CLAUDE.md). Cambian solo con un cambio registrado en `docs/decisions.md`. Esta skill hace el ciclo completo:
regenerar, clasificar, explicar y redactar.

Argumentos: `$ARGUMENTS`. Puede traer un patrón `-k` de pytest para regenerar solo algunos ejemplos (p. ej. `muro`) y
`--base <ref>` (HEAD por omisión).

## 1. Antes

- Registra la rama y el SHA de HEAD. En este PC git es el de GitHub Desktop; los scripts lo encuentran solos.
- Si las huellas actuales no pasan, corre primero
  `.\.venv\Scripts\python.exe -m pytest -q -p no:faulthandler -n auto tests/test_fingerprints.py [-k <patrón>]` y mira
  qué ejemplos fallan. Si nadie pidió cambiar un cálculo o un formato, **para** y avisa: una huella que cambia sin una
  decisión es una regresión, no algo que se actualiza.

## 2. Regenerar

Con PowerShell (la variable se borra al terminar, para que no quede activa en la sesión):

```console
$env:STRUCTURELAB_UPDATE_FINGERPRINTS = "1"
.\.venv\Scripts\python.exe -m pytest -q -p no:faulthandler -n auto tests/test_fingerprints.py -k "<patrón>"
Remove-Item Env:STRUCTURELAB_UPDATE_FINGERPRINTS
```

Sin patrón, regenera todos los ejemplos (unos 8 minutos): avisa al usuario antes, como pide CLAUDE.md para toda corrida
de más de 2 minutos, y no la encadenes con otra corrida larga sin su visto bueno. El archivo lo reescribe pytest, no la
herramienta Edit, así que el hook de protección no pide confirmación. Nunca edites `tests/fingerprints.json` a mano.

## 3. Clasificar

```console
python .claude/skills/huellas/clasificar.py --base <ref>
```

Dice, por ejemplo, si cambian el diseño (`proyecto.json`), `resultado.json`, la memoria (con la cartilla) o el dibujo,
y qué ejemplos entraron o salieron. Lo importante es el resumen: cuántos tienen el diseño distinto, cuántos
`resultado.json` distinto y cuántos solo la memoria. `resultado.json` lleva números, estados y numerales, así que un
cambio en él no siempre es numérico; y un cambio «solo en la memoria» puede ser del despiece: compruébalo en el paso 4.

## 4. Explicar

Para cada grupo de ejemplos con el mismo tipo de cambio, toma uno representativo y muestra el diff contra la
referencia:

```console
.\.venv\Scripts\python.exe .claude/skills/huellas/comparar.py <ejemplo de pruebas/> --base <ref> [--resultado]
```

El script corre la huella de cada lado por el mismo camino que `tests/test_fingerprints.py` (`_fingerprint`): los
ejemplos de diseño y de ETABS pasan por su diseño o importación, así que se compara el `proyecto.json` intermedio.

- **Solo memoria:** el script dice qué capítulos cambian. Confirma que el diff es solo texto (convenciones, notas,
  tablas nuevas) y no números. Si avisa que cambia el despiece («Despiece y cantidades»), es un cambio de la cartilla
  (cantidades, longitudes o marcas): trátalo como un cambio de cálculo. Si aparecen números distintos en la memoria sin
  que cambie `resultado.json`, investígalo antes de seguir.
- **Diseño (`proyecto.json`):** el diseño eligió otra solución; resume qué cambió (geometría, barras, separaciones).
- **`resultado.json`:** usa `--resultado` y separa lo que cambia: numerales o textos (`clause`, `note`), estados
  (PASS/FAIL) o magnitudes (qué verificación, valor antes y después).
- El script crea y borra un worktree temporal de la referencia y no toca el árbol de trabajo; si no puede borrarlo, lo
  avisa.

## 5. Redactar

Escribe el párrafo de huellas para la decisión de `docs/decisions.md` que respalda el cambio, como en D-177:

- **Huellas:** qué no cambia (p. ej. «sin sismo, los números no cambian: el resultado, la cartilla y el dibujo
  conservan su huella»), qué cambia y por qué (p. ej. «cambia la memoria de todos los muros: la convención del sismo y
  las limitaciones») y qué entra (los ejemplos nuevos, en los dos perfiles).

Muestra el párrafo y pregunta antes de pegarlo en `docs/decisions.md`. Pregunta también antes de hacer commit: CLAUDE.md
los permite solo en ramas `mejora/*` y `feature/*` (nunca en `main`), y el push, solo cuando el usuario lo pida. Los
ejemplos de diseño tardan cada uno hasta un minuto en `comparar.py`; avisa si vas a comparar varios.
