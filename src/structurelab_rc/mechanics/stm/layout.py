"""LP de volumen mínimo del modelo de bielas y tirantes con member adding, varias combinaciones y costo por nudo
(fases F2, F3 y F4a; D-186, D-187 y D-188).

Formulación de diseño, two_areas (D-186): dos áreas por barra, sobre las barras activas de la ground structure y las K
combinaciones de carga (un solo LP conjunto, D-187):

    min Σ l̃_i·(w_steel·a_t,i + a_c,i)
    B_libre·q_k = f_k,libre                  (equilibrio en los grados libres; f se anula en los restringidos)
    q_i,k − σt·a_t,i ≤ 0,  −q_i,k − σc·a_c,i ≤ 0,  a_t, a_c ≥ 0, q libre

con l̃ = l + s, s la longitud de nudo (costo por nudo de Parkes; He y Gilbert 2015; He, Gilbert y Song 2019, parte 3;
D-188): s = joint_fraction × la mayor dimensión de la caja de los nudos, 0 por omisión (F2 y F3). s penaliza las barras
cortas y simplifica el modelo; exige la ground structure con barras solapadas (con s > 0 la barra larga ya no equivale
a las cortas alineadas). El volumen reportado es Σ l·(a_t + a_c), sin s; el objetivo, el del LP. Con s = 0, una carga y
w_steel = 1 es el LP de un área de Xia et al. (2024), ec. 1, y el de He, Gilbert y Song (2019), ec. 1–2. a_t es el
área de acero del tirante y a_c la de concreto de la biela. σt y σc llegan como números: las tensiones del perfil
normativo se calculan en F5.

Formulación single_area (D-187), solo para validar contra lo publicado (FG-1, Chan, HGS19): un área por barra,
q_i,k − σt·a_i ≤ 0 y −q_i,k − σc·a_i ≤ 0, con objetivo Σ l̃·a (He, Gilbert y Song 2019, ec. 2–4; Xia et al. 2024,
ec. 1). Con varias combinaciones difiere de two_areas: una barra que cambia de signo paga allí acero y concreto, y aquí
una sola área. F5 rechaza los resultados de single_area; w_steel no aplica (error si no es 1).

Combinación que manda: por barra, la de la mayor tracción y la de la mayor compresión; una barra que trabaja a las dos
es mixed y se destaca en LayoutResult.mixed.

Reacciones: R_k = B_completa·q_k − f_k en los grados restringidos, la fuerza del apoyo sobre el elemento (equilibrio del
nudo B·q = f + R), por nudo.

Member adding (He, Gilbert y Song 2019, sección 3.3 y ec. 7): se parte de las barras de largo ≤ initial_length; los
duales de las filas de equilibrio son los desplazamientos virtuales u_k (∂volumen/∂f). Una barra potencial i viola el
criterio de dos áreas si

    ε_t = σt·Σ_k (B_iᵀu_k)⁺ / (w_steel·l̃_i) > 1 + 10⁻⁴   o   ε_c = σc·Σ_k (B_iᵀu_k)⁻ / l̃_i > 1 + 10⁻⁴

(con una carga y w_steel = 1, el ε de HGS19); con single_area, ε = Σ_k máx(σt·B_iᵀu_k, −σc·B_iᵀu_k) / l̃_i (HGS19,
ec. 4). Se agregan las Δm más violadas, ec. 7 con α = β = 0.05 y m_P = las barras
potenciales fuera del conjunto; se para sin violaciones o tras max_iterations, con aviso. Las iteraciones usan el
punto interior sin crossover (más rápido; su óptimo puede no ser un vértice): sus duales, centrales, certifican el
óptimo cuando ninguna barra viola el criterio (los de un vértice, extremos, marcan violaciones espurias). Se cierra con
el LP del mismo conjunto activo con crossover, para que la solución sea un vértice, y se comprueba que su objetivo sea
el del punto interior (tolerancia relativa 10⁻⁶; si no, aviso) (D-186). Es el objetivo y no el volumen: con s > 0 o
w_steel ≠ 1, dos óptimos del LP pueden tener distinto volumen real (D-188); con s = 0 y w_steel = 1 son lo mismo.
"""

import math
import time
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from typing import Any

from structurelab_rc.mechanics.stm import solver
from structurelab_rc.mechanics.stm.domain import TOLERANCE_FACTOR
from structurelab_rc.mechanics.stm.ground import GroundStructure, SparseMatrix

VIOLATION = 1e-4  # ε > 1 + VIOLATION: la barra viola el criterio (HGS19)
VERTEX_TOLERANCE = 1e-6  # relativa: el volumen del vértice final frente al del punto interior (D-186)
ALPHA = BETA = 0.05  # ec. 7 de HGS19

