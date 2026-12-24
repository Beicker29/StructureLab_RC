"""El pilote en tracción del cabezal con STM (D-225): dónde se anclan sus barras, la capa de franjas de pilote a pilote, los nudos de la
capa intermedia, las bielas que el modelo no puede usar y las barras superpuestas. Oráculo: tests/oracles/derive_stm_pile_tension.py."""

import importlib
import json
import math
from collections.abc import Sequence
from dataclasses import replace
from itertools import combinations
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from frozen_examples import frozen
from test_pile_cap_stm_lines import _along_piles
from test_pile_cap_stm_stack import _oracle_cap, _parts
from test_pile_cap_stm_tension import _project, _solve

from structurelab_rc.design.pile_cap.stm import anchored_span
from structurelab_rc.domain.footing.bands import PILES, layer_levels
from structurelab_rc.domain.footing.detailing import footing_runs
from structurelab_rc.domain.status import Status
from structurelab_rc.domain.strut_and_tie.region import reported_layout
from structurelab_rc.domain.strut_and_tie.solid_checks import strut_tie_angles
from structurelab_rc.mechanics.stm import geometry
from structurelab_rc.mechanics.stm.ground import GroundStructure
from structurelab_rc.mechanics.stm.layout import LayoutOptions, LayoutResult, StrutCut, optimize_layout, steel_forbidden
from structurelab_rc.mechanics.stm.loads import nodal_forces
from structurelab_rc.mechanics.stm.simplify import split_overlaps
from structurelab_rc.model.footing import Band, BandLayer, BarSet, Mat
from structurelab_rc.reporting.document.pile_cap import _pile_tension
from structurelab_rc.reporting.results import cap_stm_data

ORACLE = json.loads((Path(__file__).parent / "oracles" / "mechanics" / "stm_pile_tension.json").read_text(encoding="utf-8"))
stm_module: Any = importlib.import_module("structurelab_rc.domain.pile_cap.stm")
Restraints = dict[int, tuple[bool, ...]]
ALL, UP = (True, True, True), (False, True, True)
REL = 1e-6


def _ground(nodes: Sequence[tuple[float, float, float]], bars: Sequence[tuple[int, int]] | None = None) -> GroundStructure:
    pairs = tuple(combinations(range(len(nodes)), 2)) if bars is None else tuple(bars)
    return GroundStructure(3, tuple(nodes), pairs, tuple(math.dist(nodes[a], nodes[b]) for a, b in pairs))


def _forces(gs: GroundStructure, found: LayoutResult) -> dict[tuple[int, int], float]:
    assert found.status == "optimal"
    return dict(zip(gs.bars, found.forces[0], strict=True))


# --- El nudo donde el pilote que tira entrega su fuerza ---


def _pulling() -> tuple[GroundStructure, Restraints, list[tuple[float, ...]], LayoutOptions]:
    """Nudos: A abajo, en la capa y arriba; B abajo; la carga en la capa y arriba."""
    case = ORACLE["pulling"]
    s, c = case["s"], case["c"]
    gs = _ground([(-s, 0.0, 0.0), (-s, 0.0, case["zh"]), (-s, 0.0, case["zt"]), (s, 0.0, 0.0), (c, 0.0, case["zh"]), (c, 0.0, case["zt"])])
    options = LayoutOptions(ORACLE["sigma_t"], ORACLE["sigma_c"], vertical_steel_zones=((-s, 0.0, 50.0, 50.0),),
                            vertical_angle=math.radians(5.0), horizontal_steel_levels=((case["zh"], False), (case["zt"], False)))
    restraints: Restraints = {0: ALL, 3: UP, **dict.fromkeys((1, 2, 4, 5), (False, True, False))}
    return gs, restraints, [nodal_forces(6, 3, {5: (0.0, 0.0, -case["P"])})], options


@pytest.mark.parametrize(("ceiling", "expected"), [(math.inf, "free"), (ORACLE["pulling"]["zh"], "held")])
def test_the_pile_that_pulls_ends_where_its_bars_are_anchored(ceiling: float, expected: str) -> None:
    """Sin límite, el nudo va arriba; con las barras ancladas solo hasta la capa, ahí, y el tirante horizontal crece con el brazo."""
    gs, restraints, loads, options = _pulling()
    hand = ORACLE["pulling"][expected]
    found = optimize_layout(gs, restraints, loads, replace(options, vertical_steel_ceilings=(ceiling,)))
    forces = _forces(gs, found)
    node, load = (2, 5) if expected == "free" else (1, 4)
    assert forces[node, load] == pytest.approx(hand["tie"], rel=REL)
    assert forces[node, 3] == pytest.approx(hand["back"], rel=REL)
    assert forces[3, load] == pytest.approx(hand["down"], rel=REL)
    assert found.reactions[0][0][2] == pytest.approx(-hand["pile"], rel=REL)
    assert found.volume == pytest.approx(hand["volume"], rel=REL)


