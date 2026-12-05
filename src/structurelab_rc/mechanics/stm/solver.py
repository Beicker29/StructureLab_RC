"""Interfaz única de programación lineal del modelo de bielas y tirantes (fase F2, D-186).

solve_lp() minimiza cᵀx con l ≤ A·x ≤ u por fila y l ≤ x ≤ u por columna, con A en el SparseMatrix de F1. Dos backends
intercambiables, del extra opt (structurelab-rc[opt], obligatorio para el STM, D-186): highspy (Highs.passModel con la
matriz en columnas) y scipy (linprog con method="highs-ipm"). Los dos se importan solo al usarlos. Los dos usan el punto
interior de HiGHS con crossover (D-186): la solución es un vértice, con sus duales, y en la ground structure de HGS-1 de
20 × 10 el LP completo baja de unos 115 s con el símplex que HiGHS elige por omisión a unos 4 s. Sin crossover (solo
highspy) el punto interior es todavía más rápido, pero su óptimo puede no ser un vértice: el member adding lo usa en sus
iteraciones intermedias y cierra con crossover.

Duales: un multiplicador por fila con una sola convención, y = ∂objetivo/∂(lado derecho) de la fila (la de row_dual de
HiGHS y la de marginals de linprog). En el LP de volumen mínimo, los duales de las filas de equilibrio son los
desplazamientos virtuales u del member adding (He, Gilbert y Song 2019, ec. 3–4; signo verificado en las pruebas).
"""

import importlib.util
import math
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

from structurelab_rc.mechanics.stm.ground import SparseMatrix

OPTIMAL, INFEASIBLE, UNBOUNDED, ERROR = "optimal", "infeasible", "unbounded", "error"
BACKENDS = ("highspy", "scipy")
INSTALL = "El modelo de bielas y tirantes necesita el extra opt: pip install structurelab-rc[opt]"

Bounds = tuple[Sequence[float], Sequence[float]]


class SolverUnavailable(RuntimeError):
    """El backend pedido no está instalado (falta el extra opt)."""


@dataclass(frozen=True)
class LpSolution:
    """Estado (optimal, infeasible, unbounded o error), x, objetivo y un dual por fila (∂objetivo/∂lado derecho)."""

    status: str
    x: tuple[float, ...]
    objective: float
    duals: tuple[float, ...]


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
             *, crossover: bool = True) -> LpSolution:
    """min cᵀx con row_bounds = (l, u) de A·x y col_bounds = (l, u) de x; ±inf donde no hay cota. backend: highspy o
    scipy. crossover=False (solo highspy; scipy siempre lo hace): el óptimo del punto interior, que puede no ser un vértice,
    para las iteraciones intermedias del member adding. SolverUnavailable si no está instalado."""
    require(backend)
    if backend == "highspy":
        return _highspy(c, matrix, row_bounds, col_bounds, crossover)
    return _scipy(c, matrix, row_bounds, col_bounds)


def _csc(matrix: SparseMatrix) -> tuple[Any, Any, Any]:
    """La matriz en columnas comprimidas (inicio de cada columna, filas y valores), en arreglos de numpy."""
    import numpy as np

    cols = np.asarray(matrix.cols, dtype=np.int64)
    order = np.argsort(cols, kind="stable")
    start = np.zeros(matrix.shape[1] + 1, dtype=np.int32)
    np.cumsum(np.bincount(cols, minlength=matrix.shape[1]), out=start[1:])
    return start, np.asarray(matrix.rows, dtype=np.int32)[order], np.asarray(matrix.values, dtype=np.float64)[order]


def _highspy(c: Sequence[float], matrix: SparseMatrix, row_bounds: Bounds, col_bounds: Bounds, crossover: bool) -> LpSolution:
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
    h = highspy.Highs()  # type: ignore[no-untyped-call]
    h.setOptionValue("output_flag", False)
    h.setOptionValue("threads", 1)
    h.setOptionValue("solver", "ipm")  # punto interior: en la ground structure, mucho más rápido que el símplex
    h.setOptionValue("run_crossover", "on" if crossover else "off")
    h.passModel(lp)
    h.run()
    model = h.getModelStatus()
    statuses = {highspy.HighsModelStatus.kOptimal: OPTIMAL, highspy.HighsModelStatus.kInfeasible: INFEASIBLE,
                highspy.HighsModelStatus.kUnbounded: UNBOUNDED, highspy.HighsModelStatus.kUnboundedOrInfeasible: INFEASIBLE}
    status = statuses.get(model, ERROR)
    if status != OPTIMAL:
        return LpSolution(status, (), math.nan, ())
    solution = h.getSolution()
    return LpSolution(OPTIMAL, tuple(solution.col_value), float(h.getInfo().objective_function_value), tuple(solution.row_dual))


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
