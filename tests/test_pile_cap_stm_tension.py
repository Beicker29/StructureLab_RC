"""El STM del cabezal con la columna en tracción (D-210): las esquinas traccionadas en la línea de pasadores, el nudo elevado
con la capa intermedia, la zona nodal extendida del pasador, la malla superior y los motivos cuando no hay solución.
Oráculo: tests/oracles/derive_pile_cap_column_points.py."""

import importlib
import json
import math
import os
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from frozen_examples import frozen

from structurelab_rc.codes.registry import PROFILES
from structurelab_rc.domain.basis import Basis
from structurelab_rc.domain.check import Check
from structurelab_rc.domain.development import DevelopmentLength
from structurelab_rc.domain.footing.detailing import footing_runs
from structurelab_rc.domain.footing.mesh import mat_rows, mat_stack
from structurelab_rc.domain.pile_cap import column_entry
from structurelab_rc.domain.pile_cap.checks import cap_analysis, pile_cap_checks
from structurelab_rc.domain.pile_cap.column_entry import column_bar_line, enter
from structurelab_rc.domain.pile_cap.stm import _proposal_checks
from structurelab_rc.domain.status import Status
from structurelab_rc.domain.strut_and_tie.checks import tie_development
from structurelab_rc.domain.strut_and_tie.details import TieBars
from structurelab_rc.model.loader import ProjectLoadError, validate_input
from structurelab_rc.model.project import Project
from structurelab_rc.setup import load_engine

ORACLE = json.loads((Path(__file__).parent / "oracles" / "mechanics" / "pile_cap_column_points.json").read_text(encoding="utf-8"))
SPECS = {spec.designation: spec for spec in load_engine().bars}
KN = 1e3
stm_module: Any = importlib.import_module("structurelab_rc.domain.pile_cap.stm")
solid_checks_module: Any = importlib.import_module("structurelab_rc.domain.strut_and_tie.solid_checks")


def _line(cx: float, cy: float) -> tuple[float, float]:
    offset = ORACLE["cover"] + ORACLE["tie"] + ORACLE["db"] / 2
    return cx / 2 - offset, cy / 2 - offset


def _same(entry: column_entry.ColumnEntry, row: dict[str, Any], load: float) -> None:
    assert sorted(entry.moved) == row["moved"]
    for mine, theirs in zip(entry.points, row["points"], strict=True):
        assert mine == pytest.approx(theirs, abs=1e-9)
    assert [-force / KN for force in entry.forces] == pytest.approx(row["forces"], abs=1e-6 * load)


# --- Entrada de la columna ---


def test_the_uniaxial_entry_matches_the_oracle() -> None:
    """Sin tracción, ±c/4 (sin cambio); con tracción, solo las esquinas traccionadas van a la línea de pasadores."""
    for column in ORACLE["columns"]:
        c, load = column["c"], column["N"]
        for row in column["rows"]:
            entry = enter((c, c), _line(c, c), (load * KN, load * KN * row["e"], 0.0))
            _same(entry, row, load)
            assert bool(entry.moved) is (row["e"] > column["threshold"])


def test_the_biaxial_entry_matches_the_oracle_and_keeps_the_equilibrium() -> None:
    for row in ORACLE["biaxial"]:
        size, load = (row["cx"], row["cy"]), row["N"] * KN
        entry = enter(size, _line(*size), (load, load * row["ex"], load * row["ey"]))
        _same(entry, row, row["N"])
        assert -math.fsum(entry.forces) == pytest.approx(load)
        assert -math.fsum(f * p[0] for f, p in zip(entry.forces, entry.points, strict=True)) == pytest.approx(load * row["ex"])
        assert -math.fsum(f * p[1] for f, p in zip(entry.forces, entry.points, strict=True)) == pytest.approx(load * row["ey"])


def test_the_tension_is_never_below_the_compression_block() -> None:
    for column in ORACLE["columns"]:
        for row in column["rows"]:
            assert row["tension"] >= row["tension_block"]


def test_a_column_in_net_tension_reports_why() -> None:
    """Precisión b de D-210: con tracción neta tira también el punto central, donde no hay barras."""
    entry = enter((700.0, 700.0), _line(700.0, 700.0), (-200.0 * KN, 0.0, 0.0))
    assert entry.problem and "punto central" in entry.problem
    assert enter((700.0, 700.0), _line(700.0, 700.0), (1450.0 * KN, 0.0, 0.0)).problem == ""


