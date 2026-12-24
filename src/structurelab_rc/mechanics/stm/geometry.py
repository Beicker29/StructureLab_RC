"""Optimización geométrica del modelo de bielas y tirantes (fase F4b, D-189), según He y Gilbert (2015), secciones 3 y
3.3: un posproceso del layout del LP que mueve los nudos para reducir el volumen y simplificar el modelo.

NLP (HG15, ec. 2 y 18, con K combinaciones y dos áreas, D-186 y D-187): variables x (las coordenadas móviles), a_t,
a_c (o a en single_area) y q_k:

    min Σ l_i(x)·(w_steel·a_t,i + a_c,i)
    B(x)·q_k = f_k en los grados libres, para toda k
    q_i,k − σt·a_t,i ≤ 0,  −q_i,k − σc·a_c,i ≤ 0,  a ≥ 0
    ‖ν_j − ν⁰_j‖² ≤ r*²,  |x − x⁰| ≤ r*  (ec. 13–14),  T_D·ν ≥ 0 (ec. 16–17)

Derivadas analíticas por barra (ec. 4–7), con X = x_B − x_A, Y = y_B − y_A, l = √(X² + Y²), c = X/l, s = Y/l y las
variables [x_A, y_A, x_B, y_B, a, q]. Se derivan aquí y se prueban contra diferencias finitas: coinciden con el PDF de
HG15, salvo la fila de q de la ec. 7, que el texto lee −Y/l³ y es −Y²/l³ (posible errata, D-189).

Procedimiento (HG15, sección 3.4 y Fig. 5):
1. Layout de partida: el LP sin longitud de nudo (start = "lp", como HG15) o el de F4a (start = "joint"); extracción por
   umbral y re-LP, y fusión de las cadenas colineales (simplify.py).
2. Lazo interno: el NLP con las zonas de movimiento r* = min(r_s, r_AB) − ε alrededor de la posición actual (r_s =
   spacing, r_AB la mitad de la distancia al nudo más cercano, ε = gap·spacing); en dominios no convexos o con
   aberturas, toda barra debe quedar dentro (si no, se reduce a la mitad el r* de sus nudos y se repite, hasta tres
   veces, y después se fijan); se quitan las barras sin área, las cadenas colineales y se funden los grupos de nudos a
   menos de r_M (cada fusión se acepta si el objetivo del LP no sube; si sube, r_M a la mitad); se recentra hasta que el
   mayor movimiento sea < move_tolerance·spacing.
3. Lazo externo: nudos en los cruces y vuelta al lazo interno, hasta que no aparezcan cruces nuevos.
4. Tope de tiempo (decisión del usuario, D-191): un plazo único, time_limit, para toda la GO (el MILP de partida, los dos
   lazos y la SLP); al agotarse se conserva el mejor layout aceptado y sigue el posproceso de cruces, con aviso.
Cada geometría se evalúa con el LP (layout.py) sin longitud de nudo: da a y q exactos en esa geometría, así que el
resultado está en equilibrio al nivel del LP. Fijos los nudos cargados y los apoyados, salvo los `movable` (nudo → ejes
en que puede moverse, decisión del usuario, D-189). El NLP se resuelve adimensional (longitudes entre la mayor
dimensión de la caja de los nudos y fuerzas entre máx|f|, como el LP, D-187).
"""

import itertools
import math
import time
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field, replace
from typing import Any

from structurelab_rc.mechanics.stm import solver
from structurelab_rc.mechanics.stm.domain import Domain
from structurelab_rc.mechanics.stm.ground import GroundStructure, SparseMatrix
from structurelab_rc.mechanics.stm.layout import TWO_AREAS, LayoutOptions, LayoutResult, optimize_layout
from structurelab_rc.mechanics.stm.milp import MilpOptions, optimize_layout_milp
from structurelab_rc.mechanics.stm.simplify import (
    Area,
    Coordinates,
    MergeGroup,
    Truss,
    apply_merge,
    crossing_pairs,
    crossovers,
    extract,
    merge_collinear,
    merge_groups,
    resolve_strut_crossings,
    struts_of,
)
from structurelab_rc.mechanics.stm.solid import PrismDomain

REL = 1e-6  # tolerancia relativa del objetivo: aceptar un paso, una fusión o un retiro de barras (D-187)
COLLINEAR = 1e-9  # seno máximo para fundir una cadena colineal
CROSSING = 1e-9  # parámetro mínimo de un cruce propio
DOMAIN_RETRIES = 3  # reducciones de r* de los nudos de una barra que sale del dominio
MERGE_DEPTH = 3  # reducciones de r_M a la mitad
MERGE_TOLERANCE = 1e-4  # subida relativa máxima del objetivo por fusión (decisión del usuario tras el diagnóstico, D-189)
MERGE_BUDGET = 1e-3  # tope de la suma de las subidas por fusión, relativo al objetivo de partida (D-189)
PAIR = 2  # un grupo de más nudos puede partirse reduciendo r_M
MERGE_TRIALS = 200  # tope de seguridad de LP de prueba de fusión por iteración (con aviso)
STALL = 1e-6  # descenso relativo del objetivo por iteración por debajo del cual el lazo interno no progresa (D-189)
STALL_STEPS = 3  # iteraciones seguidas sin progreso que terminan el lazo interno (D-189)
START_LP, START_JOINT, START_MILP = "lp", "joint", "milp"
STRUTS_ONLY, EVERY_CROSSING, NO_CROSSING = "struts", "all", "none"  # final_crossings (D-191)
STOP_CONVERGED, STOP_ITERATIONS, STOP_TIME = "converged", "iterations", "time_limit"  # motivo de parada de la GO (D-191)
TIME_NOTICE = "La optimización geométrica llegó al tope de tiempo"
ZONE_SIDE = math.cos(math.pi / 8)  # medio lado del octógono inscrito en la zona circular, en radios
ZONE_DIAGONAL = math.cos(math.pi / 8) + math.sin(math.pi / 8)  # ±Δx ± Δy del octógono inscrito, en radios
SLP_ITERATIONS = 200  # tope de iteraciones de la SLP en una zona
SLP_GROWTH = 1.5  # crecimiento de la región de confianza tras un paso aceptado
SLP_DECREASE = 1e-12  # descenso relativo mínimo del objetivo para aceptar un paso de la SLP


