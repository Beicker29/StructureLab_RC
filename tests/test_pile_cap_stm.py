"""El STM como método de los cabezales sobre pilotes (fase F7c, D-200): el campo method, la regla de NSR-10 C.15.5.3,
ACI 23.4.4 por dirección (fila (e) o (f) de la Tabla 23.4.3(a)), la franja del tirante en la malla inferior, el brazo
2d − h, el equilibrio del modelo con las reacciones del cabezal rígido y el reemplazo del cortante por secciones.
Oráculo: tests/oracles/derive_pile_cap_stm.py (cabezal CP1 del ejemplo congelado cabezal_columna.json)."""

import copy
import json
import math
import os
from pathlib import Path
from typing import Any

import pytest
from frozen_examples import frozen

from structurelab_rc.codes.registry import PROFILES
from structurelab_rc.domain.basis import Basis
from structurelab_rc.domain.pile_cap.checks import cap_analysis, pile_cap_checks
from structurelab_rc.domain.pile_cap.loads import analyze
from structurelab_rc.domain.pile_cap.shear import CapStrength, cap_strength
from structurelab_rc.domain.pile_cap.stm import CAP_STM, DIAGONAL_TENSION, CapStm, _cap_model, cap_stm
from structurelab_rc.domain.status import Status
from structurelab_rc.engine import report_file
from structurelab_rc.model.loader import validate_input
from structurelab_rc.model.project import Project
from structurelab_rc.setup import load_engine

ORACLE = json.loads((Path(__file__).parent / "oracles" / "mechanics" / "pile_cap_stm.json").read_text(encoding="utf-8"))
BARS = load_engine().bars
LEVEL = {"aci-318-25": "ordinary", "nsr-10": "DMO"}
FOLDER = {"aci-318-25": "aci_318_25", "nsr-10": "nsr_10"}
SECTION_SHEAR = {"Cortante en una direccion", "Punzonamiento", "Cortante en la cara de la columna", "Punzonamiento del pilote"}


def _data(profile: str = "aci-318-25", method: str = "stm", **cap_changes: Any) -> dict[str, Any]:
    """El proyecto del cabezal CP1 con el nivel sísmico ordinario (el STM en el sistema sismorresistente, ACI 23.11, no
    está implementado) y el método dado; cap_changes reemplaza campos del cabezal."""
    data = json.loads(frozen(FOLDER[profile], "cabezales", "cabezal_columna.json").read_text(encoding="utf-8"))
    data["seismic"]["level"] = LEVEL[profile]
    cap = data["pile_caps"][0]
    cap["method"] = method
    if method == "stm":  # D-201: con el STM la malla no se declara; #7 primero, así la d de los niveles es la del oráculo
        cap.pop("bottom")
        cap.pop("top")
        cap["stm"] = {"reinforcement": {"bars": ["#7", "#8", "#9", "#10"]}}  # un modelo por escenario (D-202, D-218)
        # D-213: entran las barras de la columna, declaradas; los pasadores, solo si faltan
        cap["columns"][0].pop("dowels")
        cap["columns"][0]["bars"] = {"designation": "#8", "count": 8}
        cap["columns"][0].update(cx=600.0, cy=600.0)  # D-215: con 500 el concreto bajo la columna no resiste 1.2D+L+EX
    cap.update(copy.deepcopy(cap_changes))
    return data


def _converging() -> dict[str, Any]:
    """El cabezal con la columna de 800, para medir el nivel de los nudos (D-215); si las pasadas no coinciden, las barras suben hasta
    los nudos (D-216)."""
    data = _data()
    data["pile_caps"][0]["columns"][0].update(cx=800.0, cy=800.0)
    return data


def _parts(data: dict[str, Any]) -> tuple[Basis, Any, Any]:
    project = validate_input(data, Project)
    basis = Basis(PROFILES[project.profile], project.materials, BARS, project.seismic.level)
    cap, soil = project.pile_caps[0], project.pile_soil
    assert soil is not None
    return basis, cap, soil


def _model(data: dict[str, Any]) -> tuple[Basis, Any, Any, Any]:
    basis, cap, soil = _parts(data)
    return basis, cap, soil, cap_analysis(basis, cap, soil)


