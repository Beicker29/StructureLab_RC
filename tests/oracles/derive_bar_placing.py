"""Oráculo del acomodo en planta de barras que se cruzan (D-221), sin importar el paquete.

- Posiciones en un contorno: escritas a mano para 8, 10 y 12 barras y para los pasadores en los huecos.
- Cabida: por programación dinámica en una rejilla de 0.05 mm (el código la halla de izquierda a derecha con los bordes exactos). Los
  datos están en múltiplos de la rejilla, así que los bordes libres caen en ella.
- Menor corrimiento máximo: la misma rejilla, con el máximo corrimiento como costo.
- Anillo del pilote: el mínimo de la cabida en 3600 giros, con las barras del pilote exactas y con medio milímetro más de diámetro.

Uso: python tests/oracles/derive_bar_placing.py  (escribe mechanics/bar_placing.json)
"""

import json
import math
from pathlib import Path
from typing import Any

STEP = 0.05


def free(width: float, db: float, obstacles: list[list[float]]) -> list[float]:
    count = round((width - db) / STEP)
    out = []
    for k in range(count + 1):
        u = -(width - db) / 2 + k * STEP
        if all(abs(u - v) >= (db + dv) / 2 - 1e-7 for v, dv in obstacles):
            out.append(u)
    return out


def most(width: float, db: float, clear: float, obstacles: list[list[float]]) -> int:
    """El mayor número de barras: best[k] = el máximo que termina en el sitio k."""
    places = free(width, db, obstacles)
    best: list[int] = []
    top: list[int] = []  # el máximo hasta k
    back = 0
    for k, u in enumerate(places):
        while back < k and places[back] <= u - db - clear + 1e-7:
            back += 1
        best.append(1 + (top[back - 1] if back else 0))
        top.append(max(best[-1], top[-1] if top else 0))
    return top[-1] if top else 0


def least_shift(n: int, width: float, db: float, clear: float, obstacles: list[list[float]]) -> float | None:
    """El menor corrimiento máximo respecto a n barras de borde a borde (una sola, en el eje)."""
    places = free(width, db, obstacles)
    room = width - db
    ideal = [0.0] if n == 1 else [-room / 2 + room * k / (n - 1) for k in range(n)]
    cost = [abs(u - ideal[0]) for u in places]
    for target in ideal[1:]:
        new, low, back = [], math.inf, 0
        for u in places:
            while back < len(places) and places[back] <= u - db - clear + 1e-7:
                low = min(low, cost[back])
                back += 1
            new.append(max(low, abs(u - target)))
        cost = new
    found = min(cost, default=math.inf)
    return None if math.isinf(found) else round(found, 4)


def ring(width: float, db: float, clear: float, radius: float, count: int, dv: float, offset: float) -> int:
    fewest = 10**6
    for turn in range(3600):
        angle = math.radians(turn / 10)
        own = [[offset + radius * math.sin(angle + 2 * math.pi * k / count), dv] for k in range(count)]
        # de izquierda a derecha con bordes exactos: aquí las posiciones no caen en la rejilla
        u, n = -(width - db) / 2, 0
        while u <= (width - db) / 2 + 1e-9:
            hit = [v + (db + d) / 2 for v, d in own if abs(u - v) < (db + d) / 2 - 1e-9]
            if hit:
                u = max(hit)
                continue
            n, u = n + 1, u + db + clear
        fewest = min(fewest, n)
    return fewest


FITS: dict[str, Any] = {  # ancho, db, separación libre, obstáculos (posición, diámetro)
    "sin obstaculos": [400.0, 20.0, 50.0, []],
    "columna de 12": [371.0, 16.0, 50.0, [[-96.0, 25.0], [96.0, 25.0]]],
    "al borde": [371.0, 16.0, 50.0, [[-177.5, 25.0], [14.5, 25.0]]],
    "pilote": [400.0, 19.0, 50.0, [[-96.0, 19.0], [-48.0, 19.0], [48.0, 19.0], [96.0, 19.0]]],
    "lleno": [200.0, 30.0, 25.0, [[k * 25.0, 20.0] for k in range(-5, 6)]],
}
COUNTS = (1, 2, 3, 4, 5)
RINGS: dict[str, Any] = {  # ancho, db, separación libre, radio, número, diámetro, excentricidad del pilote
    "6#6 con #6": [400.0, 19.1, 50.0, 105.9, 6, 19.1, 0.0],
    "6#6 con #7": [400.0, 22.2, 50.0, 105.9, 6, 19.1, 0.0],
    "8#8 con #5": [600.0, 15.9, 50.0, 202.8, 8, 25.4, 0.0],
    "excentrico": [400.0, 19.1, 50.0, 105.9, 6, 19.1, 90.0],
}


def thicker(data: list[Any]) -> list[Any]:
    return [*data[:5], data[5] + 0.5, data[6]]


def main() -> None:
    line, third = [288.0, 288.0], 96.0
    points = {
        "8": {"line": [238.0, 238.0],
              "points": [[-238, -238], [0, -238], [238, -238], [238, 0], [238, 238], [0, 238], [-238, 238], [-238, 0]]},
        "12": {"line": line, "points": [[-288, -288], [-third, -288], [third, -288], [288, -288], [288, -third], [288, third], [288, 288],
                                        [third, 288], [-third, 288], [-288, 288], [-288, third], [-288, -third]]},
        # 400 × 200: seis barras más; tres por lado largo y ninguna en el corto deja 100 y 200 mm; dos y una, 133 y 100 mm
        "10": {"line": [200.0, 100.0], "points": [[-200, -100], [-200 + 400 / 3, -100], [-200 + 800 / 3, -100], [200, -100], [200, 0],
                                                  [200, 100], [-200 + 800 / 3, 100], [-200 + 400 / 3, 100], [-200, 100], [-200, 0]]},
    }
    # pasadores a 225 entre 8 barras a 238: los huecos van de −225 a 0 y de 0 a 225; 4 pasadores, un hueco sí y otro no
    dowels = {"line": [225.0, 225.0], "others": "8", "4": [[-112.5, -225], [225, -112.5], [112.5, 225], [-225, 112.5]],
              "8": [[-112.5, -225], [112.5, -225], [225, -112.5], [225, 112.5], [112.5, 225], [-112.5, 225], [-225, 112.5], [-225, -112.5]]}
    fits = {name: {"data": data, "slots": most(*data),
                   "shift": {str(n): least_shift(n, *data) for n in COUNTS}} for name, data in FITS.items()}
    # dos cotas: la exacta y la de barras del pilote con medio milímetro más (el código las engruesa menos que eso por el paso de giro)
    rings = {name: {"data": data, "slots": ring(*data), "swollen": ring(*thicker(data))} for name, data in RINGS.items()}
    # Las patas de dos barras opuestas en ±L que giran φ en el mismo sentido quedan separadas 2·L·sen φ
    legs = {"line": 288.0, "leg": 400.0, "db": 25.4, "turn": math.asin(25.4 / 576.0)}
    out = Path(__file__).parent / "mechanics" / "bar_placing.json"
    out.write_text(json.dumps({"perimeter": points, "dowels": dowels, "fits": fits, "rings": rings, "legs": legs}, indent=1) + "\n",
                   encoding="utf-8", newline="\n")
    print(json.dumps({"fits": {k: (v["slots"], v["shift"]) for k, v in fits.items()}, "rings": {k: v["slots"] for k, v in rings.items()}},
                     indent=1))


if __name__ == "__main__":
    main()
