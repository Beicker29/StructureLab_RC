"""El acomodo en planta del armado que propone el STM (D-221): en los cabezales, contra tests/oracles/derive_bar_placing.py y casos a
mano; en las regiones 2D, la malla descontada del ancho útil y la pata del gancho."""

import json
import math
from pathlib import Path
from typing import Any

import pytest
from stm_cases import deep_beam
from test_pile_cap_stm_stack import _data, _oracle_cap, _parts

from structurelab_rc.codes.registry import PROFILES
from structurelab_rc.design.pile_cap.stm import clear_top
from structurelab_rc.design.strut_and_tie.ties import _width
from structurelab_rc.domain.basis import Basis
from structurelab_rc.domain.footing.bands import band_lines
from structurelab_rc.domain.pile_cap.placing import (
    CLASH,
    clashing_rows,
    overlapping,
    pile_ring,
    placing_checks,
    strip_slots,
)
from structurelab_rc.domain.pile_cap.starters import bar_legs, place_starters
from structurelab_rc.domain.status import Status
from structurelab_rc.domain.strut_and_tie.details import TieBars
from structurelab_rc.domain.strut_and_tie.ends import leg_check, leg_room
from structurelab_rc.mechanics.stm.solid import segment_distance
from structurelab_rc.model.footing import Band, BarSet, Dowels, Mat
from structurelab_rc.model.loader import validate_input
from structurelab_rc.model.pile_cap import BandLayer, PileAnchorage
from structurelab_rc.model.project import Project
from structurelab_rc.setup import load_engine

ORACLE = json.loads((Path(__file__).parent / "oracles" / "mechanics" / "bar_placing.json").read_text(encoding="utf-8"))
BARS = load_engine().bars
SPECS = {spec.designation: spec for spec in BARS}


def _placed(bars: tuple[str, int] = ("#8", 12), dowels: Dowels | None = None) -> tuple[Basis, Any]:
    """El cabezal del oráculo de la pila, con las barras que entran bajo su columna de 700."""
    basis, cap = _oracle_cap(bars=bars)
    own = cap.columns[0]
    column = own.model_copy(update={"starters": place_starters(basis, cap, own, dowels)})
    return basis, cap.model_copy(update={"columns": (column,)})


def _strip(y: float, name: str, count: int, **changes: Any) -> Band:
    base: dict[str, Any] = {"start": (-900.0, y), "end": (900.0, y), "width": 400.0, "designation": name, "count": count, "layers": 1,
                            "level": 0, "layer_spacing": 25.0}
    return Band(**(base | changes))


def _failed(basis: Basis, cap: Any) -> list[str]:
    checks = placing_checks(basis, cap)
    assert checks and {check.name for check in checks} == {CLASH}
    return [check.note for check in checks if check.status is Status.FAIL]


# --- Las patas de los ganchos bajo la columna ---


def test_the_legs_go_in_two_levels_and_pass_side_by_side() -> None:
    basis, cap = _placed()
    column = cap.columns[0]
    (bar,) = column.starters
    db = SPECS["#8"].diameter_mm
    assert (bar.rise, bar.seat) == (db, bar.foot + db)
    legs = bar_legs(basis, column)
    assert len(legs) == 12 and [leg.along for leg in legs].count("x") == 8  # las 4 esquinas y las 2 interiores de cada lado en y
    turns = {round(math.atan2(min(abs(leg.end[0] - leg.start[0]), abs(leg.end[1] - leg.start[1])),
                              max(abs(leg.end[0] - leg.start[0]), abs(leg.end[1] - leg.start[1]))), 9) for leg in legs}
    turn = math.asin(db / (2 * bar.line[0]))
    assert turns == {round(turn, 9)}
    if bar.line[0] == pytest.approx(ORACLE["legs"]["line"], abs=0.5):
        assert turn == pytest.approx(ORACLE["legs"]["turn"], rel=2e-3)
    for along in ("x", "y"):
        own = [leg for leg in legs if leg.along == along]
        assert min(segment_distance(a.start, a.end, b.start, b.end) for a in own for b in own if a is not b) >= db - 1e-6
    assert _failed(basis, cap) == []


def test_legs_in_one_level_clash() -> None:
    """Sin los dos niveles, las patas de las dos direcciones ocuparían el mismo sitio (lo que hacía el programa antes de D-221)."""
    basis, cap = _placed()
    column = cap.columns[0]
    legs = bar_legs(basis, column)
    lower, upper = ([leg for leg in legs if leg.along == along] for along in "xy")
    assert min(segment_distance(a.start, a.end, b.start, b.end) for a in lower for b in upper) < 1.0


