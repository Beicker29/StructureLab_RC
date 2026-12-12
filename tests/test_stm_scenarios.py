"""Escenarios del modelo de bielas y tirantes (fase F8a-1, D-202): cada combinación es un escenario con su propio modelo y el
refuerzo que se construye es la envolvente (un tirante en la misma posición en varios escenarios se pone una vez, con el
mayor Ats,req, nunca la suma; decisión del usuario). Las combinaciones proporcionales son un solo escenario. Con más de un
escenario, el analista elige el método (combinations = "joint" o "scenarios"); con uno, no hace falta.

Validación: el oráculo tests/oracles/mechanics/stm_scenarios.json (agrupación, triángulos de la viga con su tirante en
forma cerrada y la regla de coincidencia con tramos sintéticos) y propiedades del flujo de la región 2D.
"""

import copy
import json
import math
from pathlib import Path
from typing import Any

import pytest
from frozen_examples import frozen

from structurelab_rc.codes.registry import PROFILES
from structurelab_rc.design.strut_and_tie.ties import select_ties
from structurelab_rc.domain.basis import Basis
from structurelab_rc.domain.strut_and_tie import lp_stresses, tie_requirements
from structurelab_rc.domain.strut_and_tie.chains import tie_chains
from structurelab_rc.domain.strut_and_tie.detailing import region_bars
from structurelab_rc.domain.strut_and_tie.region import region_analysis, region_checks
from structurelab_rc.domain.strut_and_tie.scenarios import Run, envelope, scenario_runs
from structurelab_rc.engine import report_file
from structurelab_rc.mechanics.stm.ground import GroundStructure
from structurelab_rc.mechanics.stm.layout import LayoutOptions, LayoutResult, optimize_layout
from structurelab_rc.mechanics.stm.loads import nodal_forces
from structurelab_rc.model.loader import ProjectLoadError, validate_input
from structurelab_rc.model.project import Project
from structurelab_rc.model.scenarios import proportional_groups
from structurelab_rc.setup import load_engine

ORACLE = json.loads((Path(__file__).parent / "oracles" / "mechanics" / "stm_scenarios.json").read_text(encoding="utf-8"))
BARS = load_engine().bars
REL = 1e-6


# --- Agrupación de las combinaciones proporcionales ---


def test_proportional_groups_match_the_oracle() -> None:
    for case in ORACLE["groups"]:
        assert proportional_groups(case["rows"]) == tuple(tuple(group) for group in case["groups"]), case


def _beam(method: str | None) -> dict[str, Any]:
    data = json.loads(frozen("aci_318_25", "stm", "viga_combinaciones.json").read_text(encoding="utf-8"))
    options = data["stm_regions"][0].setdefault("options", {})
    options.pop("combinations", None)
    if method is not None:
        options["combinations"] = method
    return data


def test_the_method_is_required_with_several_scenarios() -> None:
    """viga_combinaciones tiene U1 = 1.2D + 1.6L y U2 = 1.4D (no proporcionales): dos escenarios, así que el analista
    declara el método; el mensaje explica las dos opciones. Con una sola combinación no hace falta."""
    with pytest.raises(ProjectLoadError) as error:
        validate_input(_beam(None), Project)
    text = str(error.value.errors)
    assert "joint" in text and "scenarios" in text
    single = _beam(None)
    region = single["stm_regions"][0]
    region["combinations"] = region["combinations"][:1]
    validate_input(single, Project)
    proportional = _beam(None)
    proportional["stm_regions"][0]["combinations"] = [{"id": "U1", "factors": {"D": 1.2, "L": 1.6}},
                                                      {"id": "U3", "factors": {"D": 0.6, "L": 0.8}}]
    validate_input(proportional, Project)  # un solo escenario: proporcionales


# --- Envolvente de los tirantes ---


