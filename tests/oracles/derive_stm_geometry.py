"""Deriva el oráculo de la optimización geométrica del modelo de bielas y tirantes (fase F4b, D-189):
tests/oracles/mechanics/stm_geometry.json.

No importa el paquete. Para armaduras pequeñas con uno o dos nudos libres (los apoyados y el cargado, fijos), el
volumen mínimo en una posición dada de los nudos libres es el del LP de volumen mínimo en esa geometría:
- con una carga, por enumeración de vértices (reutiliza la eliminación de Gauss y las columnas de B de
  derive_stm_layout.py);
- con varias combinaciones, solo en armaduras isostáticas (tantas barras como grados libres): q_k = B⁻¹·f_k es único y
  el objetivo es Σ l·(w·máx_k(q_k)⁺/σt + máx_k(q_k)⁻/σc) (two_areas, D-186) o Σ l·máx_k(máx(q_k/σt, −q_k/σc))
  (single_area). Se reporta el objetivo (con w_steel), que es lo que minimiza la optimización geométrica; con
  single_area o w_steel = 1 es el volumen.
La posición óptima se busca con Nelder–Mead en Python puro, con arranques múltiples alrededor de la posición inicial,
hasta una dispersión de 10⁻¹³ en el volumen; se reporta la mejor (He y Gilbert 2015, ec. 2: el óptimo geométrico es
local, así que la prueba parte de la misma posición inicial y el oráculo verifica que los arranques coincidan).

Uso: python tests/oracles/derive_stm_geometry.py
"""

import json
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from derive_stm_layout import _columns, _solve  # type: ignore[import-not-found]  # noqa: E402  (misma carpeta, sin el paquete)

OUT = Path(__file__).parent / "mechanics" / "stm_geometry.json"
SPREAD = 1e-13
RESTARTS = ((0.0, 0.0), (0.05, 0.0), (0.0, 0.05), (-0.05, -0.05))


def _free(nodes: list[list[float]], supports: dict[int, list[bool]]) -> list[tuple[int, int]]:
    return [(node, axis) for node in range(len(nodes)) for axis in range(2) if not supports.get(node, [False, False])[axis]]


def _area(q: float, sigma_t: float, sigma_c: float) -> float:
    return q / sigma_t if q > 0 else -q / sigma_c


def volume_one_load(nodes: list[list[float]], case: dict) -> float:
    """Volumen mínimo con una carga: el mejor vértice (subconjunto no singular de tantas barras como grados libres)."""
    import itertools

    bars, supports = case["bars"], {int(k): v for k, v in case["supports"].items()}
    free = _free(nodes, supports)
    load = {int(k): v for k, v in case["loads"][0].items()}
    rhs = [load.get(node, [0.0, 0.0])[axis] for node, axis in free]
    columns = _columns(nodes, bars, free)
    lengths = [math.dist(nodes[a], nodes[b]) for a, b in bars]
    best = math.inf
    for subset in itertools.combinations(range(len(bars)), len(free)):
        forces = _solve([[columns[j][row] for j in subset] for row in range(len(free))], rhs)
        if forces is None:
            continue
        volume = sum(lengths[j] * _area(q, case["sigma_t"], case["sigma_c"]) for j, q in zip(subset, forces, strict=True))
        best = min(best, volume)
    return best


def volume_determinate(nodes: list[list[float]], case: dict) -> float:
    """Volumen de una armadura isostática con varias combinaciones: q_k = B⁻¹·f_k (inf si B es singular)."""
    bars, supports = case["bars"], {int(k): v for k, v in case["supports"].items()}
    free = _free(nodes, supports)
    columns = _columns(nodes, bars, free)
    matrix = [[columns[j][row] for j in range(len(bars))] for row in range(len(free))]
    lengths = [math.dist(nodes[a], nodes[b]) for a, b in bars]
    forces = []
    for load in case["loads"]:
        values = {int(k): v for k, v in load.items()}
        q = _solve(matrix, [values.get(node, [0.0, 0.0])[axis] for node, axis in free])
        if q is None:
            return math.inf
        forces.append(q)
    sigma_t, sigma_c, w = case["sigma_t"], case["sigma_c"], case.get("w_steel", 1.0)
    total = 0.0
    for j, length in enumerate(lengths):
        column = [q[j] for q in forces]
        if case["formulation"] == "two_areas":
            total += length * (w * max(max(column), 0.0) / sigma_t + max(-min(column), 0.0) / sigma_c)
        else:
            total += length * max(_area(q, sigma_t, sigma_c) for q in column)
    return total


def _volume(position: list[float], case: dict) -> float:
    nodes = [list(node) for node in case["nodes"]]
    for k, node in enumerate(case["free_nodes"]):
        nodes[node] = [position[2 * k], position[2 * k + 1]]
    if len(case["loads"]) == 1:
        return volume_one_load(nodes, case)
    return volume_determinate(nodes, case)


