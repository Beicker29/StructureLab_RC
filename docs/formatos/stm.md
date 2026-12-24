# Formato de las regiones de bielas y tirantes (STM)

Una región de bielas y tirantes es un elemento del proyecto de verificación: la lista `stm_regions`, junto a
`retaining_walls` o `pile_caps`, con el perfil, `seismic`, `concrete` y `reinforcement_steel` del proyecto (D-194). El
modelo se genera por optimización de layout (D-184): ground structure, LP de volumen mínimo de dos áreas con member
adding, optimización geométrica y nudos en los cruces de bielas (D-186 a D-191). Las combinaciones llegan mayoradas y
declaradas; no se generan. El STM necesita el extra `opt`.

**Sistema sismorresistente (D-226).** Con `seismic.level = special` (ACI 23.11), las bielas y tirantes de las regiones y de los cabezales
quedan BLOCKED, salvo que el sismo de las cargas **ya venga multiplicado** por Ωo y se declare; el programa no lo amplifica:

| Campo | Tipo | Descripción |
| --- | --- | --- |
| `seismic.overstrength.factor` | ≥ 1 | Ωo que ya multiplica a E en las cargas mayoradas. Con 2.5 o más no aplican 23.11.2 a 23.11.5 (23.11.1(b)). |
| `seismic.overstrength.justification` | texto | El análisis detallado que permite un Ωo menor que 2.5; sin ella, INCOMPLETE. |

El Capítulo 18 sigue aplicando y no se verifica. Con NSR-10 el campo es un error: C-A no tiene requisitos sísmicos.

**Costo (D-228).** Con `stm_prices` en el proyecto, junto a `detailing` (obligatorio: el acero sale de la cartilla), cada región lleva su
costo en el resultado y en la memoria. Sin `stm_prices` no hay costo. No incluye formaleta, mano de obra ni placas:

| Campo | Tipo | Descripción |
| --- | --- | --- |
| `stm_prices.concrete_per_m3` | moneda/m³ | Precio del concreto por f'c comercial (clave en MPa, como texto); tiene que estar el f'c del proyecto. |
| `stm_prices.steel_per_kg` | moneda/kg | Precio del acero. |

Unidades de entrada: mm, MPa y kN. Ejemplos en `examples/<perfil>/stm/`.

## Entrada: cada región

| Campo | Tipo | Descripción |
| --- | --- | --- |
| `id` | texto | Identificador, único en el proyecto. |
| `thickness` | mm | Espesor del elemento (2D). |
| `outline` | [[x, y], …] mm | Contorno, al menos 3 vértices. |
| `openings` | [[[x, y], …], …] mm | Aberturas (opcional). |
| `cover` | mm | Distancia de la cara al centroide del tirante (recubrimiento libre + estribo + db/2, D-185). El dominio de los nudos se retranquea `cover` y el ancho de los tirantes es wt = 2·cover. |
| `grid_spacing` | mm | Separación máxima de la malla de nudos; la malla se ajusta por eje (D-185). |
| `supports` | lista | Apoyos (abajo). |
| `loads` | lista | Cargas base Lj (abajo). |
| `combinations` | lista | `{"id", "factors": {carga: ψ}}`: Ci = Σ ψij·Lj, ya mayoradas; al menos una. |
| `reinforcement` | objeto | Barras de los tirantes (abajo). |
| `mesh` | objeto | Refuerzo distribuido (opcional; sin él, lo propone el programa, abajo): `layers` [{`designation`, `spacing` (mm), `angle` (grados desde x)}], `planes`, `plane_spacing` (mm) y `end` (extremo en el despiece: `straight`, `hook90` o `hook180`; `hook90` por omisión, D-196). Justifica βs = 0.75 (ACI 23.5; NSR C-A.3.3). |
| `quantity` | entero | Veces que se construye (D-159); 1 por omisión (D-196). |
| `typology` | texto | Tipo de la cartilla y del despiece (opcional, D-159). |
| `restraint` | `"a"`, `"b"` o `"c"` | Restricción lateral de las bielas según ACI 23.5.3, para todo el elemento (opcional). |
| `options` | objeto | `geometry` (optimización geométrica, `true`), `joint_fraction` (longitud de nudo como fracción de la mayor dimensión, `0.06`, D-188 y D-194) y `time_limit` (tope de la GO en s, `1800`, D-191; con `scenarios`, repartido entre los escenarios) y `combinations` (el método de las combinaciones, D-202: `joint` o `scenarios`; obligatorio si las combinaciones forman más de un escenario, ver abajo). |

