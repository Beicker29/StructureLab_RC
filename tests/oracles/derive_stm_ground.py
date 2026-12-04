"""Oráculo de la ground structure del módulo STM (fase F1, D-184), sin el paquete: cuenta por fuerza bruta los nudos y las
barras potenciales de mallas regulares en un rectángulo, con y sin un hueco rectangular, y escribe
tests/oracles/mechanics/stm_ground.json.

Reglas (He, Gilbert y Song 2019, sección 3.5; docs/stm/NOTES.md, HGS-1 y HGS-6):
- nudos: los puntos enteros (i, j) de la malla de 0 a ancho y de 0 a alto, sin los del interior estricto del hueco (los
  de su borde sí cuentan);
- barras: todos los pares; sin solapes, solo los de mcd(|Δi|, |Δj|) = 1 (una barra con un nudo intermedio de la malla
  es redundante);
- con hueco, se descartan las barras que pasan por su interior. La prueba es un recorte de Liang–Barsky contra el
  rectángulo abierto: la barra lo cruza si el intervalo del parámetro con los cuatro lados estrictos no es vacío (una
  barra por el borde del hueco no lo cruza).

Valores publicados de HGS-1 (Tabla 1 del artículo): 231 / 861 / 1891 nudos y 16 290 / 225 848 / 1 086 938 barras para
20 × 10, 40 × 20 y 60 × 30 divisiones; aquí se recalculan.

    python tests/oracles/derive_stm_ground.py
"""

import json
import math
from itertools import combinations
from pathlib import Path

OUT = Path(__file__).parent / "mechanics" / "stm_ground.json"

CASES: list[dict] = [
    {"id": "malla-3x3", "width": 2, "height": 2, "hole": None},
    {"id": "hgs1-20x10", "width": 20, "height": 10, "hole": None},
    {"id": "hgs1-40x20", "width": 40, "height": 20, "hole": None},
    {"id": "hgs1-60x30", "width": 60, "height": 30, "hole": None},
    {"id": "hgs6-40x20", "width": 40, "height": 20, "hole": [10, 5, 30, 15]},  # [x0, y0, x1, y1]: ancho/4 … 3·ancho/4
]


def _in_open_hole(x: float, y: float, hole: list[int]) -> bool:
    x0, y0, x1, y1 = hole
    return x0 < x < x1 and y0 < y < y1


def _crosses_open_hole(a: tuple[int, int], b: tuple[int, int], hole: list[int]) -> bool:
    """Liang–Barsky contra el rectángulo abierto: hay un tramo de la barra con x0 < x < x1 e y0 < y < y1."""
    x0, y0, x1, y1 = hole
    low, high = 0.0, 1.0
    for start, delta, lo, hi in ((a[0], b[0] - a[0], x0, x1), (a[1], b[1] - a[1], y0, y1)):
        if delta == 0:
            if not lo < start < hi:
                return False
            continue
        t_lo, t_hi = (lo - start) / delta, (hi - start) / delta
        low, high = max(low, min(t_lo, t_hi)), min(high, max(t_lo, t_hi))
    return high - low > 1e-12


def count(width: int, height: int, hole: list[int] | None) -> dict[str, int]:
    nodes = [(i, j) for j in range(height + 1) for i in range(width + 1) if hole is None or not _in_open_hole(i, j, hole)]
    pairs = unique = 0
    for a, b in combinations(nodes, 2):
        if hole is not None and _crosses_open_hole(a, b, hole):
            continue
        pairs += 1
        if math.gcd(abs(a[0] - b[0]), abs(a[1] - b[1])) == 1:
            unique += 1
    return {"nodes": len(nodes), "bars_with_overlaps": pairs, "bars": unique}


def main() -> None:
    cases = [{**case, **count(case["width"], case["height"], case["hole"])} for case in CASES]
    data = {"description": "Nudos y barras potenciales de mallas regulares de separación 1, sin recubrimiento (cover = 0); "
                           "bars: sin solapes (mcd = 1); bars_with_overlaps: todos los pares válidos.",
            "published_hgs1": {"20x10": [231, 16290], "40x20": [861, 225848], "60x30": [1891, 1086938]},
            "cases": cases}
    OUT.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"escrito {OUT}")
    for case in cases:
        print(case["id"], case["nodes"], case["bars"], case["bars_with_overlaps"])


if __name__ == "__main__":
    main()
