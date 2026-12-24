"""El armado que propone el STM del cabezal se puede construir (fase F8c, D-213): la pila de barras de cada cara, la d real,
las barras de la columna y los pasadores como dos grupos con una sola ubicación, la cabida de las patas y la convergencia de
esa ubicación. Oráculo: tests/oracles/derive_pile_cap_stack.py."""

import copy
import importlib
import json
import math
from pathlib import Path
from typing import Any

import pytest
from frozen_examples import frozen

from structurelab_rc.codes.registry import PROFILES
from structurelab_rc.design.pile_cap.stm import propose_dowels
from structurelab_rc.detailing.schedule import hook_length
from structurelab_rc.domain.basis import Basis
from structurelab_rc.domain.development import DevelopmentLength
from structurelab_rc.domain.footing.connection import DOWELS_ANCHORAGE, DOWELS_AREA
from structurelab_rc.domain.footing.detailing import bar_hook, footing_runs
from structurelab_rc.domain.footing.mesh import mat_rows, mat_stack
from structurelab_rc.domain.pile_cap.checks import cap_analysis, pile_cap_checks
from structurelab_rc.domain.pile_cap.flexure import flexure_checks
from structurelab_rc.domain.pile_cap.starters import centroid_line, leg_checks, place_starters
from structurelab_rc.domain.status import Status
from structurelab_rc.domain.strut_and_tie.checks import tie_development
from structurelab_rc.domain.strut_and_tie.details import TieBars
from structurelab_rc.domain.strut_and_tie.ends import HOOK_FIT
from structurelab_rc.engine import report_file
from structurelab_rc.model.footing import Band, BarSet, Dowels, Mat
from structurelab_rc.model.loader import ProjectLoadError, validate_input
from structurelab_rc.model.project import Project
from structurelab_rc.setup import load_engine

ORACLE = json.loads((Path(__file__).parent / "oracles" / "mechanics" / "pile_cap_stack.json").read_text(encoding="utf-8"))
BARS = load_engine().bars
SPECS = {spec.designation: spec for spec in BARS}
stm_module: Any = importlib.import_module("structurelab_rc.domain.pile_cap.stm")


def _data(profile: str = "aci_318_25", bars: tuple[str, int] | None = ("#8", 12), **column: Any) -> dict[str, Any]:
    data: dict[str, Any] = json.loads(frozen(profile, "cabezales", "cabezal_stm_escenarios.json").read_text(encoding="utf-8"))
    own = data["pile_caps"][0]["columns"][0]
    own.pop("dowels", None)
    own.pop("bars", None)
    if bars is not None:
        own["bars"] = {"designation": bars[0], "count": bars[1]}
    own.update(column)
    return data


def _parts(data: dict[str, Any]) -> tuple[Basis, Any, Any]:
    project = validate_input(data, Project)
    return Basis(PROFILES[project.profile], project.materials, BARS, project.seismic.level), project.pile_caps[0], project.pile_soil


def _oracle_cap(column: float = 700.0, bars: tuple[str, int] = ("#8", 12)) -> tuple[Basis, Any]:
    data = _data(bars=bars, cx=column, cy=column, cover=40.0)
    data["pile_caps"][0].update(lx=ORACLE["lx"], ly=ORACLE["lx"], h=ORACLE["h"], cover=ORACLE["cover"], bottom_cover=ORACLE["face"])
    basis, cap, _ = _parts(data)
    return basis, cap


def _band(item: list[Any]) -> Band:
    """La franja del oráculo (ángulo, nivel, barra, número, capas, la otra coordenada) con un eje de 1800 mm."""
    angle, level, name, count, layers, at = item
    turn = math.radians(angle)
    along = (900.0 * math.cos(turn), 900.0 * math.sin(turn))
    centre = (0.0, at) if angle == 0.0 else (at, 0.0) if angle == 90.0 else (0.0, 0.0)
    return Band(start=(centre[0] - along[0], centre[1] - along[1]), end=(centre[0] + along[0], centre[1] + along[1]),
                width=ORACLE["width"], designation=name, count=count, layers=layers, level=level, layer_spacing=ORACLE["gap"])


def _mat(case: dict[str, Any]) -> Mat:
    bar = BarSet(designation=case["mesh"], spacing=case["spacing"], end="hook90")
    return Mat(first="x", x=bar, y=bar, bands=tuple(_band(item) for item in case["bands"]))


# --- La pila y la d real ---


