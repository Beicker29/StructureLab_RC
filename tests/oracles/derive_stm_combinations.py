"""Deriva el oráculo de varias combinaciones del modelo de bielas y tirantes (fase F3, D-187):
tests/oracles/mechanics/stm_combinations.json.

No importa el paquete. Dos partes:

1. RREF exacta (fracciones) de las matrices Ψ de Xia, Langelaar y Hendriks (2022): ec. 12 (nudo en T, seis
   combinaciones, rango 4) y Tabla 1 (viga X22-1, cuatro combinaciones, rango 3). Las filas no nulas son la base Ψr
   (B = Ψr·L, ec. 11) y Ψ′ (C = Ψ′·B, ec. 8) tiene en la columna j la de Ψ en el pivote j.

2. LP de volumen mínimo con varias combinaciones en las dos formulaciones (D-187), para ground structures pequeñas:
   - two_areas: V = Σ l·(w·máx_k(q_k)⁺/σt + máx_k(q_k)⁻/σc) (D-186);
   - single_area: V = Σ l·máx_k máx(q_k/σt, −q_k/σc) (He, Gilbert y Song 2019, ec. 2; Xia et al. 2024, ec. 1).
   Cada q_k equilibra su combinación en los grados libres: q_k = p_k + N·t_k, con N una base del espacio nulo de B. V es
   convexa y lineal a trozos en t; su mínimo está en un vértice del arreglo de los planos de quiebre (q_k,i = 0,
   q_k,i = q_k′,i y q_k,i/σt = −q_k′,i/σc). Se enumeran todas las intersecciones de d de esos planos (d = dimensión de
   t), se evalúa V y se toma el mínimo. `unique`: todos los vértices que alcanzan el mínimo (a 10⁻⁹ relativo) dan las
   mismas fuerzas.

B (ec. 5–6 de He, Gilbert y Song 2019): la columna de la barra de I a II lleva −d/l en los grados de I y +d/l en los de
II; los grados restringidos no entran. Fuerza positiva: tracción.

Uso: python tests/oracles/derive_stm_combinations.py
"""

import itertools
import json
import math
from fractions import Fraction
from pathlib import Path
from typing import Any

OUT = Path(__file__).parent / "mechanics" / "stm_combinations.json"
SINGULAR = 1e-12
TIE = 1e-9


def rref(rows: list[list[Fraction]]) -> tuple[list[list[Fraction]], list[int]]:
    """Forma escalonada reducida por filas (Gauss-Jordan exacto): (filas no nulas, columnas pivote)."""
    a = [row[:] for row in rows]
    pivots: list[int] = []
    r = 0
    for c in range(len(a[0])):
        pivot = next((i for i in range(r, len(a)) if a[i][c] != 0), None)
        if pivot is None:
            continue
        a[r], a[pivot] = a[pivot], a[r]
        a[r] = [v / a[r][c] for v in a[r]]
        for i in range(len(a)):
            if i != r and a[i][c] != 0:
                a[i] = [x - a[i][c] * y for x, y in zip(a[i], a[r], strict=True)]
        pivots.append(c)
        r += 1
        if r == len(a):
            break
    return a[:r], pivots


def basis(psi: list[list[int | float]]) -> dict:
    exact = [[Fraction(v).limit_denominator() for v in row] for row in psi]
    base, pivots = rref(exact)
    relation = [[row[p] for p in pivots] for row in exact]
    return {"base": [[float(v) for v in row] for row in base], "pivots": pivots,
            "relation": [[float(v) for v in row] for row in relation], "rank": len(pivots)}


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


def _null_space(matrix: list[list[float]], m: int) -> tuple[list[int], list[int], list[list[float]]]:
    """RREF numérica de B (filas libres × m): (columnas pivote, columnas libres, filas reducidas)."""
    a = [row[:] for row in matrix]
    pivots: list[int] = []
    r = 0
    for c in range(m):
        if r == len(a):
            break
        pivot = max(range(r, len(a)), key=lambda i: abs(a[i][c]))
        if abs(a[pivot][c]) < SINGULAR:
            continue
        a[r], a[pivot] = a[pivot], a[r]
        scale = a[r][c]
        a[r] = [v / scale for v in a[r]]
        for i in range(len(a)):
            if i != r and abs(a[i][c]) > 0:
                factor = a[i][c]
                a[i] = [x - factor * y for x, y in zip(a[i], a[r], strict=True)]
        pivots.append(c)
        r += 1
    free = [c for c in range(m) if c not in pivots]
    return pivots, free, a[:r]


