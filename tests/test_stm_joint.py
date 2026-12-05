"""Costo por nudo del modelo de bielas y tirantes (fase F4a, D-188): cada barra cuesta en el objetivo su longitud más
una longitud de nudo s (Parkes; He y Gilbert 2015; He, Gilbert y Song 2019), s = joint_fraction × la mayor dimensión de
la caja de los nudos; el volumen reportado es Σ l·a, sin s.

Validación: el oráculo propio (tests/oracles/mechanics/stm_joint.json, enumeración de vértices con objetivo l + s) y
los ejemplos de He y Gilbert (2015) con single_area: Hemp (Fig. 6a), Chan (Fig. 12a) y Michell (Fig. 10, φ = 90°); y
propiedades en two_areas. Toda comparación de volúmenes entre resultados lleva tolerancia relativa de 10⁻⁶ (D-187).
"""

import json
import math
import os
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

import pytest

from structurelab_rc.mechanics.stm.domain import effective_domain
from structurelab_rc.mechanics.stm.ground import GroundStructure, equilibrium_matrix, ground_structure
from structurelab_rc.mechanics.stm.layout import LayoutOptions, LayoutResult, optimize_layout
from structurelab_rc.mechanics.stm.loads import combine, nodal_forces

ORACLE = json.loads((Path(__file__).parent / "oracles" / "mechanics" / "stm_joint.json").read_text(encoding="utf-8"))
BACKENDS = ("highspy", "scipy")
FORMULATIONS = ("two_areas", "single_area")
REL = 1e-6  # tolerancia relativa de las comparaciones de volumen (D-187)
SLOW = pytest.mark.skipif(not os.environ.get("STRUCTURELAB_SLOW"), reason="ejemplo de HG15 de varios minutos: con STRUCTURELAB_SLOW=1")

Restraints = Mapping[int, tuple[bool, ...]]
Problem = tuple[GroundStructure, dict[int, tuple[bool, ...]], list[tuple[float, ...]]]


def _at_least(a: float, b: float) -> bool:
    return a >= b * (1 - REL)


def _node(gs: GroundStructure, point: tuple[float, float]) -> int:
    return next(k for k, node in enumerate(gs.nodes) if math.dist(node, point) < 1e-9)


