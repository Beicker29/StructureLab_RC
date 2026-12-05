"""Deriva el oráculo del costo por nudo del LP de volumen mínimo (fase F4a, D-188):
tests/oracles/mechanics/stm_joint.json.

No importa el paquete. Con una carga, el LP con costo por nudo (min Σ (l + s)·(q⁺/σt + q⁻/σc) con B·q = f en los
grados libres; Parkes, en He, Gilbert y Song 2019, sección 3 de la parte 3, y He y Gilbert 2015) tiene su óptimo en un
vértice: un subconjunto de tantas barras como grados libres, con su submatriz de equilibrio no singular. Se enumeran
como en derive_stm_layout.py (se reutilizan su eliminación de Gauss y sus columnas de B), con el objetivo l + s, y se
reporta el objetivo del óptimo y su volumen real Σ l·(q⁺/σt + q⁻/σc), sin s. `unique`: el segundo objetivo distinto
queda a más de 10⁻⁶ relativo y las fuerzas del óptimo son las mismas en todos los subconjuntos que lo alcanzan; solo
entonces el LP debe dar esas fuerzas y ese volumen real (con empate, el volumen real de cada óptimo puede diferir).

Uso: python tests/oracles/derive_stm_joint.py
"""

import itertools
import json
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from derive_stm_layout import _columns, _solve  # type: ignore[import-not-found]  # noqa: E402  (misma carpeta, sin el paquete)

OUT = Path(__file__).parent / "mechanics" / "stm_joint.json"
DISTINCT = 1e-6


def optimum(case: dict) -> dict:
    """El óptimo del LP con costo por nudo s por enumeración de vértices: objetivo, volumen real, fuerzas y unicidad."""
    nodes, bars, s = case["nodes"], case["bars"], case["joint_length"]
    restrained = {int(node): axes for node, axes in case["supports"].items()}
    free = [(node, axis) for node in range(len(nodes)) for axis in range(2) if not restrained.get(node, [False, False])[axis]]
    loads = {int(node): force for node, force in case["load"].items()}
    rhs = [loads.get(node, [0.0, 0.0])[axis] for node, axis in free]
    columns = _columns(nodes, bars, free)
    lengths = [math.dist(nodes[a], nodes[b]) for a, b in bars]
    sigma_t, sigma_c = case["sigma_t"], case["sigma_c"]
    found = []
    for subset in itertools.combinations(range(len(bars)), len(free)):
        matrix = [[columns[j][row] for j in subset] for row in range(len(free))]
        forces = _solve(matrix, rhs)
        if forces is None:
            continue
        full = [0.0] * len(bars)
        for j, q in zip(subset, forces, strict=True):
            full[j] = q
        areas = [q / sigma_t if q > 0 else -q / sigma_c for q in full]
        objective = sum((length + s) * a for length, a in zip(lengths, areas, strict=True))
        volume = sum(length * a for length, a in zip(lengths, areas, strict=True))
        found.append((objective, volume, full))
    found.sort(key=lambda item: item[0])
    best_objective, best_volume, best_forces = found[0]
    ties = [forces for objective, _, forces in found if objective <= best_objective * (1 + DISTINCT)]
    scale = max(map(abs, best_forces))
    same = all(max(abs(p - q) for p, q in zip(forces, best_forces, strict=True)) <= 1e-9 * scale for forces in ties)
    return {"objective": best_objective, "volume": best_volume, "forces": best_forces, "unique": same}


def _case(case_id: str, text: str, **data: object) -> dict:
    return {"id": case_id, "description": text, **data}


COLLINEAR = {"nodes": [[0.0, 0.0], [1.0, 0.0], [2.0, 0.0]], "bars": [[0, 1], [1, 2], [0, 2]],
             "supports": {"0": [True, True], "1": [False, True], "2": [False, True]}, "load": {"2": [1.0, 0.0]},
             "sigma_t": 1.0, "sigma_c": 1.0}
BEAM = {"nodes": [[0.0, 0.0], [2.0, 0.0], [4.0, 0.0], [6.0, 0.0], [2.0, 2.0], [4.0, 2.0]],
        "bars": [[0, 1], [1, 2], [2, 3], [4, 5], [1, 4], [2, 5], [0, 4], [0, 5], [1, 5], [2, 4], [3, 4], [3, 5],
                 [0, 2], [1, 3], [0, 3]],
        "supports": {"0": [True, True], "3": [False, True]}, "load": {"4": [0.0, -10.0], "5": [0.0, -10.0]},
        "sigma_t": 1.0, "sigma_c": 1.0}

CASES = [
    _case("colineal-sin-costo", "tres nudos alineados A, M, B con las barras A–M, M–B y la solapada A–B; A fijo, M y B "
          "restringidos en y; carga horizontal en B. Sin costo por nudo, A–M + M–B y A–B empatan (no única)",
          joint_length=0.0, **COLLINEAR),
    _case("colineal-con-costo", "el mismo con s = 0.5: solo la barra larga A–B (única); volumen real 2 y objetivo 2.5",
          joint_length=0.5, **COLLINEAR),
    _case("viga-solapada-sin-costo", "la viga de dos cargas del oráculo de F2 con las barras solapadas de la base (A–F, E–D, "
          "A–D), sin costo por nudo", joint_length=0.0, **BEAM),
    _case("viga-solapada-con-costo", "la misma con s = 1: las barras solapadas de la base reemplazan a las cortas",
          joint_length=1.0, **BEAM),
    _case("viga-solapada-costo-grande", "la misma con s = 10, σt = 2 y σc = 1", joint_length=10.0,
          **{**BEAM, "sigma_t": 2.0}),
]


def main() -> None:
    cases = [{**case, **optimum(case)} for case in CASES]
    data = {"description": "Óptimo del LP de volumen mínimo con costo por nudo (objetivo Σ (l + s)·|q|/σ) de ground structures "
                           "pequeñas con barras solapadas y una carga, por enumeración de vértices; volumen real sin s (D-188).",
            "tolerance_rel": 1e-9, "cases": cases}
    OUT.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