STRUT, TIE, MIXED = "strut", "tie", "mixed"
TWO_AREAS, SINGLE_AREA = "two_areas", "single_area"


_LEVEL = 1e-6  # tolerancia de las cotas y de la alineación del armado construible (D-210)


@dataclass(frozen=True)
class StrutCut:
    """Las bielas que el modelo no puede usar (D-225): las que llegan a point (las coordenadas de un nudo) a menos de angle (rad) de la
    recta de direction (vector unitario)."""

    point: tuple[float, ...]
    direction: tuple[float, ...]
    angle: float


@dataclass(frozen=True)
class LayoutOptions:
    """σt y σc (tensiones límite de tirante y biela, números en F2), peso del acero en el objetivo, largo del conjunto
    inicial del member adding (None: todas las barras, sin member adding), umbral de área de los miembros (fracción del
    máximo, HGS19), backend del LP, tope de iteraciones, formulación (two_areas, la de diseño, o single_area, solo para
    validar, D-187) y joint_fraction, la longitud de nudo s como fracción de la mayor dimensión de la caja de los nudos
    (0: sin costo por nudo, D-188); time_limit: tope en segundos para todos los LP del member adding (lo pasa la GO con lo
    que queda de su plazo, D-191; con tope, el estado puede ser time_limit). Del cabezal (D-201): vertical_steel_zones
    (rectángulos en planta: centro x, y y semilados), si se da, deja llevar acero a una barra casi vertical (a menos de
    vertical_angle de z, en rad) solo si sus dos extremos caen en planta dentro de una misma zona (las demás, a_t = 0);
    vertical_steel_floors (D-210; en el orden de las zonas), la cota por debajo de la cual la vertical de esa zona no lleva
    acero (el tramo de desarrollo de la barra), y vertical_steel_ceilings (D-225), la cota por encima de la cual no lo lleva;
    horizontal_steel_levels (D-210), las cotas de las capas de acero horizontal,
    cada una con si solo admite barras alineadas con preferred_axes: fuera de ellas, a_t = 0 (None: en cualquier cota); steel_lines
    (D-224), los segmentos en planta por donde va el acero de las demás capas (None: por cualquier parte)
    y, con mesh_steel, también a no más de vertical_angle de preferred_axes;
    preferred_axes y preference: el costo del acero de las barras no alineadas con esos ejes (a menos de vertical_angle)
    se multiplica por (1 + preference), un desempate entre soluciones de igual volumen, no una restricción; strut_cuts, las
    bielas excluidas (a_c = 0, D-225; solo con two_areas)."""

    sigma_t: float
    sigma_c: float
    w_steel: float = 1.0
    initial_length: float | None = None
    threshold: float = 1e-3
    backend: str = "highspy"
    max_iterations: int = 100
    formulation: str = TWO_AREAS
    joint_fraction: float = 0.0
    time_limit: float = math.inf
    vertical_steel_zones: tuple[tuple[float, float, float, float], ...] | None = None
    vertical_steel_floors: tuple[float, ...] = ()
    vertical_steel_ceilings: tuple[float, ...] = ()
    horizontal_steel_levels: tuple[tuple[float, bool], ...] | None = None
    steel_lines: tuple[tuple[tuple[float, float], tuple[float, float]], ...] | None = None
    mesh_steel: bool = False
    vertical_angle: float = 0.0
    preferred_axes: tuple[tuple[float, ...], ...] = ()
    preference: float = 0.0
    strut_cuts: tuple[StrutCut, ...] = ()

    @property
    def blocks(self) -> int:
        """Columnas de área por barra: 2 (a_t y a_c) o 1 (a)."""
        return 2 if self.formulation == TWO_AREAS else 1


@dataclass(frozen=True)
class Member:
    """Una barra de la solución: su índice en la ground structure, sus nudos, el área de acero (a_t) y la de concreto
    (a_c) en two_areas o el área única en single_area (las otras en None), su fuerza por combinación (tracción
    positiva), su tipo (strut, tie o mixed) y la combinación que manda en tracción y en compresión (None si no trabaja
    así)."""

    bar: int
    nodes: tuple[int, int]
    steel_area: float | None
    concrete_area: float | None
    area: float | None
    forces: tuple[float, ...]
    kind: str
    tension_combination: int | None
    compression_combination: int | None


