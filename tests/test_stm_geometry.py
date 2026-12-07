"""Optimización geométrica del modelo de bielas y tirantes (fase F4b, D-189): extracción del layout del LP, NLP con las
coordenadas de los nudos, áreas y fuerzas (He y Gilbert 2015, ec. 2 y 18), límites de movimiento, fusión de nudos y
nudos de cruce.

Validación: las derivadas analíticas (ec. 4–7 de HG15) contra diferencias finitas; el oráculo propio
(tests/oracles/mechanics/stm_geometry.json: posición óptima por Nelder–Mead sobre el LP exacto); los ejemplos de HG15
con single_area (Hemp, Michell y Chan, columna «con optimización geométrica», a menos de 0.5 % y sin superar el LP;
decisión del usuario); y propiedades en two_areas. Las comparaciones de volumen llevan tolerancia relativa de 10⁻⁶
(D-187).
"""

import json
import math
import os
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from structurelab_rc.mechanics.stm import geometry, solver
from structurelab_rc.mechanics.stm.domain import Domain, effective_domain
from structurelab_rc.mechanics.stm.geometry import GeometryOptions, GeometryResult, optimize_geometry
from structurelab_rc.mechanics.stm.ground import GroundStructure, equilibrium_matrix, ground_structure
from structurelab_rc.mechanics.stm.layout import LayoutOptions, optimize_layout
from structurelab_rc.mechanics.stm.loads import combine, nodal_forces
from structurelab_rc.mechanics.stm.milp import optimize_layout_milp as milp_layout
from structurelab_rc.mechanics.stm.simplify import Truss, crossing_pairs, crossovers, merge_collinear, merge_groups

ORACLE = json.loads((Path(__file__).parent / "oracles" / "mechanics" / "stm_geometry.json").read_text(encoding="utf-8"))
REL = 1e-6  # tolerancia relativa de las comparaciones de volumen (D-187)
SLOW = pytest.mark.skipif(not os.environ.get("STRUCTURELAB_SLOW"), reason="ejemplo de HG15 de varios minutos: con STRUCTURELAB_SLOW=1")
PUBLISHED = 0.005  # a menos de 0.5 % del volumen publicado (decisión del usuario, D-189)

Problem = tuple[GroundStructure, dict[int, tuple[bool, ...]], list[tuple[float, ...]]]


def _node(gs: GroundStructure, point: tuple[float, float]) -> int:
    return next(k for k, node in enumerate(gs.nodes) if math.dist(node, point) < 1e-9)


def _at_most(a: float, b: float) -> bool:
    return a <= b * (1 + REL)


# --- Derivadas por barra (ec. 4–7 de HG15) contra diferencias finitas ---

BARS = [((0.3, -0.2), (3.1, 4.4), 1.7, -2.3), ((1.0, 2.0), (-2.5, 0.5), 0.4, 3.1), ((0.0, 0.0), (3.0, 4.0), 2.0, 5.0)]
STEP = 1e-6


def _length(z: Sequence[float]) -> float:
    return math.hypot(z[2] - z[0], z[3] - z[1])


def _volume(z: Sequence[float]) -> float:
    """V = l·a con z = [xA, yA, xB, yB, a, q]."""
    return _length(z) * z[4]


def _cosine(z: Sequence[float]) -> float:
    return z[5] * (z[2] - z[0]) / _length(z)


def _sine(z: Sequence[float]) -> float:
    return z[5] * (z[3] - z[1]) / _length(z)


def _gradient(f: Callable[[Sequence[float]], float], z: Sequence[float]) -> list[float]:
    out = []
    for i in range(len(z)):
        up, down = list(z), list(z)
        up[i] += STEP
        down[i] -= STEP
        out.append((f(up) - f(down)) / (2 * STEP))
    return out


def _hessian(f: Callable[[Sequence[float]], float], z: Sequence[float]) -> list[list[float]]:
    """Diferencias centradas de segundo orden con paso 10⁻⁴: [f(+h_i+h_j) − f(+h_i−h_j) − f(−h_i+h_j) + f(−h_i−h_j)]/4h²
    (error ~10⁻⁸; las diferencias de diferencias con pasos más chicos dan ruido de redondeo de ~10⁻⁵)."""
    h = 1e-4

    def at(i: int, si: float, j: int, sj: float) -> float:
        point = list(z)
        point[i] += si * h
        point[j] += sj * h
        return f(point)

    return [[(at(i, 1, j, 1) - at(i, 1, j, -1) - at(i, -1, j, 1) + at(i, -1, j, -1)) / (4 * h * h) for j in range(len(z))]
            for i in range(len(z))]


def _close(got: Sequence[Sequence[float]] | Sequence[float], want: Sequence[Sequence[float]] | Sequence[float], tol: float) -> None:
    flat_got = [v for row in got for v in (row if isinstance(row, Sequence) else [row])]
    flat_want = [v for row in want for v in (row if isinstance(row, Sequence) else [row])]
    assert len(flat_got) == len(flat_want)
    for g, w in zip(flat_got, flat_want, strict=True):
        assert g == pytest.approx(w, abs=tol)


