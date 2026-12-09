# Formato de las regiones de bielas y tirantes (STM)

Una región de bielas y tirantes es un elemento del proyecto de verificación: la lista `stm_regions`, junto a
`retaining_walls` o `pile_caps`, con el perfil, `seismic`, `concrete` y `reinforcement_steel` del proyecto (D-194). El
modelo se genera por optimización de layout (D-184): ground structure, LP de volumen mínimo de dos áreas con member
adding, optimización geométrica y nudos en los cruces de bielas (D-186 a D-191). Las combinaciones llegan mayoradas y
declaradas; no se generan (la generación desde cargas base es la fase F5c, diferida). El STM necesita el extra `opt`.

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
| `mesh` | objeto | Refuerzo distribuido (opcional): `layers` [{`designation`, `spacing` (mm), `angle` (grados desde x)}], `planes` y `plane_spacing` (mm). Justifica βs = 0.75 (ACI 23.5; NSR C-A.3.3). |
| `restraint` | `"a"`, `"b"` o `"c"` | Restricción lateral de las bielas según ACI 23.5.3, para todo el elemento (opcional). |
| `options` | objeto | `geometry` (optimización geométrica, `true`), `joint_fraction` (longitud de nudo como fracción de la mayor dimensión, `0.06`, D-188 y D-194) y `time_limit` (tope de la GO en s, `1800`, D-191). |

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
| `end` | `hook90` | Extremo: `straight`, `hook90` o `hook180`. |
| `side_cover` | 50 mm | Recubrimiento libre lateral y del extremo. |
| `clear_spacing` | 50 mm | Separación libre entre barras. |
| `overrides` | `[]` | Anulaciones: `{"point" [x, y], "designation", "count"}` para el tirante cuyo eje pasa a menos de media separación de malla del punto; si no hay ninguno, aviso. |

Selección (D-194): la menor área ≥ Ats,req, con n = máx(n_mín, ⌈Ats,req/Ab⌉) barras en una capa a lo ancho del espesor
(n·db + (n − 1)·s ≤ t − 2·recubrimiento lateral); se prefiere una designación común a todos los tirantes (la de menor
volumen de acero). Si no caben, «Tirante: area» da FAIL con la salida en la nota.

## Salida: `resultado.json`, `stm_regions[]`

| Campo | Descripción |
| --- | --- |
| `id`, `status` | La región y su estado agregado. |
| `geometry` | Espesor, cover, separación de la malla, contorno y aberturas. |
| `points` | Cada punto: `label`, `original [mm]`, `projected [mm]` y `offset [mm]`. |
| `combinations` | Las combinaciones con sus factores. |
| `flow` | Estado, `geometry_optimization`, `joint_fraction`, σt, σc, φ, βs, βc, fce, fy, la categoría de biela, el motivo de parada de la GO, volumen y volumen de acero (mm³), número de nudos, barras y tirantes, y los cruces de bielas que quedan sin nudo. Sin tiempos. |
| `nodes` | Los nudos del modelo: `node`, `x [mm]`, `y [mm]`. |
| `members` | Cada barra que trabaja: `bar`, `nodes`, `kind` (`strut`, `tie` o `mixed`), `forces [kN]` por combinación (tracción positiva), áreas de acero y de concreto del LP (mm²). Con las cargas y las reacciones, cierran el equilibrio de cada nudo (D-194). |
| `plates` | `label`, `nodes`, `length [mm]`, `depth [mm]` y `direction` (vector unitario a lo largo de la placa, D-195). |
| `reactions` | Por apoyo y combinación, `R [kN]` = [Rx, Ry]. |
| `ties`, `common_designation` | La selección: `bar`, `nodes`, `Ats,req [mm2]`, `designation`, `count`, `As [mm2]`, `length [mm]`, `fits`, `override`; y la designación común (o `null`). |
| `warnings` | Avisos del flujo y de la selección. |
| `checks` | Las verificaciones de F5b (D-192, D-193), con `member` (barra o nudo) y `case` (la combinación). |

## Figuras del modelo (D-195)

Junto a la memoria: `stm_<región>_<nn>_<combinación>.svg`, una por combinación, y, con más de una,
`stm_<región>_envolvente.svg`. Bielas en azul, tirantes en rojo (en la envolvente, las mixtas en violeta), grosor
proporcional a |F|, nudos numerados, rótulo «B3 · 242» por barra (kN), placas, marcas naranjas de FAIL, escala y
leyenda. Se insertan en el capítulo «Modelo de bielas y tirantes» de la memoria; no entran en la huella.
