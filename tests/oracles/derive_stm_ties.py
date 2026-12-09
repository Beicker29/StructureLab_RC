"""Oráculo de la selección de las barras de los tirantes del STM (fase F6a, D-194), sin el paquete: búsqueda por fuerza
bruta con el catálogo copiado de data/rebar.csv, y escribe tests/oracles/mechanics/stm_ties.json.

Reglas (aprobadas por el usuario en el plan de F6a):
- con una designación d, cada tirante lleva n = máx(n_mín, ⌈Ats,req/Ab⌉) barras, que caben en una capa a lo ancho del
  espesor si n·db + (n − 1)·s_libre ≤ t − 2·recubrimiento lateral;
- designación común: la que cabe en todos los tirantes; entre varias, la de menor volumen Σ n·Ab·ℓ (empate: el menor
  diámetro);
- sin designación común, cada tirante toma su menor área n·Ab entre las que caben (empate: menos barras, luego el menor
  diámetro);
- un tirante sin ninguna designación que quepa no cabe: se reporta con la mayor designación permitida y el mayor número
  de barras que entra en una capa (al menos una), y falla.

    python tests/oracles/derive_stm_ties.py
"""

import json
import math
from pathlib import Path
from typing import Any

OUT = Path(__file__).parent / "mechanics" / "stm_ties.json"
CATALOG = {"#4": (12.7, 129.0), "#5": (15.9, 199.0), "#6": (19.1, 284.0), "#7": (22.2, 387.0), "#8": (25.4, 510.0)}

CASES: list[dict] = [
    {"id": "comun-por-volumen", "required": [705.0, 250.0], "lengths": [2200.0, 1000.0], "thickness": 300.0,
     "bars": ["#5", "#6", "#8"], "min_count": 2, "side_cover": 50.0, "clear_spacing": 50.0},
    {"id": "uno-no-cabe", "required": [1500.0, 150.0], "lengths": [2000.0, 800.0], "thickness": 200.0,
     "bars": ["#5", "#6", "#8"], "min_count": 2, "side_cover": 50.0, "clear_spacing": 50.0},
    {"id": "minimo-tres", "required": [300.0, 900.0, 100.0], "lengths": [1500.0, 2500.0, 600.0], "thickness": 400.0,
     "bars": ["#4", "#6", "#7"], "min_count": 3, "side_cover": 40.0, "clear_spacing": 40.0},
]


def _count(required: float, area: float, minimum: int) -> int:
    return max(minimum, math.ceil(required / area - 1e-12))


def _fits(count: int, diameter: float, case: dict) -> bool:
    width = case["thickness"] - 2 * case["side_cover"]
    return count * diameter + (count - 1) * case["clear_spacing"] <= width + 1e-9


def select(case: dict) -> dict:
    options = sorted(case["bars"], key=lambda d: CATALOG[d][0])
    commons = []
    for d in options:
        diameter, area = CATALOG[d]
        counts = [_count(r, area, case["min_count"]) for r in case["required"]]
        if all(_fits(n, diameter, case) for n in counts):
            volume = sum(n * area * length for n, length in zip(counts, case["lengths"], strict=True))
            commons.append((volume, diameter, d, counts))
    if commons:
        _, _, d, counts = min(commons)
        return {"common": d, "choices": [[d, n, True] for n in counts]}
    choices = []
    for r in case["required"]:
        best = None
        for d in options:
            diameter, area = CATALOG[d]
            n = _count(r, area, case["min_count"])
            if _fits(n, diameter, case):
                key = (n * area, n, diameter)
                if best is None or key < best[0]:
                    best = (key, d, n)
        if best is not None:
            choices.append([best[1], best[2], True])
            continue
        largest = options[-1]
        diameter = CATALOG[largest][0]
        width = case["thickness"] - 2 * case["side_cover"]
        most = max(1, math.floor((width + case["clear_spacing"]) / (diameter + case["clear_spacing"]) + 1e-9))
        choices.append([largest, most, False])
    return {"common": None, "choices": choices}


def main() -> None:
    description = ("Selección de barras de tirantes (D-194): designación común por volumen, menor área por tirante y tirantes que "
                   "no caben en una capa.")
    data: dict[str, Any] = {"description": description,
                            "catalog": {d: {"diameter_mm": v[0], "area_mm2": v[1]} for d, v in CATALOG.items()},
                            "cases": [{**case, **select(case)} for case in CASES]}
    OUT.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"escrito {OUT}")
    for case in data["cases"]:
        print(case["id"], case["common"], case["choices"])


if __name__ == "__main__":
    main()
