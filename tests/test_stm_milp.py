"""Layout sin cruces de bielas con MILP (fase F4c, D-190): binarias sobre el área de concreto y x_c,i + x_c,j ≤ 1 para
los pares que se cruzan (ACI 318-25 23.2.5 y 23.2.6; NSR-10 C-A.2.4: solo las bielas no pueden cruzarse fuera de un
nudo), generadas cuando aparecen; el modo de Fairclough y Gilbert (2020), que prohíbe todos los cruces, solo para validar.

Validación: el oráculo propio (tests/oracles/mechanics/stm_crossings.json, enumeración de vértices), FG-2 «sin cruces y
sin límite de nudos» de FG20 (+3.0 % sobre V_T = 39.43·Q·d) y propiedades. Comparaciones de volumen con tolerancia
relativa de 10⁻⁶ (D-187).
"""

import json
import math
import os
from collections.abc import Sequence
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from structurelab_rc.mechanics.stm import milp, solver
from structurelab_rc.mechanics.stm.domain import effective_domain
from structurelab_rc.mechanics.stm.geometry import GeometryOptions, optimize_geometry
from structurelab_rc.mechanics.stm.ground import GroundStructure, equilibrium_matrix, ground_structure
from structurelab_rc.mechanics.stm.layout import LayoutOptions, LayoutResult
from structurelab_rc.mechanics.stm.loads import combine, nodal_forces
from structurelab_rc.mechanics.stm.milp import MilpOptions, MilpResult, optimize_layout_milp
from structurelab_rc.mechanics.stm.simplify import crossing_pairs

ORACLE = json.loads((Path(__file__).parent / "oracles" / "mechanics" / "stm_crossings.json").read_text(encoding="utf-8"))
REL = 1e-6
BACKENDS = ("highspy", "scipy")
SLOW = pytest.mark.skipif(not os.environ.get("STRUCTURELAB_SLOW"), reason="FG-2 con 4851 barras: con STRUCTURELAB_SLOW=1")

Problem = tuple[GroundStructure, dict[int, tuple[bool, ...]], list[tuple[float, ...]]]


def _node(gs: GroundStructure, point: tuple[float, float]) -> int:
    return next(k for k, node in enumerate(gs.nodes) if math.dist(node, point) < 1e-9)


def _at_least(a: float, b: float) -> bool:
    return a >= b * (1 - REL)