@dataclass(frozen=True)
class GeometryOptions:
    """spacing: la separación de la malla del LP (r_s, base de r_M, de ε y de la tolerancia de movimiento); merge_radius
    (r_M / spacing; HG15 usa ½ y ¼ en Michell); move_tolerance (movimiento máximo / spacing para terminar el lazo interno;
    10⁻⁴ en HG15); gap (ε / spacing); extraction_tolerance (relativa); topes de los lazos; milp (las opciones del MILP de
    F4c con start = "milp", D-190); crossovers (el lazo externo de nudos de cruce de HG15: "none", por omisión, sin él;
    "all", en todos los cruces, como HG15, que baja el volumen pero multiplica los nudos, D-189; "struts", solo en los
    cruces entre bielas, que después el lazo interno puede mover y fundir, D-191); final_crossings (posproceso:
    "struts", nudos en los cruces entre bielas, que es lo que exigen ACI 23.2.6 y NSR C-A.2.4; "all", en todos; "none",
    sin posproceso; D-191); movable (nudo de la ground
    structure → ejes en que puede moverse); start ("lp", "joint" o "milp"); time_limit: plazo único y total de la GO en
    segundos (el MILP de partida recibe solo lo que queda; al agotarse, el mejor layout aceptado con el posproceso y
    aviso; D-191); nodal_areas: las áreas (la de cada columna de un cabezal) donde los cruces no llevan nudo, porque son una sola
    zona nodal (D-215)."""

    spacing: float
    merge_radius: float = 0.5
    move_tolerance: float = 1e-4
    gap: float = 1e-3
    extraction_tolerance: float = 1e-6
    max_inner: int = 100
    max_outer: int = 10
    crossovers: str = NO_CROSSING
    final_crossings: str = STRUTS_ONLY
    movable: Mapping[int, tuple[bool, ...]] = field(default_factory=dict)
    start: str = START_LP
    milp: MilpOptions = field(default_factory=MilpOptions)
    time_limit: float = 1800.0
    nodal_areas: tuple[Area, ...] = ()


@dataclass(frozen=True)
class GeometryResult:
    """La armadura optimizada: su ground structure (nudos y barras finales), el LP en esa geometría (sin longitud de
    nudo), el LP de partida, el nudo original de cada nudo (None si se creó en un cruce), sus restricciones y cargas (para
    verificar el equilibrio), las iteraciones de los lazos, las fusiones, los nudos de cruce creados, los nudos activos al
    terminar el primer lazo interno (antes de los cruces) y los avisos; y el posproceso de cruces (D-191): los cruces del
    modelo antes de él (todos), los nudos insertados y los cruces que quedan sin nudo tras su LP; y el motivo de parada:
    "converged", "iterations" (un tope de max_inner o max_outer) o "time_limit"."""

    status: str
    ground: GroundStructure
    layout: LayoutResult
    start: LayoutResult
    origin: tuple[int | None, ...]
    restraints: dict[int, tuple[bool, ...]]
    loads: tuple[tuple[float, ...], ...]
    inner_iterations: int
    outer_iterations: int
    merges: int
    crossovers: int
    nodes_before_crossovers: int
    warnings: tuple[str, ...] = ()
    crossings_found: int = 0
    crossings_resolved: int = 0
    crossings_remaining: int = 0
    stop_reason: str = STOP_CONVERGED


# --- Derivadas por barra (HG15, ec. 4–7) ---


@dataclass(frozen=True)
class _Terms:
    """l, c, s y sus derivadas respecto a (X, Y): dl = (c, s); d2l = [[Y², −XY], [−XY, X²]]/l³; dc = (Y², −XY)/l³;
    ds = (−XY, X²)/l³; d2c = [[−3XY², Y(2X² − Y²)], [Y(2X² − Y²), X(2Y² − X²)]]/l⁵; d2s = [[Y(2X² − Y²), X(2Y² − X²)],
    [X(2Y² − X²), −3X²Y]]/l⁵. Valen con números o arreglos de numpy."""

    length: Any
    d: tuple[Any, Any]
    dl: tuple[Any, Any]
    d2l: tuple[tuple[Any, Any], tuple[Any, Any]]
    dd: tuple[tuple[Any, Any], tuple[Any, Any]]
    d2d: tuple[tuple[tuple[Any, Any], tuple[Any, Any]], tuple[tuple[Any, Any], tuple[Any, Any]]]


def _terms(x: Any, y: Any) -> _Terms:
    length = (x * x + y * y) ** 0.5
    l3, l5 = length**3, length**5
    c, s = x / length, y / length
    xy = x * y
    mixed_c = y * (2 * x * x - y * y) / l5
    mixed_s = x * (2 * y * y - x * x) / l5
    dc = (y * y / l3, -xy / l3)
    ds = (-xy / l3, x * x / l3)
    d2c = ((-3 * x * y * y / l5, mixed_c), (mixed_c, mixed_s))
    d2s = ((mixed_c, mixed_s), (mixed_s, -3 * x * x * y / l5))
    return _Terms(length, (c, s), (c, s), ((y * y / l3, -xy / l3), (-xy / l3, x * x / l3)), (dc, ds), (d2c, d2s))


def _terms_nd(delta: Sequence[Any]) -> _Terms:
    """Los mismos términos en dim ≥ 3 (F7a, D-198), en forma cerrada con ĉ = Δ/l: dl = ĉ; d2l = (I − ĉĉᵀ)/l;
    dd[c][j] = ∂(Δc/l)/∂Δj = (δcj − ĉc·ĉj)/l; d2d[c][i][j] = (3·ĉc·ĉi·ĉj − δci·ĉj − δcj·ĉi − δij·ĉc)/l². En 2D se usan
    las expresiones en (X, Y) de _terms, para que la GO plana dé exactamente lo mismo que antes."""
    dim = len(delta)
    length = sum(d * d for d in delta) ** 0.5
    unit = tuple(d / length for d in delta)

    def eye(i: int, j: int) -> float:
        return 1.0 if i == j else 0.0

    d2l = tuple(tuple((eye(i, j) - unit[i] * unit[j]) / length for j in range(dim)) for i in range(dim))
    d2d = tuple(tuple(tuple((3 * unit[c] * unit[i] * unit[j] - eye(c, i) * unit[j] - eye(c, j) * unit[i] - eye(i, j) * unit[c])
                            / (length * length) for j in range(dim)) for i in range(dim)) for c in range(dim))
    return _Terms(length, unit, unit, d2l, d2l, d2d)  # type: ignore[arg-type]


def _delta_terms(delta: Sequence[Any]) -> _Terms:
    """Los términos de una barra (o de todas, con arreglos) por su vector Δ = B − A: (X, Y) en 2D, genéricos en 3D."""
    return _terms(delta[0], delta[1]) if len(delta) == 2 else _terms_nd(delta)  # noqa: PLR2004


def _local(dim: int) -> tuple[tuple[float, ...], tuple[int, ...]]:
    """Signo (∂Δ/∂x: −1 en A, +1 en B) y eje de cada una de las 2·dim coordenadas locales [x_A, y_A, (z_A), x_B, …]; en
    2D, (−1, −1, 1, 1) y (0, 1, 0, 1) (HG15)."""
    return tuple(-1.0 if i < dim else 1.0 for i in range(2 * dim)), tuple(i % dim for i in range(2 * dim))


def _bar_terms(start: Sequence[float], end: Sequence[float]) -> _Terms:
    return _delta_terms([e - b for b, e in zip(start, end, strict=True)])


def volume_gradient(start: Sequence[float], end: Sequence[float], area: float) -> tuple[float, ...]:
    """∇V_AB, V_AB = l·a (HG15, ec. 4): (−X·a/l, −Y·a/l, X·a/l, Y·a/l, l, 0)."""
    t, (tau, axis) = _bar_terms(start, end), _local(len(start))
    return (*(tau[i] * t.dl[axis[i]] * area for i in range(2 * len(start))), t.length, 0.0)