def nelder_mead(f, start: list[float], step: float) -> tuple[list[float], float]:  # noqa: ANN001
    """Nelder–Mead estándar (reflexión 1, expansión 2, contracción ½, encogimiento ½) hasta una dispersión de SPREAD."""
    n = len(start)
    simplex = [start[:]] + [[start[i] + (step if i == j else 0.0) for i in range(n)] for j in range(n)]
    values = [f(p) for p in simplex]
    for _ in range(20000):
        order = sorted(range(n + 1), key=lambda i: values[i])
        simplex, values = [simplex[i] for i in order], [values[i] for i in order]
        if values[-1] - values[0] <= SPREAD * max(1.0, abs(values[0])) and max(
                math.dist(p, simplex[0]) for p in simplex) < 1e-11:
            break
        centroid = [sum(p[i] for p in simplex[:-1]) / n for i in range(n)]
        reflected = [2 * c - w for c, w in zip(centroid, simplex[-1], strict=True)]
        fr = f(reflected)
        if fr < values[0]:
            expanded = [3 * c - 2 * w for c, w in zip(centroid, simplex[-1], strict=True)]
            fe = f(expanded)
            simplex[-1], values[-1] = (expanded, fe) if fe < fr else (reflected, fr)
        elif fr < values[-2]:
            simplex[-1], values[-1] = reflected, fr
        else:
            contracted = [(c + w) / 2 for c, w in zip(centroid, simplex[-1], strict=True)]
            fc = f(contracted)
            if fc < values[-1]:
                simplex[-1], values[-1] = contracted, fc
            else:
                simplex = [simplex[0]] + [[(p + b) / 2 for p, b in zip(point, simplex[0], strict=True)] for point in simplex[1:]]
                values = [values[0]] + [f(p) for p in simplex[1:]]
    best = min(range(n + 1), key=lambda i: values[i])
    return simplex[best], values[best]


def optimum(case: dict) -> dict:
    start = [c for node in case["free_nodes"] for c in case["nodes"][node]]
    found = []
    for dx, dy in RESTARTS:
        shifted = [c + (dx if i % 2 == 0 else dy) for i, c in enumerate(start)]
        found.append(nelder_mead(lambda p: _volume(p, case), shifted, 0.1))
    position, volume = min(found, key=lambda item: item[1])
    agree = max(abs(v - volume) for _, v in found) <= 1e-9 * volume
    return {"start_objective": _volume(start, case), "objective": volume, "position": position, "restarts_agree": agree}


def _case(case_id: str, text: str, **data: object) -> dict:
    return {"id": case_id, "description": text, **data}


# A(0, 0) y B(0, 2) articulados; carga en D(3, 1); nudo libre C. Isostática: barras = grados libres (C y D: 4).
TRIANGLE = {"nodes": [[0.0, 0.0], [0.0, 2.0], [3.0, 1.0], [1.5, 1.6]], "bars": [[0, 3], [1, 3], [3, 2], [0, 2]],
            "supports": {"0": [True, True], "1": [True, True]}, "free_nodes": [3]}
# Dos nudos libres C y E; seis barras para seis grados libres (isostática), sin barras que se crucen.
TWO_FREE = {"nodes": [[0.0, 0.0], [0.0, 2.0], [3.0, 1.0], [1.4, 1.5], [1.6, 0.4]],
            "bars": [[0, 3], [1, 3], [0, 4], [3, 4], [3, 2], [4, 2]],
            "supports": {"0": [True, True], "1": [True, True]}, "free_nodes": [3, 4]}

CASES = [
    _case("un-nudo-libre", "A(0, 0) y B(0, 2) articulados, carga vertical en D(3, 1) y el nudo libre C, con las barras A–C, "
          "B–C, C–D y A–D (isostática); una carga, σt = σc = 1",
          loads=[{"2": [0.0, -1.0]}], sigma_t=1.0, sigma_c=1.0, formulation="single_area", **TRIANGLE),
    _case("un-nudo-libre-tensiones", "el mismo con σt = 2 y σc = 1", loads=[{"2": [0.0, -1.0]}], sigma_t=2.0, sigma_c=1.0,
          formulation="single_area", **TRIANGLE),
    _case("dos-nudos-libres", "A y B articulados, carga en D(3, 1), nudos libres C y E con las barras A–C, B–C, A–E, C–E, C–D y E–D "
          "(isostática, sin cruces)",
          loads=[{"2": [0.0, -1.0]}], sigma_t=1.0, sigma_c=1.0, formulation="single_area", **TWO_FREE),
    _case("dos-combinaciones-two-areas", "la armadura isostática de un nudo libre con dos combinaciones (vertical y con "
          "componente horizontal) en two_areas, σt = 2, σc = 1, w_steel = 1.5",
          loads=[{"2": [0.0, -1.0]}, {"2": [1.0, -0.6]}], sigma_t=2.0, sigma_c=1.0, w_steel=1.5,
          formulation="two_areas", **TRIANGLE),
    _case("dos-combinaciones-single-area", "la misma con single_area, σt = 1, σc = 2 y la segunda combinación (1, 0.5), "
          "que manda en la barra A–D",
          loads=[{"2": [0.0, -1.0]}, {"2": [1.0, 0.5]}], sigma_t=1.0, sigma_c=2.0, formulation="single_area", **TRIANGLE),
]


def main() -> None:
    cases = [{**case, **optimum(case)} for case in CASES]
    data = {"description": "Posición óptima de los nudos libres y volumen mínimo de armaduras pequeñas (optimización geométrica, "
                           "D-189): LP por enumeración de vértices o estática de armaduras isostáticas, y Nelder–Mead con "
                           "arranques múltiples.",
            "tolerance_rel": 1e-9, "cases": cases}
    OUT.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
