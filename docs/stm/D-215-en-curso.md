# D-215 en curso: la columna entra al STM del cabezal por el bloque de compresión

Traspaso del 2026-12-23 para seguir en el otro PC. Se borra al cerrar D-215. **D-215 aún no está en `decisions.md`, y ni la suite
completa ni las huellas se han corrido con este cambio.**

## Decisiones del usuario (2026-12-23)

Reemplazan la decisión 1 de D-210 (puntos fijos de entrada).

1. Una sola regla para todas las combinaciones, sin umbrales: bloque rectangular de compresión más tracción en las barras de la
   columna, en su línea, con equilibrio exacto de P, Mx y My, también biaxial.
2. Sin tracción, el bloque tiene su resultante en la excentricidad de P. Con carga centrada es toda la sección (cuadrantes a ±c/4).
3. Los puntos del modelo son los centroides de las cuatro partes del bloque, sin punto central. El quinto punto del ejemplo E5 de
   MNL-17 existe por su pilote central.
4. Esfuerzo del bloque: φ·0.85·f'c, con φ = 0.65 del aplastamiento leído del perfil y sin √(A2/A1). Se usa el f'c del cabezal; no se
   agrega `columns[].fc`.
5. Los nudos bajo la columna se siguen verificando con su clase y el φ del capítulo 23 (Apéndice C-A en NSR-10).
6. Las barras no toman compresión. Si ningún bloque equilibra las fuerzas: FAIL «el concreto bajo la columna no resiste P y M:
   aumentar la columna o f'c».
7. El **cortante entra con el bloque**, en proporción a la compresión de cada parte y con un giro que quita la torsión. Reemplaza lo
   aprobado en el plan (partes iguales en las cuatro esquinas de las barras), que creaba tirantes diminutos dentro de la columna que
   fallaban por ángulo.
8. **Columnas de 500 a 600 mm** en los ejemplos congelados `cabezal_stm`, `cabezal_stm_escenarios` y `cabezal_stm_tres_pilotes` (dos
   perfiles), y columnas mayores en las pruebas que lo necesiten. Los ejemplos para iterar no se tocan.
9. El **anclaje de los tirantes pequeños** es la siguiente tarea del ROADMAP.

Las decisiones 7 a 9 se tomaron con una tabla que tenía la tracción mal calculada (ver «Error corregido»). **Los ejemplos congelados y
las huellas no se tocan hasta que el usuario vea la tabla corregida completa y dé el visto bueno.**

## Regla implementada

- `mechanics/compression_block.py`: el bloque es la sección recortada por una recta, con esfuerzo uniforme. Si existe un bloque con su
  centroide en la excentricidad y un esfuerzo que no pasa del límite, no hay tracción. Si no, el esfuerzo es el límite y se busca la
  menor suma de tracciones en las cuatro esquinas de la línea de barras.
- El bloque se divide en cuatro partes por las paralelas a los ejes que pasan por su centroide.
- `domain/pile_cap/column_entry.py`: `enter` arma la entrada de cada columna (`ColumnEntry`).
- `domain/pile_cap/stm.py`: `_resultants` separa las fuerzas propias de la sección de lo demás; `_bearing_checks` da el aplastamiento de
  toda columna.
- Resultado: `stm.column_entry` por caso. La memoria trae su párrafo y su tabla.
- `domain/pile_cap/checks.py`: si el STM falla sin modelo, no se revisa un armado que no existe.

### Error corregido

La carga que cierra el equilibrio del cabezal incluye el peso propio y el ajuste de reacciones (cerca de 170 y 225 kN en el ejemplo con
sismo). Sumada a P ocultaba tracción: 33 kN en vez de 176. Ahora la sección se resuelve con P, Mx y My declarados, llevados al nivel de
los nudos, y ese exceso solo se suma a la compresión.

## Citas para la decisión

- **ACI 318-25** (PDF 480 y 481):
  - 23.2.2: «Geometry of the idealized truss shall be consistent with the dimensions of the struts, ties, nodal zones, bearing areas,
    and supports.»
  - 23.2.3: «Strut-and-tie models shall be capable of transferring all factored loads to supports or adjacent B-regions.»
  - 23.2.4: «The internal forces in strut-and-tie models shall be in equilibrium with the applied loads and reactions.»
  - R23.2.1 (comentario): «(1) Define and isolate each D-region. (2) Calculate resultant forces on each D-region boundary.»