@dataclass(frozen=True)
class LayoutResult:
    """Resultado del LP. Por barra de la ground structure (cero fuera del conjunto activo): steel_areas y concrete_areas
    (two_areas) o areas (single_area; las otras en None, sin duplicar, D-187) y forces (una tupla por combinación).
    displacements: los desplazamientos virtuales u_k (dim·n, cero en los grados restringidos). reactions: por
    combinación, nudo restringido → reacción por eje. volume = Σ l·(a_t + a_c) o Σ l·a; steel_volume = Σ l·a_t (sin
    w_steel; None en single_area), sin la longitud de nudo; objective, el del LP (con l + s y w_steel). mixed: las barras
    que trabajan a tracción y a compresión. Métricas de construibilidad (D-188): joint_length (s, en las unidades de la
    entrada), active_bars (los miembros), active_nodes (los nudos que tocan algún miembro) y ties (los miembros que
    trabajan a tracción: tie o mixed). candidates: las barras del último LP (el conjunto activo final del member
    adding; todas sin él), el conjunto candidato del MILP de F4c (D-190)."""

    status: str
    formulation: str
    nodes: tuple[tuple[float, ...], ...]
    members: tuple[Member, ...]
    volume: float
    steel_volume: float | None
    objective: float
    steel_areas: tuple[float, ...] | None
    concrete_areas: tuple[float, ...] | None
    areas: tuple[float, ...] | None
    forces: tuple[tuple[float, ...], ...]
    displacements: tuple[tuple[float, ...], ...]
    reactions: tuple[dict[int, tuple[float, ...]], ...]
    iterations: int
    mixed: tuple[int, ...] = ()
    warnings: tuple[str, ...] = ()
    joint_length: float = 0.0
    active_bars: int = 0
    active_nodes: int = 0
    ties: int = 0
    candidates: tuple[int, ...] = ()


@dataclass(frozen=True)
class _Problem:
    """La ground structure en arreglos de numpy: nudos de cada barra, longitudes reales y costos l + s (los dos divididos
    por length_scale; D-188), cosenos directores y los grados libres. El LP se resuelve adimensional, con las fuerzas
    divididas por force_scale (máx|f|) y las longitudes por length_scale (la barra más larga): el criterio ε no cambia
    (B_iᵀu/l̃ es invariante) y, con fuerzas en N y longitudes en mm, el punto interior converge en la mitad del tiempo
    (D-187)."""

    start: Any
    end: Any
    lengths: Any
    costs: Any  # l + s: el objetivo y el criterio ε (D-188)
    cosines: Any
    free: Any  # índice de fila de cada grado libre, −1 en los restringidos
    free_dofs: Any
    force_scale: float = 1.0
    length_scale: float = 1.0
    joint_length: float = 0.0  # s, en las unidades de la entrada
    no_steel: Any = None  # barras sin acero posible (vertical_steel_zones, D-201); None: todas pueden llevarlo
    no_concrete: Any = None  # barras que no pueden ser bielas (strut_cuts, D-225); None: todas pueden
    steel_factor: Any = None  # factor del costo del acero por barra (preferred_axes, D-201); None: 1


def _problem(gs: GroundStructure, restraints: Mapping[int, tuple[bool, ...]]) -> _Problem:
    import numpy as np

    dim = gs.dim
    points = np.asarray(gs.nodes, dtype=np.float64).reshape(len(gs.nodes), dim)
    bars = np.asarray(gs.bars, dtype=np.int64).reshape(len(gs.bars), 2)
    lengths = np.asarray(gs.lengths, dtype=np.float64)
    cosines = (points[bars[:, 1]] - points[bars[:, 0]]) / lengths[:, None]
    fixed = np.zeros(dim * len(gs.nodes), dtype=bool)
    for node, axes in restraints.items():
        for axis, flag in enumerate(axes):
            fixed[dim * node + axis] = flag
    free_dofs = np.flatnonzero(~fixed)
    free = np.full(fixed.size, -1, dtype=np.int64)
    free[free_dofs] = np.arange(free_dofs.size)
    return _Problem(bars[:, 0], bars[:, 1], lengths, lengths, cosines, free, free_dofs)


