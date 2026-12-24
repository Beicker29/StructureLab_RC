"""Los tirantes de las caras del cabezal, solo por las franjas de pilote a pilote (D-224), contra tests/oracles/derive_stm_steel_lines.py:
el cabezal isostático de tres pilotes en el LP, la máscara de las barras que pueden llevar acero, su escala en la GO y los nudos fijos."""

import json
import math
from collections.abc import Sequence
from dataclasses import replace
from itertools import combinations
from pathlib import Path
from typing import Any

import pytest
from test_pile_cap_stm_stack import _oracle_cap

from structurelab_rc.design.pile_cap.mesh_ties import TOP, MeshTie, failing_directions, mesh_shares, with_mesh_ties
from structurelab_rc.domain.pile_cap.stm import _movable
from structurelab_rc.mechanics.stm import geometry, solid
from structurelab_rc.mechanics.stm.geometry import GeometryOptions, optimize_geometry
from structurelab_rc.mechanics.stm.ground import GroundStructure, ground_structure
from structurelab_rc.mechanics.stm.layout import LayoutOptions, optimize_layout, steel_forbidden
from structurelab_rc.mechanics.stm.loads import nodal_forces
from structurelab_rc.model.footing import BarSet, Mat

ORACLE = json.loads((Path(__file__).parent / "oracles" / "mechanics" / "stm_steel_lines.json").read_text(encoding="utf-8"))
CASES = list(ORACLE["cases"])
Restraints = dict[int, tuple[bool, ...]]
UP, ALL = (False, False, True), (True, True, True)


def _options(piles: Sequence[Sequence[float]], lines: bool = True) -> LayoutOptions:
    zones = tuple((x, y, 100.0, 100.0) for x, y in piles)
    pairs = tuple(((a[0], a[1]), (b[0], b[1])) for a, b in combinations(piles, 2))
    return LayoutOptions(ORACLE["sigma_t"], ORACLE["sigma_c"], vertical_steel_zones=zones, vertical_angle=math.radians(5.0),
                         horizontal_steel_levels=((0.0, False),), steel_lines=pairs if lines else None)


def _cap(case: dict[str, Any], spacing: float) -> tuple[GroundStructure, Restraints, list[tuple[float, ...]], solid.PrismDomain]:
    """La malla con los pilotes en z = 0 y la carga arriba; los apoyos, verticales, más los mínimos de estabilidad."""
    domain = solid.prism([(-900.0, -600.0), (900.0, -600.0), (900.0, 1000.0), (-900.0, 1000.0)], (), 0.0, case["lever"])
    wanted = (*((x, y, 0.0) for x, y in case["piles"]), (*case["load"], case["lever"]))
    gs = ground_structure(domain, spacing, wanted)
    first, second, third, top = gs.extra_nodes
    restraints: Restraints = {first: ALL, second: (True, False, True), third: UP}
    return gs, restraints, [nodal_forces(len(gs.nodes), 3, {top: (0.0, 0.0, -case["P"])})], domain


def _on_a_side(piles: Sequence[Sequence[float]], *points: Sequence[float]) -> bool:
    def aside(p: Sequence[float], a: Sequence[float], b: Sequence[float]) -> float:
        return abs((b[0] - a[0]) * (p[1] - a[1]) - (b[1] - a[1]) * (p[0] - a[0])) / math.dist(a, b)

    return any(all(aside(p, a, b) <= 1e-3 for p in points) for a, b in combinations(piles, 2))


@pytest.mark.parametrize("name", CASES)
def test_three_piles_give_the_hand_solved_ties(name: str) -> None:
    """Con la pirámide y todas las barras entre sus cuatro nudos, los tirantes son los lados del triángulo con la fuerza de la mano."""
    case = ORACLE["cases"][name]
    nodes = (*((x, y, 0.0) for x, y in case["piles"]), (*case["load"], case["lever"]))
    bars = tuple(combinations(range(4), 2))
    gs = GroundStructure(3, nodes, bars, tuple(math.dist(nodes[a], nodes[b]) for a, b in bars))
    restraints: Restraints = {0: ALL, 1: (True, False, True), 2: UP}
    loads = [nodal_forces(4, 3, {3: (0.0, 0.0, -case["P"])})]
    found = optimize_layout(gs, restraints, loads, _options(case["piles"]))
    assert found.status == "optimal"
    forces = dict(zip(bars, found.forces[0], strict=True))
    for a, b, tie in case["ties"]:
        assert forces[a, b] == pytest.approx(tie, rel=1e-6)
    for pile, strut in enumerate(case["struts"]):
        assert forces[pile, 3] == pytest.approx(-strut, rel=1e-6)
    assert found.volume == pytest.approx(case["volume"], rel=1e-6)


