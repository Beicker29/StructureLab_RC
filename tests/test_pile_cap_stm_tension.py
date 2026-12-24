"""El STM del cabezal con la columna en tracción: la entrada por el bloque de compresión (D-215), el nudo elevado con la capa
intermedia (D-210), la zona nodal extendida del pasador, la malla superior y los motivos cuando no hay solución.
Oráculo: tests/oracles/derive_pile_cap_column_block.py."""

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

ORACLE = json.loads((Path(__file__).parent / "oracles" / "mechanics" / "pile_cap_column_block.json").read_text(encoding="utf-8"))
SPECS = {spec.designation: spec for spec in load_engine().bars}
KN = 1e3
stm_module: Any = importlib.import_module("structurelab_rc.domain.pile_cap.stm")
solid_checks_module: Any = importlib.import_module("structurelab_rc.domain.strut_and_tie.solid_checks")


# --- Entrada de la columna (D-215) ---


def _entry(case: dict[str, Any], shear: tuple[float, float] = (0.0, 0.0)) -> column_entry.ColumnEntry:
    return enter(tuple(case["size"]), tuple(case["line"]), (*case["load"], *shear), case["limit"])


@pytest.mark.parametrize("case", ORACLE["cases"], ids=lambda case: case["name"])
def test_the_entry_closes_the_forces_of_the_column(case: dict[str, Any]) -> None:
    """Los nudos de la columna reciben el bloque y la tracción del oráculo, y con ellos P, Mx, My y el cortante, sin torsión."""
    shear = (30.0, -20.0)
    entry = _entry(case, shear)
    if not case["resists"]:
        assert not entry.resists
        return
    scale = max(abs(case["load"][0]), *(abs(m) / c for m, c in zip(case["load"][1:], case["size"], strict=True)))
    assert entry.resists
    assert entry.stress == pytest.approx(case["stress"], rel=1e-6)
    assert sum(entry.tension) == pytest.approx(sum(case["tension"]), abs=1e-6 * scale)
    forces = entry.forces
    assert -math.fsum(f[2] for _, f in forces) == pytest.approx(case["load"][0], abs=1e-6 * scale)
    for axis in (0, 1):
        assert -math.fsum(p[axis] * f[2] for p, f in forces) == pytest.approx(case["load"][1 + axis], abs=1e-6 * scale * case["size"][axis])
        assert math.fsum(f[axis] for _, f in forces) == pytest.approx(shear[axis])
    assert math.fsum(p[0] * f[1] - p[1] * f[0] for p, f in forces) == pytest.approx(0.0, abs=1e-3)


def test_the_shear_enters_with_the_block() -> None:
    """En proporción a la compresión de cada parte: con momento y cortante en el mismo eje no hay giro que corregir."""
    entry = enter((700.0, 700.0), (280.0, 280.0), (1500.0 * KN, 430.0e6, 0.0, 100.0 * KN, 0.0), 15.47)
    block = [force for _, force in entry.forces if force[2] < 0]
    assert len(block) == 4 and len(entry.pulling) == 2
    assert all(force[0] / force[2] == pytest.approx(100.0 * KN / sum(f[2] for f in block)) for force in block)
    assert all(force[:2] == (0.0, 0.0) for _, force in entry.forces if force[2] > 0)


def test_a_centred_column_enters_at_its_four_quarters_only() -> None:
    """Sin momento ni cortante, cuatro puntos a ±c/4: ni el central ni las barras, que no toman compresión."""
    entry = enter((600.0, 400.0), (240.0, 140.0), (2000.0 * KN, 1e-7, -1e-7, 1e-9, 0.0), 11.6)
    assert [point for point, _ in entry.forces] == [(-150.0, -100.0), (150.0, -100.0), (150.0, 100.0), (-150.0, 100.0)]
    assert [force for _, force in entry.forces] == [pytest.approx((0.0, 0.0, -500.0 * KN))] * 4
    assert entry.pulling == ()