def test_four_corner_bars_need_one_level() -> None:
    _, cap = _placed(("#8", 4))
    assert [item.rise for item in cap.columns[0].starters] == [0.0]


def test_the_dowels_do_not_touch_the_column_bars() -> None:
    basis, cap = _placed(dowels=Dowels(designation="#5", count=8, end="hook90"))
    assert [item.group for item in cap.columns[0].starters] == ["column", "dowels"]
    assert _failed(basis, cap) == []


# --- Las barras del pilote ---


def test_the_pile_bars_sit_inside_the_cover_and_the_transverse_bar() -> None:
    """Pilote de 400 con 6 #6, a 75 mm: 200 − 75 − estribo − 19.1/2; con el recubrimiento declarado, el suyo."""
    basis, cap = _oracle_cap()
    piles = cap.pile.model_copy(update={"size": 400.0, "anchorage": PileAnchorage(designation="#6", count=6)})
    cap = cap.model_copy(update={"pile": piles})
    tie = SPECS[basis.profile.detailing.min_column_tie(SPECS["#6"].diameter_mm)].diameter_mm
    ring = pile_ring(basis, cap)
    assert ring is not None
    assert ring == (pytest.approx(200.0 - 75.0 - tie - SPECS["#6"].diameter_mm / 2), 6, SPECS["#6"].diameter_mm)
    given = pile_ring(basis, cap.model_copy(update={"pile": piles.model_copy(update={"cover": 50.0})}))
    assert given is not None and given[0] == pytest.approx(ring[0] + 25.0)
    assert pile_ring(basis, cap.model_copy(update={"pile": piles.model_copy(update={"anchorage": None})})) is None


@pytest.mark.parametrize("profile", ["aci_318_25", "nsr_10"])
def test_the_pile_cover_is_an_optional_input(profile: str) -> None:
    data = _data(profile)
    basis, cap, _ = _parts(data)
    assert cap.pile.cover is None and "cover" not in cap.pile.model_dump()
    data["pile_caps"][0]["pile"]["cover"] = 60.0
    _, cap, _ = _parts(data)
    assert cap.pile.model_dump()["cover"] == 60.0
    assert basis.profile.detailing.pile_min_cover() == 75.0


def _on_a_pile(name: str, count: int, layers: int = 1) -> tuple[Basis, Any]:
    """Una franja de 400 sobre la fila de pilotes de 400 con 6 #6, como el caso «6#6» del oráculo."""
    basis, cap = _placed()
    pile = cap.pile.model_copy(update={"size": 400.0, "anchorage": PileAnchorage(designation="#6", count=6)})
    strip = _strip(cap.piles[0].y, name, count, layers=layers)
    return basis, cap.model_copy(update={"pile": pile, "bottom": cap.bottom.model_copy(update={"bands": (strip,)})})


@pytest.mark.parametrize(("name", "case"), [("#6", "6#6 con #6"), ("#7", "6#6 con #7")])
def test_a_bottom_strip_fits_between_the_pile_bars_with_any_turn(name: str, case: str) -> None:
    room = ORACLE["rings"][case]["slots"]
    basis, cap = _on_a_pile(name, room)
    band = cap.bottom.bands[0]
    assert strip_slots(basis, cap, (band.start, band.end, band.width), "inferior", SPECS[name].diameter_mm) == room
    assert _failed(basis, cap) == []
    basis, cap = _on_a_pile(name, 2 * room, 2)
    assert _failed(basis, cap) == []
    basis, cap = _on_a_pile(name, room + 1)
    (note,) = _failed(basis, cap)
    assert "franja inferior 1" in note and "75 mm, supuesto" in note and "cualquier giro" in note


# --- Las barras de la columna con lo que las cruza ---


@pytest.mark.parametrize("face", ["top", "middle"])
def test_the_strips_move_to_pass_between_the_column_bars(face: str) -> None:
    """La franja de 400 centrada en la línea de barras de un lado de la columna: su barra central caería sobre ellas."""
    basis, cap = _placed()
    line = cap.columns[0].starters[0].line[0]
    strip = _strip(line, "#8", 3)
    bar = BarSet(designation="#5", spacing=150.0, end="hook90")
    owner = (Mat(first="x", x=bar, y=bar, bands=(strip,)) if face == "top"
             else BandLayer(level=800.0, bands=(strip,)))
    cap = cap.model_copy(update={face: owner})
    lines = band_lines(basis, cap, strip, {"top": "superior", "middle": "intermedia"}[face])
    assert len(lines) == 3 and all(start[1] == pytest.approx(end[1]) for start, end in lines)
    db = SPECS["#8"].diameter_mm
    assert min(abs(start[1] - line) for start, _ in lines) >= db - 1e-4  # entre ejes, un diámetro: se pueden tocar
    assert not [note for note in _failed(basis, cap) if "franja" in note]


