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
  de barras que entra (al menos una), y falla.

Varias capas (D-197, decisiones del usuario): con k = 1..max_layers capas iguales y alineadas de m = ⌈n/k⌉ barras (n
total = k·m), cabe si m cabe a lo ancho (la regla de una capa) y la capa exterior respeta el recubrimiento con el
centroide en `cover` (D-185): cover − (k − 1)/2·(db + s_v) − db/2 ≥ recubrimiento lateral, con s_v = 25 mm (ACI 25.2.2;
NSR C.7.6.2). Por etapas: con límite de una capa, como antes; solo si no cabe, con dos (y así hasta max_layers).

    python tests/oracles/derive_stm_ties.py
"""

import json
import math
from pathlib import Path
from typing import Any

OUT = Path(__file__).parent / "mechanics" / "stm_ties.json"
CATALOG = {"#4": (12.7, 129.0), "#5": (15.9, 199.0), "#6": (19.1, 284.0), "#7": (22.2, 387.0), "#8": (25.4, 510.0)}

LAYER_SPACING = 25.0  # mm, ACI 25.2.2 y NSR C.7.6.2
_ONE = {"cover": 75.0, "max_layers": 2, "layer_spacing": LAYER_SPACING}

CASES: list[dict] = [
    {"id": "comun-por-volumen", "required": [705.0, 250.0], "lengths": [2200.0, 1000.0], "thickness": 300.0,
     "bars": ["#5", "#6", "#8"], "min_count": 2, "side_cover": 50.0, "clear_spacing": 50.0, **_ONE},
    {"id": "uno-no-cabe", "required": [1500.0, 150.0], "lengths": [2000.0, 800.0], "thickness": 200.0,
     "bars": ["#5", "#6", "#8"], "min_count": 2, "side_cover": 50.0, "clear_spacing": 50.0, **_ONE},
    {"id": "minimo-tres", "required": [300.0, 900.0, 100.0], "lengths": [1500.0, 2500.0, 600.0], "thickness": 400.0,
     "bars": ["#4", "#6", "#7"], "min_count": 3, "side_cover": 40.0, "clear_spacing": 40.0, **_ONE},
    # 3 #8 no caben en una capa (156 > 120 mm) pero sí 2 + 2 en dos (90.8 mm; capa exterior a 62.1 ≥ 40 mm)
    {"id": "dos-capas", "required": [1500.0], "lengths": [2000.0], "thickness": 200.0, "bars": ["#6", "#8"], "min_count": 2,
     "side_cover": 40.0, "clear_spacing": 40.0, "cover": 100.0, "max_layers": 2, "layer_spacing": LAYER_SPACING},
    # igual, pero con el centroide a 70 mm la capa exterior queda a 32.1 < 40 mm: no cabe ni en dos
    {"id": "recubrimiento-impide-dos-capas", "required": [1500.0], "lengths": [2000.0], "thickness": 200.0,
     "bars": ["#6", "#8"], "min_count": 2, "side_cover": 40.0, "clear_spacing": 40.0, "cover": 70.0, "max_layers": 2,
     "layer_spacing": LAYER_SPACING},
    # max_layers = 1 reproduce la regla anterior: el caso de dos capas no cabe
    {"id": "una-capa-maxima", "required": [1500.0], "lengths": [2000.0], "thickness": 200.0, "bars": ["#6", "#8"],
     "min_count": 2, "side_cover": 40.0, "clear_spacing": 40.0, "cover": 100.0, "max_layers": 1, "layer_spacing": LAYER_SPACING},
]


def _count(required: float, area: float, minimum: int) -> int:
    return max(minimum, math.ceil(required / area - 1e-12))


def _across(count: int, diameter: float, case: dict) -> bool:
    width = case["thickness"] - 2 * case["side_cover"]
    return count * diameter + (count - 1) * case["clear_spacing"] <= width + 1e-9


def _deep(layers: int, diameter: float, case: dict) -> bool:
    outer = case["cover"] - (layers - 1) / 2 * (diameter + case["layer_spacing"]) - diameter / 2
    return outer >= case["side_cover"] - 1e-9


def _arrange(n: int, diameter: float, case: dict, limit: int) -> tuple[int, int] | None:
    """(capas, barras en total) con el menor número de capas, hasta limit, en que caben n barras, o None."""
    for layers in range(1, limit + 1):
        per = math.ceil(n / layers)
        if _across(per, diameter, case) and _deep(layers, diameter, case):
            return layers, layers * per
    return None


def _common(case: dict, options: list[str], limit: int) -> dict | None:
    commons = []
    for d in options:
        diameter, area = CATALOG[d]
        arranged = [_arrange(_count(r, area, case["min_count"]), diameter, case, limit) for r in case["required"]]
        fitted = [a for a in arranged if a is not None]
        if len(fitted) == len(arranged):
            volume = sum(total * area * length for (_, total), length in zip(fitted, case["lengths"], strict=True))
            commons.append((volume, diameter, d, fitted))
    if not commons:
        return None
    _, _, d, fitted = min(commons)
    return {"common": d, "choices": [[d, total, layers, True] for layers, total in fitted]}


def _each(r: float, case: dict, options: list[str], limit: int) -> list | None:
    best = None
    for d in options:
        diameter, area = CATALOG[d]
        a = _arrange(_count(r, area, case["min_count"]), diameter, case, limit)
        if a is not None:
            key = (a[1] * area, a[1], diameter)
            if best is None or key < best[0]:
                best = (key, d, a)
    return None if best is None else [best[1], best[2][1], best[2][0], True]


def select(case: dict) -> dict:
    """Por etapas (D-197: una capa salvo que no quepa): con límite de capas 1, 2, …, max_layers, primero la designación
    común y después la menor área por tirante si todos caben; si nada cabe ni con max_layers, cada tirante toma su menor
    área y los que no caben se reportan con la mayor designación."""
    options = sorted(case["bars"], key=lambda d: CATALOG[d][0])
    for limit in range(1, case["max_layers"] + 1):
        common = _common(case, options, limit)
        if common is not None:
            return common
        each = [_each(r, case, options, limit) for r in case["required"]]
        if all(choice is not None for choice in each):
            return {"common": None, "choices": each}
    choices = []
    for r in case["required"]:
        choice = _each(r, case, options, case["max_layers"])
        if choice is not None:
            choices.append(choice)
            continue
        largest = options[-1]
        diameter = CATALOG[largest][0]
        width = case["thickness"] - 2 * case["side_cover"]
        most = max(1, math.floor((width + case["clear_spacing"]) / (diameter + case["clear_spacing"]) + 1e-9))
        layers = max((k for k in range(1, case["max_layers"] + 1) if _deep(k, diameter, case)), default=1)
        choices.append([largest, most * layers, layers, False])
    return {"common": None, "choices": choices}


def main() -> None:
    description = ("Selección de barras de tirantes (D-194, D-197): designación común por volumen, menor área por tirante, "
                   "varias capas y tirantes que no caben.")
    data: dict[str, Any] = {"description": description,
                            "catalog": {d: {"diameter_mm": v[0], "area_mm2": v[1]} for d, v in CATALOG.items()},
                            "cases": [{**case, **select(case)} for case in CASES]}
    OUT.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"escrito {OUT}")
    for case in data["cases"]:
        print(case["id"], case["common"], case["choices"])


if __name__ == "__main__":
    main()
