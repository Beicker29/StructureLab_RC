"""Layout sin cruces de bielas con MILP (fase F4c, D-190), según Fairclough y Gilbert (2020), ec. 2 y 5, ajustado a la
regla de las normas del repo: solo las bielas no pueden cruzarse fuera de un nudo; un tirante puede cruzar bielas y
otros tirantes (D-190).

Sobre el LP de F2/F3 (layout.py; dos áreas, K combinaciones y costo por nudo):

- modo "struts" (diseño): una binaria x_c,i por barra candidata, a_c,i ≤ M_i·x_c,i, y x_c,i + x_c,j ≤ 1 por cada par
  que se cruza; a_t sin binaria. Una barra mixed tiene a_c > 0, así que cuenta como biela.
- modo "all" (solo para validar contra FG20): una binaria w_i por barra, a_t,i + a_c,i ≤ M_i·w_i (o a_i en
  single_area) y w_h + w_i ≤ 1 por par que se cruza; exige w_steel = 1 (decisión del usuario).

Big-M acotado (corrección del usuario, D-190): M_i = Ŵ/l̃_i, con Ŵ el objetivo del LP sobre las barras de la
triangulación de Delaunay de los nudos que están en la ground structure (plana: sus barras no se cruzan). Esas barras
siempre están entre las candidatas, así que esa solución sin cruces es factible en el MILP y su objetivo acota el
óptimo: l̃_i·a_c,i ≤ objetivo ≤ Ŵ (con w_steel = 1 en "all", l̃_i·(a_t,i + a_c,i) ≤ Ŵ). Si ese LP no es factible, la M
de FG20 (ec. 2b), 20·máx|f|/mín(σt, σc), con aviso.

Restricciones de cruce perezosas (FG20, Algoritmo 1): HiGHS 1.15 no permite agregarlas desde Python en un callback (su
HighsCallbackInput no trae filas), así que se itera: se resuelve el MILP, se buscan los pares que se cruzan entre las
barras activas de la solución entera (crossing_pairs) y se agregan los que faltan; termina cuando no falta ninguno. Las
restricciones no se quitan: el óptimo es el del problema con todas, sobre el conjunto candidato.

Búsqueda (MilpOptions.search, decisión del usuario, D-190), es decir, qué barras son candidatas, siempre más la
triangulación: "thorough" (el conjunto activo final del member adding), "fast" (las barras con área en el LP),
"exhaustive" (toda la ground structure; solo validación) y "auto" (por omisión: "thorough" con un tope corto y, si no
termina en óptimo, "fast"). Las dos primeras son heurísticas: el resultado es óptimo sobre ese conjunto, no sobre toda
la ground structure. Arranque en caliente
(decisión del usuario, D-190): cada MILP del lazo parte de la solución de la vuelta anterior si sigue siendo factible, o
de la de la triangulación, que siempre lo es. Si el MILP no termina y quedan cruces de bielas, posproceso: nudos en esos
cruces y el LP una vez (simplify.resolve_strut_crossings); el resultado nunca sale con cruces de bielas sin nudo. El
resultado es el LP con las binarias fijadas (a_c = 0, o a = 0, en las barras sin binaria), que da un vértice con sus
duales.
"""

import math
import time
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from typing import Any

from structurelab_rc.mechanics.stm import solver
from structurelab_rc.mechanics.stm.ground import GroundStructure, SparseMatrix
from structurelab_rc.mechanics.stm.layout import (
    SINGLE_AREA,
    TWO_AREAS,
    LayoutOptions,
    LayoutResult,
    _displacements,
    _failed,
    _lp_matrix,
    _result,
    _scaled,
    _solve,
    optimize_layout,
)
from structurelab_rc.mechanics.stm.simplify import Truss, crossing_pairs, resolve_strut_crossings, struts_of

STRUTS, ALL = "struts", "all"
AUTO, FAST, THOROUGH, EXHAUSTIVE = "auto", "fast", "thorough", "exhaustive"
CROSSING = 1e-9  # parámetro mínimo de un cruce propio
PRESENT = 1e-9  # área relativa al máximo por encima de la cual una barra está en la solución entera
FG20_FACTOR = 20.0  # M = 20·máx|f|/mín(σ) (FG20, ec. 2b)
CHOSEN = 0.5  # una binaria vale 1 si supera este valor