def _parametrize(case: dict) -> tuple[list[list[list[float]]], int]:
    """q_k,i = Σ_j coef[k][i][j]·t_j + coef[k][i][d] (afín en t), con t de dimensión d = K·(m − rango)."""
    nodes, bars = case["nodes"], case["bars"]
    restrained = {int(node): axes for node, axes in case["supports"].items()}
    free = [(node, axis) for node in range(len(nodes)) for axis in range(2) if not restrained.get(node, [False, False])[axis]]
    m = len(bars)
    columns = []
    for a, b in bars:
        length = math.dist(nodes[a], nodes[b])
        cosines = [(nodes[b][axis] - nodes[a][axis]) / length for axis in range(2)]
        columns.append([(-cosines[axis] if node == a else 0.0) + (cosines[axis] if node == b else 0.0) for node, axis in free])
    loads = case["loads"]
    combos = len(loads)
    per = None
    coef: list[list[list[float]]] = []
    for k, load in enumerate(loads):
        rhs = [load.get(str(node), [0.0, 0.0])[axis] for node, axis in free]
        augmented = [[columns[j][row] for j in range(m)] + [rhs[row]] for row in range(len(free))]
        pivots, extra, reduced = _null_space(augmented, m)
        for row in reduced[len(pivots):]:
            assert abs(row[m]) < 1e-9, "combinación sin equilibrio posible"
        per = len(extra)
        d = combos * per
        rows: list[list[float]] = [[0.0] * (d + 1) for _ in range(m)]
        for j, c in enumerate(extra):  # columnas libres: q_c = t
            rows[c][k * per + j] = 1.0
        for r, c in enumerate(pivots):  # q_pivote = rhs − Σ coef·t
            rows[c][d] = reduced[r][m]
            for j, e in enumerate(extra):
                rows[c][k * per + j] = -reduced[r][e]
        coef.append(rows)
    return coef, combos * (per or 0)


def _value(row: list[float], t: list[float]) -> float:
    return sum(c * x for c, x in zip(row, t, strict=False)) + row[-1]


def _volume(forces: list[list[float]], lengths: list[float], case: dict, formulation: str) -> float:
    sigma_t, sigma_c = case["sigma_t"], case["sigma_c"]
    total = 0.0
    for i, length in enumerate(lengths):
        values = [forces[k][i] for k in range(len(forces))]
        if formulation == "two_areas":
            total += length * (max(0.0, *values) / sigma_t + max(0.0, *(-v for v in values)) / sigma_c)
        else:
            total += length * max(max(v / sigma_t, -v / sigma_c) for v in values)
    return total


def optimum(case: dict, formulation: str) -> dict:
    coef, d = _parametrize(case)
    lengths = [math.dist(case["nodes"][a], case["nodes"][b]) for a, b in case["bars"]]
    combos, m = len(coef), len(lengths)
    sigma_t, sigma_c = case["sigma_t"], case["sigma_c"]
    planes = []  # cada plano: coeficientes en t y término independiente (afín = 0)
    for k in range(combos):
        planes += [coef[k][i] for i in range(m)]
    for k, other in itertools.combinations(range(combos), 2):
        for i in range(m):
            planes.append([x - y for x, y in zip(coef[k][i], coef[other][i], strict=True)])
            if formulation == "single_area":  # quiebres de máx(q_k/σt, −q_k′/σc), también con σt = σc
                planes.append([x / sigma_t + y / sigma_c for x, y in zip(coef[k][i], coef[other][i], strict=True)])
                planes.append([x / sigma_t + y / sigma_c for x, y in zip(coef[other][i], coef[k][i], strict=True)])
    found = []
    for subset in itertools.combinations(planes, d) if d else [()]:
        t = _solve([plane[:d] for plane in subset], [-plane[d] for plane in subset]) if d else []
        if t is None:
            continue
        forces = [[_value(coef[k][i], t) for i in range(m)] for k in range(combos)]
        found.append((_volume(forces, lengths, case, formulation), forces))
    found.sort(key=lambda item: item[0])
    best_volume, best = found[0]
    scale = max(abs(q) for row in best for q in row)
    ties = [forces for volume, forces in found if volume <= best_volume * (1 + TIE) + TIE]
    unique = all(max(abs(p - q) for rp, rq in zip(f, best, strict=True) for p, q in zip(rp, rq, strict=True)) <= 1e-7 * scale
                 for f in ties)
    return {"volume": best_volume, "forces": best, "unique": unique}