def _lp_matrix(problem: _Problem, active: Any, combinations: int, options: LayoutOptions) -> SparseMatrix:
    """La matriz del LP sobre las barras activas. Columnas: a_t y a_c (s cada una; en single_area, solo a) y q_k (s por
    combinación). Filas: el equilibrio de los grados libres por combinación y luego las dos desigualdades de tensión por
    barra y combinación (la de compresión usa a_c, o a en single_area)."""
    import numpy as np

    s = active.size
    dim = problem.cosines.shape[1]
    nf = problem.free_dofs.size
    cos = problem.cosines[active]
    dofs = np.concatenate([dim * problem.start[active][:, None] + np.arange(dim), dim * problem.end[active][:, None] + np.arange(dim)])
    values = np.concatenate([-cos, cos])
    bar = np.tile(np.repeat(np.arange(s), dim).reshape(s, dim), (2, 1))
    keep = (problem.free[dofs] >= 0) & (values != 0.0)
    eq_rows, eq_cols, eq_values = problem.free[dofs][keep], bar[keep], values[keep]
    blocks = options.blocks
    index = np.arange(s)
    compression = (blocks - 1) * s + index  # a_c, o la misma a en single_area
    rows, cols, vals = [], [], []
    for k in range(combinations):
        rows.append(k * nf + eq_rows)
        cols.append(blocks * s + k * s + eq_cols)
        vals.append(eq_values)
        base = combinations * nf + 2 * k * s
        q = blocks * s + k * s + index
        rows += [base + 2 * index, base + 2 * index, base + 2 * index + 1, base + 2 * index + 1]
        cols += [q, index, q, compression]
        vals += [np.ones(s), np.full(s, -options.sigma_t), -np.ones(s), np.full(s, -options.sigma_c)]
    shape = (combinations * nf + 2 * combinations * s, blocks * s + combinations * s)
    return SparseMatrix(tuple(np.concatenate(rows).tolist()), tuple(np.concatenate(cols).tolist()),
                        tuple(np.concatenate(vals).tolist()), shape)


def _solve(problem: _Problem, active: Any, loads: Any, options: LayoutOptions, crossover: bool,  # noqa: PLR0913, PLR0917
           area_upper: Any = None, time_limit: float = math.inf) -> solver.LpSolution:
    """El LP sobre las barras activas en la formulación de las opciones; loads: K × dim·n. crossover=False: óptimo del
    punto interior (no necesariamente un vértice), para las iteraciones intermedias del member adding. El costo de cada
    área es l + s (D-188)."""
    import numpy as np

    s = active.size
    blocks = options.blocks
    combinations = loads.shape[0]
    costs = problem.costs[active]
    matrix = _lp_matrix(problem, active, combinations, options)
    steel = costs if problem.steel_factor is None else costs * problem.steel_factor[active]  # desempate (D-201)
    areas = [options.w_steel * steel, costs] if options.formulation == TWO_AREAS else [costs]
    cost = np.concatenate([*areas, np.zeros(combinations * s)])
    rhs = loads[:, problem.free_dofs].ravel()  # f se anula en los grados restringidos (D-186): solo entran los libres
    inequalities = 2 * combinations * s
    lower = np.concatenate([rhs, np.full(inequalities, -math.inf)])
    upper = np.concatenate([rhs, np.zeros(inequalities)])
    col_lower = np.concatenate([np.zeros(blocks * s), np.full(combinations * s, -math.inf)])
    col_upper = np.full(blocks * s + combinations * s, math.inf)
    if area_upper is not None:  # cotas de las áreas (blocks × s): el LP con las binarias del MILP fijadas (F4c, D-190)
        col_upper[: blocks * s] = np.asarray(area_upper, dtype=np.float64).ravel()
    keep = np.ones(cost.size, dtype=bool)
    if problem.no_steel is not None and options.formulation == TWO_AREAS:  # a_t = 0 en las barras sin acero posible (D-201)
        keep[:s] = ~problem.no_steel[active]
    if problem.no_concrete is not None and options.formulation == TWO_AREAS:  # a_c = 0 en las bielas excluidas (D-225)
        keep[s: 2 * s] = ~problem.no_concrete[active]
    solution = solver.solve_lp(cost[keep].tolist(), matrix if keep.all() else _columns(matrix, keep), (lower.tolist(), upper.tolist()),
                               (col_lower[keep].tolist(), col_upper[keep].tolist()), backend=options.backend, crossover=crossover,
                               time_limit=time_limit)
    if keep.all() or solution.status != solver.OPTIMAL:
        return solution
    x = np.zeros(cost.size)
    x[keep] = solution.x
    return replace(solution, x=tuple(x.tolist()))


def _columns(matrix: SparseMatrix, keep: Any) -> SparseMatrix:
    """La matriz solo con las columnas de keep, renumeradas. Las áreas de acero nulas (D-201) no entran al LP: con la columna
    fija en cero, HiGHS terminaba en Unknown y repetía el LP sin presolve (D-191, D-212). Las filas no cambian."""
    import numpy as np

    cols = np.asarray(matrix.cols, dtype=np.int64)
    entries = keep[cols]
    index = np.cumsum(keep) - 1
    return SparseMatrix(tuple(np.asarray(matrix.rows)[entries].tolist()), tuple(index[cols[entries]].tolist()),
                        tuple(np.asarray(matrix.values)[entries].tolist()), (matrix.shape[0], int(keep.sum())))


def _elongations(problem: _Problem, displacements: Any) -> Any:
    """B_iᵀu_k de todas las barras: K × m (el alargamiento virtual de cada barra)."""
    dim = problem.cosines.shape[1]
    u = displacements.reshape(displacements.shape[0], -1, dim)
    return ((u[:, problem.end, :] - u[:, problem.start, :]) * problem.cosines[None, :, :]).sum(axis=2)


