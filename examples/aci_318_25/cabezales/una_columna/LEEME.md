# Cabezales de una columna, perfil aci-318-25

Cabezales de una columna sobre pilotes: verificación (D-138, D-141) y diseño (D-141), con las cargas de la columna o de cada pilote, declaradas o desde ETABS. Los campos de entrada y de salida están en [docs/formatos/cabezales.md](../../../../docs/formatos/cabezales.md).

| Ejemplo | Qué muestra |
| --- | --- |
| `cabezal_columna.json` | Cuatro pilotes de 400 mm bajo una columna de 500 × 500 con las fuerzas de la columna; la mala ubicación aumenta las reacciones (ΔR). Datos ilustrativos. |
| `cabezal_columna_etabs.json` | Desde `etabs/cabezales/columna/`: las reacciones del nudo 1600 de ETABS como fuerzas de la columna, y su ubicación en la planta de localización (`Joint Location.xlsx`). **Geometría, pilote, suelo y armado supuestos.** |
| `cabezal_pilotes.json` | El mismo cabezal con la acción de cada pilote sobre el cabezal, sin el peso (`reactions_include_weight: false`). Datos ilustrativos. |
| `cabezal_pilotes_etabs.json` | Desde `etabs/cabezales/pilotes/`: los pilotes 1799 y 1725 de ETABS, en la estación 0.002 m (la cabeza); la columna del cabezal se declara con `column_unique_name` (277, supuesto). **Geometría, pilote, suelo y armado supuestos; se supone que las reacciones no incluyen el peso del cabezal.** |
| `cabezal_tres_pilotes.json` | Tres pilotes de 400 mm en triángulo (lado 1200 mm) con las dos esquinas superiores recortadas (`clipped_corners`, D-141) y la columna en el centroide del grupo; fuerzas de la columna. Datos ilustrativos. |
| `cabezal_stm.json` | El cabezal de `cabezal_columna` diseñado con bielas y tirantes 3D (`method: stm`, D-200, D-201), sin malla declarada y con nivel sísmico ordinario (el STM en el sistema sismorresistente, 23.11, no está implementado): el STM propone una franja por cadena de tirantes, los tirantes verticales (las barras de la columna, con pasadores si faltan, y `pile.anchorage`) y la malla mínima de fondo; ACI 23.4.4 por dirección en lugar del cortante y flexión por secciones. Con las tres combinaciones (el sismo se invierte) el modelo es difuso y no cumple (riesgo 12, D-200). Con la columna de 500 × 500 el concreto bajo ella no resiste el sismo y no hay modelo (D-215); la copia de `pruebas/`, igual que las de los otros dos ejemplos con esta columna, lleva 600 × 600: hay modelo, pero el cabezal es bajo y no cumple. Datos ilustrativos. |
| `cabezal_stm_tres_pilotes.json` | El cabezal de `cabezal_tres_pilotes` diseñado con el STM (D-201), con nivel ordinario: franjas oblicuas por los lados del triángulo, apiladas donde se cruzan. Datos ilustrativos. |
| `cabezal_stm_escenarios.json` | El cabezal de `cabezal_stm` con el sismo en x en los dos sentidos (±EX) y un modelo de bielas y tirantes por escenario (`stm.combinations: scenarios`, D-202): cada combinación tiene su modelo y las franjas son la envolvente (un tirante en la misma posición se coloca una vez, con el mayor Ats,req). Los demás ejemplos STM declaran `joint` (un solo modelo, D-187). Datos ilustrativos. |
| `cabezal_stm_sismo.json` | El cabezal de `cabezal_stm_escenarios` con el sismo completo, columna de 700 × 700 y h = 1500 mm (D-210): la columna tira del cabezal, la compresión entra por el bloque de su sección y la tracción por la línea de las barras de la columna (12 #8, `columns[].bars`, D-213), que bastan sin pasadores, y el STM agrega una capa intermedia de franjas. Cumple todas las verificaciones. Tarda menos de 1 min. Datos ilustrativos. |
| `diseno_cabezal_columna.json` | Diseño (D-141) con las fuerzas de la columna: CP1 con las cargas de `cabezal_columna` y CP2 con las de `cabezal_tres_pilotes`; el diseño elige pilotes (L = 1200 mm, E = 500 mm), espesor, mallas, pasadores y f'c de menor costo. Precios ilustrativos. |
| `diseno_cabezal_columna_etabs.json` | Diseño (D-141) desde `etabs/cabezales/columna/`: las reacciones del nudo 1600 como fuerzas de la columna; el diseño elige pilotes de 500 mm (L = 1500 mm, E = 750 mm) y el cabezal, ubicado con `Joint Location.xlsx`. **Pilote, suelo y precios supuestos.** |
| `diseno_cabezal_pilotes.json` | Diseño (D-141) con la acción de cada pilote de `cabezal_pilotes`: arreglo declarado; se diseña solo el cabezal. Precios ilustrativos. |
| `diseno_cabezal_pilotes_etabs.json` | Diseño (D-141) desde `etabs/cabezales/pilotes/`: los pilotes 1799 y 1725 en la estación 0.002 m, arreglo declarado y borde de 900 mm; se diseña solo el cabezal. **Pilote, suelo y precios supuestos; se supone que las reacciones no incluyen el peso del cabezal.** |
| `diseno_cabezal_stm.json` | Diseño con el STM (`method: stm`, D-209): las cargas de `cabezal_stm` con el sismo moderado (el 25 % de sus cortantes y momentos) y una columna de 700 × 700, con un modelo por escenario; el diseño elige pilotes (L = 1200 mm, E = 400 mm) y espesor, y el STM de cada candidata propone su armado. El sismo completo, en `diseno_cabezal_stm_sismo`; con una columna de 500, en NSR-10 no alcanzan las bielas. Precios ilustrativos. |
| `diseno_cabezal_stm_sismo.json` | Diseño con el STM y el sismo completo (D-210), con los demás datos de `diseno_cabezal_stm`: gana la malla 2 × 2 con h = 1200 mm. Tarda unos 9 min; por eso no tiene copia en `pruebas/`, donde queda `cabezal_stm_sismo`. Precios ilustrativos. |

Estos archivos son **para iterar**: se pueden cambiar libremente para probar parámetros. Las pruebas, las huellas y la CI
leen solo la copia congelada de [`pruebas/`](pruebas/LEEME.md) (D-098). Nombres: `<tipo>.json` con las cargas
declaradas y `<tipo>_etabs.json` con las cargas de los Excel de ETABS (sus rutas, en `etabs_files`, son relativas a la
plantilla).

## Cómo correrlos

Cada ejemplo deja en `results/aci_318_25/cabezales/una_columna/<ejemplo>/` el `resultado.json`, las memorias `memoria.txt` y
`memoria.pdf` y las figuras; los diseños dejan además el `proyecto.json` diseñado y su resumen.

```console
structurelab-rc run examples/aci_318_25/cabezales/una_columna/cabezal_columna.json
structurelab-rc run examples/aci_318_25/cabezales/una_columna/cabezal_columna_etabs.json
structurelab-rc run examples/aci_318_25/cabezales/una_columna/cabezal_pilotes.json
structurelab-rc run examples/aci_318_25/cabezales/una_columna/cabezal_pilotes_etabs.json
structurelab-rc run examples/aci_318_25/cabezales/una_columna/cabezal_tres_pilotes.json
structurelab-rc run examples/aci_318_25/cabezales/una_columna/cabezal_stm.json
structurelab-rc run examples/aci_318_25/cabezales/una_columna/cabezal_stm_tres_pilotes.json
structurelab-rc run examples/aci_318_25/cabezales/una_columna/cabezal_stm_escenarios.json
structurelab-rc run examples/aci_318_25/cabezales/una_columna/cabezal_stm_sismo.json
structurelab-rc run examples/aci_318_25/cabezales/una_columna/diseno_cabezal_columna.json
structurelab-rc run examples/aci_318_25/cabezales/una_columna/diseno_cabezal_columna_etabs.json
structurelab-rc run examples/aci_318_25/cabezales/una_columna/diseno_cabezal_pilotes.json
structurelab-rc run examples/aci_318_25/cabezales/una_columna/diseno_cabezal_pilotes_etabs.json
structurelab-rc run examples/aci_318_25/cabezales/una_columna/diseno_cabezal_stm.json
structurelab-rc run examples/aci_318_25/cabezales/una_columna/diseno_cabezal_stm_sismo.json
```

Todos los de esta carpeta (salta `pruebas/`), o su copia congelada:

```console
structurelab-rc run examples/aci_318_25/cabezales/una_columna
structurelab-rc run examples/aci_318_25/cabezales/una_columna/pruebas
```
