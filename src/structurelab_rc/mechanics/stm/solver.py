"""Interfaz única de programación lineal del modelo de bielas y tirantes (fase F2, D-186).

solve_lp() minimiza cᵀx con l ≤ A·x ≤ u por fila y l ≤ x ≤ u por columna, con A en el SparseMatrix de F1. Dos backends
intercambiables, del extra opt (structurelab-rc[opt], obligatorio para el STM, D-186): highspy (Highs.passModel con la
matriz en columnas) y scipy (linprog con method="highs-ipm"). Los dos se importan solo al usarlos. Los dos usan el punto
interior de HiGHS con crossover (D-186): la solución es un vértice, con sus duales, y en la ground structure de HGS-1 de
20 × 10 el LP completo baja de unos 115 s con el símplex que HiGHS elige por omisión a unos 4 s. Sin crossover (solo
highspy) el punto interior es todavía más rápido, pero su óptimo puede no ser un vértice: el member adding lo usa en sus
iteraciones intermedias y cierra con crossover.

solve_milp() (fase F4c, D-190) resuelve el mismo modelo con columnas enteras (las binarias del layout sin cruces), con
el MIP de HiGHS en los dos backends (highspy y scipy.optimize.milp), una brecha relativa y un tope de tiempo; sin duales.

Duales: un multiplicador por fila con una sola convención, y = ∂objetivo/∂(lado derecho) de la fila (la de row_dual de
HiGHS y la de marginals de linprog). En el LP de volumen mínimo, los duales de las filas de equilibrio son los
desplazamientos virtuales u del member adding (He, Gilbert y Song 2019, ec. 3–4; signo verificado en las pruebas).

Reintento (decisión del usuario, D-191): si HiGHS termina un LP en model_status Unknown (visto en el LP linealizado de la
SLP de la GO, con coeficientes de escalas muy distintas, tras el postsolve del presolve), se resuelve una sola vez más
sin presolve, desde un solver limpio y con lo que quede del tope de tiempo; se acepta solo si es Optimal dentro de las
tolerancias de factibilidad primal y dual. Cada reintento queda en el log; si sigue sin resolverse, el model_status va
en LpSolution.detail.
"""

import importlib.util
import logging
import math
import time
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

from structurelab_rc.mechanics.stm.ground import SparseMatrix

OPTIMAL, INFEASIBLE, UNBOUNDED, ERROR = "optimal", "infeasible", "unbounded", "error"
FEASIBLE_SOLUTION = 2  # kSolutionStatusFeasible de HiGHS (info.primal_solution_status)
TIME_LIMIT = "time_limit"  # el MIP se detuvo por tiempo: x es la mejor solución entera encontrada (si hay)
BACKENDS = ("highspy", "scipy")
LOG = logging.getLogger(__name__)
INSTALL = "El modelo de bielas y tirantes necesita el extra opt: pip install structurelab-rc[opt]"

Bounds = tuple[Sequence[float], Sequence[float]]


class SolverUnavailable(RuntimeError):
    """El backend pedido no está instalado (falta el extra opt)."""


@dataclass(frozen=True)
class LpSolution:
    """Estado (optimal, infeasible, unbounded, time_limit o error), x, objetivo, un dual por fila (∂objetivo/∂lado
    derecho) y, si no es óptimo, el diagnóstico del solver (el model_status de HiGHS)."""

    status: str
    x: tuple[float, ...]
    objective: float
    duals: tuple[float, ...]
    detail: str = ""


def _installed(name: str) -> bool:
    """Si el módulo está instalado, sin importarlo."""
    return importlib.util.find_spec(name) is not None


def require(backend: str) -> None:
    """Valida el backend y que esté instalado (con numpy, que llega con el extra opt); SolverUnavailable si no."""
    if backend not in BACKENDS:
        raise ValueError(f"Backend de programación lineal desconocido: {backend}")
    if not (_installed(backend) and _installed("numpy")):
        raise SolverUnavailable(INSTALL)


def solve_lp(c: Sequence[float], matrix: SparseMatrix, row_bounds: Bounds, col_bounds: Bounds, backend: str = "highspy",  # noqa: PLR0913
             *, crossover: bool = True, time_limit: float = math.inf) -> LpSolution:
    """min cᵀx con row_bounds = (l, u) de A·x y col_bounds = (l, u) de x; ±inf donde no hay cota. backend: highspy o
    scipy. crossover=False (solo highspy; scipy siempre lo hace): el óptimo del punto interior, que puede no ser un vértice,
    para las iteraciones intermedias del member adding. time_limit: tope en segundos (solo highspy, que lo reparte con
    el reintento sin presolve, D-191). SolverUnavailable si no está instalado."""
    require(backend)
    if backend == "highspy":
        return _highspy(c, matrix, row_bounds, col_bounds, crossover, time_limit)
    return _scipy(c, matrix, row_bounds, col_bounds)


