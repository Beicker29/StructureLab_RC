"""Oráculo de la entrada de la columna del cabezal STM cuando la columna queda en tracción (D-210). No importa el paquete.

Cinco puntos (el centro y cuatro esquinas a ±c/4) con el reparto lineal de una carga N y sus momentos; las esquinas
que salen en tracción pasan a la línea de pasadores, ±(c/2 − recubrimiento − estribo − db/2), de una en una (la más
traccionada primero; las empatadas por simetría, juntas), y se reparte de nuevo; el conjunto de esquinas movidas solo
crece. El reparto lineal es la solución de norma mínima de las tres ecuaciones de equilibrio (ΣF, ΣMx, ΣMy), y así se
resuelve aquí (el paquete usa el tensor de los puntos: otro camino).

Compara la tracción con la de un bloque rectangular de 0.85·f'c con los pasadores en su línea (uniaxial), da el salto en el
cambio de regla y busca, en una malla de excentricidades biaxiales, si una esquina movida termina comprimida y desde qué
excentricidad tira el punto central. Fuerzas en kN (compresión positiva), longitudes en mm.

    python tests/oracles/derive_pile_cap_column_points.py
"""

import json
from pathlib import Path

import numpy as np

FC, COVER, TIE, DB = 28.0, 40.0, 9.5, 28.7
SIGNS = ((-1, -1), (1, -1), (1, 1), (-1, 1))
Points = list[tuple[float, float]]


def linear(points: Points, load: float, ex: float, ey: float) -> np.ndarray:
    """La solución de norma mínima de ΣF = N, ΣF·x = N·ex, ΣF·y = N·ey."""
    a = np.array([[1.0] * len(points), [p[0] for p in points], [p[1] for p in points]])
    return a.T @ np.linalg.solve(a @ a.T, load * np.array([1.0, ex, ey]))


def entry(cx: float, cy: float, load: float, ex: float, ey: float) -> tuple[Points, np.ndarray, list[int], bool]:
    line = (cx / 2 - COVER - TIE - DB / 2, cy / 2 - COVER - TIE - DB / 2)
    moved: set[int] = set()
    back = False
    while True:
        points: Points = [(0.0, 0.0)] + [(sx * (line[0] if i in moved else cx / 4), sy * (line[1] if i in moved else cy / 4))
                                          for i, (sx, sy) in enumerate(SIGNS)]
        forces = linear(points, load, ex, ey)
        pulled = {i for i in range(4) if forces[1 + i] < -1e-9 * load}
        back = back or bool(moved - pulled)
        if pulled <= moved:
            return points, forces, sorted(moved), back
        lowest = min(forces[1 + i] for i in pulled - moved)
        moved |= {i for i in pulled - moved if forces[1 + i] <= lowest + 1e-6 * load}


def block(c: float, load: float, e: float) -> float:
    """La tracción de los pasadores con un bloque de 0.85·f'c·c·a (kN); 0 si la compresión sola equilibra."""
    line = c / 2 - COVER - TIE - DB / 2
    strip = 0.85 * FC * c / 1000.0
    if c - 2 * e > 0 and load <= strip * (c - 2 * e):
        return 0.0
    # C·(c/2 − a/2) + (C − N)·line = N·e, con C = strip·a: cuadrática en a
    roots = np.roots([-strip / 2, strip * (c / 2 + line), -load * (line + e)])
    a = min(r.real for r in roots if abs(r.imag) < 1e-9 and r.real > 0)
    return float(max(strip * a - load, 0.0))


def main() -> None:
    out: dict[str, object] = {"fc": FC, "cover": COVER, "tie": TIE, "db": DB, "columns": [], "biaxial": []}
    for c, load, cases in ((700.0, 1450.0, (100.0, 140.0, 141.0, 280.0, 395.0)), (500.0, 1436.0, (60.0, 100.0, 101.0, 250.0, 360.0))):
        rows = []
        for e in cases:
            points, forces, moved, _ = entry(c, c, load, e, 0.0)
            today = linear([(0.0, 0.0)] + [(sx * c / 4, sy * c / 4) for sx, sy in SIGNS], load, e, 0.0)
            rows.append({"e": e, "moved": moved, "points": points, "forces": forces.tolist(),
                         "tension": float(-forces[forces < 0].sum()), "tension_quarters": float(-today[today < 0].sum()),
                         "tension_block": block(c, load, e), "corner": float(forces[1:].max()), "corner_quarters": float(today.max())})
        out["columns"].append({"c": c, "N": load, "threshold": 0.8 * c / 4, "rows": rows})  # type: ignore[attr-defined]
    for cx, cy, ex, ey in ((700.0, 700.0, 160.0, 40.0), (700.0, 700.0, 250.0, 150.0), (700.0, 500.0, 200.0, 90.0)):
        points, forces, moved, _ = entry(cx, cy, 1450.0, ex, ey)
        out["biaxial"].append({"cx": cx, "cy": cy, "N": 1450.0, "ex": ex, "ey": ey, "moved": moved, "points": points,  # type: ignore[attr-defined]
                               "forces": forces.tolist()})
    out["search"] = []
    for cx, cy in ((700.0, 700.0), (500.0, 500.0), (900.0, 400.0)):
        returned = centre = 0
        worst, first = 0.0, 0.0
        ratios = np.linspace(0.0, 1.5, 121)
        for rx in ratios:
            for ry in ratios:
                _, forces, moved, back = entry(cx, cy, 1.0, rx * cx, ry * cy)
                centre += bool(forces[0] < -1e-9)
                if back:
                    returned += 1
                    worst = max(worst, max(float(forces[1 + k]) for k in moved))
                    first = min(first or 9.9, float(np.hypot(rx, ry)))
        out["search"].append({"cx": cx, "cy": cy, "cases": len(ratios) ** 2, "moved_corner_compressed": returned,  # type: ignore[attr-defined]
                              "worst_share": worst, "from_e_over_c": first, "centre_pulls": centre})
    path = Path(__file__).parent / "mechanics" / "pile_cap_column_points.json"
    path.write_text(json.dumps(out, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    for column in out["columns"]:  # type: ignore[attr-defined]
        for row in column["rows"]:
            print(column["c"], {k: round(v, 1) if isinstance(v, float) else v for k, v in row.items() if k not in {"points", "forces"}})
    print(out["search"])


if __name__ == "__main__":
    main()