@dataclass(frozen=True)
class MilpOptions:
    """mode: "struts" (el de diseño: solo las bielas no se cruzan) o "all" (ningún cruce; solo para validar contra FG20).

    search, las barras candidatas del MILP (siempre más la triangulación, D-190):
    - "auto" (por omisión): "thorough" con el tope auto_limit; si termina en óptimo se usa y si no, "fast" con el tiempo
      que queda. Equilibra volumen y tiempo; MilpResult.search dice cuál quedó.
    - "fast": solo las barras con área en el LP. El MILP más chico y el más rápido; puede perder volumen (0.77 % en X22-1
      de 400 mm) porque no deja usar barras que el LP no usó.
    - "thorough": el conjunto activo final del member adding del LP. Más barras, volumen igual al de toda la ground
      structure en los casos medidos; en problemas grandes puede llegar al tope de tiempo (X22-1 de 200 mm: 600 s), y
      entonces el posproceso inserta nudos en los cruces de bielas que queden.
    - "exhaustive": toda la ground structure. El óptimo exacto del MILP, pero el más lento (FG-2: 660 s); solo para
      validar.

    gap: brecha relativa del MIP (10⁻⁴, la de FG20); time_limit: tope total en segundos; max_iterations: tope del lazo
    de cruces; auto_limit: tope del intento "thorough" de "auto", en segundos; postprocess: el posproceso de cruces si
    el MILP no termina (la GO lo apaga y aplica el suyo al final, sobre la misma ground structure; D-191)."""

    mode: str = STRUTS
    search: str = AUTO
    gap: float = 1e-4
    time_limit: float = 600.0
    max_iterations: int = 50
    auto_limit: float = 60.0
    postprocess: bool = True


@dataclass(frozen=True)
class MilpResult:
    """El layout sin cruces de bielas (el LP con las binarias fijadas) y la ground structure a la que se refiere, con
    sus restricciones y cargas (la dada, o la del posproceso de cruces si el MILP no terminó, D-190); el LP de
    referencia; las barras candidatas, las de la triangulación, la M de cada candidata (en unidades de área), si se usó la
    M de FG20; los pares de cruce agregados, las iteraciones del lazo, la brecha del último MILP; los nudos insertados
    por el posproceso y los cruces de bielas que quedaron sin nudo tras su LP; el conjunto candidato usado (active,
    fast, thorough o exhaustive; con "auto", el que quedó); y los avisos."""

    status: str
    layout: LayoutResult
    ground: GroundStructure
    restraints: dict[int, tuple[bool, ...]]
    loads: tuple[tuple[float, ...], ...]
    lp: LayoutResult
    candidates: tuple[int, ...]
    triangulation: tuple[int, ...]
    big_m: dict[int, float]
    fallback_m: bool
    crossings: tuple[tuple[int, int], ...]
    iterations: int
    gap: float
    inserted: int = 0
    remaining: int = 0
    search: str = ""
    warnings: tuple[str, ...] = ()


def _triangulation(gs: GroundStructure) -> tuple[int, ...]:
    """Las barras de la ground structure que son aristas de la triangulación de Delaunay de sus nudos (plana: no se
    cruzan); las aristas que no están en la ground structure (fuera de un dominio no convexo) se omiten."""
    import numpy as np
    from scipy.spatial import Delaunay  # type: ignore[import-untyped]

    points = np.asarray(gs.nodes, dtype=np.float64)[:, :2]
    if len(points) < 3:  # noqa: PLR2004 (un triángulo)
        return ()
    index = {(min(a, b), max(a, b)): i for i, (a, b) in enumerate(gs.bars)}
    edges = {(min(int(s[i]), int(s[j])), max(int(s[i]), int(s[j]))) for s in Delaunay(points).simplices
             for i, j in ((0, 1), (1, 2), (0, 2))}
    return tuple(sorted(index[edge] for edge in edges if edge in index))


def _big_m(gs: GroundStructure, restraints: Mapping[int, tuple[bool, ...]], loads: Sequence[Sequence[float]],
           options: LayoutOptions, triangulation: tuple[int, ...]) -> LayoutResult | None:
    """El LP sobre la triangulación (su objetivo es Ŵ; también es la solución de arranque del MILP), o None si no es
    factible."""
    if triangulation:
        sub = GroundStructure(gs.dim, gs.nodes, tuple(gs.bars[i] for i in triangulation), tuple(gs.lengths[i] for i in triangulation),
                              overlapping=gs.overlapping)
        result = optimize_layout(sub, restraints, loads, replace(options, initial_length=None))
        if result.status == solver.OPTIMAL:
            return result
    return None


