"""Oráculo del cabezal de tres pilotes con los tirantes solo de pilote a pilote (D-224): una pirámide de tres bielas, del punto de la
columna a cada pilote, y tres tirantes, los lados del triángulo. Es isostática: el modelo no elige nada, solo hay un equilibrio.

A mano, sin el paquete:
- La reacción de cada pilote, por momentos (las coordenadas de área del punto de carga en el triángulo).
- La componente horizontal de la biela de cada pilote, R·(distancia en planta)/z, hacia afuera, la toman los dos tirantes que llegan a
  él: un sistema de 2 × 2 por pilote. Cada tirante sale de sus dos pilotes y tiene que dar lo mismo.
- En el triángulo equilátero con la carga en el centro, la forma cerrada T = P·s/(9·z).

Dos pilotes: la columna entra en cuatro puntos (±a, ±b), P/4 en cada uno, y los pilotes van en (±s, 0). Cada biela baja de un punto a su
pilote. A lo largo, el tirante inferior T = (P/2)·(s − a)/z; a lo ancho, la franja no puede con el empuje, y arriba hace falta un tirante
en y por cada par de puntos, (P/4)·b/z: es de la malla.

La malla: las barras a separación s van centradas entre los recubrimientos; al tirante lo arman las que caen en su ancho, y si queda Δ
más adentro que los nudos su acero crece z/(z − Δ). La barra que comparten dos tirantes del mismo escenario carga con la suma.

Escribe mechanics/stm_steel_lines.json (N, mm)."""

import json
import math
from itertools import combinations
from pathlib import Path
from typing import Any

Point = tuple[float, float]
SIGMA_T, SIGMA_C = 315.0, 14.0  # MPa
SIDE = 1200.0
CASES: dict[str, tuple[list[Point], Point, float, float]] = {
    "equilatero": ([(0.0, SIDE / math.sqrt(3)), (-SIDE / 2, -SIDE / (2 * math.sqrt(3))), (SIDE / 2, -SIDE / (2 * math.sqrt(3)))],
                   (0.0, 0.0), 800.0, 1.8e6),
    "carga corrida": ([(0.0, 700.0), (-600.0, -350.0), (600.0, -350.0)], (100.0, -50.0), 700.0, 1.5e6),
    "triangulo irregular": ([(-200.0, 800.0), (-700.0, -400.0), (600.0, -300.0)], (-100.0, 0.0), 900.0, 2.0e6),
}


HALF_PILES, HALF_A, HALF_B = 600.0, 150.0, 150.0  # mm: los dos pilotes y los cuatro puntos de la columna
TWO_LEVER, TWO_FORCE = 1100.0, 2.4e6
MESH: dict[str, Any] = {"lx": 2000.0, "h": 1500.0, "cover": 75.0, "spacing": 200.0, "bar": "#5", "db": 15.9,
                        "area": 199.0, "node": 80.0, "width": 450.0}
# (escenario, la x del eje del tirante en y, el tramo en y, Ats,req en el nivel de los nudos)
MESH_TIES = [(0, 0.0, (-900.0, 900.0), 400.0), (0, 200.0, (-300.0, 300.0), 150.0), (1, 200.0, (-900.0, 900.0), 700.0)]


def two_piles() -> dict[str, Any]:
    along = TWO_FORCE / 2 * (HALF_PILES - HALF_A) / TWO_LEVER
    across = TWO_FORCE / 4 * HALF_B / TWO_LEVER
    strut = TWO_FORCE / 4 * math.hypot(HALF_PILES - HALF_A, HALF_B, TWO_LEVER) / TWO_LEVER
    return {"piles": [(-HALF_PILES, 0.0), (HALF_PILES, 0.0)], "points": [(x, y) for x in (-HALF_A, HALF_A) for y in (-HALF_B, HALF_B)],
            "lever": TWO_LEVER, "P": TWO_FORCE, "bottom_tie": along, "top_ties": across, "strut": strut}