def _csc(matrix: SparseMatrix) -> tuple[Any, Any, Any]:
    """La matriz en columnas comprimidas (inicio de cada columna, filas y valores), en arreglos de numpy."""
    import numpy as np

    cols = np.asarray(matrix.cols, dtype=np.int64)
    order = np.argsort(cols, kind="stable")
    start = np.zeros(matrix.shape[1] + 1, dtype=np.int32)
    np.cumsum(np.bincount(cols, minlength=matrix.shape[1]), out=start[1:])
    return start, np.asarray(matrix.rows, dtype=np.int32)[order], np.asarray(matrix.values, dtype=np.float64)[order]


def _highspy(c: Sequence[float], matrix: SparseMatrix, row_bounds: Bounds, col_bounds: Bounds, crossover: bool,  # noqa: PLR0913, PLR0917
             time_limit: float = math.inf) -> LpSolution:
    """El LP con HiGHS (punto interior, con o sin crossover) y, si termina en Unknown, un reintento sin presolve (D-191)."""
    import highspy  # extra opcional: solo se importa al usarlo
    import numpy as np

    inf = highspy.kHighsInf
    lp = highspy.HighsLp()
    lp.num_row_, lp.num_col_ = matrix.shape
    lp.col_cost_ = np.asarray(c, dtype=np.float64)
    lp.col_lower_, lp.col_upper_ = (np.clip(np.asarray(b, dtype=np.float64), -inf, inf) for b in col_bounds)
    lp.row_lower_, lp.row_upper_ = (np.clip(np.asarray(b, dtype=np.float64), -inf, inf) for b in row_bounds)
    lp.a_matrix_.format_ = highspy.MatrixFormat.kColwise
    lp.a_matrix_.num_row_, lp.a_matrix_.num_col_ = matrix.shape
    lp.a_matrix_.start_, lp.a_matrix_.index_, lp.a_matrix_.value_ = _csc(matrix)
    started = time.monotonic()
    h = _run_highs(lp, crossover, time_limit, presolve=True)
    model = h.getModelStatus()
    if model == highspy.HighsModelStatus.kUnknown:
        left = time_limit - (time.monotonic() - started)
        if left <= 0:
            return _not_solved(ERROR, "HiGHS: Unknown; sin tiempo para el reintento sin presolve")
        LOG.info("HiGHS terminó el LP en Unknown: se reintenta una vez sin presolve (D-191)")
        h = _run_highs(lp, crossover, left, presolve=False)
        if h.getModelStatus() != highspy.HighsModelStatus.kOptimal or not _within_tolerance(h):
            info = h.getInfo()
            detail = (f"HiGHS: Unknown; reintento sin presolve: {h.modelStatusToString(h.getModelStatus())} (infactibilidad "
                      f"primal {info.max_primal_infeasibility:.2e}, dual {info.max_dual_infeasibility:.2e})")
            LOG.warning(detail)
            return _not_solved(ERROR, detail)
        model = highspy.HighsModelStatus.kOptimal
    statuses = {highspy.HighsModelStatus.kOptimal: OPTIMAL, highspy.HighsModelStatus.kInfeasible: INFEASIBLE,
                highspy.HighsModelStatus.kUnbounded: UNBOUNDED, highspy.HighsModelStatus.kUnboundedOrInfeasible: INFEASIBLE,
                highspy.HighsModelStatus.kTimeLimit: TIME_LIMIT}
    status = statuses.get(model, ERROR)
    if status != OPTIMAL:
        return _not_solved(status, f"HiGHS: {h.modelStatusToString(model)}")
    solution = h.getSolution()
    return LpSolution(OPTIMAL, tuple(solution.col_value), float(h.getInfo().objective_function_value), tuple(solution.row_dual))


