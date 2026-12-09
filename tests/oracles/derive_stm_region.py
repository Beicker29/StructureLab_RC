"""Oráculo de la región de bielas y tirantes de la viga de gran altura de F6a (D-194), sin el paquete: las reacciones de
sus apoyos por estática (viga simplemente apoyada, apoyo fijo en A y rodillo vertical en B) con la combinación mayorada
declarada, y la posición de los puntos proyectados (D-185: cover perpendicular a la cara declarada). Escribe
tests/oracles/mechanics/stm_region.json.

Geometría (mm): 3000 × 1500 × 300; cover 75. Apoyos puntuales en la cara inferior, x = 400 (A, fijo) y x = 2600
(B, rodillo vertical), con 400 mm hasta el borde para anclar los tirantes. Cargas puntuales en la cara superior,
x = 1000 y x = 2000: D = 300 y 200 kN, L = 150 y 100 kN. Combinación U1 = 1.2·D + 1.6·L.

    python tests/oracles/derive_stm_region.py
"""

import json
from pathlib import Path

OUT = Path(__file__).parent / "mechanics" / "stm_region.json"
HEIGHT, COVER = 1500.0, 75.0
SUPPORTS = {"A": 400.0, "B": 2600.0}
LOADS = {"D": {"P1": (1000.0, 300.0), "P2": (2000.0, 200.0)}, "L": {"P1": (1000.0, 150.0), "P2": (2000.0, 100.0)}}
FACTORS = {"D": 1.2, "L": 1.6}


def main() -> None:
    forces: dict[str, list[float]] = {}  # punto → [x, carga hacia abajo en kN]
    for load, factor in FACTORS.items():
        for point, (x, value) in LOADS[load].items():
            forces.setdefault(point, [x, 0.0])[1] += factor * value
    total = sum(value for _, value in forces.values())
    span = SUPPORTS["B"] - SUPPORTS["A"]
    rb = sum(value * (x - SUPPORTS["A"]) for x, value in forces.values()) / span
    ra = total - rb
    data = {"description": "Viga de gran altura de F6a: reacciones verticales (kN, hacia arriba) y horizontales de U1 por "
                           "estática, y los puntos proyectados por el recubrimiento (mm).",
            "combination": "U1", "loads_kN": {point: value for point, (_, value) in forces.items()},
            "reactions_kN": {"A": [0.0, ra], "B": [0.0, rb]},
            "projected": {"A": [[SUPPORTS["A"], 0.0], [SUPPORTS["A"], COVER]], "B": [[SUPPORTS["B"], 0.0], [SUPPORTS["B"], COVER]],
                          "P1": [[1000.0, HEIGHT], [1000.0, HEIGHT - COVER]], "P2": [[2000.0, HEIGHT], [2000.0, HEIGHT - COVER]]}}
    OUT.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"escrito {OUT}: RA = {ra:g} kN, RB = {rb:g} kN")


if __name__ == "__main__":
    main()