@pytest.fixture(scope="module")
def aci() -> tuple[Basis, Any, Any, Any]:
    return _model(_data())


@pytest.fixture(scope="module")
def nsr() -> tuple[Basis, Any, Any, Any]:
    return _model(_data("nsr-10"))


# --- Entrada y perfil ---


def test_method_is_sections_by_default_and_stm_has_its_options() -> None:
    data = _data(method="sections")
    del data["pile_caps"][0]["method"]
    cap = validate_input(data, Project).pile_caps[0]
    assert cap.method == "sections"
    assert (cap.stm.grid_spacing, cap.stm.joint_fraction, cap.stm.geometry, cap.stm.chain_angle) == (300.0, 0.06, True, 5.0)
    assert validate_input(_data(), Project).pile_caps[0].method == "stm"


def test_the_profiles_rules_match_the_oracle() -> None:
    """NSR-10 C.15.5.3: STM solo con los pilotes a ≤ 2·(h − empotramiento) del eje de la columna; ACI 13.2.6.5 siempre.
    ACI 23.4.4 con λs de 23.4.4.1(b); NSR-10 no tiene el límite (None)."""
    for case in ORACLE["permitted"]:
        assert PROFILES["nsr-10"].pile_cap.strut_and_tie_permitted(case["offset"], case["depth"]) is case["permitted"]
        assert PROFILES["aci-318-25"].pile_cap.strut_and_tie_permitted(case["offset"], case["depth"]) is True
    shear = ORACLE["diagonal_tension"]
    d = ORACLE["cap"]["d"]
    limit = PROFILES["aci-318-25"].pile_cap.diagonal_tension_limit(fc=28.0, lam=1.0, d=d, bw=shear["bw"], tan_theta=shear["tan_theta"],
                                                                   distributed=False)
    phi = PROFILES["aci-318-25"].strut_and_tie.strength_reduction()
    assert limit is not None and phi * limit == pytest.approx(shear["phi_vlim"], rel=1e-12)
    assert PROFILES["nsr-10"].pile_cap.diagonal_tension_limit(fc=28.0, lam=1.0, d=d, bw=2000.0, tan_theta=1.0, distributed=False) is None


# --- Geometría del modelo ---


def _first_pass(basis: Basis, cap: Any, analysis: Any) -> Any:
    """La primera pasada del STM (D-201): los nudos en la d de la malla provisional."""
    strength = cap_strength(basis, cap)
    assert isinstance(strength, CapStrength)
    return _cap_model(basis, cap, analysis, strength)


def test_the_lever_arm_is_two_d_minus_h_as_a_module_hypothesis() -> None:
    """D-201 (decisión 7): el STM arranca con los nudos en la d de la malla provisional (el oráculo) y termina con los
    inferiores en el centroide ponderado de las franjas inferiores (a 5 mm) y los superiores a la misma distancia de la
    cara superior."""
    basis, cap, _, analysis = _model(_converging())
    first = _first_pass(basis, cap, analysis)
    assert first.levels == pytest.approx((ORACLE["cap"]["bottom"], ORACLE["cap"]["top"]))
    model = cap_stm(basis, cap, analysis)
    bottom, top = model.levels
    assert bottom == pytest.approx(model.reinforcement.depth, abs=5.0) and top == pytest.approx(cap.h - bottom)
    head = next(check for check in model.checks if check.name == CAP_STM)
    assert "2d − h" in head.note and "hipotesis del modulo" in head.note.lower() and "E5" in head.note


def test_the_model_closes_equilibrium_with_the_rigid_cap_reactions(aci: tuple[Basis, Any, Any, Any]) -> None:
    """Las cargas son las reacciones de cap_analysis (cabezal rígido) y las de la columna: las restricciones de
    estabilidad casi no trabajan."""
    basis, cap, _, analysis = aci
    model = cap_stm(basis, cap, analysis)
    assert [case for scenario in model.scenarios for case in scenario.cases] == [item.case.case for item in analysis.factored]
    for scenario in model.scenarios:
        assert scenario.layout.status == "optimal"
        for k, load in enumerate(scenario.loads):
            total = sum(abs(value) for value in load)
            reaction = sum(abs(value) for force in scenario.layout.reactions[k].values() for value in force)
            assert reaction <= 1e-3 * total


