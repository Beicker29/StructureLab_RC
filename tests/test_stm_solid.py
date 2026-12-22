"""Layout 3D del modelo de bielas y tirantes (fase F7a, D-198): dominio prismático, malla y ground structure 3D, cargas y
apoyos en área, LP 3D, simplificación 3D y optimización geométrica 3D.

Validación: el oráculo propio (tests/oracles/mechanics/stm_solid.json, sin el paquete): el cabezal de 4 pilotes con su
volumen en forma cerrada V = P·(4a² + h²)/(h·σ) sobre la ground structure mínima, confirmado por enumeración (correcciones
del usuario al plan: pilotes restringidos solo en z más las restricciones mínimas de estabilidad, h ≤ 2a); en la malla
densa, solo V_malla ≤ V_pirámide (el LP puede encontrar abanicos más livianos). El prisma y la zona poliédrica de la GO
3D. Las derivadas 3D contra diferencias finitas.
"""

import json
import math
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

import numpy as np
import pytest

from structurelab_rc.mechanics.stm import geometry, milp, solid, solver
from structurelab_rc.mechanics.stm import layout as layout_module
from structurelab_rc.mechanics.stm.geometry import GeometryOptions, optimize_geometry
from structurelab_rc.mechanics.stm.ground import GroundStructure, equilibrium_matrix, ground_structure
from structurelab_rc.mechanics.stm.layout import LayoutOptions, LayoutResult, optimize_layout
from structurelab_rc.mechanics.stm.loads import nodal_forces
from structurelab_rc.mechanics.stm.simplify import Truss, crossing_pairs, merge_collinear

ORACLE = json.loads((Path(__file__).parent / "oracles" / "mechanics" / "stm_solid.json").read_text(encoding="utf-8"))
REL = 1e-6
PYRAMID = ORACLE["pyramid"]


