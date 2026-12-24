# Notas de los artículos de bielas y tirantes (STM)

Fuente de verdad del módulo STM (fase 0, 2026-12-04; versionada en `docs/stm/`, decisión del usuario). Resumen con
palabras propias: sin texto ni figuras copiadas de los artículos; los datos numéricos (cotas, cargas, tablas) se
transcriben como datos. Los PDF quedan en `references/stm/` (ignorada por Git) y no se releen salvo que el usuario lo
pida. Lo que no se pudo leer con seguridad (valores que solo están en figuras, lecturas de cotas) va marcado
**[VERIFICAR]**.

Artículos, en `references/stm/`:

| Clave | Archivo | Referencia |
|---|---|---|
| HGS19 | `Gilbert y Song (2019), A Python script for adaptive layout optimization of trusses.pdf` | He, Gilbert y Song (2019). *A Python script for adaptive layout optimization of trusses*. Struct. Multidisc. Optim. 60, 835–847. |
| HG15 | `He_Gilbert_2015_NOTES.md` (resumen del usuario; sin el PDF) | He y Gilbert (2015). *Rationalization of trusses generated via layout optimization*. Struct. Multidisc. Optim. 52(4), 677–694. |
| FG20 | `Fairclough_Gilbert_2020_MILP_crossover.pdf` | Fairclough y Gilbert (2020). *Layout optimization of simplified trusses using mixed integer linear programming with runtime generation of constraints*. Struct. Multidisc. Optim. 61(5), 1977–1999. |
| X20 | `main.pdf` | Xia, Langelaar y Hendriks (2020). *Automated optimization-based generation and quantitative evaluation of strut-and-tie models*. Comput. Struct. 238, 106297. |
| X22 | `1-s2.0-S0141029622006095-main.pdf` | Xia et al. (2022). Eng. Struct. 266 (varias combinaciones de carga, MOST). |
| X24 | `1-s2.0-S0141029624010605-main.pdf` | Xia, Liew, …, Gilbert (2024). Eng. Struct. 316 (ground structure frente a continuo). |
| LG23 | `1-s2.0-S2352012423013826-main.pdf` | Larraín y Gutiérrez (2023). *Optimization procedure for the Strut-and-Tie method considering the stiffness of concrete in compression*. Structures 57, 105294. |

Convención de estas notas: ecuaciones numeradas `[Xnn-k]` con la ecuación del artículo entre paréntesis; unidades del
artículo, y en mm, N, MPa cuando se convierten.

---

## HGS19: He, Gilbert y Song (2019), script de layout optimization con *member adding*

Implementación de referencia para F1–F4a (decisión del usuario): se reescribe con la arquitectura de la SPEC (highspy,
dataclasses, pruebas); no se copia el script.

### Ecuaciones

- [HGS19-1] (ec. 1a–1e) LP de una carga: min V = lᵀa; B·q = f; q ≥ −σ⁻·a; q ≤ σ⁺·a; a ≥ 0. B es de 2n × m, con los
  cosenos directores; σ⁺ y σ⁻, las tensiones límite de tracción y compresión. Es la misma formulación que [X24-1].
- [HGS19-2] (ec. 2) Varias cargas: B·q_k = f_k para k = 1…p, con los límites de tensión en cada caso y una sola a.
- [HGS19-3] (sección 2.3) Costo por nudo de Parkes (1978): en el objetivo, l̃ᵢ = lᵢ + s, con s una longitud ficticia;
  penaliza las barras cortas.
- [HGS19-4] (ec. 3a–3c) Problema completo: min l̃ᵀa con [HGS19-2] y a ≥ 0. Sigue siendo un LP. Una ground structure
  completa tiene hasta n(n − 1)/2 barras.
- [HGS19-5] (ec. 4 y ec. 12 del apéndice A) Criterio de *member adding*: para cada barra potencial i,
  εᵢ = Σ_k max(σ⁺·Bᵢᵀu_kᵢ, −σ⁻·Bᵢᵀu_kᵢ) / l̃ᵢ ≤ 1, con u_k el desplazamiento virtual (el multiplicador dual de la
  ecuación de equilibrio del caso k). Si alguna barra lo viola, se agregan las más violadas y se vuelve a resolver.
  Por dualidad fuerte, al terminar sin violaciones la solución es la del problema completo.
- [HGS19-6] (ec. 5–6) Columna de B de la barra i entre los nudos I y II, con X = x_II − x_I, Y = y_II − y_I y l su
  largo: [−X/l, −Y/l, X/l, Y/l] en los grados de libertad (x_I, y_I, x_II, y_II); los grados restringidos por apoyos se
  anulan (coeficientes 0–1 por grado de libertad).
- [HGS19-7] (ec. 7) Número de barras a agregar en cada iteración, con m_P las barras potenciales que quedan fuera y m_V
  las que violan: Δm = α·m_V si m_V ≥ β·m_P; α·β·m_P si β·m_P > m_V > α·β·m_P; m_V si α·β·m_P ≥ m_V; con α = β = 0.05.
  El script lo implementa como Δm = ⌈min(m_V, α·max(β·m_P, m_V))⌉ **[VERIFICAR]**: el script usa el número de barras
  del conjunto actual donde la ecuación usa m_P; se decide en el plan de F2.
- [HGS19-8] (apéndice A, ec. 10–11) Dual: max W = Σ_k f_kᵀ·u_k, con Σ_k z_k ≤ l̃, −z_k/σ⁻ ≤ Bᵀu_k ≤ z_k/σ⁺ y z_k ≥ 0
  (W: trabajo virtual de las cargas).

### Detalles de la implementación de referencia (para reescribir, no para copiar)

- Dominio: polígono (con shapely en el original), con huecos por diferencia de polígonos. Nudos: una malla entera de
  (ancho + 1) × (alto + 1) puntos, con los que caen dentro del dominio o en su borde.
- Barras potenciales: todos los pares de nudos; sin costo por nudo, se descartan las solapadas con la prueba
  mcd(|Δx|, |Δy|) = 1 sobre la malla entera (una barra con un nudo intermedio de la malla es redundante); con costo por
  nudo (s ≠ 0) se conservan todas, porque la barra larga ya no equivale a las cortas. En dominios no convexos se
  descartan las que no quedan contenidas en el polígono (contenida o sobre su borde).
- Conjunto inicial: solo las barras de largo ≤ 1.42 (vecinos ortogonales y diagonales de la malla unitaria).
- Parada de *member adding*: εᵢ > 1.0001 cuenta como violación; hasta 100 iteraciones.
- Desplazamientos virtuales: el negativo del dual de la restricción de equilibrio, en el original con cvxpy. Con HiGHS
  hay que verificar el signo de los duales.
- Dibujo: barras con a ≥ 10⁻³·máx(a); rojo si la fuerza es ≥ 0 en todos los casos, azul si es ≤ 0 en todos, gris si
  cambia de signo entre casos.

### Casos de validación

Todos con tensiones σ⁺ = σ⁻ = σ0 = 1 y P = 1 salvo que se diga otra cosa; volúmenes en múltiplos de P·L/σ0.

- **HGS-1, voladizo (Fig. 4):** dominio de 2L × L (ancho 20 y alto 10 unidades en el script, L = 10); todo el borde
  izquierdo empotrado (todos sus nudos fijos en x e y); carga P vertical hacia abajo en el centro del borde derecho
  (x = 2L, y = L/2). Solución exacta de Michell: V = 7.024707829·P·L/σ0 (Graczykowski y Lewiński 2010).
  - Tabla 1 (divisiones / nudos / barras / volumen): 20 × 10 / 231 / 16 290 / 7.0747; 40 × 20 / 861 / 225 848 /
    7.0454; 60 × 30 / 1891 / 1 086 938 / 7.0376. Con y sin *member adding* dan el mismo volumen (cinco cifras).
  - Tabla 2 (con MOSEK, divisiones / volumen / error %): 80 × 40 / 7.0337 / 0.13; 100 × 50 / 7.0312 / 0.092; 120 × 60 /
    7.0300 / 0.075; 140 × 70 / 7.0291 / 0.063; 160 × 80 / 7.0284 / 0.053; 180 × 90 / 7.0279 / 0.046; 200 × 100 /
    7.0275 / 0.039 (con hasta 125 265 288 barras potenciales).
  - **Oráculos exactos para F1:** 21 × 11 = 231 nudos y 16 290 barras sin solapes (de 231·230/2 = 26 565 pares);
    861 / 225 848 y 1891 / 1 086 938. **Oráculos para F2:** los volúmenes de la Tabla 1 a 4 o 5 cifras.
- **HGS-2, costo por nudo (Fig. 6):** el mismo voladizo con s = 1: queda una armadura de pocas barras (solo figura; no
  hay volumen publicado).
- **HGS-3, tensiones distintas (Fig. 7):** 40 × 20 con σ⁺ = 1, σ⁻ = 0.1 y viceversa (solo figuras).
- **HGS-4, media rueda (Fig. 8):** dominio de 2L × L; articulación en la esquina inferior izquierda y rodillo (libre en
  x) en la inferior derecha; carga P hacia abajo en el centro de la base (x = L, y = 0); 20 × 10 divisiones. La
  solución es la media rueda de Michell (arco comprimido con radios traccionados) **[VERIFICAR]** el volumen analítico
  (no está en el artículo; buscarlo o derivarlo).
- **HGS-5, dos casos de carga (Fig. 9):** voladizo con P hacia abajo en la esquina inferior derecha y Q hacia arriba en
  la superior derecha, como casos separados; 20 × 10 (solo figura; las barras que cambian de signo, en gris). Es el
  caso de Chan con dos cargas de HG15 en otra proporción (Chan: P arriba en la esquina superior y Q abajo en la
  inferior, D-187).
- **HGS-6, voladizo con hueco (Fig. 10):** el voladizo de HGS-1 menos el rectángulo [ancho/4, 3·ancho/4] ×
  [alto/4, 3·alto/4]; 40 × 20 y 120 × 60 divisiones (solo figuras). Sirve para el filtro de dominios no convexos.

---

## HG15: He y Gilbert (2015), racionalización (del resumen del usuario, sin el PDF)

Fuente: `references/stm/He_Gilbert_2015_NOTES.md` (resumen técnico del usuario). Se transcribe aquí lo necesario para
F4a y F4b; los **[VERIFICAR]** se derivan analíticamente (decisión del usuario).

### F4a: costo por nudo (longitudes de nudo, Parkes)

- [HG15-1] Objetivo min l̃ᵀa con l̃ᵢ = lᵢ + s, con las mismas restricciones de [HGS19-4] (y peso propio opcional, que
  no se usa en el módulo). Sigue siendo un LP.
- El volumen que se reporta es Σ lᵢ·aᵢ, sin s.
- Valores usados: s de 0.006·L a 0.06·L (L, una dimensión característica): mayor s da una armadura más simple y más
  pesada.

### F4b: optimización geométrica

- [HG15-2] Variables: coordenadas de los nudos, áreas y fuerzas; se admiten armaduras hiperestáticas. Problema:
  min V = l(x, y)ᵀa, con B(x, y)·q = f (no lineal), −σ⁻·a ≤ q ≤ σ⁺·a y a ≥ 0. No convexo: óptimo local.
- [HG15-3] Por barra AB (X = x_B − x_A, Y = y_B − y_A, l = √(X² + Y²)): V_AB = l·a; columna de equilibrio
  [−cos θ, −sin θ, cos θ, sin θ]; gradiente de V_AB respecto a (x_A, y_A, x_B, y_B, a, q) =
  (−X·a/l, −Y·a/l, X·a/l, Y·a/l, l, 0). Jacobianos y hessianos completos (ec. 4–7 del artículo): **resuelto en F4b
  (D-189)**, derivados analíticamente y probados contra diferencias finitas; coinciden con el PDF salvo la fila de q de
  la ec. 7, que el texto lee −Y/l³ y es −Y²/l³ (posible errata).