@pytest.mark.parametrize("name", list(ORACLE["stacks"]))
def test_the_stack_and_the_real_depth_match_the_oracle(name: str) -> None:
    case = ORACLE["stacks"][name]
    _, cap = _oracle_cap()
    mat = _mat(case)
    stack = mat_stack(mat, BARS, ORACLE["face"])
    assert stack.bands == pytest.approx(case["centres"])
    assert stack.rows == pytest.approx(case["rows"])
    assert stack.top == pytest.approx(case["top"])
    for direction, row in mat_rows(cap.model_copy(update={"bottom": mat}), mat, BARS).items():
        assert row.area == pytest.approx(case["depths"][direction]["As"])
        assert row.depth == pytest.approx(case["depths"][direction]["d"])
        assert row.bar_depth == pytest.approx(ORACLE["h"] - case["rows"][direction])


@pytest.mark.parametrize("name", list(ORACLE["stacks"]))
def test_bars_that_cross_never_share_a_level(name: str) -> None:
    """Las de la malla con las franjas y entre sí; dos franjas de un mismo nivel no se cruzan en planta (stm._levels, D-201)."""
    case = ORACLE["stacks"][name]
    mat = _mat(case)
    stack = mat_stack(mat, BARS, ORACLE["face"])
    items = [(angle, z, (layers * SPECS[bar].diameter_mm + (layers - 1) * ORACLE["gap"]) / 2)
             for (angle, _, bar, _, layers, _), z in zip(case["bands"], stack.bands, strict=True)]
    items += [(angle, stack.rows[axis], SPECS[case["mesh"]].diameter_mm / 2) for axis, angle in (("x", 0.0), ("y", 90.0))]
    given = [item[1] for item in case["bands"]] + [None, None]
    for index, (angle, z, half) in enumerate(items):
        for place, (other, level, size) in enumerate(items[index + 1:], start=index + 1):
            if given[index] is not None and given[index] == given[place]:
                continue
            turn = abs(angle - other) % 180.0
            if min(turn, 180.0 - turn) > 1.0:
                assert abs(z - level) >= half + size - 1e-6


# --- Los dos grupos: línea, centroide y pata ---


@pytest.mark.parametrize("case", ORACLE["starters"], ids=["700", "700 con pasadores", "500"])
def test_the_groups_match_the_oracle(case: dict[str, Any]) -> None:
    basis, cap = _oracle_cap(case["column"], tuple(case["bars"]))
    dowels = None if case["dowels"] is None else Dowels(designation=case["dowels"][0], count=case["dowels"][1], end="hook90")
    starters = place_starters(basis, cap, cap.columns[0], dowels)
    assert {item.group for item in starters} == set(case["groups"])
    for item in starters:
        expected = case["groups"][item.group]
        assert item.line == pytest.approx((expected["line"], expected["line"]))
        hook = bar_hook(basis, SPECS[item.designation].diameter_mm, item.end)
        assert hook is not None and hook_length(hook, SPECS[item.designation].diameter_mm) == expected["leg"]
        assert (item.leg, item.end) == (expected["towards"], "hook90")
        assert item.foot == mat_stack(cap.bottom, BARS, cap.bottom_cover).top
    assert centroid_line(basis, starters) == pytest.approx((case["centroid"], case["centroid"]))


def _narrow(side: float, column: float) -> tuple[Basis, Any, tuple[Any, ...]]:
    basis, cap = _oracle_cap()
    own = cap.columns[0].model_copy(update={"cx": column, "cy": column})
    cap = cap.model_copy(update={"lx": side, "ly": side, "columns": (own,)})
    return basis, cap, place_starters(basis, cap, own, None)


def test_a_leg_that_does_not_fit_changes_to_the_half_turn() -> None:
    """Columna de 500 en 1100 mm: la L de 400 no cabe hacia adentro (376) ni hacia afuera (287); la U de 300 sí."""
    basis, cap, (bar,) = _narrow(1100.0, 500.0)
    assert (bar.end, bar.leg) == ("hook180", "inward")
    placed = cap.model_copy(update={"columns": (cap.columns[0].model_copy(update={"starters": (bar,)}),)})
    assert all(check.status is Status.PASS for check in leg_checks(basis, placed))


def test_when_no_leg_fits_the_check_fails() -> None:
    basis, cap, (bar,) = _narrow(800.0, 300.0)
    assert bar.leg is None
    placed = cap.model_copy(update={"columns": (cap.columns[0].model_copy(update={"starters": (bar,)}),)})
    failed = [check for check in leg_checks(basis, placed) if check.status is Status.FAIL]
    assert [check.name for check in failed] == [HOOK_FIT] and "barras de la columna" in failed[0].note


# --- Cuándo hacen falta pasadores ---


