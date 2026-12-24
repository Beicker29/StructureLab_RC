"""Oráculo de la malla lateral del cabezal con los pilotes en una fila (D-229), sin el paquete: escribe
tests/oracles/mechanics/pile_cap_side_mesh.json.

- Malla ortogonal, igual en las dos direcciones (ACI 318-25, Tabla 23.5.1(a) y 23.5.2): ρ = n·Ab/(b·s) ≥ 0.0025 con b todo el
  ancho del cabezal; s ≤ 300 mm, de 25 en 25 desde 100; un plano por cara lateral y los interiores que hagan falta para que entre
  planos no haya más de 600 mm. Plano exterior: recubrimiento + la pata de la malla transversal + db/2. De #3, #4 y #5, la de menor
  acero (Ab·n/s); a igual acero, la mayor separación.
- ACI 23.4.4 con la malla: λs = 1 (23.4.4.1(a)); sin ella, λs = √(2/(1 + d/250)) ≤ 1 (23.4.4.1(b)).

    python tests/oracles/derive_pile_cap_side_mesh.py
"""

import json
import math
from pathlib import Path
from typing import Any

OUT = Path(__file__).parent / "mechanics" / "pile_cap_side_mesh.json"
BARS = {"#3": (9.5, 71.0), "#4": (12.7, 129.0), "#5": (15.9, 199.0)}  # db (mm) y Ab (mm²)
COVER = 75.0
CROSS = 15.9  # mm: la malla transversal, #5


def mesh(b: float) -> dict[str, Any]:
    found = []
    for name, (db, area) in BARS.items():
        room = b - 2 * (COVER + CROSS) - db  # entre los ejes de los dos planos exteriores
        planes = max(2, 1 + math.ceil(room / 600.0))
        for step in range(4, 13):
            spacing = 25.0 * step
            if planes * area / (b * spacing) >= 0.0025:
                found.append((planes * area / spacing, -spacing, name, planes, room / (planes - 1)))
    _, minus, name, planes, between = min(found)
    ratio = planes * BARS[name][1] / (b * -minus)
    return {"width": b, "designation": name, "spacing": -minus, "planes": planes, "plane_spacing": between, "ratio": ratio}


def main() -> None:
    depths = [700.0, 950.0, 1100.0, 1350.0]
    data: dict[str, Any] = {
        "description": "Malla lateral de un cabezal con los pilotes en una fila (D-229): malla por ancho y λs.",
        "cover": COVER, "cross_diameter": CROSS, "meshes": [mesh(b) for b in (600.0, 700.0, 800.0, 1000.0)],
        "lambda_s": [{"d": d, "without": min(math.sqrt(2 / (1 + d / 250)), 1.0), "with": 1.0} for d in depths],
    }
    OUT.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"escrito {OUT}")
    for item in data["meshes"]:
        print(item)


if __name__ == "__main__":
    main()
