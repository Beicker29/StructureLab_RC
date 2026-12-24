# Formato de cabezales sobre pilotes (D-138)

Un cabezal de una o varias columnas (D-143) sobre un grupo de hasta 16 pilotes (D-152) declarados por coordenadas, en los dos perfiles: verificación y
diseño ([Diseño](#diseño-d-141)). Unidades de entrada: mm, MPa, kN, kN·m, kN/m² y kN/m³.

## Proyecto

`pile_caps` (lista) junto a `soil` (obligatorio), como en las zapatas: los pesos unitarios y los datos geotécnicos de
los pilotes. Un proyecto no mezcla zapatas y cabezales.

| Campo | Unidad | Descripción |
| --- | --- | --- |
| `soil.unit_weight_fill_kNm3` | kN/m³ | Peso unitario del relleno (el del concreto va en `concrete.unit_weight_kNm3`, D-139). |
| `soil.pile_capacity_compression_kN` | kN | Capacidad admisible del pilote a compresión (cargas de servicio). |
| `soil.pile_capacity_tension_kN`, `pile_capacity_lateral_kN` | kN | Opcionales. Si un caso las necesita y faltan, su revisión queda INCOMPLETO. |
| `soil.seismic_capacity_factor` | – | Aumento de las capacidades en las combinaciones con sismo (≥ 1; 1.0 si no se declara). |
| `soil.group_efficiency` | – | Eficiencia del grupo de pilotes, entre 0 y 1. |
| `soil.max_eccentricity_mm` | mm | Excentricidad máxima de la resultante en las combinaciones de servicio sin sismo (D+L). |

`detailing` y `drawing` son los del proyecto (D-125, D-126): con ellos salen la cartilla, el `.dli`, las vistas y el DXF.

## Cabezal

Tiene los campos de la zapata aislada ([zapatas](zapatas.md)): `id`, `quantity` (D-159), `lx`, `ly`, `h`, `cover`, `fill_height`,
`pedestal_height`, `surcharge_dead_kNm2`, `surcharge_live_kNm2`, `bottom` y `top`; las columnas van en `columns` (D-143). Además:

| Campo | Unidad | Descripción |
| --- | --- | --- |
| `cover` | mm | Recubrimiento libre de las caras laterales y la superior. |
| `clipped_corners` | mm | Opcional (D-141): esquinas recortadas, cada una `{corner, along_x, along_y}` con `corner` = `+x+y`, `-x+y`, `-x-y` o `+x-y` y lo que el recorte quita de cada borde. El contorno es el rectángulo menos esos triángulos; la columna y los pilotes deben quedar dentro. |
| `columns[]` | | Una o varias columnas: `id`, `cx`, `cy`, `offset_x`, `offset_y` (mm, respecto al centroide del cabezal), `dowels`, `loads`, `cover` (mm, opcional, D-210: el recubrimiento de la columna hasta el estribo; con `method: stm` ubica las barras de la columna, y sin él se toma el mínimo del perfil con aviso) y `bars` (`{designation, count}`, las barras longitudinales de la columna; obligatorio con `method: stm`, INCOMPLETO si faltan: entran al cabezal con su gancho y toman su tracción, D-213). Con `method: stm`, `dowels` es opcional: los pasadores adicionales a las barras de la columna. Dentro del contorno y sin traslaparse. `pedestal_height` vale para todas. |
| `loads_from` | | Obligatorio: de dónde llegan las cargas, `column` (las de cada columna, `columns[].loads`) o `piles` (las de cada pilote, `piles[].loads`; desde ETABS, el Unique Name de cada pilote y `etabs_station`). Lo demás debe ser coherente con él. |
| `bottom_cover` | mm | Recubrimiento libre de la cara inferior a la malla inferior, mayor que el empotramiento: la malla va sobre la cabeza de los pilotes. |
| `pile.shape` | | `circular` o `square`. |
| `pile.size` | mm | Diámetro o lado. El punzonamiento usa el cuadrado de igual área. |
| `pile.embedment` | mm | Empotramiento del pilote en el cabezal. |
| `pile.cover` | mm | Opcional (D-221). Recubrimiento de las barras del pilote hasta su refuerzo transversal, para acomodar entre ellas las franjas del STM. Por omisión, 75 mm (ACI Tabla 20.5.1.3.4; NSR-10 C.7.7.1(a)). |
| `piles[]` | | `id`, `x`, `y` (mm, respecto al centroide del cabezal) y, con cargas de los pilotes, `loads`. |
| `mislocation_mm` | mm | Tolerancia de mala ubicación de los pilotes, obligatoria. Con ACI 318-25, menor que 75 mm no cumple (13.4.1.4). |
| `method` | | `sections` (por omisión, la guía CRSI) o `stm`, el modelo de bielas y tirantes 3D, que propone el refuerzo y reemplaza el cortante en una y dos direcciones (D-200, D-201; abajo). Con `stm`, `bottom` y `top` no se declaran: error si vienen. |
| `stm` | | Opciones del STM: `grid_spacing` (300 mm), `joint_fraction` (0.06), `geometry` (`true`), `time_limit` (600 s), `chain_angle` (5°: la tolerancia de colinealidad de las cadenas y de lo horizontal o vertical de un tirante) y `reinforcement` (abajo). Siempre es un modelo por escenario: `combinations` se puede omitir y solo admite `scenarios` (D-218). |
| `stm.reinforcement` | | Las barras de las franjas (D-201): `bars` (`#5` a `#10`; la primera da también la malla provisional con la que arranca el modelo), `min_count` (2), `max_layers` (3), `clear_spacing` (50 mm), `end` (sin declarar: automático por franja, D-203; declarado: fijo) y `overrides`, cada una `{point: [x, y], designation, count, layers?}`: la franja cuyo eje pasa a menos de `grid_spacing`/2 del punto (mm, respecto al centroide) toma esas barras. |
| `pile.anchorage` | | Opcional (D-201): las barras del pilote ancladas en el cabezal, `{designation, count}`; son el tirante vertical sobre el pilote. Si el STM pide uno y falta, INCOMPLETO. |
| `columns[].loads` | | Con `loads_from: column`, las cargas de la columna, como en la zapata aislada; todas las columnas con los mismos casos y factores. Con `loads_from: piles`, opcionales y solo mayoradas (casos de los pilotes): dan la carga de la columna para el aplastamiento, los pasadores y las secciones que la necesitan; si faltan, esas revisiones quedan INCOMPLETO (con una sola columna, su carga sale del equilibrio, D-138). |
| `reactions_include_weight` | | Obligatorio con cargas de los pilotes: si sus reacciones ya incluyen el peso del cabezal, el relleno y las sobrecargas. Si no, se suman repartidos por igual. |

Las cargas llegan de las columnas (`columns[].loads`) o de todos los pilotes (`piles[].loads`), según `loads_from`. Las de un pilote son
su acción sobre el cabezal en la cabeza, en ejes globales: `P_kN` positiva en compresión del pilote, `Vx_kN`, `Vy_kN`
la fuerza horizontal y `Mx_kNm`, `My_kNm` el momento. Los pilotes repiten los mismos casos con los mismos factores.

## Cálculo

- **Reacciones con cargas de las columnas:** el cabezal es rígido y los pilotes, articulados. La resultante (columnas,
  pesos y sobrecargas) y su momento en el plano de la cabeza de los pilotes se reparten como R = N/n ± momentos del
  grupo. El cortante de las columnas se reparte por igual. Si los pilotes están alineados, el momento normal a su eje
  queda INCOMPLETO.
- **Mala ubicación:** el brazo de cada pilote crece con la tolerancia del lado desfavorable, en la flexión y en el
  cortante. Con cargas de las columnas, además, una excentricidad accidental igual a la tolerancia, en la dirección más
  desfavorable para cada pilote, cambia su reacción en ±ΔR, y con ACI la capacidad del pilote sube 10 % (13.4.1.4). Con
  cargas de los pilotes la tolerancia solo cambia los brazos.
- **Revisiones geotécnicas** con los casos de servicio, como las de las zapatas (las capacidades se multiplican por
  `seismic_capacity_factor` en los casos con sismo):
  - presión admisible de cada pilote a compresión (la mayor reacción con ΔR) y a tracción;
  - deslizamiento: la carga lateral de cada pilote frente a su capacidad lateral;
  - capacidad del grupo: la carga vertical total frente a η·n·Qa;
  - sin sismo (D+L), la excentricidad de la resultante de las reacciones respecto al centroide del grupo frente a la
    máxima declarada.
- **Flexión** en las caras de las columnas (con varias, también entre ellas; ver [Varias columnas](#varias-columnas-d-143-d-145)) con las reacciones concentradas en el centro de cada pilote, la acción de su
  cabeza y el peso hacia abajo. As mínimo con la interpretación de la guía CRSI (4.5):
  máx(As, mín(ηbd, 4/3·As), mín(ηbd, ρt·b·h)) en la malla inferior, con η = máx(0.25√f'c, 1.4)/fy; en la superior,
  solo máx(As, mín(ηbd, 4/3·As)), y la retracción ρt·b·h se revisa con las dos mallas sumadas (D-140). No se admite
  concreto simple (ACI 14.1.4, NSR-10 C.22.2.1).
- **Cortante** por secciones con la reacción interpolada entre dpile/2 afuera y dpile/2 adentro (ACI 13.4.6.7, NSR-10
  C.15.5.4): una dirección a d de las caras (ACI 22.5 con λs y, con pilotes a 4 diámetros o menos, el mayor entre ese y
  0.17λ√f'c·bw·d de 13.4.6.8(a); NSR-10 C.11.2) y dos direcciones a d/2 de cada columna. Con
  pilotes dentro de d o d/2, los límites de la guía CRSI en la cara de cada columna (estados límite 4 a 6, constantes
  pasadas a SI con 0.083). Además, el punzonamiento de cada pilote, aislado (P1) o de esquina (P3), el de dos pilotes
  vecinos cuya falla conjunta es más corta (P2: L < π(dp + d)/2, b0 = π(dp + d) + 2L, vc de la norma con
  β = (L + dp)/dp) y el cortante en una dirección en la esquina (P4: b = 2·((Ex + Ey)/√2 + dp/2 + d), d ≤ 330 mm solo
  en b, vc = 0.166λ√f'c), todos con las reacciones mayoradas. Los grupos de 3 o más pilotes conexos (cada uno a
  L < π(dp + d)/2 de otro) punzonan en conjunto con b0 = perímetro de la envolvente convexa de sus centros + π(dp + d),
  si es más corto que el de los pilotes aislados y no alcanza el perímetro crítico de ninguna columna; en cada caso se
  reporta el que gobierna (se enumeran todos: el alcance es de hasta 16 pilotes por cabezal, D-152).
- **Geometría:** d ≥ 300 mm (ACI 13.4.6.2; NSR-10 C.15.7, sobre el refuerzo inferior). En ACI también el empotramiento
  ≥ 75 mm y el borde ≥ 100 mm (13.4.6.3).
- **Desarrollo, pasadores y aplastamiento:** los de la zapata aislada, por columna.

## Varias columnas (D-143, D-145)

- **Reacciones:** con las cargas de las columnas, la resultante de todas (con su pedestal y el relleno que desplazan) y
  de los pesos se reparte como con una columna; la mala ubicación usa la carga total.
- **Flexión:** en cada dirección, en las caras de cada columna y en secciones cada 50 mm fuera de las columnas, con el
  cuerpo libre del lado que tiene menos columnas (los dos si empatan): las reacciones de los pilotes con su brazo y su
  cabeza, las columnas de ese lado (su fuerza vertical, su momento y su cortante a h/2 + pedestal) y el peso. Así sale
  el momento negativo entre columnas. Sin la carga de una columna de ese lado (cargas de los pilotes), la sección no se
  calcula de ese lado; si no se puede de ninguno, "Flexion: secciones" queda INCOMPLETO.
- **Franja de cada columna (D-145):** con las columnas alineadas a lo largo de X (o de Y), en la otra dirección; si no
  están alineadas, en las dos. Su ancho es el lado de la columna más d/2 a cada lado (recortado con el cabezal). Se
  analiza por secciones dentro de su ancho, con el mismo cuerpo libre de la flexión a todo el ancho: las caras de las
  columnas que tocan la franja y secciones cada 50 mm fuera de ellas, del lado con menos columnas de la franja (los dos
  si empatan). Entran los pilotes con la fracción de 13.4.6.7 según la distancia de su centro al borde de la franja más
  la tolerancia, las columnas que tocan la franja con toda su carga y el peso sobre ella. Se revisan la sección de mayor
  momento positivo (malla inferior) y la de mayor negativo (superior): resistencia y εt con el código de vigas en modo
  cimentación y As mínimo del cabezal en el ancho de la franja; y el cortante a d de las caras de sus columnas con +ΔR y
  el Vc del cabezal. Las revisiones se llaman "Franja de la columna: …" y su nota dice la columna, la dirección de las
  barras y la sección. Con columnas alineadas da los voladizos desde las caras. La franja central γs no aplica con varias
  columnas.
- **Cortante y punzonamiento:** cortante en una dirección a d de las caras de cada columna (sin las secciones que caen en
  otra columna) y límites CRSI por columna, con el mismo criterio de cuerpo libre (D-145); punzonamiento de cada columna y, si los perímetros a d/2 de varias se
  traslapan, del perímetro común (la caja que las contiene), con el mismo criterio de cuerpo libre.
- **Desarrollo, pasadores y aplastamiento:** desarrollo desde la cara de cualquier columna más cercana al borde;
  pasadores y aplastamiento por columna, con su carga.
- **Esquinas recortadas:** solo con una columna; con varias, fuera del alcance (D-145, D-152).

## Esquinas recortadas (D-141)

Con `clipped_corners` el cálculo usa el contorno real: el área y el peso (en el centroide del contorno, que entra en el
reparto de las reacciones), el peso más allá de cada sección, el ancho de cada sección (la cuerda del contorno) con las
barras que la cruzan en la flexión de las caras y en el cortante, el perímetro de punzonamiento recortado con el
contorno, la distancia de los pilotes a los bordes y, en cada recorte, el cortante de esquina (P4) en la sección paralela
al recorte a dp/2 + d (d ≤ 330 mm) del pilote más cercano; P3 solo en las esquinas sin recortar. El despiece da barras de
largo variable (de borde a borde del contorno menos el recubrimiento, medido a lo largo de la barra) y el dibujo, el
contorno real. El As mínimo, la separación y la franja central se revisan con las mallas completas.

## Bielas y tirantes (`method = "stm"`, D-200, D-201)

El STM es solo para diseño (decisión del usuario, D-201): el usuario no declara la malla; el modelo 3D de bielas y
tirantes (D-198, D-199) propone el refuerzo y verifica ese mismo armado, en lugar del cortante en una y dos direcciones
(ACI 13.2.6.5 y 13.4.6.5; NSR-10 C.15.5.3, que solo sustituyen el cortante). Las demás verificaciones (pilotes,
geometría, **flexión por secciones**, mínimos y separación de la malla de fondo, desarrollo, pasadores y aplastamiento)
se mantienen sobre el cabezal con el armado propuesto.

- **NSR-10 C.15.5.3:** con un pilote a más de 2·(h − empotramiento) del eje de la columna, el STM queda BLOCKED y el
  cabezal se verifica por secciones; si se permite, los puntales van con C-A.3.2.2(b).
- **ACI 23.4.4 por dirección (R13.2.6.5):** en x y en y, en las caras de la columna, con Vu de 13.4.6.7, bw el ancho del
  cabezal, d la promedio de la malla inferior, θ de la diagonal proyectada (de la columna al pilote más lejano) y λs de
  23.4.4.1. Si cumplen las dos direcciones, las bielas interiores van con la fila (e) de la Tabla 23.4.3(a) (0.75); si
  no, con la (f) (0.4).
- **Modelo (hipótesis del módulo):** nudos inferiores en el centroide ponderado de las franjas inferiores (Σ As·d / Σ As;
  al principio, el de la malla provisional, y el STM se repite hasta 5 veces hasta que coinciden a 5 mm; si no, o si el
  brazo deja de ser positivo, FAIL) y superiores a la misma distancia de la cara superior (brazo 2d − h); cada pilote en
  su nudo central con su reacción del cabezal rígido (+ΔR) y cada columna por el bloque de compresión de su sección y la
  tracción de sus barras (D-215, abajo), que cierran el equilibrio (el peso baja por las columnas). Una combinación del STM por caso mayorado.
- **Tirantes (D-224):** los de las caras van en franjas de pilote a pilote. Si con ellas no hay equilibrio en un escenario (en el cabezal
  de dos pilotes, el empuje a lo ancho), también en la malla, en x o en y, con las barras que caen en wt; si no alcanzan, la malla se
  hace más densa. Los
  verticales solo bajo la columna (la mitad de sus barras y de sus pasadores) o sobre un pilote (`pile.anchorage`). Las barras oblicuas
  en 3D son bielas.
- **Franjas:** una por cadena de tirantes horizontales colineales, en su dirección, de cara a cara menos el recubrimiento,
  con las barras del mayor Ats,req de la cadena (en capas si hace falta, hasta `max_layers`). Ancho: el del pilote; en la capa
  intermedia, wt = 2·(h − d). Las que se cruzan en planta van en niveles distintos, apilados
  desde el recubrimiento; si una no cabe, «Tirante: franja» FAIL.
- **La pila de barras de cada cara (D-213):** las franjas conservan sus niveles. Cada fila de la malla comparte el nivel de las
  franjas paralelas si ahí no hay franjas en otra dirección y su barra no es más gruesa que el nivel; si no, va en un nivel
  propio encima. Dos barras que se cruzan nunca quedan en el mismo nivel. La flexión usa la d real: el centroide, ponderado por
  As·cos²θ, de la malla y las franjas.
- **Malla de fondo:** fuera de las franjas paralelas, la menor barra permitida con As = mín(As,mín, ρt·b·h) por metro y
  la separación máxima del perfil (D-140); la superior, solo si el modelo pide tirantes arriba o si la pide el momento
  negativo por secciones, descontando las franjas superiores (D-210).
  En un cabezal rectangular, si no cumple la franja central de la dirección corta (γs), la malla inferior se junta en ella
  (`band_spacing`) o en todo el ancho. Una franja del STM cuenta en la franja central solo si cae entera dentro (D-217).
- **Entrada de la columna (D-215):** en cada caso, P, Mx y My se equilibran con un bloque rectangular de compresión de esfuerzo
  φ·0.85·f'c como máximo (el φ del aplastamiento) y la tracción de las barras en su línea (D-213, abajo). La compresión entra por los
  centroides de las cuatro partes del bloque (cuadrantes a ±c/4 con carga centrada) y el cortante, en proporción a ellas. Las barras
  no toman compresión. Si ningún bloque equilibra las fuerzas, FAIL: aumentar la columna o f'c. El aplastamiento de toda columna sale
  en «Cabezal: aplastamiento en la columna».
  - En la salida, `stm.column_entry`: por caso y columna, `N [kN]`, `Mx [kN.m]`, `My [kN.m]`, `Vx [kN]`, `Vy [kN]` (al nivel de los nudos
    superiores), `resists`, el esfuerzo `p [MPa]`, el bloque `C [kN]`, la tracción `T [kN]` y `Nc [kN]`, la carga del cabezal que baja por
    la columna.
- **Nivel de los nudos (D-201, D-216):** los nudos inferiores van en el centroide de las franjas inferiores. Si las pasadas no coinciden,
  todo el refuerzo inferior sube hasta los nudos: el recubrimiento inferior del resultado, la cartilla y el plano ya lo incluye. En la
  salida, `stm.bottom_lift [mm]` (solo si suben).
- **Columna en tracción (D-210):**
  - Si el modelo no cumple con acero solo abajo y arriba, se agrega una **capa intermedia** de franjas en x y en y, en dos
    niveles de barras: en el nivel más bajo donde las barras verticales ya están desarrolladas sobre su gancho y, si ahí no cumple, cada
    50 mm más arriba (hasta cinco veces). Entra en el despiece («franja intermedia N»), la cartilla y el plano (vista de la
    capa). No se declara como entrada.
  - Un tirante a más de 5 mm de la capa que lo arma no cumple («Tirante: franja»).
  - En la salida, `stm.column_tension`: `cases` (los casos con tracción) y `middle_layer [mm]` (la cota de la capa sobre la cara inferior,
    o nulo sin ella).
- **Pilote en tracción (D-225):** si las barras del pilote no se anclan en los nudos superiores, sus tirantes llegan solo hasta donde
  terminan menos ℓdh. Si un pilote tira, a esa cota va una capa de franjas de pilote a pilote («franja pilotes N», código T), que no se
  declara. Hacia abajo las barras siguen en el pilote, y su largo ahí es diseño del pilote.
  - En la salida, `stm.pile_tension` (solo si hay capa): `layer [mm]`, su cota sobre la cara inferior, y `piles`, los pilotes que tiran.
- **Sistema sismorresistente (D-226):** con el nivel `special` de ACI, el STM exige declarar el Ωo que ya multiplica al sismo
  (`seismic.overstrength`, ver [STM](stm.md)); sin él, BLOCKED.
- **Malla de las caras laterales (ACI 23.5, D-229):** con los pilotes y las columnas en una fila paralela a x o a y, el programa propone
  una malla ortogonal en planos paralelos a la fila si una biela interior queda muy cerca del borde (23.5.3(b)) o si con ella se cumple
  23.4.4. Las bielas interiores van con βs = 0.75 (fila (d)) y λs = 1. En otro arreglo de pilotes, BLOCKED: ampliar el cabezal.
  - «Malla lateral: acomodo»: si las barras caben entre las demás, la mayor separación después de correrlas y los ganchos.
  - En la salida, `stm.reinforcement.side_mesh` (solo si la lleva): `axis`, `designation`, `spacing` (mm) y `planes`. En la cartilla,
    los grupos «malla lateral horizontal» y «malla lateral vertical».
- **Desarrollo de la malla inferior (D-229):** no se revisa en la dirección en que ningún caso la tracciona.
- **Flexión por secciones:** cada franja aporta As·cos²θ en la dirección de cada sección (θ entre la franja y la
  dirección de las barras de la sección; hipótesis de Wood–Armer), más la malla de fondo que cruza la sección.
- **Salida:** `stm` en el cabezal (fila, niveles, casos, nudos, barras con sus fuerzas, placas, 23.4.4, avisos y
  `reinforcement` con las franjas, sus centroides, los tirantes verticales y la malla de fondo), las figuras
  `stm_<cabezal>_planta.svg` y `stm_<cabezal>_alzado.svg` y las vistas de las franjas en el plano (ver [Dibujo](#dibujo-d-138-d-166)); la cartilla y el DL-NET
  con las barras de las franjas (también oblicuas).
- **Escenarios (D-202, D-218):** un modelo por escenario (los casos proporcionales son uno solo), con el tope de la GO repartido. Las
  franjas son la envolvente: los tirantes de distintos escenarios en la misma posición y cara (paralelos dentro de
  `chain_angle`, ejes a no más de la mitad del menor ancho de franja, tramos que se solapan o se tocan) son una sola
  franja con el mayor Ats,req; el nivel de los nudos sale de esas franjas y cada escenario se verifica con su modelo
  contra ellas (la nota de cada verificación empieza por su escenario, «E1: …»). En la salida, `stm.method`,
  `stm.scenarios` (por escenario: `scenario`, `cases`, `nodes`, `members`, `plates`), en cada franja `scenarios` (las
  barras y el Ats,req que cubre en cada uno) y en cada vertical su `scenario`; las figuras van por escenario,
  `stm_<cabezal>_<escenario>_planta.svg` y `_alzado.svg`.
- **Lo que propone el armado (D-203):**
  - **Barras de la columna y pasadores (D-213):** son dos grupos. Las **barras de la columna** (`columns[].bars`) entran al
    cabezal con gancho de 90° (o de 180° si la pata no cabe), a c/2 − `cover` − estribo mínimo − db/2 del eje. Los **pasadores**,
    a c/2 − recubrimiento del cabezal, se agregan solo si aquellas no alcanzan:
    - por área: lo que falte para 2 × el mayor Ats,req de los tirantes verticales (cada uno toma la mitad, D-201), 0.005·Ag y la
      compresión sobre φBn;
    - por anclaje: si con las barras de la columna el modelo falla por anclaje o por ángulo en todos los niveles, los pasadores
      toman toda la tracción y las barras de la columna siguen entrando, sin contar en ella.

    Los pasadores declarados se conservan y cuentan. Los propuestos salen de `stm.reinforcement.bars`, con aviso «es diseño de la
    columna» si el tirante pide más que las barras de la columna.
  - **Una sola ubicación:** la cota del gancho (sobre toda la pila inferior), la línea y la orientación de la pata de cada grupo se
    calculan una vez y las usan el modelo, los anclajes, la memoria, la cartilla, el `.dli` y los planos. Si el modelo no cierra con
    la ubicación del armado que propone, FAIL.
  - **Cabida de la pata:** «Gancho: cabida de la pata» compara la pata con el espacio dentro del recubrimiento. La de las barras
    verticales va hacia adentro y, si no cabe, hacia afuera; antes de fallar se prueban el gancho de 180° y, en los pasadores, otras
    barras.
  - **Acomodo en planta (D-221):** ninguna barra ocupa el sitio de otra. «Barras: choque en planta» compara lo necesario con lo
    disponible (barras por capa en las franjas; distancia entre ejes en mm en lo demás):
    - las barras de las franjas superiores e intermedias y las filas de la malla superior se corren para pasar entre las barras de la
      columna y los pasadores (una en cada esquina y las demás parejas por los lados; los pasadores, en los huecos);
    - las de las franjas inferiores e intermedias caben entre las barras del pilote (`pile.anchorage`, a `pile.cover`) con cualquier
      giro de su canasta; si no caben, el programa usa otro diámetro o más capas. Sin barras en el pilote no hay nada que revisar;
    - las patas de los ganchos bajo la columna van en dos niveles: las que van a lo largo de Y, un diámetro más arriba (`rise`);
    - dos franjas que se montan en planta van en niveles distintos.

    - cada barra de una franja termina en el recubrimiento (D-222): en las oblicuas, las exteriores son más cortas, salen en la cartilla
      con su largo («franja inferior 1 (2)») y el anclaje de la franja se revisa con la más corta.

    Si algo no cabe, FAIL con el motivo. No se revisan las patas contra las barras de un pilote bajo la columna, los pilotes mal
    ubicados ni la malla de fondo sobre los pilotes, que se corre en obra.
  - **Anclaje del pilote:** con un tirante vertical sobre un pilote, `pile.anchorage` se conserva si alcanza; si no, se
    propone (n = máx(`min_count`, ⌈Ats,req/Ab⌉), la designación de menor área) con el aviso «es diseño del pilote».
  - **Extremo de las franjas:** sin `end` declarado, por franja: recto → gancho de 90° → gancho de 180° → diámetro menor con
    más barras, el primero que ancla con el largo que mide la verificación; si nada alcanza, FAIL con las salidas.
  - En la salida, `reinforcement.dowels` (columna y pasadores propuestos), `reinforcement.starters` (los dos grupos: barra, número,
    `end`, `foot`, la cota del gancho en mm, `rise`, lo que suben las barras con la pata a lo largo de Y, `line`, `leg` y `tension`, si toma la tracción), `reinforcement.pile_anchorage`, el `end` de cada
    franja y el `Ats,req [mm2]` de cada tirante vertical. Si la malla toma tirantes (D-224), `reinforcement.mesh_ties`: escenario, barras del
    modelo, cara, dirección, eje, ancho, `Ats,req [mm2]` y las barras que lo arman.

## Dibujo (D-138, D-166)

Las vistas de la zapata aislada ([zapatas.md](zapatas.md)), con el refuerzo presentado igual, y los pilotes como el
plano de despiece de cabezales de referencia (sin su refuerzo):

- **Contorno** en la capa `CABEZAL`; con `clipped_corners`, el contorno real y el recubrimiento corrido a él.
- **Plantas:** los pilotes a trazos en la capa `PILOTES`. Dos plantas de geometría, cada una con la marca del centro y
  el nombre de cada pilote (el del cuadro), para que las cadenas no se monten:
  - **a bordes** (`<cabezal>_geometria.svg`): las caras de las columnas abajo y a la izquierda (como la zapata), la
    cadena de los bordes de los pilotes arriba (en x) y a la derecha (en y), la cota del diámetro de un pilote (`Ø.40`) o
    la de su lado y, en cada esquina recortada, lo que quita el recorte en cada uno de sus dos bordes;
  - **a ejes** (`<cabezal>_geometria_ejes.svg`): la cadena de los ejes de las columnas desde los bordes abajo y a la
    izquierda, con los totales, la de los centros de los pilotes arriba y a la derecha y, con una columna, las cotas del
    eje de la columna al centro de cada fila de pilotes.
- **Cortes X-X e Y-Y** por las columnas: bajo el cabezal, los pilotes de esa dirección en proyección (el empotramiento a
  trazos dentro del concreto y un tramo visible de 24 mm de papel con corte ondulado). En la franja de los pilotes, la
  cadena de sus bordes y la de sus centros desde los bordes del cabezal; junto a los pilotes de los extremos, el
  empotramiento y el recubrimiento inferior (`bottom_cover`). La cadena de las zonas, el largo total y los rótulos de
  las barras inferiores quedan debajo de los pilotes.
- **Mallas de un cabezal con el STM (D-227):** las mismas vistas, aligeradas.
  - **Plantas:** los rótulos afuera, con una llamada a su barra, y sin las cotas de las patas ni de la columna. Junto a un borde
    inclinado, las barras seguidas de largos distintos son una sola zona: se dibujan la más corta y la más larga, con un rótulo como
    `10#6 C/.10 L=1.38 a 2.53 (CP3-02 a 11)`. El largo de cada marca está en la cartilla.
  - **Cortes:** las mallas y las barras de la columna, con un rótulo por zona, sin las cadenas de los pilotes, de las zonas ni de las
    caras de la columna.
- **Franjas del STM (D-223):** no van en las plantas ni en los cortes de la malla.
  - **Plantas** `<cabezal>_planta_franjas_<inferior|intermedia|pilotes|superior>.svg`: cada barra de una capa en su sitio, el código de cada franja
    (I1, M1, T1, S1…) fuera del contorno y las cotas de los ejes de las rectas. Si una cara tiene más de cuatro franjas y las hay rectas y
    oblicuas, salen por separado (`_rectas` y `_oblicuas`).
  - **Cortes** `<cabezal>_corte_franjas_<x|y>.svg` (D-227): cada barra que cruza el plano por el centro de las columnas, en su sitio y en
    su capa, con el código de su franja; las franjas paralelas al plano que lo tocan, como una línea, y las cotas de la capa más baja de
    cada cara.
  - **Malla lateral** (D-229, solo si la lleva): `<cabezal>_malla_lateral.svg`, una cara con una barra representativa por dirección, y
    `<cabezal>_corte_malla_lateral.svg`, los planos a lo ancho.
  - **Cuadro** (`<cabezal>_cuadro_franjas.svg`): una fila por cada largo de las barras de cada franja, con su marca de la cartilla.
- **Cuadro de pilotes** (`<cabezal>_cuadro_pilotes.svg`; en el DXF, a la derecha con las dos plantas de geometría y la
  cartilla):
  nombre, centro (x, y) en metros respecto al centroide del cabezal, sección y empotramiento.
- **Planta de localización:** el cabezal con su contorno real y sus pilotes a trazos, sin nombre.

## Diseño (D-141)

Un proyecto de diseño trae `pile_cap_design` y `caps` en lugar de `pile_caps`; `concrete` va sin `fc` (lo elige el
diseño) y `soil`, `reinforcement_steel`, `detailing` y `drawing` son los del proyecto de verificación. `run` lo detecta
por `pile_cap_design`; también `structurelab-rc design-pile-caps <diseño.json> --output <carpeta>`. Escribe
`proyecto.json` (un proyecto de verificación con los cabezales diseñados, que `run` verifica a continuación con su
memoria, cartilla y DXF) y `resumen.json` (por f'c, los arreglos probados de cada cabezal con su costo o por qué no
tienen solución).

| Campo de `pile_cap_design` | Unidad | Descripción |
| --- | --- | --- |
| `fc_options` | MPa | Resistencias comerciales que se evalúan. Todos los cabezales del proyecto llevan el mismo f'c: gana el de menor costo total. |
| `prices` | | `concrete_per_m3` (por f'c, clave en MPa como texto), `steel_per_kg` y `pile_each` (cada pilote), en la moneda del usuario. |
| `pile` | | `shape`, `size` y `embedment`, como en el cabezal. |
| `pile_spacing` | mm | Separación mínima entre centros de pilotes, L (mayor que el tamaño del pilote). |
| `edge_distance` | mm | Distancia del centro de los pilotes al borde del cabezal, E (mayor que medio pilote). |
| `max_piles` | | Máximo de pilotes por cabezal, hasta 16 (16 si no se declara; D-152). |
| `h_min`, `h_step`, `h_max` | mm | Espesores que se prueban. |
| `cover`, `bottom_cover`, `fill_height`, `pedestal_height`, `surcharge_dead_kNm2`, `surcharge_live_kNm2`, `mislocation_mm` | | Como en el cabezal. |
| `bars`, `spacing_step` | | Barras de las mallas y paso de su separación (mm). |
| `ends` | | Extremos de las barras: `bottom`, `top` y `dowels` (D-134). |
| `dowel_bars` | | Barras de los pasadores. |
| `method` | | `sections` (por omisión, la guía CRSI, D-141) o `stm`: cada candidata es un cabezal con el modelo de bielas y tirantes, que propone su armado (D-201, D-203; D-209). Con `stm` no se usan `spacing_step`, `ends` ni `dowel_bars`: el STM propone los pasadores que falten a las barras de la columna (`column.bars`, obligatorias, D-213). El proyecto exige `detailing` (el acero se cuesta con la cartilla del armado propuesto). |
| `stm` | | Con `method = stm`: las opciones del STM del cabezal (`grid_spacing`, `joint_fraction`, `geometry`, `time_limit`, `chain_angle`, `reinforcement`), y `search_time_limit` (s, 3600 por omisión), el tope de tiempo de toda la búsqueda. Sin `reinforcement.bars`, las franjas y los pasadores usan `bars`. |

| Campo de `caps[]` | Descripción |
| --- | --- |
| `id` | Identificador único. |
| `quantity` | Obligatorio (D-159): las veces que se construye; pasa al cabezal diseñado. |
| `loads_from` | `column`: `loads` de la columna; el diseño elige el número y el arreglo de los pilotes y el cabezal. `piles`: `piles[]` con `id`, `x`, `y` (mm, desde el eje de la columna) y `loads`, y `reactions_include_weight`; el arreglo queda declarado y se diseña solo el cabezal. |
| `column` | `cx`, `cy` (mm), `cover` (opcional, D-210, como `columns[].cover`) y `bars` (obligatorio con `method = stm`, D-213, como `columns[].bars`). Con cargas de la columna va en el centroide del grupo. El diseño es de una columna (D-141): por eso `column` y no `columns`; el cabezal diseñado sale con `columns` de una columna, `C1`. Los cabezales de varias columnas se verifican (D-143) y su diseño queda para una fase siguiente. |
| `clipped_corners` | Solo con cargas de los pilotes: los recortes declarados (D-141). |

Arreglos que se prueban con cargas de la columna (familias generadas con L y E; las distancias irracionales se redondean
hacia arriba al milímetro): mallas nx × ny, el triángulo de tres pilotes con las dos esquinas superiores recortadas
paralelas a sus lados a E de ellos, mallas con un pilote en el centro de cada celda (a L·√2, cinco, ocho, trece…) y
filas desplazadas (a L·√3/2, de k y k − 1 o todas de k), cada una también girada 90°; no se prueban las de relación de
lados mayor que 2.5 con más de tres pilotes. El cabezal es el rectángulo que encierra los pilotes más E.

Con `method = stm` (D-209) las candidatas (arreglo y espesor) se toman de menor a mayor cota inferior del costo (pilotes,
concreto y retracción mínima) y la búsqueda para en la primera cuya cota no baja del mejor costo hallado. Lo geotécnico y
lo declarado se revisan antes, sin el STM; un FAIL del STM con un espesor no cierra el arreglo. Con `--workers` (por
omisión, la mitad de los núcleos lógicos, D-214) los escenarios de las candidatas se resuelven en paralelo y las candidatas se
toman en orden: el resultado no cambia salvo que se alcance el tope de tiempo, que deja la mejor solución hallada con un
aviso. `run` y `report` reparten igual los escenarios de un cabezal que se verifica. `resumen.json` agrega, por cabezal,
`stm`: cuántas candidatas corrieron el STM (`evaluated`), los descartes por motivo (`discards`: `soil`, `declared`,
`geometry`, `crossings`, solo la cabida por cruces entre bielas, y `stm`, otras fallas del STM), las verificaciones que
mandan en estos últimos (`checks`), la fracción descartada solo por cruces (`crossings_share`), el tope de tiempo
(`time_limit`) y las candidatas en el orden en que se tomaron; y `warnings`, que la CLI imprime: el tope alcanzado, los
modelos que cortó el tope de la optimización geométrica, la muerte de un proceso (D-214) y, si la mitad o más de las que
corrieron el STM se descartó solo por cruces, el aviso de D-204.

La búsqueda empieza en n0 = máx(2, ⌈máx P/(η·fs·Qa)⌉) pilotes con las cargas de servicio y sube hasta `max_piles`; se
para cuando el costo de los pilotes y del concreto mínimo ya no puede ganar. Para cada arreglo, los espesores desde
`h_min`: la malla inferior más liviana que cumple (con la franja central en la dirección corta de los rectangulares) con
sus pasadores, y la superior más liviana que completa el momento negativo y la retracción (D-140). Cada candidato lo
aprueba la verificación completa del cabezal; el costo es concreto, acero (la cartilla con `detailing`, D-127; si no,
barras rectas) y pilotes.

## Plantilla de ETABS

Como la de zapatas ([etabs](etabs.md)), con `pile_caps` y `etabs_files` (`service`, `factored` y `combinations`). Todos
los cabezales de una plantilla toman las cargas de la misma fuente, la que declara `loads_from`:

| Campo | Descripción |
| --- | --- |
| `pile_caps[].columns[]` | Las columnas como en el cabezal, sin `loads`, con `column_unique_name` (obligatorio), `angle` (eje local 2 respecto a X, grados; 0 por omisión) y `cover` (opcional, D-210). |
| `pile_caps[].columns[].column_unique_name` | Obligatorio: el Unique Name declarado de cada columna. Con cargas de las columnas, de él se leen sus reacciones en "Joint Reactions" (P = FZ, Vx = −FX, Vy = −FY, Mx = −MX, My = −MY). Con `etabs_files.locations`, la primera columna se busca en esa tabla ("Joint Location", la ubicación de las columnas) para la planta de localización. |
| `pile_caps[].column_station` | Opcional, con cargas de los pilotes (D-143): la estación (m) de la base de las columnas en "Element Forces - Columns"; sus fuerzas mayoradas pasan a `columns[].loads` (P = −P; V y M, las de ETABS en la cara positiva, la del cabezal, sin cambiar el signo). Convención validada por el usuario (D-144). |
| `pile_caps[].etabs_station` | Cargas de los pilotes: la estación (m, como la escribe ETABS) de "Element Forces - Columns" de la que se toman. Debe existir en la tabla para cada pilote. |
| `pile_caps[].piles[].etabs_unique_name` | Unique Name del elemento que modela el pilote. |
| `pile_caps[].piles[].angle` | Ángulo del eje local 2 respecto a X global, en grados (por omisión 0: eje 2 = X, eje 3 = Y). |
| `etabs_files.locations` | Opcional: la tabla "Point Object Connectivity" de ETABS (`Joint Location.xlsx`) con la ubicación de las columnas. Cada cabezal recibe la ubicación de su columna y sale en la planta de localización (D-130). |

Ejes locales de ETABS (D-144): el eje 2 paralelo a X global y con su sentido, el 3 paralelo a Y y con su sentido, y el 1
= 2 × 3, hacia arriba; si un elemento tiene los ejes rotados, se declara su `angle`. V2 y V3 son los cortantes en la
dirección y el sentido de los ejes 2 y 3; M2 y M3, los momentos alrededor de ellos (regla de la mano derecha). ETABS
reporta las fuerzas internas sobre la cara positiva del corte (la del tramo de abajo): en la cabeza de un pilote, la acción
del cabezal sobre el pilote; en la base de una columna, la de la columna sobre el cabezal.

De los pilotes se leen `P`, `V2`, `V3`, `M2` y `M3` (kN, kN-m) y se toma la acción opuesta sobre el cabezal:
P = −P, Vx = −V2·cos θ + V3·sen θ, Vy = −V2·sen θ − V3·cos θ, Mx = −M2·cos θ + M3·sen θ y My = −M2·sen θ − M3·cos θ
(con θ = 0: Vx = −V2, Vy = −V3, Mx = −M2, My = −M3). De las columnas (`column_station`), la misma sin cambiar el signo
de V y M. Las filas Max y Min son dos casos.

### Plantilla de diseño de ETABS (D-141)

El proyecto de diseño con `etabs_files` y, en cada elemento de `caps`, `column_unique_name` (obligatorio, en el cabezal y
no en `columns`, porque el diseño es de una columna). Con
`loads_from: column` las cargas salen de las reacciones de esa columna en "Joint Reactions" y el cabezal no lleva
pilotes (los elige el diseño). Con `loads_from: piles` cada pilote lleva `etabs_unique_name` (y `angle`, si aplica) y el
cabezal `etabs_station`, como en la plantilla de verificación; sus coordenadas son desde el eje de la columna. Todos los
cabezales toman las cargas de la misma fuente. Con `etabs_files.locations`, la ubicación de la columna pasa al cabezal
diseñado (planta de localización, D-130). `run` importa (`diseno.json`), diseña (`proyecto.json`, `resumen.json`) y
verifica.

## Salida

`pile_caps[]` en `resultado.json`: geometría (con `columns`, sin sus cargas), pilote y pilotes, pesos, armado, cargas, la reacción de cada pilote en
cada caso (`reactions`, con ΔR) y las verificaciones con su caso.