def test_only_horizontal_or_vertical_bars_carry_steel(aci: tuple[Basis, Any, Any, Any]) -> None:
    """D-201 (reemplaza la restricción x/y del cierre de F7c): los tirantes son horizontales, en cualquier dirección en
    planta, o verticales; las barras oblicuas en 3D solo trabajan como bielas."""
    basis, cap, _, analysis = aci
    model = cap_stm(basis, cap, analysis)
    angle = math.radians(cap.stm.chain_angle)
    steel = [(scenario.layout, member) for scenario in model.scenarios for member in scenario.layout.members if member.kind != "strut"]
    assert steel
    for layout, member in steel:
        a, b = (layout.nodes[n] for n in member.nodes)
        rise = abs(b[2] - a[2]) / math.dist(a, b)
        assert rise <= math.sin(angle) + 1e-9 or rise >= math.cos(angle) - 1e-9, member


def test_the_stm_loads_include_the_mislocation_of_the_piles(aci: tuple[Basis, Any, Any, Any]) -> None:
    """Cierre de F7c (ajuste del usuario): las reacciones de los pilotes van con +ΔR, como el Vu de 23.4.4."""
    basis, cap, _, analysis = aci
    model = cap_stm(basis, cap, analysis)
    item = analysis.factored[0]
    upward = sum(value for value in model.scenarios[0].loads[0][2::3] if value > 0)
    assert any(item.case.forces.spread)
    assert upward == pytest.approx(sum(item.reaction(i) for i in range(len(cap.piles))), rel=1e-9)


# --- ACI 23.4.4 por dirección ---


def test_diagonal_tension_per_direction_matches_the_oracle(aci: tuple[Basis, Any, Any, Any]) -> None:
    """23.4.4 en x y en y con tanθ, bw, d y φ·límite del oráculo; Vu es el cortante del cuerpo libre con 13.4.6.7 (con la
    mala ubicación y el peso, por eso CP1 no cumple: Vu ≈ 1769 kN > 1607 kN). D-201: en la primera pasada, con los nudos
    en la d de la malla provisional, la del oráculo."""
    basis, cap, _, analysis = aci
    model = _first_pass(basis, cap, analysis)
    checks = [check for check in model.checks if check.name == DIAGONAL_TENSION]
    assert {dict(check.values)["direccion"] for check in checks} == {0.0, 1.0}
    shear = ORACLE["diagonal_tension"]
    for check in checks:
        values = dict(check.values)
        assert values["tan theta"] == pytest.approx(shear["tan_theta"], rel=1e-9)
        assert values["lambda s"] == pytest.approx(shear["lambda_s"], rel=1e-9)
        assert check.capacity == pytest.approx(shear["phi_vlim"], rel=1e-9)
        assert all(text in check.clause for text in ("23.4.4", "R13.2.6.5", "13.4.6.7"))
        assert check.demand is not None and check.capacity is not None
        assert check.status is (Status.PASS if check.demand <= check.capacity else Status.FAIL)


def test_row_e_when_both_directions_pass() -> None:
    """En una sola pasada del STM, sin buscar la capa intermedia (D-210): la fila no depende de ella."""
    basis, cap, soil = _parts(_data(h=1100.0))
    _assert_row_e(_first_pass(basis, cap, analyze(cap, soil, basis.profile.pile_cap.reaction_share)))


@pytest.mark.slow
@pytest.mark.skipif(not os.environ.get("STRUCTURELAB_SLOW"), reason="seis niveles de la capa, media hora: con STRUCTURELAB_SLOW=1")
def test_row_e_with_the_whole_layer_search() -> None:
    """Lo mismo con el STM completo: sin la capa no cumple y se prueban sus niveles (D-210)."""
    basis, cap, _, analysis = _model(_data(h=1100.0))
    _assert_row_e(cap_stm(basis, cap, analysis))


