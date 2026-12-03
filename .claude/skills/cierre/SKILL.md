---
name: cierre
description: Cierra una tarea de StructureLab_RC como exige CLAUDE.md. Corre pytest en paralelo (con las huellas), ruff, mypy y lint-imports, y entrega el reporte de cierre con cambios, pruebas reales, diferencias numéricas, riesgos y pendientes.
disable-model-invocation: true
---

# Cierre de una tarea

Cierra la tarea en curso con los controles y el reporte que exige CLAUDE.md («Cómo correr las pruebas» y «Flujo de
trabajo»). No hace commit ni push por su cuenta: al final pregunta.

## 1. Estado

Registra la rama, el SHA de HEAD y los cambios locales (`git status --short`, `git diff --stat` y los archivos sin
versionar). En este PC `git` no está en el PATH: usa el de GitHub Desktop
(`%LOCALAPPDATA%\GitHubDesktop\app-<versión>\resources\app\git\cmd\git.exe`, la carpeta `app-*` más reciente).

## 2. Controles

Desde la raíz del repo, con el entorno del proyecto (`.venv`, instalado con `pip install -e ".[dev,pdf,opt,cad]"`: sin
`cad`, las pruebas del DXF se omiten en silencio).

1. **Avisa al usuario antes de lanzar la suite completa** (unos 12 minutos), como pide CLAUDE.md para toda corrida de más
   de 2 minutos, salvo que ya la haya autorizado. Si la tarea ya corrió la suite sin cambios posteriores, no la repitas.
2. **pytest** en paralelo (D-124), **en segundo plano**. Incluye las huellas (`tests/test_fingerprints.py`); `-rs` lista
   las omitidas:

   ```console
   .\.venv\Scripts\python.exe -m pytest -q -rs -p no:faulthandler -n auto
   ```

   `-p no:faulthandler` evita el ruido de «Windows fatal exception: access violation» del Python de la Store. No es
   un fallo. Las omitidas esperadas son las de la plantilla DL-NET con licencia (D-133); cualquier otra, repórtala.
3. Mientras corre pytest, en primer plano:

   ```console
   .\.venv\Scripts\ruff.exe check .
   .\.venv\Scripts\mypy.exe
   .\.venv\Scripts\lint-imports.exe
   ```

4. Espera la notificación de pytest; no la consultes en bucle. Toma la línea de resumen y, si algo falla, el nombre y el
   error de cada prueba.

Si un control falla, no lo escondas ni lo «arregles» cambiando valores de referencia (CLAUDE.md). Repórtalo tal cual
en el reporte y propón la corrección.

## 3. Diferencias numéricas

- **Huellas:** `python .claude/skills/huellas/clasificar.py --base <ref>` (contra `main` o el commit de partida). Para
  cada ejemplo dice qué cambió: el diseño (`proyecto.json`), `resultado.json`, la memoria (que incluye la cartilla,
  D-125) o el dibujo. Si cambia la memoria o el diseño, explícalo con `/huellas` (paso «Explicar»).
- **Copias congeladas:** si cambió algo en `examples/**/pruebas/` o en `tests/oracles/**/*.json`, nómbralo y cita la
  decisión de `docs/decisions.md` que lo registra. Si no hay una, es un pendiente.
- **Sin diferencias:** si no cambiaron cálculos, dilo en una línea.

## 4. Reporte

En español, con estas cinco secciones y en este orden, cortas y concretas:

- **Cambios:** qué se hizo, por archivo o por módulo, y la decisión de `docs/decisions.md` que lo respalda.
- **Pruebas:** cada comando real que corriste y su resultado literal (la línea de resumen de pytest, «All checks
  passed!», «Success: no issues found in N source files», «Contracts: N kept, 0 broken»).
- **Diferencias numéricas:** las de la sección 3.
- **Riesgos:** lo que puede fallar o lo que se decidió sin respaldo normativo inequívoco.
- **Pendientes:** lo que queda, con la referencia a la hoja de ruta (`docs/ROADMAP.md`) si corresponde.

Termina preguntando si hace commit: CLAUDE.md permite commits solo en ramas `mejora/*` y `feature/*` (nunca en `main`),
y el push, solo cuando el usuario lo pida.
