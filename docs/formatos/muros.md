# Formato de muros de contención

Muro de contención en voladizo (D-173). En construcción: la fase A (verificación del muro declarado) avanza por etapas;
hoy están la entrada y su validación. Las verificaciones, la salida y la memoria se documentan al implementarse.

## Convenciones

- Entrada en mm, kN/m³ (pesos unitarios), kPa (presión admisible) y grados (ángulos); internamente N, mm, MPa y radianes.
- Sección transversal por metro de muro: la pantalla de espesor constante se apoya en la base; la base sale hacia el
  relleno (talón) y hacia el frente (puntera).
- Relleno granular (c' = 0) y horizontal, con su cara superior a `backfill_height` sobre la cara superior de la base.
- El peso del suelo sobre la puntera no estabiliza (puede erosionarse o retirarse), como en el manual ACI MNL-17(21).

## Teoría de presión lateral (D-173, decisión 9)

La teoría (Rankine o Coulomb) se declara por muro y se usa en todos sus cálculos: estabilidad, pantalla y, cuando
exista, sismo. El programa nunca cambia de teoría. **El plano de empuje lo define el talón, no el tipo de muro:** la
misma regla vale para gravedad, semigravedad y voladizo. Referencia: B. M. Das, *Principles of Foundation Engineering*,
8.ª ed., 2016.

### Variables

| Variable | Significado |
| --- | --- |
| A | Extremo del talón, en la cara inferior de la base. |
| B | Punto de la superficie del relleno sobre A. AB es el trasdós virtual vertical, de altura H'. |
| C | Corona de la cara del muro en contacto con el relleno: la pantalla en el voladizo; la cara trasera en gravedad. |
| α | Inclinación del relleno respecto a la horizontal. |
| φ', γ | Ángulo de fricción interna efectivo y peso unitario del relleno. |
| θ_v | Inclinación de AC respecto a la vertical: atan(Δx_AC/Δy_AC). |
| η | Ec. 13.1: η = 45° + α/2 − φ'/2 − ½·asin(sin α / sin φ'). Talón largo: θ_v ≥ η; talón corto: θ_v < η. |
| β (`beta_coulomb`) | Ángulo del plano de empuje respecto a la horizontal, medido abajo, del lado del muro (fig. 12.12). |
| θ de Chu (`theta_chu`) | Inclinación respecto a la vertical, positiva como en la fig. 12.8. No se comparte con β. |
| δ' | Fricción suelo–concreto declarada; solo en contacto con concreto. |

### Rankine

| Talón | Plano | Qué se hace | Pesos |
| --- | --- | --- | --- |
| Largo | AB vertical | Ka de Rankine (con α); P_a inclinado α, a H'/3 | El suelo entre el muro y AB, y el concreto |
| Corto | AC | Rankine generalizado de Chu (§12.4, ec. 12.13 a 12.17) con θ = +θ_v; P_a inclinado β'_a (ec. 12.15) respecto a la normal a AC (θ_v + β'_a respecto a la horizontal); H = altura vertical de AC, a H/3 | La cuña entre AC y el muro, y el concreto |

Con θ_v ≤ η, β'_a ≤ φ': el campo de Rankine es admisible sobre AC y la pantalla no lo obstruye. Chu en AC más la cuña
equivale exactamente a Rankine en AB más el suelo sobre el talón, así que Rankine es continuo en θ_v = η y el ejemplo 2
del manual ACI (talón corto según Das) se reproduce por la ruta normal. Para que la equivalencia sea exacta:

- la cuña de concreto del talón entre AC y AB (por debajo de la cara superior del talón), que P_a ya cuenta como suelo,
  se descuenta del peso del lado del muro, con su centroide;
- el suelo sobre el talón lleva siempre el factor del relleno: la parte que P_a contiene (el triángulo ABC) se corrige
  con (`fill_factor` − `earth_factor`) en su centroide.

### Coulomb

Ka con la ec. 12.26:

```text
Ka = sin²(β + φ') / { sin²β · sin(β − δ) · [1 + √( sin(φ' + δ)·sin(φ' − α) / (sin(β − δ)·sin(α + β)) )]² }
```

P_a = ½·Ka·γ·H², a H/3, forma con la horizontal el ángulo 90° − β + δ.

| Talón | Plano | β | δ | Pesos |
| --- | --- | --- | --- | --- |
| Sin talón | La cara real del muro | El de la cara | δ' declarado | Solo el concreto |
| Corto (θ_v < η) | AC, dentro del suelo | 90° − θ_v | φ' (rotura suelo contra suelo) | La cuña entre la cara, la cara superior del talón y AC (menos la cuña de concreto del talón entre AC y AB), y el concreto |
| Largo (θ_v ≥ η) | AB vertical | 90° | α | El suelo entre el muro y AB, y el concreto; se reduce exactamente a Rankine |

Sin talón es Das fig. 13.4c; corto y largo son una extensión aprobada, no están en Das. En θ_v = η el paso de AC a AB es
continuo; entre sin talón y corto hay un salto (δ' a φ'), que se revisa con los muros de gravedad (el voladizo de la fase
A exige talón).

### Pesos y pantalla

