"""El STM como método de los cabezales sobre pilotes (fase F7c, D-200): el campo method, la regla de NSR-10 C.15.5.3,
ACI 23.4.4 por dirección (fila (e) o (f) de la Tabla 23.4.3(a)), la franja del tirante en la malla inferior, el brazo
2d − h, el equilibrio del modelo con las reacciones del cabezal rígido y el reemplazo del cortante por secciones.
Oráculo: tests/oracles/derive_pile_cap_stm.py (cabezal CP1 del ejemplo congelado cabezal_columna.json)."""

import copy
import json
import math
from pathlib import Path
from typing import Any

import pytest
from frozen_examples import frozen

from structurelab_rc.codes.registry import PROFILES
from structurelab_rc.domain.basis import Basis
from structurelab_rc.domain.footing.mesh import mat_rows
from structurelab_rc.domain.pile_cap.checks import cap_analysis, pile_cap_checks
from structurelab_rc.domain.pile_cap.stm import CAP_STM, DIAGONAL_TENSION, cap_stm, tie_band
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
    cap.update(copy.deepcopy(cap_changes))
    return data


def _model(data: dict[str, Any]) -> tuple[Basis, Any, Any, Any]:
    project = validate_input(data, Project)
    basis = Basis(PROFILES[project.profile], project.materials, BARS, project.seismic.level)
    cap, soil = project.pile_caps[0], project.pile_soil
    assert soil is not None
    analysis = cap_analysis(basis, cap, soil)
    return basis, cap, soil, analysis


@pytest.fixture(scope="module")
def aci() -> tuple[Basis, Any, Any, Any]:
    return _model(_data())


@pytest.fixture(scope="module")
def nsr() -> tuple[Basis, Any, Any, Any]:
    return _model(_data("nsr-10"))


# --- Entrada y perfil ---


def test_method_is_sections_by_default_and_stm_has_its_options() -> None:
    data = _data()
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


def test_the_tie_band_counts_only_the_bars_over_the_pile(aci: tuple[Basis, Any, Any, Any]) -> None:
    """Franja angosta (D-200): las barras de la malla de la dirección del tirante dentro del ancho del pilote."""
    basis, cap, _, _ = aci
    row = mat_rows(cap, cap.bottom, basis.bars)["x"]
    assert list(row.positions) == pytest.approx(ORACLE["band"]["all"])
    band = ORACLE["band"]
    assert list(tie_band(row, band["line"], band["width"])) == pytest.approx(band["bars"])


def test_the_lever_arm_is_two_d_minus_h_as_a_module_hypothesis(aci: tuple[Basis, Any, Any, Any]) -> None:
    basis, cap, _, analysis = aci
    model = cap_stm(basis, cap, analysis)
    assert model.levels == pytest.approx((ORACLE["cap"]["bottom"], ORACLE["cap"]["top"]))
    head = next(check for check in model.checks if check.name == CAP_STM)
    assert "2d − h" in head.note and "hipotesis del modulo" in head.note.lower() and "E5" in head.note


def test_the_model_closes_equilibrium_with_the_rigid_cap_reactions(aci: tuple[Basis, Any, Any, Any]) -> None:
    """Las cargas son las reacciones de cap_analysis (cabezal rígido) y las de la columna: las restricciones de
    estabilidad casi no trabajan."""
    basis, cap, _, analysis = aci
    model = cap_stm(basis, cap, analysis)
    assert model.layout is not None and model.layout.status == "optimal"
    for k, load in enumerate(model.loads):
        total = sum(abs(value) for value in load)
        reaction = sum(abs(value) for force in model.layout.reactions[k].values() for value in force)
        assert reaction <= 1e-3 * total


def test_only_bars_along_the_mesh_or_vertical_carry_steel(aci: tuple[Basis, Any, Any, Any]) -> None:
    """Cierre de F7c (ajuste del usuario): a_t = 0 en las barras que no siguen x, y (la malla) o z (pasadores o anclaje),
    a menos de chain_angle; esas barras solo trabajan como bielas (ACI 23.8.1 / NSR C-A.4.2)."""
    basis, cap, _, analysis = aci
    model = cap_stm(basis, cap, analysis)
    assert model.layout is not None
    limit = math.cos(math.radians(cap.stm.chain_angle)) - 1e-9
    for member in model.layout.members:
        if (member.steel_area or 0.0) <= 0 and member.kind == "strut":
            continue
        a, b = (model.layout.nodes[n] for n in member.nodes)
        length = math.dist(a, b)
        assert max(abs(b[i] - a[i]) / length for i in range(3)) >= limit, member


def test_the_stm_loads_include_the_mislocation_of_the_piles(aci: tuple[Basis, Any, Any, Any]) -> None:
    """Cierre de F7c (ajuste del usuario): las reacciones de los pilotes van con +ΔR, como el Vu de 23.4.4."""
    basis, cap, _, analysis = aci
    model = cap_stm(basis, cap, analysis)
    item = analysis.factored[0]
    upward = sum(value for value in model.loads[0][2::3] if value > 0)
    assert any(item.case.forces.spread)
    assert upward == pytest.approx(sum(item.reaction(i) for i in range(len(cap.piles))), rel=1e-9)


# --- ACI 23.4.4 por dirección ---


def test_diagonal_tension_per_direction_matches_the_oracle(aci: tuple[Basis, Any, Any, Any]) -> None:
    """23.4.4 en x y en y con tanθ, bw, d y φ·límite del oráculo; Vu es el cortante del cuerpo libre con 13.4.6.7 (con la
    mala ubicación y el peso, por eso CP1 no cumple: Vu ≈ 1769 kN > 1607 kN)."""
    basis, cap, _, analysis = aci
    model = cap_stm(basis, cap, analysis)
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
    basis, cap, _, analysis = _model(_data(h=1100.0))
    model = cap_stm(basis, cap, analysis)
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
    path.write_text(json.dumps(_data()), encoding="utf-8")
    output = tmp_path / "salida"
    report_file(path, output)
    results = json.loads((output / "resultado.json").read_text(encoding="utf-8"))
    stm = results["pile_caps"][0]["stm"]
    assert stm["row"] == "other"  # CP1 no cumple 23.4.4 (Vu ≈ 1769 kN > 1607 kN): fila (f)
    assert stm["levels [mm]"] == pytest.approx([ORACLE["cap"]["bottom"], ORACLE["cap"]["top"]], abs=0.01)
    assert stm["members"] and stm["ties"] and stm["diagonal_tension"]
    memoir = (output / "memoria.txt").read_text(encoding="utf-8")
    assert "bielas y tirantes" in memoir.lower() and "2d − h" in memoir
