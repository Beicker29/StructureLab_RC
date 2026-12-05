"""Varias combinaciones de carga del modelo de bielas y tirantes (fase F3, D-187): el LP conjunto con K combinaciones en
las dos formulaciones (two_areas, la de diseño, y single_area, solo para validar contra lo publicado), la entrada con
cargas base y matriz Ψ, la combinación que manda por barra, la RREF y MOST como comparación.

Validación: el oráculo propio (tests/oracles/mechanics/stm_combinations.json: RREF exacta y LP por enumeración de
vértices), FG-1 de Fairclough y Gilbert (2020, Tabla 1, sin límite de complejidad) y el voladizo de Chan con dos casos
de carga de He y Gilbert (2015, Fig. 12a), con single_area; y las propiedades de two_areas en la viga X22-1 de Xia,
Langelaar y Hendriks (2022). Toda comparación de volúmenes entre resultados lleva tolerancia relativa de 10⁻⁶ (decisión
del usuario, D-187).
"""

import json
import math
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

import pytest

from structurelab_rc.mechanics.stm.combinations import load_basis, most_superposition
from structurelab_rc.mechanics.stm.domain import effective_domain
from structurelab_rc.mechanics.stm.ground import GroundStructure, equilibrium_matrix, ground_structure
from structurelab_rc.mechanics.stm.layout import LayoutOptions, LayoutResult, optimize_layout
from structurelab_rc.mechanics.stm.loads import combine, nodal_forces

ORACLE = json.loads((Path(__file__).parent / "oracles" / "mechanics" / "stm_combinations.json").read_text(encoding="utf-8"))
BACKENDS = ("highspy", "scipy")
FORMULATIONS = ("two_areas", "single_area")
REL = 1e-6  # tolerancia relativa de las comparaciones de volumen (D-187)

Restraints = Mapping[int, tuple[bool, ...]]


def _at_least(a: float, b: float) -> bool:
    return a >= b * (1 - REL)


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


def _oracle_problem(case: dict[str, Any]) -> tuple[GroundStructure, dict[int, tuple[bool, ...]], list[tuple[float, ...]]]:
    nodes = tuple(tuple(node) for node in case["nodes"])
    bars = tuple(tuple(bar) for bar in case["bars"])
    gs = GroundStructure(2, nodes, bars, tuple(math.dist(nodes[a], nodes[b]) for a, b in bars))
    restraints = {int(node): tuple(axes) for node, axes in case["supports"].items()}
    loads = [nodal_forces(len(nodes), 2, {int(node): tuple(force) for node, force in load.items()}) for load in case["loads"]]
    return gs, restraints, loads


@pytest.mark.parametrize("backend", BACKENDS)
@pytest.mark.parametrize("formulation", FORMULATIONS)
@pytest.mark.parametrize("case", ORACLE["layout"], ids=[case["id"] for case in ORACLE["layout"]])
def test_layout_matches_the_oracle(case: dict[str, Any], formulation: str, backend: str) -> None:
    gs, restraints, loads = _oracle_problem(case)
    result = optimize_layout(gs, restraints, loads, LayoutOptions(case["sigma_t"], case["sigma_c"], backend=backend,
                                                                   formulation=formulation))
    expected = case[formulation]
    assert result.status == "optimal"
    assert result.formulation == formulation
    assert result.volume == pytest.approx(expected["volume"], rel=REL)
    assert max(_residuals(result, gs, restraints, loads)) < 1e-9
    if expected["unique"]:
        scale = max(abs(q) for row in expected["forces"] for q in row)
        for got, want in zip(result.forces, expected["forces"], strict=True):
            assert got == pytest.approx(want, abs=1e-6 * scale)


def test_single_area_reports_one_area_per_bar() -> None:
    """single_area: el área única en `areas` y en Member.area, sin duplicarla; steel_areas, concrete_areas y
    steel_volume en None (D-187). two_areas, al revés."""
    case = next(case for case in ORACLE["layout"] if case["id"] == "mensula-cambio-de-signo")
    gs, restraints, loads = _oracle_problem(case)
    single = optimize_layout(gs, restraints, loads, LayoutOptions(2.0, 1.0, formulation="single_area"))
    assert single.steel_areas is None and single.concrete_areas is None and single.steel_volume is None
    assert single.areas is not None
    assert single.volume == pytest.approx(sum(length * a for length, a in zip(gs.lengths, single.areas, strict=True)), rel=REL)
    assert all(member.area is not None and member.steel_area is None and member.concrete_area is None for member in single.members)
    double = optimize_layout(gs, restraints, loads, LayoutOptions(2.0, 1.0))
    assert double.areas is None and double.steel_areas is not None and double.concrete_areas is not None
    assert all(member.area is None for member in double.members)


