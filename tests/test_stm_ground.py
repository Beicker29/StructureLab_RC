"""Fase F1 del módulo STM (D-184; docs/stm/SPEC.md): dominio efectivo, proyección de puntos, malla de nudos, barras
potenciales y matriz de equilibrio. Oráculo: tests/oracles/derive_stm_ground.py (conteos por fuerza bruta, que
reproducen los publicados por He, Gilbert y Song 2019, HGS-1). Los conteos de HGS-1 y HGS-6 son con cover = 0."""

import json
import math
import time
from pathlib import Path

import pytest

from structurelab_rc.mechanics.polygon import area_centroid
from structurelab_rc.mechanics.stm.domain import Domain, effective_domain, grid_nodes, project_point
from structurelab_rc.mechanics.stm.ground import equilibrium_matrix, ground_structure

ORACLE = json.loads((Path(__file__).parent / "oracles" / "mechanics" / "stm_ground.json").read_text(encoding="utf-8"))
CASES = {case["id"]: case for case in ORACLE["cases"]}


def _rectangle(width: float, height: float) -> tuple[tuple[float, float], ...]:
    return ((0.0, 0.0), (width, 0.0), (width, height), (0.0, height))


def _oracle_domain(case: dict) -> Domain:
    hole = case["hole"]
    openings = () if hole is None else (((hole[0], hole[1]), (hole[2], hole[1]), (hole[2], hole[3]), (hole[0], hole[3])),)
    return effective_domain(_rectangle(case["width"], case["height"]), openings, 0.0)


@pytest.mark.parametrize("case_id", ["malla-3x3", "hgs1-20x10", "hgs1-40x20", "hgs6-40x20"])
def test_counts_match_the_oracle(case_id: str) -> None:
    case = CASES[case_id]
    gs = ground_structure(_oracle_domain(case), 1.0)
    assert len(gs.nodes) == case["nodes"]
    assert len(gs.bars) == case["bars"]


@pytest.mark.parametrize("case_id", ["malla-3x3", "hgs6-40x20"])
def test_counts_with_overlaps_match_the_oracle(case_id: str) -> None:
    case = CASES[case_id]
    gs = ground_structure(_oracle_domain(case), 1.0, overlapping=True)
    assert len(gs.bars) == case["bars_with_overlaps"]


def test_hgs1_matches_the_published_counts() -> None:
    """HGS19, Tabla 1: 20 × 10 → 231 nudos y 16 290 barras; 40 × 20 → 861 y 225 848."""
    for (width, height), (nodes, bars) in (((20, 10), (231, 16290)), ((40, 20), (861, 225848))):
        gs = ground_structure(effective_domain(_rectangle(width, height), (), 0.0), 1.0)
        assert (len(gs.nodes), len(gs.bars)) == (nodes, bars)


def test_hgs1_60x30_counts_and_time() -> None:
    """HGS19, Tabla 1: 60 × 30 → 1891 nudos y 1 086 938 barras; el tiempo se reporta (F1, plan aprobado)."""
    start = time.perf_counter()
    gs = ground_structure(effective_domain(_rectangle(60, 30), (), 0.0), 1.0)
    elapsed = time.perf_counter() - start
    print(f"60x30: {elapsed:.1f} s")
    assert (len(gs.nodes), len(gs.bars)) == (1891, 1086938)


def test_no_bar_crosses_the_hole_and_some_run_along_it() -> None:
    """HGS-6: ninguna barra pasa por el interior del hueco (muestreo independiente); hay barras por su borde."""
    gs = ground_structure(_oracle_domain(CASES["hgs6-40x20"]), 1.0)
    for a, b in gs.bars:
        (x1, y1), (x2, y2) = gs.nodes[a], gs.nodes[b]
        for k in range(1, 16):
            t = k / 16
            x, y = x1 + t * (x2 - x1), y1 + t * (y2 - y1)
            assert not (10.0 + 1e-9 < x < 30.0 - 1e-9 and 5.0 + 1e-9 < y < 15.0 - 1e-9), (gs.nodes[a], gs.nodes[b])
    index = {node: i for i, node in enumerate(gs.nodes)}
    bars = {frozenset(bar) for bar in gs.bars}
    assert frozenset((index[(10.0, 5.0)], index[(11.0, 5.0)])) in bars
    assert frozenset((index[(10.0, 5.0)], index[(10.0, 6.0)])) in bars


def test_no_bar_leaves_a_non_convex_outline() -> None:
    l_shape = ((0.0, 0.0), (4.0, 0.0), (4.0, 2.0), (2.0, 2.0), (2.0, 4.0), (0.0, 4.0))
    gs = ground_structure(effective_domain(l_shape, (), 0.0), 1.0)
    for a, b in gs.bars:
        (x1, y1), (x2, y2) = gs.nodes[a], gs.nodes[b]
        for k in range(1, 16):
            t = k / 16
            x, y = x1 + t * (x2 - x1), y1 + t * (y2 - y1)
            assert x <= 2.0 + 1e-9 or y <= 2.0 + 1e-9, (gs.nodes[a], gs.nodes[b])
    index = {node: i for i, node in enumerate(gs.nodes)}
    assert frozenset((index[(4.0, 2.0)], index[(2.0, 4.0)])) not in {frozenset(bar) for bar in gs.bars}


