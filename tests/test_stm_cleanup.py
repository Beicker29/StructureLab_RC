"""La limpieza del modelo 3D del STM (fase F8a-3, D-204).

- Un cruce que cae sobre un nudo existente lo reutiliza (en 2D y en 3D): antes, el posproceso de cruces creaba un nudo
  duplicado en el centro de la columna de un cabezal.
- Un cruce entre dos bielas que quedan enteras dentro del área de la columna no lleva nudo: es una sola zona nodal (D-215).
- En el cabezal, cada placa toma, además de sus nudos de origen, todo nudo del modelo dentro de su área y en su nivel:
  las bielas entre ellos son internas a la zona (D-192).

Los cruces por ancho entre bielas en 3D quedaron fuera de F8a-3 (D-204): la verificación los muestra como FAIL de cabida.

Validación: tests/oracles/mechanics/stm_cleanup.json y propiedades del cabezal con escenarios.
"""

import json
import math
import os
from pathlib import Path
from typing import Any

import pytest
from frozen_examples import frozen

from structurelab_rc.codes.registry import PROFILES
from structurelab_rc.domain.basis import Basis
from structurelab_rc.domain.pile_cap.checks import cap_analysis
from structurelab_rc.mechanics.stm.geometry import CROSSING
from structurelab_rc.mechanics.stm.simplify import Truss, crossovers
from structurelab_rc.mechanics.stm.solid import area_nodes
from structurelab_rc.model.loader import validate_input
from structurelab_rc.model.project import Project
from structurelab_rc.setup import load_engine

ORACLE = json.loads((Path(__file__).parent / "oracles" / "mechanics" / "stm_cleanup.json").read_text(encoding="utf-8"))
BARS = load_engine().bars
SLOW = pytest.mark.skipif(not os.environ.get("STRUCTURELAB_SLOW"), reason="cabezal de varios minutos: con STRUCTURELAB_SLOW=1")
DUPLICATE = 1.0  # mm: dos nudos más cerca que esto son el mismo
LEVEL = 0.5  # mm: un nudo en el nivel de una placa


def _truss(nodes: list[list[float]], bars: list[list[int]]) -> Truss:
    dim = len(nodes[0])
    count = len(nodes)
    return Truss(tuple(tuple(float(c) for c in node) for node in nodes), tuple((a, b) for a, b in bars), tuple(range(count)),
                 ((False,) * dim,) * count, ((0.0,) * (dim * count),), ((True,) * dim,) * count)


@pytest.mark.parametrize("case", ORACLE["reuse"], ids=lambda case: case["name"])
def test_a_crossing_on_an_existing_node_reuses_it(case: dict[str, Any]) -> None:
    crossed, count = crossovers(_truss(case["nodes"], case["bars"]), CROSSING)
    assert count == 1
    assert len(crossed.nodes) == case["expected"]["nodes"]
    assert sorted(list(bar) for bar in crossed.bars) == case["expected"]["bars"]


def test_struts_inside_a_nodal_area_cross_without_a_node() -> None:
    """D-215: dos bielas que quedan enteras en el área de una placa, en su nivel, son internas a esa zona nodal y su cruce no lleva
    nudo; si una sale del área o las dos están en otro nivel, sí lo lleva (ACI 23.2.6)."""
    area = (((0.0, 0.0, 100.0), (400.0, 400.0)),)
    square = [[-100.0, -100.0, 100.0], [100.0, 100.0, 100.0], [-100.0, 100.0, 100.0], [100.0, -100.0, 100.0]]
    bars = [[0, 1], [2, 3]]
    assert crossovers(_truss(square, bars), CROSSING, areas=area)[1] == 0
    assert crossovers(_truss(square, bars), CROSSING)[1] == 1
    longer = [square[0], [300.0, 300.0, 100.0], *square[2:]]
    assert crossovers(_truss(longer, bars), CROSSING, areas=area)[1] == 1
    lower = [[x, y, 50.0] for x, y, _ in square]
    assert crossovers(_truss(lower, bars), CROSSING, areas=area)[1] == 1


# --- El cabezal con escenarios ---


def _stm(h: float | None) -> Any:
    data = json.loads(frozen("aci_318_25", "cabezales", "cabezal_stm_escenarios.json").read_text(encoding="utf-8"))
    if h is not None:
        data["pile_caps"][0]["h"] = h
    project = validate_input(data, Project)
    basis = Basis(PROFILES[project.profile], project.materials, BARS, project.seismic.level)
    soil = project.pile_soil
    assert soil is not None
    stm = cap_analysis(basis, project.pile_caps[0], soil).stm
    assert stm is not None and stm.scenarios
    return project.pile_caps[0], stm


def _defects(cap: Any, stm: Any) -> list[str]:
    """Lo que F8a-3 deja resuelto en cada escenario: nudos duplicados y nudos dentro del área de una placa que no son de
    ella."""
    out = []
    bottom, top = stm.levels
    for scenario in stm.scenarios:
        layout, plates = scenario.layout, dict(scenario.plates)
        used = sorted({n for m in layout.members for n in m.nodes})
        for i, a in enumerate(used):
            for b in used[i + 1:]:
                if math.dist(layout.nodes[a], layout.nodes[b]) < DUPLICATE:
                    out.append(f"{scenario.label}: nudos {a} y {b} duplicados")
        areas = [(f"columna {c.id}", (c.offset_x, c.offset_y, top), (c.cx, c.cy), "rectangle") for c in cap.columns]
        shape = "circle" if cap.pile.shape == "circular" else "rectangle"
        areas += [(f"pilote {p.id}", (p.x, p.y, bottom), (cap.pile.size, cap.pile.size), shape) for p in cap.piles]
        for name, centre, size, form in areas:
            inside = set(area_nodes(layout.nodes, centre, size, form, LEVEL)) & set(used)
            missing = inside - set(plates[name].nodes) if name in plates else inside
            if missing:
                out.append(f"{scenario.label}: nudos {sorted(missing)} dentro de {name} y fuera de su placa")
    return out


def test_the_frozen_cap_with_scenarios_has_no_duplicate_or_stray_nodes() -> None:
    cap, stm = _stm(None)
    assert _defects(cap, stm) == []


@SLOW
@pytest.mark.slow
def test_the_cap_with_scenarios_at_1500_has_no_duplicate_or_stray_nodes() -> None:
    """El caso del diagnóstico de F8a-3: con h = 1500, E1 tenía el nudo 9 encima del 4 (en el centro de la columna) y
    bielas dentro del área de la columna verificadas como bielas (fallaban con 1.33)."""
    cap, stm = _stm(1500.0)
    assert _defects(cap, stm) == []