**Apoyos** (`supports`): `id`, `fixed` ([x, y] restringidos) y el lugar: `point` [x, y], o un tramo `start` y `end`
(todos sus nudos se restringen; la placa es el tramo). `plate` opcional: `{"length" (mm), "depth" (mm; sin él, el
espesor)}`, la placa de la verificación del nudo (F5b).

**Cargas** (`loads`): `id` y `forces`, cada una con `force` [Fx, Fy] en kN y su lugar: `point`, o un tramo `start` y
`end` (la resultante se reparte por longitud tributaria, D-186; la placa es el tramo), con `plate` opcional. Una fuerza
en el mismo lugar en dos cargas base es el mismo punto (P1, P2… en el resultado).

Los puntos declarados en una cara se proyectan `cover` perpendicular a ella (en una esquina, al vértice retranqueado;
uno interior no se mueve, D-185). Un punto fuera del elemento da INCOMPLETE.

**Barras de los tirantes** (`reinforcement`):

| Campo | Por omisión | Descripción |
| --- | --- | --- |
| `bars` | — | Designaciones permitidas (del catálogo). |
| `min_count` | 2 | Número mínimo de barras por tirante. |
| `end` | sin declarar | Extremo: `straight`, `hook90` o `hook180`, fijo para todos los tirantes. Sin declarar (D-203), por cadena o tirante envolvente: recto → gancho de 90° → gancho de 180° → un diámetro permitido menor con más barras (capas, D-197), el primero que ancla con el largo que mide la verificación; si nada alcanza, «Tirante: anclaje» FAIL con las salidas. Con `end` declarado, solo se busca un diámetro menor con ese extremo. |
| `side_cover` | 50 mm | Recubrimiento libre lateral y del extremo. |
| `clear_spacing` | 50 mm | Separación libre entre barras. |
| `overrides` | `[]` | Anulaciones: `{"point" [x, y], "designation", "count", "layers"}` para el tirante cuyo eje pasa a menos de media separación de malla del punto (vale para toda su cadena, D-196); `count` es el total y `layers` es opcional (sin él, el menor número de capas en que caben, D-197); si no hay ninguno, aviso. |
| `chain_angle` | 5° | Desvío máximo entre tramos de tirante que forman una sola barra continua, una cadena (D-196). |
| `max_layers` | 2 | Número máximo de capas de un tirante (D-197). |
| `mesh_bars` | `#3`, `#4`, `#5` | Barras entre las que se elige la malla distribuida propuesta (D-219). |

Selección (D-194): la menor área ≥ Ats,req, con n = máx(n_mín, ⌈Ats,req/Ab⌉) barras en una capa a lo ancho del espesor
(n·db + (n − 1)·s ≤ t − 2·recubrimiento lateral − los planos de la malla de las caras, y entre los planos interiores si los hay, D-221); se prefiere una designación común a todos los tirantes (la de menor
volumen de acero). Varias capas (D-197): solo si algo no cabe en una capa, en capas iguales y alineadas (hasta
`max_layers`), con el centroide del grupo a `cover` de la cara (D-185), separación libre entre capas de 25 mm (ACI 25.2.2;
NSR C.7.6.2) y la capa exterior a no menos de `side_cover` de la cara: cover − (k − 1)/2·(db + 25) − db/2 ≥ side_cover. Si
no caben ni así, «Tirante: area» da FAIL con la salida en la nota. Por cadena (D-196): los tramos colineales de una
cadena llevan las mismas barras y las mismas capas, elegidas con el mayor Ats,req de sus tramos, y el anclaje se revisa
solo en los extremos de la cadena. En la salida, `ties[].layers` da las capas y el despiece, una barra por capa.