@pytest.mark.parametrize("name", CASES)
def test_on_a_dense_mesh_the_ties_stay_on_the_sides(name: str) -> None:
    """En la malla densa el modelo puede afinar las bielas, pero ningún tirante sale de las líneas de pilote a pilote, ni después de la
    optimización geométrica."""
    case = ORACLE["cases"][name]
    gs, restraints, loads, domain = _cap(case, 350.0)
    options = _options(case["piles"])
    result = optimize_layout(gs, restraints, loads, options)
    assert result.status == "optimal" and result.volume <= case["volume"] * (1 + 1e-6)
    fixed = _movable(gs, restraints, loads, (0.0, case["lever"], None))
    refined = optimize_geometry(gs, restraints, loads, options, GeometryOptions(spacing=350.0, movable=fixed), domain)
    assert refined.status == "optimal"
    for layout in (result, refined.layout):
        ties = [member for member in layout.members if member.kind == "tie" and max(member.forces) > 1e-4 * case["P"]]
        assert ties
        for member in ties:
            assert _on_a_side(case["piles"], *(layout.nodes[node][:2] for node in member.nodes))


def test_only_bars_along_a_line_take_steel_on_the_faces() -> None:
    piles = [(0.0, 800.0), (-600.0, -400.0), (600.0, -400.0)]
    nodes = [(0.0, 800.0, 0.0), (-600.0, -400.0, 0.0), (600.0, -400.0, 0.0), (0.0, -400.0, 0.0), (0.0, 0.0, 0.0), (900.0, -400.0, 0.0),
             (-600.0, -400.0, 700.0), (600.0, -400.0, 700.0)]
    bars = tuple(combinations(range(len(nodes)), 2))
    lengths = tuple(math.dist(nodes[a], nodes[b]) for a, b in bars)
    gs = GroundStructure(3, tuple(nodes), bars, lengths)
    cosines = [tuple((nodes[b][i] - nodes[a][i]) / length for i in range(3)) for (a, b), length in zip(bars, lengths, strict=True)]
    free = {bar for bar, none in zip(bars, steel_forbidden(gs, cosines, _options(piles)), strict=True) if not none}
    assert free == {(0, 1), (0, 2), (1, 2), (1, 3), (2, 3), (1, 6), (2, 7)}  # los lados, sus tramos y las verticales de los pilotes
    anywhere = {bar for bar, none in zip(bars, steel_forbidden(gs, cosines, _options(piles, lines=False)), strict=True) if not none}
    assert free < anywhere and (0, 3) in anywhere


def test_the_geometry_optimization_scales_the_lines_and_keeps_the_layer_nodes() -> None:
    options = _options([(0.0, 600.0), (-600.0, -300.0), (600.0, -300.0)])
    assert geometry._scaled_options(options, 300.0).steel_lines == (((0.0, 2.0), (-2.0, -1.0)), ((0.0, 2.0), (2.0, -1.0)),
                                                                   ((-2.0, -1.0), (2.0, -1.0)))
    gs, restraints, loads, _ = _cap(ORACLE["cases"]["equilatero"], 350.0)
    lever = ORACLE["cases"]["equilatero"]["lever"]
    movable = _movable(gs, restraints, loads, (0.0, lever, None))
    assert movable and set(movable.values()) == {(False, False, False)}
    assert {round(gs.nodes[node][2], 6) for node in movable} == {0.0, lever}


# --- La malla, cuando las franjas no logran el equilibrio ---