def _run_highs(lp: Any, crossover: bool, time_limit: float, *, presolve: bool) -> Any:
    """Un solver HiGHS nuevo (estado limpio) con el LP: punto interior, crossover según se pida, un hilo y el tope de
    tiempo si es finito; sin presolve en el reintento."""
    import highspy

    h = highspy.Highs()  # type: ignore[no-untyped-call]
    h.setOptionValue("output_flag", False)
    h.setOptionValue("threads", 1)
    h.setOptionValue("solver", "ipm")  # punto interior: en la ground structure, mucho más rápido que el símplex
    h.setOptionValue("run_crossover", "on" if crossover else "off")
    if not presolve:
        h.setOptionValue("presolve", "off")
    if math.isfinite(time_limit):
        h.setOptionValue("time_limit", float(time_limit))
    h.passModel(lp)
    h.run()
    return h


def _within_tolerance(h: Any) -> bool:
    """Si las infactibilidades primal y dual de la solución cumplen las tolerancias de factibilidad del solver."""
    info = h.getInfo()
    primal = h.getOptionValue("primal_feasibility_tolerance")[1]
    dual = h.getOptionValue("dual_feasibility_tolerance")[1]
    return bool(info.max_primal_infeasibility <= primal and info.max_dual_infeasibility <= dual)


def _not_solved(status: str, detail: str) -> LpSolution:
    return LpSolution(status, (), math.nan, (), detail)


def _scipy(c: Sequence[float], matrix: SparseMatrix, row_bounds: Bounds, col_bounds: Bounds) -> LpSolution:
    """linprog separa las filas en igualdades (l = u) y desigualdades A·x ≤ u y −A·x ≤ −l; el dual de cada fila es el de
    su igualdad, o la suma con signo de los de sus dos desigualdades."""
    import numpy as np
    from scipy.optimize import linprog  # type: ignore[import-untyped]
    from scipy.sparse import csr_matrix, vstack  # type: ignore[import-untyped]

    a = csr_matrix((matrix.values, (matrix.rows, matrix.cols)), shape=matrix.shape)
    lower, upper = (np.asarray(b, dtype=np.float64) for b in row_bounds)
    equal = np.flatnonzero(lower == upper)
    below = np.flatnonzero((lower != upper) & np.isfinite(upper))
    above = np.flatnonzero((lower != upper) & np.isfinite(lower))
    inequalities = len(below) + len(above)
    a_ub = vstack([a[below], -a[above]]).tocsr() if inequalities else None
    b_ub = np.concatenate([upper[below], -lower[above]]) if inequalities else None
    bounds = [(None if math.isinf(lo) else lo, None if math.isinf(hi) else hi) for lo, hi in zip(*col_bounds, strict=True)]
    result = linprog(np.asarray(c, dtype=np.float64), A_ub=a_ub, b_ub=b_ub, A_eq=a[equal] if len(equal) else None,
                     b_eq=lower[equal] if len(equal) else None, bounds=bounds, method="highs-ipm")
    statuses = {0: OPTIMAL, 2: INFEASIBLE, 3: UNBOUNDED}
    status = statuses.get(int(result.status), ERROR)
    if status != OPTIMAL:
        return LpSolution(status, (), math.nan, ())
    duals = np.zeros(matrix.shape[0])
    if len(equal):
        duals[equal] = result.eqlin.marginals
    if inequalities:
        marginals = result.ineqlin.marginals
        np.add.at(duals, below, marginals[: len(below)])
        np.add.at(duals, above, -marginals[len(below):])
    return LpSolution(OPTIMAL, tuple(float(v) for v in result.x), float(result.fun), tuple(float(v) for v in duals))


@dataclass(frozen=True)
class MilpSolution:
    """Estado (optimal, time_limit, infeasible, unbounded o error), x (la mejor solución entera; vacía si no hay),
    objetivo y la brecha relativa entre ese objetivo y la cota dual."""

    status: str
    x: tuple[float, ...]
    objective: float
    gap: float


def solve_milp(c: Sequence[float], matrix: SparseMatrix, row_bounds: Bounds, col_bounds: Bounds,  # noqa: PLR0913, PLR0917
               integrality: Sequence[int], backend: str = "highspy", *, gap: float = 1e-4, time_limit: float = math.inf,
               start: Sequence[float] | None = None) -> MilpSolution:
    """min cᵀx con las cotas de filas y columnas de solve_lp y las columnas con integrality = 1 enteras (0: continuas).
    gap: brecha relativa de parada (10⁻⁴, la de Fairclough y Gilbert 2020); time_limit en segundos (con tope, el estado
    es time_limit y x la mejor solución entera, si hay); start: una solución factible para arrancar en caliente
    (Highs.setSolution; scipy.optimize.milp no la admite y la ignora)."""
    require(backend)
    if backend == "highspy":
        return _highspy_milp(c, matrix, row_bounds, col_bounds, integrality, (gap, time_limit), start)
    return _scipy_milp(c, matrix, row_bounds, col_bounds, integrality, gap, time_limit)


