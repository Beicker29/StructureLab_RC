"""Oráculo de la entrada de la columna al STM del cabezal por el bloque de compresión (D-215). No importa el paquete.

En la cara superior del cabezal, la carga N y sus momentos se equilibran con un bloque de esfuerzo uniforme (la parte de la sección
a un lado de una recta) y, si no basta con el esfuerzo límite, con la menor tracción posible en las cuatro esquinas de la línea de
las barras. Las barras no toman compresión (decisión del usuario).

Dos caminos, los dos distintos del paquete:

1. Las tres ecuaciones de equilibrio con la recta del bloque como incógnita, resueltas con fsolve para cada conjunto de esquinas que
   pueden tirar (ninguna, una o dos de un lado); vale la de menor tracción. Las integrales de la sección, por franjas en x con
   Gauss entre los quiebres (exactas para una recta).
2. Un programa lineal con la sección en fibras, que minimiza la tracción con 0 ≤ p ≤ límite sin suponer la forma del bloque: dice si
   hay solución y comprueba que la tracción del camino 1 es la mínima, con el error de las fibras.

Con tracción neta que las barras equilibran solas, el reparto es el de norma mínima.

El bloque se divide en cuatro por las paralelas a los ejes que pasan por su centroide; las partes se integran igual.

Fuerzas en kN (compresión positiva), longitudes en mm; en MNL-17 E5, kip y pulgadas.

    python tests/oracles/derive_pile_cap_column_block.py
"""

import json
from pathlib import Path

import numpy as np
from scipy.optimize import fsolve, linprog  # type: ignore[import-untyped]

FIBERS = 200
GAUSS = np.polynomial.legendre.leggauss(6)
CORNERS = ((-1, -1), (1, -1), (1, 1), (-1, 1))
Box = tuple[float, float, float, float]


def integrals(box: Box, theta: float, level: float) -> np.ndarray:
    """∫dA, ∫x dA e ∫y dA de los puntos de box = (x0, x1, y0, y1) con x·cosθ + y·senθ ≥ level."""
    x0, x1, y0, y1 = box
    ux, uy = float(np.cos(theta)), float(np.sin(theta))
    cuts = {x0, x1}
    if abs(ux) > 1e-15:
        cuts |= {x for y in (y0, y1) if x0 < (x := (level - uy * y) / ux) < x1}
    total = np.zeros(3)
    ordered = sorted(cuts)
    for a, b in zip(ordered, ordered[1:], strict=False):
        for t, w in zip(*GAUSS, strict=True):
            x = (a + b) / 2 + t * (b - a) / 2
            if abs(uy) < 1e-15:
                low, high = (y0, y1) if ux * x >= level else (y0, y0)
            else:
                edge = (level - ux * x) / uy
                low, high = (min(max(edge, y0), y1), y1) if uy > 0 else (y0, min(max(edge, y0), y1))
            total += w * (b - a) / 2 * np.array([high - low, x * (high - low), (high * high - low * low) / 2])
    return total


def fibers(size: tuple[float, float], bars: np.ndarray, load: np.ndarray, limit: float) -> float | None:
    """La menor tracción total de las cuatro esquinas, con la sección en fibras; None sin solución."""
    grid = (np.arange(FIBERS) + 0.5) / FIBERS - 0.5
    x, y = (a.ravel() for a in np.meshgrid(grid * size[0], grid * size[1]))
    scale = np.array([1.0, 1 / size[0], 1 / size[1]])
    a = np.vstack([np.r_[np.ones(x.size), -np.ones(4)], np.r_[x, -bars[:, 0]], np.r_[y, -bars[:, 1]]]) * scale[:, None]
    area = size[0] * size[1] / x.size
    found = linprog(np.r_[np.zeros(x.size), np.ones(4)], A_eq=a, b_eq=load * scale, method="highs",
                    bounds=[(0, limit * area)] * x.size + [(0, None)] * 4)
    if found.status == 2:
        return None
    assert found.status == 0, found.message
    return float(found.x[-4:].sum())


