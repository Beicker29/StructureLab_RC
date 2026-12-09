"""Oráculo del despiece del STM (fase F6c, D-196), sin el paquete: escribe tests/oracles/mechanics/stm_detailing.json.

Reglas (aprobadas por el usuario en el plan de F6c):
- desvío de una cadena de tirantes: en cada nudo intermedio, el ángulo entre las direcciones de los dos tramos; se reporta
  el mayor (grados);
- barra de un tirante horizontal de la viga de 3000 mm: de cara a cara menos el recubrimiento lateral (50 mm), A = 2900;
  gancho estándar de 90° del ACI 318-25 (Tabla 25.3.1: D = 6db hasta No. 25, extensión 12db) con la convención de DL-NET
  (D-147): L = extensión + π·(D + 0.5·db)/8 hacia arriba a 50 mm; longitud de corte = A (hacia arriba a 10 mm) + 2·L;
- malla a 0° y 90°: líneas a la separación, centradas en [cara + recubrimiento + db/2, cara opuesta − recubrimiento − db/2]
  (uniform_positions de las zapatas); cada línea se recorta con el contorno y las aberturas y cada tramo de concreto es
  una barra de cara a cara menos el recubrimiento.

    python tests/oracles/derive_stm_detailing.py
"""

import json
import math
from pathlib import Path
from typing import Any

OUT = Path(__file__).parent / "mechanics" / "stm_detailing.json"
CATALOG = {"#4": 12.7, "#5": 15.9, "#6": 19.1, "#8": 25.4}  # db (mm), de data/rebar.csv
SIDE_COVER = 50.0
WIDTH, HEIGHT = 3000.0, 1500.0
OPENING = (1200.0, 500.0, 1800.0, 1000.0)  # x0, y0, x1, y1


def round_up(value: float, step: float) -> float:
    return math.ceil(value / step - 1e-9) * step


def hook90(db: float) -> float:
    bend = 6.0 * db
    return round_up(12.0 * db + math.pi * (bend + 0.5 * db) / 8, 50.0)


def positions(low: float, high: float, spacing: float) -> list[float]:
    count = math.floor((high - low) / spacing + 1e-9) + 1
    offset = (high - low - (count - 1) * spacing) / 2
    return [low + offset + i * spacing for i in range(count)]


def mesh(db: float, spacing: float, opening: bool) -> dict[str, list[list[float]]]:
    """Por dirección, [posición de la línea, inicio, fin] de cada barra (mm)."""
    out: dict[str, list[list[float]]] = {"0": [], "90": []}
    x0, y0, x1, y1 = OPENING
    for y in positions(SIDE_COVER + db / 2, HEIGHT - SIDE_COVER - db / 2, spacing):
        if opening and y0 < y < y1:
            out["0"] += [[y, SIDE_COVER, x0 - SIDE_COVER], [y, x1 + SIDE_COVER, WIDTH - SIDE_COVER]]
        else:
            out["0"].append([y, SIDE_COVER, WIDTH - SIDE_COVER])
    for x in positions(SIDE_COVER + db / 2, WIDTH - SIDE_COVER - db / 2, spacing):
        if opening and x0 < x < x1:
            out["90"] += [[x, SIDE_COVER, y0 - SIDE_COVER], [x, y1 + SIDE_COVER, HEIGHT - SIDE_COVER]]
        else:
            out["90"].append([x, SIDE_COVER, HEIGHT - SIDE_COVER])
    return out


def main() -> None:
    nodes = [[0.0, 100.0], [1000.0, 135.0], [2000.0, 135.0], [3000.0, 100.0]]
    deviation = max(abs(math.degrees(math.atan2(b[1] - a[1], b[0] - a[0]) - math.atan2(c[1] - b[1], c[0] - b[0])))
                    for a, b, c in zip(nodes[:-2], nodes[1:-1], nodes[2:], strict=True))
    ties = {}
    for designation, db in CATALOG.items():
        a = WIDTH - 2 * SIDE_COVER
        ties[designation] = {"A": round_up(a, 10.0), "hook": hook90(db), "cut_length": round_up(a, 10.0) + 2 * hook90(db)}
    data: dict[str, Any] = {
        "description": "Despiece del STM (D-196): desvío de una cadena, barra de un tirante con ganchos de 90° (ACI 318-25) y "
                       "malla a 0° y 90° con y sin abertura.",
        "chain": {"nodes": nodes, "deviation_deg": deviation},
        "tie": {"side_cover": SIDE_COVER, "width": WIDTH, "bars": ties},
        "mesh": {"designation": "#4", "spacing": 200.0, "side_cover": SIDE_COVER, "opening": list(OPENING),
                 "hook": hook90(CATALOG["#4"]), "plain": mesh(CATALOG["#4"], 200.0, False),
                 "with_opening": mesh(CATALOG["#4"], 200.0, True)},
    }
    OUT.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"escrito {OUT}")
    print("desvío", deviation, "tirantes", ties)


if __name__ == "__main__":
    main()
