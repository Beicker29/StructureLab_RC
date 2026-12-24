"""El cabezal con el STM por escenarios (fase F8a-1, D-202): un modelo 3D por escenario y las franjas de la envolvente (un
tirante en la misma posición en varios escenarios lleva una sola franja con el mayor Ats,req). Con más de un escenario,
no hace falta declararlo y el modelo único (joint) no se admite (D-218).

Caso: el cabezal_stm_escenarios congelado (cuatro pilotes, una columna) con tres combinaciones mayoradas que no son proporcionales:
gravedad y el sismo en x en los dos sentidos.
"""

import json
from typing import Any

import pytest
from frozen_examples import frozen

from structurelab_rc.codes.registry import PROFILES
from structurelab_rc.domain.basis import Basis
from structurelab_rc.domain.footing.mesh import mat_stack
from structurelab_rc.domain.pile_cap.checks import cap_analysis
from structurelab_rc.model.loader import ProjectLoadError, validate_input
from structurelab_rc.model.project import Project
from structurelab_rc.setup import load_engine

BARS = load_engine().bars
LEVEL_TOLERANCE = 5.0  # mm: el nivel de los nudos y el centroide de las franjas (D-201)


def _data(method: str | None = None) -> dict[str, Any]:
    data = json.loads(frozen("aci_318_25", "cabezales", "cabezal_stm_escenarios.json").read_text(encoding="utf-8"))
    cap = data["pile_caps"][0]
    cap["stm"].pop("combinations", None)
    if method is not None:
        cap["stm"]["combinations"] = method
    column = cap["columns"][0]
    service = [load for load in column["loads"] if load["kind"] == "service"]
    factored = [
        {"case": "1.2D+1.6L", "kind": "factored", "dead_factor": 1.2, "live_factor": 1.6, "P_kN": 2900.0, "Vx_kN": 0.0,
         "Vy_kN": 0.0, "Mx_kNm": -14.0, "My_kNm": 22.0},
        {"case": "1.2D+L+EX", "kind": "factored", "dead_factor": 1.2, "live_factor": 1.0, "P_kN": 2600.0, "Vx_kN": 120.0,
         "Vy_kN": 0.0, "Mx_kNm": -30.0, "My_kNm": 400.0},
        {"case": "1.2D+L-EX", "kind": "factored", "dead_factor": 1.2, "live_factor": 1.0, "P_kN": 2600.0, "Vx_kN": -120.0,
         "Vy_kN": 0.0, "Mx_kNm": -30.0, "My_kNm": -400.0}]
    column["loads"] = service + factored
    return data


def test_a_cap_always_has_one_model_per_scenario() -> None:
    """D-218: sin declararlo, scenarios; el modelo único da un error que lo explica."""
    cap = validate_input(_data(), Project).pile_caps[0]
    assert cap.stm.combinations == "scenarios" and len(cap.scenarios()) == 3
    assert validate_input(_data("scenarios"), Project).pile_caps[0] == cap
    with pytest.raises(ProjectLoadError) as error:
        validate_input(_data("joint"), Project)
    text = str(error.value.errors)
    assert "joint" in text and "D-218" in text


@pytest.fixture(scope="module")
def stm() -> Any:
    project = validate_input(_data(), Project)
    basis = Basis(PROFILES[project.profile], project.materials, BARS, project.seismic.level)
    cap, soil = project.pile_caps[0], project.pile_soil
    assert soil is not None
    analysis = cap_analysis(basis, cap, soil)
    assert analysis.stm is not None
    return analysis.stm


def test_one_model_per_scenario(stm: Any) -> None:
    assert [scenario.cases for scenario in stm.scenarios] == [("1.2D+1.6L",), ("1.2D+L+EX",), ("1.2D+L-EX",)]
    assert all(scenario.layout is not None and scenario.layout.status == "optimal" for scenario in stm.scenarios)