def _residuals(result: LayoutResult, gs: GroundStructure, restraints: Restraints, loads: Sequence[Sequence[float]]) -> list[float]:
    """‖B·q_k − f_k‖ en los grados libres, una por combinación."""
    matrix = equilibrium_matrix(gs, restraints)
    free = [dof for dof in range(matrix.shape[0]) if not restraints.get(dof // gs.dim, (False,) * gs.dim)[dof % gs.dim]]
    out = []
    for q, f in zip(result.forces, loads, strict=True):
        product = [0.0] * matrix.shape[0]
        for row, col, value in zip(matrix.rows, matrix.cols, matrix.values, strict=True):
            product[row] += value * q[col]
        out.append(math.sqrt(sum((product[dof] - f[dof]) ** 2 for dof in free)))
    return out


def _oracle_problem(case: dict[str, Any]) -> Problem:
    nodes = tuple(tuple(node) for node in case["nodes"])
    bars = tuple(tuple(bar) for bar in case["bars"])
    gs = GroundStructure(2, nodes, bars, tuple(math.dist(nodes[a], nodes[b]) for a, b in bars), overlapping=True)
    restraints = {int(node): tuple(axes) for node, axes in case["supports"].items()}
    loads = [nodal_forces(len(nodes), 2, {int(node): tuple(force) for node, force in case["load"].items()})]
    return gs, restraints, loads


def _box(gs: GroundStructure) -> float:
    """La mayor dimensión de la caja de los nudos (la longitud característica de s, D-188)."""
    return max(max(node[axis] for node in gs.nodes) - min(node[axis] for node in gs.nodes) for axis in range(gs.dim))


@pytest.mark.parametrize("backend", BACKENDS)
@pytest.mark.parametrize("formulation", FORMULATIONS)
@pytest.mark.parametrize("case", ORACLE["cases"], ids=[case["id"] for case in ORACLE["cases"]])
def test_joint_cost_matches_the_oracle(case: dict[str, Any], formulation: str, backend: str) -> None:
    """Objetivo con l + s; volumen real y fuerzas solo si el óptimo es único (con empate, el volumen real de cada óptimo
    puede diferir), o con s = 0 (volumen = objetivo). Con una carga, las dos formulaciones coinciden."""
    gs, restraints, loads = _oracle_problem(case)
    fraction = case["joint_length"] / _box(gs)
    result = optimize_layout(gs, restraints, loads, LayoutOptions(case["sigma_t"], case["sigma_c"], backend=backend,
                                                                   formulation=formulation, joint_fraction=fraction))
    assert result.status == "optimal"
    assert result.joint_length == pytest.approx(case["joint_length"], rel=1e-12)
    assert result.objective == pytest.approx(case["objective"], rel=REL)
    assert max(_residuals(result, gs, restraints, loads)) < 1e-9
    if case["unique"] or case["joint_length"] == 0.0:
        assert result.volume == pytest.approx(case["volume"], rel=REL)
    if case["unique"]:
        scale = max(map(abs, case["forces"]))
        assert result.forces[0] == pytest.approx(case["forces"], abs=1e-6 * scale)


# --- Ejemplos de He y Gilbert (2015), single_area con member adding (D-188) ---


def _hemp(length: float = 30.0) -> Problem:
    """Hemp (He y Gilbert 2015, Fig. 6a, sección 4.1): medio dominio antisimétrico L × L/2 (eje en y = 0), articulación en
    (0, L/6), nudos del eje restringidos en x (el equilibrio horizontal lo da la mitad simétrica), P = 1 hacia abajo en
    (L, 0); malla 30 × 15. Con P completa sobre el medio modelo, el volumen es el de la estructura entera (D-188)."""
    domain = effective_domain(((0.0, 0.0), (length, 0.0), (length, length / 2), (0.0, length / 2)))
    gs = ground_structure(domain, length / 30, overlapping=True)
    restraints: dict[int, tuple[bool, ...]] = {k: (True, False) for k, node in enumerate(gs.nodes) if abs(node[1]) < 1e-9}
    restraints[_node(gs, (0.0, length / 6))] = (True, True)
    return gs, restraints, [nodal_forces(len(gs.nodes), 2, {_node(gs, (length, 0.0)): (0.0, -1.0)})]


def _single(problem: Problem, fraction: float, formulation: str = "single_area") -> LayoutResult:
    gs, restraints, loads = problem
    spacing = min(gs.lengths)
    return optimize_layout(gs, restraints, loads, LayoutOptions(1.0, 1.0, formulation=formulation, joint_fraction=fraction,
                                                                initial_length=math.hypot(spacing, spacing)))


@pytest.fixture(scope="module")
def hemp() -> dict[Any, Any]:
    problem = _hemp()
    return {"problem": problem, **{fraction: _single(problem, fraction) for fraction in (0.0, 0.006)}}


def test_hemp_volume_without_and_with_joint_cost(hemp: dict[Any, Any]) -> None:
    """HG15, Tabla 1: 4.3541·PL/σ sin costo por nudo y 4.3863 con s = 0.006L (caja L: fracción 0.006); L = 30."""
    gs, restraints, loads = hemp["problem"]
    for fraction, expected in ((0.0, 4.3541), (0.006, 4.3863)):
        result = hemp[fraction]
        assert result.status == "optimal" and result.warnings == ()
        assert round(result.volume / 30.0, 4) == pytest.approx(expected)
        assert max(_residuals(result, gs, restraints, loads)) < 1e-6


def test_hemp_joint_cost_simplifies_and_does_not_lower_the_volume(hemp: dict[Any, Any]) -> None:
    plain, joint = hemp[0.0], hemp[0.006]
    assert joint.active_bars < plain.active_bars
    assert joint.active_nodes < plain.active_nodes
    assert _at_least(joint.volume, plain.volume)
    assert joint.objective == pytest.approx(joint.volume + joint.joint_length * sum(joint.areas or ()), rel=REL)


@pytest.mark.slow
@SLOW
def test_chan_cantilever_with_joint_cost() -> None:
    """Chan con dos casos de carga (HG15, Fig. 12a): 1.5L × L, borde izquierdo empotrado, P arriba en (1.5L, L) y Q = P
    abajo en (1.5L, 0) por separado; malla 30 × 20; s = 0.015L (caja 1.5L: fracción 0.01) → 5.2712·PL/σ; L = 20."""
    domain = effective_domain(((0.0, 0.0), (30.0, 0.0), (30.0, 20.0), (0.0, 20.0)))
    gs = ground_structure(domain, 1.0, overlapping=True)
    restraints: dict[int, tuple[bool, ...]] = {k: (True, True) for k, node in enumerate(gs.nodes) if abs(node[0]) < 1e-9}
    loads = [nodal_forces(len(gs.nodes), 2, {_node(gs, (30.0, 20.0)): (0.0, 1.0)}),
             nodal_forces(len(gs.nodes), 2, {_node(gs, (30.0, 0.0)): (0.0, -1.0)})]
    result = _single((gs, restraints, loads), 0.01)
    assert result.warnings == ()
    assert round(result.volume / 20.0, 4) == pytest.approx(5.2712)
    assert max(_residuals(result, gs, restraints, loads)) < 1e-6


@pytest.mark.slow
@SLOW
def test_michell_with_joint_cost() -> None:
    """Michell con φ = 90° (HG15, Fig. 10 y Tabla 3): 2L × 2L, articulaciones en (0, L) y (2L, L), P vertical en (L, L);
    malla 60 × 60. Se modela el medio dominio antisimétrico 2L × L bajo el eje y = L (malla 60 × 30), con los nudos del
    eje restringidos en x; s = 0.01L (caja 2L: fracción 0.005) → 2.5856·PL/σ; L = 30. Tolerancia relativa de 10⁻⁴
    (decisión del usuario, D-188): sin s el LP da 2.57704 frente a 2.5771, una diferencia de ~2·10⁻⁵, del orden de la
    tolerancia de MOSEK, el solver de HG15."""
    length = 30.0
    domain = effective_domain(((0.0, 0.0), (2 * length, 0.0), (2 * length, length), (0.0, length)))
    gs = ground_structure(domain, 1.0, overlapping=True)
    restraints: dict[int, tuple[bool, ...]] = {k: (True, False) for k, node in enumerate(gs.nodes) if abs(node[1] - length) < 1e-9}
    for x in (0.0, 2 * length):
        restraints[_node(gs, (x, length))] = (True, True)
    loads = [nodal_forces(len(gs.nodes), 2, {_node(gs, (length, length)): (0.0, -1.0)})]
    result = _single((gs, restraints, loads), 0.005)
    assert result.warnings == ()
    assert result.volume / length == pytest.approx(2.5856, rel=1e-4)
    assert max(_residuals(result, gs, restraints, loads)) < 1e-6


# --- Propiedades (two_areas, la formulación de diseño) ---


def _hgs1(overlapping: bool) -> Problem:
    """El voladizo HGS-1 (He, Gilbert y Song 2019): 2L × L con L = 10, malla 20 × 10, borde izquierdo empotrado y P = 1
    hacia abajo en (20, 5). Con s = 1 (fracción 0.05) es HGS-2."""
    domain = effective_domain(((0.0, 0.0), (20.0, 0.0), (20.0, 10.0), (0.0, 10.0)))
    gs = ground_structure(domain, 1.0, overlapping=overlapping)
    restraints: dict[int, tuple[bool, ...]] = {k: (True, True) for k, node in enumerate(gs.nodes) if abs(node[0]) < 1e-9}
    return gs, restraints, [nodal_forces(len(gs.nodes), 2, {_node(gs, (20.0, 5.0)): (0.0, -1.0)})]


FRACTIONS = (0.0, 0.01, 0.05, 0.1)


@pytest.fixture(scope="module")
def hgs1() -> dict[Any, Any]:
    problem = _hgs1(overlapping=True)
    return {"problem": problem, **{fraction: _single(problem, fraction, "two_areas") for fraction in FRACTIONS}}


def test_without_joint_cost_the_overlaps_change_nothing(hgs1: dict[Any, Any]) -> None:
    """Con s = 0 (por omisión) el resultado es el de F2/F3: las barras solapadas son redundantes."""
    plain = _single(_hgs1(overlapping=False), 0.0, "two_areas")
    assert hgs1[0.0].volume == pytest.approx(plain.volume, rel=REL)
    assert hgs1[0.0].objective == pytest.approx(plain.volume, rel=REL)
    assert hgs1[0.0].joint_length == 0.0
    assert LayoutOptions(1.0, 1.0).joint_fraction == 0.0


def test_the_volume_does_not_decrease_with_the_joint_length(hgs1: dict[Any, Any]) -> None:
    """V(s) no decrece con s (de las dos condiciones de optimalidad, D-188); el objetivo tampoco."""
    volumes = [hgs1[fraction].volume for fraction in FRACTIONS]
    objectives = [hgs1[fraction].objective for fraction in FRACTIONS]
    for low, high in zip(volumes, volumes[1:], strict=False):
        assert _at_least(high, low)
    for low, high in zip(objectives, objectives[1:], strict=False):
        assert _at_least(high, low)


def test_a_large_joint_length_gives_a_simpler_layout(hgs1: dict[Any, Any]) -> None:
    """HGS-2 (s = 1) frente a HGS-1 (s = 0): menos barras, menos nudos y no más tirantes; en equilibrio."""
    plain, joint = hgs1[0.0], hgs1[0.05]
    gs, restraints, loads = hgs1["problem"]
    assert joint.active_bars < plain.active_bars
    assert joint.active_nodes < plain.active_nodes
    assert joint.ties <= plain.ties
    assert max(_residuals(joint, gs, restraints, loads)) < 1e-6


def test_the_metrics_count_the_members(hgs1: dict[Any, Any]) -> None:
    gs = hgs1["problem"][0]
    for fraction in FRACTIONS:
        result = hgs1[fraction]
        assert result.active_bars == len(result.members)
        assert result.active_nodes == len({node for member in result.members for node in member.nodes})
        assert result.ties == sum(member.kind in {"tie", "mixed"} for member in result.members)
        assert result.joint_length == pytest.approx(fraction * _box(gs), rel=1e-12)


def test_the_objective_carries_the_joint_length_and_the_volume_does_not() -> None:
    """objective = Σ (l + s)·(w·a_t + a_c) y volume = Σ l·(a_t + a_c), con w_steel = 2."""
    gs, restraints, loads = _hgs1(overlapping=True)
    result = optimize_layout(gs, restraints, loads, LayoutOptions(1.0, 1.0, w_steel=2.0, joint_fraction=0.05,
                                                                  initial_length=math.sqrt(2)))
    s = result.joint_length
    steel, concrete = result.steel_areas or (), result.concrete_areas or ()
    objective = sum((length + s) * (2.0 * a_t + a_c) for length, a_t, a_c in zip(gs.lengths, steel, concrete, strict=True))
    volume = sum(length * (a_t + a_c) for length, a_t, a_c in zip(gs.lengths, steel, concrete, strict=True))
    assert s == pytest.approx(1.0)
    assert result.objective == pytest.approx(objective, rel=REL)
    assert result.volume == pytest.approx(volume, rel=REL)


def test_member_adding_with_joint_cost_gives_the_full_lp(hgs1: dict[Any, Any]) -> None:
    """El criterio ε con l + s certifica el óptimo: el member adding da el objetivo del LP con todas las barras."""
    gs, restraints, loads = hgs1["problem"]
    full = optimize_layout(gs, restraints, loads, LayoutOptions(1.0, 1.0, joint_fraction=0.05))
    assert full.objective == pytest.approx(hgs1[0.05].objective, rel=REL)


def test_two_areas_with_joint_cost_is_in_equilibrium_in_every_combination() -> None:
    """La viga X22-1 de F3 (N y mm, malla de 400 mm con solapes, C1–C4) con s = 0.05 × 1600 mm."""
    domain = effective_domain(((0.0, 0.0), (1600.0, 0.0), (1600.0, 1200.0), (0.0, 1200.0)))
    gs = ground_structure(domain, 400.0, extra_points=((100.0, 0.0), (1500.0, 0.0)), overlapping=True)
    restraints: dict[int, tuple[bool, ...]] = {_node(gs, (100.0, 0.0)): (True, True), _node(gs, (1500.0, 0.0)): (False, True)}
    left, right = _node(gs, (400.0, 1200.0)), _node(gs, (1200.0, 1200.0))
    count, couple = len(gs.nodes), 250e6 / 800.0
    base = [nodal_forces(count, 2, {left: (0.0, -150e3), right: (0.0, -150e3)}),
            nodal_forces(count, 2, {left: (-50e3, 0.0), right: (-50e3, 0.0)}),
            nodal_forces(count, 2, {left: (0.0, -couple), right: (0.0, couple)})]
    loads = combine(base, [[1.0, 1.0, 0.0], [1.0, 0.0, 1.0], [0.0, 1.0, 1.0], [1.0, 1.0, 1.0]])
    options = LayoutOptions(2.0, 1.0, initial_length=math.hypot(400.0, 400.0))
    plain = optimize_layout(gs, restraints, loads, options)
    joint = optimize_layout(gs, restraints, loads, LayoutOptions(2.0, 1.0, initial_length=math.hypot(400.0, 400.0), joint_fraction=0.05))
    assert joint.status == "optimal" and len(joint.forces) == 4
    assert max(_residuals(joint, gs, restraints, loads)) < 1e-6 * 450e3
    assert _at_least(joint.volume, plain.volume)
    assert joint.active_bars < plain.active_bars


# --- Errores ---


def test_a_joint_cost_needs_the_overlapping_bars() -> None:
    """Con s > 0 la barra larga ya no equivale a las cortas alineadas: sin solapes, ValueError (decisión de F1)."""
    gs, restraints, loads = _hgs1(overlapping=False)
    assert gs.overlapping is False
    with pytest.raises(ValueError, match="solap"):
        optimize_layout(gs, restraints, loads, LayoutOptions(1.0, 1.0, joint_fraction=0.01))


def test_a_negative_joint_fraction_is_an_error() -> None:
    gs, restraints, loads = _hgs1(overlapping=True)
    with pytest.raises(ValueError, match="negativ"):
        optimize_layout(gs, restraints, loads, LayoutOptions(1.0, 1.0, joint_fraction=-0.01))
