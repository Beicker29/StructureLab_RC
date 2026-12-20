"""Oráculo del costo de una candidata del diseño de cabezales con el STM (fase F8b, D-209), sin el paquete: escribe
tests/oracles/aci_318_25/derived_pile_cap_stm_cost.json.

Candidata: CP1 de diseno_cabezal_columna (ACI 318-25), arreglo «malla 2 x 1» (dos pilotes a la separación L = 1200 mm, con
el borde E = 500 mm: planta (L + 2E) × 2E), h = 900 mm y f'c = 28 MPa, sin pedestal.

- Concreto: lx·ly·h/10⁹ m³ (rectángulo, sin recortes ni pedestal).
- Acero: Σ cantidad·largo de corte/1000·masa nominal (kg/m) de las filas de la cartilla del armado que propone el STM
  para esa candidata (D-201, D-203). Las filas se transcriben de su corrida (2026-12-20; marca, barra, cantidad y largo en
  mm); las masas son las nominales de ASTM A615 (#5: 1.552 kg/m, #7: 3.042 kg/m).
- Pilotes: n·precio por pilote.
- Costo: concreto·precio(f'c) + acero·precio por kg + pilotes (D-141, D-209).

    python tests/oracles/derive_pile_cap_stm_cost.py
"""

import json
from pathlib import Path

OUT = Path(__file__).parent / "aci_318_25" / "derived_pile_cap_stm_cost.json"
SPACING, EDGE, H, FC = 1200.0, 500.0, 900.0, 28.0
PRICES = {"concrete": 747582.0, "steel": 4385.0, "pile": 9500000.0}  # f'c = 28 MPa; los del ejemplo
MASS = {"#5": 1.552, "#7": 3.042}  # kg/m, ASTM A615
ROWS: list[tuple[str, int, float]] = [  # (barra, cantidad, largo de corte en mm), marcas CP1-01 a CP1-08
    ("#5", 13, 2550.0), ("#5", 35, 1350.0), ("#7", 15, 2050.0), ("#5", 6, 2120.0),
    ("#5", 14, 2090.0), ("#5", 2, 1270.0), ("#5", 8, 850.0), ("#5", 22, 1450.0),
]


def main() -> None:
    lx, ly = SPACING + 2 * EDGE, 2 * EDGE
    concrete = lx * ly * H / 1e9
    steel = sum(count * length / 1000 * MASS[bar] for bar, count, length in ROWS)
    piles = 2 * PRICES["pile"]
    cost = concrete * PRICES["concrete"] + steel * PRICES["steel"] + piles
    data = {"case": {"design": {}, "piles": 2, "arrangement": "malla 2 x 1", "fc": FC, "h": H, "rows": [list(row) for row in ROWS]},
            "lx": lx, "ly": ly, "concrete_m3": concrete, "steel_kg": steel, "piles_cost": piles, "cost": cost}
    OUT.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    print(f"escrito {OUT}: concreto {concrete:.4f} m3, acero {steel:.3f} kg, costo {cost:.2f}")


if __name__ == "__main__":
    main()
