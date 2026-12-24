"""Oráculo de la malla de refuerzo distribuido que propone una región de bielas y tirantes en 2D (D-219). No importa el paquete.

Malla ortogonal (0° y 90°) igual en las dos direcciones, con un plano por cara lateral y planos interiores si quedan a más de
600 mm (ACI 23.5.2(e)). Por dirección, ρ = n·Ab/(t·s):

- ACI 318-25: ρ ≥ 0.0025 (Tabla 23.5.1(a)), s ≤ 300 mm (23.5.2(b)).
- NSR-10: Σ ρi·sen αi ≥ 0.003 (C-A-4) para cualquier biela; con las dos capas iguales, ρ·(sen α + cos α) es mínimo en α = 0:
  ρ ≥ 0.003. s ≤ 300 mm, el tope de C.11.7.4.

Entre las barras permitidas y s = 300, 275, …, 100 mm, la de menor acero (Ab/s); a igual acero, la mayor separación. Si con esos
planos ninguna alcanza, uno más.

    python tests/oracles/derive_stm_mesh.py
"""

import json
import math
from pathlib import Path
from typing import Any

BARS = {"#3": (9.5, 71.0), "#4": (12.7, 129.0), "#5": (15.9, 199.0)}
RATIO = {"aci-318-25": 0.0025, "nsr-10": 0.003}
CASES = [(200.0, 40.0, ["#3", "#4", "#5"]), (300.0, 50.0, ["#3", "#4", "#5"]), (450.0, 50.0, ["#4", "#5"]),
         (600.0, 50.0, ["#3", "#4", "#5"]), (900.0, 75.0, ["#3", "#4", "#5"]), (2000.0, 75.0, ["#3", "#4"])]


def choose(profile: str, thickness: float, cover: float, names: list[str]) -> dict[str, Any]:
    for extra in range(20):
        found = []
        for name in names:
            db, area = BARS[name]
            room = thickness - 2 * cover - db
            planes = max(2, 1 + (math.ceil(room / 600.0) if profile == "aci-318-25" else 1)) + extra
            for step in range(9):
                spacing = 300.0 - 25.0 * step
                ratio = planes * area / (thickness * spacing)
                if ratio >= RATIO[profile]:
                    found.append((planes * area / spacing, -spacing, name, planes, room / (planes - 1), ratio))
        if found:
            _, spacing, name, planes, gap, ratio = min(found)
            return {"designation": name, "spacing": -spacing, "planes": planes, "plane_spacing": gap, "ratio": ratio}
    raise ValueError("sin malla")


def main() -> None:
    data = [{"profile": profile, "thickness": t, "side_cover": cover, "bars": names, "expected": choose(profile, t, cover, names)}
            for profile in RATIO for t, cover, names in CASES]
    path = Path(__file__).parent / "mechanics" / "stm_mesh.json"
    path.write_text(json.dumps(data, indent=1, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    for item in data:
        print(item["profile"], item["thickness"], item["expected"])


if __name__ == "__main__":
    main()