def _residual(result: LayoutResult, gs: GroundStructure, restraints: dict[int, tuple[bool, ...]],
              loads: Sequence[Sequence[float]]) -> float:
    matrix = equilibrium_matrix(gs, restraints)
    worst = 0.0
    for q, f in zip(result.forces, loads, strict=True):
        product = [0.0] * matrix.shape[0]
        for row, col, value in zip(matrix.rows, matrix.cols, matrix.values, strict=True):
            product[row] += value * q[col]
        free = [d for d in range(matrix.shape[0]) if not restraints.get(d // gs.dim, (False,) * gs.dim)[d % gs.dim]]
        worst = max(worst, math.sqrt(sum((product[d] - f[d]) ** 2 for d in free)))
    return worst


# --- Prisma, malla y áreas ---


def test_prism_matches_the_oracle() -> None:
    case = ORACLE["prism"]
    domain = solid.prism([tuple(p) for p in case["outline"]], tuple(tuple(tuple(p) for p in o) for o in case["openings"]),
                         case["z0"], case["z1"])
    for point, inside in case["points"]:
        assert domain.contains_point(tuple(point), 1e-6) is inside, point
    for a, b, inside in case["segments"]:
        assert domain.contains_segment(tuple(a), tuple(b), 1e-6) is inside, (a, b)


def test_the_3d_geometry_of_the_checks_matches_the_oracle() -> None:
    """F7b (D-199): la salida de un rayo por el prisma, la holgura perpendicular a un eje y la distancia entre
    segmentos."""
    case, geometry = ORACLE["prism"], ORACLE["geometry"]
    domain = solid.prism([tuple(p) for p in case["outline"]], tuple(tuple(tuple(p) for p in o) for o in case["openings"]),
                         case["z0"], case["z1"])
    for point, direction, distance in geometry["rays"]:
        assert domain.ray_exit(point, direction) == pytest.approx(distance, rel=1e-9), (point, direction)
    for point, axis, clearance in geometry["clearances"]:
        assert domain.clearance(point, axis) == pytest.approx(clearance, rel=1e-9), (point, axis)
    for p, q, r, t, distance in geometry["segments"]:
        assert solid.segment_distance(p, q, r, t) == pytest.approx(distance, rel=1e-9)
        assert solid.segment_distance(r, t, p, q) == pytest.approx(distance, rel=1e-9)


def test_the_effective_prism_retreats_the_plan_and_both_faces() -> None:
    outline = ((0.0, 0.0), (2000.0, 0.0), (2000.0, 2000.0), (0.0, 2000.0))
    domain = solid.effective_prism(outline, (), 0.0, 900.0, 75.0)
    assert (domain.z0, domain.z1) == pytest.approx((75.0, 825.0))
    assert domain.contains_point((75.0, 75.0, 75.0), 1e-6)
    assert not domain.contains_point((50.0, 1000.0, 450.0), 1e-6)
    with pytest.raises(ValueError, match="recubrimiento"):
        solid.effective_prism(outline, (), 0.0, 100.0, 75.0)


def test_the_3d_grid_is_the_plan_grid_times_the_levels() -> None:
    outline = ((0.0, 0.0), (1000.0, 0.0), (1000.0, 1000.0), (0.0, 1000.0))
    domain = solid.prism(outline, (), 0.0, 600.0)
    nodes = domain.grid(250.0)
    assert len(nodes) == 5 * 5 * 4  # 4 divisiones en planta por eje y ⌈600/250⌉ = 3 en altura
    assert {round(node.point[2], 6) for node in nodes} == {0.0, 200.0, 400.0, 600.0}
    assert all(len(node.index) == 3 for node in nodes)


def test_an_area_load_takes_the_face_nodes_inside_the_area_and_keeps_the_resultant() -> None:
    outline = ((0.0, 0.0), (1000.0, 0.0), (1000.0, 1000.0), (0.0, 1000.0))
    nodes = [node.point for node in solid.prism(outline, (), 0.0, 600.0).grid(250.0)]
    square = solid.area_nodes(nodes, (500.0, 500.0, 600.0), (500.0, 500.0), "rectangle", 1e-6)
    assert len(square) == 9 and all(abs(nodes[k][2] - 600.0) < 1e-9 for k in square)
    circle = solid.area_nodes(nodes, (500.0, 500.0, 600.0), (300.0, 300.0), "circle", 1e-6)
    assert set(circle) == {k for k in square if math.dist(nodes[k][:2], (500.0, 500.0)) <= 150.0 + 1e-6}
    forces = solid.area_load(square, (0.0, 0.0, -900e3))
    assert sum(force[2] for force in forces.values()) == pytest.approx(-900e3)
    assert solid.area_restraints(square, (False, False, True)) == dict.fromkeys(square, (False, False, True))


# --- LP 3D: el cabezal de 4 pilotes ---


def _pyramid_restraints() -> dict[int, tuple[bool, ...]]:
    return {int(k): tuple(v) for k, v in PYRAMID["restraints"].items()}


def test_the_pyramid_on_the_minimal_ground_structure() -> None:
    """V = P·(4a² + h²)/(h·σ) sobre la ground structure de los cinco nudos, a 10⁻⁶, igual a la enumeración."""
    nodes = tuple(tuple(n) for n in PYRAMID["nodes"])
    bars = tuple(tuple(b) for b in PYRAMID["bars"])
    gs = GroundStructure(3, nodes, bars, tuple(math.dist(nodes[a], nodes[b]) for a, b in bars))
    restraints = _pyramid_restraints()
    loads = [nodal_forces(5, 3, {0: (0.0, 0.0, -PYRAMID["P"])})]
    result = optimize_layout(gs, restraints, loads, LayoutOptions(PYRAMID["sigma"], PYRAMID["sigma"]))
    assert result.status == "optimal"
    assert result.volume == pytest.approx(PYRAMID["volume"], rel=REL)
    assert result.volume == pytest.approx(PYRAMID["enumerated"], rel=REL)
    assert _residual(result, gs, restraints, loads) < 1e-6 * PYRAMID["P"]
    assert all(abs(reaction[0]) < 1e-6 * PYRAMID["P"] and abs(reaction[1]) < 1e-6 * PYRAMID["P"]
               for reaction in result.reactions[0].values())  # las restricciones de estabilidad no trabajan


def _dense() -> tuple[GroundStructure, dict[int, tuple[bool, ...]], list[tuple[float, ...]], solid.PrismDomain]:
    a, h = PYRAMID["a"], PYRAMID["h"]
    outline = ((-a, -a), (a, -a), (a, a), (-a, a))
    domain = solid.prism(outline, (), 0.0, h)
    top, piles = (0.0, 0.0, h), [(-a, -a, 0.0), (a, -a, 0.0), (a, a, 0.0), (-a, a, 0.0)]
    gs = ground_structure(domain, 300.0, (top, *piles))
    load_node, *pile_nodes = gs.extra_nodes
    restraints: dict[int, tuple[bool, ...]] = {pile_nodes[0]: (True, True, True), pile_nodes[1]: (False, True, True),
                                               pile_nodes[2]: (False, False, True), pile_nodes[3]: (False, False, True)}
    loads = [nodal_forces(len(gs.nodes), 3, {load_node: (0.0, 0.0, -PYRAMID["P"])})]
    return gs, restraints, loads, domain


def test_the_dense_mesh_is_not_heavier_than_the_pyramid() -> None:
    """En la malla densa del prisma, V_malla ≤ V_pirámide (el LP puede encontrar abanicos más livianos); con member adding
    desde barras cortas llega al mismo óptimo que el LP completo."""
    gs, restraints, loads, _ = _dense()
    sigma = PYRAMID["sigma"]
    full = optimize_layout(gs, restraints, loads, LayoutOptions(sigma, sigma))
    adding = optimize_layout(gs, restraints, loads, LayoutOptions(sigma, sigma, initial_length=math.sqrt(3) * 300.0))
    assert full.status == adding.status == "optimal"
    assert full.volume <= PYRAMID["volume"] * (1 + REL)
    assert adding.volume == pytest.approx(full.volume, rel=REL)
    assert _residual(full, gs, restraints, loads) < 1e-6 * PYRAMID["P"]


def test_the_3d_ground_structure_keeps_the_bars_inside_the_prism() -> None:
    _, _, _, domain = _dense()
    gs = ground_structure(domain, 300.0)
    assert gs.dim == 3
    assert all(domain.contains_segment(gs.nodes[a], gs.nodes[b], 1e-6) for a, b in gs.bars)


def test_the_milp_is_2d_only() -> None:
    gs, restraints, loads, _ = _dense()
    with pytest.raises(ValueError, match="2D"):
        milp.optimize_layout_milp(gs, restraints, loads, LayoutOptions(1.0, 1.0), milp.MilpOptions())


# --- Simplificación 3D ---


def test_merge_collinear_in_3d() -> None:
    """Un nudo libre en la mitad de una barra recta en el espacio se funde (colinealidad con el producto cruz 3D)."""
    nodes = ((0.0, 0.0, 0.0), (100.0, 100.0, 100.0), (200.0, 200.0, 200.0), (200.0, 0.0, 0.0))
    bars = ((0, 1), (1, 2), (0, 3))
    truss = Truss(nodes, bars, (0, 1, 2, 3), ((True, True, True), (False, False, False), (True, True, True),
                                               (True, True, True)), (tuple(0.0 for _ in range(12)),),
                  ((False, False, False), (True, True, True), (False, False, False), (False, False, False)))
    merged = merge_collinear(truss, 1e-9)
    assert len(merged.nodes) == 3 and len(merged.bars) == 2


def test_crossing_pairs_in_3d() -> None:
    """En 3D dos barras «se cruzan» si su distancia mínima fuera de los extremos es ≤ la tolerancia (D-198); dos barras
    alabeadas a 50 mm no."""
    nodes = ((0.0, 0.0, 0.0), (100.0, 100.0, 0.0), (0.0, 100.0, 0.0), (100.0, 0.0, 0.0), (0.0, 100.0, 50.0),
             (100.0, 0.0, 50.0))
    bars = ((0, 1), (2, 3), (4, 5))
    assert crossing_pairs(nodes, bars, [0, 1, 2], 1e-9) == [(0, 1)]


# --- Optimización geométrica 3D ---


def test_the_polyhedral_zone_is_inscribed_and_reduces_to_the_octagon() -> None:
    zone = ORACLE["zone"]
    assert zone["side"] == pytest.approx(geometry.ZONE_SIDE, rel=1e-12)
    assert zone["diagonal"] == pytest.approx(geometry.ZONE_DIAGONAL, rel=1e-12)
    assert all(r == pytest.approx(1.0, rel=1e-12) for r in zone["radii"])


STEP = 1e-6


def _fd_gradient(f: Callable[[Sequence[float]], float], z: Sequence[float]) -> list[float]:
    out = []
    for i in range(len(z)):
        up, down = list(z), list(z)
        up[i] += STEP
        down[i] -= STEP
        out.append((f(up) - f(down)) / (2 * STEP))
    return out


def test_bar_derivatives_in_3d() -> None:
    """∇(l·a) y el jacobiano de B·q de una barra en 3D, genéricos en dim, contra diferencias finitas."""
    start, end, area, force = (0.3, -0.2, 1.1), (3.1, 4.4, -0.7), 1.7, -2.3
    z = [*start, *end, area, force]

    def volume(v: Sequence[float]) -> float:
        return math.dist(v[0:3], v[3:6]) * v[6]

    gradient = geometry.volume_gradient(start, end, area)
    assert list(gradient) == pytest.approx(_fd_gradient(volume, z), abs=1e-7)
    rows = geometry.equilibrium_jacobian(start, end, force)
    for axis in range(3):
        def component(v: Sequence[float], axis: int = axis) -> float:
            return v[7] * (v[3 + axis] - v[axis]) / math.dist(v[0:3], v[3:6])

        assert list(rows[3 + axis]) == pytest.approx(_fd_gradient(component, z), abs=1e-7)
        assert list(rows[axis]) == pytest.approx([-g for g in _fd_gradient(component, z)], abs=1e-7)


def test_assembled_derivatives_in_3d() -> None:
    gs, restraints, loads, _ = _dense()
    truss = Truss.from_ground(gs, restraints, loads, movable={})
    small = truss.subset(list(range(min(12, len(truss.bars)))))
    assembly = geometry._Assembly(small, LayoutOptions(1.0, 1.0))
    count = assembly.coordinates + 2 * len(small.bars) + len(small.bars)
    z = [0.3 + 0.17 * math.sin(1.3 * i) for i in range(count)]
    z[: assembly.coordinates] = [assembly.start[i] + 0.05 * math.cos(i) for i in range(assembly.coordinates)]
    assert list(assembly.gradient(z)) == pytest.approx(_fd_gradient(assembly.objective, z), abs=1e-5)
    jacobian = assembly.equilibrium_jacobian(z).toarray().tolist()
    for r in range(len(assembly.equilibrium(z))):
        def row(v: Sequence[float], r: int = r) -> float:
            return float(assembly.equilibrium(v)[r])

        assert jacobian[r] == pytest.approx(_fd_gradient(row, z), abs=1e-5)


def test_geometry_optimization_in_3d() -> None:
    """La GO 3D sobre el cabezal en la malla gruesa: no sube el volumen del LP de partida, queda en equilibrio y con los
    nudos y barras dentro del prisma."""
    gs, restraints, loads, domain = _dense()
    options = LayoutOptions(PYRAMID["sigma"], PYRAMID["sigma"], initial_length=math.sqrt(3) * 300.0)
    result = optimize_geometry(gs, restraints, loads, options, GeometryOptions(spacing=300.0), domain)
    assert result.status == "optimal"
    assert result.layout.volume <= result.start.volume * (1 + REL)
    assert _residual(result.layout, result.ground, result.restraints, result.loads) < 1e-6 * PYRAMID["P"]
    for node in result.ground.nodes:
        assert domain.contains_point(node, 1e-6)
    for a, b in result.ground.bars:
        assert domain.contains_segment(result.ground.nodes[a], result.ground.nodes[b], 1e-6)


def test_the_geometry_optimization_scales_the_vertical_steel_zones(monkeypatch: pytest.MonkeyPatch) -> None:
    """D-210: la GO divide las coordenadas por la escala de longitudes; las zonas de acero vertical (D-201), en mm, van con
    la misma escala. Sin eso, toda la armadura escalada caía dentro de cualquier zona y ninguna vertical quedaba prohibida."""
    gs, restraints, loads, domain = _dense()
    half = 100.0
    real, ratios = layout_module.steel_forbidden, []

    def recorded(ground: GroundStructure, cosines: object, options: LayoutOptions) -> object:
        assert options.vertical_steel_zones is not None
        ratios.append(options.vertical_steel_zones[0][2] / max(abs(node[0]) for node in ground.nodes))
        return real(ground, cosines, options)

    monkeypatch.setattr(layout_module, "steel_forbidden", recorded)
    options = LayoutOptions(PYRAMID["sigma"], PYRAMID["sigma"], initial_length=math.sqrt(3) * 300.0,
                            vertical_steel_zones=((0.0, 0.0, half, half),), vertical_angle=math.radians(15.0))
    optimize_geometry(gs, restraints, loads, options, GeometryOptions(spacing=300.0), domain)
    assert ratios == pytest.approx([half / PYRAMID["a"]] * len(ratios))


# --- Armado construible (D-210) ---


def _frame(*nodes: tuple[float, float, float]) -> tuple[GroundStructure, list[tuple[float, ...]]]:
    """Las barras entre todos los nudos dados y sus cosenos."""
    bars = tuple((a, b) for a in range(len(nodes)) for b in range(a + 1, len(nodes)))
    lengths = tuple(math.dist(nodes[a], nodes[b]) for a, b in bars)
    cosines = [tuple((nodes[b][i] - nodes[a][i]) / length for i in range(3)) for (a, b), length in zip(bars, lengths, strict=True)]
    return GroundStructure(3, nodes, bars, lengths), cosines


def _steel(nodes: Sequence[tuple[float, float, float]], **changes: object) -> dict[tuple[int, int], bool]:
    """Barra → si puede llevar acero, con las zonas y los niveles dados."""
    gs, cosines = _frame(*nodes)
    options = LayoutOptions(1.0, 1.0, vertical_steel_zones=((0.0, 0.0, 100.0, 100.0),), vertical_angle=math.radians(5.0),
                            preferred_axes=((1.0, 0.0, 0.0), (0.0, 1.0, 0.0)), **changes)  # type: ignore[arg-type]
    forbidden = layout_module.steel_forbidden(gs, cosines, options)
    return {bar: not bool(value) for bar, value in zip(gs.bars, forbidden, strict=True)}


def test_vertical_steel_only_above_the_floor_of_its_zone() -> None:
    """D-210: bajo la columna, el pasador es tirante solo por encima de z_min; lo de abajo es longitud de desarrollo."""
    nodes = ((0.0, 0.0, 200.0), (0.0, 0.0, 530.0), (0.0, 0.0, 1000.0))
    assert _steel(nodes) == {(0, 1): True, (0, 2): True, (1, 2): True}
    assert _steel(nodes, vertical_steel_floors=(530.0,)) == {(0, 1): False, (0, 2): False, (1, 2): True}


def test_horizontal_steel_only_at_the_declared_levels() -> None:
    """D-210: el acero horizontal, solo en los niveles del armado construible; en la capa intermedia, solo en x e y."""
    levels = ((200.0, False), (530.0, True))
    for z, diagonal, straight in ((200.0, True, True), (530.0, False, True), (700.0, False, False)):
        nodes = ((0.0, 0.0, z), (300.0, 0.0, z), (300.0, 300.0, z))
        assert _steel(nodes, horizontal_steel_levels=levels) == {(0, 1): straight, (0, 2): diagonal, (1, 2): straight}
    tilted = ((0.0, 0.0, 200.0), (900.0, 0.0, 230.0))  # casi horizontal, pero sale de su capa
    assert _steel(tilted) == {(0, 1): True}
    assert _steel(tilted, horizontal_steel_levels=levels) == {(0, 1): False}


def _recorded_lps(monkeypatch: pytest.MonkeyPatch) -> list[tuple[Any, ...]]:
    """Los argumentos posicionales de cada LP que recibe el solver: costos, matriz, cotas de las filas y de las columnas."""
    real, seen = solver.solve_lp, []

    def recorded(*args: Any, **kwargs: Any) -> solver.LpSolution:
        seen.append(args)
        return real(*args, **kwargs)

    monkeypatch.setattr(solver, "solve_lp", recorded)
    return seen


def _zoned(**changes: Any) -> LayoutOptions:
    """Acero vertical solo bajo la carga y horizontal solo en la cara inferior."""
    return LayoutOptions(PYRAMID["sigma"], PYRAMID["sigma"], vertical_steel_zones=((0.0, 0.0, 100.0, 100.0),),
                         vertical_angle=math.radians(5.0), horizontal_steel_levels=((0.0, False),), **changes)


@pytest.mark.parametrize("initial", [None, 1200.0])
def test_bars_without_steel_have_no_steel_column_in_the_lp(monkeypatch: pytest.MonkeyPatch, initial: float | None) -> None:
    """D-212: el área de acero de una barra que no puede llevarlo no entra al LP (con la columna fija en cero, HiGHS terminaba
    en Unknown); en el resultado sigue con acero cero."""
    gs, restraints, loads, _ = _dense()
    seen = _recorded_lps(monkeypatch)
    result = optimize_layout(gs, restraints, loads, _zoned(initial_length=initial))
    assert result.status == "optimal" and seen
    for cost, matrix, _, (lower, upper) in seen:
        assert not [i for i, bounds in enumerate(zip(lower, upper, strict=True)) if bounds == (0.0, 0.0)]
        assert len(cost) == len(lower) == len(upper) == matrix.shape[1] == max(matrix.cols) + 1
    problem = layout_module._problem(gs, restraints)
    forbidden = layout_module.steel_forbidden(gs, problem.cosines, _zoned())
    assert forbidden.any() and result.steel_areas is not None
    assert all(area == 0.0 for area, none in zip(result.steel_areas, forbidden, strict=True) if none)
    assert _residual(result, gs, restraints, loads) < 1e-6 * PYRAMID["P"]


def test_the_lp_without_the_steel_columns_has_the_same_optimum() -> None:
    """D-212: el mismo óptimo que el LP con esas columnas fijas en cero (el modelo de D-201, armado aquí)."""
    gs, restraints, loads, _ = _dense()
    options = _zoned()
    problem, forces, scaled = layout_module._scaled(gs, restraints, loads, options)
    s = len(gs.bars)
    every = np.arange(s)
    matrix = layout_module._lp_matrix(problem, every, 1, options)
    equilibrium = scaled[:, problem.free_dofs].ravel().tolist()
    cost = [*problem.costs.tolist(), *problem.costs.tolist(), *([0.0] * s)]
    steel = [0.0 if none else math.inf for none in problem.no_steel]
    rows = ([*equilibrium, *([-math.inf] * (2 * s))], [*equilibrium, *([0.0] * (2 * s))])
    cols = ([*([0.0] * (2 * s)), *([-math.inf] * s)], [*steel, *([math.inf] * (2 * s))])
    fixed = solver.solve_lp(cost, matrix, rows, cols)
    assert fixed.status == "optimal" and forces.shape[0] == 1
    result = optimize_layout(gs, restraints, loads, options)
    assert result.objective == pytest.approx(fixed.objective * problem.force_scale * problem.length_scale, rel=REL)


def test_without_steel_zones_the_lp_keeps_every_column(monkeypatch: pytest.MonkeyPatch) -> None:
    gs, restraints, loads, _ = _dense()
    seen = _recorded_lps(monkeypatch)
    optimize_layout(gs, restraints, loads, LayoutOptions(PYRAMID["sigma"], PYRAMID["sigma"]))
    assert [matrix.shape[1] for _, matrix, *_ in seen] == [3 * len(gs.bars)]


def test_the_geometry_optimization_scales_the_steel_levels_and_floors() -> None:
    options = LayoutOptions(1.0, 1.0, vertical_steel_zones=((30.0, 60.0, 90.0, 120.0),), vertical_steel_floors=(300.0,),
                            horizontal_steel_levels=((600.0, True),))
    scaled = geometry._scaled_options(options, 30.0)
    assert scaled.vertical_steel_zones == ((1.0, 2.0, 3.0, 4.0),)
    assert scaled.vertical_steel_floors == (10.0,)
    assert scaled.horizontal_steel_levels == ((20.0, True),)
