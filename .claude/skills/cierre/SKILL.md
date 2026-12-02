---
name: cierre
description: Cierra una tarea de StructureLab_RC como exige CLAUDE.md. Corre pytest en paralelo (con las huellas), ruff, mypy y lint-imports, y entrega el reporte de cierre con cambios, pruebas reales, diferencias numéricas, riesgos y pendientes.
disable-model-invocation: true
---

# Cierre de una tarea

Cierra la tarea en curso con los controles y el reporte que exige CLAUDE.md («Antes de cerrar» y «Cerrar cada tarea
con»). No hace commit ni push: eso requiere autorización aparte.

## 1. Estado

Registra la rama, el SHA de HEAD y los cambios locales (`git status --short`, `git diff --stat` y los archivos sin
versionar). En este PC `git` no está en el PATH: usa el de GitHub Desktop
(`%LOCALAPPDATA%\GitHubDesktop\app-<versión>\resources\app\git\cmd\git.exe`, la carpeta `app-*` más reciente).

## 2. Controles

Desde la raíz del repo, con el entorno del proyecto (`.venv`):

1. **pytest** en paralelo (D-124), **en segundo plano**, porque tarda unos 12 minutos. Incluye las huellas
   (`tests/test_fingerprints.py`):

   ```console
   .\.venv\Scripts\python.exe -m pytest -q -p no:faulthandler -n auto
   ```

   `-p no:faulthandler` evita el ruido de «Windows fatal exception: access violation» del Python de la Store. No es
   un fallo.
2. Mientras corre pytest, en primer plano:

   ```console
   .\.venv\Scripts\ruff.exe check .
   .\.venv\Scripts\mypy.exe
   .\.venv\Scripts\lint-imports.exe
   ```

3. Espera la notificación de pytest; no la consultes en bucle. Toma la línea de resumen (`N passed, M skipped`) y, si
   algo falla, el nombre y el error de cada prueba.

Si un control falla, no lo escondas ni lo «arregles» cambiando valores de referencia (CLAUDE.md). Repórtalo tal cual
en el reporte y propón la corrección.

## 3. Diferencias numéricas

- **Huellas:** `git diff -U0 -- tests/fingerprints.json`. Para cada ejemplo, di qué cambió: `resultado.json` (números),
  `memoria.txt` (texto o números de la memoria), la cartilla o `<nombre>_drawing.json`. Si solo cambia la memoria,
  dilo explícitamente.
- **Copias congeladas:** si cambió algo en `examples/**/pruebas/` o en `tests/oracles/**/*.json`, nómbralo y cita la
  decisión de `docs/decisions.md` que lo registra. Si no hay una, es un pendiente.
- **Sin diferencias:** si no cambiaron cálculos, dilo en una línea.

## 4. Reporte

En español, con estas cinco secciones y en este orden, cortas y concretas:

- **Cambios:** qué se hizo, por archivo o por módulo, y la decisión de `docs/decisions.md` que lo respalda.
- **Pruebas:** cada comando real que corriste y su resultado literal (por ejemplo `1861 passed, 6 skipped`, «All checks
  passed!», «Success: no issues found in N source files», «Contracts: 3 kept, 0 broken»).
- **Diferencias numéricas:** las de la sección 3.
- **Riesgos:** lo que puede fallar o lo que se decidió sin respaldo normativo inequívoco.
- **Pendientes:** lo que queda, con la referencia a la hoja de ruta (`docs/ROADMAP.md`) si corresponde.

Termina preguntando si hace commit, porque CLAUDE.md dice «Sin commit ni push salvo autorización».