def test_the_ceiling_only_stops_the_verticals_of_its_zone() -> None:
    gs, _, _, options = _pulling()
    cosines = [tuple((gs.nodes[b][i] - gs.nodes[a][i]) / length for i in range(3))
               for (a, b), length in zip(gs.bars, gs.lengths, strict=True)]
    limited = replace(options, vertical_steel_ceilings=(ORACLE["pulling"]["zh"],))
    before, after = (dict(zip(gs.bars, steel_forbidden(gs, cosines, own), strict=True)) for own in (options, limited))
    assert {bar for bar in gs.bars if after[bar] and not before[bar]} == {(0, 2), (1, 2)}
    assert not after[0, 1] and not after[2, 5]


# --- Las bielas que el modelo no puede usar ---


def _flat() -> tuple[GroundStructure, Restraints, list[tuple[float, ...]], LayoutOptions]:
    """Abajo, los nudos 0 a 4 cada s/2; arriba, el 5, el 6 (con la carga) y el 7 sobre los tres de en medio."""
    case = ORACLE["flat"]
    s, z = case["s"], case["z"]
    gs = _ground([*((k * s / 2, 0.0, 0.0) for k in range(-2, 3)), *((k * s / 2, 0.0, z) for k in range(-1, 2))])
    options = LayoutOptions(ORACLE["sigma_t"], ORACLE["sigma_c"],
                            vertical_steel_zones=((-s / 2, 0.0, 50.0, 50.0), (s / 2, 0.0, 50.0, 50.0)),
                            vertical_angle=math.radians(5.0), horizontal_steel_levels=((0.0, False),))
    restraints: Restraints = {0: ALL, 4: UP, **dict.fromkeys((1, 2, 3, 5, 6, 7), (False, True, False))}
    return gs, restraints, [nodal_forces(8, 3, {6: (0.0, 0.0, -case["P"])})], options


def _tie_at(gs: GroundStructure, forces: dict[tuple[int, int], float], x: float) -> float:
    """La fuerza del tirante inferior en x: la suma de las barras de abajo que pasan por ahí."""
    low = {node for node, point in enumerate(gs.nodes) if point[2] == 0.0}
    return sum(force for (a, b), force in forces.items() if {a, b} <= low and gs.nodes[a][0] < x < gs.nodes[b][0])


def test_a_flat_strut_is_replaced_by_the_two_panel_model() -> None:
    case = ORACLE["flat"]
    s = case["s"]
    gs, restraints, loads, options = _flat()
    direct = _forces(gs, optimize_layout(gs, restraints, loads, options))
    assert direct[0, 6] == pytest.approx(case["direct"]["strut"], rel=REL)
    assert _tie_at(gs, direct, -0.6 * s) == pytest.approx(case["direct"]["tie"], rel=REL)

    cuts = tuple(StrutCut((x, 0.0, 0.0), (1.0, 0.0, 0.0), math.radians(case["cut"])) for x in (-s, s))
    found = optimize_layout(gs, restraints, loads, replace(options, strut_cuts=cuts))
    panels, hand = _forces(gs, found), case["panels"]
    for bar in ((1, 6), (3, 6), (0, 5), (4, 7)):
        assert panels[bar] == pytest.approx(hand["strut"], rel=REL)
    assert panels[1, 5] == pytest.approx(hand["hanger"], rel=REL)
    assert panels[5, 6] == pytest.approx(hand["chord"], rel=REL)
    assert _tie_at(gs, panels, -0.6 * s) == pytest.approx(hand["outer_tie"], rel=REL)
    assert _tie_at(gs, panels, -0.1 * s) == pytest.approx(hand["inner_tie"], rel=REL)
    assert found.volume == pytest.approx(hand["volume"], rel=REL)
    at_supports = [angle for node, _, angle, _ in strut_tie_angles(found) if node in {0, 4}]
    assert at_supports and min(at_supports) == pytest.approx(hand["angle"], abs=1e-6)