def _highspy_milp(c: Sequence[float], matrix: SparseMatrix, row_bounds: Bounds, col_bounds: Bounds,  # noqa: PLR0913, PLR0917
                  integrality: Sequence[int], limits: tuple[float, float], start: Sequence[float] | None) -> MilpSolution:
    import highspy  # extra opcional: solo se importa al usarlo
    import numpy as np

    inf = highspy.kHighsInf
    lp = highspy.HighsLp()
    lp.num_row_, lp.num_col_ = matrix.shape
    lp.col_cost_ = np.asarray(c, dtype=np.float64)
    lp.col_lower_, lp.col_upper_ = (np.clip(np.asarray(b, dtype=np.float64), -inf, inf) for b in col_bounds)
    lp.row_lower_, lp.row_upper_ = (np.clip(np.asarray(b, dtype=np.float64), -inf, inf) for b in row_bounds)
    lp.a_matrix_.format_ = highspy.MatrixFormat.kColwise
    lp.a_matrix_.num_row_, lp.a_matrix_.num_col_ = matrix.shape
    lp.a_matrix_.start_, lp.a_matrix_.index_, lp.a_matrix_.value_ = _csc(matrix)
    lp.integrality_ = [highspy.HighsVarType.kInteger if flag else highspy.HighsVarType.kContinuous for flag in integrality]
    gap, time_limit = limits
    h = highspy.Highs()  # type: ignore[no-untyped-call]
    h.setOptionValue("output_flag", False)
    h.setOptionValue("threads", 1)
    h.setOptionValue("mip_rel_gap", gap)
    if math.isfinite(time_limit):
        h.setOptionValue("time_limit", float(time_limit))
    h.passModel(lp)
    if start is not None:
        warm = highspy.HighsSolution()
        warm.col_value = np.asarray(start, dtype=np.float64)
        warm.value_valid = True
        h.setSolution(warm)
    h.run()
    model = h.getModelStatus()
    statuses = {highspy.HighsModelStatus.kOptimal: OPTIMAL, highspy.HighsModelStatus.kInfeasible: INFEASIBLE,
                highspy.HighsModelStatus.kUnbounded: UNBOUNDED, highspy.HighsModelStatus.kUnboundedOrInfeasible: INFEASIBLE,
                highspy.HighsModelStatus.kTimeLimit: TIME_LIMIT}
    status = statuses.get(model, ERROR)
    info = h.getInfo()
    has_solution = status in {OPTIMAL, TIME_LIMIT} and info.primal_solution_status == FEASIBLE_SOLUTION
    if not has_solution:
        return MilpSolution(status, (), math.nan, math.nan)
    return MilpSolution(status, tuple(h.getSolution().col_value), float(info.objective_function_value), float(info.mip_gap))


def _scipy_milp(c: Sequence[float], matrix: SparseMatrix, row_bounds: Bounds, col_bounds: Bounds,  # noqa: PLR0913, PLR0917
                integrality: Sequence[int], gap: float, time_limit: float) -> MilpSolution:
    import numpy as np
    from scipy.optimize import Bounds as ScipyBounds
    from scipy.optimize import LinearConstraint, milp
    from scipy.sparse import csr_matrix

    a = csr_matrix((matrix.values, (matrix.rows, matrix.cols)), shape=matrix.shape)
    options: dict[str, Any] = {"mip_rel_gap": gap}
    if math.isfinite(time_limit):
        options["time_limit"] = float(time_limit)
    result = milp(np.asarray(c, dtype=np.float64), integrality=np.asarray(integrality, dtype=np.int64),
                  bounds=ScipyBounds(*(np.asarray(b, dtype=np.float64) for b in col_bounds)),
                  constraints=LinearConstraint(a, *(np.asarray(b, dtype=np.float64) for b in row_bounds)), options=options)
    statuses = {0: OPTIMAL, 1: TIME_LIMIT, 2: INFEASIBLE, 3: UNBOUNDED}
    status = statuses.get(int(result.status), ERROR)
    if result.x is None:
        return MilpSolution(status, (), math.nan, math.nan)
    return MilpSolution(status, tuple(float(v) for v in result.x), float(result.fun), float(getattr(result, "mip_gap", 0.0) or 0.0))