def _validate(options: LayoutOptions, milp_options: MilpOptions) -> None:
    if milp_options.mode not in {STRUTS, ALL}:
        raise ValueError(f"mode desconocido: {milp_options.mode} (struts o all)")
    if milp_options.search not in {AUTO, FAST, THOROUGH, EXHAUSTIVE}:
        raise ValueError(f"search desconocido: {milp_options.search} (auto, fast, thorough o exhaustive)")
    if milp_options.mode == ALL and options.w_steel != 1.0:
        raise ValueError("El modo all (solo validación, FG20) exige w_steel = 1: la M acota a_t + a_c (D-190)")


@dataclass
class _Model:
    """El MILP sobre las barras candidatas (escalado como el LP): matriz base, costos, cotas y las filas de cruce."""

    problem: Any
    active: Any
    scaled: Any
    options: LayoutOptions
    mode: str
    base: SparseMatrix
    lower: list[float]
    upper: list[float]
    cost: list[float]
    big_m: Any  # escalada, por barra candidata
    pairs: list[tuple[int, int]]  # índices locales (en active) de los pares con restricción

    @property
    def s(self) -> int:
        return int(self.active.size)

    @property
    def areas(self) -> int:
        return self.options.blocks * self.s

    def binary(self, local: int) -> int:
        """La columna de la binaria de la barra local."""
        return self.base.shape[1] - self.s + local

    def matrix(self) -> tuple[SparseMatrix, list[float], list[float]]:
        rows, cols, values = list(self.base.rows), list(self.base.cols), list(self.base.values)
        row = self.base.shape[0]
        for i, j in self.pairs:
            rows += [row, row]
            cols += [self.binary(i), self.binary(j)]
            values += [1.0, 1.0]
            row += 1
        extra = len(self.pairs)
        return (SparseMatrix(tuple(rows), tuple(cols), tuple(values), (row, self.base.shape[1])),
                self.lower + [-math.inf] * extra, self.upper + [1.0] * extra)


def _model(problem: Any, active: Any, scaled: Any, options: LayoutOptions, mode: str, big_m: Any) -> _Model:  # noqa: PLR0913, PLR0917
    """La matriz del LP (layout._lp_matrix) más una columna binaria por barra y las filas a − M·x ≤ 0."""
    import numpy as np

    s, k, blocks = active.size, scaled.shape[0], options.blocks
    lp = _lp_matrix(problem, active, k, options)
    n_rows, n_cols = lp.shape
    rows, cols, values = list(lp.rows), list(lp.cols), list(lp.values)
    binaries = n_cols + np.arange(s)
    blocks_bounded = [blocks - 1] if mode == STRUTS else list(range(blocks))  # a_c, o todas las áreas
    for local in range(s):
        row = n_rows + local
        for block in blocks_bounded:
            rows.append(row)
            cols.append(block * s + local)
            values.append(1.0)
        rows.append(row)
        cols.append(int(binaries[local]))
        values.append(-float(big_m[local]))
    shape = (n_rows + s, n_cols + s)
    rhs = scaled[:, problem.free_dofs].ravel()
    inequalities = 2 * k * s
    lower = list(rhs) + [-math.inf] * inequalities + [-math.inf] * s
    upper = list(rhs) + [0.0] * inequalities + [0.0] * s
    costs = problem.costs[active]
    areas = [options.w_steel * costs, costs] if options.formulation == TWO_AREAS else [costs]
    cost = np.concatenate([*areas, np.zeros(k * s), np.zeros(s)]).tolist()
    return _Model(problem, active, scaled, options, mode, SparseMatrix(tuple(rows), tuple(cols), tuple(values), shape),
                  lower, upper, cost, big_m, [])


def _present(model: _Model, x: Any) -> list[int]:
    """Las barras (índices de la ground structure) que la solución entera usa como bielas (struts) o que usa (all)."""
    import numpy as np

    areas = np.asarray(x[: model.areas]).reshape(model.options.blocks, model.s)
    used = areas[-1] if model.mode == STRUTS and model.options.formulation == TWO_AREAS else areas.sum(axis=0)
    if model.mode == STRUTS and model.options.formulation == SINGLE_AREA:
        used = areas[0]  # single_area: el área única también es la de compresión
    cut = PRESENT * float(used.max()) if used.size and used.max() > 0 else math.inf
    return [int(model.active[i]) for i in np.flatnonzero(used > cut)]