THREE: dict[str, Any] = {"nodes": [[0.0, -1.0], [0.0, 0.0], [0.0, 1.0], [1.0, 0.0]], "bars": [[0, 3], [1, 3], [2, 3]],
         "supports": {"0": [True, True], "1": [True, True], "2": [True, True]}}
BRACKET: dict[str, Any] = {"nodes": [[0.0, 0.0], [0.0, 2.0], [3.0, 0.0]], "bars": [[0, 2], [1, 2]],
           "supports": {"0": [True, True], "1": [True, True]}}
DIAGONAL = 1 / math.sqrt(2)

LAYOUT: list[dict[str, Any]] = [
    {"id": "fg1-tres-barras", "description": "FG-1 reducido a tres barras (apoyos en (0, −1), (0, 0) y (0, 1); carga en (1, 0)) "
     "con θ = π/2: casos vertical y horizontal, por separado", **THREE,
     "loads": [{"3": [0.0, 1.0]}, {"3": [1.0, 0.0]}], "sigma_t": 1.0, "sigma_c": 1.0},
    {"id": "fg1-tres-barras-pi4", "description": "el mismo, con θ = π/4: P1 a 45° y P2 a −45°", **THREE,
     "loads": [{"3": [DIAGONAL, DIAGONAL]}, {"3": [DIAGONAL, -DIAGONAL]}], "sigma_t": 1.0, "sigma_c": 1.0},
    {"id": "mensula-cambio-de-signo", "description": "ménsula isostática de dos barras con la carga hacia abajo y hacia "
     "arriba: las dos barras cambian de signo; σt ≠ σc", **BRACKET,
     "loads": [{"2": [0.0, -6.0]}, {"2": [0.0, 6.0]}], "sigma_t": 2.0, "sigma_c": 1.0},
    {"id": "tres-barras-proporcionales", "description": "tres barras con combinaciones proporcionales (C2 = 1.5·C1): el "
     "volumen de la mayor, igual en las dos formulaciones", **THREE,
     "loads": [{"3": [DIAGONAL, -DIAGONAL]}, {"3": [1.5 * DIAGONAL, -1.5 * DIAGONAL]}], "sigma_t": 2.0, "sigma_c": 1.0},
]

RREF: list[dict[str, Any]] = [
    {"id": "x22-ec12", "description": "Xia et al. (2022), ec. 12: nudo en T, seis cargas y seis combinaciones (rango 4)",
     "psi": [[1, 1, 0, 0, 0, 0], [1, 1, 1.5, 0, 0, 0], [0, 0, 0, 1, 1, 0], [0, 0, 0, 1, 1, 1.5],
             [1.35, 1.35, 1, 1.35, 1.35, 1], [1.2, 1.2, -1, 1.2, 1.2, -1]]},
    {"id": "x22-tabla1", "description": "Xia et al. (2022), Tabla 1: viga X22-1, C1 = L1 + L2, C2 = L1 + L3, C3 = L2 + L3, "
     "C4 = L1 + L2 + L3 (rango 3)", "psi": [[1, 1, 0], [1, 0, 1], [0, 1, 1], [1, 1, 1]]},
]


def main() -> None:
    layout = [{**case, "two_areas": optimum(case, "two_areas"), "single_area": optimum(case, "single_area")} for case in LAYOUT]
    data = {"description": "RREF exacta de las matrices Ψ de X22 y óptimo del LP de volumen mínimo con varias combinaciones "
                           "en las dos formulaciones, por enumeración de los vértices de la función de volumen (D-187).",
            "tolerance_rel": 1e-9, "rref": [{**case, **basis(case["psi"])} for case in RREF], "layout": layout}
    OUT.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