- **Datos de la GO leídos del PDF de HG15 en F4b (D-189), secciones 3.3–4.2:** la GO parte del layout del **LP sin
  longitud de nudo** (sección 3.4; Fig. 6c y Tabla 1: Hemp desde el LP de 30 × 15). Criterio de parada: movimiento
  máximo < 10⁻⁴ (sección 3.4). r_s = la separación de la malla del LP; ε no se da. r_M = ½ de la separación (Tabla 2,
  Hemp: r_M = 0.5 → 4.3318; 0.25 → 4.3304; 0.10 → 4.3283; 0 → 4.3295, más lento); en Michell y en el arco, ¼ (secciones
  4.2–4.3). Michell: para formas antisimétricas, un grado de un apoyo se sustituye por la reacción P·cos φ/2 (nula con
  φ = 90°). Tabla 1 (Hemp, GO): 30 × 15 → 4.3318; 60 × 30 → 4.3258; 90 × 45 → 4.3235; 120 × 60 → 4.3232; 150 × 75 →
  4.3228. Tabla 3 (Michell, GO por φ): 0° 1.0; 10° 1.3333; 22.5° 1.7373; 45° 2.2691; 67.5° 2.5202; 80° 2.5657; 90°
  2.5740. Los apoyos virtuales (sección 3.3.6) se usan en el arco de Hemp.
- [HG15-4] Límite de movimiento: cada nudo j dentro de un círculo de radio r* alrededor de su posición inicial
  (‖νⱼ − ν⁰ⱼ‖² ≤ r*²) y de la caja |x − x⁰| ≤ r*, |y − y⁰| ≤ r*; r* = min(r_s, r_AB) − ε, con r_AB la mitad de la
  distancia al nudo vecino más cercano y r_s la separación de la malla.
- Restricciones lineales: apoyo deslizante sobre una recta (T_L·ν = 0) y dominio poligonal con recubrimiento y aberturas
  (T_D·ν ≥ 0).
- Iteración: resolver, recentrar las zonas de movimiento y repetir hasta que el mayor movimiento sea < 10⁻⁴; si converge
  lento, reducir r_s.
- Fusión de nudos: los nudos a menos de r_M forman un grupo que se funde en su centroide; se acepta si el volumen no
  cambia más que una tolerancia (si no, se reduce r_M). r_M = ½ de la separación de la malla (¼ cerca de cargas o
  apoyos puntuales). No se desactiva.
- Cruces: lazo interno sin nudos en los cruces; lazo externo que crea nudos en los cruces y vuelve al interno, hasta que
  no aparecen cruces nuevos.
- Extracción del layout inicial desde el LP: filtrar por un umbral de área, re-resolver el LP con esas barras y bajar el
  umbral si el volumen cambia más que la tolerancia; fundir cadenas de barras colineales salvo en nudos cargados o
  apoyados.
- Equilibrio inestable: apoyos articulados virtuales (2 en 2D, 3 en 3D) unidos a los nudos libres, con una longitud de
  nudo muy alta para que desaparezcan de la solución.
- Solver original: IPOPT (500 iteraciones como máximo) con MOSEK y derivadas analíticas de primer y segundo orden.

### Casos de validación de HG15 (volúmenes en múltiplos de P·L/σ)

| Caso | LP | Con longitud de nudo | Con optimización geométrica | Exacto |
|---|---|---|---|---|
| Voladizo de Hemp, malla de 30 × 15 | 4.3541 | s = 0.006L: 4.3863 | 4.3318 | 4.32168 |
| Viga de Michell (φ = 90°), malla de 60 × 60 | 2.5771 | s = 0.01L: 2.5856 | 2.5740 | – |
| Arco de Hemp, carga distribuida (en w·L²/σ) | 3.1679 | s = 0.01L: 3.2044 | 3.1550 | 3.15163 (referencia) |
| Voladizo de Chan, dos casos de carga | 5.2450 | s = 0.015L: 5.2712 | 5.2344 | 5.229086 |

- **Voladizo de Chan, resuelto en F3 (D-187)** con el PDF de HG15 (`references/STM/SMOGeometryOptimization_Part2.pdf`,
  sección 4.5 y Fig. 12a): dominio de 1.5L × L con todo el borde izquierdo empotrado; P hacia arriba en la esquina
  superior derecha y Q = P hacia abajo en la inferior derecha, cada una en su caso de carga; malla de 30 × 20
  divisiones. Exacto por superposición: problema «suma» 0.5·P·L/σ (la barra vertical del borde derecho) más problema
  «diferencia» de Michell 4.729085649·P·L/σ. Con un área por barra (single_area) el LP del módulo da 5.2450.
- **Hemp y Michell, resueltos en F4a (D-188)** con el mismo PDF: Hemp (Fig. 6a, sección 4.1) es el medio dominio
  antisimétrico L × L/2 con el eje en y = 0, articulación en (0, L/6), los nudos del eje restringidos en x y P hacia
  abajo en (L, 0), malla de 30 × 15; Michell con φ = 90° (Fig. 10, Tabla 3) es el dominio 2L × 2L con articulaciones
  en (0, L) y (2L, L) y P vertical en (L, L), malla de 60 × 60, modelado como el medio dominio antisimétrico 2L × L.
  El volumen citado es el de la estructura entera. Con `single_area`: Hemp 4.3541 / 4.3863 (s = 0.006L) y Chan 5.2712
  (s = 0.015L), los publicados; Michell 2.585606 con s = 0.01L (publicado 2.5856), y sin s 2.57704 frente a 2.5771.
- **[VERIFICAR]** la geometría, los apoyos y la carga del arco de Hemp; los conteos de nudos y barras del artículo son
  inconsistentes y no se usan como prueba.
- Criterio sugerido para F4b: volumen tras la optimización geométrica ≤ volumen del LP, con una reducción del error
  frente al exacto similar a la de la tabla.

---

## FG20: Fairclough y Gilbert (2020), MILP con restricciones perezosas (F4c, opcional)

Leídas las páginas 1–16 (formulación y ejemplos). Las páginas 17–23 (conclusiones, apéndices A–C con la formulación
completa y las derivaciones analíticas del voladizo simple, y referencias) no se leyeron **[VERIFICAR]** si F4c se abre.

### Ecuaciones

- [FG20-1] (ec. 1a–1e) El LP de layout con varias cargas, como [HGS19-4] sin costo por nudo. Con restricciones de
  complejidad conviene incluir en la ground structure las barras solapadas (las que contienen nudos intermedios): sin
  ellas, una solución con pocos nudos puede no ser representable.
- [FG20-2] (ec. 2a–2b) Bandera de barra: M·wᵢ − aᵢ ≥ 0, wᵢ ∈ {0, 1}; M = 20 × máx|carga puntual| / mín(σ).
- [FG20-3] (ec. 3a–3b) Bandera de nudo: M̂·vⱼ − Σ_{i ∈ Jⱼ} aᵢ ≥ 0, vⱼ ∈ {0, 1}, con Jⱼ las barras que llegan al nudo j;
  M̂ = 4·M.
- [FG20-4] (ec. 4) Límite de nudos: Σ vⱼ ≤ η.
- [FG20-5] (ec. 5a–5b) Sin cruces: wₕ + wᵢ ≤ 1 para cada par {h, i} que se cruza (fuera de sus extremos). El número de
  pares crece como n⁴: se agregan como restricciones perezosas (*lazy*) cuando una solución entera las viola.
- [FG20-6] (ec. 6a–6b) Cruces contados como nudos (útil con varias cargas, donde la solución superpone formas casi
  independientes): Σ vⱼ + Σ v̄_g ≤ η, con wₕ + wᵢ − v̄_g ≤ 1 por par que se cruza; v̄ es un banco de variables que se
  asignan a los cruces a medida que aparecen (banco de 100 en el artículo).
- [FG20-7] (ec. 7) Simetría: una sola área y una sola bandera por par simétrico; las barras que cruzan el plano de
  simetría se excluyen (se aproximan con un nudo sobre el plano); en los nudos del plano no cuentan las barras
  perpendiculares a él.
- [FG20-8] (ec. 8) Ángulo mínimo μ entre barras: wₕ + wᵢ ≤ 1 para cada par que forma un ángulo < μ (en un nudo común o
  en un cruce), también perezosas.
- [FG20-9] (ec. 9) En la optimización geométrica, el ángulo mínimo como restricción continua:
  (CA · CB) / (|CA|·|CB|) ≤ cos μ, con C el nudo común; los cruces se convierten antes en nudos.
- [FG20-10] (ec. 10) Largo mínimo de barra en la optimización geométrica: |AB| ≥ l_min (≤ la separación de la malla).
- [FG20-11] (ec. 11) Costo fijo por nudo en el objetivo: min lᵀa + c_j·Σ vⱼ.
- Procedimiento perezoso (Algoritmo 1, Fig. 2): en cada solución entera factible del branch and cut, revisar los pares
  de barras con a > 0; si se cruzan y no tienen restricción, agregarla; si no se agregó ninguna, la solución se acepta
  como incumbente. Las restricciones agregadas no se quitan, así que el óptimo es el del problema completo. Revisar
  solo en soluciones enteras resultó mejor que en cada relajación continua.
- Después del MILP, optimización geométrica de HG15 (opcional) con los cruces convertidos en nudos.
- Solver original: Gurobi 7.0.1 con *callbacks*, brecha de optimalidad de 0.01 %. **Resuelto en F4c (D-190):**
  highspy 1.15.1 tiene `kCallbackMipDefineLazyConstraints`, pero su `HighsCallbackInput` no trae filas, así que desde
  Python no se pueden agregar restricciones perezosas. Se itera (resolver, agregar las violadas y volver a resolver),
  con el mismo óptimo.

### Casos de validación de FG20

- **FG-1, voladizo simple con dos cargas (Fig. 6, Tabla 1):** apoyo a lo largo de una recta vertical; carga de magnitud Q
  en (d, 0), en dos casos: P1 a un ángulo θ y P2 a π/2 − θ (simétrica). Nudos solo sobre el apoyo, cada 0.02d entre
  −1.5d y 1.5d (152 nudos con el cargado). Volumen en d·Q/σ con un máximo de 3 nudos (teórico / MILP / MILP + GO):
  θ = π/4: 2.553 / 2.553 / 2.553 (yA = yB = 0.657d); θ = 3π/8: 2.158 / 2.162 / 2.158 (yA = 1.117d, yB = 0.414d);
  θ = π/2: 2.000 / 2.000 / 2.000 (yA = yB = d); θ = θ₂ (dos óptimos): 2.491. Convención de los ángulos (D-187): P1 a θ
  y P2 a θ − π/2 desde la horizontal (cargas perpendiculares), con un área por barra; así el LP reproduce 2.121 /
  2.072 / 2.000. Con las dos áreas del módulo da 2.83 / 2.92 / 2.75 (las barras que cambian de signo pagan acero y
  concreto). Sin límite de complejidad (Fig. 7):
  V = 2.121 (π/4), 2.117 (θ₂), 2.072 (3π/8), 2 (π/2). Con ángulo mínimo y θ = 3π/8 (malla de 5 × 13, 2080 barras):
  35° → 2.160 (MILP), 2.082 (GO); 45° → 2.198, 2.099. **Oráculo útil para F3** (varias cargas, sin MILP): los
  volúmenes sin límite de complejidad.
- **FG-2, voladizo de Michell (Fig. 9, Tablas 2–3):** dominio de 5d × 4d, apoyos articulados en dos puntos del borde
  izquierdo separados 2d (centrados), carga 2Q en el centro del borde derecho; 99 nudos, 4851 barras con conectividad
  completa. Volumen teórico de Chan (1960): V_T = 39.43·Q·d. LP: 40.45·Q·d (+2.6 %), +0.8 % tras GO, 20 nudos. Con límite
  de nudos η (volumen sobre V_T, MILP / MILP + GO): 3: +31.9 / +31.9 %; 4: +17.4 / +16.8 %; 5: +10.7 / +10.5 %; 6: +5.3 /
  +4.3 %; 7: +4.9 / +3.9 %; 8: +4.3 / +2.9 %; 9: +3.9 / +2.8 %; 10: +3.6 / +2.6 %; 11: +3.1 / +1.6 %; sin cruces y sin
  límite (12 nudos): +3.0 / +1.5 %. Con ángulo mínimo (MILP / GO): 45°: +6.3 / +5.4 %; 40°: +6.3 / +4.6 %; 35°: +5.1 /
  +4.2 %; 30°: +5.0 / +2.5 %; 25°: +4.4 / +1.8 %; 20°: +4.3 / +1.6 %; 15°: +3.8 / +1.3 %. La malla de 11 × 9 con
  apoyos en (0, d) y (0, 3d) quedó confirmada en F2 (D-186). **F4c (D-190):** «sin cruces y sin límite» con el MILP del
  módulo, en modo «all» y búsqueda «exhaustive» (4 851 barras con solapes): 40.599·Q·d (+2.96 % frente al +3.0 %
  publicado), 15 nudos, 660 s. **Oráculo para F2:** el volumen del
  LP 40.45·Q·d con la misma malla.
