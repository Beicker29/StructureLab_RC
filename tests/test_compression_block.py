"""El bloque de compresión y la tracción de las barras en la sección de una columna (D-215), contra el oráculo independiente
(tests/oracles/derive_pile_cap_column_block.py) y por sus propiedades: equilibrio exacto, sin saltos y simetría."""

import json
import math
from pathlib import Path
from typing import Any

import pytest

from structurelab_rc.mechanics.compression_block import CORNERS, BlockState, block_state

ORACLE: list[dict[str, Any]] = json.loads((Path(__file__).parent / "oracles" / "mechanics" / "pile_cap_column_block.json").read_text(
    encoding="utf-8"))["cases"]
SIZE, LINE, LIMIT = (700.0, 700.0), (287.8, 287.8), 15.47


def _resultant(state: BlockState, line: tuple[float, float]) -> tuple[float, float, float]:
    pulls = [(sx * line[0], sy * line[1], -t) for (sx, sy), t in zip(CORNERS, state.tension, strict=True)]
    items = [*state.parts, *pulls]
    return math.fsum(f for _, _, f in items), math.fsum(x * f for x, _, f in items), math.fsum(y * f for _, y, f in items)


@pytest.mark.parametrize("case", ORACLE, ids=[case["name"] for case in ORACLE])
def test_matches_the_oracle(case: dict[str, Any]) -> None:
    state = block_state(tuple(case["size"]), tuple(case["line"]), tuple(case["load"]), case["limit"])
    if not case["resists"]:
        assert state is None
        return
    assert state is not None
    scale = abs(case["load"][0]) + abs(case["load"][1]) / case["size"][0] + abs(case["load"][2]) / case["size"][1]
    assert state.stress == pytest.approx(case["stress"], rel=1e-8)
    assert state.tension == pytest.approx(case["tension"], abs=1e-8 * scale)
    assert len(state.parts) == len(case["parts"])
    for own, expected in zip(state.parts, case["parts"], strict=True):
        assert own[:2] == pytest.approx(expected[:2], abs=1e-5)
        assert own[2] == pytest.approx(expected[2], abs=1e-7 * scale)


def test_a_centred_load_enters_at_the_quarters() -> None:
    """Con carga centrada, toda la sección: cuatro cuartos iguales a ±c/4 (la entrada de D-200, sin el punto central)."""
    state = block_state((700.0, 500.0), (287.8, 187.8), (2.0e6, 0.0, 0.0), LIMIT)
    assert state is not None and state.tension == (0.0, 0.0, 0.0, 0.0)
    for (x, y, force), (sx, sy) in zip(state.parts, CORNERS, strict=True):
        assert (x, y, force) == pytest.approx((sx * 175.0, sy * 125.0, 0.5e6))


@pytest.mark.parametrize("size", [(700.0, 700.0), (900.0, 400.0)])
@pytest.mark.parametrize("load", [1.45e6, 3.0e6, 0.2e6, 0.0, -0.3e6])
def test_equilibrium_without_compressed_bars(size: tuple[float, float], load: float) -> None:
    """Las tres ecuaciones, en una malla de momentos de los cuatro signos; las barras nunca comprimen y el concreto no pasa del límite."""
    line = (size[0] / 2 - 62.2, size[1] / 2 - 62.2)
    solved = 0
    for i in range(-6, 7):
        for j in range(-6, 7):
            given = (load, i * 1.0e6 * size[0] / 10, j * 1.0e6 * size[1] / 10)
            state = block_state(size, line, given, LIMIT)
            if state is None:
                continue
            solved += 1
            scale = max(abs(given[0]), abs(given[1]) / size[0], abs(given[2]) / size[1], 1.0)
            total, first_x, first_y = _resultant(state, line)
            assert (total, first_x / size[0], first_y / size[1]) == pytest.approx(
                (given[0], given[1] / size[0], given[2] / size[1]), abs=1e-7 * scale)
            assert min(state.tension) >= 0.0 and all(force > 0 for *_, force in state.parts)
            assert 0.0 <= state.stress <= LIMIT * (1 + 1e-12)
    assert solved > 20


@pytest.mark.parametrize("direction", [0.0, 0.05, 0.4, math.pi / 4, 1.2, math.pi / 2])
@pytest.mark.parametrize("load", [1.45e6, -0.2e6])
def test_no_jumps(direction: float, load: float) -> None:
    """Al crecer el momento, la tracción de cada esquina y las partes del bloque cambian sin saltos, también donde empieza la
    tracción y donde pasa de una esquina a dos."""
    steps, before, seen = 4000, None, 0
    for k in range(1, steps):
        moment = 1.0e9 * k / steps
        state = block_state(SIZE, LINE, (load, moment * math.cos(direction), moment * math.sin(direction)), LIMIT)
        if state is None:
            break
        if before is not None:
            assert max(abs(a - b) for a, b in zip(state.tension, before.tension, strict=True)) < 1.0e4  # N; el paso es 0.25 kN·m
            total = [math.fsum(f for *_, f in item.parts) for item in (before, state)]
            assert abs(total[1] - total[0]) < 1.5e4
            if len(before.parts) == len(state.parts) and total[0] > 1.0e5:
                assert max(math.dist(a[:2], b[:2]) for a, b in zip(state.parts, before.parts, strict=True)) < 12.0
        before, seen = state, seen + 1
    assert seen > 500


def test_mirrored_loads_mirror_the_state() -> None:
    state = block_state(SIZE, LINE, (1.45e6, 3.6e8, 2.9e8), LIMIT)
    other = block_state(SIZE, LINE, (1.45e6, -3.6e8, 2.9e8), LIMIT)
    assert state is not None and other is not None
    mirrored = {(-x, y): force for x, y, force in other.parts}
    assert mirrored == {(x, y): force for x, y, force in state.parts}
    assert [other.tension[i] for i in (1, 0, 3, 2)] == list(state.tension)


def test_a_section_that_cannot_resist() -> None:
    """Más carga que el esfuerzo límite por el área, o un momento que ningún bloque equilibra: sin solución."""
    assert block_state(SIZE, LINE, (LIMIT * 700.0 * 700.0 * 1.001, 0.0, 0.0), LIMIT) is None
    assert block_state(SIZE, LINE, (LIMIT * 700.0 * 700.0 * 0.999, 0.0, 0.0), LIMIT) is not None
    assert block_state(SIZE, LINE, (1.45e6, 3.0e9, 0.0), LIMIT) is None


def test_without_load_there_is_nothing() -> None:
    assert block_state(SIZE, LINE, (0.0, 0.0, 0.0), LIMIT) == BlockState(0.0, (0.0, 0.0, 0.0, 0.0), ())