@pytest.mark.parametrize("case", ORACLE["runs"], ids=[case["name"] for case in ORACLE["runs"]])
def test_the_envelope_rule_matches_the_oracle(case: dict[str, Any]) -> None:
    runs = [Run(item["scenario"], index, tuple(item["start"]), tuple(item["end"]), item["required"], item["width"])
            for index, item in enumerate(case["runs"])]
    ties = envelope(runs, ORACLE["max_angle"])
    assert len(ties) == len(case["ties"]), [(t.start, t.end, t.runs) for t in ties]
    for tie, expected in zip(sorted(ties, key=lambda t: t.runs), case["ties"], strict=True):
        assert tie.runs == tuple(expected["runs"])
        assert tie.required == pytest.approx(expected["required"], rel=REL)
        assert tie.start == pytest.approx(tuple(expected["start"]), abs=1e-6)
        assert tie.end == pytest.approx(tuple(expected["end"]), abs=1e-6)


def _triangle(x: float, p: float) -> tuple[LayoutResult, list[tuple[float, ...]]]:
    """El triángulo A–C–B de la viga del oráculo con la carga p (N, positiva hacia abajo) en (x, z)."""
    beam = ORACLE["beam"]
    nodes = ((0.0, 0.0), (beam["L"], 0.0), (x, beam["z"]))
    bars = ((0, 2), (2, 1), (0, 1))
    gs = GroundStructure(2, nodes, bars, tuple(math.dist(nodes[a], nodes[b]) for a, b in bars))
    loads = [nodal_forces(3, 2, {2: (0.0, -p)})]
    stresses = lp_stresses(PROFILES["aci-318-25"], 28.0, 420.0)
    return optimize_layout(gs, {0: (True, True), 1: (False, True)}, loads, LayoutOptions(stresses.sigma_t, stresses.sigma_c)), loads


def _runs(layouts: list[LayoutResult]) -> list[Run]:
    stresses = lp_stresses(PROFILES["aci-318-25"], 28.0, 420.0)
    out: list[Run] = []
    for scenario, layout in enumerate(layouts):
        demands = {tie.bar: tie.area for tie in tie_requirements(layout, stresses).ties}
        chains = tie_chains(layout, list(demands), 5.0)
        out += scenario_runs(layout, chains, demands, scenario, 100.0)
    return out


def test_one_tie_in_the_same_position_is_placed_once_with_the_largest() -> None:
    """Escenario 1: 400 kN en x = 1000; escenario 2: 600 kN en x = 2000. Los dos tirantes AB coinciden: la envolvente es
    un solo tirante con el mayor Ats,req (el del escenario 2), no la suma."""
    beam = ORACLE["beam"]
    first, _ = _triangle(1000.0, beam["scenario_1"]["P"])
    second, _ = _triangle(2000.0, beam["scenario_2"]["P"])
    assert first.forces[0][2] == pytest.approx(beam["scenario_1"]["AB"], rel=REL)
    assert second.forces[0][2] == pytest.approx(beam["scenario_2"]["AB"], rel=REL)
    runs = _runs([first, second])
    ties = envelope(runs, ORACLE["max_angle"])
    assert len(ties) == 1
    assert ties[0].required == pytest.approx(max(run.required for run in runs), rel=REL)
    assert ties[0].required < sum(run.required for run in runs)
    stresses = lp_stresses(PROFILES["aci-318-25"], 28.0, 420.0)
    assert ties[0].required == pytest.approx(beam["envelope_force"] / stresses.sigma_t, rel=REL)


def test_ties_in_other_positions_get_their_own_bars() -> None:
    """Con la carga que se invierte en C1 (500 kN hacia arriba), AC1 y C1B son tirantes y AB biela: con el escenario 1, la
    envolvente tiene tres tirantes (AB del 1; AC1 y C1B del inverso), con sus fuerzas del oráculo."""
    beam = ORACLE["beam"]
    first, _ = _triangle(1000.0, beam["scenario_1"]["P"])
    inverted, _ = _triangle(1000.0, beam["inverted"]["P"])
    assert inverted.forces[0][0] == pytest.approx(beam["inverted"]["AC"], rel=REL)
    assert inverted.forces[0][1] == pytest.approx(beam["inverted"]["CB"], rel=REL)
    ties = envelope(_runs([first, inverted]), ORACLE["max_angle"])
    assert len(ties) == 3  # noqa: PLR2004


# --- La región 2D por escenarios ---


def _region(method: str) -> tuple[Basis, Any]:
    project = validate_input(_beam(method), Project)
    basis = Basis(PROFILES[project.profile], project.materials, BARS, project.seismic.level)
    return basis, project.stm_regions[0]