def _solve_milp(model: _Model, options: LayoutOptions, milp_options: MilpOptions, deadline: float,
                start: Any | None) -> solver.MilpSolution:
    import numpy as np

    matrix, lower, upper = model.matrix()
    s, k = model.s, model.scaled.shape[0]
    col_lower = np.concatenate([np.zeros(model.areas), np.full(k * s, -math.inf), np.zeros(s)]).tolist()
    col_upper = np.concatenate([np.full(model.areas + k * s, math.inf), np.ones(s)]).tolist()
    integrality = [0] * (model.areas + k * s) + [1] * s
    return solver.solve_milp(model.cost, matrix, (lower, upper), (col_lower, col_upper), integrality, backend=options.backend,
                             gap=milp_options.gap, time_limit=max(deadline - time.monotonic(), 1e-3), start=start)


def _feasible(model: _Model, x: Any) -> bool:
    """Si x cumple las filas actuales del modelo (con las de cruce agregadas), a 10⁻⁷."""
    import numpy as np
    from scipy.sparse import coo_matrix  # type: ignore[import-untyped]

    matrix, lower, upper = model.matrix()
    values = coo_matrix((matrix.values, (matrix.rows, matrix.cols)), shape=matrix.shape) @ np.asarray(x, dtype=np.float64)
    return bool(np.all(values >= np.asarray(lower) - 1e-7) and np.all(values <= np.asarray(upper) + 1e-7))


def _triangulated_start(model: _Model, triangulated: LayoutResult, triangulation: tuple[int, ...], problem: Any) -> Any:
    """La solución del LP de la triangulación como vector del MILP (escalada): factible con cualquier conjunto de filas de
    cruce, porque sus barras no se cruzan y las demás quedan con binaria 0. Es el arranque en caliente cuando la
    solución de la vuelta anterior ya no es factible."""
    import numpy as np

    areas = ([triangulated.areas] if triangulated.areas is not None
             else [triangulated.steel_areas, triangulated.concrete_areas])
    size = int(problem.lengths.size)  # barras de la ground structure completa; el LP de la triangulación usa su numeración
    full_a = np.zeros((len(areas), size))
    full_a[:, list(triangulation)] = np.asarray(areas, dtype=np.float64)
    full_q = np.zeros((len(triangulated.forces), size))
    full_q[:, list(triangulation)] = np.asarray(triangulated.forces, dtype=np.float64)
    a = full_a[:, model.active] / problem.force_scale
    q = full_q[:, model.active] / problem.force_scale
    bounded = a[-1] if model.mode == STRUTS else a.sum(axis=0)
    return np.concatenate([a.ravel(), q.ravel(), (bounded > 0).astype(np.float64)])


def optimize_layout_milp(gs: GroundStructure, restraints: Mapping[int, tuple[bool, ...]], loads: Sequence[Sequence[float]],
                         options: LayoutOptions, milp_options: MilpOptions) -> MilpResult:
    """El layout sin cruces de bielas (mode = "struts") o sin ningún cruce (mode = "all", validación). Con candidates =
    search = "auto" (por omisión): primero "thorough" con el tope corto auto_limit; si termina en óptimo se usa y si
    no, "fast" con el tiempo que queda (decisión del usuario, D-190); MilpResult.search dice cuál. Si el MILP no termina y
    quedan cruces de bielas, se insertan nudos y se resuelve el LP una vez: el resultado nunca sale con cruces de bielas
    sin nudo. ValueError con opciones inválidas; SolverUnavailable si falta el extra opt."""
    if gs.dim != 2:  # noqa: PLR2004
        raise ValueError("El MILP sin cruces de bielas es solo 2D: en 3D dos barras casi nunca se cortan (D-198)")
    _validate(options, milp_options)
    solver.require(options.backend)
    deadline = time.monotonic() + milp_options.time_limit
    lp = optimize_layout(gs, restraints, loads, options)
    triangulation = _triangulation(gs)
    if lp.status != solver.OPTIMAL:
        return MilpResult(lp.status, lp, gs, dict(restraints), tuple(tuple(f) for f in loads), lp, (), triangulation, {}, False,
                          (), 0, math.nan, search=milp_options.search)
    triangulated = _big_m(gs, restraints, loads, options, triangulation)
    shared = (lp, triangulation, triangulated)
    if milp_options.search == AUTO:
        first = _attempt(gs, restraints, loads, options, replace(milp_options, search=THOROUGH),
                         min(time.monotonic() + milp_options.auto_limit, deadline), shared)
        if first.status == solver.OPTIMAL:
            result = first
        else:
            result = _attempt(gs, restraints, loads, options, replace(milp_options, search=FAST), deadline, shared)
            result = replace(result, warnings=(f"search = auto: thorough no terminó en {milp_options.auto_limit:g} s; se usa "
                                               "fast", *result.warnings))
    else:
        result = _attempt(gs, restraints, loads, options, milp_options, deadline, shared)
    if not milp_options.postprocess:
        return replace(result, restraints=dict(restraints), loads=tuple(tuple(f) for f in loads))
    return _without_strut_crossings(gs, restraints, loads, options, result)