def test_a_moved_corner_that_ends_in_compression_is_a_question_not_a_fail() -> None:
    """Precisión a de D-210: ocurre solo en columnas alargadas y con e/c > 1.3 (oráculo); se reporta, no se verifica."""
    square, _, long = ORACLE["search"]
    assert square["moved_corner_compressed"] == 0
    assert long["moved_corner_compressed"] > 0 and long["from_e_over_c"] > 1.3 and long["worst_share"] < 0.01
    size, load = (long["cx"], long["cy"]), 1000.0 * KN
    entry = enter(size, _line(*size), (load, load * 1.3125 * size[0], load * 1.5 * size[1]))
    assert "termina comprimida" in entry.problem


# --- Recubrimiento de la columna y línea de pasadores ---


@pytest.mark.parametrize("profile", ["aci-318-25", "nsr-10"])
def test_the_dowel_line_adds_the_tie_to_the_cover(profile: str) -> None:
    """columns[].cover se mide hasta el estribo; sin él, el mínimo del perfil (40 mm) con aviso. El estribo es el mínimo del
    perfil para esa barra: #3 hasta #10 y #4 para las mayores."""
    detailing = PROFILES[profile].detailing
    assert detailing.column_min_cover() == 40.0
    assert [detailing.min_column_tie(SPECS[name].diameter_mm) for name in ("#6", "#10", "#11")] == ["#3", "#3", "#4"]
    tie, db = SPECS["#3"].diameter_mm, SPECS["#9"].diameter_mm
    line, notice = column_bar_line(detailing, load_engine().bars, (700.0, 500.0), None, "#9")
    assert line == pytest.approx((350.0 - 40.0 - tie - db / 2, 250.0 - 40.0 - tie - db / 2))
    assert "40 mm" in notice
    line, notice = column_bar_line(detailing, load_engine().bars, (700.0, 500.0), 55.0, "#9")
    assert line[0] == pytest.approx(350.0 - 55.0 - tie - db / 2)
    assert notice == ""


def _project(profile: str = "aci_318_25") -> dict[str, Any]:
    data: dict[str, Any] = json.loads(frozen(profile, "cabezales", "cabezal_stm_escenarios.json").read_text(encoding="utf-8"))
    return data


def test_the_column_cover_is_an_optional_input() -> None:
    data = _project()
    assert validate_input(data, Project).pile_caps[0].columns[0].cover is None
    data["pile_caps"][0]["columns"][0]["cover"] = 50.0
    assert validate_input(data, Project).pile_caps[0].columns[0].cover == 50.0
    data["pile_caps"][0]["columns"][0]["cover"] = -1.0
    with pytest.raises(ProjectLoadError):
        validate_input(data, Project)


# --- Anclaje del pasador: la zona nodal extendida ---


def test_the_reach_of_an_axis_inside_a_strut() -> None:
    """Un eje que sale del extremo de una biela de ancho w a un ángulo θ deja su prisma a w/(2·senθ), sin pasar de su largo."""
    for degrees in (20.0, 30.0, 60.0):
        theta = math.radians(degrees)
        strut = (math.sin(theta), 0.0, math.cos(theta))
        assert solid_checks_module._prism_reach((0.0, 0.0, 1.0), strut, 150.0, 5000.0) == pytest.approx(75.0 / math.sin(theta))
    assert solid_checks_module._prism_reach((0.0, 0.0, 1.0), (0.0, 0.0, 1.0), 150.0, 900.0) == pytest.approx(900.0)
    assert solid_checks_module._prism_reach((0.0, 0.0, 1.0), (0.0, 0.6, -0.8), 150.0, 900.0) == 0.0


# --- El modelo completo ---


def _solve(data: dict[str, Any], height: float, column: float) -> tuple[Any, Any, Any, list[Any]]:
    cap = data["pile_caps"][0]
    cap["h"] = height
    cap["columns"][0].update(cx=column, cy=column)
    project = validate_input(data, Project)
    basis = Basis(PROFILES[project.profile], project.materials, load_engine().bars, project.seismic.level)
    assert project.pile_soil is not None
    analysis = cap_analysis(basis, project.pile_caps[0], project.pile_soil)
    return basis, project.pile_caps[0], analysis, pile_cap_checks(basis, project.pile_caps[0], project.pile_soil, analysis)


@pytest.fixture(scope="module")
def raised() -> tuple[Any, Any, Any, list[Any]]:
    """La columna de 700 con el sismo completo y h = 1500 (la meta de D-210)."""
    return _solve(_project(), 1500.0, 700.0)


def test_the_full_seismic_case_passes_with_the_middle_layer(raised: tuple[Any, Any, Any, list[Any]]) -> None:
    _, _, analysis, checks = raised
    model = analysis.stm
    assert [check for check in checks if check.status is not Status.PASS] == []
    assert model.tension == ("1.2D+L+EX", "1.2D+L-EX", "0.9D+EX", "0.9D-EX")
    assert not any("estabilidad" in warning for warning in model.warnings)  # las cargas cierran el equilibrio