def test_single_area_rejects_a_steel_weight() -> None:
    case = ORACLE["layout"][0]
    gs, restraints, loads = _oracle_problem(case)
    with pytest.raises(ValueError, match="w_steel"):
        optimize_layout(gs, restraints, loads, LayoutOptions(1.0, 1.0, w_steel=2.0, formulation="single_area"))


@pytest.mark.parametrize("case", ORACLE["rref"], ids=[case["id"] for case in ORACLE["rref"]])
def test_load_basis_matches_the_exact_rref(case: dict[str, Any]) -> None:
    """X22, ec. 7–12: las filas no nulas de la RREF de Ψ son la base (B = Ψr·L) y C = Ψ′·B."""
    found = load_basis(case["psi"])
    assert len(found.base) == len(case["base"]) and len(found.relation) == len(case["relation"])
    for got, want in [*zip(found.base, case["base"], strict=True), *zip(found.relation, case["relation"], strict=True)]:
        assert list(got) == pytest.approx(want)
    assert list(found.pivots) == case["pivots"]
    psi = case["psi"]
    for i, row in enumerate(psi):  # Ψ′·Ψr = Ψ
        rebuilt = [sum(found.relation[i][j] * found.base[j][c] for j in range(len(found.base))) for c in range(len(row))]
        assert rebuilt == pytest.approx(row)


def test_combine_builds_each_combination_from_the_base_loads() -> None:
    base = [(1.0, 0.0, 2.0), (0.0, 3.0, -1.0)]
    combined = combine(base, [[1.0, 0.0], [1.2, 1.6], [0.0, -1.0]])
    expected = [(1.0, 0.0, 2.0), (1.2, 4.8, 0.8), (0.0, -3.0, 1.0)]
    assert len(combined) == len(expected)
    for got, want in zip(combined, expected, strict=True):
        assert got == pytest.approx(want)
    with pytest.raises(ValueError):
        combine(base, [[1.0]])  # una columna de Ψ por carga base
    with pytest.raises(ValueError):
        combine([(1.0, 0.0), (1.0, 0.0, 0.0)], [[1.0, 1.0]])  # cargas de distinto largo


def _fg1(theta: float) -> tuple[GroundStructure, dict[int, tuple[bool, ...]], list[tuple[float, ...]]]:
    """FG-1 de Fairclough y Gilbert (2020): nudos de apoyo cada 0.02d en x = 0 entre −1.5d y 1.5d (151) y el nudo cargado
    en (d, 0), con d = 1; las barras útiles van del nudo cargado a cada apoyo. Dos casos de carga Q = 1, P1 a θ y P2 a
    θ − π/2 (convención que reproduce la Tabla 1, D-187)."""
    nodes = tuple((0.0, round(-1.5 + 0.02 * i, 10)) for i in range(151)) + ((1.0, 0.0),)
    bars = tuple((i, 151) for i in range(151))
    gs = GroundStructure(2, nodes, bars, tuple(math.dist(nodes[a], nodes[b]) for a, b in bars))
    restraints: dict[int, tuple[bool, ...]] = {i: (True, True) for i in range(151)}
    loads = [nodal_forces(152, 2, {151: (math.cos(angle), math.sin(angle))}) for angle in (theta, theta - math.pi / 2)]
    return gs, restraints, loads


@pytest.mark.parametrize(("theta", "volume"), [(math.pi / 4, 2.121), (3 * math.pi / 8, 2.072), (math.pi / 2, 2.000)])
def test_fg1_single_area_volume(theta: float, volume: float) -> None:
    """FG-1, Tabla 1 de FG20, sin límite de complejidad: 2.121 / 2.072 / 2 d·Q/σ. Con two_areas el volumen no es menor, y
    es mayor cuando alguna barra cambia de signo (paga acero y concreto, D-187)."""
    gs, restraints, loads = _fg1(theta)
    single = optimize_layout(gs, restraints, loads, LayoutOptions(1.0, 1.0, formulation="single_area"))
    assert round(single.volume, 3) == pytest.approx(volume)
    assert max(_residuals(single, gs, restraints, loads)) < 1e-6
    double = optimize_layout(gs, restraints, loads, LayoutOptions(1.0, 1.0))
    assert _at_least(double.volume, single.volume)
    if double.mixed:
        assert double.volume > single.volume * (1 + REL)