def _violations(problem: _Problem, displacements: Any, options: LayoutOptions) -> Any:
    """ε de cada barra: máx(ε_t, ε_c) con two_areas (D-186); Σ_k máx(σt·B_iᵀu_k, −σc·B_iᵀu_k) / l̃_i con single_area
    (HGS19, ec. 4); l̃ = l + s, el costo de la barra en el objetivo (D-188)."""
    import numpy as np

    elongation = _elongations(problem, displacements)
    costs = problem.costs
    if options.formulation == SINGLE_AREA:
        return np.maximum(options.sigma_t * elongation, -options.sigma_c * elongation).sum(axis=0) / costs
    tension = np.clip(elongation, 0.0, None).sum(axis=0)
    if problem.no_steel is not None:  # sin acero posible, la barra no se agrega por tracción (D-201)
        tension = np.where(problem.no_steel, 0.0, tension)
    compression = np.clip(-elongation, 0.0, None).sum(axis=0)
    if problem.no_concrete is not None:  # ni por compresión, si no puede ser biela (D-225)
        compression = np.where(problem.no_concrete, 0.0, compression)
    return np.maximum(options.sigma_t * tension / (options.w_steel * costs), options.sigma_c * compression / costs)


def _additions(violated: int, potential: int) -> int:
    """Δm, ec. 7 de HGS19: cuántas barras violadas se agregan, de m_V violadas y m_P potenciales fuera del conjunto."""
    if violated >= BETA * potential:
        count = ALPHA * violated
    elif violated > ALPHA * BETA * potential:
        count = ALPHA * BETA * potential
    else:
        count = violated
    return max(1, math.ceil(count))


def _scaled(gs: GroundStructure, restraints: Mapping[int, tuple[bool, ...]], loads: Sequence[Sequence[float]],
            options: LayoutOptions) -> tuple[_Problem, Any, Any]:
    """El problema escalado (D-187: fuerzas entre máx|f|, longitudes entre la barra más larga, costos l + s, D-188), las
    fuerzas en las unidades de la entrada y las escaladas (K × dim·n). Lo comparten el LP y el MILP (F4c, D-190)."""
    import numpy as np

    forces = np.asarray(loads, dtype=np.float64).reshape(len(loads), gs.dim * len(gs.nodes))
    problem = _problem(gs, restraints)
    joint = options.joint_fraction * characteristic_length(gs)
    force_scale = float(np.abs(forces).max()) if forces.size and np.abs(forces).max() > 0 else 1.0
    length_scale = float(problem.lengths.max()) if problem.lengths.size else 1.0
    problem = replace(problem, lengths=problem.lengths / length_scale, costs=(problem.lengths + joint) / length_scale,
                      force_scale=force_scale, length_scale=length_scale, joint_length=joint,
                      no_steel=steel_forbidden(gs, problem.cosines, options), no_concrete=_cut_struts(gs, problem.cosines, options),
                      steel_factor=_steel_factor(problem.cosines, options))
    return problem, forces, forces / force_scale


