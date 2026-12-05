"""LP de volumen mínimo del modelo de bielas y tirantes (fase F2, D-186): la interfaz solve_lp() con sus dos backends,
el LP de dos áreas por barra (acero a tracción y concreto a compresión), el member adding, las reacciones de los grados
restringidos y las cargas y apoyos en tramos.

Validación: el oráculo analítico propio (tests/oracles/mechanics/stm_layout.json, por enumeración de vértices), los
volúmenes publicados de He, Gilbert y Song (2019, Tabla 1, voladizo HGS-1) y el LP de Fairclough y Gilbert (2020, FG-2).
Con óptimos múltiples (HGS-1, FG-2) se comparan el objetivo, el equilibrio y que cada barra trabaje a su tensión límite;
las fuerzas y los duales, solo en los casos pequeños del oráculo, de solución única (decisión del usuario, D-186).
"""

import json
import math
import os
import time
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import pytest

from structurelab_rc.mechanics.stm import solver
from structurelab_rc.mechanics.stm.domain import effective_domain
from structurelab_rc.mechanics.stm.ground import GroundStructure, SparseMatrix, equilibrium_matrix, ground_structure
from structurelab_rc.mechanics.stm.layout import LayoutOptions, LayoutResult, optimize_layout
from structurelab_rc.mechanics.stm.loads import nodal_forces, nodes_on_segment, segment_restraints, uniform_load
from structurelab_rc.mechanics.stm.solver import SolverUnavailable, solve_lp

ORACLE = json.loads((Path(__file__).parent / "oracles" / "mechanics" / "stm_layout.json").read_text(encoding="utf-8"))
BACKENDS = ("highspy", "scipy")
LP_TOLERANCE = 1e-7  # relativa: la de optimalidad de HiGHS


def _oracle_problem(case: dict[str, Any]) -> tuple[GroundStructure, dict[int, tuple[bool, ...]], tuple[float, ...]]:
    nodes = tuple(tuple(node) for node in case["nodes"])
    bars = tuple(tuple(bar) for bar in case["bars"])
    lengths = tuple(math.dist(nodes[a], nodes[b]) for a, b in bars)
    gs = GroundStructure(2, nodes, bars, lengths)
    restraints = {int(node): tuple(axes) for node, axes in case["supports"].items()}
    forces = nodal_forces(len(nodes), 2, {int(node): tuple(force) for node, force in case["load"].items()})
    return gs, restraints, forces


def _hgs1(divisions: tuple[int, int]) -> tuple[GroundStructure, dict[int, tuple[bool, ...]], tuple[float, ...], float]:
    """El voladizo HGS-1 de He, Gilbert y Song (2019): 2L × L con L = 10, malla de las divisiones dadas, borde izquierdo
    empotrado y P = 1 hacia abajo en (20, 5). Devuelve también la diagonal de la celda (conjunto inicial del member
    adding)."""
    width, height = divisions
    spacing = 20.0 / width
    domain = effective_domain(((0.0, 0.0), (20.0, 0.0), (20.0, 10.0), (0.0, 10.0)))
    gs = ground_structure(domain, spacing)
    restraints: dict[int, tuple[bool, ...]] = {k: (True, True) for k, node in enumerate(gs.nodes) if abs(node[0]) < 1e-9}
    loaded = next(k for k, node in enumerate(gs.nodes) if math.dist(node, (20.0, 5.0)) < 1e-9)
    forces = nodal_forces(len(gs.nodes), 2, {loaded: (0.0, -1.0)})
    return gs, restraints, forces, math.hypot(spacing, 10.0 / height)