def test_the_weight_of_the_cap_does_not_relieve_the_bars() -> None:
    """El peso, el relleno y +ΔR bajan por la columna (D-200), pero la tracción es la de su sección, con P, Mx y My: sumados a P la
    ocultarían (172 kN contra 23, columna de 700 con 0.9D+EX)."""
    size, line, load = (700.0, 700.0), (287.8, 287.8), (1100.0 * KN, 420.0e6, 0.0, 120.0 * KN, 0.0)
    alone = enter(size, line, load, 15.47)
    entry = enter(size, line, load, 15.47, (395.0 * KN, 11.0e6, 0.0))
    assert entry.tension == alone.tension and sum(entry.tension) > 160.0 * KN
    assert (entry.stress, entry.block) == (alone.stress, alone.block)
    assert len(entry.parts) == 4
    assert -math.fsum(f[2] for _, f in entry.forces) == pytest.approx(1495.0 * KN)
    assert -math.fsum(p[0] * f[2] for p, f in entry.forces) == pytest.approx(431.0e6)
    assert math.fsum(f[0] for _, f in entry.forces) == pytest.approx(120.0 * KN)


def test_the_column_section_takes_its_declared_forces() -> None:
    """La sección va con P, Mx y My declarados, llevados al nivel de los nudos con su cortante; el resto, con el cabezal."""
    basis, cap, analysis = _context(_project())
    levels = (166.0, cap.h - 166.0)
    for item in analysis.factored:
        (load,) = item.case.columns
        piles, ((section, extra),) = stm_module._resultants(cap, item, levels)
        assert section == pytest.approx((load.p, load.my + 166.0 * load.vx, -load.mx + 166.0 * load.vy, load.vx, load.vy))
        assert section[0] + extra[0] == pytest.approx(math.fsum(force[2] for force in piles))
        assert extra[0] > 0


def test_a_column_in_net_tension_enters_only_by_its_bars() -> None:
    """Con D-210 quedaba INCOMPLETE; las cuatro esquinas de las barras la equilibran."""
    entry = enter((700.0, 700.0), (280.0, 280.0), (-200.0 * KN, 0.0, 0.0, 0.0, 0.0), 11.6)
    assert entry.resists and entry.tension == pytest.approx((50.0 * KN,) * 4)
    assert len(entry.forces) == len(entry.pulling) == 4


@pytest.mark.parametrize("profile", ["aci_318_25", "nsr_10"])
def test_the_block_stress_comes_from_the_bearing_rules_of_the_profile(profile: str) -> None:
    """φ·0.85·f'c, sin el aumento por √(A2/A1) (D-215)."""
    basis, *_ = _context(_project(profile))
    phi = basis.profile.bearing.strength_reduction()
    assert phi == 0.65
    assert stm_module.block_limit(basis) == pytest.approx(phi * 0.85 * basis.materials.fc)


def test_a_column_that_the_concrete_does_not_resist_fails_without_a_model(monkeypatch: pytest.MonkeyPatch) -> None:
    """Decisión del usuario (D-215): FAIL con lo que hay que cambiar, sin resolver ningún modelo."""
    data = _project()
    data["pile_caps"][0]["columns"][0].update(cx=350.0, cy=350.0)
    basis, cap, analysis = _context(data)

    def never(*_: Any) -> Any:
        raise AssertionError("no debe resolver modelos")

    monkeypatch.setattr(stm_module, "solve_layout", never)
    model = stm_module.cap_stm(basis, cap, analysis)
    assert model.status is Status.FAIL and not model.has_model
    failed = [check for check in model.checks if check.name == stm_module.COLUMN_BEARING]
    assert failed and all(check.status is Status.FAIL for check in failed)
    assert "el concreto bajo la columna no resiste P y M: aumentar la columna o f'c" in failed[0].note


def test_without_a_model_there_is_no_proposed_steel_to_check() -> None:
    """Si el concreto no resiste, el STM no propone armado: no salen fallas de flexión ni de cuantías que no existen (D-215)."""
    data = _project()
    data["pile_caps"][0]["columns"][0].update(cx=350.0, cy=350.0)
    project = validate_input(data, Project)
    assert project.pile_soil is not None
    basis, cap, _ = _context(data)
    failed = {check.name for check in pile_cap_checks(basis, cap, project.pile_soil) if check.status is not Status.PASS}
    assert stm_module.COLUMN_BEARING in failed
    assert not any("malla" in name or "Pasadores" in name or "cuantia" in name for name in failed)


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