def _attempt(gs: GroundStructure, restraints: Mapping[int, tuple[bool, ...]], loads: Sequence[Sequence[float]],  # noqa: PLR0913, PLR0917
             options: LayoutOptions, milp_options: MilpOptions, deadline: float,
             shared: tuple[LayoutResult, tuple[int, ...], LayoutResult | None]) -> MilpResult:
    """El MILP con una búsqueda explícita (fast, thorough o exhaustive), hasta deadline, sin posproceso."""
    import numpy as np

    lp, triangulation, triangulated = shared
    pool = {THOROUGH: lp.candidates, FAST: _support(lp), EXHAUSTIVE: range(len(gs.bars))}[milp_options.search]
    candidates = tuple(sorted(set(pool) | set(triangulation)))
    warnings: list[str] = []
    problem, forces, scaled = _scaled(gs, restraints, loads, options)
    active = np.asarray(candidates, dtype=np.int64)
    costs = problem.costs[active] * problem.length_scale  # l̃ en las unidades de la entrada
    if triangulated is None:
        warnings.append("El LP de la triangulación no es factible: se usa la M de FG20 (ec. 2b), 20·máx|f|/mín(σ)")
        big = np.full(active.size, FG20_FACTOR * float(np.abs(forces).max()) / min(options.sigma_t, options.sigma_c))
    else:
        big = triangulated.objective / costs
    big_m = {int(bar): float(value) for bar, value in zip(candidates, big, strict=True)}
    model = _model(problem, active, scaled, options, milp_options.mode, big / problem.force_scale)
    warm = None if triangulated is None else _triangulated_start(model, triangulated, triangulation, problem)
    result = _iterate(gs, (problem, forces, scaled, model, warm), (options, milp_options, deadline),
                      (lp, candidates, triangulation, big_m, triangulated is None, warnings))
    return replace(result, search=milp_options.search)


def _support(lp: LayoutResult) -> list[int]:
    """Las barras con área en el LP."""
    areas = lp.areas if lp.areas is not None else [a + b for a, b in zip(lp.steel_areas or (), lp.concrete_areas or (), strict=True)]
    largest = max(areas) if areas else 0.0
    return [i for i, area in enumerate(areas) if area > PRESENT * largest]


def _iterate(gs: GroundStructure, built: tuple[Any, Any, Any, _Model, Any], settings: tuple[LayoutOptions, MilpOptions, float],
             context: tuple[LayoutResult, tuple[int, ...], tuple[int, ...], dict[int, float], bool, list[str]]) -> MilpResult:
    """El lazo de restricciones de cruce perezosas (arranque en caliente con la solución de la vuelta anterior si sigue
    siendo factible, o con la de la triangulación) y el LP final con las binarias fijadas."""
    problem, forces, scaled, model, warm = built
    options, milp_options, deadline = settings
    lp, candidates, triangulation, big_m, fallback, warnings = context
    local = {bar: i for i, bar in enumerate(candidates)}
    added: set[tuple[int, int]] = set()
    iterations, status, solution, previous = 0, solver.OPTIMAL, None, None
    while iterations < milp_options.max_iterations:
        iterations += 1
        start = previous if previous is not None and _feasible(model, previous) else warm
        solution = _solve_milp(model, options, milp_options, deadline, start)
        if not solution.x:
            status = solution.status
            break
        previous = solution.x
        pairs = [pair for pair in crossing_pairs(gs.nodes, gs.bars, _present(model, solution.x), CROSSING, gs.overlapping)
                 if pair not in added]
        if solution.status == solver.TIME_LIMIT:
            warnings.append("El MILP llegó al tope de tiempo: se devuelve la mejor solución entera encontrada")
            status = solver.TIME_LIMIT
            break
        if not pairs:
            break
        added.update(pairs)
        model.pairs += [(local[i], local[j]) for i, j in pairs]
    else:
        warnings.append(f"El lazo de cruces no terminó en {milp_options.max_iterations} iteraciones: pueden quedar cruces")
    common: tuple[Any, ...] = (gs, {}, (), lp, candidates, triangulation, big_m, fallback, tuple(sorted(added)), iterations)
    if solution is None or not solution.x:
        warnings.append("El MILP no dio una solución entera (tope de tiempo o infactible): se parte del LP")
        return _assemble(lp, common, math.nan, warnings)
    layout = _fixed(gs, (problem, forces, scaled, model), solution, options, (iterations, tuple(warnings)))
    return _assemble(layout, common, solution.gap, warnings, status)


