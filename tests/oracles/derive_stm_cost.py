"""Oráculo del costo de una región de bielas y tirantes en 2D (D-228), sin el paquete: escribe
tests/oracles/mechanics/stm_cost.json.

La viga de gran altura de 3000 × 1500 × 300 mm (tests/stm_cases.py) con 2 barras #8 en su tirante y la malla #4 cada
200 mm a 0° y 90° en 2 planos, todo con ganchos de 90° (ACI 318-25, Tabla 25.3.1). Se cuenta a mano:

- longitud de corte (D-147, D-196): de cara a cara menos el recubrimiento (50 mm), más los dos ganchos;
- líneas de la malla: floor((lado − 2·50 − db)/200) + 1, por 2 planos;
- acero = Σ cantidad · longitud · peso por metro, sin redondear; concreto = 3.0 · 1.5 · 0.3 m³;
- costo = concreto · precio por m³ + acero · precio por kg; el de N unidades, N veces.

    python tests/oracles/derive_stm_cost.py
"""

import json
import math
from pathlib import Path
from typing import Any

OUT = Path(__file__).parent / "mechanics" / "stm_cost.json"
WIDTH, HEIGHT, THICKNESS = 3000.0, 1500.0, 300.0  # mm
COVER, SPACING, PLANES = 50.0, 200.0, 2
BARS = {"#4": (12.7, 0.994), "#8": (25.4, 3.973)}  # db (mm) y peso (kg/m)
PRICE_M3, PRICE_KG = 650000.0, 5200.0
UNITS = 2


def cut_length(side: float, db: float) -> float:
    hook = math.ceil((12 * db + math.pi * (6 * db + 0.5 * db) / 8) / 50 - 1e-9) * 50
    return side - 2 * COVER + 2 * hook


def lines(side: float, db: float) -> int:
    return math.floor((side - 2 * COVER - db) / SPACING + 1e-9) + 1


def main() -> None:
    db4, w4 = BARS["#4"]
    db8, w8 = BARS["#8"]
    groups = [
        {"designation": "#8", "count": 2, "cut_length": cut_length(WIDTH, db8), "mass_kg_m": w8},
        {"designation": "#4", "count": PLANES * lines(HEIGHT, db4), "cut_length": cut_length(WIDTH, db4), "mass_kg_m": w4},
        {"designation": "#4", "count": PLANES * lines(WIDTH, db4), "cut_length": cut_length(HEIGHT, db4), "mass_kg_m": w4},
    ]
    steel = sum(g["count"] * g["cut_length"] / 1000 * g["mass_kg_m"] for g in groups)  # type: ignore[operator]
    concrete = WIDTH * HEIGHT * THICKNESS / 1e9
    unit = {"concrete": concrete * PRICE_M3, "steel": steel * PRICE_KG, "total": concrete * PRICE_M3 + steel * PRICE_KG}
    data: dict[str, Any] = {
        "description": "Costo de la viga de gran altura con 2#8 en el tirante y malla #4 cada 200 mm (D-228).",
        "prices": {"concrete_per_m3": {"28": PRICE_M3}, "steel_per_kg": PRICE_KG}, "units": UNITS, "groups": groups,
        "concrete_m3": concrete, "steel_kg": steel, "cost": unit, "total_cost": {name: UNITS * value for name, value in unit.items()},
    }
    OUT.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"escrito {OUT}: {steel:.3f} kg, {concrete:.3f} m³, costo {unit}")


if __name__ == "__main__":
    main()