def volume_hessian(start: Sequence[float], end: Sequence[float], area: float) -> tuple[tuple[float, ...], ...]:
    """∇²V_AB (HG15, ec. 6): a·∂²l en las coordenadas y ∂l en los cruces coordenada–área."""
    t, (tau, axis) = _bar_terms(start, end), _local(len(start))
    local = 2 * len(start)
    h = [[0.0] * (local + 2) for _ in range(local + 2)]
    for i in range(local):
        for j in range(local):
            h[i][j] = tau[i] * tau[j] * t.d2l[axis[i]][axis[j]] * area
        h[i][local] = h[local][i] = tau[i] * t.dl[axis[i]]
    return tuple(tuple(row) for row in h)


def equilibrium_jacobian(start: Sequence[float], end: Sequence[float], force: float) -> tuple[tuple[float, ...], ...]:
    """El jacobiano de las cuatro filas de B_AB·q (−q cos θ, −q sin θ, q cos θ, q sin θ) (HG15, ec. 5)."""
    t, (tau, axis) = _bar_terms(start, end), _local(len(start))
    local = 2 * len(start)
    rows = []
    for i in range(local):
        comp = axis[i]
        rows.append((*(tau[i] * force * tau[j] * t.dd[comp][axis[j]] for j in range(local)), 0.0, tau[i] * t.d[comp]))
    return tuple(rows)


def _direction_hessian(start: Sequence[float], end: Sequence[float], force: float, comp: int) -> tuple[tuple[float, ...], ...]:
    t, (tau, axis) = _bar_terms(start, end), _local(len(start))
    local = 2 * len(start)
    h = [[0.0] * (local + 2) for _ in range(local + 2)]
    for i in range(local):
        for j in range(local):
            h[i][j] = force * tau[i] * tau[j] * t.d2d[comp][axis[i]][axis[j]]
        h[i][local + 1] = h[local + 1][i] = tau[i] * t.dd[comp][axis[i]]
    return tuple(tuple(row) for row in h)


def cosine_hessian(start: Sequence[float], end: Sequence[float], force: float) -> tuple[tuple[float, ...], ...]:
    """∇²(q cos θ) (HG15, ec. 7); la fila de q es (−Y², XY, Y², −XY, 0, 0)/l³."""
    return _direction_hessian(start, end, force, 0)


def sine_hessian(start: Sequence[float], end: Sequence[float], force: float) -> tuple[tuple[float, ...], ...]:
    """∇²(q sin θ), la análoga de la ec. 7 de HG15."""
    return _direction_hessian(start, end, force, 1)


# --- El NLP ensamblado ---