def only_bars(bars: np.ndarray, load: np.ndarray) -> np.ndarray | None:
    """Tracción neta sin concreto: el reparto de norma mínima entre las cuatro esquinas; None si alguna comprimiría."""
    a = np.vstack([np.ones(4), bars[:, 0], bars[:, 1]])
    pull = np.linalg.lstsq(a, -load, rcond=None)[0]
    return pull if pull.min() >= -1e-9 * abs(load[0]) else None


def equilibrium(size: tuple[float, float], bars: np.ndarray, given: tuple[np.ndarray, float],
                pulling: tuple[int, ...]) -> tuple[float, float, float, np.ndarray] | None:
    """El equilibrio con las esquinas pulling: (esfuerzo, θ, nivel, tracciones), o None si no hay o alguna comprimiría. Sin
    esquinas las incógnitas son el esfuerzo, θ y el nivel; con una, su tracción, θ y el nivel; con dos del mismo lado (la recta es
    paralela a él), sus tracciones y el nivel."""
    load, limit = given
    box = (-size[0] / 2, size[0] / 2, -size[1] / 2, size[1] / 2)
    scale = abs(load[0]) + abs(load[1]) / size[0] + abs(load[2]) / size[1]
    units = np.array([1.0, 1 / size[0], 1 / size[1]]) / scale
    side = -bars[list(pulling)].sum(axis=0) if pulling else load[1:]
    fixed = float(np.arctan2(side[1], side[0]))  # hacia el lado contrario a las barras que tiran

    def state(z: np.ndarray) -> tuple[float, float, float, np.ndarray]:
        pull = np.zeros(4)
        if len(pulling) == 2:
            pull[list(pulling)] = z[:2] * scale
            return limit, fixed, z[2] * size[0], pull
        if pulling:
            pull[pulling[0]] = z[0] * scale
        return (limit if pulling else z[0] * limit), z[1], z[2] * size[0], pull

    def residual(z: np.ndarray) -> np.ndarray:
        stress, theta, level, pull = state(z)
        return (stress * integrals(box, theta, level) - np.array([pull.sum(), *(pull @ bars)]) - load) * units

    turns = (0.0,) if len(pulling) == 2 else (0.0, 0.3, -0.3, 0.6, -0.6)
    for turn in turns:
        for level in (-0.45, -0.2, 0.0, 0.2, 0.4):
            first = [0.3, 0.3, level] if len(pulling) == 2 else [0.3, fixed + turn, level]
            z = fsolve(residual, np.array(first), xtol=1e-14)
            stress, theta, level_found, pull = state(z)
            if np.abs(residual(z)).max() < 1e-11 and pull.min() >= -1e-9 * scale and 0 < stress <= limit * (1 + 1e-9):
                return stress, theta, level_found, pull
    return None


def solve(size: tuple[float, float], line: tuple[float, float], load: tuple[float, float, float], limit: float) -> dict:
    """El bloque (esfuerzo, centroide y partes) y la tracción de cada esquina; load = (N, N·ex, N·ey)."""
    target = np.array(load)
    bars = np.array([(sx * line[0], sy * line[1]) for sx, sy in CORNERS])
    lowest = fibers(size, bars, target, limit)
    if lowest is None:
        return {"resists": False}
    alone = only_bars(bars, target) if load[0] < 0 else None
    if alone is not None:
        return {"resists": True, "stress": 0.0, "tension": alone.tolist(), "parts": []}
    options = [(), *((i,) for i in range(4)), *((i, (i + 1) % 4) for i in range(4))]
    found = [state for pulling in options if (state := equilibrium(size, bars, (target, limit), pulling)) is not None]
    stress, theta, level, pull = min(found, key=lambda state: round(float(state[3].sum()), 9))
    scale = abs(target[0]) + abs(target[1]) / size[0] + abs(target[2]) / size[1]
    assert abs(pull.sum() - lowest) < 2e-3 * scale, (size, load, pull, lowest)  # es la mínima
    box = (-size[0] / 2, size[0] / 2, -size[1] / 2, size[1] / 2)
    whole = integrals(box, theta, level)
    cx, cy = float(whole[1] / whole[0]), float(whole[2] / whole[0])
    parts = []
    for sx, sy in CORNERS:
        quarter = (box[0] if sx < 0 else cx, cx if sx < 0 else box[1], box[2] if sy < 0 else cy, cy if sy < 0 else box[3])
        v = integrals(quarter, theta, level)
        parts.append([float(v[1] / v[0]), float(v[2] / v[0]), float(stress * v[0])])
    return {"resists": True, "stress": float(stress), "area": float(whole[0]), "centroid": [cx, cy], "tension": pull.tolist(),
            "parts": parts}