def test_a_cut_does_not_stop_the_ties() -> None:
    """El corte es de la biela: la misma barra sigue como tirante."""
    gs, restraints, loads, options = _flat()
    s = ORACLE["flat"]["s"]
    everywhere = StrutCut((-s, 0.0, 0.0), (1.0, 0.0, 0.0), math.radians(35.0))
    forces = _forces(gs, optimize_layout(gs, restraints, loads, replace(options, strut_cuts=(everywhere,))))
    assert _tie_at(gs, forces, -0.6 * s) > 0


def test_the_geometry_optimization_scales_the_ceilings_and_the_cuts() -> None:
    options = LayoutOptions(315.0, 14.0, vertical_steel_zones=((0.0, 0.0, 100.0, 100.0),) * 2, vertical_steel_ceilings=(math.inf, 900.0),
                            strut_cuts=(StrutCut((300.0, -600.0, 0.0), (0.0, 1.0, 0.0), 0.4),))
    scaled = geometry._scaled_options(options, 300.0)
    assert scaled.vertical_steel_ceilings == (math.inf, 3.0)
    assert scaled.strut_cuts == (StrutCut((1.0, -2.0, 0.0), (0.0, 1.0, 0.0), 0.4),)


def _fake(volume: float) -> tuple[Any, ...]:
    class _Layout:
        def __init__(self) -> None:
            self.volume = volume

    return _Layout(), (), (), []


@pytest.mark.parametrize(("volumes", "faults", "chosen"), [
    ((100.0, 105.0), (2, 0), 1),  # el arreglo cuesta poco y no deja casos
    ((100.0, 160.0), (2, 0), 0),  # cuesta demasiado: el primero
    ((100.0, 104.0, 105.0, 106.0, 107.0), (3, 2, 2, 4, 3), 1),  # el que menos deja; el primero si empatan
    ((100.0,), (0,), 0)])
def test_the_repair_keeps_the_model_with_fewest_faults(monkeypatch: pytest.MonkeyPatch, volumes: tuple[float, ...], faults: tuple[int, ...],
                                                       chosen: int) -> None:
    solved = [_fake(volume) for volume in volumes]
    pending = iter(solved)
    asked = []

    def solve(_cap: Any, _problem: Any, options: LayoutOptions, _given: Any) -> Any:
        asked.append(len(options.strut_cuts))
        return next(pending)

    def found(item: Any) -> list[StrutCut]:
        index = next(k for k, other in enumerate(solved) if other is item)
        return [StrutCut((float(index), float(k), 0.0), (1.0, 0.0, 0.0), 0.4) for k in range(faults[index])]

    monkeypatch.setattr(stm_module, "_solve", solve)
    options = LayoutOptions(315.0, 14.0)
    assert stm_module._solve_open(None, None, options, None, found) is solved[chosen]
    assert asked[0] == 0 and asked == sorted(asked)  # los cortes se acumulan


# --- Las barras superpuestas ---


def _overlapped(gs: GroundStructure) -> LayoutResult:
    case = ORACLE["overlap"]
    loads = [nodal_forces(3, 3, {1: (-case["F1"], 0.0, 0.0), 2: (case["F2"], 0.0, 0.0)})]
    held: Restraints = {0: ALL, 1: UP, 2: UP}
    options = LayoutOptions(ORACLE["sigma_t"], ORACLE["sigma_c"])
    return reported_layout(gs, held, loads, optimize_layout(gs, held, loads, options), options, [])


def test_overlapping_bars_become_one_piece_with_the_sum_of_their_forces() -> None:
    case = ORACLE["overlap"]
    found = _overlapped(_ground([(x, 0.0, 0.0) for x in case["x"]], [(0, 2), (1, 2)]))
    assert {tuple(sorted(member.nodes)): member.forces[0] for member in found.members} == pytest.approx(
        {(0, 1): case["first"], (1, 2): case["second"]}, rel=REL)


def test_bars_that_do_not_overlap_are_not_split() -> None:
    case = ORACLE["overlap"]
    apart = _ground([(x, 0.0, 0.0) for x in case["x"]], [(0, 1), (1, 2)])
    found = _overlapped(apart)
    assert {tuple(sorted(member.nodes)) for member in found.members} == {(0, 1), (1, 2)}
    assert split_overlaps(apart, found, 1e-9) is None


# --- Cotas y largos, con la mano ---