def test_the_bands_are_the_envelope(stm: Any) -> None:
    """Cada tirante horizontal de cada escenario tiene las barras de una franja (en su TieBars), y cada franja toma el
    mayor Ats,req de los tramos que cubre (no la suma)."""
    reinforcement = stm.reinforcement
    for band in reinforcement.bands:
        covered = [required for _, _, required in band.covers]
        assert band.required == pytest.approx(max(covered), rel=1e-9)
    for index, scenario in enumerate(stm.scenarios):
        ties = reinforcement.scenario_ties[index]
        horizontal = [bar for band in reinforcement.bands for s, bars, _ in band.covers if s == index for bar in bars]
        assert horizontal and all(bar in ties for bar in horizontal)
        assert all(bar in {m.bar for m in scenario.layout.members} for bar in horizontal)


def test_checks_name_their_scenario(stm: Any) -> None:
    labelled = [check for check in stm.checks if check.note.startswith(("E1", "E2", "E3"))]
    assert {check.note[:2] for check in labelled} == {"E1", "E2", "E3"}


def test_the_node_level_follows_the_envelope(stm: Any) -> None:
    """El nivel de los nudos inferiores es el centroide ponderado de las franjas envolventes (D-201), común a todos los
    escenarios; si no converge, el FAIL lo dice."""
    unconverged = [check for check in stm.checks if "Nivel de los nudos" in check.note]
    assert unconverged or abs(stm.reinforcement.depth - stm.levels[0]) <= LEVEL_TOLERANCE


# --- Las barras suben hasta los nudos cuando las pasadas oscilan (D-216) ---


@pytest.fixture(scope="module")
def raised() -> tuple[Any, Any]:
    """NSR-10, columna de 600 y h = 1300: las pasadas oscilan y las barras suben 21 mm. Con h = 1200, el caso de antes, las franjas que
    caben entre las barras del pilote ya no oscilan (D-221)."""
    data = json.loads(frozen("nsr_10", "cabezales", "cabezal_stm_escenarios.json").read_text(encoding="utf-8"))
    data["pile_caps"][0]["h"] = 1300.0
    project = validate_input(data, Project)
    basis = Basis(PROFILES[project.profile], project.materials, BARS, project.seismic.level)
    cap, soil = project.pile_caps[0], project.pile_soil
    assert soil is not None
    return cap, cap_analysis(basis, cap, soil).stm


def test_the_bars_rise_to_the_nodes_when_the_passes_do_not_settle(raised: tuple[Any, Any]) -> None:
    cap, stm = raised
    assert not [check for check in stm.checks if "Nivel de los nudos" in check.note]
    assert stm.reinforcement.depth == pytest.approx(stm.levels[0], abs=1e-6)  # el eje de las barras, en el del tirante (ACI 23.8.1)
    assert 0 < stm.lift < 50.0
    assert f"suben {stm.lift:.1f} mm" in stm.checks[0].note


def test_the_whole_bottom_package_rises_together(raised: tuple[Any, Any]) -> None:
    """Las franjas, la malla de fondo y las patas que se apoyan en ella salen del recubrimiento inferior del cabezal armado."""
    cap, stm = raised
    assert stm.cap.bottom_cover == pytest.approx(cap.bottom_cover + stm.lift)
    pack = mat_stack(stm.cap.bottom, BARS, stm.cap.bottom_cover)
    lower = mat_stack(stm.cap.bottom, BARS, cap.bottom_cover)
    assert pack.top == pytest.approx(lower.top + stm.lift)
    feet = [item.foot for column in stm.cap.columns for item in column.starters]
    assert feet and min(feet) >= pack.top


def test_no_cap_fails_only_because_the_passes_do_not_settle(stm: Any) -> None:
    unconverged = [check for check in stm.checks if "Nivel de los nudos" in check.note]
    assert not unconverged
    assert stm.lift == 0 or stm.reinforcement.depth == pytest.approx(stm.levels[0], abs=1e-6)