def steel_forbidden(gs: GroundStructure, cosines: Any, options: LayoutOptions) -> Any:
    """Las barras que no pueden llevar acero (D-201): con vertical_steel_zones, las casi verticales (|c_z| ≥ cos(vertical_angle)) cuyos
    extremos no caen en planta en una misma zona y las oblicuas en 3D (ni horizontales, |c_z| ≤ sin(vertical_angle), ni verticales: su
    refuerzo no tiene cómo armarse); con vertical_steel_floors y vertical_steel_ceilings, las verticales que bajan o suben de la cota de
    su zona (D-210, D-225) y, con horizontal_steel_levels, las horizontales fuera de las capas (D-210) y, con steel_lines, las de las
    demás capas que no van por uno de sus segmentos ni, con mesh_steel, en preferred_axes (D-224); None sin zonas declaradas."""
    if options.vertical_steel_zones is None or gs.dim < 3:  # noqa: PLR2004 - solo en 3D
        return None
    import numpy as np

    rise = np.abs(np.asarray(cosines, dtype=np.float64)[:, 2])
    vertical = rise >= math.cos(options.vertical_angle) - TOLERANCE_FACTOR
    oblique = ~vertical & (rise > math.sin(options.vertical_angle) + TOLERANCE_FACTOR)
    points = np.asarray(gs.nodes, dtype=np.float64)[:, :2]
    bars = np.asarray(gs.bars, dtype=np.int64).reshape(len(gs.bars), 2)
    inside = np.zeros(len(gs.bars), dtype=bool)
    heights = np.asarray(gs.nodes, dtype=np.float64)[:, 2][bars]
    floors = options.vertical_steel_floors or (-math.inf,) * len(options.vertical_steel_zones)
    ceilings = options.vertical_steel_ceilings or (math.inf,) * len(options.vertical_steel_zones)
    for (cx, cy, hx, hy), floor, ceiling in zip(options.vertical_steel_zones, floors, ceilings, strict=True):
        within = (np.abs(points[:, 0] - cx) <= hx + TOLERANCE_FACTOR) & (np.abs(points[:, 1] - cy) <= hy + TOLERANCE_FACTOR)
        reach = (heights.min(axis=1) >= floor - _LEVEL) & (heights.max(axis=1) <= ceiling + _LEVEL)
        inside |= within[bars[:, 0]] & within[bars[:, 1]] & reach
    forbidden = (vertical & ~inside) | oblique
    if options.horizontal_steel_levels is None:
        return forbidden
    axes = np.asarray(options.preferred_axes, dtype=np.float64).reshape(-1, gs.dim)
    along = np.abs(np.asarray(cosines, dtype=np.float64) @ axes.T)
    aligned = (along >= 1 - _LEVEL).any(axis=1)
    placed = np.ones(len(gs.bars), dtype=bool) if options.steel_lines is None else _on_lines(points, bars, options.steel_lines)
    if options.steel_lines is not None and options.mesh_steel:
        placed |= (along >= math.cos(options.vertical_angle) - _LEVEL).any(axis=1)
    layered = np.zeros(len(gs.bars), dtype=bool)
    for level, only_axes in options.horizontal_steel_levels:
        layered |= (np.abs(heights - level) <= _LEVEL).all(axis=1) & (aligned if only_axes else placed)
    return forbidden | (~vertical & ~layered)


def _cut_struts(gs: GroundStructure, cosines: Any, options: LayoutOptions) -> Any:
    """Las barras que strut_cuts excluye como bielas (D-225); None sin cortes."""
    if not options.strut_cuts:
        return None
    import numpy as np

    nodes, unit = np.asarray(gs.nodes, dtype=np.float64), np.asarray(cosines, dtype=np.float64)
    bars = np.asarray(gs.bars, dtype=np.int64).reshape(len(gs.bars), 2)
    size = max(characteristic_length(gs), TOLERANCE_FACTOR)
    out = np.zeros(len(bars), dtype=bool)
    for cut in options.strut_cuts:
        at = np.linalg.norm(nodes - np.asarray(cut.point, dtype=np.float64), axis=1) <= _LEVEL * size
        near = np.abs(unit @ np.asarray(cut.direction, dtype=np.float64)) > math.cos(cut.angle) + TOLERANCE_FACTOR
        out |= (at[bars[:, 0]] | at[bars[:, 1]]) & near
    return out


def _on_lines(points: Any, bars: Any, lines: Sequence[tuple[tuple[float, float], tuple[float, float]]]) -> Any:
    """Las barras con los dos extremos, en planta, sobre un mismo segmento (D-224)."""
    import numpy as np

    out = np.zeros(len(bars), dtype=bool)
    for start, end in lines:
        origin, along = np.asarray(start, dtype=np.float64), np.subtract(end, start)
        length = float(np.hypot(*along))
        slack = _LEVEL * max(length, 1.0)
        offset = points - origin
        run = offset @ along / length
        aside = np.abs(offset[:, 0] * along[1] - offset[:, 1] * along[0]) / length
        on = (aside <= slack) & (run >= -slack) & (run <= length + slack)
        out |= on[bars[:, 0]] & on[bars[:, 1]]
    return out


def _steel_factor(cosines: Any, options: LayoutOptions) -> Any:
    """(1 + preference) en el costo del acero de las barras no alineadas con preferred_axes (D-201); None sin ellos."""
    if not options.preferred_axes or options.preference <= 0:
        return None
    import numpy as np

    axes = np.asarray(options.preferred_axes, dtype=np.float64)
    used = np.asarray(cosines, dtype=np.float64)[:, : axes.shape[1]]
    aligned = np.abs(used @ axes.T).max(axis=1) >= math.cos(options.vertical_angle) - TOLERANCE_FACTOR
    return np.where(aligned, 1.0, 1.0 + options.preference)


