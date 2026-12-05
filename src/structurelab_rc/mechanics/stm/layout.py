"""LP de volumen mínimo del modelo de bielas y tirantes con member adding (fase F2, D-186).

LP de dos áreas por barra (decisión del usuario, D-186), sobre las barras activas de la ground structure y las K
combinaciones de carga:

    min Σ l̃_i·(w_steel·a_t,i + a_c,i)
    B_libre·q_k = f_k,libre                  (equilibrio en los grados libres; f se anula en los restringidos)
    q_i,k − σt·a_t,i ≤ 0,  −q_i,k − σc·a_c,i ≤ 0,  a_t, a_c ≥ 0, q libre

con l̃ = l en F2 (el costo por nudo entra en F4a). Con una carga y w_steel = 1 es el LP de un área de Xia et al. (2024),
ec. 1, y el de He, Gilbert y Song (2019), ec. 1–2. a_t es el área de acero del tirante y a_c la de concreto de la biela.
σt y σc llegan como números: las tensiones del perfil normativo se calculan en F5.

Reacciones: R_k = B_completa·q_k − f_k en los grados restringidos, la fuerza del apoyo sobre el elemento (equilibrio del
nudo B·q = f + R), por nudo.

Member adding (He, Gilbert y Song 2019, sección 3.3 y ec. 7): se parte de las barras de largo ≤ initial_length; los
duales de las filas de equilibrio son los desplazamientos virtuales u_k (∂volumen/∂f). Una barra potencial i viola el
criterio de dos áreas si

    ε_t = σt·Σ_k (B_iᵀu_k)⁺ / (w_steel·l̃_i) > 1 + 10⁻⁴   o   ε_c = σc·Σ_k (B_iᵀu_k)⁻ / l̃_i > 1 + 10⁻⁴

(con una carga y w_steel = 1, el ε de HGS19). Se agregan las Δm más violadas, ec. 7 con α = β = 0.05 y m_P = las barras
potenciales fuera del conjunto; se para sin violaciones o tras max_iterations, con aviso. Las iteraciones usan el
punto interior sin crossover (más rápido; su óptimo puede no ser un vértice): sus duales, centrales, certifican el
óptimo cuando ninguna barra viola el criterio (los de un vértice, extremos, marcan violaciones espurias). Se cierra con
el LP del mismo conjunto activo con crossover, para que la solución sea un vértice, y se comprueba que su volumen sea
el del punto interior (tolerancia relativa 10⁻⁶; si no, aviso) (D-186).
"""

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from structurelab_rc.mechanics.stm import solver
from structurelab_rc.mechanics.stm.domain import TOLERANCE_FACTOR
from structurelab_rc.mechanics.stm.ground import GroundStructure, SparseMatrix

VIOLATION = 1e-4  # ε > 1 + VIOLATION: la barra viola el criterio (HGS19)
VERTEX_TOLERANCE = 1e-6  # relativa: el volumen del vértice final frente al del punto interior (D-186)
ALPHA = BETA = 0.05  # ec. 7 de HGS19

STRUT, TIE, MIXED = "strut", "tie", "mixed"


@dataclass(frozen=True)
class LayoutOptions:
    """σt y σc (tensiones límite de tirante y biela, números en F2), peso del acero en el objetivo, largo del conjunto
    inicial del member adding (None: todas las barras, sin member adding), umbral de área de los miembros (fracción del
    máximo, HGS19), backend del LP y tope de iteraciones."""

    sigma_t: float
    sigma_c: float
    w_steel: float = 1.0
    initial_length: float | None = None
    threshold: float = 1e-3
    backend: str = "highspy"
    max_iterations: int = 100


@dataclass(frozen=True)
class Member:
    """Una barra de la solución: su índice en la ground structure, sus nudos, el área de acero (a_t) y la de concreto
    (a_c), su fuerza por combinación (tracción positiva) y su tipo (strut, tie o mixed)."""

    bar: int
    nodes: tuple[int, int]
    steel_area: float
    concrete_area: float
    forces: tuple[float, ...]
    kind: str


@dataclass(frozen=True)
class LayoutResult:
    """Resultado del LP. Por barra de la ground structure (cero fuera del conjunto activo): steel_areas, concrete_areas y
    forces (una tupla por combinación). displacements: los desplazamientos virtuales u_k (dim·n, cero en los grados
    restringidos). reactions: por combinación, nudo restringido → reacción por eje. volume = Σ l·(a_t + a_c) y
    steel_volume = Σ l·a_t (sin w_steel); objective, el del LP."""

    status: str
    nodes: tuple[tuple[float, ...], ...]
    members: tuple[Member, ...]
    volume: float
    steel_volume: float
    objective: float
    steel_areas: tuple[float, ...]
    concrete_areas: tuple[float, ...]
    forces: tuple[tuple[float, ...], ...]
    displacements: tuple[tuple[float, ...], ...]
    reactions: tuple[dict[int, tuple[float, ...]], ...]
    iterations: int
    warnings: tuple[str, ...] = ()


