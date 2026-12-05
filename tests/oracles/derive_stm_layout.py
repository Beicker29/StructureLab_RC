"""Deriva el oráculo del LP de volumen mínimo del modelo de bielas y tirantes (fase F2, D-186):
tests/oracles/mechanics/stm_layout.json.

No importa el paquete. Para una ground structure pequeña con una carga, el óptimo del LP de volumen mínimo
(min Σ l·(q⁺/σt + q⁻/σc) con B·q = f en los grados libres) está en un vértice: un subconjunto de tantas barras como
grados libres, con su submatriz de equilibrio no singular. Aquí se enumeran todos esos subconjuntos, cada uno se
resuelve por eliminación de Gauss con pivoteo parcial y se toma el de menor volumen. Si el segundo mejor volumen
distinto queda a más de 10⁻⁶ relativo y las fuerzas del óptimo son las mismas en todos los subconjuntos que lo
alcanzan, la solución es única (`unique`): entonces el LP debe dar esas fuerzas, no solo el volumen.

B (ec. 5–6 de He, Gilbert y Song 2019): la columna de la barra de I a II lleva −d/l en los grados de I y +d/l en los de
II; los grados restringidos no entran. Fuerza positiva: tracción.

Uso: python tests/oracles/derive_stm_layout.py
"""

import itertools
import json
import math
from pathlib import Path

OUT = Path(__file__).parent / "mechanics" / "stm_layout.json"
SINGULAR = 1e-12
DISTINCT = 1e-6


def _solve(matrix: list[list[float]], rhs: list[float]) -> list[float] | None:
    """Gauss con pivoteo parcial; None si la matriz es singular."""
    n = len(rhs)
    a = [row[:] + [value] for row, value in zip(matrix, rhs, strict=True)]
    for col in range(n):
        pivot = max(range(col, n), key=lambda r: abs(a[r][col]))
        if abs(a[pivot][col]) < SINGULAR:
            return None
        a[col], a[pivot] = a[pivot], a[col]
        for r in range(col + 1, n):
            factor = a[r][col] / a[col][col]
            for c in range(col, n + 1):
                a[r][c] -= factor * a[col][c]
    x = [0.0] * n
    for r in range(n - 1, -1, -1):
        x[r] = (a[r][n] - sum(a[r][c] * x[c] for c in range(r + 1, n))) / a[r][r]
    return x


def _columns(nodes: list[list[float]], bars: list[list[int]], free: list[tuple[int, int]]) -> list[list[float]]:
    """La columna de B de cada barra, en las filas de los grados libres (nudo, eje)."""
    columns = []
    for a, b in bars:
        length = math.dist(nodes[a], nodes[b])
        cosines = [(nodes[b][axis] - nodes[a][axis]) / length for axis in range(2)]
        column = []
        for node, axis in free:
            value = 0.0
            if node == a:
                value -= cosines[axis]
            if node == b:
                value += cosines[axis]
            column.append(value)
        columns.append(column)
    return columns


def optimum(case: dict) -> dict:
    nodes, bars = case["nodes"], case["bars"]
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
        volume = sum(length * (q / sigma_t if q > 0 else -q / sigma_c) for length, q in zip(lengths, full, strict=True))
        found.append((volume, full))
    found.sort(key=lambda item: item[0])
    best_volume, best_forces = found[0]
    ties = [forces for volume, forces in found if volume <= best_volume * (1 + DISTINCT)]
    same = all(max(abs(p - q) for p, q in zip(forces, best_forces, strict=True)) <= 1e-9 * max(map(abs, best_forces))
               for forces in ties)
    return {"volume": best_volume, "forces": best_forces, "unique": same}


def _case(case_id: str, text: str, **data: object) -> dict:
    return {"id": case_id, "description": text, **data}


CASES = [
    _case("barra-traccion", "una barra a tracción: el nudo cargado en la dirección de la barra; la otra barra no trabaja",
          nodes=[[0.0, 0.0], [0.0, 3.0], [4.0, 3.0]], bars=[[0, 2], [1, 2]],
          supports={"0": [True, True], "1": [True, True]}, load={"2": [8.0, 6.0]}, sigma_t=2.0, sigma_c=1.0),
    _case("barra-compresion", "la misma barra a compresión (la carga al revés) con σc distinta de σt",
          nodes=[[0.0, 0.0], [0.0, 3.0], [4.0, 3.0]], bars=[[0, 2], [1, 2]],
          supports={"0": [True, True], "1": [True, True]}, load={"2": [-8.0, -6.0]}, sigma_t=2.0, sigma_c=0.5),
    _case("mensula", "ménsula de dos barras: tirante inclinado y biela horizontal, con σt ≠ σc",
          nodes=[[0.0, 0.0], [0.0, 2.0], [3.0, 0.0]], bars=[[0, 2], [1, 2]],
          supports={"0": [True, True], "1": [True, True]}, load={"2": [0.0, -6.0]}, sigma_t=2.0, sigma_c=1.0),
    _case("viga-dos-cargas", "viga con dos cargas simétricas sobre apoyo articulado (A) y deslizante (D): nudos de la base A, "
          "E, F, D y nudos superiores C1, C2; barras de la base solo entre vecinos (sin solapes)",
          nodes=[[0.0, 0.0], [2.0, 0.0], [4.0, 0.0], [6.0, 0.0], [2.0, 2.0], [4.0, 2.0]],
          bars=[[0, 1], [1, 2], [2, 3], [4, 5], [1, 4], [2, 5], [0, 4], [0, 5], [1, 5], [2, 4], [3, 4], [3, 5]],
          supports={"0": [True, True], "3": [False, True]}, load={"4": [0.0, -10.0], "5": [0.0, -10.0]},
          sigma_t=1.0, sigma_c=1.0),
]


def main() -> None:
    cases = [{**case, **optimum(case)} for case in CASES]
    data = {"description": "Óptimo del LP de volumen mínimo de ground structures pequeñas con una carga, por enumeración de "
                           "los subconjuntos de barras con submatriz de equilibrio no singular (D-186).",
            "tolerance_rel": 1e-9, "cases": cases}
    OUT.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