def optimize_layout(gs: GroundStructure, restraints: Mapping[int, tuple[bool, ...]], loads: Sequence[Sequence[float]],
                    options: LayoutOptions) -> LayoutResult:
    """El LP de volumen mínimo de dos áreas sobre la ground structure (sus barras son las potenciales), con las
    restricciones (nudo → un booleano por eje) y una fuerza nodal f_k (dim·n) por combinación. Con initial_length, member
    adding desde las barras de largo ≤ initial_length (la longitud real, sin s). SolverUnavailable si falta el extra
    opt; ValueError si la formulación no existe, si single_area lleva w_steel ≠ 1, si joint_fraction es negativa o si
    hay longitud de nudo sin barras solapadas (D-188)."""
    if options.formulation not in {TWO_AREAS, SINGLE_AREA}:
        raise ValueError(f"Formulación desconocida: {options.formulation}")
    if options.formulation == SINGLE_AREA and options.w_steel != 1.0:
        raise ValueError("w_steel solo aplica a two_areas: con single_area el área única no separa el acero (D-187)")
    if options.joint_fraction < 0:
        raise ValueError(f"La fracción de longitud de nudo no puede ser negativa: {options.joint_fraction}")
    if options.joint_fraction > 0 and not gs.overlapping:
        raise ValueError("El costo por nudo exige la ground structure con barras solapadas (overlapping=True): con s > 0 la "
                         "barra larga ya no equivale a las cortas alineadas (D-188)")
    solver.require(options.backend)
    import numpy as np

    deadline = time.monotonic() + options.time_limit
    problem, forces, scaled = _scaled(gs, restraints, loads, options)
    joint = problem.joint_length
    limit = math.inf if options.initial_length is None else options.initial_length / problem.length_scale * (1 + TOLERANCE_FACTOR)
    active = np.flatnonzero(problem.lengths <= limit)
    iterations, warnings = 0, []
    vertex = active.size == problem.lengths.size  # sin member adding, un solo LP con crossover
    while True:
        iterations += 1
        solution = _solve(problem, active, scaled, options, crossover=vertex, time_limit=_left(deadline))
        if solution.status != solver.OPTIMAL:
            return _failed(gs, solution.status, iterations, options, joint)
        displacements = _displacements(problem, solution, forces.shape[0])
        outside = np.setdiff1d(np.arange(problem.lengths.size), active, assume_unique=True)
        epsilon = _violations(problem, displacements, options)[outside]
        violated = np.flatnonzero(epsilon > 1 + VIOLATION)
        if violated.size == 0:
            break
        if iterations >= options.max_iterations:
            warnings.append(f"El member adding no convergió tras {iterations} iteraciones: quedan {violated.size} barras que violan "
                            "el criterio")
            break
        count = min(violated.size, _additions(violated.size, outside.size))
        chosen = violated[np.argsort(-epsilon[violated], kind="stable")[:count]]
        active = np.sort(np.concatenate([active, outside[chosen]]))
    if not vertex:  # los duales del punto interior certificaron el óptimo; el vértice, del mismo conjunto activo
        iterations += 1
        interior = solution.objective
        solution = _solve(problem, active, scaled, options, crossover=True, time_limit=_left(deadline))
        if solution.status != solver.OPTIMAL:
            return _failed(gs, solution.status, iterations, options, joint)
        displacements = _displacements(problem, solution, forces.shape[0])
        final = solution.objective
        if abs(final - interior) > VERTEX_TOLERANCE * abs(interior):
            scale = problem.force_scale * problem.length_scale
            warnings.append(f"El objetivo del LP final con crossover ({final * scale:.6g}) difiere del del punto interior "
                            f"({interior * scale:.6g}) en más de {VERTEX_TOLERANCE:g} relativo")
    return _result(gs, problem, (active, solution, displacements, forces), options, (iterations, tuple(warnings)))


def _left(deadline: float) -> float:
    """Lo que queda hasta deadline, en segundos (inf sin tope; al menos 1 ms, para que el solver devuelva time_limit)."""
    return math.inf if math.isinf(deadline) else max(deadline - time.monotonic(), 1e-3)


def characteristic_length(gs: GroundStructure) -> float:
    """La longitud característica de la longitud de nudo: la mayor dimensión de la caja de los nudos de la ground
    structure, la del dominio efectivo (decisión del usuario, D-188)."""
    if not gs.nodes:
        return 0.0
    return max(max(node[axis] for node in gs.nodes) - min(node[axis] for node in gs.nodes) for axis in range(gs.dim))


def _displacements(problem: _Problem, solution: solver.LpSolution, combinations: int) -> Any:
    """u_k (K × dim·n) de los duales de las filas de equilibrio; cero en los grados restringidos."""
    import numpy as np

    nf = problem.free_dofs.size
    duals = np.asarray(solution.duals[: combinations * nf], dtype=np.float64).reshape(combinations, nf)
    u = np.zeros((combinations, problem.free.size))
    u[:, problem.free_dofs] = duals
    return u