def main() -> None:
    limit = 0.65 * 0.85 * 28.0 / 1000.0  # kN/mm²
    onset = (700.0 - 1450.0 / (limit * 700.0)) / 2
    line7, line5 = (700.0 / 2 - 62.2, 700.0 / 2 - 62.2), (500.0 / 2 - 62.2, 500.0 / 2 - 62.2)
    cases = [
        ("centrada", (700.0, 700.0), line7, (1450.0, 0.0, 0.0), limit),
        ("e pequena", (700.0, 700.0), line7, (1450.0, 1450.0 * 60.0, 0.0), limit),
        ("antes de la traccion", (700.0, 700.0), line7, (1450.0, 1450.0 * (onset - 1.0), 0.0), limit),
        ("despues de la traccion", (700.0, 700.0), line7, (1450.0, 1450.0 * (onset + 1.0), 0.0), limit),
        ("e grande", (700.0, 700.0), line7, (1450.0, 1450.0 * 395.0, 0.0), limit),
        ("e grande en y, sentido contrario", (700.0, 500.0), (line7[0], line5[1]), (1000.0, 0.0, -1000.0 * 280.0), limit),
        ("biaxial sin traccion", (700.0, 700.0), line7, (1450.0, 1450.0 * 160.0, 1450.0 * 40.0), limit),
        ("biaxial, una esquina", (700.0, 700.0), line7, (1450.0, 1450.0 * 250.0, 1450.0 * 200.0), limit),
        ("biaxial, dos esquinas", (700.0, 700.0), line7, (1450.0, 1450.0 * 420.0, 1450.0 * 20.0), limit),
        ("biaxial rectangular", (700.0, 500.0), (line7[0], line5[1]), (1450.0, -1450.0 * 260.0, 1450.0 * 110.0), limit),
        ("momento puro", (700.0, 700.0), line7, (0.0, 4.0e5, 0.0), limit),
        ("traccion neta", (700.0, 700.0), line7, (-200.0, 0.0, 0.0), limit),
        ("traccion neta excentrica", (700.0, 700.0), line7, (-200.0, 200.0 * 100.0, 200.0 * 60.0), limit),
        ("traccion con momento", (700.0, 700.0), line7, (-200.0, 2.0e5, 5.0e4), limit),
        ("no resiste", (500.0, 500.0), line5, (3271.0, 3271.0 * 130.0, 0.0), limit),
        ("E5, caso I", (24.0, 24.0), (9.5, 9.5), (1100.0, 0.0, 0.0), 0.65 * 0.85 * 4.0),
        ("E5, caso II", (24.0, 24.0), (9.5, 9.5), (940.0, 6720.0, 0.0), 0.65 * 0.85 * 4.0),
        ("E5, caso II sin phi", (24.0, 24.0), (9.5, 9.5), (940.0, 6720.0, 0.0), 0.85 * 4.0),
    ]
    out = []
    for name, size, line, load, stress in cases:
        found = solve(size, line, load, stress)
        out.append({"name": name, "size": size, "line": line, "load": load, "limit": stress, **found})
        tension = f"{sum(found['tension']):.3f} {[round(t, 2) for t in found['tension']]}" if found["resists"] else "no resiste"
        print(f"{name:34s} T {tension}  p/limite {found.get('stress', 0.0) / stress:.4f}  centroide "
              f"{[round(v, 2) for v in found.get('centroid', [])]}")
    path = Path(__file__).parent / "mechanics" / "pile_cap_column_block.json"
    path.write_text(json.dumps({"cases": out}, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