- **FG-3, ejemplo de luz (Fig. 13, Tabla 4):** dominio de 2d × 0.7d, apoyos articulados en las esquinas inferiores; dos
  casos de carga separados, Q hacia abajo en la base a √2/(1 + √2)·d de cada apoyo; 90 nudos. V_T = 3.44363·Q·d/σ (Sokół
  y Rozvany 2013); LP + GO a esa resolución: +1.2 %; LP solo: +2.3 % (45 nudos). Con límite de nudos y simetría
  (contando cruces, MILP / GO): 5: +59.5 / +58.1 %; 7: +8.8 / +8.4 %; 9: +5.9 / +5.1 %; 11: +5.2 / +4.1 %; 13: +4.5 /
  +3.3 %; 15: +3.5 / +2.7 %; 17: +3.4 / +2.3 %; 19: +3.1 / +2.4 %; 21: +3.0 / +2.0 %; 31: +2.7 / +1.8 %. **Oráculo para
  F3:** V_T exacto con dos casos de carga y el LP a +2.3 % con 90 nudos **[VERIFICAR]** la malla exacta (de la figura).

---

## LG23: Larraín y Gutiérrez (2023), solo referencia

### Método (no se implementa; contexto)

- Minimización de la flexibilidad (compliance) con homogenización completa (Herranz et al. 2012), con dos materiales:
  *a* (acero) en proporción θ̄ y *b* (vacío) en 1 − θ̄.
- [LG23-1] (ec. 2) Flexibilidad: J(χ) = ∫_ΓN f·u ds.
- [LG23-2] (ec. 4–5) Dos restricciones de volumen, una por zona: ∫_Ωt θ dx = Θt y ∫_Ωc θ dx = Θc, con Θt + Θc = Θ.
  Las zonas salen del esfuerzo hidrostático H = tr(σ)/2: H ≥ 0 tracción (Ωt), H < 0 compresión (Ωc).
- Contraste de rigidez: acero/vacío 1:100 en Ωt; acero/concreto 1:8.936 en Ωc (Es/Ec del concreto G25).
- Se barre la partición Θt/Θ y se elige la de menor J (Fig. 1b del BOB: mínimo con 38 % en tracción).
- La armadura se deriva **a mano** de la topología; si la armadura es hiperestática, se resuelve con un análisis
  elástico lineal con iguales secciones.
