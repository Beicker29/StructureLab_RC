"""Oráculo del STM de los cabezales (fase F7c, D-200), sin el paquete: escribe tests/oracles/mechanics/pile_cap_stm.json.

Cabezal CP1 del ejemplo congelado `cabezal_columna.json` (2000 × 2000 × 900 mm, malla inferior #7 a 150 mm con x
primero, recubrimiento lateral 75 mm, malla sobre la cabeza de los pilotes a 150 mm, cuatro pilotes circulares de 400 mm
a ±600 mm con 75 mm de empotramiento, columna de 500 × 500 mm al centro):

- d de cada dirección de la malla inferior y su promedio (el de shear.cap_strength); el brazo del modelo 2d − h
  (hipótesis del módulo: los nudos inferiores en el centroide de la malla y los superiores a la misma distancia de la
  cara superior; MNL-17 E5 usa 29.5 in donde esto da 29 in);
- ACI 23.4.4 en una dirección: φ·0.42·tanθ·λ·λs·√f'c·bw·d, con λs = √(2/(1 + d/250)) ≤ 1 (23.4.4.1(b), sin la malla
  de 23.5) y tanθ = brazo/(distancia horizontal de la columna al pilote) en el plano de la dirección (decisión del
  usuario); φ = 0.75 (Tabla 21.2.1(g));
- NSR-10 C.15.5.3: el STM se permite si ningún pilote está a más de 2·(h − empotramiento) del eje de la columna;
- la franja del tirante: las barras de la malla de su dirección cuyo eje cae dentro del ancho del pilote, centrado en
  la línea del tirante (MNL-17 E5, Step 7; ACI 23.8.1 / NSR C-A.4.2).

    python tests/oracles/derive_pile_cap_stm.py
"""

import json
import math
from pathlib import Path
from typing import Any

OUT = Path(__file__).parent / "mechanics" / "pile_cap_stm.json"
DB7 = 22.2  # mm, #7 de data/rebar.csv
H, LX, LY, COVER, BOTTOM_COVER, SPACING = 900.0, 2000.0, 2000.0, 75.0, 150.0, 150.0
PILE, EMBEDMENT, OFFSET = 400.0, 75.0, 600.0
FC, PHI, LAMBDA = 28.0, 0.75, 1.0


def positions(low: float, high: float, spacing: float) -> list[float]:
    count = math.floor((high - low) / spacing + 1e-9) + 1
    offset = (high - low - (count - 1) * spacing) / 2
    return [low + offset + i * spacing for i in range(count)]


def main() -> None:
    d_x = H - (BOTTOM_COVER + DB7 / 2)
    d_y = H - (BOTTOM_COVER + DB7 + DB7 / 2)
    d = (d_x + d_y) / 2
    lever = 2 * d - H
    tan = lever / OFFSET
    lam_s = min(math.sqrt(2 / (1 + d / 250.0)), 1.0)
    capacity = PHI * 0.42 * tan * LAMBDA * lam_s * math.sqrt(FC) * LY * d
    bars = positions(-LY / 2 + COVER + DB7 / 2, LY / 2 - COVER - DB7 / 2, SPACING)
    band = [y for y in bars if abs(y - (-OFFSET)) <= PILE / 2 + 1e-9]
    depth = H - EMBEDMENT
    permitted = [{"offset": OFFSET * math.sqrt(2), "depth": depth, "permitted": OFFSET * math.sqrt(2) <= 2 * depth},
                 {"offset": 1300.0 * math.sqrt(2), "depth": depth, "permitted": 1300.0 * math.sqrt(2) <= 2 * depth}]
    data: dict[str, Any] = {
        "description": "STM de cabezales (D-200): d, brazo 2d − h, 23.4.4 en una dirección, C.15.5.3 y la franja del tirante.",
        "cap": {"h": H, "d_x": d_x, "d_y": d_y, "d": d, "lever": lever, "bottom": H - d, "top": d},
        "diagonal_tension": {"tan_theta": tan, "lambda_s": lam_s, "bw": LY, "phi_vlim": capacity},
        "permitted": permitted,
        "band": {"line": -OFFSET, "width": PILE, "bars": band, "count": len(band), "all": bars},
    }
    OUT.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"escrito {OUT}")
    print(json.dumps(data, indent=1))


if __name__ == "__main__":
    main()