def test_chan_cantilever_two_load_cases() -> None:
    """Voladizo de Chan con dos casos de carga (He y Gilbert 2015, Fig. 12a): dominio de 1.5L × L con el borde izquierdo
    empotrado, P hacia arriba en la esquina superior derecha y Q = P hacia abajo en la inferior derecha, por separado;
    malla de 30 × 20 divisiones: 5.2450·P·L/σ (exacto 5.229086). single_area con member adding; L = 20."""
    domain = effective_domain(((0.0, 0.0), (30.0, 0.0), (30.0, 20.0), (0.0, 20.0)))
    gs = ground_structure(domain, 1.0)
    restraints: dict[int, tuple[bool, ...]] = {k: (True, True) for k, node in enumerate(gs.nodes) if abs(node[0]) < 1e-9}
    top = next(k for k, node in enumerate(gs.nodes) if math.dist(node, (30.0, 20.0)) < 1e-9)
    bottom = next(k for k, node in enumerate(gs.nodes) if math.dist(node, (30.0, 0.0)) < 1e-9)
    loads = [nodal_forces(len(gs.nodes), 2, {top: (0.0, 1.0)}), nodal_forces(len(gs.nodes), 2, {bottom: (0.0, -1.0)})]
    result = optimize_layout(gs, restraints, loads, LayoutOptions(1.0, 1.0, formulation="single_area", initial_length=math.sqrt(2)))
    assert round(result.volume / 20.0, 4) == pytest.approx(5.2450)
    assert max(_residuals(result, gs, restraints, loads)) < 1e-6
    assert result.warnings == ()


def _x22_beam() -> tuple[GroundStructure, dict[int, tuple[bool, ...]], list[tuple[float, ...]]]:
    """Viga X22-1 (Xia et al. 2022, sección 3), en N y mm: 1600 × 1200, apoyo articulado en (100, 0) y rodillo en
    (1500, 0), como puntos extra; malla de 200 mm (las propiedades valen con cualquier malla). Cargas base en la cara
    superior, en x = 400 y 1200: L1, 150 kN hacia abajo en cada punto; L2, 50 kN hacia la izquierda en cada punto; L3, el
    momento de 250 kN·m como par vertical de 312.5 kN (hacia abajo en 400 y hacia arriba en 1200), según la Fig. 18 de
    X22, solo para las propiedades (D-187)."""
    domain = effective_domain(((0.0, 0.0), (1600.0, 0.0), (1600.0, 1200.0), (0.0, 1200.0)))
    gs = ground_structure(domain, 200.0, extra_points=((100.0, 0.0), (1500.0, 0.0)))

    def node(x: float, y: float) -> int:
        return next(k for k, point in enumerate(gs.nodes) if math.dist(point, (x, y)) < 1e-6)

    restraints: dict[int, tuple[bool, ...]] = {node(100.0, 0.0): (True, True), node(1500.0, 0.0): (False, True)}
    left, right = node(400.0, 1200.0), node(1200.0, 1200.0)
    count = len(gs.nodes)
    couple = 250e6 / 800.0
    base = [nodal_forces(count, 2, {left: (0.0, -150e3), right: (0.0, -150e3)}),
            nodal_forces(count, 2, {left: (-50e3, 0.0), right: (-50e3, 0.0)}),
            nodal_forces(count, 2, {left: (0.0, -couple), right: (0.0, couple)})]
    return gs, restraints, base


X22_PSI = [[1.0, 1.0, 0.0], [1.0, 0.0, 1.0], [0.0, 1.0, 1.0], [1.0, 1.0, 1.0]]
SIGMA = (2.0, 1.0)


@pytest.fixture(scope="module")
def x22() -> dict[str, Any]:
    gs, restraints, base = _x22_beam()
    loads = combine(base, X22_PSI)
    diagonal = math.hypot(200.0, 200.0)
    options = LayoutOptions(*SIGMA, initial_length=diagonal)
    return {"gs": gs, "restraints": restraints, "base": base, "loads": loads, "diagonal": diagonal,
            "joint": optimize_layout(gs, restraints, loads, options),
            "single": optimize_layout(gs, restraints, loads, LayoutOptions(*SIGMA, initial_length=diagonal, formulation="single_area")),
            "separate": [optimize_layout(gs, restraints, [load], options) for load in loads]}


def test_x22_joint_lp_is_in_equilibrium_in_every_combination(x22: dict[str, Any]) -> None:
    joint = x22["joint"]
    assert joint.status == "optimal" and len(joint.forces) == 4
    scale = max(math.hypot(*load[:2]) for load in x22["loads"]) + max(map(abs, x22["loads"][0]))
    assert max(_residuals(joint, x22["gs"], x22["restraints"], x22["loads"])) < 1e-6 * scale