def test_dowels_only_for_what_the_column_bars_do_not_cover() -> None:
    """Las barras de la columna cubren 0.005·Ag y la mitad de ellas el tirante; los pasadores, solo la diferencia."""
    basis, cap = _oracle_cap()
    column, bars = cap.columns[0], ["#5", "#6"]
    total = 12 * SPECS["#8"].area_mm2
    assert propose_dowels(basis, cap, column, 0.0, bars, credit=total) == (None, False)
    found, changed = propose_dowels(basis, cap, column, 500.0, bars, credit=total)
    assert changed and found is not None and found.count * SPECS[found.designation].area_mm2 >= 1000.0
    kept = column.model_copy(update={"dowels": Dowels(designation="#6", count=4, end="hook90")})
    assert propose_dowels(basis, cap, kept, 0.0, bars, credit=total) == (kept.dowels, False)  # los declarados se conservan


def test_without_column_bars_the_model_is_incomplete() -> None:
    basis, cap, soil = _parts(_data(bars=None))
    model = cap_analysis(basis, cap, soil).stm
    assert model is not None and model.status is Status.INCOMPLETE
    assert "columns[].bars" in model.checks[0].errors[0].message


def test_the_starters_are_not_an_input() -> None:
    starter = {"group": "column", "designation": "#8", "count": 12, "end": "hook90", "foot": 200.0, "line": [288.0, 288.0],
               "leg": "inward", "tension": True}
    with pytest.raises(ProjectLoadError, match="starters"):
        validate_input(_data(starters=[starter]), Project)


def test_the_catalog_has_the_column_bars() -> None:
    from structurelab_rc.domain.validation import validate_project

    data = _data(bars=("#99", 4))
    project = validate_input(data, Project)
    assert any("#99" in error.message for error in validate_project(project, BARS).errors)


# --- Convergencia de la ubicación ---


def test_a_location_that_does_not_settle_fails(monkeypatch: pytest.MonkeyPatch) -> None:
    """Nunca un PASS con dos ubicaciones: si la cota del gancho cambia en cada pasada, FAIL con el motivo."""
    basis, cap, soil = _parts(_data())
    plain = cap.model_copy(update={"method": "sections"})
    analysis = cap_analysis(basis, plain, soil)
    start = stm_module.initial_starters(basis, cap, False)
    passes = []

    def model(_basis: Any, given: Any, _analysis: Any, _strength: Any, _dowels: Any) -> Any:
        passes.append(1)
        foot = 240.0 + 10.0 * (len(passes) % 2)
        columns = tuple(column.model_copy(update={"starters": tuple(item.model_copy(update={"foot": foot}) for item in own)})
                        for column, own in zip(given.columns, start, strict=True))
        return stm_module.CapStm(Status.PASS, (), layout=object(), tension=("E",), cap=given.model_copy(update={"columns": columns}))

    monkeypatch.setattr(stm_module, "_cap_model", model)
    strength = stm_module.cap_strength(basis, cap)
    built = stm_module._settled(basis, cap, analysis, strength, (start, 0.0, 200.0))
    assert len(passes) == stm_module._LEVEL_PASSES
    assert built.status is Status.FAIL and "gancho" in built.checks[-1].note


# --- El cabezal completo: una sola ubicación ---


def _solved(profile: str, height: float, **data_changes: Any) -> tuple[Any, Any, Any, list[Any]]:
    data = _data(profile, cx=700.0, cy=700.0, cover=40.0, **data_changes)
    data["pile_caps"][0]["h"] = height
    basis, cap, soil = _parts(data)
    analysis = cap_analysis(basis, cap, soil)
    return basis, cap, analysis, pile_cap_checks(basis, cap, soil, analysis)


@pytest.fixture(scope="module", params=["aci_318_25", "nsr_10"])
def solved(request: pytest.FixtureRequest) -> tuple[Any, Any, Any, list[Any]]:
    """La columna de 700 con 12 #8, el sismo completo y h = 1500."""
    return _solved(request.param, 1500.0)


def test_the_column_bars_suffice_without_dowels(solved: tuple[Any, Any, Any, list[Any]]) -> None:
    _, _, analysis, checks = solved
    assert [check for check in checks if check.status is not Status.PASS] == []
    (column,) = analysis.stm.cap.columns
    assert column.dowels is None
    assert [(item.group, item.designation, item.count, item.tension) for item in column.starters] == [("column", "#8", 12, True)]