def _residual(result: LayoutResult, gs: GroundStructure, restraints: Mapping[int, tuple[bool, ...]], forces: tuple[float, ...]) -> float:
    """‖B·q − f‖ en los grados libres, con la B de F1."""
    matrix = equilibrium_matrix(gs, restraints)
    product = [0.0] * matrix.shape[0]
    q = result.forces[0]
    for row, col, value in zip(matrix.rows, matrix.cols, matrix.values, strict=True):
        product[row] += value * q[col]
    free = [dof for dof in range(matrix.shape[0]) if not restraints.get(dof // 2, (False, False))[dof % 2]]
    return math.sqrt(sum((product[dof] - forces[dof]) ** 2 for dof in free))


def _at_limits(result: LayoutResult, options: LayoutOptions) -> None:
    """Toda barra con área de acero trabaja a σt y toda barra con área de concreto a σc (con una carga)."""
    assert result.steel_areas is not None and result.concrete_areas is not None  # two_areas (D-187)
    scale = max(max(result.steel_areas), max(result.concrete_areas))
    for q, steel, concrete in zip(result.forces[0], result.steel_areas, result.concrete_areas, strict=True):
        if steel > 1e-6 * scale:
            assert q == pytest.approx(options.sigma_t * steel, rel=1e-6, abs=1e-9 * scale)
        if concrete > 1e-6 * scale:
            assert -q == pytest.approx(options.sigma_c * concrete, rel=1e-6, abs=1e-9 * scale)


@pytest.mark.parametrize("backend", BACKENDS)
def test_lp_duals_follow_one_convention(backend: str) -> None:
    """min x1 + 2·x2 con x1 + x2 = 3 y x1 ≤ 1: x = (1, 2), objetivo 5; dual de la igualdad ∂f/∂b = 2 y de la
    desigualdad 1 − 2 = −1 (resuelto a mano)."""
    matrix = SparseMatrix((0, 0, 1), (0, 1, 0), (1.0, 1.0, 1.0), (2, 2))
    solution = solve_lp((1.0, 2.0), matrix, ((3.0, -math.inf), (3.0, 1.0)), ((0.0, 0.0), (math.inf, math.inf)), backend=backend)
    assert solution.status == "optimal"
    assert solution.x == pytest.approx((1.0, 2.0))
    assert solution.objective == pytest.approx(5.0)
    assert solution.duals == pytest.approx((2.0, -1.0))


@pytest.mark.parametrize("backend", BACKENDS)
@pytest.mark.parametrize("case", ORACLE["cases"], ids=[case["id"] for case in ORACLE["cases"]])
def test_layout_matches_the_oracle(case: dict[str, Any], backend: str) -> None:
    gs, restraints, forces = _oracle_problem(case)
    options = LayoutOptions(case["sigma_t"], case["sigma_c"], backend=backend)
    result = optimize_layout(gs, restraints, [forces], options)
    assert result.status == "optimal"
    assert result.volume == pytest.approx(case["volume"], rel=LP_TOLERANCE)
    assert case["unique"]  # los casos del oráculo tienen solución única: se comparan las fuerzas
    scale = max(map(abs, case["forces"]))
    assert result.forces[0] == pytest.approx(case["forces"], abs=1e-6 * scale)
    _at_limits(result, options)


@pytest.mark.parametrize("case", ORACLE["cases"], ids=[case["id"] for case in ORACLE["cases"]])
def test_backends_agree_on_forces_and_duals_when_the_solution_is_unique(case: dict[str, Any]) -> None:
    gs, restraints, forces = _oracle_problem(case)
    results = [optimize_layout(gs, restraints, [forces], LayoutOptions(case["sigma_t"], case["sigma_c"], backend=backend))
               for backend in BACKENDS]
    first, second = results
    assert first.objective == pytest.approx(second.objective, rel=LP_TOLERANCE)
    scale = max(map(abs, case["forces"]))
    assert first.forces[0] == pytest.approx(second.forces[0], abs=1e-6 * scale)
    assert first.displacements[0] == pytest.approx(second.displacements[0], rel=1e-6, abs=1e-9)


def _single_area_volume(gs: GroundStructure, restraints: dict[int, tuple[bool, ...]], forces: tuple[float, ...],
                        sigma: tuple[float, float]) -> tuple[float, tuple[float, ...]]:
    """El LP de un área por barra de Xia et al. (2024), ec. 1, armado aquí con solve_lp: min Σ l·a con B·q = f en los
    grados libres y −σc·a ≤ q ≤ σt·a. (volumen, fuerzas)."""
    sigma_t, sigma_c = sigma
    m = len(gs.bars)
    matrix = equilibrium_matrix(gs, restraints)
    free = [dof for dof in range(matrix.shape[0]) if not restraints.get(dof // 2, (False, False))[dof % 2]]
    row_of = {dof: k for k, dof in enumerate(free)}
    rows, cols, values = [], [], []
    for row, col, value in zip(matrix.rows, matrix.cols, matrix.values, strict=True):
        rows.append(row_of[row])
        cols.append(m + col)  # columnas: a (m), q (m)
        values.append(value)
    for i in range(m):  # q − σt·a ≤ 0 y −q − σc·a ≤ 0
        rows += [len(free) + 2 * i, len(free) + 2 * i, len(free) + 2 * i + 1, len(free) + 2 * i + 1]
        cols += [m + i, i, m + i, i]
        values += [1.0, -sigma_t, -1.0, -sigma_c]
    count = len(free) + 2 * m
    lower = tuple(forces[dof] for dof in free) + (-math.inf,) * (2 * m)
    upper = tuple(forces[dof] for dof in free) + (0.0,) * (2 * m)
    solution = solve_lp(tuple(gs.lengths) + (0.0,) * m, SparseMatrix(tuple(rows), tuple(cols), tuple(values), (count, 2 * m)),
                        (lower, upper), ((0.0,) * m + (-math.inf,) * m, (math.inf,) * (2 * m)))
    assert solution.status == "optimal"
    return solution.objective, solution.x[m:]


@pytest.mark.parametrize("case", ORACLE["cases"], ids=[case["id"] for case in ORACLE["cases"]])
def test_two_areas_with_one_load_equal_the_single_area_lp(case: dict[str, Any]) -> None:
    """Con una carga y w_steel = 1, el LP de dos áreas da el volumen y (con solución única) las fuerzas del de un área."""
    gs, restraints, forces = _oracle_problem(case)
    result = optimize_layout(gs, restraints, [forces], LayoutOptions(case["sigma_t"], case["sigma_c"]))
    volume, single = _single_area_volume(gs, restraints, forces, (case["sigma_t"], case["sigma_c"]))
    assert result.volume == pytest.approx(volume, rel=LP_TOLERANCE)
    assert result.forces[0] == pytest.approx(single, abs=1e-6 * max(map(abs, case["forces"])))


def test_two_areas_equal_the_single_area_lp_on_hgs1() -> None:
    gs, restraints, forces, _ = _hgs1((20, 10))
    result = optimize_layout(gs, restraints, [forces], LayoutOptions(1.0, 1.0))
    volume, _ = _single_area_volume(gs, restraints, forces, (1.0, 1.0))
    assert result.volume == pytest.approx(volume, rel=LP_TOLERANCE)


def test_a_heavier_steel_weight_does_not_raise_the_steel_volume() -> None:
    """Con w_steel > 1 el acero cuesta más en el objetivo: su volumen no sube (sensibilidad, D-184)."""
    gs, restraints, forces, _ = _hgs1((20, 10))
    plain = optimize_layout(gs, restraints, [forces], LayoutOptions(1.0, 1.0))
    heavy = optimize_layout(gs, restraints, [forces], LayoutOptions(1.0, 1.0, w_steel=4.0))
    assert heavy.steel_volume is not None and plain.steel_volume is not None  # two_areas (D-187)
    assert heavy.steel_volume <= plain.steel_volume * (1 + LP_TOLERANCE)
    assert heavy.steel_volume < plain.steel_volume
    assert heavy.volume >= plain.volume * (1 - LP_TOLERANCE)


@pytest.mark.parametrize("backend", BACKENDS)
def test_hgs1_20x10_with_and_without_member_adding(backend: str) -> None:
    """Tabla 1 de He, Gilbert y Song (2019): 7.0747·P·L/σ con 20 × 10, con y sin member adding (el mismo volumen)."""
    gs, restraints, forces, diagonal = _hgs1((20, 10))
    options = LayoutOptions(1.0, 1.0, backend=backend)
    full = optimize_layout(gs, restraints, [forces], options)
    adding = optimize_layout(gs, restraints, [forces], LayoutOptions(1.0, 1.0, backend=backend, initial_length=diagonal))
    assert round(full.volume / 10.0, 4) == pytest.approx(7.0747)
    assert adding.volume == pytest.approx(full.volume, rel=1e-6)
    assert adding.iterations > 1
    assert full.warnings == adding.warnings == ()  # el vértice final tiene el volumen del punto interior (D-186)
    for result in (full, adding):
        assert _residual(result, gs, restraints, forces) < 1e-6
        _at_limits(result, options)


def test_hgs1_40x20_with_member_adding() -> None:
    gs, restraints, forces, diagonal = _hgs1((40, 20))
    result = optimize_layout(gs, restraints, [forces], LayoutOptions(1.0, 1.0, initial_length=diagonal))
    assert round(result.volume / 10.0, 4) == pytest.approx(7.0454)
    assert result.warnings == ()
    assert _residual(result, gs, restraints, forces) < 1e-6


@pytest.mark.slow
@pytest.mark.skipif(not os.environ.get("STRUCTURELAB_SLOW"), reason="60 × 30 (más de un millón de barras potenciales): con "
                    "STRUCTURELAB_SLOW=1")
def test_hgs1_60x30_with_member_adding() -> None:
    gs, restraints, forces, diagonal = _hgs1((60, 30))
    start = time.perf_counter()
    result = optimize_layout(gs, restraints, [forces], LayoutOptions(1.0, 1.0, initial_length=diagonal))
    print(f"60 × 30 con member adding: {time.perf_counter() - start:.1f} s, {result.iterations} iteraciones")
    assert round(result.volume / 10.0, 4) == pytest.approx(7.0376)
    assert result.warnings == ()


@pytest.mark.parametrize("backend", BACKENDS)
def test_fg2_lp_volume(backend: str) -> None:
    """FG-2 de Fairclough y Gilbert (2020): dominio de 5d × 4d con malla de 11 × 9 = 99 nudos, apoyos articulados en
    (0, d) y (0, 3d), carga 2Q hacia abajo en (5d, 2d); LP con conectividad completa: 40.45·Q·d (σ = 1)."""
    domain = effective_domain(((0.0, 0.0), (5.0, 0.0), (5.0, 4.0), (0.0, 4.0)))
    gs = ground_structure(domain, 0.5)
    assert len(gs.nodes) == 99
    supports = [k for k, node in enumerate(gs.nodes) if math.dist(node, (0.0, 1.0)) < 1e-9 or math.dist(node, (0.0, 3.0)) < 1e-9]
    restraints = {k: (True, True) for k in supports}
    loaded = next(k for k, node in enumerate(gs.nodes) if math.dist(node, (5.0, 2.0)) < 1e-9)
    forces = nodal_forces(len(gs.nodes), 2, {loaded: (0.0, -2.0)})
    options = LayoutOptions(1.0, 1.0, backend=backend)
    result = optimize_layout(gs, restraints, [forces], options)
    assert round(result.volume, 2) == pytest.approx(40.45)
    assert _residual(result, gs, restraints, forces) < 1e-6
    _at_limits(result, options)


def test_a_load_on_a_supported_node_goes_to_its_reaction() -> None:
    """f se anula en los grados restringidos (D-186): una carga sobre un nudo apoyado no vuelve infactible el LP y aparece
    entera en su reacción; R = B·q − f es la fuerza del apoyo sobre el elemento y el conjunto queda en equilibrio."""
    case = next(case for case in ORACLE["cases"] if case["id"] == "viga-dos-cargas")
    gs, restraints, forces = _oracle_problem(case)
    loaded = list(forces)
    loaded[1] -= 5.0  # 5 hacia abajo sobre el apoyo articulado A (nudo 0)
    options = LayoutOptions(1.0, 1.0)
    base = optimize_layout(gs, restraints, [forces], options)
    result = optimize_layout(gs, restraints, [tuple(loaded)], options)
    assert result.status == "optimal"
    assert result.volume == pytest.approx(base.volume, rel=LP_TOLERANCE)
    assert result.reactions[0][0][1] == pytest.approx(base.reactions[0][0][1] + 5.0)
    total = [0.0, 0.0, 0.0]  # Fx, Fy y momento respecto al origen
    applied = {k: (loaded[2 * k], loaded[2 * k + 1]) for k in range(len(gs.nodes))}
    for node, (rx, ry) in result.reactions[0].items():
        fx, fy = applied[node]
        applied[node] = (fx + rx, fy + ry)
    for node, (fx, fy) in applied.items():
        x, y = gs.nodes[node]
        total[0] += fx
        total[1] += fy
        total[2] += x * fy - y * fx
    assert total == pytest.approx([0.0, 0.0, 0.0], abs=1e-6)


def test_a_uniform_load_follows_the_real_tributary_lengths() -> None:
    """Carga uniforme en un tramo con nudos a distancias desiguales (0, 1, 3, 6): longitudes tributarias 0.5, 1.5, 2.5 y
    1.5 (la mitad de cada distancia a un vecino); las nodales suman la total y tienen su centroide en el del tramo."""
    nodes = ((0.0, 0.0), (1.0, 0.0), (3.0, 0.0), (6.0, 0.0), (3.0, 2.0))
    assert nodes_on_segment(nodes, (0.0, 0.0), (6.0, 0.0), 1e-9) == [0, 1, 2, 3]
    forces = uniform_load(nodes, (0.0, 0.0), (6.0, 0.0), (0.0, -12.0), 1e-9)
    assert {node: force[1] for node, force in forces.items()} == pytest.approx({0: -1.0, 1: -3.0, 2: -5.0, 3: -3.0})
    total = sum(force[1] for force in forces.values())
    assert total == pytest.approx(-12.0)
    assert sum(nodes[node][0] * force[1] for node, force in forces.items()) / total == pytest.approx(3.0)


def test_a_support_on_a_segment_restrains_its_nodes_and_reports_each_reaction() -> None:
    """Apoyo en tramo (placa) de (0, 0) a (2, 0): restringe sus tres nudos y la reacción se reporta por nudo; en F5 el nudo
    se revisa con la reacción total y el ancho de placa (riesgo registrado en D-186)."""
    nodes = ((0.0, 0.0), (1.0, 0.0), (2.0, 0.0), (1.0, 1.0))
    restraints = segment_restraints(nodes, (0.0, 0.0), (2.0, 0.0), (True, True), 1e-9)
    assert restraints == {0: (True, True), 1: (True, True), 2: (True, True)}
    bars = ((0, 3), (1, 3), (2, 3))
    gs = GroundStructure(2, nodes, bars, tuple(math.dist(nodes[a], nodes[b]) for a, b in bars))
    forces = nodal_forces(len(nodes), 2, {3: (0.0, -6.0)})
    result = optimize_layout(gs, restraints, [forces], LayoutOptions(1.0, 1.0))
    assert set(result.reactions[0]) == {0, 1, 2}
    assert sum(reaction[1] for reaction in result.reactions[0].values()) == pytest.approx(6.0)


def test_without_the_opt_extra_the_error_says_how_to_install_it(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(solver, "_installed", lambda name: False)
    case = ORACLE["cases"][0]
    gs, restraints, forces = _oracle_problem(case)
    with pytest.raises(SolverUnavailable, match=r"pip install structurelab-rc\[opt\]"):
        optimize_layout(gs, restraints, [forces], LayoutOptions(case["sigma_t"], case["sigma_c"]))
