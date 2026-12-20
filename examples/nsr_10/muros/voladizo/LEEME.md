# Muro de contención en voladizo, perfil nsr-10

Muro de contención en voladizo (D-173, fase A; D-176, fase A2: talud, sobrecarga, pantalla variable, muro sin puntera y
llave de cortante): se verifican el empuje, la estabilidad, las presiones, la pantalla y la base (talón, puntera, llave,
longitudinal y desarrollo), con su memoria de cálculo, su despiece y su dibujo. Con la NSR-10 el
ejemplo da FAIL solo por el refuerzo horizontal de la pantalla (C.14.3.3: fy = 413.7 MPa < 420, cuantía 0.0025). Los
campos de entrada y de salida están en [docs/formatos/muros.md](../../../../docs/formatos/muros.md).

| Ejemplo | Qué muestra |
| --- | --- |
| `muro_voladizo.json` | El ejemplo 2 del manual ACI MNL-17(21), capítulo 12, pasado a SI: relleno horizontal de 15 ft sobre el terreno final y 3 ft bajo él, pantalla de 15 in, base de 24 in, puntera de 2 ft 6 in y talón de 5 ft 6 in; empuje activo de Rankine; un caso de servicio y uno mayorado (1.2D + 1.6H, con el relleno del talón a 1.6, como el manual). |
| `muro_talud.json` | El ejemplo 3 del manual en SI: relleno inclinado 10° (talud infinito), pantalla de 15 in, base de 18 in, puntera de 2 ft 3 in y talón de 4 ft 9 in. Rankine con el Ka del talud (Chu con θ = 0) y no con el de relleno horizontal del manual (D-173), así que el empuje es mayor: no cumple el deslizamiento (FS 1.46 < 1.5). Talón corto: Chu sobre AC. |
| `muro_sobrecarga.json` | El ejemplo 4 del manual en SI: sobrecarga de 360 psf (17.24 kPa) sobre relleno horizontal, pantalla de 12 in, base de 15 in, puntera de 2 ft 3 in y talón de 4 ft. N = 135.1 kN/m, Mr = 189.3 kN·m/m y Mo = 65.4 kN·m/m, como el manual (9257 lb, 42 545 y 14 693 ft·lb). La sobrecarga empuja y pesa sobre el talón con sus factores (D-176). Las longitudinales de la base (N.° 5 c/300) son supuestas. El gancho de 180° de la corona de las verticales N.° 7 no cabe: su U de la cartilla (.25) es mayor que .3048 − 2 × .0508 = .203 (D-207). |
| `muro_llave.json` | El ejemplo 5 del manual en SI: sobrecarga de 330 psf y llave de cortante de 20 × 15 in a 3 ft del borde de la puntera, con Kp = 3.69 y μ' = 0.7 delante de la llave. N = 180.7 kN/m (el manual, 176.1, sin el peso de la llave); FS al deslizamiento 1.65 (manual 1.61). La llave se verifica como voladizo bajo la pasiva. Las barras superiores del talón (N.° 9 rectas) no se desarrollan a cada lado de la pantalla (1008 > 991 mm): el ℓd del ACI 318-25 es mayor que el del 318-19 del manual. |
| `muro_lindero.json` | El ejemplo 6 del manual en SI: muro en el lindero, sin puntera (D-176); pantalla de 10 in, base de 15 in y talón de 4 ft 10 in. N = 110.7 kN/m, FS 3.34 y 1.69, q = 125.2 y 2.9 kPa (manual: 7587 lb, 3.3, 1.69, 2612 y 64 psf). Las barras superiores del talón no se desarrollan en la pantalla sin puntera (236 > 178 mm): el manual lo resuelve con un detalle especial de la unión. Tampoco caben los ganchos de 180° de la corona (U de .20 en .152) ni los de 90° de las barras superiores de la base (L de .30 en .229), D-207. |
| `muro_pantalla_variable.json` | El ejemplo 13.1 de Das (2016): pantalla de 0.7 m en la base y 0.5 m en la corona con la cara exterior inclinada, relleno inclinado 10°, puntera de 0.7 m y talón de 2.6 m. N = 470.4 kN/m y q = 189.1 y 46.1 kPa, como Das (470.42, 189.2 y 45.9); Das usa Rankine sobre AB y aquí, con talón corto, Chu sobre AC (D-173), así que el FS al volcamiento es 3.12 (Das 2.98). El refuerzo, qa y μ son supuestos. |
| `muro_sismo.json` | Sismo pseudoestático (D-177): el muro de `muro_voladizo.json` con kh = 0.20 y kv = 0.10 declarados (construcción: 0.10 y 0.05), FS seudoestáticos de 1.05 y 2.00 y contacto mínimo de 0.75 (e/B ≤ 1/4; NSR-10, tabla H.6.9-1) y qa × 1.33, y las nueve situaciones de servicio y mayoradas: la estática, el escenario 1 (inercias hacia afuera, 1.2D + 1.6H + 1.0E) y el escenario 2 (hacia el relleno, 0.9D + 0.9H + 1.0E) con kv arriba y abajo, y la construcción sin relleno en los cuatro sentidos. El muro del manual, sin diseño sísmico, no cumple el escenario 1 (presión, contacto, deslizamiento, volcamiento y flexión de la pantalla). En el escenario 2 el talón pasa a corto (η_s > θ_v) y el empuje va sobre AC. En la construcción mayorada sin relleno el talón queda con el momento invertido y se revisa con las barras inferiores (D-181): cumple. |