def _context(data: dict[str, Any]) -> tuple[Any, Any, Any]:
    """La base, el cabezal y sus casos, sin resolver el STM."""
    project = validate_input(data, Project)
    basis = Basis(PROFILES[project.profile], project.materials, load_engine().bars, project.seismic.level)
    assert project.pile_soil is not None
    cap = project.pile_caps[0]
    return basis, cap, cap_analysis(basis, cap.model_copy(update={"method": "sections"}), project.pile_soil)


@pytest.fixture(scope="module")
def raised() -> tuple[Any, Any, Any, list[Any]]:
    """La columna de 700 con el sismo completo y h = 1500 (la meta de D-210)."""
    return _solve(_project(), 1500.0, 700.0)


def test_the_full_seismic_case_passes_with_the_middle_layer(raised: tuple[Any, Any, Any, list[Any]]) -> None:
    _, _, analysis, checks = raised
    model = analysis.stm
    assert [check for check in checks if check.status is not Status.PASS] == []
    assert model.tension == ("0.9D+EX", "0.9D-EX")  # D-215: en 1.2D+L±EX el bloque de compresión basta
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
    """D-213: el gancho de las barras de la columna se apoya sobre la pila inferior. La capa va en z_min o a pasos enteros de
    50 mm más arriba (D-210)."""
    basis, _, analysis, _ = raised
    model = analysis.stm
    steps = (model.reinforcement.middle.level - _least_level(basis, model)) / 50.0
    assert steps == pytest.approx(round(steps), abs=1e-6) and 0 <= round(steps) <= 5


def _least_level(basis: Any, model: Any) -> float:
    """z_min (D-210, D-213): la cota del gancho más alto (D-221), sobre la pila inferior, más el mayor ℓdh de las barras que toman la
    tracción."""
    foot = mat_stack(model.cap.bottom, basis.bars, model.cap.bottom_cover).top
    seat = foot + max(item.rise for item in model.cap.columns[0].starters)
    lengths = []
    for item in model.cap.columns[0].starters:
        if item.tension:
            found = tie_development(basis, TieBars(item.designation, 1, model.cap.bottom_cover, end=item.end, cover=model.cap.cover),
                                    SPECS[item.designation])
            assert isinstance(found, DevelopmentLength)
            lengths.append(found.length)
    return seat + max(lengths)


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


@pytest.mark.parametrize(("profile", "height"), [("aci_318_25", 1350.0), ("aci_318_25", 1500.0), ("nsr_10", 1350.0)])
def test_small_dowels_pass_with_the_layer_at_its_minimum(profile: str, height: float) -> None:
    """Con 14 #5 declarados, además de las barras de la columna (D-213), el modelo cumple ya en z_min: antes de D-225 los casos de ACI
    pedían subir la capa y el de NSR-10 no cumplía (D-221), porque un tirante terminaba donde ninguna barra se ancla."""
    data = _project(profile)
    data["pile_caps"][0]["columns"][0]["dowels"] = {"designation": "#5", "count": 14, "end": "hook90"}
    basis, _, analysis, checks = _solve(data, height, 700.0)
    model = analysis.stm
    assert [check for check in checks if check.status is not Status.PASS] == []
    assert model.reinforcement.middle.level == pytest.approx(_least_level(basis, model), abs=1.0)


@pytest.mark.skipif(not os.environ.get("STRUCTURELAB_SLOW"), reason="columna de 800, un minuto: con STRUCTURELAB_SLOW=1")
def test_a_large_column_passes_with_the_layer_above_its_minimum() -> None:
    """La columna de 800 con h = 1500 en NSR-10 no cumple con la capa en z_min, pero sí más arriba, con las barras todavía ancladas (una
    sola altura, precisión d de D-210)."""
    basis, _, analysis, checks = _solve(_project("nsr_10"), 1500.0, 800.0)
    assert [check for check in checks if check.status is not Status.PASS] == []
    assert analysis.stm.reinforcement.middle.level > _least_level(basis, analysis.stm) + 1.0


def test_the_layer_is_not_tried_when_the_struts_do_not_resist() -> None:
    """En NSR-10 con h = 1200 falla la resistencia de las bielas, que la capa no cambia en ningún nivel (medido, D-210)."""
    _, _, analysis, _ = _solve(_project("nsr_10"), 1200.0, 700.0)
    model = analysis.stm
    assert model.status is Status.FAIL and model.reinforcement.middle is None
    assert any(check.name == "Biela" and check.status is Status.FAIL for check in model.checks)
    assert "capa intermedia" not in model.checks[0].note
