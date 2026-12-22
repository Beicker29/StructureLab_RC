"""Oráculo de la pila de barras y de los arranques de la columna en el cabezal con STM (D-213). No importa el paquete.

Pila de una cara: cada nivel de franjas ocupa n·db + (n − 1)·s de su franja más alta; las barras de la malla de una
dirección comparten el nivel más bajo donde solo hay franjas paralelas a ellas y donde caben (db ≤ altura del nivel); si no
hay, van en un nivel propio encima, primero las de la dirección first. d de cada dirección: el centroide de sus barras de
malla (las que quedan fuera de las franjas paralelas) y de las franjas, con As·cos²θ.

Arranques: las barras de la columna a c/2 − recubrimiento − estribo − db/2 de su eje y los pasadores a c/2 − recubrimiento
del cabezal; la tracción entra en el centroide por áreas. Pata del gancho en la convención de DL-NET (D-147), hacia
adentro si no pasa de la línea opuesta y, si no, hacia afuera hasta la cara menos el recubrimiento.

    python tests/oracles/derive_pile_cap_stack.py
"""

import json
import math
from pathlib import Path
from typing import Any

DB = {"#5": 15.9, "#6": 19.1, "#7": 22.2, "#8": 25.4}
AREA = {"#5": 199.0, "#6": 284.0, "#7": 387.0, "#8": 510.0}
LX, H, FACE, COVER, GAP = 2000.0, 1500.0, 150.0, 75.0, 25.0

# franjas: (ángulo en planta, nivel, barra, número, capas, eje: la otra coordenada en las ortogonales)
DIAGONALS = [(45.0, 0, "#7", 5, 1, 0.0), (135.0, 1, "#7", 5, 1, 0.0)]
SIDES = [(90.0, 2, "#7", 2, 1, 600.0), (90.0, 2, "#7", 2, 1, -600.0), (0.0, 3, "#7", 2, 1, 600.0), (0.0, 3, "#7", 2, 1, -600.0)]
CASES = {
    "sin franjas": ("#6", 100.0, []),
    "solo diagonales": ("#6", 100.0, DIAGONALS),
    "diagonales y ortogonales": ("#6", 100.0, DIAGONALS + SIDES),
    "dos capas": ("#6", 125.0, [(45.0, 0, "#8", 8, 2, 0.0), *DIAGONALS[1:], *SIDES]),
    "malla mas gruesa que su nivel": ("#8", 200.0, DIAGONALS + SIDES),
    "oblicua en el nivel de una paralela": ("#6", 100.0, [(0.0, 0, "#7", 4, 1, 600.0), (30.0, 0, "#7", 2, 1, 0.0)]),
}
WIDTH = 400.0


def parallel(angle: float, direction: str) -> bool:
    turn = (angle - (0.0 if direction == "x" else 90.0)) % 180.0
    return min(turn, 180.0 - turn) <= 1.0


def stack(bar: str, spacing: float, bands: list[tuple[float, int, str, int, int, float]]) -> dict[str, Any]:
    height: dict[int, float] = {}
    for _, level, name, _, layers, _ in bands:
        height[level] = max(height.get(level, 0.0), layers * DB[name] + (layers - 1) * GAP)
    base, top = {}, FACE
    for level in sorted(height):
        base[level], top = top, top + height[level]
    centres = [base[level] + (layers * DB[name] + (layers - 1) * GAP) / 2 for _, level, name, _, layers, _ in bands]
    rows, depths = {}, {}
    for direction in ("x", "y"):
        shared = [level for level in sorted(height) if DB[bar] <= height[level]
                  and all(parallel(angle, direction) for angle, own, *_ in bands if own == level)]
        if shared:
            rows[direction] = base[shared[0]] + DB[bar] / 2
        else:
            rows[direction] = top + DB[bar] / 2
            top += DB[bar]
        half = LX / 2 - COVER - DB[bar] / 2
        count = math.floor(2 * half / spacing + 1e-6) + 1
        positions = [(i - (count - 1) / 2) * spacing for i in range(count)]
        free = [p for p in positions if not any(parallel(angle, direction) and abs(p - at) <= WIDTH / 2 + 1e-6
                                                for angle, _, _, _, _, at in bands)]
        parts = [(len(free) * AREA[bar], rows[direction])]
        for (angle, _, name, number, _, _), z in zip(bands, centres, strict=True):
            parts.append((number * AREA[name] * math.cos(math.radians(angle - (0.0 if direction == "x" else 90.0))) ** 2, z))
        area = sum(a for a, _ in parts)
        depths[direction] = {"As": area, "d": H - sum(a * z for a, z in parts) / area}
    return {"mesh": bar, "spacing": spacing, "bands": bands, "centres": centres, "rows": rows, "top": top, "depths": depths}


def leg(bar: str, angle: int) -> float:
    db = DB[bar]
    base = 6 * db + 0.5 * db
    raw = 12 * db + math.pi * base / 8 if angle == 90 else max(4 * db, 65.0) + 0.5 * math.pi * base - 0.5 * base
    return math.ceil(raw / 50.0 - 1e-9) * 50.0


def starters(column: float, bars: tuple[str, int], dowels: tuple[str, int] | None) -> dict[str, Any]:
    lines = {"column": column / 2 - 40.0 - 9.5 - DB[bars[0]] / 2, "dowels": column / 2 - COVER}
    out: dict[str, dict[str, Any]] = {}
    for group, item in (("column", bars), ("dowels", dowels)):
        if item is not None:
            length = leg(item[0], 90)
            inward, outward = 2 * lines[group], LX / 2 - lines[group] - COVER
            out[group] = {"line": lines[group], "area": item[1] * AREA[item[0]], "leg": length,
                          "towards": "inward" if length <= inward else "outward" if length <= outward else None}
    total = sum(item["area"] for item in out.values())
    return {"column": column, "bars": bars, "dowels": dowels, "groups": out,
            "centroid": sum(item["area"] * item["line"] for item in out.values()) / total}


def main() -> None:
    data: dict[str, Any] = {"lx": LX, "h": H, "face": FACE, "cover": COVER, "gap": GAP, "width": WIDTH,
            "stacks": {name: stack(*case) for name, case in CASES.items()},
            "starters": [starters(700.0, ("#8", 12), None), starters(700.0, ("#8", 12), ("#5", 6)), starters(500.0, ("#8", 8), None)]}
    path = Path(__file__).parent / "mechanics" / "pile_cap_stack.json"
    path.write_text(json.dumps(data, indent=1, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps({name: (item["rows"], item["top"], item["depths"]) for name, item in data["stacks"].items()}, indent=1))
    print(json.dumps(data["starters"], indent=1))


if __name__ == "__main__":
    main()
