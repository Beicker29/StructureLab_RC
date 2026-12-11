"""Flujo de diseño del STM (fase F6a, D-194) sobre la viga de gran altura: proyección de los puntos (D-185), LP → GO →
posproceso (D-191), placas en los nudos finales y verificaciones de F5b con el refuerzo elegido. Oráculo de las
reacciones y de los puntos proyectados: tests/oracles/derive_stm_region.py."""

import json
import math
from pathlib import Path

import pytest
from stm_cases import deep_beam

from structurelab_rc.codes.registry import PROFILES
from structurelab_rc.design.strut_and_tie.ties import select_ties
from structurelab_rc.domain.basis import Basis
from structurelab_rc.domain.status import Status
from structurelab_rc.domain.strut_and_tie.region import RegionAnalysis, region_analysis, region_checks
from structurelab_rc.model.loader import validate_input
from structurelab_rc.model.project import Project
from structurelab_rc.setup import load_engine

ORACLE = json.loads((Path(__file__).parent / "oracles" / "mechanics" / "stm_region.json").read_text(encoding="utf-8"))
BARS = load_engine().bars
KN = 1e3


def _analysis(profile: str = "aci-318-25", **changes: object) -> tuple[Basis, RegionAnalysis]:
    project = validate_input(deep_beam(profile, **changes), Project)
    basis = Basis(PROFILES[project.profile], project.materials, BARS, project.seismic.level)
    return basis, region_analysis(basis, project.stm_regions[0])


def test_reactions_and_projected_points_match_the_oracle() -> None:
    _, analysis = _analysis()
    assert analysis.status is Status.PASS
    reactions = analysis.support_reactions(0)
    for support, (rx, ry) in ORACLE["reactions_kN"].items():
        assert reactions[support][0] == pytest.approx(rx * KN, abs=1e-6 * 1000 * KN)  # 10⁻⁶ de la carga total, como el equilibrio
        assert reactions[support][1] == pytest.approx(ry * KN, rel=1e-6)
    points = {point.label: point for point in analysis.points}
    for label, (original, projected) in ORACLE["projected"].items():
        assert points[label].original == pytest.approx(tuple(original))
        assert points[label].projected == pytest.approx(tuple(projected))
        assert points[label].offset == pytest.approx((projected[0] - original[0], projected[1] - original[1]))


def _residual(analysis: RegionAnalysis, k: int) -> float:
    """El mayor desequilibrio de nudo (N): fuerzas de las barras (tracción positiva) + carga + reacción."""
    assert analysis.layout is not None
    layout = analysis.layout
    totals = [[0.0, 0.0] for _ in layout.nodes]
    for member in layout.members:
        a, b = member.nodes
        (xa, ya), (xb, yb) = layout.nodes[a][:2], layout.nodes[b][:2]
        length = math.hypot(xb - xa, yb - ya)
        ux, uy = (xb - xa) / length, (yb - ya) / length
        force = member.forces[k]
        totals[a][0] += force * ux
        totals[a][1] += force * uy
        totals[b][0] -= force * ux
        totals[b][1] -= force * uy
    for node, total in enumerate(totals):
        total[0] += analysis.loads[k][2 * node]
        total[1] += analysis.loads[k][2 * node + 1]
        reaction = layout.reactions[k].get(node, (0.0, 0.0))
        total[0] += reaction[0]
        total[1] += reaction[1]
    return max(abs(value) for total in totals for value in total)


@pytest.mark.parametrize("geometry", [True, False])
def test_the_layout_is_in_equilibrium_and_plates_sit_on_their_nodes(geometry: bool) -> None:
    _, analysis = _analysis(options={"geometry": geometry})
    assert analysis.status is Status.PASS and analysis.layout is not None
    assert _residual(analysis, 0) <= 1e-6 * 1000 * KN
    projected = {point.label: point.projected for point in analysis.points}
    plates = dict(zip(analysis.plate_labels, analysis.plates, strict=True))
    for label in ("A", "B"):
        nodes = plates[label].nodes
        assert len(nodes) == 1
        assert analysis.layout.nodes[nodes[0]][:2] == pytest.approx(projected[label])
    assert plates["A"].length == pytest.approx(300.0)


TWO_COMBINATIONS = [{"id": "U1", "factors": {"D": 1.2, "L": 1.6}}, {"id": "U2", "factors": {"D": 1.4}}]


@pytest.mark.parametrize("joint", [0.0, 0.06])
@pytest.mark.parametrize("geometry", [True, False])
def test_the_reported_model_is_in_equilibrium_in_every_combination(geometry: bool, joint: float) -> None:
    """Ajuste del usuario (D-194): el modelo reportado (los miembros tras el filtro de área) cierra el equilibrio a 10⁻⁶ de
    la carga de cada combinación; sin longitud de nudo el filtro dejaba barras finas con fuerza fuera (~0.2 %)."""
    _, analysis = _analysis(options={"geometry": geometry, "joint_fraction": joint}, combinations=TWO_COMBINATIONS)
    assert analysis.status is Status.PASS and analysis.layout is not None
    for k in range(len(TWO_COMBINATIONS)):
        total = sum(abs(value) for value in analysis.loads[k])
        assert _residual(analysis, k) <= 1e-6 * total, (k, _residual(analysis, k))


def test_all_checks_pass_with_the_selected_ties() -> None:
    basis, analysis = _analysis()
    selection = select_ties(analysis, basis)
    checks = region_checks(basis, analysis, selection.tie_bars, selection.unfit, selection.warnings)
    failing = [(check.name, check.member, check.status) for check in checks if check.status is not Status.PASS]
    assert not failing
    assert all(check.member.startswith("VGA1") for check in checks)


def test_every_tension_member_gets_a_selection() -> None:
    """Los tirantes y las barras mixed (las que tienen combinación de tracción) reciben barras (D-194)."""
    basis, analysis = _analysis()
    assert analysis.layout is not None
    tension = {member.bar for member in analysis.layout.members if member.tension_combination is not None}
    selection = select_ties(analysis, basis)
    assert {choice.bar for choice in selection.choices} == tension


def test_a_point_outside_the_element_is_incomplete() -> None:
    supports = [{"id": "A", "point": [250.0, -500.0], "fixed": [True, True]},
                {"id": "B", "point": [2750.0, 0.0], "fixed": [False, True]}]
    basis, analysis = _analysis(supports=supports)
    assert analysis.status is Status.INCOMPLETE
    checks = region_checks(basis, analysis, {}, {}, ())
    assert len(checks) == 1 and checks[0].status is Status.INCOMPLETE
    assert "fuera" in checks[0].errors[0].message