def _residuals(result: LayoutResult, gs: GroundStructure, restraints: dict[int, tuple[bool, ...]],
               loads: Sequence[Sequence[float]]) -> list[float]:
    matrix = equilibrium_matrix(gs, restraints)
    free = [dof for dof in range(matrix.shape[0]) if not restraints.get(dof // gs.dim, (False,) * gs.dim)[dof % gs.dim]]
    out = []
    for q, f in zip(result.forces, loads, strict=True):
        product = [0.0] * matrix.shape[0]
        for row, col, value in zip(matrix.rows, matrix.cols, matrix.values, strict=True):
            product[row] += value * q[col]
        out.append(math.sqrt(sum((product[dof] - f[dof]) ** 2 for dof in free)))
    return out


def _strut_crossings(result: LayoutResult, gs: GroundStructure) -> list[tuple[int, int]]:
    """Los pares de bielas (strut o mixed) del resultado que se cruzan fuera de un nudo."""
    struts = [member.bar for member in result.members if member.kind in {"strut", "mixed"}]
    return crossing_pairs(gs.nodes, gs.bars, struts, 1e-9)


def _oracle_problem(case: dict[str, Any]) -> Problem:
    nodes = tuple(tuple(node) for node in case["nodes"])
    bars = tuple(tuple(bar) for bar in case["bars"])
    gs = GroundStructure(2, nodes, bars, tuple(math.dist(nodes[a], nodes[b]) for a, b in bars))
    restraints = {int(node): tuple(axes) for node, axes in case["supports"].items()}
    return gs, restraints, [nodal_forces(len(nodes), 2, {int(node): tuple(force) for node, force in case["load"].items()})]


# --- Oráculo ---


@pytest.mark.parametrize("backend", BACKENDS)
@pytest.mark.parametrize("mode", ["struts", "all"])
@pytest.mark.parametrize("case", ORACLE["cases"], ids=[case["id"] for case in ORACLE["cases"]])
def test_milp_matches_the_oracle(case: dict[str, Any], mode: str, backend: str) -> None:
    gs, restraints, loads = _oracle_problem(case)
    result = optimize_layout_milp(gs, restraints, loads, LayoutOptions(case["sigma_t"], case["sigma_c"], backend=backend),
                                  MilpOptions(mode=mode, search="exhaustive"))
    expected = case[mode]
    assert result.status == "optimal"
    # las ground structures del oráculo están armadas a mano: si les falta una arista de la triangulación (C–D en
    # «dos-bielas-cruzadas»), su LP no es factible y se usa la M de FG20, con su aviso (D-190)
    assert all("FG20" in warning for warning in result.warnings)
    assert result.lp.volume == pytest.approx(case["lp"]["volume"], rel=REL)
    assert result.layout.volume == pytest.approx(expected["volume"], rel=REL)
    assert max(_residuals(result.layout, gs, restraints, loads)) < 1e-9
    if expected["unique"]:
        scale = max(map(abs, expected["forces"]))
        assert result.layout.forces[0] == pytest.approx(expected["forces"], abs=1e-6 * scale)
    if mode == "struts":
        assert _strut_crossings(result.layout, gs) == []


def test_crossing_pairs_finds_proper_crossings_only() -> None:
    """Cruce propio: los segmentos se cortan fuera de sus extremos y sin nudo común; con solapes, también las barras
    colineales que se superponen (ACI 23.2.6: «se cortan o superponen»)."""
    nodes = ((0.0, 0.0), (2.0, 2.0), (0.0, 2.0), (2.0, 0.0), (1.0, 1.0), (4.0, 0.0))
    bars = ((0, 1), (2, 3), (0, 4), (3, 5), (0, 3), (0, 5))
    assert crossing_pairs(nodes, bars, range(len(bars)), 1e-9) == [(0, 1)]  # la barra 2 termina sobre la 1: no es cruce
    assert crossing_pairs(nodes, bars, range(len(bars)), 1e-9, overlapping=True) == [(0, 1), (0, 2), (3, 5), (4, 5)]


# --- FG-2 (Fairclough y Gilbert 2020, Tabla 2) ---


@pytest.mark.slow
@SLOW
def test_fg2_without_crossings() -> None:
    """FG-2 «sin cruces y sin límite de nudos»: +3.0 % sobre V_T = 39.43·Q·d, es decir 40.61·Q·d (redondeado: se acepta
    ±0.05 %); 5d × 4d con malla de 11 × 9 = 99 nudos y conectividad completa (4851 barras, con solapes), apoyos
    articulados en (0, d) y (0, 3d), carga 2Q hacia abajo en (5d, 2d); modo all, single_area, search = "exhaustive"."""
    domain = effective_domain(((0.0, 0.0), (5.0, 0.0), (5.0, 4.0), (0.0, 4.0)))
    gs = ground_structure(domain, 0.5, overlapping=True)
    assert len(gs.bars) == 4851
    restraints: dict[int, tuple[bool, ...]] = {_node(gs, (0.0, 1.0)): (True, True), _node(gs, (0.0, 3.0)): (True, True)}
    loads = [nodal_forces(len(gs.nodes), 2, {_node(gs, (5.0, 2.0)): (0.0, -2.0)})]
    result = optimize_layout_milp(gs, restraints, loads, LayoutOptions(1.0, 1.0, formulation="single_area"),
                                  MilpOptions(mode="all", search="exhaustive", time_limit=3600.0))
    assert result.status == "optimal"
    assert result.layout.volume == pytest.approx(40.61, rel=5e-4)
    assert crossing_pairs(gs.nodes, gs.bars, [m.bar for m in result.layout.members], 1e-9, overlapping=True) == []


# --- Propiedades (two_areas) ---


def _hgs1() -> Problem:
    domain = effective_domain(((0.0, 0.0), (20.0, 0.0), (20.0, 10.0), (0.0, 10.0)))
    gs = ground_structure(domain, 2.0)
    restraints: dict[int, tuple[bool, ...]] = {k: (True, True) for k, node in enumerate(gs.nodes) if abs(node[0]) < 1e-9}
    return gs, restraints, [nodal_forces(len(gs.nodes), 2, {_node(gs, (20.0, 4.0)): (0.0, -1.0)})]


@pytest.fixture(scope="module")
def hgs1() -> dict[str, Any]:
    gs, restraints, loads = _hgs1()
    options = LayoutOptions(1.0, 1.0, initial_length=math.hypot(2.0, 2.0))
    return {"problem": (gs, restraints, loads),
            "struts": optimize_layout_milp(gs, restraints, loads, options, MilpOptions()),
            "all": optimize_layout_milp(gs, restraints, loads, options, MilpOptions(mode="all"))}


def test_no_strut_crossings_and_equilibrium(hgs1: dict[str, Any]) -> None:
    gs, restraints, loads = hgs1["problem"]
    result: MilpResult = hgs1["struts"]
    assert result.status == "optimal"
    assert _strut_crossings(result.layout, gs) == []
    assert max(_residuals(result.layout, gs, restraints, loads)) < 1e-6


def test_milp_bounds(hgs1: dict[str, Any]) -> None:
    """V_LP ≤ V(solo bielas) ≤ V(todas las barras); el LP de referencia cruza bielas (si no, serían iguales)."""
    gs = hgs1["problem"][0]
    struts, every = hgs1["struts"], hgs1["all"]
    assert _at_least(struts.layout.volume, struts.lp.volume)
    assert _at_least(every.layout.volume, struts.layout.volume)
    assert crossing_pairs(gs.nodes, gs.bars, [m.bar for m in every.layout.members], 1e-9) == []
    assert _strut_crossings(struts.lp, gs) != [] or struts.layout.volume == pytest.approx(struts.lp.volume, rel=REL)


def test_big_m_does_not_cut_the_solution(hgs1: dict[str, Any]) -> None:
    """M_i = Ŵ/l̃_i con Ŵ el objetivo del LP sobre la malla triangulada, cuyas barras siempre están entre las candidatas
    (corrección del usuario, D-190): el MILP con búsqueda reducida es factible y M_i ≥ el área de concreto."""
    result: MilpResult = hgs1["struts"]
    assert not result.fallback_m
    assert set(result.triangulation) <= set(result.candidates)
    for member in result.layout.members:
        assert result.big_m[member.bar] >= (member.concrete_area or 0.0) * (1 - REL)


def _x22(spacing: float = 400.0) -> Problem:
    """La viga X22-1 de F3 (N y mm) con C1–C4."""
    domain = effective_domain(((0.0, 0.0), (1600.0, 0.0), (1600.0, 1200.0), (0.0, 1200.0)))
    gs = ground_structure(domain, spacing, extra_points=((100.0, 0.0), (1500.0, 0.0)))
    restraints: dict[int, tuple[bool, ...]] = {_node(gs, (100.0, 0.0)): (True, True), _node(gs, (1500.0, 0.0)): (False, True)}
    left, right = _node(gs, (400.0, 1200.0)), _node(gs, (1200.0, 1200.0))
    count, couple = len(gs.nodes), 250e6 / 800.0
    base = [nodal_forces(count, 2, {left: (0.0, -150e3), right: (0.0, -150e3)}),
            nodal_forces(count, 2, {left: (-50e3, 0.0), right: (-50e3, 0.0)}),
            nodal_forces(count, 2, {left: (0.0, -couple), right: (0.0, couple)})]
    return gs, restraints, list(combine(base, [[1.0, 1.0, 0.0], [1.0, 0.0, 1.0], [0.0, 1.0, 1.0], [1.0, 1.0, 1.0]]))


def test_x22_four_combinations_without_strut_crossings() -> None:
    """Con cuatro combinaciones el LP sí cruza bielas (las mixed cuentan como bielas); el MILP las quita."""
    gs, restraints, loads = _x22()
    result = optimize_layout_milp(gs, restraints, loads, LayoutOptions(2.0, 1.0), MilpOptions())
    assert result.status == "optimal" and len(result.layout.forces) == 4
    assert _strut_crossings(result.lp, gs) != []
    assert _strut_crossings(result.layout, gs) == []
    assert max(_residuals(result.layout, gs, restraints, loads)) < 1e-6 * 450e3
    assert _at_least(result.layout.volume, result.lp.volume)


def test_a_time_limit_never_leaves_strut_crossings() -> None:
    """Con un tope de tiempo que no alcanza, el posproceso inserta nudos en los cruces de bielas y resuelve el LP una vez
    (decisión del usuario, D-190): el resultado, sobre su propia ground structure, no tiene cruces de bielas sin nudo y
    está en equilibrio."""
    gs, restraints, loads = _x22()
    result = optimize_layout_milp(gs, restraints, loads, LayoutOptions(2.0, 1.0), MilpOptions(time_limit=1e-3))
    assert any("tiempo" in warning or "no dio" in warning for warning in result.warnings)
    assert result.layout.status == "optimal"
    assert _strut_crossings(result.layout, result.ground) == [] or result.remaining > 0
    assert result.remaining == 0
    assert max(_residuals(result.layout, result.ground, result.restraints, result.loads)) < 1e-6 * 450e3
    if result.inserted:
        assert any("Posproceso" in warning for warning in result.warnings)


def test_the_time_limit_is_total_over_the_crossing_loop(monkeypatch: pytest.MonkeyPatch) -> None:
    """time_limit es un tope TOTAL sobre todas las iteraciones del lazo de cruces (D-191): cada MILP recibe solo lo que
    queda del plazo y, al agotarse, se devuelve la mejor solución con el posproceso y aviso. Reloj simulado: cada MILP
    consume 6 s de un tope de 10 s."""
    clock = [0.0]
    limits: list[float] = []
    real = solver.solve_milp

    def consuming(*args: Any, **kwargs: Any) -> Any:
        limits.append(kwargs["time_limit"])
        solution = real(*args, **{**kwargs, "time_limit": math.inf})
        clock[0] += 6.0
        remaining = 10.0 - clock[0]
        return solution if remaining > 0 or solution.status != "optimal" else replace(solution, status="time_limit")

    monkeypatch.setattr(milp, "time", SimpleNamespace(monotonic=lambda: clock[0]))
    monkeypatch.setattr(solver, "solve_milp", consuming)
    gs, restraints, loads = _x22()
    result = optimize_layout_milp(gs, restraints, loads, LayoutOptions(2.0, 1.0), MilpOptions(search="fast", time_limit=10.0))
    assert limits[0] == pytest.approx(10.0)
    assert all(limit <= max(10.0 - 6.0 * i, 1e-3) + 1e-9 for i, limit in enumerate(limits))
    assert len(limits) <= 2
    if result.status == "time_limit":
        assert any("tope de tiempo" in warning for warning in result.warnings)
    assert result.remaining == 0
    assert _strut_crossings(result.layout, result.ground) == []


def test_geometry_optimization_can_start_from_the_milp() -> None:
    gs, restraints, loads = _hgs1()
    domain = effective_domain(((0.0, 0.0), (20.0, 0.0), (20.0, 10.0), (0.0, 10.0)))
    result = optimize_geometry(gs, restraints, loads, LayoutOptions(1.0, 1.0, initial_length=math.hypot(2.0, 2.0)),
                               GeometryOptions(spacing=2.0, start="milp"), domain)
    assert _strut_crossings(result.start, gs) == []
    assert result.layout.objective <= result.start.objective * (1 + REL)


def test_geometry_from_an_unfinished_milp_has_no_strut_crossings() -> None:
    """La GO con start = "milp" y un MILP que no termina (tope de 1 ms): el MILP va sin su posproceso, el layout queda
    sobre la misma ground structure y el posproceso final de la GO cubre los cruces de bielas (D-191)."""
    gs, restraints, loads = _x22()
    domain = effective_domain(((0.0, 0.0), (1600.0, 0.0), (1600.0, 1200.0), (0.0, 1200.0)))
    result = optimize_geometry(gs, restraints, loads, LayoutOptions(2.0, 1.0),
                               GeometryOptions(spacing=400.0, start="milp", milp=MilpOptions(time_limit=1e-3)), domain)
    assert result.status == "optimal"
    struts = [m.bar for m in result.layout.members if m.kind in {"strut", "mixed"}]
    assert crossing_pairs(result.ground.nodes, result.ground.bars, struts, 1e-9) == []
    assert result.crossings_remaining == 0


# --- Fallos, avisos y errores ---


def test_without_a_triangulation_the_fg20_big_m_is_used(monkeypatch: pytest.MonkeyPatch) -> None:
    """Si el LP de la malla triangulada no es factible, M = 20·máx|f|/mín(σ) (FG20, ec. 2b), con aviso."""
    monkeypatch.setattr(milp, "_triangulation", lambda gs: ())
    case = ORACLE["cases"][0]
    gs, restraints, loads = _oracle_problem(case)
    result = optimize_layout_milp(gs, restraints, loads, LayoutOptions(1.0, 1.0), MilpOptions(search="exhaustive"))
    assert result.fallback_m and any("FG20" in warning for warning in result.warnings)
    assert result.layout.volume == pytest.approx(case["struts"]["volume"], rel=REL)


def test_auto_falls_back_to_support() -> None:
    """search = "auto" (por omisión): thorough con el tope auto_limit; con un tope que no alcanza, termina con fast y lo
    reporta (decisión del usuario, D-190). Con tiempo suficiente, thorough."""
    gs, restraints, loads = _x22()
    fallback = optimize_layout_milp(gs, restraints, loads, LayoutOptions(2.0, 1.0), MilpOptions(auto_limit=1e-3))
    assert fallback.search == "fast"
    assert any("auto" in warning for warning in fallback.warnings)
    assert _strut_crossings(fallback.layout, fallback.ground) == []
    assert MilpOptions().search == "auto"
    direct = optimize_layout_milp(gs, restraints, loads, LayoutOptions(2.0, 1.0), MilpOptions())
    assert direct.search == "thorough" and direct.status == "optimal"


def test_invalid_options() -> None:
    gs, restraints, loads = _oracle_problem(ORACLE["cases"][0])
    with pytest.raises(ValueError, match="w_steel"):
        optimize_layout_milp(gs, restraints, loads, LayoutOptions(1.0, 1.0, w_steel=0.5), MilpOptions(mode="all"))
    with pytest.raises(ValueError, match="mode"):
        optimize_layout_milp(gs, restraints, loads, LayoutOptions(1.0, 1.0), MilpOptions(mode="otro"))
    with pytest.raises(ValueError, match="search"):
        optimize_layout_milp(gs, restraints, loads, LayoutOptions(1.0, 1.0), MilpOptions(search="otro"))