def _two_piles(turn: float = 0.0) -> tuple[GroundStructure, Restraints, list[tuple[float, ...]], LayoutOptions]:
    """Los dos pilotes y los cuatro puntos de la columna; turn corre los de un lado en x (mm)."""
    case = ORACLE["two_piles"]
    points = [(x + (turn if y > 0 else 0.0), y, case["lever"]) for x, y in case["points"]]
    nodes = (*((x, y, 0.0) for x, y in case["piles"]), *points)
    bars = tuple(combinations(range(len(nodes)), 2))
    gs = GroundStructure(3, nodes, bars, tuple(math.dist(nodes[a], nodes[b]) for a, b in bars))
    loads = [nodal_forces(len(nodes), 3, {node: (0.0, 0.0, -case["P"] / 4) for node in range(2, 6)})]
    options = replace(_options(case["piles"]), horizontal_steel_levels=((0.0, False), (case["lever"], False)),
                      preferred_axes=((1.0, 0.0, 0.0), (0.0, 1.0, 0.0)))
    return gs, {0: ALL, 1: (False, True, True), 2: (False, True, False)}, loads, options


def test_two_piles_need_the_mesh_across_and_match_the_hand_solution() -> None:
    case = ORACLE["two_piles"]
    gs, restraints, loads, options = _two_piles()
    assert optimize_layout(gs, restraints, loads, options).status == "infeasible"
    found = optimize_layout(gs, restraints, loads, replace(options, mesh_steel=True))
    assert found.status == "optimal"
    forces = {frozenset(bar): force for bar, force in zip(gs.bars, found.forces[0], strict=True)}
    assert forces[frozenset((0, 1))] == pytest.approx(case["bottom_tie"], rel=1e-6)
    for pair in ((2, 3), (4, 5)):
        assert forces[frozenset(pair)] == pytest.approx(case["top_ties"], rel=1e-6)
    for pair in ((0, 2), (0, 3), (1, 4), (1, 5)):
        assert forces[frozenset(pair)] == pytest.approx(-case["strut"], rel=1e-6)


@pytest.mark.parametrize(("turn", "status"), [(10.0, "optimal"), (60.0, "infeasible")])
def test_the_mesh_takes_a_tie_within_the_chain_angle(turn: float, status: str) -> None:
    """Un tirante desviado 1.9° de las barras lo toma la malla; a 11° no (la tolerancia es de 5°)."""
    gs, restraints, loads, options = _two_piles(turn)
    assert optimize_layout(gs, restraints, loads, replace(options, mesh_steel=True)).status == status


def _meshed(spacing: float) -> tuple[Any, Any, list[MeshTie]]:
    case = ORACLE["mesh"]
    basis, cap = _oracle_cap()
    bars = BarSet(designation=case["bar"], spacing=spacing, end="hook90")
    cap = cap.model_copy(update={"lx": case["lx"], "ly": case["lx"], "h": case["h"], "cover": case["cover"],
                                 "top": Mat(first="x", x=bars, y=bars), "columns": ()})
    return basis, cap, [MeshTie(scenario, (index,), TOP, "y", at, tuple(span), case["width"], area)
                        for index, (scenario, at, span, area) in enumerate(case["ties"])]


def test_the_mesh_shares_its_bars_like_the_hand_solution() -> None:
    case = ORACLE["mesh"]
    basis, cap, ties = _meshed(case["spacing"])
    shares = mesh_shares(basis, cap, ties, case["node"], TOP)
    assert [share.count for share in shares] == case["counts"]
    assert [share.required for share in shares] == pytest.approx(case["required"])
    assert [share.load for share in shares] == pytest.approx(case["loads"])
    assert [share.fits for share in shares] == [load <= case["area"] for load in case["loads"]]
    assert failing_directions(basis, cap, ties, case["node"], TOP) == ("Tirantes de la malla (barras y)",)
    basis, denser, _ = _meshed(case["spacing"] / 2)
    assert failing_directions(basis, denser, ties, case["node"], TOP) == ()


def test_each_mesh_tie_gets_its_bars_and_keeps_the_others() -> None:
    case = ORACLE["mesh"]
    basis, cap, ties = _meshed(case["spacing"] / 2)
    found = with_mesh_ties(basis, cap, ties, case["node"], ({}, {}))
    assert [sorted(own) for own in found] == [[0, 1], [2]]
    areas = {spec.designation: spec.area_mm2 for spec in basis.bars}
    for tie, need in zip(ties, case["required"], strict=True):
        bars = found[tie.scenario][tie.bars[0]]
        assert bars.count * areas[bars.designation] >= need
        assert bars.centroid_depth == pytest.approx(case["cover"] + 1.5 * case["db"])