@pytest.mark.parametrize("bar", BARS)
def test_volume_gradient_and_hessian(bar: tuple[Any, ...]) -> None:
    """Ec. 4 y 6: ∇(l·a) y ∇²(l·a) respecto a [xA, yA, xB, yB, a, q]."""
    start, end, area, force = bar
    z = [*start, *end, area, force]
    _close(geometry.volume_gradient(start, end, area), _gradient(_volume, z), 1e-7)
    _close(geometry.volume_hessian(start, end, area), _hessian(_volume, z), 1e-5)


@pytest.mark.parametrize("bar", BARS)
def test_equilibrium_jacobian(bar: tuple[Any, ...]) -> None:
    """Ec. 5: el jacobiano de las cuatro filas de B·q de la barra (−q cos θ, −q sin θ, q cos θ, q sin θ)."""
    start, end, area, force = bar
    z = [*start, *end, area, force]
    rows = [_gradient(lambda v: -_cosine(v), z), _gradient(lambda v: -_sine(v), z), _gradient(_cosine, z), _gradient(_sine, z)]
    _close(geometry.equilibrium_jacobian(start, end, force), rows, 1e-7)


@pytest.mark.parametrize("bar", BARS)
def test_cosine_and_sine_hessians(bar: tuple[Any, ...]) -> None:
    """Ec. 7: ∇²(q cos θ) y la análoga ∇²(q sin θ)."""
    start, end, area, force = bar
    z = [*start, *end, area, force]
    _close(geometry.cosine_hessian(start, end, force), _hessian(_cosine, z), 1e-5)
    _close(geometry.sine_hessian(start, end, force), _hessian(_sine, z), 1e-5)


def test_the_q_row_of_equation_7_is_minus_y_squared_over_l_cubed() -> None:
    """La fila de q de la ec. 7: ∂²(q cos θ)/∂q∂x_A = −Y²/l³ (el texto del PDF de HG15 lee −Y/l³; posible errata, D-189).
    Con X = 3, Y = 4, l = 5: −16/125."""
    hessian = geometry.cosine_hessian((0.0, 0.0), (3.0, 4.0), 5.0)
    assert hessian[5][0] == pytest.approx(-16 / 125)
    assert hessian[0][5] == pytest.approx(-16 / 125)


# --- Derivadas ensambladas del NLP ---


def _assembly_case(formulation: str) -> tuple[Any, list[float]]:
    case = next(c for c in ORACLE["cases"] if c["id"] == "dos-combinaciones-two-areas")
    gs, restraints, loads = _oracle_problem(case)
    options = LayoutOptions(case["sigma_t"], case["sigma_c"], w_steel=1.5 if formulation == "two_areas" else 1.0,
                            formulation=formulation)
    truss = Truss.from_ground(gs, restraints, loads, movable={})
    assembly = geometry._Assembly(truss, options)
    blocks = 2 if formulation == "two_areas" else 1
    count = assembly.coordinates + blocks * len(truss.bars) + 2 * len(truss.bars)
    z = [0.3 + 0.17 * math.sin(1.3 * i) for i in range(count)]
    z[: assembly.coordinates] = [assembly.start[i] + 0.05 * math.cos(i) for i in range(assembly.coordinates)]
    return assembly, z


@pytest.mark.parametrize("formulation", ["two_areas", "single_area"])
def test_assembled_objective_derivatives(formulation: str) -> None:
    assembly, z = _assembly_case(formulation)
    _close(assembly.gradient(z), _gradient(assembly.objective, z), 1e-6)
    _close(assembly.objective_hessian(z).toarray().tolist(), _hessian(assembly.objective, z), 1e-4)


@pytest.mark.parametrize("formulation", ["two_areas", "single_area"])
def test_assembled_equilibrium_derivatives(formulation: str) -> None:
    """El jacobiano de B(x)·q_k − f_k (dos combinaciones) y la hessiana de Σ v·c contra diferencias finitas."""
    assembly, z = _assembly_case(formulation)
    jacobian = assembly.equilibrium_jacobian(z).toarray().tolist()
    rows = len(assembly.equilibrium(z))
    for r in range(rows):
        def row(v: Sequence[float], r: int = r) -> float:
            return float(assembly.equilibrium(v)[r])

        _close(jacobian[r], _gradient(row, z), 1e-6)
    weights = [0.7 * math.cos(2.1 * r) for r in range(rows)]
    _close(assembly.equilibrium_hessian(z, weights).toarray().tolist(),
           _hessian(lambda v: sum(w * c for w, c in zip(weights, assembly.equilibrium(v), strict=True)), z), 1e-4)


# --- Oráculo: posición óptima de los nudos libres ---


def _oracle_problem(case: dict[str, Any]) -> Problem:
    nodes = tuple(tuple(node) for node in case["nodes"])
    bars = tuple(tuple(bar) for bar in case["bars"])
    gs = GroundStructure(2, nodes, bars, tuple(math.dist(nodes[a], nodes[b]) for a, b in bars))
    restraints = {int(node): tuple(axes) for node, axes in case["supports"].items()}
    loads = [nodal_forces(len(nodes), 2, {int(node): tuple(force) for node, force in load.items()}) for load in case["loads"]]
    return gs, restraints, loads