- **NSR-10** (págs. C-468 y C-469; PDF 478 y 479):
  - C-A.2.1: «El modelo de cercha debe ser capaz de transferir todas las cargas mayoradas hacia los apoyos o regiones-B adyacentes.»
  - C-A.2.2: «El modelo puntal-tensor debe estar en equilibrio con las cargas aplicadas y las reacciones.»
  - C-A.2.3: «Para determinar la geometría de la cercha, se deben considerar las dimensiones de los puntales, tensores y zonas
    nodales.»
  - C-RA.2.1, paso 2 (comentario): «Calcular las fuerzas resultantes en las fronteras de cada región-D».
- **MNL-17, ejemplo E5** (apoyo): paso 4 (PDF 252), «for simplification of calculation, assume each of the four corner forces is applied
  at 5 in. from face of column»; pasos 9 y 10 (PDF 256 y 257), T2 = 52 kip por esquina.
- Las normas no dicen cómo repartir P, M y V entre los nudos. El bloque, sus cuatro partes y el reparto del cortante van como hipótesis.

## Medidas con el error corregido

Ningún cambio entre PASS y FAIL en los diez ejemplos congelados medidos (antes → después):

| Ejemplo | Estado | Cambio |
| --- | --- | --- |
| `cabezal_stm_sismo` (los dos perfiles) | PASS | tracción de la columna 518 → 176 kN; tirante inferior 538 → 495 kN; acero 471.7 → 427.8 kg |
| `diseno_cabezal_stm` ACI | PASS | h 1200 mm, acero y costo iguales; tirante inferior 722 → 672 kN |
| `diseno_cabezal_stm` NSR-10 | PASS | h 1200 → 1500 mm; acero 360.4 → 373.5 kg; costo +2.2 % (una biela estaba al 99.8 %) |
| `cabezal_stm`, `_escenarios` y `_tres_pilotes` (columna de 500, los dos perfiles) | FAIL → FAIL | ahora falla porque el concreto no resiste 1.2D+L±EX |

**Sin medir con la corrección:**

- Los tres ejemplos de la última fila con columna de 600. Solo se comprobó que la sección resiste; falta el cabezal completo.
- `diseno_cabezal_stm_sismo` en los dos perfiles (unos 9 min ACI y 6 min NSR-10). Las cifras anteriores a la corrección no sirven.

## Estado de las pruebas

- Con la corrección pasan ruff, mypy, lint-imports, `tests/test_compression_block.py` (44) y las 27 rápidas de
  `tests/test_pile_cap_stm_tension.py`. Faltan sus 16 lentas.
- Las pruebas del STM del cabezal se corrieron **antes** de la corrección: 44 fallan, 123 pasan y 2 omitidas (14 min). Hay que
  repetirlas. De las 44:
  - 37 tenían columnas que no resistían. Varias son solo de gravedad y pueden pasar ahora.
  - 4 dependen de la regla de D-210: `test_the_full_seismic_case…`, `test_every_horizontal_tie…`, `test_the_layer_level…` y
    `test_the_column_bars_suffice_without_dowels[nsr]`.
  - 3 fallan por el anclaje de tirantes pequeños: `test_small_dowels_pass…` (2) y `test_when_the_column_bars_do_not_develop…`.
- En `tests/test_pile_cap_stm_tension.py` ya se reemplazaron las pruebas de la regla de D-210 por las de D-215.

## Pasos que faltan

1. Medir lo que falta. Copiar los tres ejemplos fuera de `pruebas/` con la columna de 600 y correrlos con `structurelab-rc run`, igual
   que los dos diseños con sismo. El «antes» sale del commit `07cc3c1`.
2. Mostrar al usuario la tabla corregida completa y **esperar su visto bueno**.
3. Repetir las pruebas del STM del cabezal y ajustar solo las que dependen de una columna pequeña o de la regla de D-210, reportando
   cada una.
4. Con el visto bueno: ejemplos congelados a 600; D-215 en `decisions.md` y su índice; `docs/stm/SPEC.md` (línea 89); ROADMAP;
   `docs/formatos/cabezales.md` (líneas 141 y 157 a 165, y el campo `stm.column_entry`); las hipótesis de la memoria
   (`_CAP_STM_CONVENTIONS`).
5. Retirar el oráculo de la regla anterior, que ya nadie usa: `tests/oracles/derive_pile_cap_column_points.py` y
   `tests/oracles/mechanics/pile_cap_column_points.json` (congelado).
6. Huellas en serie, `/cierre`, borrar este documento y commit.

## Siguiente tarea: anclaje de los tirantes pequeños

Los tirantes verticales sobre los pilotes llevan de 0.3 a 17 kN y se les exige la longitud de anclaje completa: 210 mm, con 1 a 46 mm
disponibles (medido antes de la corrección). Falta revisar qué permite cada norma cuando la barra trabaja muy por debajo de su capacidad.