@dataclass(frozen=True)
class _Problem:
    """La ground structure en arreglos de numpy: nudos de cada barra, longitudes, cosenos directores y los grados libres."""

    start: Any
    end: Any
    lengths: Any
    cosines: Any
    free: Any  # índice de fila de cada grado libre, −1 en los restringidos
    free_dofs: Any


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
    return _Problem(bars[:, 0], bars[:, 1], lengths, cosines, free, free_dofs)


def _lp_matrix(problem: _Problem, active: Any, combinations: int, sigma: tuple[float, float]) -> SparseMatrix:
    """La matriz del LP sobre las barras activas. Columnas: a_t (s), a_c (s) y q_k (s por combinación). Filas: el
    equilibrio de los grados libres por combinación y luego las dos desigualdades de tensión por barra y combinación."""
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
    sigma_t, sigma_c = sigma
    rows, cols, vals = [], [], []
    for k in range(combinations):
        rows.append(k * nf + eq_rows)
        cols.append(2 * s + k * s + eq_cols)
        vals.append(eq_values)
        base = combinations * nf + 2 * k * s
        index = np.arange(s)
        q = 2 * s + k * s + index
        rows += [base + 2 * index, base + 2 * index, base + 2 * index + 1, base + 2 * index + 1]
        cols += [q, index, q, s + index]
        vals += [np.ones(s), np.full(s, -sigma_t), -np.ones(s), np.full(s, -sigma_c)]
    shape = (combinations * nf + 2 * combinations * s, 2 * s + combinations * s)
    return SparseMatrix(tuple(np.concatenate(rows).tolist()), tuple(np.concatenate(cols).tolist()),
                        tuple(np.concatenate(vals).tolist()), shape)


def _solve(problem: _Problem, active: Any, loads: Any, options: LayoutOptions, crossover: bool) -> solver.LpSolution:
    """El LP de dos áreas sobre las barras activas; loads: K × dim·n. crossover=False: óptimo del punto interior (no
    necesariamente un vértice), para las iteraciones intermedias del member adding."""
    import numpy as np

    s = active.size
    combinations = loads.shape[0]
    lengths = problem.lengths[active]
    matrix = _lp_matrix(problem, active, combinations, (options.sigma_t, options.sigma_c))
    cost = np.concatenate([options.w_steel * lengths, lengths, np.zeros(combinations * s)])
    rhs = loads[:, problem.free_dofs].ravel()  # f se anula en los grados restringidos (D-186): solo entran los libres
    inequalities = 2 * combinations * s
    lower = np.concatenate([rhs, np.full(inequalities, -math.inf)])
    upper = np.concatenate([rhs, np.zeros(inequalities)])
    col_lower = np.concatenate([np.zeros(2 * s), np.full(combinations * s, -math.inf)])
    col_upper = np.full(2 * s + combinations * s, math.inf)
    return solver.solve_lp(cost.tolist(), matrix, (lower.tolist(), upper.tolist()), (col_lower.tolist(), col_upper.tolist()),
                           backend=options.backend, crossover=crossover)


def _elongations(problem: _Problem, displacements: Any) -> Any:
    """B_iᵀu_k de todas las barras: K × m (el alargamiento virtual de cada barra)."""
    dim = problem.cosines.shape[1]
    u = displacements.reshape(displacements.shape[0], -1, dim)
    return ((u[:, problem.end, :] - u[:, problem.start, :]) * problem.cosines[None, :, :]).sum(axis=2)


def _violations(problem: _Problem, displacements: Any, options: LayoutOptions) -> Any:
    """max(ε_t, ε_c) de cada barra (criterio de dos áreas, D-186)."""
    import numpy as np

    elongation = _elongations(problem, displacements)
    tension = np.clip(elongation, 0.0, None).sum(axis=0)
    compression = np.clip(-elongation, 0.0, None).sum(axis=0)
    return np.maximum(options.sigma_t * tension / (options.w_steel * problem.lengths), options.sigma_c * compression / problem.lengths)


def _additions(violated: int, potential: int) -> int:
    """Δm, ec. 7 de HGS19: cuántas barras violadas se agregan, de m_V violadas y m_P potenciales fuera del conjunto."""
    if violated >= BETA * potential:
        count = ALPHA * violated
    elif violated > ALPHA * BETA * potential:
        count = ALPHA * BETA * potential
    else:
        count = violated
    return max(1, math.ceil(count))


