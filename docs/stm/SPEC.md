# Especificación del módulo de bielas y tirantes (STM)

Estado: **aprobada por el usuario con ajustes** (2026-12-04, D-184). F1 cerrada (D-185); F2 cerrada (D-186); F3 cerrada
(D-187); F4a cerrada (D-188); F4b cerrada (D-189); F4c
cerrada (D-190), antes de F5 por decisión del usuario; F5a y el posproceso de cruces cerrados (D-191); F5b-1 y F5b-2
(D-192, D-193), F6a (D-194), F6b (D-195) y F6c (D-196) cerradas.

Fuente de las ecuaciones y los casos: [NOTES.md](NOTES.md) (claves `[X20-k]`, `[X22-k]`, `[X24-k]`, `[LG23-k]`,
`[HGS19-k]`, `[HG15-k]`, `[FG20-k]` y `[M-k]` para lo propio del módulo). Las normas: ACI CODE-318-25, capítulo 23, y
NSR-10, Apéndice C-A, leídas de los PDF de `references/` en la fase F5.

## Checklist de fases

- [x] F0: exploración, NOTES.md, esta SPEC y la sección de CLAUDE.md (aprobada con ajustes, 2026-12-04).
- [x] F1: dominio y ground structure (D-185, 2026-12-04).
- [x] F2: LP de volumen mínimo con una carga, dos áreas por barra y *member adding* (D-186, 2026-12-05).
- [x] F3: varias combinaciones (LP conjunto; MOST para comparar; `single_area` solo para validar) (D-187, 2026-12-05).
- [x] F4a: costo por nudo (longitudes de nudo de Parkes) (D-188, 2026-12-05).
- [x] F4b: optimización geométrica (D-189, 2026-12-07; SLP con HiGHS).
- [x] F4c: layout sin cruces de bielas con MILP (D-190, 2026-12-07; restricciones de cruce por iteración, búsqueda
  «auto»).
- F4 congelada (D-191, 2026-12-08): flujo por omisión LP → GO → posproceso «struts»; un ejemplo publicado que se
  reproduce dentro del 0.5 % se da por terminado.