def test_every_horizontal_tie_lies_in_a_layer_with_its_bars(raised: tuple[Any, Any, Any, list[Any]]) -> None:
    """Ningún tirante horizontal fuera de las capas; en la intermedia, solo en x o en y; el pasador, por encima de ella."""
    _, _, analysis, _ = raised
    model = analysis.stm
    layer = model.reinforcement.middle.level
    seen = set()
    for scenario in model.scenarios:
        largest = max(abs(force) for member in scenario.layout.members for force in member.forces)
        for member in scenario.layout.members:
            if max(member.forces) <= 1e-6 * largest:
                continue
            a, b = (scenario.layout.nodes[node] for node in member.nodes)
            if abs(a[2] - b[2]) > 1.0:
                assert min(a[2], b[2]) >= layer - 1e-3
                continue
            near = min((*model.levels, layer), key=lambda z: abs(z - a[2]))
            assert abs(a[2] - near) < 1e-3 and abs(b[2] - near) < 1e-3
            seen.add(near)
            if near == layer:
                assert min(abs(a[0] - b[0]), abs(a[1] - b[1])) < 1e-3
    assert layer in seen
    assert all(band.offset < 1e-3 and band.area >= band.required and band.fits for band in model.reinforcement.bands)
    assert {band.level for band in model.reinforcement.middle.bands} == {0, 1}


def test_the_layer_level_is_the_hook_plus_its_development(raised: tuple[Any, Any, Any, list[Any]]) -> None:
    """D-213: el gancho de las barras de la columna se apoya sobre la pila inferior."""
    basis, _, analysis, _ = raised
    model = analysis.stm
    assert model.reinforcement.middle.level == pytest.approx(_least_level(basis, model), abs=1e-5)


def _least_level(basis: Any, model: Any) -> float:
    """z_min (D-210, D-213): la cota del gancho, sobre la pila inferior, más el mayor ℓdh de las barras que toman la tracción."""
    foot = mat_stack(model.cap.bottom, basis.bars, model.cap.bottom_cover).top
    lengths = []
    for item in model.cap.columns[0].starters:
        if item.tension:
            found = tie_development(basis, TieBars(item.designation, 1, model.cap.bottom_cover, end=item.end, cover=model.cap.cover),
                                    SPECS[item.designation])
            assert isinstance(found, DevelopmentLength)
            lengths.append(found.length)
    return foot + max(lengths)


def test_the_layer_is_detailed_and_drawn(raised: tuple[Any, Any, Any, list[Any]]) -> None:
    basis, _, analysis, _ = raised
    designed = analysis.stm.cap
    runs = [run for run in footing_runs(basis, designed, None) if run.group.startswith("franja intermedia")]
    assert len(runs) == len(designed.middle.bands)
    for run, band in zip(runs, designed.middle.bands, strict=True):
        offset = SPECS[band.designation].diameter_mm / 2 * (1 if band.level else -1)
        assert run.placement is not None
        assert run.placement.level == pytest.approx(designed.middle.level + offset)
        assert (run.designation, run.count) == (band.designation, band.count)


def test_the_top_mesh_takes_the_negative_moment_without_counting_steel_twice(raised: tuple[Any, Any, Any, list[Any]]) -> None:
    """La malla superior cubre lo que las franjas superiores no: As de la malla fuera de ellas + Σ As·cos²θ."""
    basis, _, analysis, checks = raised
    top = analysis.stm.cap.top
    rows = mat_rows(analysis.stm.cap, top, basis.bars)
    for direction, row in rows.items():
        axis = 0.0 if direction == "x" else math.pi / 2
        bands = sum(band.count * SPECS[band.designation].area_mm2 * math.cos(band.angle - axis) ** 2 for band in top.bands)
        assert row.area == pytest.approx(len(row.positions) * row.bar_area + bands)
    negative = [check for check in checks if check.name.startswith("Flexion malla superior")]
    assert negative and all(check.demand <= check.capacity for check in negative)


def test_a_tie_away_from_its_layer_fails(raised: tuple[Any, Any, Any, list[Any]]) -> None:
    """Protección general de D-210: el eje del refuerzo es el del tirante (ACI 23.8.1, NSR-10 C-A.4.2)."""
    _, cap, analysis, _ = raised
    proposal = analysis.stm.reinforcement
    assert _proposal_checks(cap, proposal) == []
    moved = replace(proposal, bands=(replace(proposal.bands[0], offset=268.0), *proposal.bands[1:]))
    (check,) = _proposal_checks(cap, moved)
    assert check.status is Status.FAIL and "268 mm" in check.note


