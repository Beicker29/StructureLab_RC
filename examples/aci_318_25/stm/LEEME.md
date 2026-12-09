# Regiones de bielas y tirantes, perfil aci-318-25

Modelo de bielas y tirantes generado por optimización de layout (D-184; fase F6a, D-194): ground structure, LP de
volumen mínimo, optimización geométrica y nudos en los cruces de bielas; selección automática de las barras de los
tirantes y las verificaciones del capítulo 23 del ACI 318-25 (bielas, nudos, tirantes, anclaje, ángulo, refuerzo
distribuido y cabida); despiece, cartilla y planos de los tirantes y de la malla (fase F6c, D-196). Los campos de entrada y de salida están en [docs/formatos/stm.md](../../../docs/formatos/stm.md).

| Ejemplo | Qué muestra |
| --- | --- |
| `viga_gran_altura.json` | Viga de gran altura de 3000 × 1500 × 300 mm, dos cargas sobre placas (600 y 400 kN mayoradas) y dos apoyos con placa. Con la longitud de nudo de 0.06 (D-188) el modelo es la cercha de arco y tirante de cinco barras; el tirante lleva 3 #6. Todas las verificaciones cumplen. |
| `viga_combinaciones.json` | La misma viga con dos combinaciones (1.2D + 1.6L y 1.4D): un solo LP para las dos (D-187) y las verificaciones en cada una. |

Estos archivos son **para iterar**: se pueden cambiar libremente para probar parámetros. Las pruebas, las huellas y la CI
leen solo la copia congelada de [`pruebas/`](pruebas/LEEME.md) (D-098).

## Cómo correrlo

Deja en `results/aci_318_25/stm/<ejemplo>/` el `resultado.json` y las memorias.

```console
structurelab-rc run examples/aci_318_25/stm/viga_gran_altura.json
structurelab-rc run examples/aci_318_25/stm/viga_combinaciones.json
```

El STM necesita el extra `opt` (highspy y scipy): `pip install structurelab-rc[opt]`.