El suelo del lado del relleno respecto al plano de empuje ya está en P_a y no se suma; el del lado del muro se suma como
peso, con el concreto. La pantalla del voladizo lleva la teoría declarada sobre su cara (con Coulomb, δ').

### Verificaciones no válidas

El programa no sustituye la teoría declarada: cuando la fórmula sale de su rango de validez, la verificación queda
BLOCKED con el motivo.

| Condición | Mensaje |
| --- | --- |
| Coulomb con c' > 0 | La ec. 12.26 es para c' = 0. |
| α > φ' | No hay solución con ninguna teoría. |
| Ko con relleno inclinado | Las ec. 13.5 y 13.7 son para α = 0. |
| Rankine o declarado con c' > 0 | «relleno cohesivo (c' > 0) no implementado» (pendiente). |
| Coulomb con talón y sismo | No implementado: falta el η sísmico (pendiente). |

Ko actúa sobre AB, horizontal. El coeficiente declarado actúa siempre sobre AB, inclinado α.

## Verificaciones

Se verifican el empuje, la estabilidad y las presiones (casos de servicio), la pantalla y la base (casos mayorados). El
agrietamiento toma la mayor separación entre fs calculado con el mayor momento de servicio (sección fisurada elástica,
n = Es/Ec con Ec = 4700√f'c) y fs = 2/3·fy, los dos permitidos (D-174); sin casos de servicio, 2/3·fy. Si la fórmula del empuje no vale, solo queda el empuje BLOCKED.

### Estabilidad y presiones (casos de servicio)

| Verificación | Qué se revisa |
| --- | --- |
| Presión admisible del suelo | q_max (Bellos y Bakas, sin tracción) ≤ qa |
| Contacto con el suelo | Fracción de la base en contacto ≥ `min_contact_fraction` |
| Deslizamiento | FS·P_h ≤ μ·N + Pp (la pasiva solo si se declara); con sismo, en el sentido de la resultante horizontal (hacia el relleno, sin la pasiva ni la llave, D-177) |
| Volcamiento | FS·Mo ≤ Mr, alrededor del borde de la puntera (sin pasiva); con las inercias hacia el relleno, alrededor del extremo del talón (D-177) |

Cada situación usa sus mínimos declarados (D-177): los casos con sismo, `sliding_safety_factor_seismic`,
`overturning_safety_factor_seismic`, `min_contact_fraction_seismic` y qa·`seismic_bearing_factor`; los de construcción
sin sismo, `sliding_safety_factor_construction` y `overturning_safety_factor_construction`. Con la NSR-10, la pasiva no
debe declararse (H.6.7(b)) y kh y kv deben cumplir H.5.2.5: los garantiza el analista; la aplicación no los verifica.
En esos casos, el deslizamiento, el volcamiento y el contacto citan la tabla H.6.9-1 (NSR-10) o 13.2.6.1 con los mínimos
declarados (ACI); la presión admisible, la de las zapatas. En los casos estáticos, todo cita lo de las zapatas: el
contacto, 13.2.6.1 en el ACI y D-052 en la NSR-10 (D-206).

### Pantalla (casos mayorados, por franja de 1 m)

Sección crítica en la unión con la base. Vu = factor del empuje·P_h y Mu = Vu·H/3, con P_h el empuje sobre la cara de la
pantalla y H la altura del relleno sobre la base; la carga axial se desprecia.

| Verificación | ACI 318-25 | NSR-10 |
| --- | --- | --- |
| Flexión pantalla (φMn ≥ Mu) | 13.3.6.1 y 7.5.1.1(a) | C.14.1.2 y C.10 |
| Deformación neta de tracción | 7.3.3.1 (controlada por tracción) | C.10.3.5 (εt ≥ 0.004) |
| Acero mínimo (0.0018·Ag) | 7.6.1.1 | C.10.5.4 y C.7.12.2.1 |
| Separación máxima (3h y 450 mm) | 7.7.2.3 | C.10.5.4 |
| Separación por agrietamiento | 24.3.2 | C.10.6.4 |
| Cortante sin refuerzo de cortante (Vn = Vc, φVc ≥ Vu, √f'c ≤ 8.3 MPa); Vc, el mayor de los dos procedimientos del perfil | 22.5.1.1, 22.5.1.5, 22.5.3.1, mayor de 13.3.6.1.1 y Tabla 22.5.5.1 (fila (c)), 13.3.6.3 y 7.6.3.1 | C.11.1.1, C.11.1.2, mayor de C.11.2.1.1 y C.11.2.2.1, C.11.4.6.1(a) y C.11.4.7.1 |
| Dimensiones de la sección por cortante (Vu ≤ φ(Vc + 0.66√f'c·bw·d)) | 22.5.1.2 | C.11.4.7.9 |
| Refuerzo horizontal: la mitad de la cuantía en cada cara | 24.4.3.2 (0.0018), separación 24.4.3.3 | C.14.3.3 (0.0020 o 0.0025), separación C.14.3.5 |
| Verticales de la cara exterior: la mitad de la retracción | 24.4.3.2, separación 24.4.3.3 | C.7.12.2.1, separación C.7.12.2.2 |
| Flexión y cortante de la cara exterior (M < 0 con sismo, D-177): las verticales de `stem.front` en tracción | las de la flexión y el cortante de la pantalla | las de la flexión y el cortante de la pantalla |

### Base (casos mayorados, por franja de 1 m)

La base es una zapata en una dirección. Las cargas de cada caso mayorado son las de la estabilidad con sus factores, y la
presión del suelo es la de Bellos y Bakas con la resultante mayorada.

- Talón: carga neta = su concreto + el suelo que cuenta como peso + la componente vertical del empuje − la presión. Momento
  y cortante en la cara de la pantalla (la junta se abre); barras superiores (`base.top`).
- Puntera: la presión − su concreto (el suelo sobre ella no cuenta). Momento en la cara exterior de la pantalla y cortante a d
  de ella; barras inferiores (`base.bottom`).
- Momento invertido (D-181), por ejemplo el del talón en la construcción sin relleno (tracción abajo): se revisa con las
  barras de la otra cara, que van de la puntera al talón. El talón usa `base.bottom` («Flexion talon, cara inferior») y la
  puntera usa `base.top` («Flexion puntera, cara superior»). Se revisan la flexión, la deformación neta, el cortante de
  esos casos, el agrietamiento con el mayor momento invertido de servicio y el desarrollo de esas barras a cada lado de
  la pantalla. En el muro sin puntera, el desarrollo usa el espesor de la pantalla menos el recubrimiento.

| Verificación | ACI 318-25 | NSR-10 |
| --- | --- | --- |
| Flexión talón y puntera (φMn ≥ Mu) | 13.3.2.1, 7.5.1.1(a) y 13.2.7.1 | C.15.4.1 y C.15.4.2 |
| Deformación neta de tracción | 13.3.2.1 y 7.3.3.1 | C.10.3.5 |
| Cortante talón (en la cara), Vc de las zapatas | 13.3.2.1, 7.5.1.1(b) y 13.2.6.2(a); R13.3.6.3 | C.15.5.1 y C.11.2 |
| Cortante puntera (a d de la cara), Vc de las zapatas | 13.2.6.2(a) y 13.2.7.2 | C.15.5.1, C.15.5.2 y C.11.2 |
| Dimensiones de la sección por cortante | 22.5.1.2 | C.11.4.7.9 |
| Acero mínimo (0.0018·Ag) y separación máxima (3h y 450 mm) | 13.3.2.1, 7.6.1.1 y 7.7.2.3 | C.10.5.4 y C.7.12.2.1 |
| Separación por agrietamiento (fs de servicio) | 7.7.2.2 y 24.3.2 | C.10.6.4 |
| Longitudinal: retracción sobre la sección de la base, barras en cada cara | 24.4.3.2 y 24.4.3.3 | C.7.12.2.1 y C.7.12.2.2 |
| Altura sobre las barras inferiores ≥ 150 mm | 13.3.1.2 | C.15.7 |
| Desarrollo de las barras de la pantalla en la base (disponible: espesor − recubrimiento) | 25.4.3 o 25.4.2 | C.12.5 o C.12.2 |
| Desarrollo de las barras superiores del talón y las inferiores de la puntera (el lado más corto de la cara de la pantalla − recubrimiento) | 25.4.2 o 25.4.3 | C.12.2 o C.12.5 |

## Entrada

Un proyecto con muros declara `retaining_soil` y `retaining_walls`; usa `concrete` y `reinforcement_steel` del proyecto. El
peso unitario del concreto va en `concrete.unit_weight_kNm3`, como en zapatas y cabezales (D-139). Los campos propios del
muro no llevan la unidad en el nombre (decisión del usuario); la unidad está en estas tablas. Los comunes con las zapatas
conservan sus nombres (`allowable_pressure_kPa`).

### Suelo del muro (`retaining_soil`)

| Campo | Unidad | Descripción |
| --- | --- | --- |
| `unit_weight_backfill` | kN/m³ | Peso unitario del relleno. |
| `friction_angle` | ° | Ángulo de fricción interna efectivo del relleno φ'. |
| `cohesion` | kPa | Cohesión c' del relleno. Obligatoria con Coulomb, que solo la admite nula (con c' > 0 la verificación queda BLOCKED); con las demás teorías, c' > 0 queda «relleno cohesivo no implementado». Sin ella, relleno granular. |
| `passive_coefficient` | - | Opcional: Kp de la pasiva frente a la puntera, sobre el espesor de la base (con llave de cortante, hasta su fondo, D-176); sin él la pasiva no cuenta. Obligatorio con `shear_key`. |
| `unit_weight_front` | kN/m³ | Peso unitario del suelo del frente; solo con `passive_coefficient`. |
| `friction_coefficient` | - | Coeficiente de fricción μ entre la base y el suelo. |
| `allowable_pressure_kPa` | kPa | Presión admisible del suelo. |
| `min_contact_fraction` | - | Fracción mínima de la base en contacto (1: la resultante en el tercio medio). |
| `sliding_safety_factor` | - | Factor de seguridad mínimo al deslizamiento. |
| `overturning_safety_factor` | - | Factor de seguridad mínimo al volcamiento. |
| `sliding_safety_factor_seismic`, `overturning_safety_factor_seismic`, `min_contact_fraction_seismic` | - | Los mínimos de los casos con sismo, también los de construcción con sismo (los FS con los nombres de las zapatas, D-079). Obligatorios si algún caso tiene sismo (D-177). La NSR-10 da 1.05, 2.00 y e/B ≤ 1/4 (0.75) en el seudoestático (tabla H.6.9-1). |
| `sliding_safety_factor_construction`, `overturning_safety_factor_construction` | - | Los FS de los casos de construcción sin sismo (con la fracción de contacto estática). Obligatorios si alguno existe (D-177). La NSR-10 da 1.60 y 3.00 (tabla H.6.9-1). |
| `seismic_bearing_factor` | - | Opcional (≥ 1, 1 por omisión): multiplica qa en los casos con sismo (D-079). |

### Muro (`retaining_walls[]`)

| Campo | Unidad | Descripción |
| --- | --- | --- |
| `id` | texto | Identificador, único en el proyecto. |
| `quantity` | - | Veces que se construye (D-159). |
| `typology` | - | Opcional: el tipo de la cartilla y del despiece (D-159), como en las zapatas. |
| `length` | mm | Largo del muro: las cantidades de la cartilla (D-175). Obligatorio con `detailing`. |
| `stem_height` | mm | Altura de la pantalla sobre la cara superior de la base. |
| `stem_thickness` | mm | Espesor de la pantalla en la base (constante si no se declara `stem_thickness_top`). |
| `stem_thickness_top` | mm | Opcional (D-176): espesor de la pantalla en la corona (≤ `stem_thickness`); el espesor varía linealmente. Con `stem_front_batter`. |
| `stem_front_batter` | mm | Con `stem_thickness_top` (D-176): cuánto se retira la cara exterior en la corona. 0: solo se inclina la cara del relleno; `stem_thickness − stem_thickness_top`: solo la exterior; intermedio: las dos. |
| `toe`, `heel` | mm | Puntera y talón: salientes de la base desde las caras exterior y del relleno de la pantalla. Uno de los dos puede ser 0 (D-176: el muro en el lindero sin puntera, o sin talón), no los dos. |
| `base_thickness` | mm | Espesor de la base. |
| `backfill_height` | mm | Altura del relleno sobre la cara superior de la base, en la cara de la pantalla (≤ `stem_height`). |
| `backfill_slope` | ° | Opcional (D-176): talud α del relleno, desde la corona de la cara del relleno (talud infinito); sin él, horizontal. Ko con talud queda BLOCKED. |
| `surcharge` | kPa | Opcional (D-176): sobrecarga uniforme sobre el relleno, por área horizontal. Empuja como altura equivalente de relleno (Das 2016, ec. 12.27 y 12.28) y su peso cuenta sobre la superficie del lado del muro; cada caso declara entonces `surcharge_factor` y `surcharge_weight_factor`. |
| `shear_key` | objeto | Opcional (D-176, manual ejemplo 5): la llave de cortante bajo la base: `position` (mm, del borde de la puntera a la cara de la llave del lado de la puntera), `width` y `depth` (mm), `soil_friction_coefficient` (μ' suelo–suelo delante de la llave, declarado), `bars` (verticales de la cara del lado de la puntera, ancladas en la base con su `end`) y `cover` (mm). |
| `stem_cover`, `base_cover` | mm | Recubrimientos libres de la pantalla y de la base. |
| `earth_pressure.state` | texto | `active` (Ka) o `at_rest` (Ko). |
| `earth_pressure.method` | texto | Para Ka: `rankine` o `coulomb` (ec. 12.26); para Ko: `jaky` (ec. 13.5) o `mayne_kulhawy` (ec. 13.7, con `ocr`); `declared` para los dos, con `coefficient`. Ver los casos de arriba. |
| `earth_pressure.coefficient` | - | El coeficiente declarado; solo con `declared`. Actúa sobre AB como Rankine. |
| `earth_pressure.ocr` | - | Relación de sobreconsolidación (≥ 1); solo con `mayne_kulhawy`. |
| `earth_pressure.wall_friction_angle` | ° | δ' declarado, fricción suelo–concreto; solo con `coulomb`, y solo en las caras de concreto. |
| `stem.back` | barras | Verticales de la cara del relleno (las de flexión), con el extremo de su pie en la base. |
| `stem.front` | barras | Verticales de la cara exterior. |
| `stem.horizontal` | barras | Horizontales de cada cara. |
| `stem.crown_end` | - | Gancho de las verticales de las dos caras en la corona, `hook90` o `hook180` (D-175). Obligatorio con `detailing`; si se declara, se verifica que quepa en la pantalla: la pata de la cartilla (la L o la U de DL-NET, la que se dibuja) frente al espesor de la corona menos los dos recubrimientos y, con 180°, la U no menor que el ancho del doblez (D-207). |
| `base.top` | barras | Transversales superiores (flexión del talón). |
| `base.bottom` | barras | Transversales inferiores (flexión de la puntera). |
| `base.longitudinal` | barras | Paralelas al muro en cada cara. |
| `seismic` | objeto | Opcional (D-177): `kh` y `kv` (magnitudes, del sismo con el relleno) y, para los casos de construcción, `kh_construction` y `kv_construction`. Datos declarados; la aplicación no los deriva ni los reduce. |
| `cases[]` | lista | Casos de carga: `case`, `kind` (`service` o `factored`) y los factores de su combinación (D-173): `dead_factor` (peso del concreto), `fill_factor` (peso del relleno sobre el talón) y `earth_factor` (empuje); con sobrecarga, `surcharge_factor` (su empuje) y `surcharge_weight_factor` (su peso sobre el talón), D-176. Con sismo (D-177): `seismic` (`horizontal`: `out` hacia afuera, escenario 1, o `in` hacia el relleno, escenario 2; `vertical`: `up` o `down`), `seismic_factor` (el factor de E: ΔPae y las inercias; los dos juntos) y `backfill` (`false`: caso de construcción, sin relleno ni empuje, con `kh_construction` y `kv_construction`). |

Cada grupo de barras es `{"designation", "spacing" (mm), "end"}`, como en las zapatas.

### Fase A2 (D-176)

- **Geometría:** el corte se describe con polígonos (`domain/retaining_wall/section.py`): la base con la llave, la pantalla
  con sus caras, el suelo detrás del muro hasta AB con el talud. Las áreas y los centroides salen de la fórmula de Gauss.
  La pantalla constante, la variable, el relleno horizontal o con talud y el muro sin puntera o sin talón son casos de la
  misma geometría.
- **Plano de empuje:** la misma regla de D-173 con la cara del relleno inclinada y con talud. C es la corona de la cara en
  contacto con el relleno; H' es la altura de AB en el extremo del talón; θ_v = atan((A − C)/z_C). El suelo del lado del
  muro incluye la cuña sobre la cara inclinada.
- **Coeficiente:** Rankine sobre un plano vertical es Chu con θ = 0 (no tiene función aparte).
- **Pantalla:** el empuje de hoy, en el plano vertical por el pie de su cara del relleno con la altura del relleno en la
  cara, más la sobrecarga (K·q·H a H/2). El suelo sobre una cara inclinada se desprecia en la pantalla, del lado de la
  seguridad. Con espesor variable, la flexión y el cortante se revisan en cada décimo de la altura del relleno con el
  espesor de esa altura y queda la sección de mayor razón. Los mínimos y las separaciones usan el espesor de la base; el
  gancho de la corona, el de la corona.
- **Sin puntera o sin talón:** se omiten las verificaciones y el desarrollo de la parte que falta. Sin puntera, el gancho
  del pie de las verticales del relleno va hacia el talón.
- **Llave de cortante:** el deslizamiento como el manual (ejemplo 5): fricción μ' sobre la presión del suelo entre el
  borde de la puntera y la llave, μ sobre el resto, la pasiva hasta el fondo de la llave sin el suelo sobre la puntera y
  el empuje (con el de la sobrecarga) prolongado hasta el fondo de la llave con el mismo coeficiente. La llave se verifica
  como voladizo bajo la pasiva por el factor del empuje: flexión, cortante, mínimos, separaciones, agrietamiento y el
  desarrollo de sus barras en la base. Su peso cuenta con la base. Despiece y dibujo: sus verticales y su contorno.
- **Talud con talón corto:** Chu sobre AC equivale a Rankine sobre AB más el suelo sobre el talón en N, H, la línea de la
  resultante y las presiones; Mr y Mo por separado (y el FS al volcamiento) dependen de la ruta. Se usa la de D-173.

### Sismo pseudoestático (D-177)

- **Principio:** el problema estático rotado θ' = atan[kh/(1 − kv)] (Das 2016, §12.8, ec. 12.44), con kh > 0 hacia afuera
  del relleno y kv > 0 hacia arriba; el mismo par actúa en el relleno y en todo lo que se mueve con el muro, en fase.
- **Plano:** el talón se clasifica con η_s = η(α + θ', φ') − θ' (con θ' < 0, η_s > η: un talón largo puede volverse corto).
- **Kae**, con el factor de Seed y Whitman sen²β'/(cos θ'·sen²β) (ec. 12.45):

  | Teoría y talón | Plano | Kae |
  | --- | --- | --- |
  | Rankine, talón largo o sin talón; Coulomb, talón largo | AB | Chu con talud α + θ' y plano θ', inclinado β'_a rotado |
  | Rankine, talón corto | AC | Chu con talud α + θ' y plano θ_v + θ' |
  | Coulomb, talón corto | AC | Mononobe–Okabe (ec. 12.43) con δ = φ' (como la estática, decisión 9) |
  | Coulomb, sin talón | cara | Mononobe–Okabe con el δ' declarado |
  | Pantalla | vertical por el pie de su cara | Chu rotado (Rankine) o Mononobe–Okabe con δ' (Coulomb) |

  Pae = ½·γ·H²·(1 − kv)·Kae, y la sobrecarga con Kae y (1 − kv). Ko, K declarado y |α + θ'| > φ' quedan BLOCKED.
- **Distribución:** Pa (factor de H) triangular a H/3; ΔPae = Pae − Pa (vectorial, sobre el mismo plano, factor de E)
  lineal con la resultante a 0.6·H (la presión arriba es 4 veces la de abajo); el de la sobrecarga, uniforme. En la
  pantalla, la presión neta negativa se toma como cero.
- **Inercias:** kh·W horizontal y −kv·W vertical, por `seismic_factor`, en el centroide de lo que entra como peso: el
  concreto de la pantalla, la base y la llave, y el suelo y la sobrecarga del lado del muro (el del lado del relleno ya
  está en Pae). En la pantalla, la inercia de la pantalla por encima de cada sección. En la base, los pesos con
  (factor − kv·E) y ΔPv repartido como su presión a lo largo de AC o puntual en AB.
- **Pantalla:** con casos sísmicos la flexión y el cortante se revisan en cada décimo de la altura del relleno; donde el
  momento se invierte, con las verticales de la cara exterior.
- **Construcción** (`backfill: false`): sin relleno, sin empuje y sin sobrecarga; solo las inercias.
- **Casos recomendados** (los declara el usuario; la aplicación no genera combinaciones): la estática; el escenario 1 con
  kv arriba y abajo (p. ej. 1.2D + 1.6H + 1.0E); el escenario 2 con kv arriba y abajo, sin sobrecarga (`surcharge_factor` y
  `surcharge_weight_factor` en 0) y H con 0.9 por ser permanente y contrarrestar (ACI 5.3.8, NSR-10 C.9.2.7; p. ej. 0.9D +
  0.9H + 1.0E); y la construcción en los cuatro sentidos. Los de servicio, con todos los factores en 1.0.
- **Rankine en el escenario 2:** el Ka de Chu con el talud rotado α + θ' = θ' no depende del signo de θ' (el de Rankine
  es par en el talud), así que sobre AB el componente horizontal no se reduce y solo se invierte el vertical; la reducción
  aparece con Coulomb (Mononobe–Okabe) o cuando el talón pasa a corto (AC).

La validación revisa que las barras estén en el catálogo, que su separación deje espacio libre y que el refuerzo de las
dos caras y los recubrimientos quepan en el espesor de la pantalla y en el de la base.

## Proyecto de diseño (D-180, etapa B1)

Lo reconoce `run` por el bloque `retaining_wall_design` (también `structurelab-rc design-retaining-walls <archivo>
--output <carpeta>`). Es el proyecto de verificación con tres diferencias:

- `concrete` no lleva `fc`: el diseño prueba los de `fc_options` y elige uno para todo el proyecto (el de menor costo
  total con solución para todos los muros).
- Cada muro de `retaining_walls[]` no declara lo que se diseña (`toe`, `heel`, `stem_thickness`, `base_thickness`,
  `stem`, `base`). En B1 tampoco admite la pantalla variable (`stem_thickness_top`, `stem_front_batter`) ni la llave
  (`shear_key`): quedan para B2. Con `detailing`, `length` es obligatorio.
- El bloque `retaining_wall_design`:

| Campo | Unidad | Descripción |
| --- | --- | --- |
| `fc_options` | MPa | f'c comerciales que se prueban, cada uno con precio |
| `prices.concrete_per_m3` | moneda/m³ | precio del concreto por f'c (clave en MPa, como texto) |
| `prices.steel_per_kg` | moneda/kg | precio del acero |
| `toe`, `heel`, `stem_thickness`, `base_thickness` | mm | cada uno con `min`, `max` y `step`; la puntera o el talón pueden ir desde 0 |
| `bars` | — | barras permitidas (del catálogo) |
| `spacing_step` | mm | paso de las separaciones |
| `ends.stem_foot` | — | extremo de las verticales de la cara del relleno dentro de la base: `straight`, `hook90` o `hook180` |
| `ends.base` | — | extremo de las barras de la base; las verticales de la cara exterior y las horizontales van rectas |

La búsqueda recorre las geometrías de menor a mayor concreto. Descarta primero las inestables (la estabilidad y las
presiones de los casos de servicio). Para las demás arma el refuerzo de cada pieza por metro de muro: la opción más
liviana que da el As requerido y el mínimo con la separación máxima del perfil, y las siguientes mientras falle algo
de esa pieza. La corona prueba primero el gancho de 90° y luego el de 180°. La solución pasa toda la verificación
de todos los casos declarados, también la del momento invertido de la base (D-181), que avanza las barras de la otra
cara. Lo que no se arregla con barras (cortante, deformación neta y altura mínima) descarta la geometría. El costo es concreto más acero en el largo del muro (sin `length`, en 1 m),
sin multiplicar por `quantity`. El acero sale de la cartilla con `detailing` y, sin ella, de un estimado con barras
rectas (D-127).

Salida: `proyecto.json`, el proyecto de verificación con los muros diseñados (`run` lo verifica y deja sus entregables),
y `resumen.json`, con el f'c elegido y, por f'c y muro, la mejor solución, cuántas geometrías se descartaron por
estabilidad (`unstable`) y cada geometría estable probada con su costo o el motivo por el que no tiene solución.

## Salida

`resultado.json` trae `retaining_soil` (el suelo en unidades de presentación) y `retaining_walls`, una entrada por muro
(D-173, etapa 5). Todo va por franja de 1 m de muro: fuerzas en kN y momentos en kN·m por metro.

| Campo | Contenido |
| --- | --- |
| `id`, `quantity`, `status` | El muro, las veces que se construye y su estado agregado. |
| `geometry [mm]` | Las dimensiones declaradas y las calculadas: `base_width` (puntera + pantalla + talón), `retained_height` (H', la altura de AB en el extremo del talón), el contorno del concreto `outline` (con la llave), `contact` (C) y `above_heel_end` (B), y, si se declaran, `stem_thickness_top`, `stem_front_batter` y `shear_key` (D-176). |
| `backfill` | Solo si se declaran (D-176): `slope [deg]` y `surcharge [kPa]`. |
| `earth_pressure` | La teoría declarada: `state`, `method`, `coefficient`, `ocr` y `wall_friction_angle [deg]`. |
| `thrust.estabilidad`, `thrust.pantalla` | El empuje sin factores: `plano` (cara, AC o AB), `talon` (sin talón, corto o largo), `K [-]`, `Pa [kN]`, `Ph [kN]`, `Pv [kN]`, su punto `x [mm]` e `y [mm]` (desde el borde de la puntera y la cara inferior de la base), `altura del plano [mm]`, `delta [deg]`, `eta [deg]`, `theta_v [deg]`, `W suelo [kN]` y `invalida` (el motivo si la fórmula no vale). |
| `seismic_thrust` | Con casos sísmicos con relleno (D-177), uno por caso: `case`, `kh [-]` y `kv [-]` con su signo, `theta [deg]`, `eta_s [deg]`, `plano` y `talon` de la estabilidad, `Kae [-]`, `Pae [kN]`, `dPae H [kN]` y `dPae V [kN]` con su punto `x [mm]` e `y [mm]`, y en la pantalla `Kae pantalla [-]` y `dPae H pantalla [kN]`, sin factores. |
| `seismic` | Los coeficientes declarados del muro, si los tiene (D-177). |
| `reinforcement` | El refuerzo declarado de la pantalla y de la base. |
| `cases` | Los casos con sus factores (sin los campos que valen lo de omisión). |
| `checks` | Las verificaciones, cada una con su `case` (None si vale para todo el muro). |
| `case_pressures` | Las presiones de cada caso, de servicio y mayorado, con sus factores (D-175, D-176): `plane` (el plano de la estabilidad, AB o AC según el talón: `name`, `heel`, `foot [mm]` y `top [mm]`, la intensidad del empuje del relleno al pie `p soil [kPa]` y la de la sobrecarga `p surcharge [kPa]`, por altura vertical, y su ángulo con la horizontal `angle [deg]`), `soil_polygon [mm]` (el suelo que cuenta como peso), `sliver_polygon [mm]` (la cuña de concreto del talón que se descuenta como suelo), `weights` (las cargas de peso del suelo y de la sobrecarga sobre la base, `x [mm]` y `w [kPa]` en sus quiebres), `concrete` (el peso propio como presión: `stem [kPa]` y `base [kPa]`), `soil` (`q puntera [kPa]`, `q talon [kPa]` y el tramo en contacto `contact [mm]`; null sin equilibrio), `resultant` (`x [mm]` y `N [kN]`) y `forces` (la resultante de cada presión: `name`, `Fx [kN]` y `Fz [kN]`, con x hacia el talón y z hacia arriba, y su punto `x [mm]`, `z [mm]`): el empuje del relleno y el de la sobrecarga en su plano, los pesos de la pantalla, de la base (con la llave), del suelo y de la sobrecarga, y la reacción del suelo N; las verticales suman cero. |
| `diagrams` | Los diagramas envolventes de los casos mayorados (D-175), como los de las zapatas combinadas ([zapatas.md](zapatas.md)): la pantalla, la puntera y el talón, cada uno con `title`, `positions [mm]`, `M max [kN-m]`, `M min [kN-m]`, `V max [kN]`, `V min [kN]`, `marks`, `extremes` y `sections` (las secciones críticas con su máximo, su mínimo y su caso). Solo si todos los casos mayorados tienen equilibrio con el suelo. |

**Diagramas (D-175).** Se calculan con las mismas funciones que las verificaciones:
- **Pantalla:** posición = altura sobre la cara superior de la base. Con el relleno de altura h = H − z sobre la sección,
  V = factor·Ph·(h/H)² y M = V·h/3; M > 0 tracciona la cara del relleno. Sección crítica: la unión con la base.
- **Puntera:** posición desde su borde; V > 0 hacia arriba y M > 0 tracciona la cara inferior. Secciones críticas: la
  cara exterior de la pantalla y a d de ella.
- **Talón:** posición desde el borde de la puntera; V > 0 hacia abajo y M > 0 tracciona la cara superior. Sección
  crítica: la cara del relleno. Las cargas van según su geometría (decisión del usuario):
  - el concreto, uniforme;
  - el suelo como la altura de relleno sobre cada x: el rectángulo con AB; con AC, la cuña entre la cara, la cara
    superior del talón y AC, menos la cuña del talón entre AC y AB, y el triángulo ABC;
  - Pv triangular a lo largo de AC (creciente hacia A), o puntual en AB.

  Con Rankine y relleno horizontal, esto equivale en cada x al suelo uniforme sobre el talón.

La memoria del muro tiene los capítulos de materiales; geometría, suelo y armado; empuje del relleno y casos de carga
(la tabla de los empujes de la estabilidad y de la pantalla, y la figura de las presiones de cada caso); solicitaciones internas (los diagramas de cortante y de
momento de la pantalla, la puntera y el talón, cada uno con la tabla de sus secciones críticas, D-175); revisión
geotécnica (con la tabla de la resultante, las presiones y los factores de seguridad de cada caso de servicio);
requisitos técnicos; flexión; cortante en una
dirección; desarrollo; índices DCR; despiece y cantidades (si se pide despiece), y notas y limitaciones.

Figuras (D-175, D-176):
- `geometria_<id>.svg`: el corte del muro acotado (puntera, pantalla en la base y en la corona, talón, ancho y espesor
  de la base, alturas de la pantalla y del relleno, llave), con el talud, la sobrecarga y H' en la nota; va en el
  capítulo de la geometría.
- `cargas_<id>_<n>_<caso>.svg`: una por caso, de servicio y mayorado, en su orden, con los factores del caso. Lleva dos
  esquemas del corte del muro lado a lado:
  - **Presiones, en kPa:**
    - el empuje sobre el plano de la estabilidad (AB o AC según el talón, con A, B y C rotulados y el otro plano
      punteado): el triángulo del relleno más el rectángulo de la sobrecarga, en la dirección de P_a;
    - el suelo que cuenta como peso, sombreado (solo ese);
    - el peso propio del concreto (el de la pantalla sobre su corona y el de la base sobre la puntera y el talón);
    - la sobrecarga sobre la superficie;
    - la presión del suelo bajo la base, lineal en el largo en contacto.
  - **Resultantes, en kN/m:** cada una como flecha con la punta en su punto de aplicación (Pa, Pq, Wp, Wb, Ws, Wq y N),
    con cotas que la ubican (x desde el borde de la puntera, abajo; z desde la cara inferior de la base, a la derecha) y
    debajo la lista con su valor, dirección, sentido y punto.
- `diagrama_<id>_<pantalla|puntera|talon>_<cortante|momento>.svg`.

## Despiece y dibujo (D-175)

Con `detailing` y `drawing`, como en las zapatas y los cabezales ([zapatas.md](zapatas.md#despiece-detailing-d-125)):
la cartilla con marcas `<tipo>-01`, … (tipos y unidades, D-159), `cartilla.csv`, el `.dli`, el modelo de dibujo, un SVG
por vista y el DXF sobre la plantilla, y el capítulo «Despiece y cantidades» de la memoria. Ganchos, empalmes por
longitud comercial y su clase (D-129), longitudes de DL-NET (D-147) y formas (D-150), los de las zapatas.

Barras (ejes: x de la puntera al talón, y a lo largo del muro, z desde la cara inferior de la base):

| Grupo | Barras |
| --- | --- |
| Pantalla, verticales de la cara del relleno (`stem.back`) y de la cara exterior (`stem.front`) | Continuas desde la malla inferior de la base hasta la corona, con su `end` al pie (gancho hacia la puntera las del relleno y hacia el talón las exteriores) y `stem.crown_end` en la corona, hacia la otra cara; sin cortes (el corte a media altura queda para el diseño). |
| Pantalla, horizontales de cada cara (`stem.horizontal`) | A lo largo del muro, por dentro de las verticales, de extremo a extremo menos el recubrimiento. |
| Base, transversales superiores (`base.top`) e inferiores (`base.bottom`) | De la puntera al talón menos el recubrimiento, con su `end` en los dos extremos, hacia adentro de la base. Con gancho, se verifica que quepa en el espesor de la base menos los dos recubrimientos, como el de la corona (D-207). |
| Base, longitudinales de cada cara (`base.longitudinal`) | A lo largo del muro, por dentro de las transversales. |

Clase del empalme con el mayor momento mayorado de su grupo: la pantalla para las verticales del relleno, el talón para
las superiores y la puntera para las inferiores; las de retracción, en clase B.

Vistas de cada muro, las dos láminas del plano de muros de referencia en el formato de las zapatas (capas de la
plantilla, una por diámetro, rótulos con la L ligada a su barra, cotas en metros), con el título `<id> H=<altura>` y la
escala:

- **Geometría:** el corte del concreto (capa `MURO`) y el relleno sobre el talón sombreado con el patrón EARTH (capa
  `RELLENO`, como la referencia); cotas en cadena y una nota con el largo, los recubrimientos y el área de concreto por
  metro.
- **Planta:** la base en todo el largo del muro, la pantalla y el relleno sobre el talón sombreado, con el largo y las
  cotas de la puntera, la pantalla y el talón; sin coordenadas globales (D-175).
- **Detallado del refuerzo:** el corte con las verticales y las transversales con las patas de su cartilla, las
  horizontales y las longitudinales como puntos, y el rótulo de cada grupo con su llamada.
- **Barras despiezadas:** cada marca dibujada aparte con sus patas, la cota de su tramo y su rótulo.
- **Alzado de la cara del relleno:** un tramo de hasta seis separaciones de las verticales, con quiebre.
- **Cartilla** con el croquis de cada forma.

| Capa | Color (ACI) | Grosor (mm) | Contenido |
| --- | --- | --- | --- |
| `MURO` | 7 | 0.35 | Contorno del concreto del muro. |
| `RELLENO` | 34 | 0.13 | Relleno sobre el talón, sombreado EARTH a 45°, escala 0.03 a 1:50. |