@pytest.mark.parametrize("folder", ["aci_318_25", "nsr_10"])
def test_the_layer_level_is_the_bar_end_less_its_development(folder: str) -> None:
    hand = ORACLE["hooks"]
    data = json.loads(frozen(folder, "cabezales", "cabezal_stm_tres_pilotes.json").read_text(encoding="utf-8"))
    basis, cap, _ = _parts(data)
    bars = BarSet(designation="#5", spacing=300.0, end="hook90")
    cap = cap.model_copy(update={"h": hand["h"], "cover": hand["cover"], "top": Mat(first="x", x=bars, y=bars)})
    assert basis.materials.fc == hand["fc"] and cap.pile.anchorage.designation == "#6"
    assert stm_module._hung_level(basis, cap) == pytest.approx(hand[folder]["level"])
    bare = cap.model_copy(update={"pile": cap.pile.model_copy(update={"anchorage": None})})
    assert stm_module._hung_level(basis, bare) is None


@pytest.mark.parametrize("folder", ["aci_318_25", "nsr_10"])
def test_a_row_of_the_middle_layer_ends_where_a_bar_is_anchored(folder: str) -> None:
    hand = ORACLE["hooks"]
    _, cap = _oracle_cap()
    cap = cap.model_copy(update={"stm": cap.stm.model_copy(update={
        "reinforcement": cap.stm.reinforcement.model_copy(update={"bars": ("#5",), "end": "hook90"})})})
    data = json.loads(frozen(folder, "cabezales", "cabezal_stm_escenarios.json").read_text(encoding="utf-8"))
    basis, *_ = _parts(data)
    limits = anchored_span(basis, cap, ((100.0, 50.0), 0), (300.0, hand["h"] / 2))
    assert limits == pytest.approx((-hand[folder]["row"], hand[folder]["row"]))
    assert anchored_span(basis, cap, ((900.0, 50.0), 0), (300.0, hand["h"] / 2))[1] == 900.0  # nunca antes del punto


def test_the_strips_of_the_layer_stack_around_its_level() -> None:
    case = ORACLE["stacked"]
    diameters = {"#5": 15.9, "#6": 19.1, "#8": 25.4}
    bands = tuple(Band(start=(-900.0, 0.0), end=(900.0, 0.0), width=400.0, designation=name, count=count, level=level, layer_spacing=25.0)
                  for level, name, count in case["strips"])
    assert layer_levels(BandLayer(level=case["level"], bands=bands), PILES, diameters) == pytest.approx(case["levels"])


# --- El cabezal de tres pilotes completo ---


@pytest.fixture(scope="module", params=["aci_318_25", "nsr_10"])
def hung(request: pytest.FixtureRequest) -> tuple[Any, Any, Any, list[Any]]:
    data = json.loads(frozen(request.param, "cabezales", "cabezal_stm_tres_pilotes.json").read_text(encoding="utf-8"))
    return _solve(data, data["pile_caps"][0]["h"], data["pile_caps"][0]["columns"][0]["cx"])


def test_three_piles_with_one_in_tension_pass(hung: tuple[Any, Any, Any, list[Any]]) -> None:
    """Con h = 1350 (el ejemplo congelado, D-226), sin la capa, no se anclaban las barras del pilote que tira."""
    basis, _, analysis, checks = hung
    model = analysis.stm
    assert [check for check in checks if check.status is not Status.PASS] == []
    assert model.unanchored == () and model.hung is not None
    assert model.hung <= stm_module._hung_level(basis, model.cap) + 1e-6
    assert model.pulling == ("P2",) and cap_stm_data(model)["pile_tension"]["piles"] == ["P2"]


def test_the_layer_has_one_strip_per_pair_of_piles(hung: tuple[Any, Any, Any, list[Any]]) -> None:
    """Ni torcidas ni repetidas: dos tirantes superpuestos del modelo son la misma franja."""
    model = hung[2].stm
    strips = [band for band in model.reinforcement.bands if band.face == PILES]
    assert len(strips) == 3 and all(_along_piles(model.cap, band) and band.width == model.cap.pile.size for band in strips)
    lines = {round(math.degrees(math.atan2(b.end[1] - b.start[1], b.end[0] - b.start[0])) % 180.0, 1) % 180.0 for b in strips}
    assert len(lines) == 3
    assert len({band.level for band in strips}) == 3
    middle = [band for band in model.reinforcement.bands if band.face == "intermedia"]
    places = [(round(b.start[0]), round(b.start[1]), round(b.end[0]), round(b.end[1])) for b in middle]
    assert len(set(places)) == len(places)


