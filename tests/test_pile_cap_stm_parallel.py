"""El reparto del STM del cabezal (D-214): la memoria de los escenarios ya resueltos, los escenarios entre procesos, las
candidatas del diseño que se detienen cuando ya no pueden ganar y los procesos por omisión. Nada de esto cambia el resultado."""

import json
from collections.abc import Generator, Sequence
from concurrent.futures import CancelledError
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from dying_worker import dying
from frozen_examples import frozen

from structurelab_rc import cli, engine
from structurelab_rc.codes.registry import PROFILES
from structurelab_rc.design.pile_cap import search, stm_search
from structurelab_rc.design.pile_cap.stm_pool import LayoutPool, LayoutRunner
from structurelab_rc.domain.basis import Basis
from structurelab_rc.domain.pile_cap.checks import cap_analysis
from structurelab_rc.domain.pile_cap.layouts import Layouts, LayoutTask, ProcessDied
from structurelab_rc.domain.pile_cap.loads import analyze
from structurelab_rc.domain.pile_cap.stm import CapStm, solve_layout, solve_layouts
from structurelab_rc.domain.status import Status
from structurelab_rc.mechanics.stm.geometry import TIME_NOTICE
from structurelab_rc.model.loader import validate_input
from structurelab_rc.model.pile_cap_design import PileCapDesignProject
from structurelab_rc.model.project import Project
from structurelab_rc.setup import load_engine

BARS = load_engine().bars


def _parts(profile: str = "aci_318_25") -> tuple[Basis, Any, Any]:
    """El cabezal por escenarios congelado, sin la optimización geométrica (más rápido; el reparto es el mismo)."""
    data = json.loads(frozen(profile, "cabezales", "cabezal_stm_escenarios.json").read_text(encoding="utf-8"))
    data["pile_caps"][0]["stm"]["geometry"] = False
    project = validate_input(data, Project)
    return Basis(PROFILES[project.profile], project.materials, BARS, project.seismic.level), project.pile_caps[0], project.pile_soil


def _tasks(basis: Basis, cap: Any, soil: Any) -> list[LayoutTask]:
    """Las tareas de la primera pasada del STM."""
    seen: list[LayoutTask] = []

    def record(given: Basis, tasks: Sequence[LayoutTask]) -> Generator[Any, None, None]:
        seen.extend(tasks)
        raise CancelledError
        yield

    with pytest.raises(CancelledError):
        cap_analysis(basis, cap, soil, record)
    return seen


# --- La memoria ---


def test_a_repeated_scenario_is_not_solved_again() -> None:
    basis, cap, soil = _parts()
    tasks = _tasks(basis, cap, soil)
    assert len(tasks) > 1
    runs: list[list[LayoutTask]] = []

    def run(given: Basis, own: Sequence[LayoutTask]) -> Generator[Any, None, None]:
        runs.append(list(own))
        yield from (object() for _ in own)

    layouts = Layouts(basis, run)
    first = list(layouts.solve(tasks))
    moved = replace(tasks[0], levels=(tasks[0].levels[0] + 1e-9, tasks[0].levels[1]))
    second = list(layouts.solve([tasks[1], moved, tasks[0]]))
    assert runs == [tasks, [moved]]  # solo se resuelve el que cambia, en su orden
    assert second[0] is first[1] and second[2] is first[0]
    assert all(second[1] is not item for item in first)


@pytest.mark.parametrize("change", ["cap", "factored", "levels", "row", "layer", "entries"])
def test_any_different_input_is_solved(change: str) -> None:
    basis, cap, soil = _parts()
    task = _tasks(basis, cap, soil)[0]
    other = {"cap": task.cap.model_copy(update={"cover": task.cap.cover + 1.0}),
             "factored": (replace(task.factored[0], load=task.factored[0].load + 1.0), *task.factored[1:]),
             "levels": (task.levels[0], task.levels[1] + 1.0), "row": task.row + "x", "layer": 500.0,
             "entries": (tuple(replace(entry, problem="x") for entry in task.entries[0]), *task.entries[1:])}[change]
    count = [0]

    def run(given: Basis, own: Sequence[LayoutTask]) -> Generator[Any, None, None]:
        for _ in own:
            count[0] += 1
            yield object()

    layouts = Layouts(basis, run)
    list(layouts.solve([task]))
    list(layouts.solve([replace(task, **{change: other})]))  # type: ignore[arg-type]
    assert count == [2]