class _Assembly:
    """El NLP de una armadura (en las unidades de la armadura dada; el procedimiento le pasa una escalada). Variables
    z = [coordenadas móviles, áreas (a_t y a_c, o a), q_k]. Las coordenadas móviles son las de los ejes True de
    truss.axes."""

    def __init__(self, truss: Truss, options: LayoutOptions) -> None:
        import numpy as np

        self.truss, self.options = truss, options
        n, m = len(truss.nodes), len(truss.bars)
        dim = self.dim = truss.dim
        self.tau, self.axis = _local(dim)
        self.local = 2 * dim
        self.base = np.asarray(truss.nodes, dtype=np.float64).reshape(n, dim)
        bars = np.asarray(truss.bars, dtype=np.int64).reshape(m, 2)
        self.var = np.full((n, dim), -1, dtype=np.int64)
        self.row = np.full((n, dim), -1, dtype=np.int64)
        count = rows = 0
        for k in range(n):
            for axis in range(dim):
                if truss.axes[k][axis]:
                    self.var[k, axis] = count
                    count += 1
                if not truss.restraints[k][axis]:
                    self.row[k, axis] = rows
                    rows += 1
        self.coordinates, self.free_rows = count, rows
        self.start = self.base[self.var >= 0]
        ends = np.column_stack([bars[:, 0]] * dim + [bars[:, 1]] * dim)
        axes = np.tile(np.array(self.axis), (m, 1))
        self.local_vars = self.var[ends, axes]  # m × 2·dim
        self.local_rows = self.row[ends, axes]
        self.bars, self.m, self.k = bars, m, len(truss.loads)
        self.blocks = options.blocks
        self.area0, self.q0 = count, count + self.blocks * m
        self.size = self.q0 + self.k * m
        loads = np.asarray(truss.loads, dtype=np.float64).reshape(self.k, n, dim)
        self.rhs = np.zeros((self.k, rows))
        mask = self.row >= 0
        for c in range(self.k):
            self.rhs[c, self.row[mask]] = loads[c][mask]
        self.weights = (options.w_steel, 1.0) if options.formulation == TWO_AREAS else (1.0,)

    def unpack(self, z: Any) -> tuple[Any, Any, Any]:
        import numpy as np

        z = np.asarray(z, dtype=np.float64)
        coords = self.base.copy()
        coords[self.var >= 0] = z[: self.coordinates]
        areas = z[self.area0: self.q0].reshape(self.blocks, self.m)
        return coords, areas, z[self.q0:].reshape(self.k, self.m)

    def _terms(self, coords: Any) -> _Terms:
        delta = coords[self.bars[:, 1]] - coords[self.bars[:, 0]]
        return _delta_terms([delta[:, axis] for axis in range(self.dim)])

    def _weight(self, areas: Any) -> Any:
        return sum(w * areas[b] for b, w in enumerate(self.weights))

    def objective(self, z: Any) -> float:
        coords, areas, _ = self.unpack(z)
        return float(self._terms(coords).length @ self._weight(areas))

    def gradient(self, z: Any) -> Any:
        import numpy as np

        coords, areas, _ = self.unpack(z)
        t, weight = self._terms(coords), self._weight(areas)
        g = np.zeros(self.size)
        for i in range(self.local):
            keep = self.local_vars[:, i] >= 0
            np.add.at(g, self.local_vars[keep, i], (self.tau[i] * t.dl[self.axis[i]] * weight)[keep])
        for b, w in enumerate(self.weights):
            g[self.area0 + b * self.m: self.area0 + (b + 1) * self.m] = w * t.length
        return g

    def _matrix(self, triplets: list[tuple[Any, Any, Any]], shape: tuple[int, int]) -> Any:
        import numpy as np
        from scipy import sparse  # type: ignore[import-untyped]

        if not triplets:
            return sparse.csr_matrix(shape)
        rows = np.concatenate([np.asarray(r, dtype=np.int64) for r, _, _ in triplets])
        cols = np.concatenate([np.asarray(c, dtype=np.int64) for _, c, _ in triplets])
        values = np.concatenate([np.asarray(v, dtype=np.float64) for _, _, v in triplets])
        return sparse.coo_matrix((values, (rows, cols)), shape=shape).tocsr()

    def _symmetric(self, triplets: list[tuple[Any, Any, Any]], rows: Any, cols: Any, values: Any) -> None:
        triplets.append((rows, cols, values))
        triplets.append((cols, rows, values))

    def objective_hessian(self, z: Any) -> Any:
        coords, areas, _ = self.unpack(z)
        t, weight = self._terms(coords), self._weight(areas)
        triplets: list[tuple[Any, Any, Any]] = []
        bars = _arange(self.m)
        for i in range(self.local):
            vi = self.local_vars[:, i]
            for j in range(self.local):
                vj = self.local_vars[:, j]
                keep = (vi >= 0) & (vj >= 0)
                triplets.append((vi[keep], vj[keep], (self.tau[i] * self.tau[j] * t.d2l[self.axis[i]][self.axis[j]] * weight)[keep]))
            keep = vi >= 0
            for b, w in enumerate(self.weights):
                cols = self.area0 + b * self.m + bars
                self._symmetric(triplets, vi[keep], cols[keep], (self.tau[i] * t.dl[self.axis[i]] * w)[keep])
        return self._matrix(triplets, (self.size, self.size))

    def equilibrium(self, z: Any) -> Any:
        import numpy as np

        coords, _, q = self.unpack(z)
        t = self._terms(coords)
        out = np.zeros((self.k, self.free_rows))
        for c in range(self.k):
            for i in range(self.local):
                keep = self.local_rows[:, i] >= 0
                np.add.at(out[c], self.local_rows[keep, i], (self.tau[i] * t.d[self.axis[i]] * q[c])[keep])
        return (out - self.rhs).ravel()

    def equilibrium_jacobian(self, z: Any) -> Any:
        coords, _, q = self.unpack(z)
        t = self._terms(coords)
        bars = _arange(self.m)
        triplets: list[tuple[Any, Any, Any]] = []
        for c in range(self.k):
            for i in range(self.local):
                ri = self.local_rows[:, i]
                keep = ri >= 0
                rows = c * self.free_rows + ri
                triplets.append((rows[keep], (self.q0 + c * self.m + bars)[keep], (self.tau[i] * t.d[self.axis[i]] + 0.0 * bars)[keep]))
                for j in range(self.local):
                    vj = self.local_vars[:, j]
                    both = keep & (vj >= 0)
                    triplets.append((rows[both], vj[both], (self.tau[i] * q[c] * self.tau[j] * t.dd[self.axis[i]][self.axis[j]])[both]))
        return self._matrix(triplets, (self.k * self.free_rows, self.size))

    def equilibrium_hessian(self, z: Any, weights: Any) -> Any:
        """Σ_r v_r·∇²c_r: por barra y combinación, λ_x = Σ τ·v en sus filas x (λ_y igual) y la hessiana q·(λ_x·∂²c +
        λ_y·∂²s) en las coordenadas, (λ_x·∂c + λ_y·∂s) en los cruces coordenada–q."""
        import numpy as np

        coords, _, q = self.unpack(z)
        t = self._terms(coords)
        v = np.asarray(weights, dtype=np.float64).reshape(self.k, self.free_rows)
        bars = _arange(self.m)
        triplets: list[tuple[Any, Any, Any]] = []
        for c in range(self.k):
            lam = [np.zeros(self.m) for _ in range(self.dim)]
            for i in range(self.local):
                ri = self.local_rows[:, i]
                lam[self.axis[i]] = lam[self.axis[i]] + self.tau[i] * np.where(ri >= 0, v[c][np.maximum(ri, 0)], 0.0)
            for i in range(self.local):
                vi = self.local_vars[:, i]
                for j in range(self.local):
                    vj = self.local_vars[:, j]
                    keep = (vi >= 0) & (vj >= 0)
                    second = lam[0] * t.d2d[0][self.axis[i]][self.axis[j]] + lam[1] * t.d2d[1][self.axis[i]][self.axis[j]]
                    for comp in range(2, self.dim):
                        second = second + lam[comp] * t.d2d[comp][self.axis[i]][self.axis[j]]
                    triplets.append((vi[keep], vj[keep], (q[c] * self.tau[i] * self.tau[j] * second)[keep]))
                keep = vi >= 0
                first = lam[0] * t.dd[0][self.axis[i]] + lam[1] * t.dd[1][self.axis[i]]
                for comp in range(2, self.dim):
                    first = first + lam[comp] * t.dd[comp][self.axis[i]]
                self._symmetric(triplets, vi[keep], (self.q0 + c * self.m + bars)[keep], (self.tau[i] * first)[keep])
        return self._matrix(triplets, (self.size, self.size))

    def stresses(self) -> Any:
        """q_k − σt·a_t ≤ 0 y −q_k − σc·a_c ≤ 0 (o con a): matriz de las 2·K·m desigualdades lineales."""
        bars = _arange(self.m)
        compression = self.area0 + (self.blocks - 1) * self.m + bars
        triplets: list[tuple[Any, Any, Any]] = []
        for c in range(self.k):
            base = 2 * c * self.m
            q = self.q0 + c * self.m + bars
            ones = 0 * bars + 1.0
            triplets += [(base + 2 * bars, q, ones), (base + 2 * bars, self.area0 + bars, -self.options.sigma_t * ones),
                         (base + 2 * bars + 1, q, -ones), (base + 2 * bars + 1, compression, -self.options.sigma_c * ones)]
        return self._matrix(triplets, (2 * self.k * self.m, self.size))


def _arange(count: int) -> Any:
    import numpy as np

    return np.arange(count, dtype=np.int64)


# --- Límites de movimiento y dominio ---


def _distance(point: Sequence[float], a: Sequence[float], b: Sequence[float]) -> float:
    dx, dy = b[0] - a[0], b[1] - a[1]
    length = dx * dx + dy * dy
    t = 0.0 if length == 0 else max(0.0, min(1.0, ((point[0] - a[0]) * dx + (point[1] - a[1]) * dy) / length))
    return math.hypot(point[0] - a[0] - t * dx, point[1] - a[1] - t * dy)


def _sides(domain: Domain | PrismDomain) -> list[tuple[Sequence[float], Sequence[float], float]]:
    """Los lados del dominio con el signo de su lado permitido: +1 a la izquierda (contorno antihorario) y −1 a la
    derecha (aberturas antihorarias: se queda afuera)."""
    out: list[tuple[Sequence[float], Sequence[float], float]] = []
    for polygon, sign in ((domain.outline, 1.0), *((opening, -1.0) for opening in domain.openings)):
        for a, b in zip(polygon, (*polygon[1:], polygon[0]), strict=True):
            out.append((a, b, sign))
    return out


def _domain_rows(assembly: _Assembly, radii: Any, domain: Domain | PrismDomain, tol: float) -> tuple[list[dict[int, float]], list[float]]:
    """T_D·ν ≥ 0 (HG15, ec. 16–17): por nudo móvil, los lados a menos de r* de su posición, del lado en que está (cerca
    de una esquina entrante o de una abertura queda la intersección de los semiplanos: conservador). En el prisma (F7a,
    D-198), los lados de la planta con normal horizontal y las caras z0 y z1 a menos de r*."""
    rows: list[dict[int, float]] = []
    rhs: list[float] = []
    for node in range(len(assembly.truss.nodes)):
        if radii[node] <= 0 or not any(assembly.truss.axes[node]):
            continue
        p = assembly.base[node]
        for a, b, sign in _sides(domain):
            length = math.dist(a, b)
            normal = (-sign * (b[1] - a[1]) / length, sign * (b[0] - a[0]) / length)
            side = normal[0] * (p[0] - a[0]) + normal[1] * (p[1] - a[1])
            if side < -tol or _distance(p, a, b) > radii[node] + tol:
                continue
            row: dict[int, float] = {}
            bound = normal[0] * a[0] + normal[1] * a[1]
            for axis in range(2):
                var = int(assembly.var[node, axis])
                if var >= 0:
                    row[var] = normal[axis]
                else:
                    bound -= normal[axis] * p[axis]
            rows.append(row)
            rhs.append(bound)
        if isinstance(domain, PrismDomain):
            _level_rows(assembly, node, radii[node], domain, (rows, rhs))
    return rows, rhs


