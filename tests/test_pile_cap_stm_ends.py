"""Cada barra de una franja del STM, con su largo dentro del recubrimiento (D-222), contra tests/oracles/derive_band_ends.py: el eje de
cada barra, el recorte que descuenta el anclaje, el despiece y las verificaciones."""

import json
import math
from pathlib import Path
from typing import Any

import pytest
from test_pile_cap_stm_stack import _oracle_cap

from structurelab_rc.domain.footing.bands import band_groups, band_lines, end_cuts
from structurelab_rc.domain.footing.detailing import footing_runs
from structurelab_rc.domain.strut_and_tie.details import TieBars
from structurelab_rc.domain.strut_and_tie.solid_checks import end_cut
from structurelab_rc.mechanics.polygon import contains, inset
from structurelab_rc.model.footing import Band
from structurelab_rc.setup import load_engine

ORACLE = json.loads((Path(__file__).parent / "oracles" / "mechanics" / "band_ends.json").read_text(encoding="utf-8"))
SPECS = {spec.designation: spec for spec in load_engine().bars}
NAMES = {19.1: "#6", 25.4: "#8", 28.7: "#9"}


class _Outline:
    """Lo que las funciones leen del cabezal: contorno y recubrimiento."""

    def __init__(self, outline: list[list[float]]) -> None:
        self.outline = tuple((x, y) for x, y in outline)
        self.cover = ORACLE["cover"]


def _case(name: str) -> tuple[dict[str, Any], Any, Band]:
    case = ORACLE["cases"][name]
    band = Band(start=tuple(case["start"]), end=tuple(case["end"]), width=case["width"], designation=NAMES[case["db"]], count=case["count"],
                level=0, layer_spacing=25.0, bar_end="straight")
    return case, _Outline(case["outline"]), band


@pytest.mark.parametrize("name", list(ORACLE["cases"]))
def test_each_bar_stops_at_the_cover(name: str) -> None:
    case, cap, band = _case(name)
    basis, _ = _oracle_cap()
    lines = band_lines(basis, cap, band, "inferior")
    length = math.dist(band.start, band.end)
    ux, uy = (band.end[0] - band.start[0]) / length, (band.end[1] - band.start[1]) / length
    for (start, end), (back, front) in zip(sorted(lines, key=lambda own: own[0][1] * ux - own[0][0] * uy), case["bars"], strict=True):
        assert (start[0] - band.start[0]) * ux + (start[1] - band.start[1]) * uy == pytest.approx(back, abs=1e-3)
        assert (band.end[0] - end[0]) * ux + (band.end[1] - end[1]) * uy == pytest.approx(front, abs=1e-3)
        edge = inset(cap.outline, cap.cover - 1e-3)
        for point in (start, end):
            for side in (-case["db"] / 2, case["db"] / 2):
                assert contains((point[0] - side * uy, point[1] + side * ux), edge)


@pytest.mark.parametrize("name", list(ORACLE["cases"]))
def test_the_anchorage_loses_what_the_shortest_bar_loses(name: str) -> None:
    case, cap, band = _case(name)
    cuts = end_cuts(cap, (band.start, band.end, band.width), case["db"])
    assert [cut for _, cut in cuts] == pytest.approx(case["cuts"], abs=1e-3)
    bars = TieBars(band.designation, band.count, 100.0, end="straight", cover=cap.cover, cuts=cuts)
    length = math.dist(band.start, band.end)
    axis = ((band.end[0] - band.start[0]) / length, (band.end[1] - band.start[1]) / length, 0.0)
    assert end_cut(bars, axis) == pytest.approx(case["cuts"][1], abs=1e-3)
    assert end_cut(bars, (-axis[0], -axis[1], 0.0)) == pytest.approx(case["cuts"][0], abs=1e-3)
    assert end_cut(TieBars(band.designation, band.count, 100.0), axis) == 0.0


def test_the_bars_of_the_same_length_go_together() -> None:
    """Seis barras en la diagonal: tres largos, dos barras de cada uno; con dos capas, cuatro. En una franja recta, un solo grupo."""
    basis, _ = _oracle_cap()
    case, cap, band = _case("diagonal de seis")
    full = math.dist(band.start, band.end)
    groups = band_groups(basis, cap, band, "inferior")
    assert [count for _, count in groups] == [2, 2, 2]
    assert [math.dist(*line) for line, _ in groups] == pytest.approx([full - back - front for back, front in case["bars"][:3]], abs=1e-2)
    double = band.model_copy(update={"count": 11, "layers": 2})  # una barra menos en la segunda capa
    assert sum(count for _, count in band_groups(basis, cap, double, "inferior")) == 11
    _, cap, band = _case("recta")
    assert [(line, count) for line, count in band_groups(basis, cap, band, "inferior")] == [((band.start, band.end), 2)]


def test_the_schedule_cuts_each_bar_and_keeps_the_count() -> None:
    basis, cap = _oracle_cap()
    half = cap.lx / 2 - cap.cover * math.sqrt(0.5)
    band = Band(start=(-half, -half), end=(half, half), width=400.0, designation="#8", count=6, layers=2, level=0, layer_spacing=25.0)
    cap = cap.model_copy(update={"bottom": cap.bottom.model_copy(update={"bands": (band,)})})
    runs = [run for run in footing_runs(basis, cap, None) if run.group.startswith("franja inferior 1")]
    assert [run.group for run in runs] == ["franja inferior 1 (1)", "franja inferior 1 (2)"]
    assert [run.count for run in runs] == [4, 2]  # las dos exteriores y la central, en dos capas
    assert runs[0].length < runs[1].length < band.length
    lines = band_lines(basis, cap, band, "inferior")
    assert [run.length for run in runs] == pytest.approx([math.dist(*lines[0]), math.dist(*lines[1])])
    for run in runs:
        assert run.placement is not None and run.placement.slope == pytest.approx(1.0)