**Malla distribuida propuesta (D-219):** sin `mesh`, el programa propone una malla ortogonal a 0° y 90°, igual en las dos direcciones, que
cumple el refuerzo distribuido del perfil (ACI 23.5, NSR-10 C-A.3.3) para cualquier dirección de biela: un plano por cara lateral, más los
interiores que hagan falta, con las barras entre 100 y 300 mm, la de menor acero. No se propone con `restraint` declarado ni, en NSR-10,
con f'c > 40 MPa.

## Combinaciones: un solo modelo o un modelo por escenario (D-202)

En los cabezales siempre es un modelo por escenario (D-218); lo que sigue es para las regiones 2D.

Dos combinaciones con los factores positivamente proporcionales son el mismo escenario (dan el mismo modelo escalado). Con
más de un escenario, el analista declara `options.combinations`; si falta, error de validación:

- `joint` (D-187): un solo modelo que resiste todas las combinaciones, con las fuerzas de cada una en las mismas barras.
- `scenarios`: cada escenario tiene su propio modelo (diseño por límite inferior por escenario, enfoque 2 de Xia et al.
  2022). Como no ocurren dos escenarios a la vez, el refuerzo es la envolvente: los tirantes de distintos escenarios en la
  misma posición (paralelos dentro de `chain_angle`, ejes a no más de wt/2 y tramos que se solapan o se tocan) son una sola
  barra, de la unión de sus tramos, con el mayor Ats,req (nunca la suma). Cada escenario se verifica con su modelo contra
  ese refuerzo.

Guía para elegir (mediciones de D-202, ACI, ejemplos congelados):

- Con una combinación, o con varias que no se invierten, los dos dan lo mismo o casi (`viga_combinaciones`: el mismo
  acero, 123.1 kg, y PASS con los dos).
- `scenarios` conviene cuando `joint` da FAIL de cabida por combinaciones que se invierten (el sismo en un sentido y en
  el otro): cada modelo queda limpio y desaparece la superposición entre bielas que nunca trabajan a la vez.
- Riesgo de `scenarios` (Xia et al. 2022): en sus ejemplos, de 39 % a 70 % más acero que el modelo compuesto (MOST) y una
  combinación con capacidad 0.93 en el análisis no lineal, por la ductilidad limitada del concreto.
- El número de FAIL no se compara entre los dos: con `scenarios` cada escenario tiene sus propias verificaciones.

## Despiece (D-196)

Con `detailing` (y `drawing`) en el proyecto, como los demás elementos:

- **Tirantes:** una barra continua por cadena, que sigue sus nudos y, en cada extremo, el eje hasta la cara menos
  `side_cover` (el extremo con el que se mide el anclaje), con los ganchos de `reinforcement.end`.
- **Malla:** las capas a 0° y 90°, a su separación, con la primera a `side_cover` + db/2 de la cara; cada línea se recorta
  con el contorno y las aberturas (una barra por tramo de concreto, de cara a cara menos `side_cover`) y lleva `planes`
  barras. Las capas con otro ángulo no se despiezan (aviso en `warnings`, D-228).
- Empalmes por traslapo si pasan de la longitud comercial: clase con As/As req de la cadena en los tirantes, clase B en la
  malla.
- Salida: `detailing` en la región (como los muros: tipo, unidades, filas, acero, concreto y total), `cartilla.csv`, el
  `.dli` y las vistas `<tipo>_tirantes.svg`, `<tipo>_malla.svg` y `<tipo>_cartilla.svg` (y el DXF), que entran en la
  memoria.

## Salida: `resultado.json`, `stm_regions[]`