def _level_rows(assembly: _Assembly, node: int, radius: float, domain: PrismDomain,
                out: tuple[list[dict[int, float]], list[float]]) -> None:
    """Las caras z ≥ z0 y −z ≥ −z1 del prisma, si el nudo está a menos de r* de ellas y se mueve en z."""
    var = int(assembly.var[node, 2])
    if var < 0:
        return
    z = assembly.base[node][2]
    for sign, level in ((1.0, domain.z0), (-1.0, domain.z1)):
        if abs(z - level) <= radius:
            out[0].append({var: sign})
            out[1].append(sign * level)


def _zone_rows(assembly: _Assembly, radii: Any) -> tuple[list[dict[int, float]], list[float]]:
    """La zona de movimiento circular (HG15, ec. 13) como el octógono inscrito, lineal: |Δx|, |Δy| ≤ r·cos(π/8) (en las
    cotas de las variables) y ±Δx ± Δy ≤ r·(cos(π/8) + sin(π/8)); sus vértices están sobre el círculo, así que el nudo
    nunca sale de él y dos zonas vecinas no se tocan (D-189). En 3D (F7a, D-198), sobre los ejes en que el nudo se mueve
    (dos o tres): el cubo |Δi| ≤ r·cos(π/8) cortado por ±Δx ± Δy ± Δz ≤ r·(cos(π/8) + sin(π/8)), cuyos vértices, las
    permutaciones de (±cos, ±sin, 0)·r, están sobre la esfera; con dos ejes es el octógono."""
    rows: list[dict[int, float]] = []
    upper: list[float] = []
    for node in range(len(assembly.truss.nodes)):
        moving = [(axis, int(v)) for axis, v in enumerate(assembly.var[node]) if v >= 0]
        if len(moving) < 2 or radii[node] <= 0:  # noqa: PLR2004
            continue
        for signs in itertools.product((1.0, -1.0), repeat=len(moving)):
            rows.append({var: sign for (_, var), sign in zip(moving, signs, strict=True)})
            upper.append(sum(sign * assembly.base[node][axis] for (axis, _), sign in zip(moving, signs, strict=True))
                         + ZONE_DIAGONAL * radii[node])
    return rows, upper


def _norms(differences: Any) -> Any:
    """Las normas de las filas: np.hypot en 2D (como siempre) y la norma euclídea en 3D (F7a)."""
    import numpy as np

    if differences.shape[1] == 2:  # noqa: PLR2004
        return np.hypot(*differences.T)
    return np.linalg.norm(differences, axis=1)


def _point_in(domain: Domain | PrismDomain, point: Sequence[float], tol: float) -> bool:
    if isinstance(domain, PrismDomain):
        return domain.contains_point(point, tol)
    return domain.contains_point((point[0], point[1]), tol)


def _segment_in(domain: Domain | PrismDomain, a: Sequence[float], b: Sequence[float], tol: float) -> bool:
    if isinstance(domain, PrismDomain):
        return domain.contains_segment(a, b, tol)
    return domain.contains_segment((a[0], a[1]), (b[0], b[1]), tol)


def _scaled_domain(domain: Domain | PrismDomain, size: float) -> Domain | PrismDomain:
    """El dominio dividido por la escala de longitudes del NLP (el plano o el prisma con su planta y sus niveles)."""
    plan = domain.plan if isinstance(domain, PrismDomain) else domain
    outline = tuple((p[0] / size, p[1] / size) for p in plan.outline)
    scaled = Domain(outline, tuple(tuple((p[0] / size, p[1] / size) for p in o) for o in plan.openings))
    return PrismDomain(scaled, domain.z0 / size, domain.z1 / size) if isinstance(domain, PrismDomain) else scaled


def _scaled_options(options: LayoutOptions, size: float) -> LayoutOptions:
    """Las opciones del LP para la armadura dividida por la escala de longitudes: las zonas de acero vertical (D-201), sus cotas, las de las
    capas horizontales (D-210) y los segmentos por donde va el acero (D-224) y los nudos de las bielas excluidas (D-225), que van en mm,
    con la misma escala."""
    options = replace(options, strut_cuts=tuple(replace(cut, point=tuple(value / size for value in cut.point))
                                                for cut in options.strut_cuts))
    if options.vertical_steel_zones is None:
        return options
    zones = tuple((zone[0] / size, zone[1] / size, zone[2] / size, zone[3] / size) for zone in options.vertical_steel_zones)
    levels = options.horizontal_steel_levels
    lines = None if options.steel_lines is None else tuple(((a[0] / size, a[1] / size), (b[0] / size, b[1] / size))
                                                           for a, b in options.steel_lines)
    return replace(options, steel_lines=lines, vertical_steel_zones=zones,
                   vertical_steel_floors=tuple(z / size for z in options.vertical_steel_floors),
                   vertical_steel_ceilings=tuple(z / size for z in options.vertical_steel_ceilings),
                   horizontal_steel_levels=None if levels is None else tuple((z / size, axes) for z, axes in levels))


def _rows_matrix(rows: list[dict[int, float]], size: int) -> Any:
    from scipy import sparse

    return sparse.csr_matrix(([v for row in rows for v in row.values()],
                              ([r for r, row in enumerate(rows) for _ in row], [c for row in rows for c in row])), shape=(len(rows), size))


def _vector(truss: Truss, layout: LayoutResult, length: float, force: float) -> Any:
    """z = [coordenadas móviles, áreas, q_k] de un LP en la geometría de la armadura, divididas por las escalas."""
    import numpy as np

    areas = [layout.areas] if layout.areas is not None else [layout.steel_areas, layout.concrete_areas]
    coords = [truss.nodes[k][axis] / length for k in range(len(truss.nodes)) for axis in range(truss.dim) if truss.axes[k][axis]]
    return np.concatenate([np.asarray(coords, dtype=np.float64), np.asarray(areas, dtype=np.float64).ravel() / force,
                           np.asarray(layout.forces, dtype=np.float64).ravel() / force])