def _attempts(monkeypatch: pytest.MonkeyPatch, passes_at: float | None) -> tuple[Any, list[float | None]]:
    """cap_stm con cada intento simulado: sin capa falla el angulo; con ella, cumple solo en la subida passes_at (mm)."""
    data = _project()
    project = validate_input(data, Project)
    basis = Basis(PROFILES[project.profile], project.materials, load_engine().bars, project.seismic.level)
    assert project.pile_soil is not None
    cap = project.pile_caps[0]
    analysis = cap_analysis(basis, cap, project.pile_soil)
    seen: list[float | None] = []

    def attempt(_basis: Any, _cap: Any, _analysis: Any, _strength: Any, given: Any) -> Any:
        rise = given[1]
        seen.append(rise)
        status = Status.PASS if rise is not None and rise == passes_at else Status.FAIL
        checks = (Check(stm_module.CAP_STM, Status.PASS, note="n"), Check("Angulo biela-tirante", status))
        return stm_module.CapStm(status, checks, tension=("1.2D+L+EX",), layer=None if rise is None else 360.0 + rise)

    monkeypatch.setattr(stm_module, "_settled", attempt)
    return stm_module.cap_stm(basis, cap, analysis), seen


def test_the_layer_rises_in_steps_until_a_level_passes(monkeypatch: pytest.MonkeyPatch) -> None:
    """z_min es un mínimo (decisión del usuario, D-210): se prueba ahí y, si no cumple, se sube cada 50 mm hasta que cumpla."""
    built, seen = _attempts(monkeypatch, 100.0)
    assert built.status is Status.PASS and built.layer == 460.0
    assert seen == [None, 0.0, 50.0, 100.0]


def test_the_layer_search_ends_and_reports_the_levels_tried(monkeypatch: pytest.MonkeyPatch) -> None:
    """Con las barras de la columna y, como falla el ángulo, otra vez con pasadores que toman toda la tracción (D-213)."""
    built, seen = _attempts(monkeypatch, None)
    levels = [0.0, 50.0, 100.0, 150.0, 200.0, 250.0]
    assert seen == [None, *levels, *levels]
    assert built.status is Status.FAIL and built.layer is None
    assert "Con la capa intermedia tampoco cumple: Angulo biela-tirante (1)" in built.checks[0].note
    assert built.checks[0].note.count("entre 360 y 610 mm") == 2
    assert "Con pasadores que toman toda la tracción tampoco: Angulo biela-tirante (1)" in built.checks[0].note


@pytest.mark.parametrize("profile", ["aci_318_25", "nsr_10"])
def test_small_dowels_pass_with_the_layer_above_its_minimum(profile: str) -> None:
    """Con 14 #5 declarados, además de las barras de la columna (D-213), el modelo no cumple en z_min; más arriba sí, con las barras
    todavía ancladas."""
    data = _project(profile)
    data["pile_caps"][0]["columns"][0]["dowels"] = {"designation": "#5", "count": 14, "end": "hook90"}
    basis, _, analysis, checks = _solve(data, 1350.0, 700.0)
    model = analysis.stm
    assert [check for check in checks if check.status is not Status.PASS] == []
    assert model.reinforcement.middle.level > _least_level(basis, model) + 1.0


@pytest.mark.skipif(not os.environ.get("STRUCTURELAB_SLOW"), reason="columna de 500, dos minutos: con STRUCTURELAB_SLOW=1")
def test_a_small_column_passes_with_the_layer_well_above_its_minimum() -> None:
    """La columna de 500 con h = 1200 no cumple con la capa en z_min (el lazo pasador–biela no llega a 25°), pero sí 150 mm más
    arriba (una sola altura, precisión d de D-210)."""
    basis, _, analysis, checks = _solve(_project(), 1200.0, 500.0)
    assert [check for check in checks if check.status is not Status.PASS] == []
    assert analysis.stm.reinforcement.middle.level > _least_level(basis, analysis.stm) + 1.0


def test_the_layer_is_not_tried_when_the_struts_do_not_resist() -> None:
    """En NSR-10 con h = 1200 falla la resistencia de las bielas, que la capa no cambia en ningún nivel (medido, D-210)."""
    _, _, analysis, _ = _solve(_project("nsr_10"), 1200.0, 700.0)
    model = analysis.stm
    assert model.status is Status.FAIL and model.reinforcement.middle is None
    assert any(check.name == "Biela" and check.status is Status.FAIL for check in model.checks)
    assert "capa intermedia" not in model.checks[0].note