def test_the_whole_model_solves_each_scenario_once() -> None:
    """El STM completo, con sus pasadas: ningún escenario se resuelve dos veces y el resultado es el de siempre."""
    basis, cap, soil = _parts()
    seen: list[LayoutTask] = []

    def run(given: Basis, own: Sequence[LayoutTask]) -> Generator[Any, None, None]:
        for task in own:
            seen.append(task)
            yield solve_layout(given, task)

    assert cap_analysis(basis, cap, soil, run) == cap_analysis(basis, cap, soil)
    assert len(seen) == len(set(seen))


# --- Entre procesos ---


@pytest.mark.parametrize("profile", ["aci_318_25", "nsr_10"])
def test_the_model_is_the_same_with_several_processes(profile: str) -> None:
    basis, cap, soil = _parts(profile)
    with LayoutPool(basis.profile.id, BARS, 2) as pool:
        parallel = cap_analysis(basis, cap, soil, pool.runner())
    serial = cap_analysis(basis, cap, soil)
    assert parallel.stm is not None and parallel.stm.has_model
    assert parallel == serial
    assert repr(parallel.stm) == repr(serial.stm)  # hasta el último dígito


def test_the_analysis_does_not_keep_the_layouts() -> None:
    basis, cap, soil = _parts()
    assert cap_analysis(basis, cap, soil).layouts is None


def test_a_stopped_runner_solves_nothing_more() -> None:
    basis, cap, soil = _parts()
    tasks = _tasks(basis, cap, soil)
    with LayoutPool(basis.profile.id, BARS, 1) as pool:
        runner = pool.runner()
        solving = runner(basis, tasks)
        next(solving)
        runner.stop()
        with pytest.raises(CancelledError):
            next(solving)
        with pytest.raises(CancelledError):
            next(runner(basis, tasks))
        assert next(pool.runner()(basis, tasks[:1])) == next(solve_layouts(basis, tasks[:1]))  # el grupo sigue sirviendo


def test_an_error_in_a_process_arrives_with_its_reason() -> None:
    basis, cap, soil = _parts()
    broken = replace(_tasks(basis, cap, soil)[0], levels=("a", "b"))  # type: ignore[arg-type]
    with LayoutPool(basis.profile.id, BARS, 2) as pool, pytest.raises(TypeError):
        next(pool.runner()(basis, [broken]))


# --- La muerte de un proceso ---


def test_a_dead_process_is_retried_once_in_a_new_one(tmp_path: Path) -> None:
    """Un proceso que muere (no una excepción): su escenario se resuelve en otro, con el mismo resultado, y queda anotado."""
    basis, cap, soil = _parts()
    tasks = _tasks(basis, cap, soil)
    deadly = [replace(tasks[0], row=dying(tasks[0].row, tmp_path, 1)), *tasks[1:]]
    with LayoutPool(basis.profile.id, BARS, 2) as pool:
        found = list(pool.runner()(basis, deadly))
        assert pool.deaths == 1 and "murió" in pool.notice
        assert LayoutPool(basis.profile.id, BARS, 2).notice == ""
    assert repr(found) == repr(list(solve_layouts(basis, tasks)))
    assert len(list(tmp_path.iterdir())) == 1


def test_a_process_that_dies_twice_ends_with_the_reason(tmp_path: Path) -> None:
    basis, cap, soil = _parts()
    task = _tasks(basis, cap, soil)[0]
    with LayoutPool(basis.profile.id, BARS, 2) as pool, pytest.raises(ProcessDied, match="dos veces"):
        list(pool.runner()(basis, [replace(task, row=dying(task.row, tmp_path, 9))]))
    assert len(list(tmp_path.iterdir())) == 2