def test_x22_joint_volume_bounds(x22: dict[str, Any]) -> None:
    """máx_k V_k ≤ V_conjunto ≤ Σ_k V_k (cada diseño por separado es factible sumado), V_conjunto ≤ V_MOST (superposición
    de las bases) y V_two ≥ V_single, con tolerancia relativa de 10⁻⁶."""
    joint, single, separate = x22["joint"], x22["single"], x22["separate"]
    volumes = [result.volume for result in separate]
    assert _at_least(joint.volume, max(volumes))
    assert _at_least(sum(volumes), joint.volume)
    most = most_superposition(x22["gs"], x22["restraints"], x22["base"], X22_PSI, LayoutOptions(*SIGMA, initial_length=x22["diagonal"]))
    assert len(most.base_results) == 3
    assert _at_least(most.volume, joint.volume)
    assert _at_least(joint.volume, single.volume)


def test_x22_member_adding_gives_the_full_lp_volume(x22: dict[str, Any]) -> None:
    full = optimize_layout(x22["gs"], x22["restraints"], x22["loads"], LayoutOptions(*SIGMA))
    assert full.volume == pytest.approx(x22["joint"].volume, rel=REL)


def test_governing_combinations_per_bar(x22: dict[str, Any]) -> None:
    """Por barra, la combinación de la mayor tracción y la de la mayor compresión; las mixed tienen las dos y están en
    LayoutResult.mixed; las demás, solo una."""
    joint = x22["joint"]
    assert joint.mixed == tuple(member.bar for member in joint.members if member.kind == "mixed")
    for member in joint.members:
        forces = member.forces
        if member.tension_combination is not None:
            assert forces[member.tension_combination] == pytest.approx(max(forces)) and max(forces) > 0
        if member.compression_combination is not None:
            assert forces[member.compression_combination] == pytest.approx(min(forces)) and min(forces) < 0
        tension, compression = member.tension_combination is not None, member.compression_combination is not None
        assert member.kind == {(True, True): "mixed", (True, False): "tie", (False, True): "strut"}[(tension, compression)]


@pytest.mark.parametrize("formulation", FORMULATIONS)
def test_proportional_combinations_give_the_largest_volume(formulation: str) -> None:
    """Con C2 = 1.5·C1, el volumen es el de la mayor (en las dos formulaciones: ninguna barra cambia de signo)."""
    gs, restraints, base = _x22_beam()
    options = LayoutOptions(*SIGMA, initial_length=math.hypot(200.0, 200.0), formulation=formulation)
    single = optimize_layout(gs, restraints, combine(base[:1], [[1.5]]), options)
    both = optimize_layout(gs, restraints, combine(base[:1], [[1.0], [1.5]]), options)
    assert both.volume == pytest.approx(single.volume, rel=REL)


def test_one_combination_is_the_f2_result() -> None:
    gs, restraints, base = _x22_beam()
    options = LayoutOptions(*SIGMA, initial_length=math.hypot(200.0, 200.0))
    direct = optimize_layout(gs, restraints, base[:1], options)
    combined = optimize_layout(gs, restraints, combine(base[:1], [[1.0]]), options)
    assert combined.volume == pytest.approx(direct.volume, rel=REL)
    assert combined.mixed == ()


def test_the_volume_does_not_depend_on_the_units() -> None:
    """Escalado interno del LP (D-187): la viga X22-1 con C1–C4 en N, mm y MPa y en kN, m y kN/m² da el mismo volumen,
    convertido (mm³ = 10⁹·m³). Las fuerzas no se comparan: X22-1 tiene óptimos múltiples (D-186)."""
    gs, restraints, base = _x22_beam()
    loads = combine(base, X22_PSI)
    millimetres = optimize_layout(gs, restraints, loads, LayoutOptions(*SIGMA, initial_length=math.hypot(200.0, 200.0)))
    metres_gs = GroundStructure(2, tuple(tuple(c / 1e3 for c in node) for node in gs.nodes), gs.bars,
                                tuple(length / 1e3 for length in gs.lengths))
    metres = optimize_layout(metres_gs, restraints, [tuple(v / 1e3 for v in load) for load in loads],
                             LayoutOptions(SIGMA[0] * 1e3, SIGMA[1] * 1e3, initial_length=math.hypot(0.2, 0.2)))
    assert metres.volume * 1e9 == pytest.approx(millimetres.volume, rel=REL)
