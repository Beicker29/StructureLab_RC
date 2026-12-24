"""Acomodo en planta de barras que se cruzan (D-221), contra tests/oracles/derive_bar_placing.py."""

import json
import math
from pathlib import Path
from typing import Any

import pytest

from structurelab_rc.mechanics.bar_placing import (
    across,
    even_positions,
    fitted_positions,
    interleaved_points,
    perimeter_points,
    ring_slots,
    shifted_row,
    slots,
)

ORACLE = json.loads((Path(__file__).parent / "oracles" / "mechanics" / "bar_placing.json").read_text(encoding="utf-8"))
GRID = 0.051  # mm: la rejilla del oráculo


def _obstacles(data: list[Any]) -> list[tuple[float, float]]:
    return [(v, d) for v, d in data[3]]


@pytest.mark.parametrize("count", list(ORACLE["perimeter"]))
def test_the_bars_of_a_contour(count: str) -> None:
    case = ORACLE["perimeter"][count]
    found = perimeter_points(tuple(case["line"]), int(count))
    assert [value for point in found for value in point] == pytest.approx([value for point in case["points"] for value in point])


@pytest.mark.parametrize("count", range(1, 21))
def test_every_contour_has_its_bars_apart(count: int) -> None:
    points = perimeter_points((300.0, 200.0), count)
    assert len(points) == len(set(points)) == count
    assert all(abs(abs(x) - 300.0) < 1e-9 or abs(abs(y) - 200.0) < 1e-9 for x, y in points)


@pytest.mark.parametrize("count", ["4", "8"])
def test_the_dowels_go_in_the_gaps(count: str) -> None:
    case = ORACLE["dowels"]
    others = [tuple(point) for point in ORACLE["perimeter"][case["others"]]["points"]]
    found = interleaved_points(tuple(case["line"]), int(count), others)
    assert [value for point in found for value in point] == pytest.approx([value for point in case[count] for value in point])


def test_more_dowels_than_gaps_share_them() -> None:
    others = perimeter_points((238.0, 238.0), 8)
    found = interleaved_points((225.0, 225.0), 16, others)
    assert len(set(found)) == 16
    assert min(math.dist(a, b) for a in found for b in others) > 70.0


@pytest.mark.parametrize("name", list(ORACLE["fits"]))
def test_the_room_between_bars_matches_the_oracle(name: str) -> None:
    case = ORACLE["fits"][name]
    width, db, clear, _ = case["data"]
    assert slots(width, db, clear, _obstacles(case["data"])) == case["slots"]


@pytest.mark.parametrize("count", [1, 2, 3, 4, 5])
@pytest.mark.parametrize("name", list(ORACLE["fits"]))
def test_the_bars_move_as_little_as_possible(name: str, count: int) -> None:
    case = ORACLE["fits"][name]
    width, db, clear, _ = case["data"]
    obstacles = _obstacles(case["data"])
    found, expected = fitted_positions(count, width, db, clear, obstacles), case["shift"][str(count)]
    if expected is None:
        assert found is None
        return
    assert found is not None
    moves = [abs(a - b) for a, b in zip(found, even_positions(count, width, db), strict=True)]
    assert max(moves) == pytest.approx(expected, abs=GRID)
    assert all(b - a >= db + clear - 1e-5 for a, b in zip(found[:-1], found[1:], strict=True))
    assert all(abs(u - v) >= (db + d) / 2 - 1e-5 for u in found for v, d in obstacles)
    assert all(abs(u) <= (width - db) / 2 + 1e-5 for u in found)


@pytest.mark.parametrize("name", list(ORACLE["rings"]))
def test_any_turn_of_the_pile_matches_the_oracle(name: str) -> None:
    case = ORACLE["rings"][name]
    width, db, clear, radius, count, own, offset = case["data"]
    found = ring_slots(width, offset, (radius, count, own), db, clear)
    assert case["swollen"] <= found <= case["slots"]
    assert ring_slots(width, -offset, (radius, count, own), db, clear) == found


def test_only_the_bars_in_the_strip_count() -> None:
    points = [((100.0, 0.0), 20.0), ((100.0, 90.0), 20.0), ((100.0, 111.0), 20.0), ((-11.0, 0.0), 20.0), ((900.0, 50.0), 20.0)]
    assert across((0.0, 0.0), (500.0, 0.0), points, 200.0) == ((0.0, 20.0), (90.0, 20.0))
    turned = across((0.0, 0.0), (300.0, 300.0), [((100.0, 200.0), 20.0)], 200.0)
    assert turned == ((pytest.approx(100.0 / math.sqrt(2)), 20.0),)


def test_a_row_moves_whole_and_only_if_it_must() -> None:
    row = (-200.0, 0.0, 200.0)
    assert shifted_row(row, 16.0, (-250.0, 250.0), [(100.0, 25.0)], lambda own: own) == row
    moved = shifted_row(row, 16.0, (-250.0, 250.0), [(5.0, 24.0)], lambda own: own)
    assert moved == pytest.approx((-215.0, -15.0, 185.0))
    assert shifted_row(row, 16.0, (-210.0, 210.0), [(5.0, 24.0)], lambda own: own) is None
    assert shifted_row(row, 16.0, (-210.0, 210.0), [(5.0, 24.0)], lambda own: [p for p in own if abs(p) > 50.0]) == row