@pytest.mark.parametrize("case", ORACLE["cases"], ids=[case["id"] for case in ORACLE["cases"]])
def test_geometry_matches_the_oracle(case: dict[str, Any]) -> None:
    gs, restraints, loads = _oracle_problem(case)
    options = LayoutOptions(case["sigma_t"], case["sigma_c"], w_steel=case.get("w_steel", 1.0), formulation=case["formulation"])
    result = optimize_geometry(gs, restraints, loads, options, GeometryOptions(spacing=0.5))
    assert case["restarts_agree"]
    assert result.status == "optimal" and result.warnings == ()
    assert result.start.objective == pytest.approx(case["start_objective"], rel=REL)
    assert result.layout.objective == pytest.approx(case["objective"], rel=REL)
    for k, node in enumerate(case["free_nodes"]):
        moved = result.ground.nodes[result.origin.index(node)]
        assert moved == pytest.approx(case["position"][2 * k: 2 * k + 2], abs=2e-3)


# --- Ejemplos de He y Gilbert (2015) con single_area, desde el LP sin longitud de nudo ---


def _residuals(result: GeometryResult) -> list[float]:
    """‖B·q_k − f_k‖ en los grados libres de la geometría final, una por combinación."""
    gs, restraints = result.ground, result.restraints
    matrix = equilibrium_matrix(gs, restraints)
    free = [dof for dof in range(matrix.shape[0]) if not restraints.get(dof // gs.dim, (False,) * gs.dim)[dof % gs.dim]]
    out = []
    for q, f in zip(result.layout.forces, result.loads, strict=True):
        product = [0.0] * matrix.shape[0]
        for row, col, value in zip(matrix.rows, matrix.cols, matrix.values, strict=True):
            product[row] += value * q[col]
        out.append(math.sqrt(sum((product[dof] - f[dof]) ** 2 for dof in free)))
    return out


def _hemp(divisions: int = 30, length: float = 30.0) -> tuple[Problem, Domain, dict[int, tuple[bool, ...]], float]:
    """Hemp (HG15, Fig. 6a): medio dominio antisimétrico L × L/2, articulación en (0, L/6), los nudos del eje y = 0
    restringidos en x y móviles a lo largo de x (`movable`, D-189), P = 1 hacia abajo en (L, 0)."""
    spacing = length / divisions
    domain = effective_domain(((0.0, 0.0), (length, 0.0), (length, length / 2), (0.0, length / 2)))
    gs = ground_structure(domain, spacing, extra_points=((0.0, length / 6),))
    axis = [k for k, node in enumerate(gs.nodes) if abs(node[1]) < 1e-9]
    restraints: dict[int, tuple[bool, ...]] = dict.fromkeys(axis, (True, False))
    restraints[_node(gs, (0.0, length / 6))] = (True, True)
    loaded = _node(gs, (length, 0.0))
    movable: dict[int, tuple[bool, ...]] = {k: (True, False) for k in axis if k != loaded}
    return (gs, restraints, [nodal_forces(len(gs.nodes), 2, {loaded: (0.0, -1.0)})]), domain, movable, spacing


def _hg15(problem: Problem, domain: Domain, movable: dict[int, tuple[bool, ...]], spacing: float, merge: float) -> GeometryResult:
    gs, restraints, loads = problem
    options = LayoutOptions(1.0, 1.0, formulation="single_area", initial_length=math.hypot(spacing, spacing))
    return optimize_geometry(gs, restraints, loads, options, GeometryOptions(spacing=spacing, merge_radius=merge, movable=movable),
                             domain)


def _check_published(result: GeometryResult, reference: float, published: float) -> None:
    ratio = result.layout.volume / reference
    assert result.status == "optimal"
    assert _at_most(result.layout.volume, result.start.volume)
    assert abs(ratio - published) <= PUBLISHED * published, f"V/PL = {ratio:.5f} frente a {published}"
    assert max(_residuals(result)) < 1e-6


@pytest.mark.slow
@SLOW
def test_hemp_geometry_optimization() -> None:
    """HG15, Tabla 1 y Fig. 6c: 4.3318·PL/σ desde el LP de 30 × 15 (4.3541), r_M = ½ spacing; L = 30."""
    problem, domain, movable, spacing = _hemp()
    result = _hg15(problem, domain, movable, spacing, 0.5)
    assert result.start.volume / 30.0 == pytest.approx(4.3541, abs=5e-5)
    _check_published(result, 30.0, 4.3318)


@pytest.mark.slow
@SLOW
def test_michell_geometry_optimization() -> None:
    """HG15, Tabla 3, φ = 90°: 2.5740·PL/σ desde el LP de 60 × 60, en el medio dominio antisimétrico 2L × L bajo el eje
    y = L (malla 60 × 30), con los nudos del eje móviles en x y r_M = ¼ spacing (sección 4.2); L = 30."""
    length = 30.0
    domain = effective_domain(((0.0, 0.0), (2 * length, 0.0), (2 * length, length), (0.0, length)))
    gs = ground_structure(domain, 1.0)
    axis = [k for k, node in enumerate(gs.nodes) if abs(node[1] - length) < 1e-9]
    restraints: dict[int, tuple[bool, ...]] = dict.fromkeys(axis, (True, False))
    pins = {_node(gs, (0.0, length)), _node(gs, (2 * length, length))}
    for pin in pins:
        restraints[pin] = (True, True)
    loaded = _node(gs, (length, length))
    movable: dict[int, tuple[bool, ...]] = {k: (True, False) for k in axis if k not in pins and k != loaded}
    problem = (gs, restraints, [nodal_forces(len(gs.nodes), 2, {loaded: (0.0, -1.0)})])
    _check_published(_hg15(problem, domain, movable, 1.0, 0.25), length, 2.5740)


@pytest.mark.slow
@SLOW
def test_chan_geometry_optimization() -> None:
    """HG15, Fig. 12c: 5.2344·PL/σ desde el LP de 30 × 20 con dos casos de carga (5.2450), r_M = ½ spacing; L = 20."""
    domain = effective_domain(((0.0, 0.0), (30.0, 0.0), (30.0, 20.0), (0.0, 20.0)))
    gs = ground_structure(domain, 1.0)
    restraints: dict[int, tuple[bool, ...]] = {k: (True, True) for k, node in enumerate(gs.nodes) if abs(node[0]) < 1e-9}
    loads = [nodal_forces(len(gs.nodes), 2, {_node(gs, (30.0, 20.0)): (0.0, 1.0)}),
             nodal_forces(len(gs.nodes), 2, {_node(gs, (30.0, 0.0)): (0.0, -1.0)})]
    _check_published(_hg15((gs, restraints, loads), domain, {}, 1.0, 0.5), 20.0, 5.2344)


# --- Propiedades (two_areas, la formulación de diseño) ---


def _hgs1(overlapping: bool = False) -> tuple[Problem, Domain]:
    """HGS-1 (He, Gilbert y Song 2019): 2L × L con L = 10, malla 20 × 10, borde izquierdo empotrado, P = 1 en (20, 5)."""
    domain = effective_domain(((0.0, 0.0), (20.0, 0.0), (20.0, 10.0), (0.0, 10.0)))
    gs = ground_structure(domain, 1.0, overlapping=overlapping)
    restraints: dict[int, tuple[bool, ...]] = {k: (True, True) for k, node in enumerate(gs.nodes) if abs(node[0]) < 1e-9}
    return (gs, restraints, [nodal_forces(len(gs.nodes), 2, {_node(gs, (20.0, 5.0)): (0.0, -1.0)})]), domain


def _check_properties(result: GeometryResult, problem: Problem, domain: Domain, movable: Mapping[int, tuple[bool, ...]]) -> None:
    gs, restraints, loads = problem
    loaded = {k for load in loads for k in range(len(gs.nodes)) if any(load[2 * k: 2 * k + 2])}
    assert result.status == "optimal"
    assert _at_most(result.layout.volume, result.start.volume)
    scale = max(abs(v) for load in loads for v in load)
    assert max(_residuals(result)) < 1e-6 * scale
    tol = 1e-9 * max(domain.outline[2])
    for node in result.ground.nodes:
        assert domain.contains_point((node[0], node[1]), tol)
    for a, b in result.ground.bars:
        assert domain.contains_segment(result.ground.nodes[a][:2], result.ground.nodes[b][:2], tol)  # type: ignore[arg-type]
    for k, origin in enumerate(result.origin):
        if origin is None:
            continue
        if origin in loaded or (origin in restraints and origin not in movable):
            assert result.ground.nodes[k] == gs.nodes[origin]
        elif origin in movable:
            for axis, free in enumerate(movable[origin]):
                if not free:
                    assert result.ground.nodes[k][axis] == gs.nodes[origin][axis]
    assert result.nodes_before_crossovers < result.start.active_nodes  # antes de la fase de cruces (decisión del usuario, D-189)


@pytest.fixture(scope="module")
def hgs1() -> dict[str, Any]:
    problem, domain = _hgs1()
    gs, restraints, loads = problem
    result = optimize_geometry(gs, restraints, loads, LayoutOptions(1.0, 1.0, initial_length=math.sqrt(2)), GeometryOptions(spacing=1.0),
                               domain)
    return {"problem": problem, "domain": domain, "result": result}


def test_hgs1_geometry_properties(hgs1: dict[str, Any]) -> None:
    _check_properties(hgs1["result"], hgs1["problem"], hgs1["domain"], {})


def test_the_result_reports_its_history(hgs1: dict[str, Any]) -> None:
    result = hgs1["result"]
    assert result.inner_iterations >= 1 and result.outer_iterations >= 1
    assert result.layout.formulation == "two_areas"
    assert result.layout.joint_length == 0.0


def test_movable_axis_nodes_only_slide_along_their_axis() -> None:
    """Hemp grueso (10 × 5): los nudos del eje se mueven solo en x; los fijos, nada."""
    problem, domain, movable, spacing = _hemp(divisions=10)
    gs, restraints, loads = problem
    result = optimize_geometry(gs, restraints, loads, LayoutOptions(1.0, 1.0, formulation="single_area"),
                               GeometryOptions(spacing=spacing, movable=movable), domain)
    _check_properties(result, problem, domain, movable)
    assert any(origin in movable and result.ground.nodes[k][0] != gs.nodes[origin][0] for k, origin in enumerate(result.origin)
               if origin is not None)


def test_two_areas_with_four_combinations_is_in_equilibrium() -> None:
    """La viga X22-1 (N y mm, malla de 400 mm, C1–C4 de F3) con two_areas y σt ≠ σc."""
    domain = effective_domain(((0.0, 0.0), (1600.0, 0.0), (1600.0, 1200.0), (0.0, 1200.0)))
    gs = ground_structure(domain, 400.0, extra_points=((100.0, 0.0), (1500.0, 0.0)))
    restraints: dict[int, tuple[bool, ...]] = {_node(gs, (100.0, 0.0)): (True, True), _node(gs, (1500.0, 0.0)): (False, True)}
    left, right = _node(gs, (400.0, 1200.0)), _node(gs, (1200.0, 1200.0))
    count, couple = len(gs.nodes), 250e6 / 800.0
    base = [nodal_forces(count, 2, {left: (0.0, -150e3), right: (0.0, -150e3)}),
            nodal_forces(count, 2, {left: (-50e3, 0.0), right: (-50e3, 0.0)}),
            nodal_forces(count, 2, {left: (0.0, -couple), right: (0.0, couple)})]
    loads = combine(base, [[1.0, 1.0, 0.0], [1.0, 0.0, 1.0], [0.0, 1.0, 1.0], [1.0, 1.0, 1.0]])
    result = optimize_geometry(gs, restraints, loads, LayoutOptions(2.0, 1.0), GeometryOptions(spacing=400.0), domain)
    assert len(result.layout.forces) == 4
    _check_properties(result, (gs, restraints, list(loads)), domain, {})


def test_starting_from_the_joint_cost_layout() -> None:
    """start = "joint": parte del layout de F4a (HGS-1 con s = 1); el volumen de la GO va sin s y no supera el de partida
    (decisión del usuario, D-189: solo propiedades)."""
    problem, domain = _hgs1(overlapping=True)
    gs, restraints, loads = problem
    options = LayoutOptions(1.0, 1.0, initial_length=math.sqrt(2), joint_fraction=0.05)
    result = optimize_geometry(gs, restraints, loads, options, GeometryOptions(spacing=1.0, start="joint"), domain)
    assert result.start.joint_length == pytest.approx(1.0)
    assert result.layout.joint_length == 0.0
    assert _at_most(result.layout.volume, result.start.volume)
    assert max(_residuals(result)) < 1e-6


def test_a_non_convex_domain_keeps_every_bar_inside() -> None:
    """Dominio en L: el layout rodea la esquina entrante (1, 1); ninguna barra final la corta."""
    domain = effective_domain(((0.0, 0.0), (4.0, 0.0), (4.0, 1.0), (1.0, 1.0), (1.0, 4.0), (0.0, 4.0)))
    gs = ground_structure(domain, 0.5)
    restraints: dict[int, tuple[bool, ...]] = {k: (True, True) for k, node in enumerate(gs.nodes) if abs(node[1] - 4.0) < 1e-9}
    loads = [nodal_forces(len(gs.nodes), 2, {_node(gs, (4.0, 0.5)): (0.0, -1.0)})]
    result = optimize_geometry(gs, restraints, loads, LayoutOptions(1.0, 1.0), GeometryOptions(spacing=0.5), domain)
    _check_properties(result, (gs, restraints, loads), domain, {})


# --- Posproceso de cruces (D-191) ---


def _strut_crossings(result: GeometryResult) -> list[tuple[int, int]]:
    struts = [member.bar for member in result.layout.members if member.kind in {"strut", "mixed"}]
    return crossing_pairs(result.ground.nodes, result.ground.bars, struts, 1e-9)


def test_the_final_layout_has_no_strut_crossings(hgs1: dict[str, Any]) -> None:
    """Con final_crossings = "struts" (por omisión): nudos en los cruces de bielas que dejó la GO y el LP una vez; el
    resultado no tiene cruces biela–biela sin nudo (ACI 23.2.6; NSR C-A.2.4) y reporta los conteos."""
    result = hgs1["result"]
    assert GeometryOptions(spacing=1.0).final_crossings == "struts"
    assert _strut_crossings(result) == []
    assert result.crossings_remaining == 0
    assert result.crossings_found >= result.crossings_resolved >= 0


def test_final_crossings_options() -> None:
    """"none" no toca el resultado de la GO; "struts" no sube el objetivo (el layout anterior sigue siendo factible);
    "all" deja el modelo sin ningún cruce sin nudo (Hemp grueso, 10 × 5)."""
    problem, domain, movable, spacing = _hemp(divisions=10)
    gs, restraints, loads = problem
    options = LayoutOptions(1.0, 1.0, formulation="single_area")

    def run(mode: str) -> GeometryResult:
        return optimize_geometry(gs, restraints, loads, options, GeometryOptions(spacing=spacing, movable=movable, final_crossings=mode),
                                 domain)

    none, struts, every = run("none"), run("struts"), run("all")
    assert none.crossings_resolved == 0 and none.crossings_remaining == 0
    assert struts.layout.objective <= none.layout.objective * (1 + REL)
    assert _strut_crossings(struts) == []
    assert crossing_pairs(every.ground.nodes, every.ground.bars, [m.bar for m in every.layout.members], 1e-9) == []
    assert every.crossings_resolved >= struts.crossings_resolved
    assert max(_residuals(every)) < 1e-6
    with pytest.raises(ValueError, match="final_crossings"):
        run("otro")


def test_crossovers_struts_inside_the_loop() -> None:
    """crossovers = "struts" (D-191): el lazo externo crea nudos solo en los cruces entre bielas, que el lazo interno
    puede mover y fundir; el resultado no tiene cruces de bielas sin nudo. Un valor desconocido es un error."""
    problem, domain, movable, spacing = _hemp(divisions=10)
    gs, restraints, loads = problem
    options = LayoutOptions(1.0, 1.0, formulation="single_area")
    result = optimize_geometry(gs, restraints, loads, options, GeometryOptions(spacing=spacing, movable=movable, crossovers="struts"),
                               domain)
    assert _strut_crossings(result) == []
    assert max(_residuals(result)) < 1e-6
    with pytest.raises(ValueError, match="crossovers"):
        optimize_geometry(gs, restraints, loads, options, GeometryOptions(spacing=spacing, crossovers="si"), domain)


# --- Tope de tiempo total (decisión del usuario, D-191) ---


def _simulated_clock(monkeypatch: pytest.MonkeyPatch, per_step: float) -> list[int]:
    """Reloj simulado para la GO: el tiempo solo avanza per_step segundos al terminar cada paso del lazo interno.
    Devuelve la lista de pasos dados (se llena al correr)."""
    clock = [0.0]
    steps: list[int] = []
    real = geometry._Procedure.step

    def step(self: Any, state: Any) -> float:
        movement = real(self, state)
        steps.append(len(steps))
        clock[0] += per_step
        return movement

    monkeypatch.setattr(geometry, "time", SimpleNamespace(monotonic=lambda: clock[0]))
    monkeypatch.setattr(geometry._Procedure, "step", step)
    return steps


def test_the_geometry_time_limit_returns_the_best_accepted_layout(monkeypatch: pytest.MonkeyPatch) -> None:
    """time_limit es un plazo único para toda la GO, revisado en cada iteración del lazo interno: al agotarse, el mejor
    layout aceptado con el posproceso de cruces, un aviso y stop_reason = "time_limit". Cada paso consume 10 s de 5."""
    steps = _simulated_clock(monkeypatch, 10.0)
    problem, domain = _hgs1()
    gs, restraints, loads = problem
    result = optimize_geometry(gs, restraints, loads, LayoutOptions(1.0, 1.0, initial_length=math.sqrt(2)),
                               GeometryOptions(spacing=1.0, time_limit=5.0), domain)
    assert len(steps) == 1
    assert result.stop_reason == "time_limit"
    assert any("tope de tiempo" in warning for warning in result.warnings)
    assert result.status == "optimal"
    assert _at_most(result.layout.volume, result.start.volume)
    assert max(_residuals(result)) < 1e-6
    assert _strut_crossings(result) == [] and result.crossings_remaining == 0


def test_without_an_accepted_step_the_start_is_returned_post_processed(monkeypatch: pytest.MonkeyPatch) -> None:
    """Con el plazo agotado antes del primer paso, el layout inicial (extraído del LP) con el posproceso de cruces."""
    steps = _simulated_clock(monkeypatch, 10.0)
    problem, domain = _hgs1()
    gs, restraints, loads = problem
    result = optimize_geometry(gs, restraints, loads, LayoutOptions(1.0, 1.0, initial_length=math.sqrt(2)),
                               GeometryOptions(spacing=1.0, time_limit=0.0), domain)
    assert steps == []
    assert result.stop_reason == "time_limit" and result.inner_iterations == 0
    assert result.layout.objective == pytest.approx(result.start.objective, rel=1e-6)
    assert _strut_crossings(result) == [] and result.crossings_remaining == 0
    assert max(_residuals(result)) < 1e-6


def test_the_milp_start_gets_only_the_remaining_time(monkeypatch: pytest.MonkeyPatch) -> None:
    """Con start = "milp", el MILP recibe como tope el menor entre el suyo y lo que queda del plazo de la GO."""
    _simulated_clock(monkeypatch, 0.0)
    seen: list[float] = []
    real = milp_layout

    def recording(*args: Any) -> Any:
        seen.append(args[-1].time_limit)
        return real(*args)

    monkeypatch.setattr(geometry, "optimize_layout_milp", recording)
    problem, domain = _hgs1()
    gs, restraints, loads = problem
    optimize_geometry(gs, restraints, loads, LayoutOptions(1.0, 1.0, initial_length=math.sqrt(2)),
                      GeometryOptions(spacing=1.0, start="milp", time_limit=100.0, max_inner=1), domain)
    assert seen == [pytest.approx(100.0)]


def test_the_stop_reason_of_a_converged_run(hgs1: dict[str, Any]) -> None:
    assert GeometryOptions(spacing=1.0).time_limit == 1800.0
    assert hgs1["result"].stop_reason == "converged"


def _recording_solver(monkeypatch: pytest.MonkeyPatch, on_call: Callable[[dict[str, Any]], solver.LpSolution | None]) -> list[float]:
    """Envuelve solver.solve_lp: registra el time_limit de cada LP que se resuelve dentro de los lazos de la GO (después
    del LP de partida y de la extracción) y deja que on_call devuelva otra solución."""
    limits: list[float] = []
    inside = [False]
    real_solve, real_run = solver.solve_lp, geometry._Procedure.run

    def solve(*args: Any, **kwargs: Any) -> solver.LpSolution:
        if inside[0]:
            limits.append(kwargs.get("time_limit", math.inf))
            replaced = on_call(kwargs)
            if replaced is not None:
                return replaced
        return real_solve(*args, **kwargs)

    def run(self: Any, state: Any) -> tuple[int, int]:
        inside[0] = True
        try:
            return real_run(self, state)
        finally:
            inside[0] = False

    monkeypatch.setattr(solver, "solve_lp", solve)
    monkeypatch.setattr(geometry._Procedure, "run", run)
    return limits


def test_the_geometry_passes_its_remaining_time_to_every_lp(monkeypatch: pytest.MonkeyPatch) -> None:
    """Cada LP de los lazos de la GO (la SLP y los LP exactos por optimize_layout) recibe como tope lo que queda del plazo."""
    _simulated_clock(monkeypatch, 10.0)
    limits = _recording_solver(monkeypatch, lambda kwargs: None)
    problem, domain = _hgs1()
    gs, restraints, loads = problem
    optimize_geometry(gs, restraints, loads, LayoutOptions(1.0, 1.0, initial_length=math.sqrt(2)),
                      GeometryOptions(spacing=1.0, time_limit=100.0, max_inner=2), domain)
    assert limits
    assert all(math.isfinite(limit) and limit <= 100.0 + 1e-9 for limit in limits)
    assert min(limits) <= 90.0 + 1e-9  # el segundo paso, tras 10 s simulados, recibe lo que queda


def test_a_time_limited_lp_ends_the_geometry_as_time_limit(monkeypatch: pytest.MonkeyPatch) -> None:
    """Si un LP de la SLP termina por tiempo (el reloj ya pasó el plazo), la GO para con stop_reason = "time_limit" y aviso,
    no como paso fallido ni como convergencia."""
    clock = [0.0]
    monkeypatch.setattr(geometry, "time", SimpleNamespace(monotonic=lambda: clock[0]))

    def expire(kwargs: dict[str, Any]) -> solver.LpSolution:
        clock[0] = 1e6
        return solver.LpSolution(solver.TIME_LIMIT, (), math.nan, (), "HiGHS: Time limit reached")

    _recording_solver(monkeypatch, expire)
    problem, domain = _hgs1()
    gs, restraints, loads = problem
    result = optimize_geometry(gs, restraints, loads, LayoutOptions(1.0, 1.0, initial_length=math.sqrt(2)),
                               GeometryOptions(spacing=1.0, time_limit=100.0), domain)
    assert result.stop_reason == "time_limit"
    assert any("tope de tiempo" in warning for warning in result.warnings)
    assert result.status == "optimal" and _at_most(result.layout.volume, result.start.volume)


def test_the_lp_status_ends_the_geometry_even_before_the_clock(monkeypatch: pytest.MonkeyPatch) -> None:
    """La GO termina con "time_limit" por el ESTADO del LP, aunque el reloj quede unos milisegundos antes del plazo."""
    clock = [0.0]
    monkeypatch.setattr(geometry, "time", SimpleNamespace(monotonic=lambda: clock[0]))

    def expire(kwargs: dict[str, Any]) -> solver.LpSolution:
        clock[0] = 100.0 - 0.005
        return solver.LpSolution(solver.TIME_LIMIT, (), math.nan, (), "HiGHS: Time limit reached")

    _recording_solver(monkeypatch, expire)
    problem, domain = _hgs1()
    gs, restraints, loads = problem
    result = optimize_geometry(gs, restraints, loads, LayoutOptions(1.0, 1.0, initial_length=math.sqrt(2)),
                               GeometryOptions(spacing=1.0, time_limit=100.0), domain)
    assert result.stop_reason == "time_limit"
    assert any("tope de tiempo" in warning for warning in result.warnings)
    assert result.status == "optimal"


# --- Topología (simplify.py) ---


def _truss(nodes: list[tuple[float, float]], bars: list[tuple[int, int]], fixed: Mapping[int, tuple[bool, ...]] | None = None) -> Truss:
    axes = tuple(tuple((fixed or {}).get(k, (True, True))) for k in range(len(nodes)))
    return Truss(tuple(nodes), tuple(bars), tuple(range(len(nodes))), tuple((False, False) for _ in nodes),
                 (tuple(0.0 for _ in range(2 * len(nodes))),), axes)


def test_merge_collinear_removes_a_free_inline_node() -> None:
    truss = _truss([(0.0, 0.0), (1.0, 0.0), (2.0, 0.0), (1.0, 1.0)], [(0, 1), (1, 2), (0, 3), (3, 2)],
                   {0: (False, False), 2: (False, False)})
    merged = merge_collinear(truss, 1e-9)
    pairs = {tuple(sorted((merged.origin[a], merged.origin[b]))) for a, b in merged.bars}  # type: ignore[type-var]
    assert (0, 2) in pairs and len(merged.bars) == 3
    assert 1 not in merged.origin


def test_merge_collinear_keeps_loaded_supported_and_movable_nodes() -> None:
    nodes = [(0.0, 0.0), (1.0, 0.0), (2.0, 0.0)]
    for fixed in ({1: (False, False)}, {1: (True, False)}):
        truss = _truss(nodes, [(0, 1), (1, 2)], {0: (False, False), 2: (False, False), **fixed})
        assert merge_collinear(truss, 1e-9).bars == truss.bars
    loaded = Truss(tuple(nodes), ((0, 1), (1, 2)), (0, 1, 2), ((True, True), (False, False), (True, True)),
                   ((0.0, 0.0, 0.0, -1.0, 0.0, 0.0),), ((False, False), (True, True), (False, False)))
    assert merge_collinear(loaded, 1e-9).bars == loaded.bars


def test_merge_groups_targets() -> None:
    """Centroide de los libres; el nudo fijo si lo hay; dos fijos no se funden; un movable conserva su coordenada
    restringida y solo se promedia en su eje libre (ajuste del usuario, D-189); dos movable que discrepan en la
    coordenada restringida no se funden."""
    fixed: dict[int, tuple[bool, ...]] = {2: (False, False), 4: (False, False), 5: (False, False)}
    nodes = [(0.0, 0.0), (0.2, 0.0), (5.0, 5.0), (5.1, 5.0), (9.0, 0.0), (9.2, 0.0)]
    groups = {tuple(sorted(group.members)): group.point for group in merge_groups(nodes, 0.3, fixed)}
    assert groups[(0, 1)] == pytest.approx((0.1, 0.0))
    assert groups[(2, 3)] == pytest.approx((5.0, 5.0))
    assert (4, 5) not in groups
    axis: dict[int, tuple[bool, ...]] = {0: (True, False), 1: (True, False), 2: (True, False), 3: (True, False)}
    sliding = {tuple(sorted(group.members)): group.point
               for group in merge_groups([(1.0, 0.0), (1.2, 0.0), (4.0, 0.0), (4.1, 0.2)], 0.3, axis)}
    assert sliding[(0, 1)] == pytest.approx((1.1, 0.0))
    assert (2, 3) not in sliding


def test_crossovers_split_both_bars() -> None:
    truss = _truss([(0.0, 0.0), (2.0, 2.0), (0.0, 2.0), (2.0, 0.0)], [(0, 1), (2, 3)])
    crossed, created = crossovers(truss, 1e-9)
    assert created == 1
    assert crossed.nodes[-1] == pytest.approx((1.0, 1.0))
    assert crossed.origin[-1] is None
    assert len(crossed.bars) == 4
    assert crossovers(_truss([(0.0, 0.0), (2.0, 0.0), (0.0, 1.0), (2.0, 1.0)], [(0, 1), (2, 3)]), 1e-9)[1] == 0


def test_extraction_lowers_the_threshold_until_the_objective_holds() -> None:
    """Con un umbral de área alto se pierden barras necesarias: el re-LP sube o no es factible y el umbral baja hasta
    recuperar el objetivo del LP (HG15, sección 3.3.5)."""
    from structurelab_rc.mechanics.stm.simplify import extract

    problem, _ = _hgs1()
    gs, restraints, loads = problem
    options = LayoutOptions(1.0, 1.0, initial_length=math.sqrt(2), threshold=0.5)
    layout = optimize_layout(gs, restraints, loads, options)
    extracted = extract(gs, restraints, loads, layout, options, 1e-6)
    assert extracted.threshold < 0.5
    assert extracted.layout.objective == pytest.approx(layout.objective, rel=1e-6)


# --- Errores ---


def test_invalid_start_options() -> None:
    problem, _ = _hgs1()
    gs, restraints, loads = problem
    with pytest.raises(ValueError, match="start"):
        optimize_geometry(gs, restraints, loads, LayoutOptions(1.0, 1.0), GeometryOptions(spacing=1.0, start="otro"))
    with pytest.raises(ValueError, match="joint_fraction"):
        optimize_geometry(gs, restraints, loads, LayoutOptions(1.0, 1.0), GeometryOptions(spacing=1.0, start="joint"))


def test_without_scipy_the_error_says_how_to_install_it(monkeypatch: pytest.MonkeyPatch) -> None:
    problem, _ = _hgs1()
    gs, restraints, loads = problem
    monkeypatch.setattr(solver, "_installed", lambda name: False)
    with pytest.raises(solver.SolverUnavailable, match=r"pip install structurelab-rc\[opt\]"):
        optimize_geometry(gs, restraints, loads, LayoutOptions(1.0, 1.0), GeometryOptions(spacing=1.0))