def _same_location(basis: Any, analysis: Any, checks: list[Any]) -> None:
    """Cota, línea y pata de cada grupo, iguales en el modelo, los anclajes y el despiece. Con las patas en dos niveles, el anclaje se
    mide desde el más alto (seat, D-221)."""
    model = analysis.stm
    designed = model.cap
    (column,) = designed.columns
    foot = mat_stack(designed.bottom, basis.bars, designed.bottom_cover).top
    assert all(item.foot == pytest.approx(foot, abs=1e-9) for item in column.starters)
    carrying = [item for item in column.starters if item.tension]
    line = centroid_line(basis, column.starters)
    corners = {(round(abs(x), 6), round(abs(y), 6)) for scenario in model.scenarios for x, y, z in scenario.layout.nodes
               if abs(z - model.levels[1]) < 1e-6}
    assert any(abs(x - line[0]) < 1e-5 for x, _ in corners)  # el nudo traccionado del modelo
    lengths = []
    for item in carrying:
        found = tie_development(basis, TieBars(item.designation, 1, designed.bottom_cover, end=item.end, cover=designed.cover),
                                SPECS[item.designation])
        assert isinstance(found, DevelopmentLength)
        lengths.append(found.length)
    seats = {item.seat for item in column.starters}
    assert seats == {foot + item.rise for item in column.starters} and len(seats) == 1
    rise = model.layer - seats.pop() - max(lengths)
    assert rise == pytest.approx(50.0 * round(rise / 50.0), abs=1e-5) and 0.0 <= round(rise) <= 250.0
    ties = [ties[item.bar] for item in model.reinforcement.verticals if item.source == "column"
            for ties in (model.reinforcement.scenario_ties[item.scenario],)]
    assert ties
    for tie in ties:
        groups = (tie, *tie.extra)
        assert [(own.designation, own.count, own.end, own.low) for own in groups] == [
            (item.designation, item.count // 2, item.end, item.seat) for item in carrying]
    runs = [run for run in footing_runs(basis, designed, None) if run.placement is not None and run.placement.along == "z"]
    assert [(run.group, run.designation, run.count) for run in runs] == [
        ({"column": "barras de la columna", "dowels": "pasadores"}[item.group], item.designation, item.count) for item in column.starters]
    for run, item in zip(runs, column.starters, strict=True):
        assert run.placement is not None
        assert run.placement.span[0] == pytest.approx(item.foot) and run.placement.cross == item.line
        assert run.placement.outward is (item.leg == "outward")
    anchorage = [check for check in checks if check.name == DOWELS_ANCHORAGE]
    assert [check.capacity for check in anchorage] == pytest.approx([designed.h - item.seat for item in column.starters])
    (area,) = [check for check in checks if check.name == DOWELS_AREA]
    assert area.capacity == pytest.approx(sum(item.count * SPECS[item.designation].area_mm2 for item in column.starters))


def test_every_part_uses_the_same_location(solved: tuple[Any, Any, Any, list[Any]]) -> None:
    basis, _, analysis, checks = solved
    _same_location(basis, analysis, checks)


def test_the_bands_and_the_mesh_are_detailed_where_the_model_puts_them(solved: tuple[Any, Any, Any, list[Any]]) -> None:
    basis, _, analysis, _ = solved
    designed = analysis.stm.cap
    proposed = [band.depth for band in analysis.stm.reinforcement.bands if band.face == "inferior"]
    stack = mat_stack(designed.bottom, basis.bars, designed.bottom_cover)
    assert stack.bands == pytest.approx(proposed)
    levels = {run.group: run.placement.level for run in footing_runs(basis, designed, None) if run.placement is not None}
    for number, z in enumerate(proposed, start=1):  # una corrida por cada largo de sus barras (D-222)
        own = [level for group, level in levels.items() if group.split(" (")[0] == f"franja inferior {number}"]
        assert own and own == pytest.approx([z] * len(own))
    for direction in ("x", "y"):
        assert levels[f"malla inferior {direction}"] == pytest.approx(stack.rows[direction])


def test_when_the_column_bars_do_not_develop_the_dowels_take_the_tension() -> None:
    """ACI con h = 1200 y 8 #10: no se anclan en ningún nivel (las 12 #8 sí, D-215); los pasadores toman toda la tracción y las
    barras de la columna siguen entrando con su gancho. Con las dos capas de franjas de D-221 dejó de cumplir, porque un tirante de la
    capa intermedia terminaba donde ninguna barra se ancla; con los nudos donde sí (D-225), cumple."""
    basis, _, analysis, checks = _solved("aci_318_25", 1200.0, bars=("#10", 8))
    assert [check for check in checks if check.status is not Status.PASS] == []
    column, dowels = analysis.stm.cap.columns[0].starters
    assert (column.group, column.tension, dowels.group, dowels.tension) == ("column", False, "dowels", True)
    assert dowels.line == pytest.approx((275.0, 275.0))
    _same_location(basis, analysis, checks)


def test_few_column_bars_get_dowels_for_the_missing_area(tmp_path: Path) -> None:
    """Con 4 #8 (2040 mm²) falta área para 0.005·Ag (2450 mm²): los dos grupos toman la tracción, en su
    centroide, y salen con su rótulo en todas las partes."""
    data = _data(bars=("#8", 4), cx=700.0, cy=700.0, cover=40.0)
    data["pile_caps"][0]["h"] = 1500.0
    data |= {"detailing": {"stock_length_mm": 12000.0}, "drawing": {"scale": 50.0}}
    path = tmp_path / "caso.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    report_file(path, tmp_path / "salida")
    results = json.loads((tmp_path / "salida" / "resultado.json").read_text(encoding="utf-8"))
    cap = results["pile_caps"][0]
    starters = cap["geometry [mm]"]["columns"][0]["starters"]
    assert [item["group"] for item in starters] == ["column", "dowels"] and all(item["tension"] for item in starters)
    assert starters[0]["foot"] == starters[1]["foot"]
    rows = {row["group"]: row for row in cap["detailing"]["rows"]}
    assert rows["barras de la columna"]["count"] == 4 and rows["pasadores"]["count"] == starters[1]["count"]
    drawing = json.dumps(json.loads((tmp_path / "salida" / "salida_drawing.json").read_text(encoding="utf-8")), ensure_ascii=False)
    assert "4#8 barras de la columna" in drawing and f"{starters[1]['count']}{starters[1]['designation']} pasadores" in drawing
    memory = next((tmp_path / "salida").glob("*.txt")).read_text(encoding="utf-8")
    assert "barras de la columna" in memory and f"{starters[0]['foot']:.0f} mm" in memory


# --- Lo que no cambia ---


def test_a_cap_by_sections_keeps_its_rows_and_its_dowels() -> None:
    data = json.loads(frozen("aci_318_25", "cabezales", "cabezal_columna.json").read_text(encoding="utf-8"))
    basis, cap, _ = _parts(copy.deepcopy(data))
    first, second = SPECS[cap.bottom.x.designation].diameter_mm, SPECS[cap.bottom.y.designation].diameter_mm
    if cap.bottom.first == "y":
        first, second = second, first
    rows = mat_rows(cap, cap.bottom, BARS)
    other = "y" if cap.bottom.first == "x" else "x"
    assert rows[cap.bottom.first].depth == cap.h - (cap.bottom_cover + first / 2)
    assert rows[other].depth == cap.h - (cap.bottom_cover + first + second / 2)
    assert all(row.bar_depth == row.depth for row in rows.values())
    (run,) = [run for run in footing_runs(basis, cap, None) if run.placement is not None and run.placement.along == "z"]
    assert run.group == "pasadores" and run.placement is not None and not run.placement.outward
    assert run.placement.cross == (cap.columns[0].cx / 2 - cap.cover, cap.columns[0].cy / 2 - cap.cover)


# --- Un paquete de franjas más alto que el cabezal ---


def test_a_stack_taller_than_the_cap_fails_instead_of_stopping() -> None:
    """Con un solo modelo para todas las combinaciones el STM puede proponer más niveles de franjas de los que caben (medido: 1980 mm
    en un cabezal de 1100): FAIL con el motivo, sin detener el cálculo (D-216)."""
    basis, cap, soil = _parts(_data())
    analysis = cap_analysis(basis, cap.model_copy(update={"method": "sections"}), soil)
    bars = BarSet(designation="#5", spacing=300.0, end="straight")
    bands = tuple(Band(designation="#10", count=2, width=300.0, start=(-900.0, 0.0), end=(900.0, 0.0), level=level)
                  for level in range(60))
    tall = cap.model_copy(update={"top": Mat(first="x", x=bars, y=bars, bands=bands)})
    flexure = [check for check in flexure_checks(basis, tall, analysis) if check.name == "Flexion malla superior (barras x)"]
    assert flexure and all(check.status is Status.FAIL for check in flexure)
    sections = tall.model_copy(update={"method": "sections"})
    assert Status.FAIL in {check.status for check in pile_cap_checks(basis, sections, soil, analysis)}
    (check,) = stm_module._stack_checks(basis, tall)
    assert check.status is Status.FAIL and "superior" in check.note and "60 niveles" in check.note
    assert check.demand > check.capacity == pytest.approx(cap.h - cap.bottom_cover)
    assert stm_module._stack_checks(basis, cap) == []