def _assemble(layout: LayoutResult, common: tuple[Any, ...], gap: float, warnings: list[str], status: str | None = None) -> MilpResult:
    gs, _, _, lp, candidates, triangulation, big_m, fallback, crossings, iterations = common
    final = status if status is not None and layout.status == solver.OPTIMAL else layout.status
    return MilpResult(final, layout, gs, {}, (), lp, candidates, triangulation, big_m, fallback, crossings, iterations, gap,
                      warnings=tuple(warnings))


def _without_strut_crossings(gs: GroundStructure, restraints: Mapping[int, tuple[bool, ...]], loads: Sequence[Sequence[float]],
                             options: LayoutOptions, result: MilpResult) -> MilpResult:
    """Posproceso (decisión del usuario, D-190): si el layout tiene cruces de bielas sin nudo (el MILP no terminó o no dio
    solución), se insertan los nudos y se resuelve el LP una vez sobre las barras partidas."""
    restraint_map = dict(restraints)
    plain = replace(result, restraints=restraint_map, loads=tuple(tuple(f) for f in loads))
    layout = result.layout
    if layout.status != solver.OPTIMAL or not crossing_pairs(gs.nodes, gs.bars, struts_of(layout), CROSSING, gs.overlapping):
        return plain
    truss = Truss.from_ground(gs, restraints, loads, {}).subset([member.bar for member in layout.members])
    sub = truss.ground()
    sub_layout = optimize_layout(sub, truss.restraint_map(), truss.loads, replace(options, initial_length=None, joint_fraction=0.0))
    crossed, final, inserted, remaining = resolve_strut_crossings(truss, sub_layout, options, CROSSING)
    warnings = [*result.warnings, f"Posproceso de cruces: {inserted} nudos insertados en cruces de bielas"]
    if remaining:
        warnings.append(f"Tras el LP del posproceso quedan {remaining} cruces de bielas sin nudo")
    return replace(plain, layout=final, ground=crossed.ground(), restraints=crossed.restraint_map(), loads=crossed.loads,
                   inserted=inserted, remaining=remaining, warnings=tuple(warnings))


def _fixed(gs: GroundStructure, built: tuple[Any, Any, Any, _Model], solution: solver.MilpSolution, options: LayoutOptions,
           progress: tuple[int, tuple[str, ...]]) -> LayoutResult:
    """El LP con las binarias fijadas (layout._solve con cotas de área): a_c = 0 (struts) o todas las áreas = 0 (all) en
    las barras con binaria 0; un vértice con sus duales, en el formato de LayoutResult."""
    import numpy as np

    problem, forces, scaled, model = built
    s, blocks = model.s, options.blocks
    chosen = np.asarray(solution.x[model.binary(0): model.binary(0) + s]) > CHOSEN
    upper = np.full((blocks, s), math.inf)
    bounded = [blocks - 1] if model.mode == STRUTS else list(range(blocks))
    for block in bounded:
        upper[block, ~chosen] = 0.0
    final = _solve(problem, model.active, scaled, options, crossover=True, area_upper=upper)
    if final.status != solver.OPTIMAL:
        return _failed(gs, final.status, progress[0], options, problem.joint_length)
    displacements = _displacements(problem, final, forces.shape[0])
    return _result(gs, problem, (model.active, final, displacements, forces), options, progress)
