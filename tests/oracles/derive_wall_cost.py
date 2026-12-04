"""Oráculo del costo del diseño del muro en voladizo (D-180, control 7): volumen de concreto y peso estimado del acero por
metro de muro, sin el paquete. Se calcula en metros y kilogramos, con las masas de las barras del catálogo copiadas
aquí (data/rebar.csv), y escribe tests/oracles/mechanics/wall_cost.json.

Cantidades por metro de muro (D-127: barras rectas, sin ganchos ni traslapos):
- concreto: la pantalla (espesor × altura) más la base (ancho × espesor), con ancho = puntera + pantalla + talón;
- verticales de cada cara de la pantalla: 1/s barras por metro, del fondo de la base menos el recubrimiento hasta la
  corona (altura de la pantalla + espesor de la base − recubrimiento de la base);
- horizontales: dos caras, altura de la pantalla / s barras de 1 m;
- transversales superiores e inferiores de la base: 1/s barras por metro, del ancho menos dos recubrimientos;
- longitudinales: dos caras, ⌊(ancho − 2 recubrimientos)/s⌋ + 1 barras de 1 m.
El costo es concreto × precio por m³ más acero × precio por kg.

    python tests/oracles/derive_wall_cost.py
"""

import json
import math
from pathlib import Path

OUT = Path(__file__).parent / "mechanics" / "wall_cost.json"
MASS = {"#4": 0.994, "#5": 1.552, "#6": 2.235, "#7": 3.042}  # kg/m
PRICES = {"concrete_per_m3": 480000.0, "steel_per_kg": 5200.0}

CASES = [
    {"id": "manual", "stem_height_mm": 4876.8, "toe_mm": 600.0, "heel_mm": 1800.0, "stem_thickness_mm": 300.0,
     "base_thickness_mm": 400.0, "base_cover_mm": 76.2,
     "bars": {"back": ["#6", 150.0], "front": ["#4", 450.0], "horizontal": ["#4", 450.0], "top": ["#5", 175.0],
              "bottom": ["#5", 275.0], "longitudinal": ["#5", 450.0]}},
    {"id": "sin-puntera", "stem_height_mm": 3000.0, "toe_mm": 0.0, "heel_mm": 1600.0, "stem_thickness_mm": 250.0,
     "base_thickness_mm": 450.0, "base_cover_mm": 75.0,
     "bars": {"back": ["#5", 200.0], "front": ["#4", 400.0], "horizontal": ["#4", 300.0], "top": ["#6", 250.0],
              "bottom": ["#4", 300.0], "longitudinal": ["#4", 350.0]}},
    {"id": "alto", "stem_height_mm": 6500.0, "toe_mm": 1200.0, "heel_mm": 3000.0, "stem_thickness_mm": 450.0,
     "base_thickness_mm": 700.0, "base_cover_mm": 75.0,
     "bars": {"back": ["#7", 125.0], "front": ["#5", 375.0], "horizontal": ["#5", 300.0], "top": ["#7", 150.0],
              "bottom": ["#6", 200.0], "longitudinal": ["#5", 300.0]}},
]


def _quantities(case: dict) -> dict:
    m = 1e-3  # m por mm
    height, t, hb, cover = (case[key] * m for key in ("stem_height_mm", "stem_thickness_mm", "base_thickness_mm", "base_cover_mm"))
    width = (case["toe_mm"] + case["stem_thickness_mm"] + case["heel_mm"]) * m
    bars = {piece: (MASS[name], spacing * m) for piece, (name, spacing) in case["bars"].items()}
    vertical = height + hb - cover
    across = width - 2 * cover
    steel = {
        "back": bars["back"][0] * vertical / bars["back"][1],
        "front": bars["front"][0] * vertical / bars["front"][1],
        "horizontal": 2 * bars["horizontal"][0] * height / bars["horizontal"][1],
        "top": bars["top"][0] * across / bars["top"][1],
        "bottom": bars["bottom"][0] * across / bars["bottom"][1],
        "longitudinal": 2 * bars["longitudinal"][0] * (math.floor(across / bars["longitudinal"][1] + 1e-9) + 1),
    }
    concrete = t * height + width * hb
    total = sum(steel.values())
    return {"concrete_m3_per_m": concrete, "steel_kg_per_m": total, "steel_by_piece": steel,
            "cost_per_m": concrete * PRICES["concrete_per_m3"] + total * PRICES["steel_per_kg"]}


def main() -> None:
    data = {"description": "Costo del diseño del muro en voladizo (D-180): derive_wall_cost.py, sin el paquete. m³ y kg por "
                           "metro de muro.",
            "tolerance_rel": 1e-9, "prices": PRICES,
            "cases": [{**case, "expected": _quantities(case)} for case in CASES]}
    OUT.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"escrito {OUT}")


if __name__ == "__main__":
    main()