@pytest.fixture(scope="module")
def scenarios() -> tuple[Basis, Any, Any, Any]:
    basis, region = _region("scenarios")
    analysis = region_analysis(basis, region)
    selection = select_ties(analysis, basis)
    return basis, analysis, selection, region_checks(basis, analysis, selection.tie_bars, selection.unfit, selection.warnings,
                                                     selection.chains,
                                                     scenarios=[(own.tie_bars, own.unfit, own.chains) for own in selection.scenarios])


def test_each_scenario_has_its_own_model(scenarios: tuple[Basis, Any, Any, Any]) -> None:
    """Un modelo por escenario, cada uno con sus combinaciones y en equilibrio con ellas."""
    _, analysis, _, _ = scenarios
    assert [tuple(c.id for c in s.region.combinations) for s in analysis.scenarios] == [("U1",), ("U2",)]
    for scenario in analysis.scenarios:
        assert scenario.layout is not None and len(scenario.loads) == 1
        assert scenario.layout.status == "optimal"


def test_the_envelope_reinforcement_covers_every_scenario(scenarios: tuple[Basis, Any, Any, Any]) -> None:
    """Cada tirante de cada escenario lleva las barras de su tirante envolvente, cuya área cubre el Ats,req de todos los
    tramos que cubre (el mayor), y ningún tirante envolvente suma escenarios."""
    _, analysis, selection, _ = scenarios
    assert selection.envelope
    for item in selection.envelope:
        required = [run.required for run in item.tie.runs_data]
        assert item.tie.required == pytest.approx(max(required), rel=REL)
        assert item.fits is False or item.area >= item.tie.required - 1e-9
    for scenario, own in zip(analysis.scenarios, selection.scenarios, strict=True):
        assert {tie.bar for tie in scenario.ties} == set(own.tie_bars)
        for choice in own.choices:
            assert own.tie_bars[choice.bar].count == choice.count


def test_checks_are_per_scenario(scenarios: tuple[Basis, Any, Any, Any]) -> None:
    """Las verificaciones de cada escenario llevan el escenario en el miembro y la combinación por su id; no hay cabida
    entre bielas de escenarios distintos."""
    _, _, _, checks = scenarios
    members = {check.member for check in checks}
    assert any("/E1/" in member for member in members) and any("/E2/" in member for member in members)
    for check in checks:
        if "/E1/" in check.member and check.case is not None:
            assert check.case == "U1"
        if "/E2/" in check.member and check.case is not None:
            assert check.case == "U2"


def test_joint_keeps_one_model() -> None:
    basis, region = _region("joint")
    analysis = region_analysis(basis, region)
    assert analysis.scenarios == () and analysis.layout is not None and len(analysis.loads) == 2  # noqa: PLR2004


def test_detailing_comes_from_the_envelope(scenarios: tuple[Basis, Any, Any, Any]) -> None:
    """El despiece de los tirantes sale de la envolvente: una línea por tirante envolvente y por capa."""
    basis, analysis, selection, _ = scenarios
    detail = region_bars(basis, analysis, selection)
    ties = [bar for bar in detail.bars if bar.run.group.startswith("tirante T")]
    assert len(ties) == sum(item.layers for item in selection.envelope)


def test_the_memoir_names_the_method(tmp_path: Path) -> None:
    """La memoria dice el método: con scenarios, el diseño por límite inferior por escenario con la cita de Xia et al.
    2022; con joint, un solo modelo que resiste todas las combinaciones (D-187)."""
    for method, phrase in (("scenarios", "límite inferior por escenario"), ("joint", "un solo modelo")):
        data = copy.deepcopy(_beam(method))
        path = tmp_path / f"viga_{method}.json"
        path.write_text(json.dumps(data), encoding="utf-8")
        report_file(path, tmp_path / method)
        memoir = next((tmp_path / method).glob("**/memoria.txt")).read_text(encoding="utf-8")
        assert phrase in memoir, method
        if method == "scenarios":
            assert "Xia" in memoir
        result = json.loads(next((tmp_path / method).glob("**/resultado.json")).read_text(encoding="utf-8"))
        assert result["stm_regions"][0]["method"] == method
