"""Oráculo del diseño del refuerzo del cabezal por el STM (fase F7d, D-201), sin el paquete: escribe
tests/oracles/mechanics/pile_cap_stm_design.json.

- Mecánica: (a) la pirámide de 4 apoyos con la carga arriba: los tirantes de borde (en x e y) y los diagonales cruzados
  dan el mismo volumen (8·R·a²/h); con la preferencia por los ejes x e y, el LP elige los de borde. (b) Un nudo colgado
  bajo otro, que solo se sostiene con un tirante vertical: sin zona de acero vertical el LP es infactible.
- Cabezal de 4 pilotes (2000 × 2000 × 900, pilotes a ±600, columna 500, D = 1800 y L = 700 kN, concreto 24 kN/m³, mala
  ubicación 75 mm): R = N/4 + ΔR, con ΔR = N·t·|K⁺·(dx, dy)| = N·t·√2·a/(4a²) (D-138); el tirante de borde está entre
  R·(a − c/4)/z (la biela desde el punto a c/4 del eje de la columna) y R·a/z (desde el eje).
- Malla de fondo (sin demanda de flexión en la franja de 1 m): As = mín(As,mín, ρt·b·h) de cap_rules (D-140), con
  As,mín = máx(0.25√f'c, 1.4)·b·d/fy y ρt = 0.0018 (fy = 420), y la separación máxima de 450 mm.
- Triángulo de 3 pilotes: los tirantes por los lados, a 0°, 60° y 120°.
- Wood–Armer (hipótesis citada): As·cos²θ.

    python tests/oracles/derive_pile_cap_stm_design.py
"""

import json
import math
from pathlib import Path
from typing import Any

OUT = Path(__file__).parent / "mechanics" / "pile_cap_stm_design.json"


def main() -> None:
    a, h = 1000.0, 1500.0
    nodes = [[-a, -a, 0.0], [a, -a, 0.0], [a, a, 0.0], [-a, a, 0.0], [0.0, 0.0, h], [0.0, 0.0, -h]]
    bars = [[0, 4], [1, 4], [2, 4], [3, 4], [0, 1], [1, 2], [2, 3], [3, 0], [0, 2], [1, 3], [4, 5]]
    load = 4000.0
    mechanics = {"nodes": nodes, "bars": bars,
                 "loads": {"4": [0.0, 0.0, -load], **{str(k): [0.0, 0.0, load / 4] for k in range(4)}},
                 "restraints": {"0": [True, True, True], "1": [False, True, True], "3": [False, False, True]},
                 "preferred_ties": [4, 5, 6, 7], "volume_ties": 8 * (load / 4) * a * a / h,
                 "hanging": {"loads": {"5": [0.0, 0.0, -load], "4": [0.0, 0.0, load]}, "vertical_bar": 10}}
    fc, fy, b = 28.0, 420.0, 1000.0
    cap_h, cover, db7 = 900.0, 150.0, 22.2
    weight = 1.2 * 2.0 * 2.0 * 0.9 * 24.0
    n = 1.2 * 1800.0 + 1.6 * 700.0 + weight
    pile_a, t, column = 600.0, 75.0, 500.0
    reaction = n / 4 + n * t * math.sqrt(2) * pile_a / (4 * pile_a * pile_a)
    d = cap_h - cover - db7  # orden de magnitud: la d exacta depende de la barra elegida
    as_min = max(0.25 * math.sqrt(fc), 1.4) * b * d / fy
    shrinkage = 0.0018 * b * cap_h
    data: dict[str, Any] = {
        "description": "Diseño del refuerzo del cabezal por el STM (D-201): mecánica, 4 pilotes, malla de fondo, triángulo y cos².",
        "mechanics": mechanics,
        "four": {"R": reaction * 1e3, "a": pile_a, "min_ratio": (pile_a - column / 4) / pile_a - 0.02,
                 "mesh": {"as_min_per_m": min(as_min, shrinkage), "max_spacing": 450.0}},
        "triangle": {"angles": [0, 60, 120]},
        "cos2": {"area": 1000.0, "theta": 30.0, "effective": 1000.0 * math.cos(math.radians(30.0)) ** 2},
    }
    OUT.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"escrito {OUT}")
    print(json.dumps({k: v for k, v in data.items() if k != "mechanics"}, indent=1))


if __name__ == "__main__":
    main()