def test_the_pile_ties_stop_at_the_layer(hung: tuple[Any, Any, Any, list[Any]]) -> None:
    model = hung[2].stm
    piles = [(pile.x, pile.y) for pile in model.cap.piles]
    tops = []
    for scenario in model.scenarios:
        for member in scenario.layout.members:
            a, b = (scenario.layout.nodes[node] for node in member.nodes)
            over = any(math.dist(a[:2], at) < 1.0 and math.dist(b[:2], at) < 1.0 for at in piles)
            if over and max(member.forces) > 1.0:
                tops.append(max(a[2], b[2]))
    assert tops and max(tops) <= model.hung + 0.1


def test_the_layers_do_not_share_their_height(hung: tuple[Any, Any, Any, list[Any]]) -> None:
    basis, _, analysis, _ = hung
    cap = analysis.stm.cap
    assert stm_module._stack_checks(basis, cap) == []
    middle = cap.model_copy(update={"pile_layer": cap.pile_layer.model_copy(update={"level": cap.middle.level + 5.0})})
    assert any(check.status is Status.FAIL and "ocupan la misma altura" in check.note for check in stm_module._stack_checks(basis, middle))


def test_the_layer_is_detailed_drawn_and_reported(hung: tuple[Any, Any, Any, list[Any]]) -> None:
    basis, _, analysis, _ = hung
    cap = analysis.stm.cap
    runs = [run for run in footing_runs(basis, cap, None) if "pilotes" in run.group]
    counts = {f"franja pilotes {index}": band.count for index, band in enumerate(cap.pile_layer.bands, 1)}
    for group, count in counts.items():
        assert sum(run.count for run in runs if run.group.startswith(group)) == count
    text = _pile_tension({"layer [mm]": 930.0, "piles": ["P2"]})
    assert "P2" in text and "930" in text and "ℓdh" in text


# --- El tope de los tirantes de los pilotes en la búsqueda ---


class _Model:
    """Un CapStm mínimo para la búsqueda."""

    def __init__(self, status: Status, hung: float | None, unanchored: tuple[str, ...] = (), has_model: bool = True) -> None:
        self.status, self.hung, self.unanchored, self.has_model = status, hung, unanchored, has_model
        self.checks: tuple[Any, ...] = ()
        self.reinforcement = SimpleNamespace(depth=200.0)
        self.cap = SimpleNamespace(columns=(SimpleNamespace(starters=("propuestas",)),))


def test_the_first_attempt_that_needs_the_ceiling_keeps_it_for_the_next(monkeypatch: pytest.MonkeyPatch) -> None:
    """El intento cuyas barras de pilote no se anclan arriba se repite con el tope, desde el armado que propuso; los siguientes lo llevan
    desde el principio."""
    calls: list[tuple[Any, float | None]] = []

    def settled(*args: Any, hung: float | None = None) -> _Model:
        calls.append((args[4], hung))
        rise = args[4][1]
        if rise == 0.0:
            return _Model(Status.FAIL, None)  # falla por otra cosa: no hace falta el tope
        if rise == 50.0:
            return _Model(Status.FAIL, hung, () if hung else ("P1",))
        return _Model(Status.PASS, hung)

    monkeypatch.setattr(stm_module, "_settled", settled)
    monkeypatch.setattr(stm_module, "_hung_level", lambda _basis, _cap: 780.0)
    tried = stm_module._raised(None, None, None, None, ((("supuestas",),), 260.0, (0.0, 50.0, 100.0, 150.0), None))
    assert [(given[1], hung) for given, hung in calls] == [(0.0, None), (50.0, None), (50.0, 780.0), (100.0, 780.0)]
    assert calls[2][0] == ((("propuestas",),), 50.0, 200.0)
    assert [built.status for built in tried] == [Status.FAIL, Status.FAIL, Status.PASS]


@pytest.mark.parametrize(("height", "column"), [(1200.0, 600.0), (1250.0, 800.0)])
def test_other_columns_pass_when_the_pile_bars_stop_where_they_are_anchored(height: float, column: float) -> None:
    """El cabezal de cuatro pilotes con el sismo completo: el modelo con la capa intermedia colgaba fuerzas pequeñas de las barras del
    pilote hasta los nudos superiores, donde no se anclan, y solo la columna de 700 cumplía."""
    _, _, analysis, checks = _solve(_project(), height, column)
    model = analysis.stm
    assert [check for check in checks if check.status is not Status.PASS] == []
    assert model.hung is not None
    assert (model.reinforcement.pile_layer is not None) is bool(model.pulling)
