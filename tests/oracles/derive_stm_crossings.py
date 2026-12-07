"""Deriva el oráculo del layout sin cruces de bielas (fase F4c, D-190): tests/oracles/mechanics/stm_crossings.json.

No importa el paquete. Con una carga, el óptimo del LP de volumen mínimo está en un vértice (tantas barras como grados
libres, submatriz de equilibrio no singular; derive_stm_layout.py). El MILP sin cruces elige qué barras pueden trabajar
y su óptimo es el mejor vértice cuyo soporte cumple la restricción de cruces:
- modo "struts" (ACI 318-25 23.2.5 y 23.2.6; NSR-10 C-A.2.4): ningún par de barras que se cruzan fuera de sus extremos
  trabaja a compresión a la vez (un tirante puede cruzar cualquier barra);
- modo "all" (Fairclough y Gilbert 2020, ec. 5): ningún par que se cruza está activo a la vez.
Se enumeran los vértices, se descartan los que violan el modo y se toma el de menor volumen. Cruce: los dos segmentos se
cortan con parámetro en (10⁻⁹, 1 − 10⁻⁹) en los dos y sin nudo común.

Uso: python tests/oracles/derive_stm_crossings.py
"""

import itertools
import json
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from derive_stm_layout import _columns, _solve  # type: ignore[import-not-found]  # noqa: E402  (misma carpeta, sin el paquete)

OUT = Path(__file__).parent / "mechanics" / "stm_crossings.json"
ACTIVE = 1e-9  # fuerza relativa por debajo de la cual una barra no trabaja
DISTINCT = 1e-6


def _crosses(nodes: list[list[float]], first: list[int], second: list[int]) -> bool:
    if len({*first, *second}) < 4:
        return False
    p, r = nodes[first[0]], [nodes[first[1]][k] - nodes[first[0]][k] for k in range(2)]
    q, s = nodes[second[0]], [nodes[second[1]][k] - nodes[second[0]][k] for k in range(2)]
    den = r[0] * s[1] - r[1] * s[0]
    if abs(den) < 1e-12:
        return False
    w = [q[0] - p[0], q[1] - p[1]]
    t = (w[0] * s[1] - w[1] * s[0]) / den
    u = (w[0] * r[1] - w[1] * r[0]) / den
    return 1e-9 < t < 1 - 1e-9 and 1e-9 < u < 1 - 1e-9


def optimum(case: dict) -> dict:
    """El LP y los dos modos del MILP por enumeración de vértices: volumen, fuerzas y unicidad de cada uno."""
    nodes, bars = case["nodes"], case["bars"]
    restrained = {int(node): axes for node, axes in case["supports"].items()}
    free = [(node, axis) for node in range(len(nodes)) for axis in range(2) if not restrained.get(node, [False, False])[axis]]
    load = {int(node): force for node, force in case["load"].items()}
    rhs = [load.get(node, [0.0, 0.0])[axis] for node, axis in free]
    columns = _columns(nodes, bars, free)
    lengths = [math.dist(nodes[a], nodes[b]) for a, b in bars]
    crossing = [(i, j) for i, j in itertools.combinations(range(len(bars)), 2) if _crosses(nodes, bars[i], bars[j])]
    found = []
    for subset in itertools.combinations(range(len(bars)), len(free)):
        forces = _solve([[columns[j][row] for j in subset] for row in range(len(free))], rhs)
        if forces is None:
            continue
        full = [0.0] * len(bars)
        for j, q in zip(subset, forces, strict=True):
            full[j] = q
        scale = max(map(abs, full))
        volume = sum(length * (q / case["sigma_t"] if q > 0 else -q / case["sigma_c"]) for length, q in zip(lengths, full, strict=True))
        found.append((volume, full, scale))
    out: dict[str, object] = {"crossing_pairs": crossing}
    for mode in ("lp", "struts", "all"):
        allowed = []
        for volume, full, scale in found:
            active = [abs(q) > ACTIVE * scale for q in full]
            compressed = [q < -ACTIVE * scale for q in full]
            flags = {"lp": None, "struts": compressed, "all": active}[mode]
            if flags is not None and any(flags[i] and flags[j] for i, j in crossing):
                continue
            allowed.append((volume, full))
        allowed.sort(key=lambda item: item[0])
        best_volume, best_forces = allowed[0]
        ties = [forces for volume, forces in allowed if volume <= best_volume * (1 + DISTINCT)]
        big = max(map(abs, best_forces))
        unique = all(max(abs(p - q) for p, q in zip(forces, best_forces, strict=True)) <= 1e-9 * big for forces in ties)
        out[mode] = {"volume": best_volume, "forces": best_forces, "unique": unique}
    return out


def _case(case_id: str, text: str, **data: object) -> dict:
    return {"id": case_id, "description": text, **data}


PANEL = [[0.0, 0.0], [1.0, 0.0], [0.0, 1.0], [1.0, 1.0]]  # A, B, C, D

CASES = [
    _case("dos-bielas-cruzadas", "A(0, 0), B(1, 0) y E(2, 0) articulados, C(0, 1) y D(1, 1) libres, barras A–C, B–D, C–B, D–A "
          "y D–E, y las cargas (1, −1) en C y (−1, −1) en D, paralelas a C–B y D–A: el LP las usa cruzadas y a compresión "
          "(V = 4); sin cruces de bielas, D toma su carga por B–D y D–E",
          nodes=[[0.0, 0.0], [1.0, 0.0], [0.0, 1.0], [1.0, 1.0], [2.0, 0.0]], bars=[[0, 2], [1, 3], [2, 1], [3, 0], [3, 4]],
          supports={"0": [True, True], "1": [True, True], "4": [True, True]},
          load={"2": [1.0, -1.0], "3": [-1.0, -1.0]}, sigma_t=1.0, sigma_c=1.0),
    _case("tirante-cruza-biela", "el mismo cuadrado con A y C articulados (borde izquierdo) y cargas hacia abajo en B y D: el LP "
          "cruza la diagonal A–D (compresión) con la C–B (tracción)",
          nodes=PANEL, bars=[[0, 1], [1, 3], [2, 3], [0, 3], [1, 2]], supports={"0": [True, True], "2": [True, True]},
          load={"1": [0.0, -1.0], "3": [0.0, -1.0]}, sigma_t=1.0, sigma_c=1.0),
    _case("sin-cruces", "la viga de dos cargas del oráculo de F2: su LP no cruza barras, así que los dos modos dan el volumen "
          "del LP",
          nodes=[[0.0, 0.0], [2.0, 0.0], [4.0, 0.0], [6.0, 0.0], [2.0, 2.0], [4.0, 2.0]],
          bars=[[0, 1], [1, 2], [2, 3], [4, 5], [1, 4], [2, 5], [0, 4], [0, 5], [1, 5], [2, 4], [3, 4], [3, 5]],
          supports={"0": [True, True], "3": [False, True]}, load={"4": [0.0, -10.0], "5": [0.0, -10.0]},
          sigma_t=1.0, sigma_c=1.0),
]


def main() -> None:
    cases = [{**case, **optimum(case)} for case in CASES]
    data = {"description": "LP de volumen mínimo y sus versiones sin cruces de bielas (modo struts, ACI 23.2.6 y NSR C-A.2.4) y "
                           "sin ningún cruce (modo all, FG20 ec. 5), por enumeración de vértices con una carga (D-190).",
            "tolerance_rel": 1e-9, "cases": cases}
    OUT.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