def test_equilibrium_matrix_has_the_direction_cosines() -> None:
    """HGS19, ec. 5–6: columna [−X/l, −Y/l, X/l, Y/l]; los grados restringidos sin entradas; forma (dim·n, m)."""
    gs = ground_structure(effective_domain(_rectangle(2.0, 1.0), (), 0.0), 1.0)
    free = equilibrium_matrix(gs, {})
    assert free.shape == (2 * len(gs.nodes), len(gs.bars))
    columns: dict[int, dict[int, float]] = {}
    for row, col, value in zip(free.rows, free.cols, free.values, strict=True):
        columns.setdefault(col, {})[row] = value
    for col, (a, b) in enumerate(gs.bars):
        (x1, y1), (x2, y2) = gs.nodes[a], gs.nodes[b]
        length = math.hypot(x2 - x1, y2 - y1)
        cos, sin = (x2 - x1) / length, (y2 - y1) / length
        entries = columns[col]
        assert entries.get(2 * a, 0.0) == pytest.approx(-cos) and entries.get(2 * a + 1, 0.0) == pytest.approx(-sin)
        assert entries.get(2 * b, 0.0) == pytest.approx(cos) and entries.get(2 * b + 1, 0.0) == pytest.approx(sin)
        assert sum(entries.values()) == pytest.approx(0.0, abs=1e-12)
    restrained = equilibrium_matrix(gs, {0: (True, True)})
    assert restrained.shape == free.shape
    assert not {0, 1} & set(restrained.rows)


def test_a_load_on_the_top_face_moves_cover_down() -> None:
    """Consulta de F1: perpendicular a la cara declarada, cover hacia adentro, misma x."""
    outline = _rectangle(1000.0, 500.0)
    projected = project_point((300.0, 500.0), outline, (), 50.0)
    assert projected.original == (300.0, 500.0)
    assert projected.projected == pytest.approx((300.0, 450.0))
    assert projected.offset == pytest.approx((0.0, -50.0))


def test_a_corner_point_goes_to_the_inset_vertex_and_an_interior_point_stays() -> None:
    outline = _rectangle(1000.0, 500.0)
    assert project_point((0.0, 0.0), outline, (), 50.0).projected == pytest.approx((50.0, 50.0))
    interior = project_point((300.0, 250.0), outline, (), 50.0)
    assert interior.projected == pytest.approx((300.0, 250.0)) and interior.offset == pytest.approx((0.0, 0.0))


def test_a_point_that_does_not_fit_is_rejected() -> None:
    with pytest.raises(ValueError, match="fuera"):
        project_point((1200.0, 250.0), _rectangle(1000.0, 500.0), (), 50.0)


def test_grid_rows_fall_on_both_tie_lines() -> None:
    """Malla ajustada por eje con origen en el retranqueo: con h − 2·cover = 410 (no múltiplo de 100), filas en
    y = cover e y = h − cover; columnas en x = cover y x = L − cover."""
    nodes = grid_nodes(effective_domain(_rectangle(1000.0, 500.0), (), 45.0), 100.0)
    ys = {round(node.point[1], 6) for node in nodes}
    xs = {round(node.point[0], 6) for node in nodes}
    assert {45.0, 455.0} <= ys and {45.0, 955.0} <= xs
    assert max(b - a for a, b in zip(sorted(ys), sorted(ys)[1:], strict=False)) <= 100.0


def test_inset_of_an_l_outline() -> None:
    l_shape = ((0.0, 0.0), (400.0, 0.0), (400.0, 200.0), (200.0, 200.0), (200.0, 400.0), (0.0, 400.0))
    domain = effective_domain(l_shape, (), 50.0)
    expected = {(50.0, 50.0), (350.0, 50.0), (350.0, 150.0), (150.0, 150.0), (150.0, 350.0), (50.0, 350.0)}
    assert {(round(x, 6), round(y, 6)) for x, y in domain.outline} == expected
    assert area_centroid(domain.outline)[0] == pytest.approx(50000.0)


def test_openings_grow_by_cover() -> None:
    opening = ((200.0, 150.0), (400.0, 150.0), (400.0, 250.0), (200.0, 250.0))  # ampliada: y de 100 a 300 (cabe)
    domain = effective_domain(_rectangle(1000.0, 500.0), (opening,), 50.0)
    assert area_centroid(domain.openings[0])[0] == pytest.approx(300.0 * 200.0)


def test_an_opening_that_reaches_the_inset_outline_is_rejected() -> None:
    opening = ((200.0, 100.0), (400.0, 100.0), (400.0, 420.0), (200.0, 420.0))
    with pytest.raises(ValueError, match="abertura"):
        effective_domain(_rectangle(1000.0, 500.0), (opening,), 50.0)


def test_an_extra_point_near_a_grid_node_snaps_to_it() -> None:
    domain = effective_domain(_rectangle(20.0, 10.0), (), 0.0)
    gs = ground_structure(domain, 1.0, extra_points=((5.0 + 1e-12, 3.0),))
    assert len(gs.nodes) == 231
    assert gs.nodes[gs.extra_nodes[0]] == (5.0, 3.0)


def test_grid_bars_through_an_extra_point_are_dropped() -> None:
    domain = effective_domain(_rectangle(20.0, 10.0), (), 0.0)
    gs = ground_structure(domain, 1.0, extra_points=((5.5, 3.0),))
    assert len(gs.nodes) == 232
    index = {node: i for i, node in enumerate(gs.nodes)}
    bars = {frozenset(bar) for bar in gs.bars}
    assert frozenset((index[(5.0, 3.0)], index[(6.0, 3.0)])) not in bars
    assert frozenset((index[(5.0, 3.0)], gs.extra_nodes[0])) in bars
    assert frozenset((index[(6.0, 3.0)], gs.extra_nodes[0])) in bars
