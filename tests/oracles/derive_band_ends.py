"""Oráculo de los extremos de las barras de una franja del cabezal (D-222): cada barra, un rectángulo de ancho db a un corrimiento u
del eje, llega lo más lejos posible sin acercarse a menos del recubrimiento a ningún lado del contorno ni pasar del extremo del eje.

Se busca por bisección el mayor alcance con las dos esquinas del extremo a una distancia ≥ recubrimiento de cada lado (semiplanos de un
contorno convexo), sin usar el paquete ni su recorte por rayos. Escribe mechanics/band_ends.json."""

import json
import math
from pathlib import Path
from typing import Any

SQUARE = [(-1000.0, -1000.0), (1000.0, -1000.0), (1000.0, 1000.0), (-1000.0, 1000.0)]
TRIANGLE = [(-1000.0, -700.0), (1000.0, -700.0), (1000.0, -200.0), (400.0, 900.0), (-400.0, 900.0), (-1000.0, -200.0)]
COVER = 75.0
CASES: dict[str, tuple[Any, ...]] = {
    "diagonal": (SQUARE, (-946.9669914110089, -946.9669914110089), (946.9669914110089, 946.9669914110089), 400.0, 28.7, 3),
    "diagonal de seis": (SQUARE, (-946.9669914110089, 946.9669914110089), (946.9669914110089, -946.9669914110089), 400.0, 19.1, 6),
    "recta": (SQUARE, (-925.0, 600.0), (925.0, 600.0), 400.0, 28.7, 2),
    "oblicua a 30": (SQUARE, (-925.0, -534.0487), (925.0, 534.0487), 400.0, 25.4, 4),
    "esquina recortada": (TRIANGLE, (-925.0, -400.0), (925.0, -400.0), 400.0, 19.1, 5),
    "inclinada a la punta": (TRIANGLE, (-700.0, -625.0), (300.0, 825.0), 400.0, 19.1, 5),
}


def distances(outline: list[tuple[float, float]], point: tuple[float, float]) -> float:
    """La menor distancia, con signo (positiva adentro), de un punto a los lados de un contorno convexo antihorario."""
    found = []
    for (ax, ay), (bx, by) in zip(outline, outline[1:] + outline[:1], strict=True):
        found.append(((bx - ax) * (point[1] - ay) - (by - ay) * (point[0] - ax)) / math.hypot(bx - ax, by - ay))
    return min(found)


def reach(outline: list[tuple[float, float]], middle: tuple[float, float], unit: tuple[float, float], db: float, limit: float) -> float:
    def inside(t: float) -> bool:
        return all(distances(outline, (middle[0] + t * unit[0] - s * unit[1], middle[1] + t * unit[1] + s * unit[0])) >= COVER - 1e-9
                   for s in (-db / 2, db / 2))

    if inside(limit):
        return limit
    low, high = 0.0, limit
    assert inside(low)
    for _ in range(80):
        mid = (low + high) / 2
        low, high = (mid, high) if inside(mid) else (low, mid)
    return low


def solve(case: tuple[Any, ...]) -> dict[str, Any]:
    outline, start, end, width, db, count = case
    length = math.dist(start, end)
    ux, uy = (end[0] - start[0]) / length, (end[1] - start[1]) / length
    bars = []
    for index in range(count):
        u = -(width - db) / 2 + index * (width - db) / (count - 1)
        middle = ((start[0] + end[0]) / 2 - u * uy, (start[1] + end[1]) / 2 + u * ux)
        back = length / 2 - reach(outline, middle, (-ux, -uy), db, length / 2)
        front = length / 2 - reach(outline, middle, (ux, uy), db, length / 2)
        bars.append([back, front])
    return {"outline": outline, "start": start, "end": end, "width": width, "db": db, "count": count, "bars": bars,
            "cuts": [max(bar[0] for bar in bars), max(bar[1] for bar in bars)]}


if __name__ == "__main__":
    out = Path(__file__).parent / "mechanics" / "band_ends.json"
    cases = {name: solve(case) for name, case in CASES.items()}
    out.write_text(json.dumps({"cover": COVER, "cases": cases}, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    for name, case in cases.items():
        print(name, [[round(v, 1) for v in bar] for bar in case["bars"]])