def test_the_death_of_a_process_is_reported_in_the_result(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """La verificación avisa si un proceso murió y se repitió, y si muere dos veces termina BLOCKED con el motivo."""
    data = json.loads(frozen("aci_318_25", "cabezales", "cabezal_stm_escenarios.json").read_text(encoding="utf-8"))
    data["pile_caps"][0]["stm"]["geometry"] = False
    source = tmp_path / "proyecto.json"
    source.write_text(json.dumps(data), encoding="utf-8")
    original = LayoutRunner.__call__

    def deadly(times: int) -> Any:
        folder = tmp_path / str(times)
        folder.mkdir()

        def call(self: LayoutRunner, basis: Basis, tasks: Sequence[LayoutTask]) -> Any:
            return original(self, basis, [replace(task, row=dying(task.row, folder, times)) for task in tasks])
        return call

    monkeypatch.setattr(LayoutRunner, "__call__", deadly(1))
    _, checks, analyses, _ = engine._run(source, 2)
    stm = analyses[next(iter(analyses))].stm
    assert stm is not None and any("murió" in warning for warning in stm.warnings)
    monkeypatch.setattr(LayoutRunner, "__call__", deadly(9))
    _, checks, _, _ = engine._run(source, 2)
    assert len(checks) == 1 and checks[0].status is Status.BLOCKED and "dos veces" in checks[0].errors[0].message


# --- El tope de la optimización geométrica ---


def test_a_geometry_cut_by_the_clock_is_reported() -> None:
    """Si el tope corta la GO de algún escenario, aunque sea de un intento descartado, el resultado lo dice."""
    basis, cap, soil = _parts()

    def run(given: Basis, own: Sequence[LayoutTask]) -> Generator[Any, None, None]:
        for task in own:
            built = solve_layout(given, task)
            assert not isinstance(built, CapStm)
            yield *built[:3], [*built[3], f"{TIME_NOTICE} (1 s): se devuelve el mejor layout aceptado"]

    plain, cut = cap_analysis(basis, cap, soil).stm, cap_analysis(basis, cap, soil, run).stm
    assert plain is not None and plain.cut == 0 and not any("tope" in warning for warning in plain.warnings)
    assert cut is not None and cut.cut > 0 and f"{cut.cut} modelos" in cut.warnings[-1] and "stm.time_limit" in cut.warnings[-1]


# --- El diseño ---


def _context(**design: Any) -> search.Context:
    data: dict[str, Any] = json.loads(frozen("aci_318_25", "cabezales", "diseno_cabezal_columna.json").read_text(encoding="utf-8"))
    data["seismic"] = {"level": "ordinary", "justification": "Prueba: el STM en el sistema sismorresistente no esta implementado."}
    data["caps"] = data["caps"][:1]
    data["caps"][0]["column"]["bars"] = {"designation": "#8", "count": 8}
    data["pile_cap_design"] |= {"method": "stm", "stm": {"combinations": "joint", "geometry": False}, "fc_options": [28.0], "max_piles": 4,
                                "h_min": 900.0, "h_max": 1100.0, "h_step": 100.0, **design}
    project = PileCapDesignProject.model_validate(data)
    return search.Context(project, PROFILES[project.profile], BARS)


def test_the_design_is_the_same_with_several_processes() -> None:
    ctx = _context()
    serial, parallel = stm_search.design_caps(ctx, workers=1), stm_search.design_caps(ctx, workers=3)
    again = stm_search.design_caps(ctx, workers=3)
    assert search.summary(parallel) == search.summary(serial) == search.summary(again)
    assert parallel == serial == again
    report = parallel.caps[0].stm
    assert report is not None and parallel.caps[0].best is not None  # los registros: los que aún podían ganar a la ganadora final
    assert all(record.bound < parallel.caps[0].best.cost for record in report.records)


def test_the_records_do_not_depend_on_what_finished(monkeypatch: pytest.MonkeyPatch) -> None:
    """Una candidata que se adelantó y ya no puede ganar no entra a los registros, haya terminado o no antes de detenerla."""
    ctx = _context()

    def design(window: int) -> search.CapDesign:
        def start(candidate: search._Candidate) -> _Watched:
            return _Watched(_outcome(ctx, candidate, 1.02))  # terminan todas
        return stm_search._design_cap(ctx, ctx.project.caps[0], 28.0, (start, window), (lambda: 0.0, 1.0))

    assert design(1).stm == design(4).stm == design(50).stm


def test_the_design_warns_of_a_dead_process_and_of_a_cut_geometry() -> None:
    ctx = _context()

    def evaluate(own: search.Context, candidate: search._Candidate) -> Any:
        return replace(_outcome(own, candidate, 1.02), cut=2)

    result = stm_search.design_caps(ctx, evaluate=evaluate)
    assert any("stm.time_limit" in warning for warning in search.warnings(result))
    noted = replace(result, notices=("Un proceso murió",))
    assert "Un proceso murió" in search.warnings(noted)
    assert search.warnings(replace(stm_search.design_caps(ctx, evaluate=lambda own, item: _outcome(own, item, 1.02)))) == []


class _Watched:
    """Una candidata resuelta que recuerda si la detuvieron."""

    def __init__(self, outcome: Any) -> None:
        self.outcome, self.stopped = outcome, False

    def result(self) -> Any:
        return self.outcome

    def cancel(self) -> bool:
        self.stopped = True
        return True


def _outcome(ctx: search.Context, candidate: search._Candidate, factor: float) -> search.CapSolution:
    bound = search.lower_bound(ctx, candidate.arrangement, candidate.fc, candidate.h)
    return search.CapSolution(candidate.fc, candidate.arrangement, candidate.h, {"id": candidate.cap.id}, factor * bound, 0.0, 0.0, 0.0)


def test_a_candidate_that_cannot_win_is_stopped() -> None:
    """Al hallar una solución, las que se adelantaron y tienen la cota sobre su costo se detienen; las demás siguen."""
    ctx = _context()
    started: list[tuple[float, _Watched]] = []

    def start(candidate: search._Candidate) -> _Watched:
        bound = search.lower_bound(ctx, candidate.arrangement, candidate.fc, candidate.h)
        started.append((bound, _Watched(_outcome(ctx, candidate, 1.02))))
        return started[-1][1]

    design = stm_search._design_cap(ctx, ctx.project.caps[0], 28.0, (start, 50), (lambda: 0.0, 1.0))
    assert design.best is not None and design.stm is not None
    late = [item for bound, item in started if bound >= design.best.cost]
    assert late and all(item.stopped for item in late)
    assert not any(item.stopped for bound, item in started if bound < design.best.cost)
    alone = stm_search.design_caps(ctx, evaluate=lambda own, candidate: _outcome(own, candidate, 1.02)).caps[0]
    assert (design.best, design.stm) == (alone.best, alone.stm)


def test_an_error_in_a_candidate_stops_the_others() -> None:
    ctx = _context()
    others: list[_Watched] = []

    class Broken(_Watched):
        def result(self) -> Any:
            raise RuntimeError("motivo")

    def start(candidate: search._Candidate) -> _Watched:
        others.append(_Watched(None) if others else Broken(None))
        return others[-1]

    with pytest.raises(RuntimeError, match="motivo"):
        stm_search._design_cap(ctx, ctx.project.caps[0], 28.0, (start, 3), (lambda: 0.0, 1.0))
    assert len(others) == 3 and all(item.stopped for item in others[1:])


# --- Los procesos por omisión ---


def test_the_stm_uses_half_the_logical_cores_by_default(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(cli.os, "cpu_count", lambda: 16)
    assert cli._stm_workers(None) == 8
    assert cli._stm_workers(3) == 3
    for count in (1, None):
        monkeypatch.setattr(cli.os, "cpu_count", lambda count=count: count)
        assert cli._stm_workers(None) == 1


def test_analyze_is_unchanged() -> None:
    basis, cap, soil = _parts()
    assert replace(cap_analysis(basis, cap, soil), stm=None) == analyze(cap, soil, basis.profile.pile_cap.reaction_share)