- [LG23-3] (ec. 8) Área de un tirante: Ai = Fi/(φ·fy), con fy = 412 MPa y φ = 1 en todos los ejemplos.
- Evaluación con NLEA en ATENA 2D (no se implementa). Concreto f'c = 34 MPa (ε = 0.002, ν = 0.20); acero Es = 210 GPa,
  σy = 412 MPa, perfectamente plástico, adherencia perfecta. CEB-FIP MC90:
  - [LG23-4] (ec. 9) E0 = (6000 − 15.5·f'cu)·√f'cu;
  - [LG23-5] (ec. 10) ft = 0.24·(f'cu)^(2/3);
  - [LG23-6] (ec. 11) f'cu = 0.85·f'c.
- Métricas: carga última UL, peso de acero Ws, flecha a carga de diseño DD y de servicio DS, ancho máximo de fisura a DL
  (CWD) y a SL (CWS), eficiencia UL/Ws [kips/lb] (de Herranz et al. 2012).

### Caso LG-BOB: Beam on Beam (Novak y Sprenger, SP-208, ejemplo 4)

- Geometría (Fig. 1a, mm): largo 12 700; altura 6000 a la izquierda y 3500 a la derecha (escalón de 2500 en la cara
  superior, a 8600 del borde izquierdo); abertura de 4000 × 2000, con su borde izquierdo a 2350 y su borde inferior a
  2000 sobre la base. Espesor 350 mm. **[VERIFICAR]** la lectura de las cotas: las de la figura son 600, 8600, 2500,
  6000, 2000, 4000, 3500, 2350, 400, 2000, 550 y 12 700; la posición de los apoyos (placas de 400 mm, el izquierdo hacia
  x ≈ 550) se infiere de la figura y de los nudos 1 y 16.
- Carga: 2000 kN (204 t) concentrada en la cara superior sobre una placa de 600 mm; por los nudos, en x ≈ 4300 mm.
- Apoyos: dos, en la cara inferior, cerca de los extremos (nudos 1 y 16). **[VERIFICAR]** tipo (fijo/rodillo).
- Θ = 20 % del dominio; 38 % del acero en la zona de tracción.
- Modelo BOB-ST1, nudos (Tabla 4, cm):

  | Nudo | x | y | Nudo | x | y |
  |---|---|---|---|---|---|
  | 1 | 52.12 | 5.00 | 10 | 625.05 | 496.30 |
  | 2 | 71.53 | 130.59 | 11 | 430.00 | 595.00 |
  | 3 | 118.92 | 237.86 | 12 | 787.42 | 381.42 |
  | 4 | 230.00 | 405.00 | 13 | 933.21 | 305.32 |
  | 5 | 280.49 | 474.04 | 14 | 1149.92 | 149.37 |
  | 6 | 375.41 | 405.00 | 15 | 620.10 | 5.00 |
  | 7 | 494.40 | 405.00 | 16 | 1215.75 | 5.00 |
  | 8 | 640.00 | 405.00 | 17 | 640.00 | 195.00 |
  | 9 | 596.19 | 466.67 | | | |

- Tirantes de BOB-ST1 (Fig. 4, fuerza kN y sección cm²; la conectividad de cada uno solo está en la figura,
  **[VERIFICAR]**): 301.82/7.33; 92.84/2.25; 368.62/8.95; 74.73/1.81; 435.14/10.56; 123.99/3.01; 228.62/5.55;
  143.62/3.49; 681.59/16.54; 296.15/7.19; 371.62/9.02; 346.60/8.41. Con fy = 412 MPa y φ = 1, A = F/412 lo confirma
  (p. ej., 681.59 kN → 16.54 cm²).
- Resultados NLEA (Tabla 1):

  | Parámetro | BOB-ST1 | BOB-ST2 | BOB-ST3 (X20) | BOB-ST4 |
  |---|---|---|---|---|
  | Ws [kN] | 2.462 | 3.309 | 2.525 | 4.488 |
  | UL [kN] | 2424 | 2280 | 1736 | 2344 |
  | UL/Ws [kips/lb] | 0.992 | 0.694 | 0.693 | 0.526 |
  | UL/DL [–] | 1.212 | 1.140 | 0.868 | 1.172 |
  | DD [mm] | 4.547 | 2.779 | – | 5.195 |
  | CWD [mm] | 3.061 | 1.644 | – | 4.224 |

### Caso LG-HW: High Wall (Reineck, SP-208)

- Geometría (Fig. 7, mm): 8128 de ancho × 16 256 de alto, espesor 405 mm. Dos aberturas de 3048 × 3048: la superior con
  su borde derecho a 1016 del borde derecho; la inferior con su borde inferior a 5080 de la base; separación vertical
  entre ellas 2032. **[VERIFICAR]** las demás cotas (1016 y 2540 arriba a la izquierda, 1016 abajo a la izquierda).
- Cargas (Fig. 8): dos verticales de 2000 kN (204 t) en la cara superior; dos horizontales de 756 kN (77.1 t) en la cara
  izquierda, repartidas en 1 m, a 15.748 y 9.144 m de altura. Apoyos en la cara inferior, en las dos esquinas
  **[VERIFICAR]** tipo y ancho.
- Θ = 38 % del dominio; 17 % en la zona de tracción. Armadura hiperestática (resuelta con FEM elástico).
- Modelo HW-ST1, nudos (Tabla 4, cm): 1 (50.80, 25.00); 2 (762.00, 25.00); 3 (241.37, 357.73); 4 (16.72, 577.69);
  5 (588.33, 589.81); 6 (779.30, 997.41); 7 (23.57, 914.40); 8 (123.70, 924.30); 9 (424.33, 860.61);
  10 (288.87, 1321.25); 11 (707.64, 1367.98); 12 (22.80, 1574.80); 13 (254.00, 1600.60); 14 (558.80, 1600.60);
  15 (**[VERIFICAR]**: en la figura existe el nudo 15, abajo, pero la Tabla 4 no lo lista para HW-ST1).
- Tirantes (Fig. 11, kN / cm², conectividad **[VERIFICAR]**): 122.25/2.97; 621.76/15.09; 152.99/3.71; 419.95/10.19;
  1119.93/27.18; 55.09/1.34; 163.78/3.98; 909.93/22.09.
- Resultados NLEA (Tabla 2): Ws [kN] 2.816 / 3.101 / 4.884; UL [kN] 2407 / 2371 / 2153; UL/Ws 0.861 / 0.770 / 0.444;
  UL/DL 1.592 / 1.568 / 1.424; DD [mm] 4.239 / 4.064 / 7.493; CWD [mm] 0.438 / 0.260 / 1.208 (HW-ST1 / ST2 / ST3).

### Caso LG-DB: Dapped Beam (Chen, Hagenberger y Breen 2002)

- Geometría (Fig. 14, mm; escala de laboratorio): largo 762; altura 254 a la izquierda; a la derecha, altura 127 desde
  x = 381 (extremo rebajado); abertura cuadrada de 51 × 51, a 229 del borde izquierdo y 51 bajo la cara superior;
  espesor 89 mm. **[VERIFICAR]** la lectura de cotas (343, 342, 51, 152, 76).
- Carga: 53.4 kN (12.01 kips) en la cara superior, a 343 mm del borde izquierdo.
- Apoyos: el izquierdo en la cara inferior (placa de 76 mm, a ~76 del borde); el derecho, un rodillo sin fricción bajo
  el extremo rebajado (placa de 76 mm, a 76 del borde derecho). **[VERIFICAR]**.
- Θ = 20 %; 52 % en compresión (el óptimo era 49 %, pero desconectaba el apoyo izquierdo).
- Modelo DB-ST1, nudos (Tabla 4, cm): 1 (18.11, 17.21); 2 (26.91, 23.48); 3 (30.48, 17.56); 4 (27.34, 10.23);
  5 (38.30, 24.70); 6 (49.59, 18.74); 7 (50.60, 15.88); 8 (50.96, 13.25); 9 (52.28, 23.51); 10 (56.79, 21.78);
  11 (13.10, 5.99); 12 (10.42, 0.70); 13 (8.34, 4.07); 14 (5.43, 0.30); 15 (67.54, 18.83); 16 (66.73, 13.40);
  17 (70.37, 13.00); 18 (38.22, 13.34).
- Tirantes (Fig. 17, kN / cm², conectividad **[VERIFICAR]**): 27.32/0.66; 24.07/0.58; 10.96/0.27; 17.49/0.42;
  11.84/0.29; 18.64/0.45; 17.93/0.44; 36.68/0.89; 12.13/0.29; 27.59/0.67; 14.35/0.35; 19.32/0.47; 18.34/0.45;
  25.73/0.62; 8.36/0.20.
- Resultados NLEA (Tabla 3, DB-ST1 / ST2 / ST3 / ST4 (X20)): Ws [N] 5.628 / 5.800 / 7.913 / 7.276; UL [kN] 55.5 / 58.5 /
  55.8 / 52.8; UL/Ws 9.944 / 10.168 / 7.100 / 7.306; UL/DL 1.040 / 1.096 / 1.044 / 0.988; DS [mm] 0.440 / 0.422 / 0.447 /
  0.423; CWS [mm] 0.050 / 0.078 / 0.081 / 0.079; DD [mm] 1.159 / 0.954 / 1.038 / –; CWD [mm] 0.111 / 0.110 / 0.114 / –.

### Uso en el módulo

Las armaduras de LG23 se derivan a mano y se resuelven con FEM elástico: no son el resultado de un LP de volumen mínimo.
Sirven para geometría de casos (dominio, cargas, apoyos) y como comparación cualitativa, no como oráculo numérico del
LP. Los nudos de la Tabla 4 sí permiten un oráculo de **equilibrio** (fase F2): con la conectividad, la armadura
isostática BOB-ST1 debe dar las fuerzas de la Fig. 4.

---

## X20: Xia, Langelaar y Hendriks (2020), proceso OPT-STM

Tres fases: optimización topológica (SIMP) → extracción de la topología (binarización, esqueletización e
identificación de nudos y barras) → optimización de forma (equilibrio axial y restricciones geométricas). Luego, una
verificación STM con el Eurocódigo 2 y la evaluación con NLFEA (no se implementa).

### Ecuaciones

- [X20-1] (ec. 1) SIMP, mínima flexibilidad: min C(ρ) = Fᵀ U(ρ), con K(ρ)·U = F, V(ρ) ≤ α·V̄ y ε ≤ ρ ≤ 1 (ε = 10⁻⁴).
- [X20-2] (ec. 2) Interpolación: E(ρi) = ρi^p · E0.
- [X20-3] (ec. 3) K(ρ) = Σ Ki.
- [X20-4] (ec. 4–5) Sensibilidad: ∂C/∂ρi = −Uᵀ (∂K/∂ρi) U = −p·ρi^(p−1)·Uiᵀ K0 Ui; la del volumen, ∂V/∂ρi = Vi.
- [X20-5] (ec. 6–7) Filtro de densidad: ρ̃i = Σj h(i,j)·ρj / Σj h(i,j), con h(i,j) = max(0, r0 − r(i,j)).
- Parámetros: elementos Q4 de esfuerzo plano; E0 = 30 GPa, ν = 0.15; p = 3; α = 25 %; r0 = 1.5 × tamaño de malla;
  malla de 180 × 60 (dapped-end); optimizador MMA; parada con cambio relativo de C < 0.1 % y la restricción de volumen
  cumplida (103 iteraciones).
- Extracción:
  1. binarización con umbral 0.1;
  2. esqueleto por adelgazamiento de Zhang y Suen (1984), con los puntos de carga y apoyo como píxeles que no se
     eliminan;
  3. nudos candidatos por los patrones de la Fig. 6 (con sus rotaciones), más los de carga y apoyo; los candidatos a
     menos de 1.5 × malla se funden en su promedio redondeado; las barras se encuentran siguiendo el esqueleto desde
     cada nudo y se reemplazan por rectas;
  4. fusión de barras cortas: una barra de largo < L0 se reemplaza por un nudo en el promedio de sus extremos. L0 = rL ×
     menor dimensión exterior (rL = 10 % → 25.4 mm en el dapped-end; 10 barras eliminadas).
- [X20-6] (ec. 8) Índice de armadura adecuada: STS = (1/n)·Σe |Ne| / (|Ne| + |Ve|), en [0, 1], con N y V de un análisis
  de pórtico con vigas muy esbeltas (h/L = 0.001) y nudos rígidos. STS = 1: solo fuerzas axiales.
- [X20-7] (ec. 9) Restricción geométrica, condición 1 (la barra cruza un rectángulo prohibido con sus extremos fuera):
  di = (I − v*⊗v*/‖v*‖²)·vi, con vi los vectores de las cuatro esquinas (i = 1…4) y del centro (i = 0) del rectángulo a un
  extremo de la barra, y v* el vector de la barra.
- [X20-8] (ec. 10) d = Σ(i=1..4) min[0, sign(d0·di)]·‖di‖: negativo si la barra cruza el rectángulo; 0 si está fuera.
- [X20-9] (ec. 11) Condición 2 (un extremo dentro del rectángulo): l = −1·min(‖l‖, |d|), con l el tramo de la barra
  dentro del rectángulo (toda la barra si está entera dentro).
- [X20-10] (ec. 12) gᵐₙ = d (condición 1), l (condición 2), 0 (fuera); gᵐₙ ≤ 0 si hay traslapo.
- [X20-11] (ec. 13) Optimización de forma: min C(x) = Fᵀ U(x), con K(x)·U = F, STS ≥ 1 − ε (ε = 0.005),
  Σj gᵐⱼ ≥ 0 para cada región m, y xmin ≤ x ≤ xmax (x: coordenadas de los nudos internos). MMA con diferencias finitas
  centrales (perturbación 0.1 % de la malla) y límite de movimiento del 10 % de la malla. Converge en ~70 iteraciones;
  STS de 0.933 a 0.9997. Todo el proceso, ~4 min.
- Regiones prohibidas del dapped-end (Fig. 12): g1 = 2.5 mm alrededor de la abertura; g2 = 15 mm (cara superior);
  g3 = 15 mm (extremo derecho); g4 = 8.5 mm (cara inferior del extremo rebajado); g5 = 8.5 mm (cara inferior);
  g6 = 15 mm (extremo izquierdo). **[VERIFICAR]** la asignación exacta de cada región a cada cara (de la figura).
- [X20-12] (ec. 14) Resistencia de bielas y nudos (EC2, sin factores parciales): σmax = k·ν·fcm.
- [X20-13] (ec. 15) ν = 1 − fcm/250 (fcm en MPa). k = 1 en nudos CCC; 0.85 en CCT; en bielas, 0.6 con tracción
  transversal y 1 en otro caso.
- [X20-14] (ec. 16) Razón PV = Pload·Lk / (V·fy): Pload, la carga pico de la NLFEA; V, el volumen total de acero; fy,
  580 MPa en la evaluación; Lk, la menor altura de la estructura.

### Caso X20-A: viga con extremo rebajado y abertura (Oviedo et al. 2016, espécimen A)

- Geometría (Fig. 1, mm): largo 762 (75 + 306 + 306 + 75 en la cara inferior; 229 + 51 + 101 + 381 en la superior);
  altura 254 a la izquierda (51 + 51 + 152); a la derecha, extremo rebajado de 127 de alto (la cara inferior sube 127).
  Abertura de 51 × 51, a 229 del borde izquierdo y 51 bajo la cara superior. Espesor 120 mm.
- Carga: 71.2 kN en la cara superior sobre una placa de 101 mm, entre x = 280 y 381. Apoyos: placa en la cara inferior
  izquierda (hacia x = 75) y placa bajo el extremo rebajado (cara inferior a 127, cerca del extremo derecho).
  **[VERIFICAR]** posición exacta y tipo de los apoyos. LG23-DB es el mismo problema (Chen et al. 2002) con otra carga y
  espesor.
- Materiales: fcm = 62.8 MPa (ensayo). Evaluación: fy = 580 MPa.
- OPT-STM (Fig. 16): fuerzas de tracción normalizadas para F = 1, **[VERIFICAR]** conectividad (solo en la figura):
  0.500, 0.737, 0.812, 0.01, 0.698, 0.464, 0.503, 0.941, 1.497, 0.593, 0.576, 0.332, 0.239, 0.257. No hay coordenadas
  de nudos publicadas.
- Bielas (Tabla 1): S1 39.9 kN, k 0.6, ancho 13 mm, 91 %; S2 57.5, 0.6, 18, 94 %; S3 69.2, 0.6, 21, 97 %; S4 108.7, 1.0,
  20, 96 %; S5 75.9, 0.6, 23, 97 %; S6 56.8, 0.6, 18, 93 %; S7 59.7, 0.6, 18, 98 %.
- Volumen de acero OPT-STM: 87 452 mm³; carga pico NLFEA 81.73 kN; PV = 20.5 % (Lk = 127 mm).
- Tabla 8 (carga pico kN / volumen mm³ / PV %): OPT-STM 81.73 / 87 452 / 20.5; STM-A1 80.50 / 134 202 / 13.1; STM-A2
  82.91 / 189 422 / 9.6; STM-A3 80.58 / 105 979 / 16.6; STM-A4 77.72 / 84 781 / 20.0.
- Sensibilidad (Tabla 5, α / r0 / carga / volumen / PV): 15 / 1.5 / 82.10 / 86 630 / 20.9; 25 / 1.5 / 81.73 / 87 452 /
  20.5; 35 / 1.5 / 79.08 / 92 693 / 18.2; 25 / 2.5 / 84.17 / 91 116 / 20.2; 25 / 3.5 / 82.95 / 92 927 / 19.5. Tabla 6
  (rL): 10 % → 81.73 / 87 452 / 20.5; 15 % → 79.45 / 85 799 / 20.3; 25 % → 65.89 / 88 929 / 16.2. Tabla 7: armadura sin
  optimización de forma (STS 93.3 %) 43.98 kN / 78 029 / 12.4 %, frente a OPT-STM (99.97 %) 81.73 / 87 452 / 20.5.

### Caso X20-B: viga de gran altura irregular con abertura (SP-208, ejemplo 4; Ley et al. 2007)

- Geometría (Fig. 33, mm): largo 1143; altura 534 (3 × 178) a la izquierda y 318 a la derecha (escalón de 216 en la cara
  superior, a 381 + 394 = 775 del borde izquierdo). Abertura de 356 × 178, entre x = 178 y 534, y = 178 y 356. Espesor
  38 mm. Es el Beam on Beam de LG23 a escala ≈ 1/11.1 (12 700/1143).
- Carga: 23.6 kN en la cara superior, a 381 del borde izquierdo. Apoyos en los extremos de la cara inferior
  **[VERIFICAR]** (placas; cotas inferiores 178, 356, 203, 330).
- Materiales: fcm = 21.4 MPa (ensayo).
- OPT-STM-B (Fig. 35): tracciones normalizadas para F = 1 (conectividad **[VERIFICAR]**): 0.492, 0.493, 0.431, 0.392,
  0.387, 0.385, 0.385. STS = 0.999.
- Tabla 9 (carga pico kN / volumen mm³ / PV %): OPT-STM-B 26.51 / 24 467 / 59.4; B1 26.80 / 42 715 / 34.38; B2 40.90 /
  152 440 / 14.7; B3 27.95 / 39 994 / 38.3; B4 28.12 / 43 657 / 35.4; B5 22.63 / 73 639 / 16.8; B6 29.18 / 27 378 / 58.4;
  B7 27.68 / 42 554 / 35.6.

---

## X24: Xia, Liew, Wu, Langelaar, Hendriks, Yang, Takalloozadeh y Gilbert (2024), GS-STM frente a C-STM

Compara el método de ground structure (GS-STM; optimización de layout de He y Gilbert, LimitState:FORM) con el continuo
(C-STM = el OPT-STM de X20). Seis métricas. Es la base del método principal del módulo.

### Ecuaciones

- [X24-1] (ec. 1a–1d) LP de volumen mínimo de la ground structure, con n nudos y m barras potenciales:
  - (1a) min_{a,q} V = lᵀ a;
  - (1b) B q = f (equilibrio en los nudos; B de 2n × m con los cosenos directores; f = [f1x, f1y, …, fnx, fny]ᵀ);
  - (1c) −σc·a ≤ q ≤ σt·a (σt: tracción límite del acero; σc: compresión límite del concreto);
  - (1d) a ≥ 0.

  Las barras con a = 0 se descartan. Variante con conectividad inicial reducida y *member adding* (Gilbert y Tyas 2003,
  ref. [51]). El recubrimiento se impone como un retranqueo (inset) del dominio antes del análisis.
- Simplificación (He y Gilbert 2015, ref. [45]): **costo por nudo** (joint cost), que quita barras traslapadas y penaliza
  las cortas, y **optimización geométrica** posterior, que mueve y funde nudos (hasta 10 iteraciones en el artículo).
  **[VERIFICAR]**: la formulación del costo por nudo y de la optimización geométrica no está en X24; solo se cita. Hace
  falta la referencia [45] o una decisión propia.
- [X24-2] (ec. 2a–2d) SIMP de C-STM: min c(ρ) = ½ Uᵀ K U = ½ Σ Ei(ρi)·uiᵀ k0 ui; Σ ρi·vi ≤ V0; K U = F; 0 ≤ ρi ≤ 1.
- [X24-3] (ec. 3) Ei(ρi) = Emin + ρi^p·(Emax − Emin), con p = 3.
- [X24-4] (ec. 4) STS = (1/I)·Σ Fni / (Fni + Fvi). En X24 se exige STS ≥ 95 %; en X20, ≥ 1 − 0.005.
- Equivalencia (ref. [56]): con una sola carga, el diseño plástico de volumen mínimo equivale al de mínima flexibilidad.
- [X24-5] (ec. 5) Energía de deformación de la armadura con carga unitaria (1 N), solo con las fuerzas axiales:
  s = 0.5·Σ Fni·Uni = 0.5·Σ Fni·li·εi = 0.5·Σ Fni·li·Fni/(ai·E) = 0.5·Σ Fni·li·fy/E, con ai = Fni/fy.
  **[VERIFICAR]**: la suma recorre todas las barras (I); con ai = |F|/fy, el último término vale para bielas y tirantes
  con el mismo fy/E. Decidir si las bielas usan fc/Ec.
- Capacidad última p (pico de la NLFEA), comparada con la carga de diseño p0; la NLFEA da en promedio 1.075 veces menos
  que los ensayos (CV 0.118, ref. [57]).
- [X24-6] (ec. 6) Uso de acero: v = Σ ai·li, solo con las barras a tracción.
- [X24-7] (ec. 7) Eficiencia: η = (p/p0) / (v/v0), con v0 el volumen de acero de una cuantía de referencia del 1 %.
  **[VERIFICAR]**: el volumen sobre el que se aplica el 1 % (el del dominio, supuestamente).
- t = tTO + te: tiempo total (optimización más posproceso).
- [X24-8] (ec. 8) Índice de constructibilidad (menor es mejor):
  c(θ) = Σi (tan θi + 0.01)·(li/lk)·min_j(|ai − aʲset|)/(amax − amin), j = 1…J (J = 5).
- [X24-9] (ec. 9) θ = min(α, 90 − α) en 2D; min(α, 180 − α, β, 180 − β, γ, 180 − γ) en 3D (ángulos de la Fig. 5 con los
  ejes).
- lk = √(as) en 2D (as: área) o ∛(Vs) en 3D. aset: J tamaños entre amin y amax. **[VERIFICAR]** cómo se reparten
  (supuestamente equiespaciados) y si "as" es el área del dominio.

### Caso X24-1: viga de gran altura con abertura (Fig. 7a)

- Geometría (mm): 7500 × 4700. Abertura cuadrada de 1500 × 1500, con su borde izquierdo a 1500 del borde izquierdo y su
  borde inferior a 1500 de la base (cotas 1500 / 2700 / 2800 abajo; 1500 / 2700 a la izquierda). Espesor **[VERIFICAR]**:
  no está en las páginas leídas.
- Carga: 2000 kN puntual en la cara superior, a 1500 + 2700 = 4200 del borde izquierdo **[VERIFICAR]** (la flecha está
  sobre la cota 2800).
- Apoyos: articulación en la esquina inferior izquierda y rodillo en la inferior derecha.
- GS-STM: separación nodal de 150 a 300 mm (la figura muestra 400 mm, 53 000 barras); σc = 40 MPa, σt = 500 MPa;
  recubrimiento 70 mm; costo por nudo variado para tener de 5 a 59 tirantes; hasta 10 iteraciones de optimización
  geométrica.
- C-STM: malla de 50 mm (13 200 elementos), r0 = 2 × 50 mm, α = 25 %.
- Tabla 2 (GS-STM / C-STM): s = 16.9 / 20.5 N·mm; p/p0 = 1.21 / 1.14; v = 10.9 / 10.1 × 10⁶ mm³; η = 18.30 / 18.63;
  t = 0.8 / 51 s; c = 0.060 / 0.069; tirantes 9 / 11.

### Caso X24-2: viga con extremo rebajado y abertura (Fig. 7b), media viga por simetría

- Geometría (mm): ancho de la mitad 150 + 600 + 700 + 1200 + 350 = 3000; altura 4 × 375 = 1500; extremo rebajado a la
  izquierda (apoyo en la cara inferior del extremo rebajado, a 150 del borde, altura del extremo **[VERIFICAR]** ≈ 750);
  abertura de 1200 × ~750 entre x = 1450 y 2650 **[VERIFICAR]** su altura y posición vertical.
- Cargas: 100 kN, 100 kN y 50 kN en la cara superior, a 1000, 2000 y 3000 del borde izquierdo (la de 50 kN sobre el eje
  de simetría).
- Apoyos: un rodillo horizontal (que toma la vertical) en la esquina del extremo rebajado; rodillos en todo el borde
  derecho (simetría, restringen x).
- GS-STM: separación de 70 mm (la figura, 110 mm, 143 000 barras); mismos materiales que X24-1; de 8 a 37 tirantes.
  C-STM: malla de 15 mm (13 500 elementos), r0 = 2 × 15 mm, α = 25 %.
- Tabla 3 (GS-STM / C-STM): s = 38.60 / 37.99 N·m **[VERIFICAR]** (la Tabla 2 da s en N·mm y la 3 en N·m, con
  valores del mismo orden: una de las dos unidades es errata); p/p0 = 1.15 / 1.12; v = 1.51 / 1.58 × 10⁶ mm³;
  η = 11.55 / 10.80; t = 13 / 181 s; c = 0.039 / 0.031.

### Caso X24-3: losa aligerada 3D con extremo rebajado (Fig. 7c)

- Geometría (mm): 3000 (3 × 1000) de largo por 2000 (250 + 3 × 500 + 250) de ancho, con la misma sección que X24-2
  (750 + 750 de alto, abertura de 1200 × 750 entre 375 y 1125 **[VERIFICAR]**), superficie de simetría en el borde
  derecho.
- Cargas: una grilla de cargas en la cara superior: 150 kN en los puntos interiores y 75 kN sobre la línea de simetría
  (nueve cargas en la figura) **[VERIFICAR]** el número y la posición exacta.
- Apoyos: rodillo en la esquina inferior izquierda (extremo rebajado) y rodillos planos en los planos de simetría.
  Carga distribuida en la cara superior, discretizada en nueve cargas concentradas.
- GS-STM: 10 000 barras; separación nodal de 150 a 300 mm (más fina daba sistemas demasiado complejos); costo por nudo y
  hasta 5 iteraciones de optimización geométrica; de 12 a 43 tirantes. C-STM: 72 900 elementos sólidos, r0 = 3 × 50 mm,
  α = 15 %.
- Tabla 4 (GS-STM / C-STM): s = 202.3 / 194.6 N·m; p/p0 = 1.03 / 1.22; v = 11.7 / 11.1 × 10⁶ mm³; η = 8.05 / 9.99;
  t = 16 / 1040 s; c = 0.398 / 0.167.

### Estudios paramétricos de X24

- Tabla 5, viga con abertura (tirantes: s, p/p0, v [10⁶ mm³], η, c, t [s]):

  | Método | Tirantes | s | p/p0 | v | η | c | t |
  |---|---|---|---|---|---|---|---|
  | GS-STM (d = 300, j = 8.0) | 5 | 17.19 | 1.20 | 11.17 | 17.75 | 0.014 | 0.66 |
  | GS-STM (d = 300, j = 6.0) | 6 | 17.09 | 1.22 | 11.09 | 18.15 | 0.036 | 0.70 |
  | GS-STM (d = 300, j = 5.0) | 9 | 16.90 | 1.21 | 10.91 | 18.30 | 0.060 | 0.86 |
  | GS-STM (d = 150, j = 0.42) | 15 | 16.62 | 1.24 | 10.66 | 19.16 | 0.071 | 6.7 |
  | GS-STM (d = 150, j = 0.30) | 25 | 16.45 | 1.24 | 10.51 | 19.54 | 0.075 | 6.3 |
  | GS-STM (d = 150, j = 0.10) | 26 | 16.44 | 1.26 | 10.50 | 19.82 | 0.079 | 5.4 |
  | GS-STM (d = 150, j = 0.04) | 30 | 16.43 | 1.25 | 10.50 | 19.72 | 0.076 | 4.3 |
  | GS-STM (d = 150, j = 0.01) | 38 | 16.42 | 1.26 | 10.49 | 19.81 | 0.090 | 4.9 |
  | GS-STM (d = 150, j = 0.0) | 59 | 16.42 | 1.25 | 10.48 | 19.71 | 0.175 | 5.7 |
  | C-STM (h = 100, v = 15 %, r = 2 × 100) | 8 | 20.54 | 1.05 | 10.75 | 16.11 | 0.066 | 7 |
  | C-STM (h = 25, v = 15 %, r = 5 × 25) | 9 | 20.90 | 1.18 | 10.99 | 17.73 | 0.032 | 272 |
  | C-STM (h = 50, v = 25 %, r = 3 × 50) | 10 | 20.77 | 1.13 | 10.86 | 17.17 | 0.063 | 41 |
  | C-STM (h = 50, v = 25 %, r = 2 × 50) | 11 | 20.54 | 1.14 | 10.06 | 18.63 | 0.070 | 51 |
  | C-STM (h = 25, v = 25 %, r = 2 × 25) | 14 | 20.38 | 1.14 | 10.51 | 17.96 | 0.065 | 481 |

  Medias: GS-STM s 16.66, p/p0 1.24, v 10.70, η 19.11, c 0.075, t 3.95; C-STM 20.63, 1.13, 10.63, 17.52, 0.059, 170.
  d: separación nodal (mm); j: costo por nudo (adimensional en el artículo **[VERIFICAR]** sus unidades).
- **Oráculo útil para F2:** el volumen de acero v del GS-STM es una salida directa del LP (con σt = 500 MPa): con 59
  tirantes y j = 0, v = 10.48 × 10⁶ mm³ es el volumen de acero del óptimo del LP con d = 150 mm, que el módulo debería
  reproducir aproximadamente si se conoce el espesor y la definición exacta del dominio. **[VERIFICAR]** espesor y
  recubrimiento aplicado (70 mm), y si v incluye solo el acero.
- Tabla 6, losa 3D (GS-STM, d / j / tirantes / s / p/p0 / v / η / c / t): 300 / 10.0 / 12 / 218.91 / 1.09 / 12.9 /
  7.70 / 0.434 / 1.08; 300 / 0.50 / 19 / 202.27 / 1.03 / 11.7 / 8.05 / 0.398 / 1.07; 300 / 0.0 / 21 / 202.15 / 1.04 /
  11.7 / 8.10 / 0.405 / 1.05; 150 / 10.0 / 23 / 210.99 / 1.20 / 12.2 / 8.95 / 0.665 / 9.85; 150 / 7.0 / 26 / 193.10 /
  1.20 / 11.0 / 9.96 / 0.593 / 9.92; 150 / 2.0 / 30 / 188.19 / 1.16 / 10.8 / 9.78 / 0.525 / 9.97; 150 / 0.80 / 35 /
  188.16 / 1.14 / 10.8 / 9.64 / 0.648 / 10.0; 150 / 0.01 / 39 / 186.74 / 1.14 / 10.6 / 9.79 / 0.542 / 9.84; 150 / 0.0 /
  43 / 186.12 / 1.14 / 10.5 / 9.91 / 0.450 / 10.1. C-STM (h = 50): 15 / 219.88 / 1.20 / 12.6 / 8.66 / 0.135 / 1055;
  17 / 203.97 / 1.14 / 11.7 / 8.89 / 0.083 / 1063; 18 / 198.82 / 1.04 / 11.4 / 8.34 / 0.170 / 1069; 19a / 194.60 /
  1.22 / 11.1 / 9.99 / 0.167 / 1040; 19b / 210.61 / 1.30 / 12.1 / 9.81 / 0.120 / 1045; 20 / 214.82 / 1.16 / 12.3 / 8.59 /
  0.216 / 1075.
- Conclusiones útiles: más tirantes → menor s y v y mayor η, pero c empeora; el GS es mucho más rápido (segundos frente
  a minutos), sobre todo en 3D.

---

## X22: Xia, Langelaar y Hendriks (2022), varias combinaciones de carga (MOST)

Cuatro enfoques para varias combinaciones: ① un modelo manual (armadura estable); ② un OPT-STM por combinación y la
superposición de los aceros; ③ optimización topológica con varias cargas (Bruggi 2010) y un solo modelo; ④ **MOST**:
bases de las combinaciones, un OPT-STM por vector base y un modelo compuesto. Concluye que ④ da los diseños más
económicos. Fluencia del acero 580 MPa en todo el artículo.

### Ecuaciones

- [X22-1] (ec. 1–2) Combinación i: Ci = Σj ψij·Lj (j = 1…k cargas, i = 1…n combinaciones; ψij puede ser 0).
- [X22-2] (ec. 6) Forma matricial: C = Ψ·L (Ψ de n × k con los ψij).
- [X22-3] (ec. 7) Ψ → RREF → Ψ̄: el rango de Ψ̄ es el número m de vectores base; las filas no nulas de Ψ̄ dan los
  vectores base Bi (i = 1…m), m ≤ n.
- [X22-4] (ec. 8) C = Ψ′·B (Ψ′: la relación de las combinaciones con la base).
- [X22-5] (ec. 11) B = Ψr·L.
- Modelo MOST: los OPT-STM Φ(Bi) comparten los nudos de carga y de apoyo; el resto de cada armadura es independiente.
  Cada Φ(Bi) vale para cualquier magnitud y sentido de su vector base (al invertir el sentido, bielas y tirantes se
  intercambian con las mismas magnitudes). Con la superposición lineal, el acero de cada tirante sale de la mayor
  tracción entre las combinaciones.
- Ejemplo del cálculo de la base (ec. 12), nudo en T con seis cargas (L1 vertical, L2 momento, L3 horizontal a la
  izquierda; L4, L5, L6 a la derecha) y seis combinaciones: C1 = L1 + L2; C2 = L1 + L2 + 1.5L3; C3 = L4 + L5;
  C4 = L4 + L5 + 1.5L6; C5 = 1.35L1 + 1.35L2 + L3 + 1.35L4 + 1.35L5 + L6; C6 = 1.2L1 + 1.2L2 − L3 + 1.2L4 + 1.2L5 − L6.
  RREF con rango 4: B = {L1 + L2}, {L3}, {L4 + L5}, {L6}. **Oráculo exacto para F3** (álgebra pura).

### Caso X22-1: viga de gran altura con combinaciones C1–C4 (sección 3)

- Geometría (Fig. 3, mm): 1600 × 1200 (apoyos a 100 de cada extremo, luz 1400). Espesor 100 mm. Apoyo fijo a la
  izquierda y rodillo a la derecha.
- Cargas (Fig. 4):
  - L1, vertical de 300 kN: dos cargas de 150 kN en la cara superior, a 400 y 1200 del borde izquierdo (cotas 400 / 800
    / 400 entre los apoyos **[VERIFICAR]**: la figura acota 400 + 800 + 400 = 1600, el ancho total).
  - L2, horizontal de 100 kN: dos de 50 kN hacia la izquierda en la cara superior.
  - L3, momento de 250 kN·m en la cara superior. Por la Fig. 18 (B3 con F = 1 hacia abajo en un punto y hacia arriba en
    el otro) se discretiza como un par vertical en los dos puntos de carga **[VERIFICAR]**: la Fig. 4c rotula "50 kN" y
    flechas horizontales; con un brazo de 800 mm, el par sería de 312.5 kN.
- Combinaciones (Tabla 1): C1 = L1 + L2; C2 = L1 + L3; C3 = L2 + L3; C4 = L1 + L2 + L3. Ψ = [[1,1,0],[1,0,1],[0,1,1],
  [1,1,1]] → RREF = [[1,0,0],[0,1,0],[0,0,1],[0,0,0]]: B = {L1}, {L2}, {L3}.
- Optimización topológica: malla de 80 × 60 elementos Q4, α = 30 %, r0 = 2 × malla.
- STS: ② {0.99, 0.98, 0.98, 0.99}; ③ {0.96, 0.96, 0.97, 0.99}; ④ por base {0.99, 0.98, 0.99}.
- Fuerzas normalizadas de Φ(B2) y Φ(B3) para F = 1 (Fig. 18; conectividad solo en la figura, **[VERIFICAR]**):
  Φ(B2): 1.0, 1.20, 0.95, 1.77, 0.76, 0.98, 0.31, 1.86, 0.76, 0.24, 1.68, 2.61, 0.79, 0.70, 1.70;
  Φ(B3): 1.0, 1.0, 0.72, 0.40, 0.40, 0.71, 0.14, 0.13, 0.35, 0.38, 0.37, 0.34, 0.58, 0.58.
- Tabla 3 (acero en 10⁵ mm³; η por combinación C1 / C2 / C3 / C4; PVML):

  | Diseño | Acero | η C1 | η C2 | η C3 | η C4 | PVML |
  |---|---|---|---|---|---|---|
  | ① Manual | 13.27 | 2.46 | 1.04 | 1.47 | 1.30 | 158.5 |
  | ② Un STM por combinación | 15.32 | 2.65 | 0.93 | 1.22 | 1.24 | 116.6 |
  | ③ ML-TO | 11.38 | 2.46 | 1.03 | 1.04 | 1.18 | 173.8 |
  | ④ MOST | 11.31 | 2.46 | 1.25 | 1.06 | 1.24 | 179.9 |

  Comprobación de PVML: V0 = 1600 × 1200 × 100 = 1.92 × 10⁸ mm³; MOST: 1.06 × 1.92 × 10⁸ / 11.31 × 10⁵ = 179.9 ✓.

### Caso X22-2: nudo de rodilla 2D (sección 4.1)

- Geometría (Fig. 22, mm): L de 1200 × 1200 con brazos de 600 (columna de 600 de ancho y 1200 de alto; viga de 600 de
  alto que sale 600 a la derecha en la parte superior). Espesor 400 mm. Apoyo empotrado en la base de la columna
  **[VERIFICAR]** (en la figura, línea gruesa en la base).
- Cargas en el extremo derecho de la viga: L1 vertical de 150 kN, L2 horizontal de 200 kN, L3 momento de 90 kN·m;
  discretizadas en fuerzas concentradas a un cuarto de la altura desde arriba y desde abajo del borde cargado.
  Combinaciones (Tabla 4): C1 = L1 + L2; C2 = L1 + L3; C3 = L2 + L3; C4 = L1 + L2 + L3. Base {L1}, {L2}, {L3}.
- Tabla 5: manual 23.66 × 10⁵ mm³, η = 1.36 / 1.05 / 1.22 / 1.22, PVML 191.7; MOST 19.06 × 10⁵, η = 2.24 / 1.28 / 2.20
  / 1.93, PVML 290.1.

### Caso X22-3: nudo en T 2D (sección 4.2)

- Geometría (Fig. 26, mm): viga de 1500 × 500 (tres tramos de 500) sobre una columna de 500 × 500 centrada; altura total
  1000. Espesor 500 mm. Apoyo en la base de la columna.
- Cargas a un décimo de la altura desde arriba y desde abajo de cada extremo: L1, 200 kN vertical en total más
  80 kN·m en el borde izquierdo (en la figura: 100 kN verticales y pares de 200 kN horizontales); L2, 100 kN en el
  borde derecho con el mismo momento (50 kN verticales y 200 kN horizontales); L3, 400 kN horizontales en total en los
  dos bordes (100 kN por punto). **[VERIFICAR]** sentidos de la Fig. 26.
- Combinaciones (Tabla 6): las mismas cuatro. Base {L1}, {L2}, {L3}.
- Tabla 7: manual 42.23 × 10⁵ mm³, η = 1.16 / 1.49 / 1.07 / 1.13, PVML 126.7; MOST 34.17 × 10⁵, η = 1.17 / 1.34 / 1.04
  / 1.14, PVML 152.2. Tabla 10 (② frente a ④): ② 57.97 × 10⁵, η = 2.31 / 1.28 / 1.01 / 2.35, PVML 87.1.

### Caso X22-4: nudo de rodilla 3D (sección 4.3)

- Geometría (Fig. 30): la rodilla de X22-2 extruida, 1200 de alto, 600 + 600. Cargas en el centro de la cara cargada:
  L1 vertical 200 kN, L2 horizontal 300 kN, L3 horizontal transversal 150 kN. Seis combinaciones (Tabla 8): L1 + L2,
  L1 + L3, L1 − L2, L1 − L3, L1 + L2 + L3, L1 − L2 − L3. Base {L1}, {L2}, {L3}.
- Tabla 9: manual 53.50 × 10⁵ mm³, η = 2.05 / 1.37 / 1.02 / 1.63, PVML 123.5; MOST 47.63 × 10⁵, η = 1.70 / 1.27 / 1.03
  / 1.39, PVML 140.1 (por simetría solo se evalúan C1, C2, C3 y C5 **[VERIFICAR]** a qué columna corresponde cada η).

### Apéndice de X22

- [X22-6] (ec. 3) SIMP con varias cargas: min g(ρ) = ½·Σi βi·Ciᵀ ui(ρ), con K(ρ)·ui = Ci, V(ρ) ≤ α·V̄, ε ≤ ρ ≤ 1; βi = 1.
- [X22-7] (ec. 4) Optimización de forma con varias cargas: min g(x) = ½·Σi βi·Ciᵀ ui(x), con K(x)·ui = Ci, S(x) ≥ 1 − ε
  y xmin ≤ x ≤ xmax; vigas con h/L = 10⁻³; ε = 0.05.
- [X22-8] (ec. 5) STS con barras activas: S = (1/t)·Σ(e=1..t) |Ne| / (|Ne| + |Ve|), solo con las barras con
  |Ne| + |Ve| ≥ 0.01·max(|N| + |V|).
- [X22-9] (ec. 13) Factor de capacidad por combinación: ηi = f(Ci)u / f(Ci) (de la NLFEA; no se implementa).
- [X22-10] (ec. 13, repetida) PVML = η*·V0 / Vs, con η* el menor ηi, V0 el volumen de la estructura y Vs el del acero.
  Con η* = 1, PVML = 1/ρ (inverso de la cuantía).

---

## Caso analítico 3D: cabezal de 4 pilotes (F7a, D-198)

- **Datos:** la carga P en el nudo superior central (0, 0, h) y los pilotes en (±a, ±a, 0), con σt = σc = σ.
- **Apoyos:** los pilotes se restringen solo en z, más las restricciones mínimas de estabilidad (x, y, z en un pilote; y,
  z en otro). Con los pilotes articulados en x e y no hay tirantes (corrección del usuario).
- **Bielas:** 4, de largo √(2a² + h²), cada una con fuerza (P/4)·√(2a² + h²)/h.
- **Tirantes:** por el perímetro o por las diagonales, con el mismo volumen 2Pa²/(hσ). El LP es degenerado entre las
  dos, así que se compara el volumen, no las barras.
- **Volumen:** V = P(4a² + h²)/(hσ). Es el óptimo solo sobre la ground structure de esos 5 nudos (10 barras), y solo si
  h ≤ 2a; con h > 2a conviene una biela vertical y una pirámide.
- **En una malla densa:** el LP puede encontrar abanicos más livianos, así que solo vale V_malla ≤ V_pirámide.
- **En el oráculo:** a = 600, h = 800 y P = 10⁶ dan V = 2.6·10⁹ (σ = 1), también por enumeración de bases.

## Relación con el método del módulo (GS + LP)

- [M-1] LP con K combinaciones (decisión del usuario): min Σᵢ l̃ᵢ·aᵢ, con B·q_k = f_k (k = 1…K), −σc·aᵢ ≤ qᵢ,k ≤ σt·aᵢ
  para todo i, k, y aᵢ ≥ 0. Es [HGS19-2]/[HGS19-4] (Pritchard, Gilbert y Tyas 2005); con K = 1 se reduce a [X24-1].
- [M-2] Objetivo del módulo (decisión del usuario): el de X24, V = Σᵢ lᵢ·(qᵢ⁺/σt + qᵢ⁻/σc) en el óptimo, que es
  lᵀa con −σc·a ≤ q ≤ σt·a. Con varias combinaciones, aᵢ cubre la mayor tracción y la mayor compresión de la barra
  entre combinaciones. Parámetro w_steel (1 por omisión) que multiplica la parte de acero, solo para análisis de
  sensibilidad. **Formulación por definir en F2** (ver la SPEC): con w_steel ≠ 1, cada barra necesita dos áreas
  (a⁺ de tracción y a⁻ de compresión) para que el peso aplique solo al acero.
- [M-3] Tensiones del LP (decisión del usuario): σt = φ·fy y σc = φ·0.85·βs·f'c, con βs = 0.75 por omisión (supone el
  refuerzo distribuido de ACI 23.5) y φ = 0.75; todo parametrizable. La verificación de F5 sigue siendo obligatoria.
  **Verificado en F5a (D-191)** contra el PDF de cada perfil: ACI Tabla 21.2.1(g), ec. 23.4.3 (con βc = 1 en el LP) y
  Tabla 23.4.3(a)(d); NSR C.9.3.2.6, ec. (C-A-3) y C-A.3.2.2(a). fy ≤ 550 MPa (ACI Tabla 20.2.2.4(a); NSR C.9.4). La
  tabla completa de numerales está en D-191.
- MOST con GS (comparación, X22): para cada vector base Bi, un LP de una carga; el modelo compuesto comparte los nudos
  de carga y apoyo. La superposición de soluciones de vectores base es una cota superior del LP conjunto [M-1].

---

## Métricas de evaluación

| Métrica | Fórmula | Fuente | ¿Se puede calcular sin NLFEA? | Mejor |
|---|---|---|---|---|
| Volumen (LP) | V = lᵀa | X24-1 | Sí | menor |
| Uso de acero v | Σ aᵢ·lᵢ de los tirantes | X24-6 | Sí | menor |
| Energía de deformación s (carga unitaria) | 0.5·Σ Fᵢ·lᵢ·fy/E | X24-5 | Sí | menor |
| Índice de constructibilidad c | Σ (tan θᵢ + 0.01)·(lᵢ/lk)·minⱼ abs(aᵢ − aʲset)/(amax − amin) | X24-8, X24-9 | Sí | menor |
| Número de tirantes y de nudos | conteo con a > umbral | X24 (Tablas 5–6), FG20 | Sí | (control de complejidad) |
| Tiempo de cómputo t | tTO + te | X24 | Sí | menor |
| STS | (1/t)·Σ abs(N)/(abs(N) + abs(V)) | X20-6, X22-8 | Sí, con un pórtico de vigas esbeltas; en un GS puramente articulado vale 1 por construcción | 1 |
| Error frente al exacto | V/V_exacto − 1 | HGS19, HG15, FG20 | Sí, en los casos con solución analítica | menor |
| Capacidad p/p0, ηᵢ | NLFEA | X24, X22-9 | **No** (se toma del artículo) | mayor |
| Eficiencia η | (p/p0)/(v/v0) | X24-7 | Solo con p/p0 publicado | mayor |
| PV | Pload·Lk/(V·fy) | X20-14 | Solo con Pload publicado | mayor |
| PVML | η*·V0/Vs | X22-10 | Solo con η* publicado | mayor |
| UL/Ws, DD, CWD | NLEA (ATENA) | LG23 | No | – |

---

## Normas de F5b: ACI CODE-318-25 (SI), capítulo 23, y NSR-10, Apéndice C-A (D-192)

Leídas el 2026-12-08 por agentes de solo lectura. En el PDF de ACI (edición SI) la página física es la impresa + 1; en
el de NSR-10 (escaneado), el índice del PDF es la página impresa + 10.

| Tema | ACI 318-25 (págs. impresas) | NSR-10 (págs. impresas) |
| --- | --- | --- |
| Geometría | 23.2.2: el modelo debe ser coherente con las dimensiones de bielas, tirantes, zonas nodales y apoyos; 23.2.6: las bielas se cortan solo en nudos; 23.2.7: biela–tirante ≥ 25° (479–484) | C-A.2.3, C-A.2.4; C-A.2.5: ≥ 25° (C-468 a C-470) |
| Resistencia de diseño | 23.3.1: φFns ≥ Fus, φFnt ≥ Fut, φFnn ≥ Fun; φ = 0.75 (Tabla 21.2.1(g)) (484) | C-A.2.6 (C-A-1); C.9.3.2.6, φ = 0.75 |
| Biela | 23.4.1: Fns = fce·Acs (+ A′s·f′s), en cada extremo, el menor; 23.4.3: fce = 0.85·βc·βs·f′c; Tabla 23.4.3(a) βs; Tabla 23.4.3(b) βc = mín(√(A2/A1), 2.0) con superficie de apoyo (484–486) | C-A.3.1 (C-A-2): fce = menor de la del puntal (C-A.3.2) y la del nodo (C-A.5.2); (C-A-3) 0.85·βs·f′c (C-470 a C-472) |
| Comprobación de 23.4.4 | Vu ≤ φ·0.42·tanθ·λ·λs·√f′c·bw·d, λs de 23.4.4.1 (486); no se usa (D-192) | no existe |
| Refuerzo distribuido | 23.5.1 (obligatorio en regiones D): Tabla 23.5.1, malla 0.0025 en cada dirección o 0.0025/sin²α1 en una; restringida (23.5.3) no requiere; 23.5.2: s ≤ 300 mm, α1 ≥ 40°, dos planos si b > 250 mm, planos a ≤ 600 mm (486–489) | C-A.3.3 (solo para βs = 0.75); C-A.3.3.1 (f′c ≤ 40 MPa): Σ(Asi/(bs·si))·sen αi ≥ 0.003 (C-A-4); C-A.3.3.2: una dirección con α ≥ 40° (C-472, C-473) |
| Tirante | 23.7.2: Fnt = Ats·fy (+ Atp·Δfp); 23.8.1: eje del refuerzo = eje del tirante; 23.8.5: la fuerza se desarrolla donde el centroide sale de la zona nodal extendida (489–491) | C-A.4.1 (C-A-6); C-A.4.2; C-A.4.3.1–C-A.4.3.4 (C-473, C-474) |
| Nudo | 23.9.1: Fnn = fce·Anz; 23.9.2: fce = 0.85·βc·βn·f′c; Tabla 23.9.2 βn: 1.0 / 0.80 / 0.60; 23.9.4: Anz, la menor entre la cara ⟂ a Fus y la sección ⟂ a la resultante (491, 492) | C-A.5.1 (rotulada «(A-7)»): Fnn = fce·Anz; (C-A-8) 0.85·βn·f′c; C-A.5.2.1–3: 1.0 / 0.80 / 0.60 (C-475, C-476) |
| Aplastamiento (A2) | 22.8.3.2: A2, base del mayor tronco de pirámide 1V:2H contenido en el apoyo (468, 469) | no aplica a βc |
| Sísmico | 23.11 (SDC D–F): fce × 0.8, tirantes a 1.25fy; 23.11.1(b): no aplican 23.11.2–23.11.5 si E va multiplicado por Ωo ≥ 2.5 (494–496); D-226 | no tiene |
| Solo comentario | ws = wt·cosθ + ℓb·sinθ (Fig. R23.2.6b); wt de una capa = db + 2·recubrimiento y wt,max = Fnt/(fce·bs) (R23.8.1); ℓanc (R23.8.4) | C-RA.1 y Fig. C-RA.1.5; C-RA.4.2; C-RA.4.3 |

Erratas o ambigüedades del original anotadas:

- ACI 23.4.1 (edición SI) dice «Grade 40 or 60» por 280 o 420.
- En el texto extraído de la Tabla 23.4.3(a), la fila (c) «Boundary» queda alineada de forma ambigua; R23.4.3 la aplica
  a toda biela de borde.
- La referencia «ℓanc, see R23.8.2» de las figuras R23.2.6 corresponde a R23.8.4.
- En NSR-10, C-A.3.3 cita «C.3.2.2(a)» por C-A.3.2.2(a), la ecuación de C-A.5.1 está rotulada «(A-7)» y el Reglamento
  no define «zona nodal extendida» (solo el comentario C-RA.1).

Ejemplo resuelto para validar: Wight 9.ª ed., Ej. 17-1 (viga de gran altura, ACI 318-25, in.-lb), PDF 2338–2362. La
transcripción del agente y los valores reconstruidos están en `tests/oracles/derive_stm_checks.py`. El MNL-17(21) está
escaneado sin capa de texto y no se pudo leer; la guía CRSI no usa bielas y tirantes.

## Fuentes de F5b-2: nudos interiores y cabida (D-193)

Leídas el 2026-12-08 por agentes de solo lectura. Wight con `pdftotext`; el MNL-17, escaneado, renderizado con
pypdfium2 en el scratchpad. Las páginas son índices del PDF.

**Wight 9.ª ed., cap. 17 (ACI 318-25, in.-lb):**

- Nudo hidrostático (p. 2306): caras ⟂ a las barras, mismo esfuerzo en todas, w1:w2:w3 = C1:C2:C3. La cara de un
  tirante se toma como una placa hipotética en su extremo.
- Nudo extendido (pp. 2309–2311):
  - es la alternativa práctica: el nudo más el concreto en las prolongaciones de bielas, apoyos y tirantes;
  - las tensiones de cara pueden diferir si las resultantes coinciden, no superan fce y son uniformes en cada cara;
  - la Ec. 17-14, ws = wt·cosθ + ℓb·sinθ, vale también fuera de lo hidrostático.
- Subdivisión (pp. 2313–2315, Fig. 17-15): con más de tres fuerzas, subnudos de tres fuerzas con una resultante
  interna; el esfuerzo en la cara entre subnudos no debe superar fce.
- En nudos interiores βc = 1 (Tabla 23.4.3(b), «other cases»). En los ejemplos, el ancho de cara usa el menor fce
  entre biela y nudo.
- Botella (p. 2289): bef = a + ℓ/6, sin superar el ancho disponible (hipótesis del autor sobre Schlaich y Weischede).
- Cabida: «Struts cannot cross or overlap» (p. 2325) y «the entire truss fits within the beam» (p. 2337). Los ejemplos
  solo piden dibujar a escala (pp. 2377, 2399–2401); no hay un procedimiento geométrico formal.
- Ej. 17-1, nudo B bajo la columna (pp. 2343–2359):
  - subnudos B1 (611 kips) y B2 (382 kips), con wB1 = 6.66 in y wB2 = 4.16 in (fce 3400 psi), que caben en la columna
    de 24 in;
  - la altura del nudo, 8.6 in, sale de φAs·fy = 590 kips.
- Referencias del libro: Schlaich, Schäfer y Jennewein (1987), PCI J. 32(3); Schlaich y Schäfer (1991), Struct. Eng.
  69(6); FIP (1999); ACI SP-208 (2002) y SP-273 (2010); ACI 445 (2020).

**ACI MNL-17(21), vol. 2, cap. 14 (ACI 318-19, in.-lb), PDF 196–261 del archivo de 490 páginas:**

- Cinco ejemplos: E1 y E2, vigas de gran altura; E3 y E4, ménsulas; E5, cabezal de cinco pilotes.
- Siempre βc = 1. Ningún ejemplo usa nudos hidrostáticos ni verifica solapes, salvo una suma de áreas bajo la columna
  en E5.
- E2 (PDF 212–227):
  - b = 20 in, f′c = 4000 psi, Pu = 456 kips, θ = 60°;
  - nudos N1 (0, 6.5), N2 (45, 84.5), N3 (45, 6.5) y N4 (90, 84.5) in, con simetría en x = 135 in;
  - N2 (CCT interior): la cara de S1, 264 000/(2040·20) = 6.5 in;
  - N3 (CTT interior): la altura por la transferencia T1 − T2, 263 000/(0.75·2040·20) = 8.6 in.
- Erratas que anotó el agente:
  - E2: interiores llamadas «S2 y S3» y «Node N1» en el Step 11;
  - E4: 1020 frente a 1530 psi;
  - E5: imprime βs = 0.75 pero calcula con 0.6.

## Fuentes de F7b: MNL-17 E5 y ACI 318-25 sobre cabezales (D-199)

**MNL-17(21), cap. 14, Ejemplo 5 (PDF 247–259; ACI 318-19, in.-lb), cabezal de cinco pilotes** (también Klein, SP-208,
ej. 9):

- **Geometría:**
  - cabezal de 120 × 120 in; columna de 24 × 24 in;
  - 5 pilotes de 14 × 14 in, empotrados 6 in: las esquinas a 18 in de los bordes (±42 in del centro) y uno al centro;
  - f′c = 4000 psi y fy = 60 000 psi; se desprecia el peso propio.
- **Caso I:**
  - Pu = 1.2·550 + 1.6·275 = 1100 kip, con 220 kip por pilote;
  - la carga va en cinco áreas iguales de la columna (115.2 in²): cuatro a ±7 in y una al centro;
  - profundidad de la cercha 29.5 in (44 − 6 − 3.5 − 5) y α = arctan(29.5/(√2·42 − √2·7)) = 30.8°;
  - **fuerzas:** S1 = 220/sin30.8° = 430 kip, T1 = S2 = 430·cos30.8°·cos45° = 261 kip y S3 = 220 kip;
  - **resistencias (Step 6):**
    - βc = 1 «conservadoramente»;
    - S2 de borde, φfce = 2550 psi;
    - las demás con βs = 0.6, citando 13.4.6.4 de ACI 318-19, φfce = 1530 psi;
    - nudos: CCC 2550 psi, CCT 2040 psi y CTT 1530 psi.
  - **N1 (Step 7), que E5 llama CCT:**
    - aplastamiento: 2040 × 196 = 399 840 lb ≥ 220 kip;
    - wt = 2 × 7.5 in, ws = 14·sin30.8° + 15·cos30.8° = 20.1 in y φFns = 1530 × 14 × 20.1 = 430 500 lb ≥ 430 kip;
    - Ats = 261 000/(0.75 × 60 000) = 5.8 in², con 6 #9 en dos capas.
  - **N2, el nudo superior CCC:**
    - S3: Acs = 220 000/1530 = 144 in²;
    - cada diagonal: A2 = (576 − 144)/4 = 108 in², cuadrada con ws = √(430 000/1530) = 16.8 in;
    - ws2 = 108/16.8 = 6.4 in y ws1 = 15.7 in (de ws = ws2·sinα + ws1·cosα);
    - S2: φFns = 2550 × 16 × 15.7 = 640 560 lb (escribe 16 por 16.8);
    - H = 29.5 + 6 + 15/2 + 15.7/2 = 50.8 in, y se usan 52 in.
- **Caso II:**
  - Pu = 940 kip y Mu = 1.2·200 + 1.6·200 = 560 ft·kip;
  - reacciones de 228, 188 y 148 kip; en la columna, 428, 428, −52 (tracción), −52 y 188 kip;
  - fuerzas: S1 = −445, S2 = −336, S3 = −58, S4 = −35, S5 = −446, S6 = −188, T1 = 271, T2 = 52 y T3 = 200 kip (Step 11);
  - **N1:** wt = 2 × 8 in, ws = 20.9 in y φFns = 1530 × 14 × 20.9 = 447 678 lb ≥ 445 kip; Ats = 271 000/45 000 = 6.0 in²;
  - **nudo superior (Step 13):** la suma de las áreas, 120 + 122 + 2·(89 + 58 + 20) = 576 in², es igual a la columna;
    H = 29.5 + 6 + 16/2 + 16.7/2 = 51.85 in.
- **Notas del Step 14:**
  1. refuerzo adicional en el perímetro a la altura de los pilotes;
  2. «geometric dissimilarities between struts and nodes can be neglected, but checks should be made to assure the
     centroid is properly located and node area is sufficient».
- **Diferencias con ACI 318-25 (manda la norma, D-199):**
  - βs = 0.6 ya no existe: R13.4.6.6 remite a las filas (d) o (f);
  - N1 ancla dos tirantes (en x y en y), así que es CTT (Tabla 23.9.2(c)).
- **Sectional (Step 3, para F7c):** h = 50 in, d = 39.5 in; cortante en dos direcciones con λs = 0.636 y vc = 161 psi;
  Mu = 1140 ft·kip, 10 #9 en cada dirección.

**ACI CODE-318-25, texto extraído del PDF:**

- **13.2.6.5:** «Foundation design in accordance with the strut-and-tie method, Chapter 23, shall be permitted».
- **R13.2.6.5:** los cabezales se pueden diseñar con un STM 3D que cumpla el capítulo 23 (Adebar et al. 1990) «provided
  the shear force limits of 23.4.4 are also satisfied».
- **13.4.6.5:** «Except for pile caps designed in accordance with 13.2.6.5», el cabezal cumple (a) ϕVn ≥ Vu (22.5, una
  dirección) y (b) ϕvn ≥ vu (22.6, dos direcciones), con Vu según 13.4.6.7.
- **13.4.6.6:** con el STM, fce de las bielas según 23.4.3. **R13.4.6.6:** «It is typically necessary to take the effective
  concrete compressive strength from expression (d) or (f) in Table 23.4.3(a) because it is generally not practical to
  provide confining reinforcement satisfying 23.5 in a pile cap».
- **23.4.4:** si βs = 0.75 sale de la fila (e), Vu ≤ ϕ·0.42·tanθ·λ·λs·√f′c·bw·d (23.4.4), con λs de 23.4.4.1.
- **23.5.3:** las bielas están restringidas si (a) la región es continua perpendicular al plano del modelo, (b) «the
  concrete restraining the strut extends beyond each side face of the strut a distance not less than half the width of
  the strut», o (c) la biela está en un nudo restringido según 15.5.2.5.
- **NSR-10:** el PDF del Título C está escaneado, sin capa de texto; C.15 se lee renderizando las páginas en F7c.

## Fuentes de F7c: cabezales (D-200)

Leídas el 2026-12-11 en el PC de la oficina, sin librerías de PDF: un script de Python puro (zlib y Pillow) lee la xref
comprimida del PDF, extrae la imagen escaneada de cada página (NSR-10) o el texto de su flujo de contenido (ACI). En el
PDF de NSR-10, el índice de página (desde 0) es la página impresa + 9 (C-271 es el índice 280; C-294, el 303).

- **NSR-10 C.15.5.3 (pág. C-294):** «Cuando la distancia entre el eje de cualquier pilote y el eje de la columna es mayor
  a dos veces la distancia entre la parte superior del cabezal de los pilotes y la parte superior del pilote, el cabezal
  de los pilotes debe cumplir con C.11.11 y C.15.5.4. Otros cabezales de pilotes deben cumplir ya sea con el Apéndice
  C-A, o ambos C.11.11, y C.15.5.4. Si se usa el Apéndice C-A, la resistencia a la compresión efectiva del concreto de los
  puntales, fce, debe determinarse usando C-A.3.2.2(b).»
- **CR15.5.3:** los cabezales sobre pilotes en más de un plano pueden diseñarse con modelos tridimensionales de
  puntal-tensor que cumplan el Apéndice C-A; fce de C-A.3.2.2(b) porque en general no es posible el refuerzo de
  confinamiento de C-A.3.3.1 y C-A.3.3.2 en un cabezal.
- **C.15.5.4 (pág. C-294):** la reacción del pilote cuenta completa a dpile/2 o más afuera de la sección, nada a dpile/2
  o más adentro, interpolada entre ambas (la misma regla de ACI 13.4.6.7; ya implementada en D-138).
- **ACI 318-25, 23.4.4 y 23.4.4.1 (pág. 486, texto del flujo de contenido):** «If use of βs of 0.75 is based on line (e)
  of Table 23.4.3(a), member dimensions shall be selected to satisfy Eq. (23.4.4)», Vu ≤ φ·0.42·tanθ·λ·λs·√f′c·bw·d; λs
  = 1.0 con la malla de 23.5 (a) y, sin ella, (b) ec. (23.4.4.1), λs = √(2/(1 + d/250)) ≤ 1. R23.4.4: la ecuación
  evita la falla por tensión diagonal, cuya resistencia crece con el ángulo de la biela.
- La Tabla 23.4.3(a) de ACI 318-25: (d) malla de la Tabla 23.5.1, 0.75; (e) sin ella pero cumpliendo 23.4.4, 0.75; (f)
  los demás casos, 0.4 (ya en `codes/aci_318_25/strut_and_tie.py`).

## Datos que no se pudieron extraer con seguridad

Resumen de los **[VERIFICAR]** del documento:

1. Conectividad de los tirantes de todas las figuras (LG23 Fig. 4, 11, 17; X20 Fig. 16, 35; X22 Fig. 18): solo hay
   fuerzas y áreas, sin a qué nudos une cada barra. Sin eso no hay oráculo de equilibrio con fuerzas por barra.
2. LG23: cotas exactas del Beam on Beam, el High Wall y el Dapped Beam leídas de figuras; tipo de apoyos; el nudo 15 de
   HW-ST1, que no está en la Tabla 4.
3. X20: posición exacta de los apoyos del dapped-end; asignación de las regiones prohibidas g1…g6.
4. X24: espesor de la viga con abertura (X24-1) y del dapped-end (X24-2); altura y posición de la abertura de X24-2; el
   reparto de aset en el índice c; la superficie "as" de lk; el volumen base de v0 (1 %); la unidad de s (N·mm en la
   Tabla 2 frente a N·m en las Tablas 3 y 4); unidades de j.
5. X22: discretización exacta de L3 (momento) en la viga de gran altura; sentidos de las cargas del nudo en T; columnas
   de η en la Tabla 9.
6. HGS19: la fórmula de Δm del script frente a la ec. 7; el signo de los duales de HiGHS; el volumen analítico de la
   media rueda.
7. HG15: geometría, apoyos y cargas de sus cuatro casos; las ec. 4–7 (se derivan analíticamente en F4b).
8. FG20: páginas 17–23 sin leer (apéndices); mallas exactas de FG-2 y FG-3; si HiGHS admite restricciones perezosas en
   un *callback* de MIP.

## Qué sirve de oráculo para cada fase

- **F1 (ground structure):** exactos de HGS-1: con mallas de 20 × 10, 40 × 20 y 60 × 30 divisiones, 231 / 861 / 1891
  nudos y 16 290 / 225 848 / 1 086 938 barras sin solapes (filtro por mcd sobre la malla entera). Para dominios con
  huecos, ninguna barra cruza el hueco de HGS-6. Las cifras de X24 (53 000 y 143 000 barras) solo como orden de
  magnitud.
- **F2 (LP de una carga):** volúmenes de HGS-1 (7.0747, 7.0454, 7.0376 P·L/σ0) y su exacto 7.024707829; el LP de FG-2
  (40.45·Q·d con 99 nudos); oráculos analíticos propios en `tests/oracles/mechanics/` (barra única, ménsula de dos
  barras, viga con dos cargas simétricas); el volumen de acero de X24 (Tabla 5) como comparación aproximada.
- **F3 (varias combinaciones):** la RREF de X22 (ec. 9–12) es exacta; FG-1 sin límite de complejidad (2.121, 2.072 y 2
  d·Q/σ para θ = π/4, 3π/8 y π/2) y el voladizo de Chan de HG15 (5.2450), los dos con un área por barra; el LP conjunto
  debe dar volumen ≤ superposición de bases (MOST) y ≤ la suma de un LP por combinación. FG-3 no se usa (LP publicado
  solo como «+2.3 %» y malla ambigua, D-187).
- **F4a (costo por nudo):** HG15 (columna «con longitud de nudo») y la tendencia del número de tirantes con j de X24.
- **F4b (optimización geométrica):** HG15 (columna «con optimización geométrica») y FG-2 (+0.8 % tras GO).
- **F4c (MILP, opcional):** FG-1 con 3 nudos (2.553, 2.158, 2.000) y FG-2 con límite de nudos (Tabla 2).
- **F5 (chequeos):** casos de MNL-17 o Wight; estos artículos usan el EC2 [X20-12, X20-13], que no aplica a los
  perfiles del repo.