def mesh() -> dict[str, Any]:
    """Las barras y (segunda capa de la malla superior: su centro queda a recubrimiento + 1.5·db)."""
    usable = MESH["lx"] - 2 * MESH["cover"] - MESH["db"]
    count = int(usable // MESH["spacing"]) + 1
    positions = [(k - (count - 1) / 2) * MESH["spacing"] for k in range(count)]
    lever = MESH["h"] - 2 * MESH["node"]
    deeper = MESH["cover"] + 1.5 * MESH["db"] - MESH["node"]
    needs = [area * lever / (lever - deeper) for *_, area in MESH_TIES]
    own = [[x for x in positions if abs(x - at) <= MESH["width"] / 2] for _, at, _, _ in MESH_TIES]
    loads = []
    for i in range(len(MESH_TIES)):
        shares = [(own[j], needs[j] / len(own[j])) for j in range(len(MESH_TIES)) if MESH_TIES[j][0] == MESH_TIES[i][0]]
        loads.append(max(sum(each for bars, each in shares if x in bars) for x in own[i]))
    return {**MESH, "ties": MESH_TIES, "positions": positions, "counts": [len(bars) for bars in own], "required": needs, "loads": loads}


def _area(a: Point, b: Point, c: Point) -> float:
    return ((b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])) / 2


def solve(case: tuple[list[Point], Point, float, float]) -> dict[str, Any]:
    piles, load, lever, force = case
    whole = _area(*piles)
    reactions = [force * _area(*(load if j == i else piles[j] for j in range(3))) / whole for i in range(3)]
    ties: dict[tuple[int, int], list[float]] = {pair: [] for pair in combinations(range(3), 2)}
    struts = []
    for i, (x, y) in enumerate(piles):
        out = (x - load[0], y - load[1])
        struts.append(reactions[i] * math.hypot(*out, lever) / lever)
        push = (reactions[i] * out[0] / lever, reactions[i] * out[1] / lever)
        j, k = (other for other in range(3) if other != i)
        units = []
        for other in (j, k):
            length = math.dist(piles[i], piles[other])
            units.append(((piles[other][0] - x) / length, (piles[other][1] - y) / length))
        (ax, ay), (bx, by) = units
        det = ax * by - ay * bx
        first, second = (-push[0] * by + push[1] * bx) / det, (-ax * push[1] + ay * push[0]) / det
        ties[min(i, j), max(i, j)].append(first)
        ties[min(i, k), max(i, k)].append(second)
    assert all(abs(a - b) <= 1e-9 * force for a, b in ties.values())
    volume = (sum(tie[0] * math.dist(piles[a], piles[b]) for (a, b), tie in ties.items()) / SIGMA_T
              + sum(strut * math.hypot(x - load[0], y - load[1], lever) for strut, (x, y) in zip(struts, piles, strict=True)) / SIGMA_C)
    return {"piles": piles, "load": load, "lever": lever, "P": force, "reactions": reactions,
            "ties": [[a, b, tie[0]] for (a, b), tie in ties.items()], "struts": struts, "volume": volume}


if __name__ == "__main__":
    cases = {name: solve(case) for name, case in CASES.items()}
    closed = CASES["equilatero"][3] * SIDE / (9 * CASES["equilatero"][2])
    assert all(abs(tie[2] - closed) <= 1e-9 * closed for tie in cases["equilatero"]["ties"])
    out = Path(__file__).parent / "mechanics" / "stm_steel_lines.json"
    out.write_text(json.dumps({"sigma_t": SIGMA_T, "sigma_c": SIGMA_C, "cases": cases, "two_piles": two_piles(), "mesh": mesh()},
                              ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    for name, case in cases.items():
        print(name, [round(r / 1e3, 1) for r in case["reactions"]], [round(tie[2] / 1e3, 1) for tie in case["ties"]])
    print({k: v for k, v in mesh().items() if k in {"positions", "counts", "required", "loads"}})
    print(two_piles())