def optimize_layout(gs: GroundStructure, restraints: Mapping[int, tuple[bool, ...]], loads: Sequence[Sequence[float]],
                    options: LayoutOptions) -> LayoutResult:
    """El LP de volumen mínimo de dos áreas sobre la ground structure (sus barras son las potenciales), con las
    restricciones (nudo → un booleano por eje) y una fuerza nodal f_k (dim·n) por combinación. Con initial_length, member
    adding desde las barras de largo ≤ initial_length. SolverUnavailable si falta el extra opt."""
    solver.require(options.backend)
    import numpy as np

    problem = _problem(gs, restraints)
    forces = np.asarray(loads, dtype=np.float64).reshape(len(loads), gs.dim * len(gs.nodes))
    limit = math.inf if options.initial_length is None else options.initial_length * (1 + TOLERANCE_FACTOR)
    active = np.flatnonzero(problem.lengths <= limit)
    iterations, warnings = 0, []
    vertex = active.size == problem.lengths.size  # sin member adding, un solo LP con crossover
    while True:
        iterations += 1
        solution = _solve(problem, active, forces, options, crossover=vertex)
        if solution.status != solver.OPTIMAL:
            return _failed(gs, solution.status, iterations)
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
        interior = _volume(problem, active, solution)
        solution = _solve(problem, active, forces, options, crossover=True)
        if solution.status != solver.OPTIMAL:
            return _failed(gs, solution.status, iterations)
        displacements = _displacements(problem, solution, forces.shape[0])
        final = _volume(problem, active, solution)
        if abs(final - interior) > VERTEX_TOLERANCE * abs(interior):
            warnings.append(f"El volumen del LP final con crossover ({final:.6g}) difiere del del punto interior ({interior:.6g}) "
                            f"en más de {VERTEX_TOLERANCE:g} relativo")
    return _result(gs, problem, (active, solution, displacements, forces), options, (iterations, tuple(warnings)))


def _volume(problem: _Problem, active: Any, solution: solver.LpSolution) -> float:
    """Σ l·(a_t + a_c) de una solución del LP sobre las barras activas."""
    import numpy as np

    s = active.size
    x = np.asarray(solution.x[: 2 * s], dtype=np.float64)
    return float(problem.lengths[active] @ (x[:s] + x[s:]))


def _displacements(problem: _Problem, solution: solver.LpSolution, combinations: int) -> Any:
    """u_k (K × dim·n) de los duales de las filas de equilibrio; cero en los grados restringidos."""
    import numpy as np

    nf = problem.free_dofs.size
    duals = np.asarray(solution.duals[: combinations * nf], dtype=np.float64).reshape(combinations, nf)
    u = np.zeros((combinations, problem.free.size))
    u[:, problem.free_dofs] = duals
    return u


def _failed(gs: GroundStructure, status: str, iterations: int) -> LayoutResult:
    zeros = (0.0,) * len(gs.bars)
    return LayoutResult(status, gs.nodes, (), math.nan, math.nan, math.nan, zeros, zeros, (), (), (), iterations)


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


def _members(gs: GroundStructure, areas: tuple[Any, Any], q: Any, threshold: float) -> tuple[Member, ...]:
    """Las barras con área total > threshold·máximo; su tipo por cuál de las dos áreas supera ese umbral."""
    steel, concrete = areas
    total = steel + concrete
    cut = threshold * float(total.max()) if total.size else 0.0
    members = []
    for i in (int(i) for i in total.nonzero()[0] if total[i] > cut):
        kind = MIXED if steel[i] > cut and concrete[i] > cut else (TIE if steel[i] > cut else STRUT)
        members.append(Member(i, gs.bars[i], float(steel[i]), float(concrete[i]), tuple(float(v) for v in q[:, i]), kind))
    return tuple(members)


def _result(gs: GroundStructure, problem: _Problem, state: tuple[Any, solver.LpSolution, Any, Any], options: LayoutOptions,
            progress: tuple[int, tuple[str, ...]]) -> LayoutResult:
    import numpy as np

    active, solution, displacements, forces = state
    s, m, combinations = active.size, problem.lengths.size, forces.shape[0]
    x = np.asarray(solution.x, dtype=np.float64)
    steel, concrete, q = np.zeros(m), np.zeros(m), np.zeros((combinations, m))
    steel[active], concrete[active] = x[:s], x[s: 2 * s]
    q[:, active] = x[2 * s:].reshape(combinations, s)
    steel_volume = float(problem.lengths @ steel)
    iterations, warnings = progress
    return LayoutResult(
        solver.OPTIMAL, gs.nodes, _members(gs, (steel, concrete), q, options.threshold), steel_volume + float(problem.lengths @ concrete),
        steel_volume, solution.objective, tuple(steel.tolist()), tuple(concrete.tolist()), tuple(tuple(row) for row in q.tolist()),
        tuple(tuple(row) for row in displacements.tolist()), _reactions(gs, problem, q, forces), iterations, warnings)
