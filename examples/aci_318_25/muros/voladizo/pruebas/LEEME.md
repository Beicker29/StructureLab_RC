# Copia congelada para las pruebas

Copia de los ejemplos de la carpeta de arriba que leen las pruebas, las huellas (`tests/fingerprints.json`) y la CI
(D-098). No se usa para iterar: para probar parámetros se cambian los archivos de la carpeta de arriba. Cambia solo con
un cambio de cálculo o de formato registrado en `docs/decisions.md`, con su huella actualizada.

Cada fase del muro que cambia el resultado o la memoria cambia esta huella; el cambio queda registrado en su decisión
(D-173, D-175, D-176, D-177); los diseños `diseno_*.json` entraron con D-180. Para correrla:

```console
structurelab-rc run examples/aci_318_25/muros/voladizo/pruebas
```