Estos archivos son **para iterar**: se pueden cambiar libremente para probar parámetros. Las pruebas, las huellas y la CI
leen solo la copia congelada de [`pruebas/`](pruebas/LEEME.md) (D-098).

## Cómo correrlo

Deja en `results/nsr_10/muros/voladizo/muro_voladizo/` el `resultado.json` y las memorias.

```console
structurelab-rc run examples/nsr_10/muros/voladizo/muro_voladizo.json
structurelab-rc run examples/nsr_10/muros/voladizo/muro_talud.json
structurelab-rc run examples/nsr_10/muros/voladizo/muro_sobrecarga.json
structurelab-rc run examples/nsr_10/muros/voladizo/muro_llave.json
structurelab-rc run examples/nsr_10/muros/voladizo/muro_lindero.json
structurelab-rc run examples/nsr_10/muros/voladizo/muro_pantalla_variable.json
structurelab-rc run examples/nsr_10/muros/voladizo/muro_sismo.json
structurelab-rc run examples/nsr_10/muros/voladizo/diseno_muro_voladizo.json
structurelab-rc run examples/nsr_10/muros/voladizo/diseno_muro_sismo.json
```

Diseño (D-180, etapa B1): `diseno_muro_voladizo.json` y `diseno_muro_sismo.json`, los mismos de ACI 318-25. Buscan la
puntera, el talón, los espesores y el refuerzo de menor costo y dejan `proyecto.json` (que además se verifica) y
`resumen.json`. El de sismo lleva las nueve situaciones, también la construcción sin relleno con el talón invertido
(D-181). Con la NSR-10 la geometría que gana es la misma que con ACI (f'c 21 MPa; puntera de 600,
talón de 1600, pantalla de 350 y base de 400 mm sin sismo; 800, 2000, 400 y 400 mm con sismo; la pantalla la fija la U
de la corona, D-207).

Con la NSR-10, el analista garantiza lo que la aplicación no verifica (D-177): el deslizamiento sin la pasiva frente al
pie (H.6.7(b), no declarar `passive_coefficient`), los mínimos de la tabla H.6.9-1 (datos de `retaining_soil`) y kh y kv
según H.5.2.5.

Con la NSR-10, el refuerzo horizontal de la pantalla de los ejemplos del manual no cumple C.14.3.3: fy = 413.7 MPa
(60 ksi) es menor que 420, así que la cuantía es 0.0025 y no 0.0020 (D-173).