def _slp(truss: Truss, layout: LayoutResult, radii: Any, domain: Domain | PrismDomain | None, options: LayoutOptions, stop: float,  # noqa: PLR0913, PLR0917
         deadline: float = math.inf) -> tuple[Any, bool]:
    """El NLP de la zona de movimiento por programación lineal secuencial con región de confianza (decisión del usuario,
    D-189; HG15 usa IPOPT): en cada iteración, el LP con el objetivo y B(x)·q_k linealizados en el punto actual (ec. 4 y
    5: ∇V y el jacobiano de B·q), las tensiones, la zona (octógono inscrito) y el dominio (ec. 16–17), con las
    coordenadas a menos de ρ del punto actual. La geometría que da se evalúa con el LP exacto: si su objetivo baja se
    acepta y ρ crece (×1.5, hasta la zona); si no, ρ se reduce a la mitad. Termina cuando ρ < stop o al llegar a
    deadline o cuando un LP termina por tiempo (con el último punto aceptado, D-191). truss, layout, radii y domain ya
    escalados; devuelve las coordenadas (n × 2) y si algún LP terminó por tiempo."""
    import numpy as np
    from scipy import sparse

    locked = replace(truss, axes=tuple(axes if radii[k] > 0 else (False,) * truss.dim for k, axes in enumerate(truss.axes)))
    assembly = _Assembly(locked, options)
    if assembly.coordinates == 0:
        return assembly.base, False
    lp_options = replace(options, joint_fraction=0.0, initial_length=None)

    def left() -> float:
        """Lo que queda del plazo de la GO, como tope de cada LP (D-191)."""
        return math.inf if math.isinf(deadline) else max(deadline - time.monotonic(), 1e-3)

    both = [sum(1 for v in assembly.var[k] if v >= 0) >= 2 for k in range(len(truss.nodes))]  # noqa: PLR2004
    side = np.array([radii[k] * (ZONE_SIDE if both[k] else 1.0) for k in range(len(truss.nodes))])
    reach = np.repeat(side[:, None], truss.dim, axis=1)[assembly.var >= 0]
    zone, zone_upper = _zone_rows(assembly, radii)
    walls, walls_lower = _domain_rows(assembly, radii, domain, 1e-9) if domain is not None else ([], [])
    fixed = sparse.vstack([assembly.stresses(), _rows_matrix(zone, assembly.size), _rows_matrix(walls, assembly.size)])
    fixed_lower = [-math.inf] * (fixed.shape[0] - len(walls)) + list(walls_lower)
    fixed_upper = [0.0] * (2 * assembly.k * assembly.m) + list(zone_upper) + [math.inf] * len(walls)
    z, best = _vector(locked, layout, 1.0, 1.0), layout.objective
    rho = reach.copy()
    for _ in range(SLP_ITERATIONS):
        if time.monotonic() >= deadline:
            break
        jacobian = assembly.equilibrium_jacobian(z)
        rhs = (jacobian @ z - assembly.equilibrium(z)).tolist()
        matrix = sparse.vstack([jacobian, fixed]).tocoo()
        coords = z[: assembly.coordinates]
        lower = np.concatenate([np.maximum(coords - rho, assembly.start - reach), np.zeros(assembly.blocks * assembly.m),
                                np.full(assembly.k * assembly.m, -math.inf)])
        upper = np.concatenate([np.minimum(coords + rho, assembly.start + reach), np.full(assembly.size - assembly.coordinates, math.inf)])
        solution = solver.solve_lp(assembly.gradient(z).tolist(), SparseMatrix(tuple(matrix.row.tolist()), tuple(matrix.col.tolist()),
                                                                               tuple(matrix.data.tolist()), matrix.shape),
                                   (rhs + fixed_lower, rhs + fixed_upper), (lower.tolist(), upper.tolist()), backend=options.backend,
                                   time_limit=left())
        if solution.status == solver.TIME_LIMIT:
            return assembly.unpack(z)[0], True
        accepted = False
        if solution.status == solver.OPTIMAL:
            moved = locked.with_nodes([tuple(float(c) for c in row) for row in assembly.unpack(solution.x)[0]])
            trial = optimize_layout(moved.ground(), moved.restraint_map(), moved.loads, replace(lp_options, time_limit=left()))
            if trial.status == solver.TIME_LIMIT:
                return assembly.unpack(z)[0], True
            if trial.status == solver.OPTIMAL and trial.objective < best * (1 - SLP_DECREASE):
                z, best, accepted = _vector(moved, trial, 1.0, 1.0), trial.objective, True
        rho = np.minimum(rho * SLP_GROWTH, reach) if accepted else rho / 2
        if float(rho.max()) < stop:
            break
    return assembly.unpack(z)[0], False


# --- Procedimiento ---


@dataclass
class _State:
    """La armadura en curso, su LP y el historial."""

    truss: Truss
    layout: LayoutResult
    merges: int = 0
    crossovers: int = 0
    nodes_before_crossovers: int = 0
    warnings: list[str] = field(default_factory=list)
    budget: float = 0.0  # tope de la suma de las subidas del objetivo por fusión (MERGE_BUDGET·V de partida)
    risen: float = 0.0  # suma de las subidas aceptadas
    rejected: set[frozenset[int]] = field(default_factory=set)
    signature: tuple[tuple[int, int], ...] = ()
    stop: str = STOP_CONVERGED


