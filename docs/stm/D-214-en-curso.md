# D-214 en curso: tiempo del diseño STM del cabezal

Nota de traspaso (2026-12-22). Se borra al cerrar D-214, que todavía no está en `docs/decisions.md`.

**Condición:** solo cambia cómo se reparte el trabajo. Resultados byte a byte iguales a los de `ba780cd` y ninguna huella, oráculo
ni ejemplo distinto; si algo cambia, detenerse.

## Precisiones del usuario

- **Orden:** A) hilos internos por proceso; B) no repetir escenarios, procesos por omisión e interrumpir candidatas; C) escenarios
  en paralelo con un solo grupo de procesos, solo si tras B el diseño ACI solo pasa de 8 min. Medir después de cada bloque.
- **Muerte de un proceso:** reintentar el escenario una vez en un proceso nuevo; si vuelve a morir, terminar con el motivo. Aviso en
  el registro y prueba que mate un proceso.
- **Registros deterministas:** una candidata descartada se decide contra la ganadora final, no según si alcanzó a terminar. Los
  mismos con 1 y con varios procesos, y en dos corridas seguidas.
- **Topes de reloj** (120 s por escenario de la GO, 3600 s de la búsqueda): confirmar que la base no alcanza ninguno. Si un tope corta
  en uso real, avisarlo en el resultado.
- **Memoria máxima** con 8 procesos: medirla y dejarla en D-214.
- **Terminado:** resultados iguales y el tiempo que salga, reportado. Sin otra ronda de velocidad después de esta.

## Medidas (i7-10700, 8 núcleos físicos y 16 lógicos, 16 GB)

**A. Hilos.** HiGHS ya usaba uno. OpenBLAS abre 16 ociosos: fijarlo en uno no cambia el tiempo y baja la memoria reservada.
Una misma candidata (NSR-10, 2 × 2, h = 1200) en varios procesos a la vez:

| Procesos | Cada una, hilos libres | Cada una, un hilo | Candidatas por minuto (libres / uno) |
| --- | --- | --- | --- |
| 1 | 30 s | 30 s | 2.0 / 2.0 |
| 8 | 48 a 49 s | 49 a 50 s | 9.6 / 9.3 |
| 16 | 124 a 132 s | 131 a 140 s | 7.2 / 6.8 |

Memoria por proceso: pico de 296 MB; reservada, 845 MB con los hilos libres y 363 MB con uno.

**B. `diseno_cabezal_stm_sismo` ACI solo**, con 8 procesos, un hilo y la memoria de escenarios: la búsqueda termina a los **726 s
(12.1 min)**. Pasa de 8 min, así que se hace C.

- La frena la candidata de 2 filas desplazadas de 2 (girado), h = 1200. Se descarta por FAIL (anclaje del tirante) en todos sus
  intentos, no por costo: su cota (42.95 M) está bajo el costo de la ganadora (43.95 M). No se puede interrumpir antes sin cambiar
  el criterio.
- Se midió en una copia con una candidata por proceso y sin interrumpir las adelantadas; el tiempo es el del fin de la búsqueda, que no
  incluye esperarlas.

## Estado del código

A, B y C están escritos; ruff y mypy pasan.

- `domain/pile_cap/layouts.py`: la memoria de los modelos ya resueltos (`LayoutTask`, `Layouts`).
- `design/pile_cap/stm_pool.py`: el grupo de procesos, el reintento si uno muere y la detención de una candidata.
- `design/pile_cap/stm_search.py`: las candidatas, en hilos sobre ese grupo.
- `domain/pile_cap/stm.py`: `solve_layout` (antes `_layout`) y el aviso del tope de la GO.
- `engine.py` y `cli.py`: `run` reparte los escenarios de la verificación; por omisión, la mitad de los núcleos lógicos.
- Pruebas: `tests/test_pile_cap_stm_parallel.py` y `tests/dying_worker.py`.

## Falta

1. Correr completas `tests/test_pile_cap_stm_parallel.py`, `test_pile_cap_stm_search.py` y las demás del STM del cabezal. Hasta ahora
   pasan las 24 rápidas de las dos primeras (memoria, muerte de un proceso, detención, registros y topes). Faltan las que comparan el
   modelo y el diseño completos con uno y con varios procesos, el aviso de la muerte en el resultado y el del tope de la GO: se
   detuvieron a los pocos minutos, sin terminar.
2. Medir C: los dos `diseno_cabezal_stm_sismo`, cada uno solo, con 8 procesos, y con 6 y 10 para fijar el valor por omisión; también
   `cabezal_stm_sismo`. Anotar la memoria máxima.
3. Base: `git worktree` de `ba780cd`. Correr los mismos diseños, confirmar que ninguna GO termina por tiempo (`STOP_TIME` en
   `mechanics/stm/geometry.py`) ni la búsqueda llega a su tope, y comparar byte a byte `resultado.json`, `memoria.txt`, `proyecto.json` y
   `resumen.json`, también en los diez ejemplos STM congelados.
4. Registrar D-214 en `docs/decisions.md` y rehacer el índice; actualizar `docs/formatos/cabezales.md` (`--workers`), los tiempos de los
   LEEME de `una_columna`, la SPEC y el ROADMAP; borrar esta nota.
5. `/cierre` con la suite completa y las huellas sin regenerar.