- [x] F5a: perfil normativo (φ, βs, βc, f'c, fy) → σc y σt del LP; área de los tirantes; rechazo de single_area; y el
  posproceso de cruces de la GO (D-191, 2026-12-07).
- [x] F5b-1: bielas, nudos con placa (incluido el apoyo en tramo), βc, tirantes (área y anclaje), ángulo de 25° y
  refuerzo distribuido con el βs que resulta (si no se cumple, 0.4 en ACI y 0.60λ en NSR) (D-192, 2026-12-08).
- [x] F5b-2: nudos interiores sin placa (cada cara con el ancho que exige su barra, subdivisión de Wight, nudo
  extendido) y cabida de zonas nodales y bielas en el dominio, sin superponerse (D-193, 2026-12-08).
- F5c, combinaciones NSR-10/ACI desde cargas base (riesgo 11): **desechada** (D-220, D-228): va contra la regla del repo «no se
  generan combinaciones».
- F6 partida en tres (decisión del usuario, 2026-12-09):
  - [x] F6a: entrada JSON (`stm_regions` en el proyecto), flujo de diseño en el engine, selección automática de las barras
    de los tirantes con anulación, verificaciones, `resultado.json`, memoria (texto y PDF), ejemplos en los dos perfiles,
    formato y huellas (D-194, 2026-12-09). Se midió `joint_fraction > 0`: 0.06 deja el modelo limpio y queda por omisión
    (decisión del usuario; se vuelve a medir en F7 con los cabezales). El modelo reportado cierra el equilibrio (D-194).
  - [x] F6b: figuras SVG del modelo (por combinación y envolvente) en `reporting/figures.py`, como figura de cálculo, y en
    la memoria: barras numeradas con su fuerza, grosor ∝ |F|, marcas de FAIL, escala y leyenda; el SVG fuera de la huella
    y el determinismo probado aparte (D-195, 2026-12-09).
  - [x] F6c: despiece, cartilla y dibujo de los tirantes, por cadena de tramos colineales (`chain_angle`, 5°; selección
    por cadena y anclaje solo en sus extremos), y de la malla a 0° y 90° recortada con las aberturas (D-196, 2026-12-09).
  - Desechado: despiece de la malla con otros ángulos; queda el aviso (D-228). Hecho: el choque entre la malla y los tirantes y la cabida de la pata del
    gancho (D-221, 2026-12-24).
  - Hecho: tirantes en varias capas (D-197, 2026-12-11): hasta `max_layers` (2) capas iguales y alineadas con el
    centroide en `cover` (D-185), por etapas (una capa salvo que no quepa) y un número de capas por cadena.
- F7, 3D y cabezales de pilotes, partida en tres (decisión del usuario, 2026-12-11):
  - [x] F7a: layout 3D: dominio prismático (planta con aberturas, extruida), malla y ground structure 3D, cargas y
    apoyos en área, LP, simplificación y GO en 3D; el MILP sin cruces queda solo para 2D (D-198, 2026-12-11).
  - [x] F7b: verificaciones 3D: bielas cuadradas y nudos con áreas (hipótesis del módulo), placas en las caras, βc con A2
    en 3D, tirantes y anclaje, restricción automática de 23.5.3(b) y cabida 3D; MNL-17 E5 como oráculo (D-199,
    2026-12-11).
  - [x] F7c: cabezales: el STM como alternativa elegible en `pile_caps` (`method = "stm"`), con la entrada generada desde
    el cabezal; ACI 23.4.4 por dirección, NSR-10 C.15.5.3, franjas de tirante en la malla, memoria y figuras (D-200,
    2026-12-11). Pendientes: franjas concentradas declarables sobre los pilotes y el STM en el diseño (F8); la malla 3D
    de refuerzo distribuido; varias combinaciones que se invierten (riesgo 12) dan modelos difusos. Cierre: tirantes solo
    en x, y (la malla) o z (pasadores o anclaje), +ΔR en las cargas y la medición de 5, 6 y 9 pilotes (D-200).
  - [x] F7d (decisión del usuario, 2026-12-11; antes de F8): en los cabezales, las secciones sirven para diseño y
    verificación y el STM solo para diseño. Con `method = "stm"` el usuario no declara la malla: el STM genera el modelo
    (tirantes horizontales en cualquier dirección con desempate hacia x e y, corregido en D-224: de pilote a pilote; verticales solo bajo la columna o sobre un
    pilote), propone una franja por cadena de tirantes (choose_bars de D-194/D-197, ancho del pilote o wt, niveles
    apilados donde se cruzan, nudos en el centroide ponderado de las franjas), los tirantes verticales (pasadores y
    `pile.anchorage`) y la malla mínima de fondo, con anulación opcional; verifica ese armado (el STM en lugar del
    cortante y la flexión por secciones con As·cos²θ) y genera despiece, cartilla, DL-NET y dibujo con barras oblicuas.
    Se eliminó la verificación STM de una malla declarada y la restricción x/y del cierre de F7c (D-201, 2026-12-11).
    **Prioridad: 23.4.4 en 3D** (R13.2.6.5): sin ella, en ACI toda biela de cabezal sin malla va con βs = 0.4 (fila (f));
    si la cumple, aplica la fila (e) con 0.75 (decisión del usuario, D-199).
  - Hecho en F7b (D-199): la verificación automática de ACI 23.5.3(b) en 3D (el concreto a cada lado de la biela ≥ la
    mitad de su ancho, perpendicular al eje en su tramo libre). En 2D la restricción se sigue declarando.
- F8, partida (decisión del usuario, 2026-12-12):
  - [x] F8a-1: combinaciones como escenarios (D-202): con más de un escenario el analista declara `joint` (un solo modelo,
    D-187) o `scenarios` (un modelo por escenario, enfoque ② de Xia 2022); con `scenarios`, el refuerzo es la envolvente
    (el mismo tirante en la misma posición se pone una vez, con el mayor Ats,req) y cada escenario se verifica con su
    modelo contra ese refuerzo; en las regiones 2D y en los cabezales (2026-12-12).
  - [x] F8a-2: lo que propone la envolvente (D-203): pasadores bajo la columna (compatibles con `columns[].bars`) y anclaje
    del pilote a tensión para los tirantes verticales; extremo por franja o cadena (recto → 90° → 180° → diámetro menor),
    automático sin `end` y fijo con él, en el cabezal y en 2D (2026-12-12). Ángulos menores de 25°: medidos, ninguno de la
    GO; quedan en FAIL (geometría, F8b), con el agudo entre ejes de 23.2.7 (decisiones del usuario, D-203).
  - [x] F8a-3: limpieza del modelo 3D (D-204): un cruce sobre un nudo existente lo reutiliza (sin nudos duplicados) y
    cada placa del cabezal toma los nudos de su área (bielas internas a la zona). Los cruces por ancho entre bielas en
    3D quedan fuera: ninguna vía medida (nudo en el cruce con reconexión, lazo externo de HG15, prohibir la biela más
    débil, subir `joint_fraction`) terminó sin cruces con el volumen ≤ 5 %; la verificación los muestra como FAIL de
    cabida (2026-12-19).
  - [x] F8b: búsqueda de costo sobre las dimensiones con el STM (arreglos, h y f′c del diseño de cabezales, D-141), con
    tope de tiempo repartido entre cabezales y el reporte de los descartes (D-209). Con el sismo completo de los ejemplos
    STM ninguna candidata cumplía (ninguna se descarta solo por cruces): el modelo se vuelve difuso con `joint` y cuando
    la columna tira del cabezal (resuelto en D-210). Ejemplo `diseno_cabezal_stm` con sismo moderado, `scenarios` y columna de 700 mm, que
    cumple en los dos perfiles (2026-12-20).
  - [x] Columna en tracción (D-210): las esquinas traccionadas entran por la línea de pasadores, el pasador se ancla con la
    zona nodal extendida, una capa intermedia de franjas en x y en y (solo si el modelo la necesita, en el nivel más bajo
    que cumple) y la malla superior por el momento negativo. Ejemplos `cabezal_stm_sismo` y `diseno_cabezal_stm_sismo`
    (2026-12-22).
  - [x] Entrada de la columna por el bloque de compresión y la tracción de sus barras, una sola regla para todas las
    combinaciones (D-215, 2026-12-23); reemplaza los puntos fijos de D-210.
  - [x] Nivel de los nudos: las barras inferiores suben hasta ellos cuando las pasadas oscilan (D-216, 2026-12-23).
  - [x] Tiempo del STM del cabezal (antes de F8c, D-211): el LP sin las columnas de acero nulo (D-212, 2026-12-22).
  - [x] F8c: el armado propuesto se puede construir (D-211, D-213): la pila de barras sin choques y con su d real, las barras de
    la columna y los pasadores como dos grupos con una sola ubicación en el modelo, la cartilla y los planos, y la cabida de la
    pata del gancho (2026-12-22). Salen las franjas concentradas declarables (el STM ya las propone; solo tendrían
    sentido en el método por secciones). El costo de las regiones 2D se aplazó y se hizo en D-228.
  - [x] Tiempo del diseño STM del cabezal: escenarios sin repetir y en paralelo, con resultados idénticos (D-214, 2026-12-23).
  - [x] Cierre del módulo (2026-12-24): la malla del cabezal cumple la franja central (D-217); siempre un modelo por escenario en los
    cabezales (D-218); la malla distribuida de las regiones 2D la propone el programa (D-219); anclaje como está y límites conocidos
    (D-220).
  - [x] El armado se puede construir y se ancla (2026-12-24): acomodo en planta y largo de cada barra (D-221, D-222), vistas propias
    (D-223), franjas de pilote a pilote (D-224) y tirantes solo hasta donde sus barras se anclan, con el pilote en tracción (D-225).
  - [x] Sismo especial de ACI con el Ωo de las cargas declarado (23.11.1(b)) y malla distribuida 3D como límite conocido (D-226,
    2026-12-24).
  - [x] Diferidos (D-228, 2026-12-24): costo de las regiones 2D con `stm_prices`. Desechados: ACI 23.11.2 a 23.11.5, el anclaje de
    TxDOT 0-6953-1, el despiece de mallas a otros ángulos y F5c.
  - [x] Malla distribuida de las caras laterales en los cabezales con los pilotes en una fila (D-229, 2026-12-24). No queda ningún
    diferido del STM.

Prioridad en el ROADMAP (decisión del usuario): F1–F3 (2D) ahora; F7 alineada con el módulo de cabezales.

## Decisiones del usuario

Registradas en D-184 (`docs/decisions.md`); las que se tomen en cada fase se registran igual.

1. Método principal: ground structure con el LP de volumen mínimo [X24-1], [HGS19-1].
2. Varias combinaciones: un solo LP con aᵢ ≥ |qᵢ,k|/σ para toda combinación k [M-1]; MOST [X22-3] solo como
   alternativa de comparación.
3. Solver: `highspy` (ya fijado en el extra `opt`, `highspy==1.15.1`) detrás de una interfaz `solve_lp()`, con
   `scipy.optimize.linprog` como respaldo. HiGHS también resuelve el MILP de F4c.
4. Objetivo del LP: el de X24, Σ l·(q⁺/σt + q⁻/σc) [M-2], con un parámetro `w_steel` (1 por omisión) solo para análisis
   de sensibilidad. Sin precios en el LP: el costo va en F8.
5. Tensiones del LP [M-3]: σc = φ·0.85·βs·f'c con βs = 0.75 por omisión (supone el refuerzo distribuido de ACI 23.5);
   σt = φ·fy; φ = 0.75. Todo parametrizable. F5 sigue siendo obligatoria (ancho de bielas y nudos con el espesor real).
6. Referencias de F1–F4: HGS19 como implementación de referencia de F1–F4a (se reescribe con esta arquitectura y sus
   ejemplos son pruebas de validación; no se copia el script); HG15 (resumen del usuario) para F4a y F4b; FG20 para
   F4c. Liu et al. (2023) descartado.
7. Nombres: carpeta `stm/` y tipo de proyecto `strut_and_tie`.
8. Cargas distribuidas y placas: desde F2, tramos que se reparten automáticamente en varios nudos; el ancho de placa se
   usa en F5 para el nudo.
9. Primero 2D (vigas de gran altura, extremos rebajados, ménsulas); después 3D (cabezales de pilotes).
10. Verificaciones: ACI 318-25 cap. 23 y NSR-10 Apéndice C-A (βs, βn, nudos CCC/CCT/CTT, área y anclaje de tirantes).
11. Interno en SI (N, mm, MPa). SVG con bielas azules y tirantes rojos, con grosor proporcional a la fuerza.
12. Sin NLFEA. La validación se hace contra lo publicado en los artículos.
13. NOTES.md versionado en `docs/stm/`, con palabras propias (sin texto ni figuras copiadas). Los PDF se quedan en
    `references/`.

## Cómo encaja en el repo

El repo ya tiene capas fijadas por lint-imports (`cli → engine → reporting | io | setup → domain : design : detailing :
drawing → codes | mechanics → model → errors`) y reglas (CLAUDE.md): fórmulas normativas solo en `codes/<perfil>/`;
`mechanics/` neutro, sin φ ni numerales; `domain/` arma cada `Check`; `engine.py` solo orquesta; unidades convertidas
solo al cargar y al presentar. Los módulos pedidos (geometry/domain, ground_structure, layout_lp, multiload, simplify,
checks_aci, plot, report) se reparten así, sin un paquete `stm/` aparte dentro de `src/`, que rompería las capas:

| Módulo pedido | Ubicación en el repo | Capa | Contenido |
|---|---|---|---|
| entrada | `model/strut_and_tie.py` | model | Proyecto STM validado con pydantic (dominio, aberturas, apoyos, cargas puntuales y repartidas, placas, combinaciones, materiales, espesor); conversión kN → N al cargar. |
| geometry / domain | `mechanics/stm/domain.py` | mechanics | Polígono del dominio con aberturas, retranqueo del recubrimiento (X24), malla de nudos, prueba de barra dentro del dominio. Reutiliza `mechanics/polygon.py`. |
| ground_structure | `mechanics/stm/ground.py` | mechanics | Barras potenciales (completa o por nivel de conectividad), filtro de dominio, barras solapadas, matriz B [HGS19-6]. |
| solver | `mechanics/stm/solver.py` | mechanics | `solve_lp()`: interfaz única; highspy por omisión y `scipy.optimize.linprog` de respaldo; devuelve primal y duales. |
| layout_lp | `mechanics/stm/layout.py` | mechanics | LP [M-1] con el objetivo [M-2]; *member adding* [HGS19-5, HGS19-7]. |
| multiload | `mechanics/stm/combinations.py` | mechanics | RREF de Ψ y vectores base [X22-3 a X22-5]; MOST con GS para comparar. |
| simplify | `mechanics/stm/simplify.py` | mechanics | F4a (longitudes de nudo), F4b (optimización geométrica), F4c (MILP). |
| métricas | `mechanics/stm/metrics.py` | mechanics | v, s, c, número de tirantes y nudos, error frente al exacto [X24-5 a X24-9]. |
| checks_aci | `codes/aci_318_25/strut_and_tie.py` y `codes/nsr_10/strut_and_tie.py` | codes | βs, βn, fce, φ, resistencias de bielas, nudos y tirantes, con el nombre de su numeral; mismos nombres públicos en los dos perfiles (prueba de conformidad). Aquí también la σc y la σt del LP [M-3], que dependen del perfil. |
| armado de las verificaciones | `domain/strut_and_tie/` | domain | Clasificación de nudos (CCC/CCT/CTT), anchos de bielas y nudos, `Check` por elemento y estado agregado en `domain/status.py`. |
| costo (F8) | `design/strut_and_tie/` | design | Ciclo externo sobre las dimensiones, cada solución verificada por `domain/`. |
| plot | `drawing/` (vista nueva en `drawing/views.py`, salida en `drawing/svg.py`) | drawing | Modelo de dibujo neutro y SVG: bielas azules, tirantes rojos, grosor ∝ fuerza. |
| report | `reporting/` | reporting | `resultado.json`, memoria (texto y PDF) y glosario de los nombres de las verificaciones. |
| orquestación | `engine.py` y `cli.py` | engine, cli | Un `RUN_KINDS["strut_and_tie"]` y el subcomando `structurelab-rc run`. |

Otras piezas que pide el repo: ejemplos en `examples/<perfil>/stm/` con su `LEEME.md` y la copia congelada `pruebas/`;
formato en `docs/formatos/stm.md`; oráculos en `tests/oracles/mechanics/` (sin importar el paquete); huellas al tener
ejemplos; la entrada en el ROADMAP.

## API pública propuesta

Entrada (pydantic en `model/`, valores internos en N y mm):

```python
class StmDomain(BaseModel):          # polígono exterior y aberturas, en mm
    outline: list[tuple[float, float]]
    openings: list[list[tuple[float, float]]] = []
    thickness: float                 # mm (2D)
    cover: float                     # mm: retranqueo del dominio (X24)

class StmSupport(BaseModel):         # puntual o placa (tramo repartido en varios nudos)
    id: str
    start: tuple[float, float]
    end: tuple[float, float] | None = None    # None: apoyo puntual
    fixed: tuple[bool, bool]         # restringe x, y

class StmLoad(BaseModel):            # una carga Lj (X22-1)
    id: str
    points: list[tuple[tuple[float, float], tuple[float, float]]] = []          # (punto mm, (Fx, Fy) N)
    segments: list[tuple[tuple[float, float], tuple[float, float], tuple[float, float]]] = []
                                     # (inicio, fin, (Fx, Fy) total N), repartida en los nudos del tramo

class StmCombination(BaseModel):     # Ci = Σ ψij·Lj, ya mayorada (no se generan combinaciones)
    id: str
    factors: dict[str, float]

class StmProject(BaseModel):
    profile: Literal["aci-318-25", "nsr-10"]
    domain: StmDomain
    supports: list[StmSupport]
    loads: list[StmLoad]
    combinations: list[StmCombination]
    concrete: Concrete               # f'c (los del repo)
    steel: Steel                     # fy
    layout: LayoutOptions            # separación de la malla, conectividad, βs, φ, w_steel, member adding
    simplification: SimplifyOptions | None = None    # F4
```

Salida (dataclasses congeladas en `mechanics/stm/`):

```python
@dataclass(frozen=True)
class GroundStructure:
    nodes: tuple[tuple[float, float], ...]      # mm
    bars: tuple[tuple[int, int], ...]
    lengths: tuple[float, ...]                  # mm

@dataclass(frozen=True)
class LpSolution:                               # lo que devuelve solve_lp()
    status: Literal["optimal", "infeasible", "unbounded", "error"]
    x: tuple[float, ...]
    objective: float
    duals: tuple[float, ...]                    # de las restricciones de igualdad (desplazamientos virtuales)

@dataclass(frozen=True)
class Member:                                   # F2 (D-186): dos áreas por barra; F3 (D-187): combinaciones
    bar: int                                    # índice en la ground structure
    nodes: tuple[int, int]
    steel_area: float | None                    # mm², a_t: el acero del tirante (mayor tracción); None en single_area
    concrete_area: float | None                 # mm², a_c: el concreto de la biela (mayor compresión); None en single_area
    area: float | None                          # mm², el área única de single_area (solo validación; F5 la rechaza)
    forces: tuple[float, ...]                   # N por combinación; + tracción, − compresión
    kind: Literal["strut", "tie", "mixed"]      # "mixed": trabaja a tracción y a compresión
    tension_combination: int | None             # la combinación de la mayor tracción
    compression_combination: int | None         # la combinación de la mayor compresión

@dataclass(frozen=True)
class StmLayout:
    nodes: tuple[tuple[float, float], ...]
    members: tuple[Member, ...]
    volume: float                               # mm³, Σ l·(a_t + a_c), sin w_steel ni longitudes de nudo (D-186)
    steel_volume: float                         # mm³, v [X24-6]
    status: Literal["optimal", "infeasible", "unbounded", "error"]
```

Las verificaciones salen como `Check` del repo (nombre en español sin tildes, numeral, demanda, capacidad, estado y
valores), como en los demás elementos.

## Plan de fases y criterios de aceptación

Regla de cada fase (CLAUDE.md, «Módulo STM»): plan → pruebas que fallan → implementación, sin cambiar las pruebas para
que pasen. Cada fase cierra con sus pruebas, ruff, mypy y lint-imports limpios, el checklist de esta SPEC al día y la
aprobación del usuario.

### F1: dominio y ground structure

- Dominio poligonal con aberturas y retranqueo del recubrimiento (cover = distancia de la cara al centroide del tirante);
  los puntos de carga y apoyo declarados en una cara se proyectan `cover` perpendicularmente a esa cara (en una esquina,
  al vértice retranqueado), guardando el original, el proyectado y el desplazamiento.
- Malla con origen en la esquina inferior izquierda de la caja del dominio retranqueado, ajustada por eje
  (n = ⌈L_ef/spacing⌉, s = L_ef/n): `spacing` es la separación máxima y las filas extremas caen en las líneas de tirante.
  Los puntos extra a menos de la tolerancia (1e-9·spacing) de un nudo se ajustan a él. Tipos extensibles a 3D.
- Barras potenciales con conectividad completa: n(n − 1)/2 antes del filtro. Se descartan las que salen del dominio o
  cruzan una abertura; las solapadas (con un nudo intermedio de la malla) se descartan salvo que se pidan, como en
  HGS19 sin costo por nudo y como pide FG20 para F4c.
- Matriz de equilibrio B [HGS19-6], dispersa, con los grados de libertad de los apoyos anulados.
- **Aceptación:**
  - exactos de HGS-1: 231 / 861 / 1891 nudos y 16 290 / 225 848 / 1 086 938 barras para 20 × 10, 40 × 20 y 60 × 30;
  - malla de 3 × 3 nudos: 36 pares, 28 sin solapes;
  - ninguna barra cruza el hueco de HGS-6 ni la abertura de X24-1;
  - cada columna de B tiene los cosenos directores de su barra con signos opuestos en sus dos nudos.

### F2: LP con una carga

- [M-1] con K = 1 y el objetivo [M-2], con dos áreas por barra (D-186), resuelto con `solve_lp()`. σt y σc entran como
  números; las tensiones [M-3] del perfil normativo se calculan en F5 (decisión del usuario, D-186).
- *Member adding* [HGS19-5, HGS19-7]: se evalúa aquí (decisión del usuario) y se adopta si reduce el tiempo sin cambiar
  el volumen.
- Cargas y apoyos en tramos, repartidos en los nudos del tramo.
- **Aceptación:**
  - HGS-1: 7.0747 / 7.0454 / 7.0376 P·L/σ0 con 20 × 10 / 40 × 20 / 60 × 30, a 4 cifras; el mismo volumen con y sin
    *member adding*;
  - FG-2: 40.45·Q·d con 99 nudos **[VERIFICAR]** la malla;
  - oráculos analíticos propios en `tests/oracles/mechanics/` (barra única, ménsula de dos barras, viga con dos cargas
    simétricas);
  - equilibrio B·q = f con residuo < 10⁻⁶·‖f‖; cada barra con a > 0 trabaja a σt o σc;
  - el mismo resultado con highspy y con el respaldo de scipy (si está instalado).
- **Cerrada (D-186):** `mechanics/stm/solver.py`, `loads.py` y `layout.py`; FG-2 dio 40.45 con la malla de 11 × 9 nudos
  (el **[VERIFICAR]** queda resuelto); *member adding* adoptado (ver D-186 para los tiempos).

### F3: varias combinaciones

- LP conjunto [M-1] con dos áreas (`two_areas`, la de diseño); entrada con cargas base y Ψ; RREF de Ψ y vectores base
  [X22-3]; MOST con GS solo para comparar; `single_area` solo para validar contra lo publicado (F5 la rechaza).
- **Aceptación** (corregida en D-187):
  - RREF exacta de los dos ejemplos de X22 (Tabla 1, rango 3; ec. 12, rango 4 con B = {L1 + L2}, {L3}, {L4 + L5}, {L6});
  - con `single_area`: FG-1 sin límite de complejidad (2.121 / 2.072 / 2 d·Q/σ) y el voladizo de Chan de HG15
    (5.2450·P·L/σ con 30 × 20); FG-3 descartado (LP publicado solo como porcentaje, malla ambigua);
  - con `two_areas`, por propiedades: equilibrio en todas las combinaciones; máx_k V_k ≤ V_conjunto ≤ Σ_k V_k;
    V_conjunto ≤ V_MOST; V_two ≥ V_single (igual sin barras que cambien de signo); la combinación que manda por barra;
  - con K = 1, el mismo resultado que F2; con combinaciones proporcionales, el volumen de la mayor.
- **Cerrada (D-187):** `combinations.py`, `combine()` en `loads.py` y las formulaciones en `layout.py`.

### F4a: costo por nudo

- [HG15-1]: l̃ = l + s en el objetivo y en el ε del *member adding*; el volumen se reporta sin s; s =
  `joint_fraction` × la mayor dimensión de la caja de los nudos, 0 por omisión; con s > 0, ground structure con
  barras solapadas.
- **Aceptación** (corregida en D-188): con `single_area`, HG15 columna «con longitud de nudo»: Hemp 4.3863 con
  s = 0.006L (y 4.3541 sin s), Chan 5.2712 con s = 0.015L y Michell 2.5856 con s = 0.01L (medio dominio antisimétrico;
  sin s da 2.57704 frente a 2.5771, diferencia reportada); el arco de Hemp queda fuera (geometría sin verificar). Por
  propiedades: s = 0 da F2/F3; V no decrece con s; con s grande, menos barras y nudos activos y no más tirantes;
  `two_areas` con s > 0 en equilibrio en todas las combinaciones.
- **Cerrada (D-188):** `joint_fraction` y las métricas en `layout.py`, la bandera `overlapping` en `ground.py`; Michell
  con tolerancia relativa de 10⁻⁴ (decisión del usuario).

### F4b: optimización geométrica

- [HG15-2 a HG15-4]: extracción del layout (umbral y re-solución), fusión de colineales, límites de movimiento,
  restricciones de dominio, fusión de nudos, cruces y apoyos virtuales. Derivadas analíticas (las ec. 4–7 de HG15 se
  derivan aquí y se prueban contra diferencias finitas).
- Solver (D-189): programación lineal secuencial con HiGHS y región de confianza; trust-constr divergía, SLSQP tardaba
  ~85 s por NLP y cyipopt no se instala en Windows.
- **Aceptación** (corregida en D-189): con single_area, desde el LP sin s y sin cruces (por omisión), V ≤ V_LP y a menos
  de 0.5 % del publicado (que incluye cruces): Hemp 4.33627 (4.3318), Michell 2.57402 (2.5740), Chan 5.23665
  (5.2344). Fuera: el arco de Hemp (apoyos virtuales) y FG-2. Propiedades: equilibrio para toda k, dominio, fijos y
  `movable`, menos nudos que el LP antes de los cruces.
- **Cerrada (D-189):** `simplify.py` y `geometry.py`; `crossovers` opcional (False por omisión).

### F4c: sin cruces de bielas con MILP

- [FG20-2] y [FG20-5] ajustados a la norma (ACI 23.2.5–23.2.6; NSR C-A.2.4): binaria sobre el área de concreto y
  x_c,i + x_c,j ≤ 1 para los pares que se cruzan (modo «struts»); el modo «all» de FG20 (todas las barras) solo para
  validar. Las restricciones se agregan por iteración, porque highspy no admite filas perezosas desde Python. Big-M con
  la triangulación, arranque en caliente, posproceso de respaldo y búsqueda «auto» (`thorough`, y si no termina,
  `fast`).
- Fuera: límite de nudos, ángulo mínimo y simetría de FG20.
- **Aceptación** (corregida en D-190): el oráculo propio (bielas cruzadas, tirante que cruza una biela, sin cruces) y
  las propiedades (sin cruces de bielas, equilibrio, V_MILP ≥ V_LP, V(struts) ≤ V(all)). FG-2 «sin cruces» como
  medición manual: 40.599·Q·d con «exhaustive» (FG20: 40.61).
- **Cerrada (D-190):** `milp.py`, `solve_milp` y `crossing_pairs`.

### F5: verificaciones ACI 318-25 cap. 23 y NSR-10 Apéndice C-A

Dividida en F5a, F5b y F5c (decisión del usuario; ver el checklist). F5a cerrada (D-191): `codes/<perfil>/strut_and_tie.py`
(φ, βs, βc, fce, tirante) y `domain/strut_and_tie/` (`lp_stresses` y `tie_requirements`). F5b-1 cerrada (D-192):
`stm_checks` (bielas, nudos con placa, tirantes, anclaje, ángulo y refuerzo distribuido) con `mechanics/stm/nodal.py`.
F5b-2 cerrada (D-193): nudos interiores sin placa y cabida del modelo.

**Flujo de diseño por omisión (decisión del usuario, D-191, corregida tras medir; para el engine de F6):**

1. LP del perfil, con σt y σc de `lp_stresses` (F5a);
2. GO con `start = "lp"` (F4b, D-189), con un tope total `time_limit = 1800 s`;
3. posproceso de cruces `final_crossings = "struts"` (D-191);
4. verificaciones de F5 sobre el resultado (`tie_requirements` y, en F5b, bielas, nudos y refuerzo distribuido).

Opciones, no por omisión: el MILP sin cruces de bielas (F4c, D-190, `start = "milp"` o sin GO) y `crossovers =
"struts"` dentro del lazo de la GO. Las mediciones de HG15 están en D-191.

- En `codes/<perfil>/strut_and_tie.py`: resistencia efectiva de bielas y nudos (βs, βn y los demás factores del
  capítulo), φ, resistencia de los tirantes y su anclaje en la zona nodal extendida, con el numeral de cada función. Los
  valores se leen de los PDF de cada perfil en esta fase; nada se copia de un perfil al otro.
- En `domain/strut_and_tie/`: clasificación de nudos (CCC, CCT, CTT) por los signos de las barras que llegan; anchos de
  bielas y caras de nudos a partir de las fuerzas, del espesor y del ancho de las placas; geometría de las zonas
  nodales.
- Lo que la norma deja al criterio (p. ej., el ancho de un nudo interno sin placa, una barra que cambia de signo entre
  combinaciones) se consulta y se registra antes de implementarlo.
- **Aceptación:** oráculos con ejemplos resueltos (MNL-17 o Wight; el EC2 de X20 no aplica a los perfiles del repo); los
  dos perfiles con la prueba de conformidad; estados PASS/FAIL/INCOMPLETE/BLOCKED según CLAUDE.md.

### F6: dibujo SVG y memoria

- Vista en el modelo de dibujo neutro y salida SVG: bielas azules, tirantes rojos, grosor ∝ |fuerza| (la mayor
  combinación), gris para las barras que cambian de signo, nudos, apoyos y cargas; una figura por combinación más la
  envolvente.
- `resultado.json`, memoria en texto y PDF, glosario. Ejemplos en `examples/<perfil>/stm/`, `docs/formatos/stm.md` y
  huellas.
- **Aceptación:** huellas estables sobre el resultado, la memoria y el `_drawing.json` (nunca sobre el SVG ni el PDF);
  la memoria lee φ del resultado.

### F7: 3D y cabezales de pilotes

Partida en tres subfases (decisión del usuario, 2026-12-11), cada una con su plan, oráculo, pruebas y cierre.

- **F7a, layout 3D (D-198):**
  - dominio prismático: planta con aberturas extruida entre z0 y z1, con su dominio efectivo;
  - malla y ground structure 3D, cargas y apoyos en área, el mismo LP con 3 ecuaciones por nudo;
  - simplificación 3D (colinealidad, celdas y cruces por distancia mínima);
  - GO en 3D: derivadas genéricas y zona poliédrica inscrita en la esfera;
  - el MILP sin cruces (F4c) es solo 2D y en 3D da error.
  - **Aceptación:** el cabezal de 4 pilotes analítico (h ≤ 2a) a 10⁻⁶ sobre su ground structure mínima y por
    enumeración, V_malla ≤ V_pirámide en la malla densa, y la GO 2D sin cambio (HG15 y huellas).
- **F7b, verificaciones 3D (D-199):**
  - bielas cuadradas y nudos sin placa como cubos (hipótesis del módulo: la norma no fija la forma, 23.2.2);
  - placas de columna y pilotes como áreas, con Acs = Ai·sinθ + A_tr·cosθ (R23.2.6b);
  - βc con A2 en 3D, tirantes y anclaje, y la verificación automática de 23.5.3(b);
  - en 3D una biela solo es de borde por declaración;
  - donde la norma calla, la opción conservadora con la fuente citada, y si E5 contradice ACI 318-25 manda la norma.
  - **Aceptación:** MNL-17 E5 (cabezal de cinco pilotes) transcrito, con sus diferencias justificadas, y casos derivados;
    una prueba de que el módulo no tiene literales de norma.
- **F7c, cabezales:**
  - El STM como alternativa elegible en `domain/pile_cap/`: el usuario elige por cabezal entre secciones (CRSI, D-138) y
    STM.
  - La entrada se genera desde el cabezal: pilotes, columnas, reacciones por caso, contorno y alturas.
  - Qué verificaciones seccionales reemplaza el STM se decide en su plan. En ACI 318-25, 13.4.6.5 exime del cortante en
    una y dos direcciones al cabezal diseñado con el STM, y R13.2.6.5 pide además 23.4.4 (D-199). Falta leer NSR C.15
    (PDF escaneado).
  - Prioridad: 23.4.4 en 3D (ver el checklist).
  - Memoria, figuras (planta y corte), despiece, ejemplos y huellas.
  - Se vuelven a medir `joint_fraction` y la separación de la malla por omisión.
  - **Aceptación:** por definir en su plan.

### F8: optimización de costo

- Ciclo externo sobre las dimensiones (altura h y espesor; en cabezales, las de la planta y la altura) en
  `design/strut_and_tie/`, como los diseños existentes: costo = P_concreto·m³ + P_acero·kg [+ P_formaleta·m²], con el
  acero real del despiece (anclajes, ganchos, mínimos y desperdicio), sujeto a que pasen las verificaciones de F5.
- Precios como entrada, como en los demás diseños del repo. El LP no lleva precios.
- Prioridad: cabezales (después de F7).
- **Aceptación:** por definir al abrir la fase; como en los diseños existentes, oráculo del costo y huella del ejemplo.

## Riesgos

1. **Tamaño del LP.** Con conectividad completa, n nudos dan ~n²/2 barras (HGS-1 con 60 × 30: más de un millón).
   Mitigación: *member adding* desde F2; separación nodal mínima en la entrada.
2. **Validación con datos de figuras.** Las conectividades y algunas cotas de X20, X22, X24 y LG23 están solo en
   figuras (ver los **[VERIFICAR]** de NOTES.md). La validación numérica fuerte sale de HGS19, HG15, FG20 y de casos
   analíticos propios.
3. **σc del LP frente a la verificación normativa.** El LP usa βs = 0.75 [M-3]; F5 puede dar un βs menor (biela sin el
   refuerzo de ACI 23.5) y fallar. Se reporta en F5; no cambia el LP salvo decisión del usuario.
4. **Barras que cambian de signo** entre combinaciones: se verifican como biela y como tirante (F3 las marca `mixed`,
   con la combinación que manda en cada sentido).
5. **Modelos poco construibles:** el óptimo del LP tiende a muchas barras finas. F4a–F4c son necesarias para un modelo de
   diseño.
6. **Dependencias:** `scipy==1.18.1` entró al extra `opt` en F2 (D-186); F4b puede pedir `cyipopt`.
7. **HiGHS y las restricciones perezosas** (F4c): highspy 1.15.1 expone `cbMipDefineLazyConstraints`; por probar.
8. **Caras interiores fuera de la malla:** en contornos no rectangulares, las caras interiores (esquinas entrantes,
   escalones, aberturas) pueden no coincidir con filas o columnas de la malla ajustada por eje; se revisa con la
   optimización geométrica de F4b (pendiente registrado en F1, decisión del usuario).
9. **STM y el extra `opt`:** resuelto en F2 (D-186): el STM requiere `opt` (highspy y scipy), con `SolverUnavailable`
   y el aviso de instalación si falta; f se anula en los grados restringidos y la carga sobre un apoyo pasa entera a su
   reacción.
10. **Apoyo en tramo (F5):** la reacción se reporta por nudo; el nudo de apoyo se revisa con la reacción total del tramo
    y el ancho de placa (D-186).
11. **Tamaño del LP con muchas combinaciones (F5):** el LP conjunto crece con K (columnas q_k y filas de equilibrio
    por combinación); con las combinaciones de la NSR-10 (decenas) puede ser muy grande (X22-1 con K = 4 y malla de
    100 mm ya tarda ~100 s, D-187). Idea a evaluar en el plan de F5 (decisión del usuario, 2026-12-05): resolver con un
    subconjunto de combinaciones, verificar las demás con el diseño obtenido y agregar solo las violadas, como un
    *member adding* sobre las combinaciones.
12. **Varias combinaciones que se invierten (F6a, D-194):** con cargas que cambian de sentido entre combinaciones (la viga
    de X22-1 con su par L3), el LP conjunto superpone mecanismos y la GO deja modelos de 25 a 42 barras con decenas de FAIL
    de cabida, nudos y anclajes, y tarda de 20 a 135 s. **Se revisa antes de F5c**, porque el sismo produce inversiones
    de sentido (indicación del usuario): más longitud de nudo, MOST o un criterio de simplificación por combinación.
13. **`joint_fraction` (F6a, D-194):** 0.06 por omisión (decisión del usuario); con 0 quedan nudos interiores cercanos que
    no caben. Se vuelve a medir en F7 con los cabezales.

## Preguntas abiertas

1. ~~Respaldo de scipy~~: cerrada en F2 (D-186), `scipy==1.18.1` en el extra `opt`.
2. ~~`w_steel` con una sola área~~: cerrada en F2 (D-186), dos áreas por barra, a_t (acero) y a_c (concreto).
3. ~~Solver de F4b~~: cerrada en D-189, SLP con HiGHS.