class _Procedure:
    """El procedimiento de HG15 (sección 3.4) sobre una armadura extraída."""

    def __init__(self, options: GeometryOptions, layout_options: LayoutOptions, domain: Domain | PrismDomain | None,
                 scale: tuple[float, float]) -> None:
        self.options, self.domain = options, domain
        self.lp_options = replace(layout_options, joint_fraction=0.0, initial_length=None)
        self.length, self.force = scale
        self.tol = 1e-9 * options.spacing
        self.simple = domain is None or (domain.convex and not domain.openings)
        self.deadline = math.inf
        self.timed_out = False  # un LP de la GO terminó por tiempo (D-191)

    def expired(self) -> bool:
        """Si se agotó el plazo de la GO: por el reloj o porque un LP terminó por tiempo, aunque el reloj no lo marque
        todavía (D-191)."""
        return self.timed_out or time.monotonic() >= self.deadline

    def checked(self, result: LayoutResult) -> LayoutResult:
        """Registra si el LP terminó por tiempo y lo devuelve."""
        self.timed_out = self.timed_out or result.status == solver.TIME_LIMIT
        return result

    def timed(self) -> LayoutOptions:
        """Las opciones del LP con lo que queda del plazo como tope (D-191)."""
        left = math.inf if math.isinf(self.deadline) else max(self.deadline - time.monotonic(), 1e-3)
        return replace(self.lp_options, time_limit=left)

    def lp(self, truss: Truss) -> LayoutResult:
        return self.checked(optimize_layout(truss.ground(), truss.restraint_map(), truss.loads, self.timed()))

    def better(self, candidate: LayoutResult, current: LayoutResult) -> bool:
        return candidate.status == solver.OPTIMAL and candidate.objective <= current.objective * (1 + REL)

    def inside(self, truss: Truss, nodes: Sequence[int] | None = None) -> list[int]:
        """Las barras que salen del dominio (las de los nudos dados, o todas)."""
        if self.domain is None:
            return []
        chosen = set(range(len(truss.nodes))) if nodes is None else set(nodes)
        out = []
        for i, (a, b) in enumerate(truss.bars):
            if not (a in chosen or b in chosen):
                continue
            if not _segment_in(self.domain, truss.nodes[a], truss.nodes[b], self.tol):
                out.append(i)
        return out

    def radii(self, truss: Truss) -> Any:
        """r* = min(r_s, r_AB) − ε por nudo móvil (0 en los fijos y en los bloqueados); r_AB, la mitad de la distancia al
        nudo más cercano (HG15, ec. 13)."""
        import numpy as np

        points = np.asarray(truss.nodes, dtype=np.float64)
        out = np.zeros(len(points))
        for k in range(len(points)):
            if not any(truss.axes[k]):
                continue
            others = np.delete(points, k, axis=0)
            nearest = float(np.min(_norms(others - points[k]))) if len(others) else math.inf
            out[k] = max(0.0, min(self.options.spacing, nearest / 2) - self.options.gap * self.options.spacing)
        return out

    def scaled(self, truss: Truss) -> Truss:
        return replace(truss, nodes=tuple(tuple(c / self.length for c in node) for node in truss.nodes),
                       loads=tuple(tuple(v / self.force for v in load) for load in truss.loads))

    def step(self, state: _State) -> float:
        """Un NLP con las zonas de movimiento; devuelve el mayor movimiento aceptado."""
        import numpy as np

        truss = state.truss
        radii = self.radii(truss)
        domain = None if self.domain is None else _scaled_domain(self.domain, self.length)
        scaled = self.scaled(truss)
        start = self.checked(optimize_layout(scaled.ground(), scaled.restraint_map(), scaled.loads,
                                             _scaled_options(self.timed(), self.length)))
        if start.status != solver.OPTIMAL:  # p. ej., time_limit: el paso no se da
            return 0.0
        stop = self.options.move_tolerance * self.options.spacing / self.length
        for attempt in range(DOMAIN_RETRIES + 1):
            coords, timed_out = _slp(scaled, start, radii / self.length, domain, _scaled_options(self.lp_options, self.length), stop,
                                     self.deadline)
            coords = coords * self.length
            self.timed_out = self.timed_out or timed_out
            moved = truss.with_nodes([tuple(float(c) for c in row) for row in coords])
            outside = [] if self.simple else self.inside(moved)
            if not outside:
                break
            nodes = {k for i in outside for k in moved.bars[i]}
            for k in nodes:
                radii[k] = radii[k] / 2 if attempt < DOMAIN_RETRIES - 1 else 0.0
            if attempt == DOMAIN_RETRIES:
                state.warnings.append("Una barra salía del dominio: se fijaron sus nudos en esta iteración")
        layout = self.lp(moved)
        if outside or not self.better(layout, state.layout):
            return 0.0
        movement = float(np.max(_norms(np.asarray(moved.nodes) - np.asarray(truss.nodes))))
        state.truss, state.layout = moved, layout
        return movement

    def tidy(self, state: _State) -> bool:
        """Quita las barras sin área y las cadenas colineales, si el objetivo del LP no sube; True si cambió algo."""
        layout = state.layout
        areas = layout.areas if layout.areas is not None else [
            a + b for a, b in zip(layout.steel_areas or (), layout.concrete_areas or (), strict=True)]
        largest = max(areas) if areas else 0.0
        keep = [i for i, area in enumerate(areas) if area > self.lp_options.threshold * largest]
        changed = False
        for candidate in (state.truss.subset(keep) if len(keep) < len(areas) else None, None):
            if candidate is None:
                candidate = merge_collinear(state.truss, COLLINEAR)
                if candidate.bars == state.truss.bars and candidate.nodes == state.truss.nodes:
                    break
            result = self.lp(candidate)
            if self.better(result, state.layout):
                state.truss, state.layout, changed = candidate, result, True
        return changed

    def _trial(self, state: _State, group: MergeGroup) -> tuple[Truss, LayoutResult] | None:
        """La armadura con el grupo fundido y su LP, si el nudo fundido y sus barras quedan en el dominio."""
        candidate = apply_merge(state.truss, group)
        if self.domain is not None and not (_point_in(self.domain, group.point, self.tol)
                                            and not self.inside(candidate, [group.members[0]])):
            return None
        result = self.lp(candidate)
        return (candidate, result) if result.status == solver.OPTIMAL else None

    def _candidates(self, state: _State, radius: float) -> tuple[list[tuple[float, tuple[Coordinates, ...], MergeGroup]], bool]:
        """Los grupos a menos de r_M que no estén en el registro de rechazados, con la subida relativa del objetivo al
        fundirlos (≤ MERGE_TOLERANCE), ordenados de menor a mayor; y si se rechazó alguno de tres o más nudos."""
        out = []
        split = False
        trials = 0
        for group in merge_groups(state.truss.nodes, radius, dict(enumerate(state.truss.axes))):
            key = frozenset(group.members)
            if key in state.rejected:
                continue
            if self.expired():
                break
            if trials >= MERGE_TRIALS:
                state.warnings.append(f"Fusión de nudos: se alcanzó el tope de {MERGE_TRIALS} LP de prueba en una iteración")
                break
            trials += 1
            trial = self._trial(state, group)
            rise = math.inf if trial is None else (trial[1].objective - state.layout.objective) / state.layout.objective
            if rise > MERGE_TOLERANCE:
                state.rejected.add(key)
                split = split or len(group.members) > PAIR
                continue
            out.append((rise, tuple(state.truss.nodes[k] for k in group.members), group))
        out.sort(key=lambda item: item[0])
        return out, split

    def merge(self, state: _State) -> bool:
        """Fusión de nudos (HG15, sección 3.3.3; decisión del usuario, D-189): los grupos a menos de r_M, ordenados por la
        subida relativa del objetivo del LP al fundirlos, se aceptan en ese orden si la subida es ≤ MERGE_TOLERANCE y la
        suma de las subidas aceptadas no pasa MERGE_BUDGET·V de partida (después, solo las que no suben), con el nudo
        fundido y sus barras en el dominio. Si se rechazó un grupo de tres o más nudos, se reagrupa con r_M a la mitad.
        Los grupos rechazados se registran por sus nudos y el registro se vacía al cambiar la topología."""
        if state.truss.bars != state.signature:
            state.rejected.clear()
            state.signature = state.truss.bars
        radius = self.options.merge_radius * self.options.spacing
        changed = False
        for _ in range(MERGE_DEPTH + 1):
            candidates, split = self._candidates(state, radius)
            for _, points, group in candidates:
                members = [state.truss.nodes.index(point) for point in points if point in state.truss.nodes]
                if len(members) != len(points):
                    continue  # algún nudo ya se fundió con otro grupo
                trial = self._trial(state, MergeGroup(tuple(members), group.point))
                if trial is None:
                    continue
                rise = trial[1].objective - state.layout.objective
                if rise > MERGE_TOLERANCE * state.layout.objective or (rise > 0 and state.risen + rise > state.budget):
                    continue
                state.truss, state.layout = trial
                state.risen += max(rise, 0.0)
                state.merges += 1
                changed = True
            if not split:
                break
            radius /= 2
        return changed

    def inner(self, state: _State) -> int:
        """El lazo interno: termina cuando el mayor movimiento es < move_tolerance·spacing sin cambios de topología, o
        cuando el objetivo baja menos que STALL relativo en STALL_STEPS iteraciones seguidas (decisión del usuario,
        D-189), o tras max_inner iteraciones (con aviso), o al agotarse el plazo, que se revisa antes de cada iteración
        (D-191). Devuelve las iteraciones dadas y deja el motivo en state.stop."""
        tolerance = self.options.move_tolerance * self.options.spacing
        stalled = 0
        for iteration in range(1, self.options.max_inner + 1):
            if self.expired():
                state.stop = STOP_TIME
                return iteration - 1
            before = state.layout.objective
            movement = self.step(state)
            changed = self.tidy(state)
            changed = self.merge(state) or changed
            if self.expired():  # un LP que terminó por tiempo no es un paso fallido ni una convergencia (D-191)
                state.stop = STOP_TIME
                return iteration
            stalled = stalled + 1 if before - state.layout.objective < STALL * before else 0
            if (movement < tolerance and not changed) or stalled >= STALL_STEPS:
                state.stop = STOP_CONVERGED
                return iteration
        state.warnings.append(f"El lazo interno no convergió en {self.options.max_inner} iteraciones")
        state.stop = STOP_ITERATIONS
        return self.options.max_inner

    def run(self, state: _State) -> tuple[int, int]:
        """Los lazos de HG15 (sección 3.4): con crossovers = "none", un solo lazo interno; con "all", nudos en todos los
        cruces; con "struts", solo en los cruces entre bielas."""
        inner = outer = 0
        while outer < self.options.max_outer:
            outer += 1
            inner += self.inner(state)
            if outer == 1:
                state.nodes_before_crossovers = state.layout.active_nodes
            if self.options.crossovers == NO_CROSSING or state.stop == STOP_TIME:
                return inner, outer
            subset = struts_of(state.layout) if self.options.crossovers == STRUTS_ONLY else None
            crossed, created = crossovers(state.truss, CROSSING, subset, self.options.nodal_areas)
            if not created:
                return inner, outer
            state.truss, state.layout = crossed, self.lp(crossed)
            state.crossovers += created
        state.warnings.append(f"El lazo externo no terminó en {self.options.max_outer} vueltas: quedan cruces")
        state.stop = STOP_ITERATIONS
        return inner, outer


