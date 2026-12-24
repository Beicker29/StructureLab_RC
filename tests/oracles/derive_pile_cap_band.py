"""Oráculo de la franja central de un cabezal rectangular con franjas de STM (D-217). No importa el paquete.

Base de lx × ly con ly < lx: las barras y (dirección corta) se reparten a lo largo de X y la franja central mide ly, centrada en
la columna (ACI 13.3.3.3, NSR-10 C.15.4.4.2). Cada franja del STM aporta As·cos²θ a la dirección corta (D-201): cuenta en la
franja central solo si toda su huella en X cae dentro de ella, y fuera solo si toda cae fuera; la que la cruza no cuenta en
ninguna de las dos. Las barras de la malla que quedan en el ancho de una franja del STM paralela a ellas no se ponen (D-201), ni
dentro ni fuera. Si entre la franja central y el borde no cabe ninguna barra, todo el acero de la dirección cuenta en ella
(D-142).

    python tests/oracles/derive_pile_cap_band.py
"""

import json
import math
from pathlib import Path
from typing import Any

AREA = {"#5": 199.0, "#6": 284.0, "#7": 387.0}
DB = {"#5": 15.9, "#6": 19.1, "#7": 22.2}
LY, COVER, WIDTH = 2000.0, 75.0, 300.0

# franjas del STM: (x inicial, y inicial, x final, y final, barra, número)
INSIDE = (0.0, -900.0, 0.0, 900.0, "#7", 4)
CROSSING = [(sign * 1000.0, -900.0, sign * 1000.0, 900.0, "#7", 2) for sign in (-1.0, 1.0)]
OUTSIDE = [(sign * 1160.0, -900.0, sign * 1160.0, 900.0, "#7", 2) for sign in (-1.0, 1.0)]
SKEW_INSIDE = (-600.0, -900.0, 600.0, 900.0, "#6", 5)
SKEW_CROSSING = (-1200.0, -900.0, 1200.0, 900.0, "#6", 5)
LONG = (-1200.0, 600.0, 1200.0, 600.0, "#7", 3)  # paralela al lado largo: no aporta a la dirección corta
CASES: dict[str, tuple[float, str, float, float | None, list[tuple[Any, ...]]]] = {
    "sin franjas": (2700.0, "#5", 200.0, None, []),
    "franja dentro": (2700.0, "#5", 200.0, None, [INSIDE, LONG]),
    "franjas en el borde de la central": (2700.0, "#5", 200.0, None, [INSIDE, *CROSSING]),
    "franjas fuera": (2700.0, "#5", 150.0, None, [INSIDE, *OUTSIDE]),
    "oblicuas": (2700.0, "#6", 200.0, None, [SKEW_INSIDE, SKEW_CROSSING]),
    "malla con dos separaciones": (2700.0, "#5", 175.0, 125.0, [INSIDE, *CROSSING]),
    "la central cubre el ancho": (2100.0, "#5", 200.0, None, [INSIDE, SKEW_INSIDE]),
}


def mesh(lx: float, bar: str, spacing: float, band_spacing: float | None) -> list[float]:
    half = lx / 2 - COVER - DB[bar] / 2

    def uniform(limit: float, step: float) -> list[float]:
        count = math.floor(2 * limit / step + 1e-6) + 1
        return [(i - (count - 1) / 2) * step for i in range(count)]

    if band_spacing is None:
        return uniform(half, spacing)
    inner = uniform(min(LY / 2, half), band_spacing)
    side = [inner[-1] + spacing * i for i in range(1, 100) if inner[-1] + spacing * i <= half + 1e-6]
    return [-x for x in side] + inner + side


def case(lx: float, bar: str, spacing: float, band_spacing: float | None, strips: list[tuple[Any, ...]]) -> dict[str, Any]:
    positions = mesh(lx, bar, spacing, band_spacing)
    band = LY / 2
    inside = outside = total = 0.0
    for x in positions:
        if any(x0 == x1 and abs(x - x0) <= WIDTH / 2 + 1e-6 for x0, _, x1, _, _, _ in strips):
            continue
        total += AREA[bar]
        if abs(x) <= band + 1e-6:
            inside += AREA[bar]
        else:
            outside += AREA[bar]
    for x0, y0, x1, y1, name, number in strips:
        length = math.hypot(x1 - x0, y1 - y0)
        area = number * AREA[name] * ((y1 - y0) / length) ** 2
        half = WIDTH / 2 * abs(y1 - y0) / length  # la huella en X de medio ancho de la franja
        low, high = min(x0, x1) - half, max(x0, x1) + half
        total += area
        if low >= -band - 1e-6 and high <= band + 1e-6:
            inside += area
        elif low >= band - 1e-6 or high <= -band + 1e-6:
            outside += area
    fills = lx / 2 - COVER - DB[bar] / 2 <= band
    return {"lx": lx, "mesh": bar, "spacing": spacing, "band_spacing": band_spacing, "strips": strips, "total": total,
            "inside": total if fills else inside, "outside": None if fills else outside, "gamma": 2 / (lx / LY + 1)}


def main() -> None:
    data = {"ly": LY, "cover": COVER, "width": WIDTH, "cases": {name: case(*given) for name, given in CASES.items()}}
    path = Path(__file__).parent / "mechanics" / "pile_cap_band.json"
    path.write_text(json.dumps(data, indent=1, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    for name, item in data["cases"].items():  # type: ignore[attr-defined]
        print(name, item["total"], item["inside"], item["outside"])


if __name__ == "__main__":
    main()