| Campo | Descripción |
| --- | --- |
| `id`, `status` | La región y su estado agregado. |
| `geometry` | Espesor, cover, separación de la malla, contorno y aberturas. |
| `points` | Cada punto: `label`, `original [mm]`, `projected [mm]` y `offset [mm]`. |
| `combinations` | Las combinaciones con sus factores. |
| `method` | El método de las combinaciones: `joint` o `scenarios` (D-202; `joint` si no se declaró, con un solo escenario). |
| `flow` | Estado, `geometry_optimization`, `joint_fraction`, σt, σc, φ, βs, βc, fce, fy, la categoría de biela, el motivo de parada de la GO, volumen y volumen de acero (mm³), número de nudos, barras y tirantes, y los cruces de bielas que quedan sin nudo. Sin tiempos. |
| `nodes` | Los nudos del modelo: `node`, `x [mm]`, `y [mm]`. |
| `members` | Cada barra que trabaja: `bar`, `nodes`, `kind` (`strut`, `tie` o `mixed`), `forces [kN]` por combinación (tracción positiva), áreas de acero y de concreto del LP (mm²). Con las cargas y las reacciones, cierran el equilibrio de cada nudo (D-194). |
| `plates` | `label`, `nodes`, `length [mm]`, `depth [mm]` y `direction` (vector unitario a lo largo de la placa, D-195). |
| `reactions` | Por apoyo y combinación, `R [kN]` = [Rx, Ry]. |
| `ties`, `common_designation` | La selección: `bar`, `nodes`, `Ats,req [mm2]`, `designation`, `count`, `As [mm2]`, `length [mm]`, `fits`, `override`, `chain` (su cadena, desde 1) y `end` (el extremo, D-203); y la designación común (o `null`). |
| `chains` | Las cadenas de tirantes (D-196): `chain`, `bars` y `nodes` en orden y `deviation [deg]` (el mayor desvío entre tramos). |
| `warnings` | Avisos del flujo, de la selección y del despiece. |
| `proposed_mesh` | Solo si la malla la propuso el programa (D-219): `layers` (`designation`, `spacing [mm]`, `angle [deg]`), `planes` y `plane_spacing [mm]`. |
| `detailing` | La cartilla de la región, si el proyecto pide despiece (D-196). Con `stm_prices` (D-228), además `prices` (los usados) y `cost`: `concrete`, `steel` y `total` de una unidad; en `total.cost`, los de las N unidades. |
| `checks` | Las verificaciones de F5b (D-192, D-193), con `member` (barra o nudo) y `case` (la combinación). Con `scenarios`, `member` lleva el escenario («E1/barra 3»). |
| `scenarios` | Solo con `scenarios` (D-202): por escenario, `id` («VGA1 E1»), `scenario` («E1»), `status`, sus `combinations`, `flow`, `nodes`, `members`, `plates`, `reactions`, `ties` (cada tirante de su modelo con las barras de su tirante envolvente), `chains`, `warnings` y sus `checks`. Los campos del modelo de la región quedan vacíos. |
| `envelope` | Solo con `scenarios`: los tirantes envolventes, el refuerzo que se construye: `tie`, `start [mm]`, `end [mm]`, `Ats,req [mm2]` (el mayor), `governing` (el escenario que manda), `scenarios` (los que cubre), `designation`, `count`, `layers`, `As [mm2]`, `length [mm]`, `fits`, `override` y `end` (D-203). |

## Figuras del modelo (D-195)

Junto a la memoria: `stm_<región>_<nn>_<combinación>.svg`, una por combinación, y, con más de una,
`stm_<región>_envolvente.svg`. Bielas en azul, tirantes en rojo (en la envolvente, las mixtas en violeta), grosor
proporcional a |F|, nudos numerados, rótulo «B3 · 242» por barra (kN), placas, marcas naranjas de FAIL, escala y
leyenda. Se insertan en el capítulo «Modelo de bielas y tirantes» de la memoria; no entran en la huella.