def optimize_geometry(gs: GroundStructure, restraints: Mapping[int, tuple[bool, ...]], loads: Sequence[Sequence[float]],  # noqa: PLR0913, PLR0917
                      layout_options: LayoutOptions, options: GeometryOptions,
                      domain: Domain | PrismDomain | None = None) -> GeometryResult:
    """Optimización geométrica (HG15, sección 3.4) del layout del LP de la ground structure con las restricciones y las
    cargas dadas: start = "lp" parte del LP sin longitud de nudo (como HG15), "joint" del de F4a (layout_options con
    joint_fraction > 0) y "milp" del layout sin cruces de bielas de F4c (options.milp, D-190). El volumen de la
    optimización geométrica siempre va sin longitud de nudo (D-189). options.time_limit es el plazo desde aquí del
    MILP de partida y de los lazos; el LP de partida y el del posproceso de cruces no llevan tope (D-191).
    ValueError si start no existe, si "joint" no trae joint_fraction > 0 o si time_limit < 0; SolverUnavailable
    si falta el extra opt."""
    deadline = time.monotonic() + options.time_limit
    if options.start not in {START_LP, START_JOINT, START_MILP}:
        raise ValueError(f"start desconocido: {options.start} (lp, joint o milp)")
    if options.crossovers not in {STRUTS_ONLY, EVERY_CROSSING, NO_CROSSING}:
        raise ValueError(f"crossovers desconocido: {options.crossovers} (none, struts o all)")
    if options.final_crossings not in {STRUTS_ONLY, EVERY_CROSSING, NO_CROSSING}:
        raise ValueError(f"final_crossings desconocido: {options.final_crossings} (struts, all o none)")
    if options.start == START_JOINT and layout_options.joint_fraction <= 0:
        raise ValueError("start = 'joint' exige layout_options con joint_fraction > 0 (el layout de F4a)")
    if options.time_limit < 0:
        raise ValueError(f"time_limit negativo: {options.time_limit}")
    solver.require("scipy")
    solver.require(layout_options.backend)
    start_options = layout_options if options.start == START_JOINT else replace(layout_options, joint_fraction=0.0)
    if options.start == START_MILP:
        # sin el posproceso del MILP: el layout queda sobre la misma ground structure y los cruces de bielas que deje un
        # MILP sin terminar los cubre el posproceso final de la GO (D-191)
        # y con solo lo que queda del plazo de la GO (D-191)
        left = max(deadline - time.monotonic(), 1e-3)
        milp_options = replace(options.milp, postprocess=False, time_limit=min(options.milp.time_limit, left))
        start = optimize_layout_milp(gs, restraints, loads, start_options, milp_options).layout
    else:
        start = optimize_layout(gs, restraints, loads, start_options)
    if start.status != solver.OPTIMAL:
        raise ValueError(f"El LP de partida no es óptimo: {start.status}")
    extracted = extract(gs, restraints, loads, start, start_options, options.extraction_tolerance)
    truss = merge_collinear(Truss.from_ground(gs, restraints, loads, options.movable).subset(extracted.bars), COLLINEAR)
    force = max((abs(v) for load in loads for v in load), default=1.0) or 1.0
    procedure = _Procedure(options, layout_options, domain, (options.spacing, force))
    state = _State(truss, procedure.lp(truss), warnings=list(extracted.warnings))
    state.budget = MERGE_BUDGET * state.layout.objective
    procedure.deadline = deadline
    inner, outer = procedure.run(state)
    if state.stop == STOP_TIME:
        state.warnings.append(f"{TIME_NOTICE} ({options.time_limit:g} s): se devuelve el "
                              "mejor layout aceptado")
    found, resolved, remaining = _final_crossings(state, layout_options, options.final_crossings, options.nodal_areas)
    final = state.truss
    return GeometryResult(state.layout.status, final.ground(), state.layout, start, final.origin, final.restraint_map(), final.loads,
                          inner, outer, state.merges, state.crossovers, state.nodes_before_crossovers, tuple(state.warnings),
                          found, resolved, remaining, state.stop)


def _final_crossings(state: _State, layout_options: LayoutOptions, mode: str, areas: tuple[Area, ...]) -> tuple[int, int, int]:
    """Posproceso de cruces (decisión del usuario, D-191): con "struts", nudos en los cruces entre bielas (las barras a
    compresión en alguna combinación) y el LP una vez; con "all", en todos los cruces. Devuelve los cruces del modelo
    antes del posproceso (todos), los nudos insertados y los cruces que quedan sin nudo; avisa si el objetivo sube o si
    quedan cruces."""
    truss = state.truss
    found = len(crossing_pairs(truss.nodes, truss.bars, [member.bar for member in state.layout.members], CROSSING))
    if mode == NO_CROSSING or not found:
        return found, 0, 0
    crossed, layout, inserted, remaining = resolve_strut_crossings(truss, state.layout, layout_options, CROSSING,
                                                                  every=mode == EVERY_CROSSING, areas=areas)
    if not inserted:
        return found, 0, 0
    if layout.status != solver.OPTIMAL:
        state.warnings.append(f"El LP del posproceso de cruces no es óptimo ({layout.status}): se conserva el modelo sin él")
        return found, 0, 0
    if layout.objective > state.layout.objective * (1 + REL):
        state.warnings.append("El objetivo subió en el posproceso de cruces")
    if remaining:
        state.warnings.append(f"Tras el LP del posproceso quedan {remaining} cruces sin nudo")
    state.truss, state.layout = crossed, layout
    return found, inserted, remaining