def _failed(gs: GroundStructure, status: str, iterations: int, options: LayoutOptions, joint: float) -> LayoutResult:
    zeros = (0.0,) * len(gs.bars)
    two = options.formulation == TWO_AREAS
    return LayoutResult(status, options.formulation, gs.nodes, (), math.nan, math.nan if two else None, math.nan,
                        zeros if two else None, zeros if two else None, None if two else zeros, (), (), (), iterations,
                        joint_length=joint)


def _reactions(gs: GroundStructure, problem: _Problem, q: Any, forces: Any) -> tuple[dict[int, tuple[float, ...]], ...]:
    """R_k = B_completa·q_k − f_k en los nudos con algún grado restringido (cero en sus ejes libres)."""
    import numpy as np

    dim = gs.dim
    restrained = sorted({int(dof) // dim for dof in np.flatnonzero(problem.free < 0)})
    out = []
    for k in range(q.shape[0]):
        internal = np.zeros(problem.free.size)
        for axis in range(dim):
            np.add.at(internal, dim * problem.start + axis, -problem.cosines[:, axis] * q[k])
            np.add.at(internal, dim * problem.end + axis, problem.cosines[:, axis] * q[k])
        reaction = np.where(problem.free < 0, internal - forces[k], 0.0)
        out.append({node: tuple(float(v) for v in reaction[dim * node: dim * node + dim]) for node in restrained})
    return tuple(out)


def _members(gs: GroundStructure, areas: Any, q: Any, options: LayoutOptions) -> tuple[Member, ...]:
    """Las barras con área total > threshold·máximo (areas: blocks × m). Trabajan a tracción si máx_k(q_k)⁺/σt supera
    ese umbral y a compresión si máx_k(q_k)⁻/σc lo supera (si ninguna, la mayor); la combinación que manda es la de la
    mayor tracción o la de la mayor compresión."""
    import numpy as np

    total = areas.sum(axis=0)
    cut = options.threshold * float(total.max()) if total.size else 0.0
    tension = np.clip(q, 0.0, None).max(axis=0) / options.sigma_t
    compression = np.clip(-q, 0.0, None).max(axis=0) / options.sigma_c
    two = options.formulation == TWO_AREAS
    members = []
    for i in (int(i) for i in total.nonzero()[0] if total[i] > cut):
        pulls, pushes = bool(tension[i] > cut), bool(compression[i] > cut)
        if not (pulls or pushes):
            pulls = bool(tension[i] >= compression[i])
            pushes = not pulls
        kind = MIXED if pulls and pushes else (TIE if pulls else STRUT)
        members.append(Member(i, gs.bars[i], float(areas[0, i]) if two else None, float(areas[1, i]) if two else None,
                              None if two else float(areas[0, i]), tuple(float(v) for v in q[:, i]), kind,
                              int(q[:, i].argmax()) if pulls else None, int(q[:, i].argmin()) if pushes else None))
    return tuple(members)


def _result(gs: GroundStructure, problem: _Problem, state: tuple[Any, solver.LpSolution, Any, Any], options: LayoutOptions,
            progress: tuple[int, tuple[str, ...]]) -> LayoutResult:
    import numpy as np

    active, solution, displacements, forces = state
    s, m, combinations, blocks = active.size, problem.lengths.size, forces.shape[0], options.blocks
    x = np.asarray(solution.x, dtype=np.float64) * problem.force_scale  # de vuelta a las unidades de la entrada
    areas, q = np.zeros((blocks, m)), np.zeros((combinations, m))
    areas[:, active] = x[: blocks * s].reshape(blocks, s)
    q[:, active] = x[blocks * s:].reshape(combinations, s)
    lengths = problem.lengths * problem.length_scale
    members = _members(gs, areas, q, options)
    two = options.formulation == TWO_AREAS
    lists = [tuple(row) for row in areas.tolist()]
    iterations, warnings = progress
    return LayoutResult(
        status=solver.OPTIMAL, formulation=options.formulation, nodes=gs.nodes, members=members,
        volume=float(lengths @ areas.sum(axis=0)), steel_volume=float(lengths @ areas[0]) if two else None,
        objective=solution.objective * problem.force_scale * problem.length_scale,
        steel_areas=lists[0] if two else None, concrete_areas=lists[1] if two else None, areas=None if two else lists[0],
        forces=tuple(tuple(row) for row in q.tolist()),
        displacements=tuple(tuple(row) for row in (displacements * problem.length_scale).tolist()),
        reactions=_reactions(gs, problem, q, forces), iterations=iterations,
        mixed=tuple(member.bar for member in members if member.kind == MIXED), warnings=warnings,
        joint_length=problem.joint_length,
        active_bars=len(members), active_nodes=len({node for member in members for node in member.nodes}),
        ties=sum(member.kind in {TIE, MIXED} for member in members), candidates=tuple(int(i) for i in active))
