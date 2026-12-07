"""Reintento de HiGHS sin presolve cuando el LP termina en model_status Unknown (decisión del usuario, D-191).

En el LP linealizado de la SLP de la GO de Chan single_area (tests/fixtures/stm/highs_unknown_lp.json), el punto interior
con crossover y presolve termina en Unknown tras el postsolve; sin presolve, en Optimal. El reintento es uno solo, desde
un solver limpio, solo con Unknown, con lo que quede del tope de tiempo y aceptado solo si es Optimal dentro de las
tolerancias de factibilidad.
"""

import json
import logging
import math
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import highspy
import pytest

from structurelab_rc.mechanics.stm import solver
from structurelab_rc.mechanics.stm.ground import SparseMatrix

FIXTURE = Path(__file__).parent / "fixtures" / "stm" / "highs_unknown_lp.json"
S = highspy.HighsModelStatus


def _bounds(values: list[float | None], sign: float) -> list[float]:
    return [sign * math.inf if v is None else v for v in values]


def _captured() -> tuple[Any, ...]:
    data = json.loads(FIXTURE.read_text(encoding="utf-8"))
    matrix = SparseMatrix(tuple(data["rows"]), tuple(data["cols"]), tuple(data["values"]), tuple(data["shape"]))
    rows = (_bounds(data["row_lower"], -1.0), _bounds(data["row_upper"], 1.0))
    cols = (_bounds(data["col_lower"], -1.0), _bounds(data["col_upper"], 1.0))
    return data["c"], matrix, rows, cols


def test_the_captured_lp_is_solved() -> None:
    """El LP capturado da Optimal con objetivo 165.37438 (el de HiGHS sin presolve, del símplex y de scipy)."""
    c, matrix, rows, cols = _captured()
    solution = solver.solve_lp(c, matrix, rows, cols, backend="highspy")
    assert solution.status == solver.OPTIMAL
    assert solution.objective == pytest.approx(165.37438, rel=1e-6)


# --- HiGHS simulado ---


class _FakeHighs:
    """Un Highs que devuelve los estados de script en orden, uno por run(), y avanza el reloj simulado per_run segundos."""

    script: list[Any] = []
    instances: list["_FakeHighs"] = []
    clock = [0.0]
    per_run = 0.0
    primal_inf = 0.0

    def __init__(self) -> None:
        self.options: dict[str, Any] = {}
        self.status = S.kNotset
        _FakeHighs.instances.append(self)

    def setOptionValue(self, name: str, value: Any) -> None:  # noqa: N802
        self.options[name] = value

    def getOptionValue(self, name: str) -> tuple[Any, float]:  # noqa: N802
        return (highspy.HighsStatus.kOk, 1e-7)

    def passModel(self, lp: Any) -> None:  # noqa: N802
        self.lp = lp

    def run(self) -> None:
        _FakeHighs.clock[0] += _FakeHighs.per_run
        self.status = _FakeHighs.script.pop(0)

    def getModelStatus(self) -> Any:  # noqa: N802
        return self.status

    def modelStatusToString(self, status: Any) -> str:  # noqa: N802
        return str(status).rsplit(".k", 1)[-1]

    def getInfo(self) -> Any:  # noqa: N802
        return SimpleNamespace(objective_function_value=1.0, max_primal_infeasibility=_FakeHighs.primal_inf,
                               max_dual_infeasibility=0.0, primal_solution_status=2)

    def getSolution(self) -> Any:  # noqa: N802
        return SimpleNamespace(col_value=[1.0, 1.0], row_dual=[0.0])


@pytest.fixture
def fake(monkeypatch: pytest.MonkeyPatch) -> type[_FakeHighs]:
    _FakeHighs.script, _FakeHighs.instances, _FakeHighs.clock = [], [], [0.0]
    _FakeHighs.per_run, _FakeHighs.primal_inf = 0.0, 0.0
    monkeypatch.setattr(highspy, "Highs", _FakeHighs)
    monkeypatch.setattr(solver, "time", SimpleNamespace(monotonic=lambda: _FakeHighs.clock[0]))
    return _FakeHighs


def _solve(time_limit: float = math.inf) -> solver.LpSolution:
    matrix = SparseMatrix((0, 0), (0, 1), (1.0, 1.0), (1, 2))
    return solver.solve_lp((1.0, 1.0), matrix, ((2.0,), (2.0,)), ((0.0, 0.0), (math.inf, math.inf)), time_limit=time_limit)


def test_unknown_then_optimal_retries_once_without_presolve(fake: type[_FakeHighs], caplog: pytest.LogCaptureFixture) -> None:
    fake.script = [S.kUnknown, S.kOptimal]
    with caplog.at_level(logging.INFO, logger=solver.__name__):
        solution = _solve()
    assert solution.status == solver.OPTIMAL
    assert len(fake.instances) == 2
    assert "presolve" not in fake.instances[0].options
    assert fake.instances[1].options["presolve"] == "off"
    assert any("sin presolve" in record.getMessage() for record in caplog.records)


def test_unknown_twice_is_an_error_with_its_model_status(fake: type[_FakeHighs]) -> None:
    fake.script = [S.kUnknown, S.kUnknown]
    solution = _solve()
    assert solution.status == solver.ERROR
    assert len(fake.instances) == 2
    assert "Unknown" in solution.detail


def test_a_retry_out_of_tolerance_is_an_error(fake: type[_FakeHighs]) -> None:
    fake.script, fake.primal_inf = [S.kUnknown, S.kOptimal], 1e-3
    assert _solve().status == solver.ERROR


@pytest.mark.parametrize("status", [S.kTimeLimit, S.kIterationLimit, S.kInfeasible, S.kUnbounded, S.kUnboundedOrInfeasible])
def test_other_statuses_are_not_retried(fake: type[_FakeHighs], status: Any) -> None:
    fake.script = [status]
    solution = _solve(time_limit=10.0)
    assert solution.status != solver.OPTIMAL
    assert len(fake.instances) == 1


def test_the_retry_gets_only_the_remaining_time(fake: type[_FakeHighs]) -> None:
    """Tope de 10 s y una primera corrida de 4 s: el reintento recibe 6 s. Sin tiempo restante, error sin reintento."""
    fake.script, fake.per_run = [S.kUnknown, S.kOptimal], 4.0
    assert _solve(time_limit=10.0).status == solver.OPTIMAL
    assert fake.instances[0].options["time_limit"] == pytest.approx(10.0)
    assert fake.instances[1].options["time_limit"] == pytest.approx(6.0)
    fake.script, fake.instances, fake.per_run = [S.kUnknown, S.kOptimal], [], 12.0
    solution = _solve(time_limit=10.0)
    assert solution.status == solver.ERROR and len(fake.instances) == 1
    assert "Unknown" in solution.detail