def test_the_top_mesh_moves_between_the_column_bars() -> None:
    basis, cap = _placed()
    bar = BarSet(designation="#5", spacing=200.0, end="hook90")
    cap = cap.model_copy(update={"top": Mat(first="x", x=bar, y=bar, bands=())})
    found = clear_top(basis, cap, cap.top)
    cap = cap.model_copy(update={"top": found})
    assert clashing_rows(basis, cap) == [] and _failed(basis, cap) == []


def test_strips_that_overlap_in_plan_need_two_levels() -> None:
    first, second = ((-900.0, 0.0), (900.0, 0.0), 400.0), ((-900.0, 300.0), (900.0, 300.0), 400.0)
    assert overlapping(first, second)
    assert not overlapping(first, ((-900.0, 400.0), (900.0, 400.0), 400.0))
    basis, cap = _placed()
    both = (_strip(0.0, "#8", 5), _strip(200.0, "#8", 5, end=(900.0, 210.0)))
    clash = cap.model_copy(update={"bottom": cap.bottom.model_copy(update={"bands": both})})
    assert any("mismo nivel" in note for note in _failed(basis, clash))
    apart = (both[0], both[1].model_copy(update={"level": 1}))
    assert _failed(basis, cap.model_copy(update={"bottom": cap.bottom.model_copy(update={"bands": apart})})) == []


# --- Regiones 2D ---


def _beam(**changes: Any) -> tuple[Basis, Any]:
    project = validate_input(deep_beam("aci-318-25", **changes), Project)
    return Basis(PROFILES[project.profile], project.materials, BARS, project.seismic.level), project.stm_regions[0]


def test_the_mesh_takes_width_from_the_ties() -> None:
    """Malla #4 a 0° y 90° en las dos caras: 2 · 2 · 12.7 mm menos de ancho; sin malla, todo el espesor."""
    basis, region = _beam()
    room, fits = _width(region, basis)
    assert room == pytest.approx(region.thickness - 4 * SPECS["#4"].diameter_mm) and fits is None
    assert _width(region.model_copy(update={"mesh": None}), basis) == (region.thickness, None)


def test_an_inner_plane_splits_the_tie_bars() -> None:
    """Con un solo plano (o tres), el del centro ocupa el sitio de la barra central de una capa apretada."""
    basis, region = _beam(thickness=300.0)
    single = region.model_copy(update={"mesh": region.mesh.model_copy(update={"planes": 1})})
    room, fits = _width(single, basis)
    assert room == region.thickness and fits is not None
    free = room - 2 * region.reinforcement.side_cover
    db, clear = SPECS["#8"].diameter_mm, region.reinforcement.clear_spacing
    most = max(count for count in range(1, 9) if count * db + (count - 1) * clear <= free)
    assert fits(0, 2, db) and not fits(0, most + 1, db)
    room, fits = _width(region.model_copy(update={"mesh": region.mesh.model_copy(update={"planes": 3})}), basis)
    assert room == pytest.approx(region.thickness - 4 * SPECS["#4"].diameter_mm) and fits is not None


def test_the_leg_of_a_tie_fits_in_the_depth_of_the_region() -> None:
    """Tirante inferior a 75 mm de la cara, de extremo a extremo: la pata sube hasta la cara superior menos el recubrimiento."""
    basis, region = _beam()
    xs, ys = [x for x, _ in region.outline], [y for _, y in region.outline]
    axis = ((min(xs) + 200.0, 75.0), (max(xs) - 200.0, 75.0))
    room = leg_room(region, axis)
    assert room == pytest.approx(max(ys) - 75.0 - region.reinforcement.side_cover)
    hook = TieBars("#8", 2, 75.0, end="hook90", cover=50.0)
    (check,) = leg_check(basis, region, {"barra 0": (hook, room)})
    assert check.status is Status.PASS and check.capacity == room
    (check,) = leg_check(basis, region, {"barra 0": (hook, 300.0)})
    assert check.status is Status.FAIL and "barra 0" in check.note
    straight = TieBars("#8", 2, 75.0, end="straight", cover=50.0)
    assert leg_check(basis, region, {"barra 0": (straight, 10.0)}) == []