def _assert_row_e(model: CapStm) -> None:
    checks = [check for check in model.checks if check.name == DIAGONAL_TENSION]
    assert len(checks) == 2 and all(check.status is Status.PASS for check in checks)
    assert model.row == "diagonal_tension_checked"
    struts = [check for check in model.checks if check.name == "Biela" and check.values]
    assert struts and all(dict(check.values)["beta s"] == pytest.approx(0.75) for check in struts)


def test_a_failing_direction_sends_every_strut_to_row_f(aci: tuple[Basis, Any, Any, Any]) -> None:
    basis, cap, _, analysis = aci
    model = cap_stm(basis, cap, analysis)
    assert any(check.name == DIAGONAL_TENSION and check.status is Status.FAIL for check in model.checks)
    assert model.row == "other"
    struts = [check for check in model.checks if check.name == "Biela" and check.values]
    assert struts and all(dict(check.values)["beta s"] == pytest.approx(0.4) for check in struts)


# --- NSR-10 C.15.5.3 ---


def test_nsr_has_no_diagonal_tension_check_and_uses_c_a_3_2_2_b(nsr: tuple[Basis, Any, Any, Any]) -> None:
    basis, cap, _, analysis = nsr
    model = cap_stm(basis, cap, analysis)
    assert not [check for check in model.checks if check.name == DIAGONAL_TENSION]
    assert model.row == "bottle_unreinforced"
    struts = [check for check in model.checks if check.name == "Biela" and check.values]
    assert struts and all(dict(check.values)["beta s"] == pytest.approx(0.6) for check in struts)


def test_nsr_blocks_the_stm_of_a_slender_cap_and_checks_it_by_sections() -> None:
    piles = [{"id": f"P{i + 1}", "x": sx * 1300.0, "y": sy * 1300.0} for i, (sx, sy) in enumerate(((-1, -1), (1, -1), (1, 1), (-1, 1)))]
    basis, cap, soil, analysis = _model(_data("nsr-10", lx=3200.0, ly=3200.0, piles=piles))
    checks = pile_cap_checks(basis, cap, soil, analysis)
    blocked = [check for check in checks if check.name == CAP_STM]
    assert blocked and blocked[0].status is Status.BLOCKED and "C.15.5.3" in blocked[0].clause
    assert {check.name for check in checks} & SECTION_SHEAR


# --- El cabezal con method = "stm" ---


def test_stm_replaces_the_shear_by_sections(aci: tuple[Basis, Any, Any, Any]) -> None:
    basis, cap, soil, analysis = aci
    checks = pile_cap_checks(basis, cap, soil, analysis)
    names = {check.name for check in checks}
    assert not names & SECTION_SHEAR
    assert {"Biela", "Tirante: area", CAP_STM, DIAGONAL_TENSION} <= names
    assert all(check.member == cap.id for check in checks)
    sections = pile_cap_checks(*_model(_data(method="sections"))[:3])
    assert {check.name for check in sections} & SECTION_SHEAR
    assert CAP_STM not in {check.name for check in sections}


def test_the_engine_reports_the_stm_of_the_cap(tmp_path: Path) -> None:
    path = tmp_path / "cabezal.json"
    path.write_text(json.dumps(_converging()), encoding="utf-8")
    output = tmp_path / "salida"
    report_file(path, output)
    results = json.loads((output / "resultado.json").read_text(encoding="utf-8"))
    stm = results["pile_caps"][0]["stm"]
    assert stm["row"] == "other"  # CP1 no cumple 23.4.4 (Vu ≈ 1769 kN > 1607 kN): fila (f)
    assert all(scenario["members"] for scenario in stm["scenarios"])
    assert stm["scenarios"] and stm["reinforcement"]["bands"] and stm["diagonal_tension"]
    bands = [band for band in stm["reinforcement"]["bands"] if band["face"] == "inferior"]
    centroid = sum(band["As [mm2]"] * band["centroid [mm]"] for band in bands) / sum(band["As [mm2]"] for band in bands)
    bottom, top = stm["levels [mm]"]
    assert bottom == pytest.approx(centroid, abs=5.0) and top == pytest.approx(900.0 - bottom, abs=0.01)  # D-201
    memoir = (output / "memoria.txt").read_text(encoding="utf-8")
    assert "bielas y tirantes" in memoir.lower() and "2d − h" in memoir
