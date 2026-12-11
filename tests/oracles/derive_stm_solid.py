"""Deriva el oráculo del layout 3D del modelo de bielas y tirantes (fase F7a, D-198): tests/oracles/mechanics/stm_solid.json.

No importa el paquete. Casos:
- Cabezal de 4 pilotes (correcciones del usuario al plan): carga P en un nudo central superior; pilotes en las esquinas
  (±a, ±a) a una altura h por debajo, restringidos solo en z, más las restricciones mínimas de estabilidad (x e y en un
  pilote, y en otro de distinta x), que no toman reacción con carga vertical. Con σt = σc = σ y h ≤ 2a, sobre la ground
  structure de esos cinco nudos, el volumen mínimo es V = P·(4a² + h²)/(h·σ): cuatro bielas de largo √(2a² + h²) con
  fuerza (P/4)·√(2a² + h²)/h y tirantes entre pilotes de volumen 2·P·a²/(h·σ) (por el perímetro o por las diagonales:
  el LP es degenerado entre los dos). Se confirma por enumeración de las soluciones básicas de B·q = f en esa ground
  structure (10 barras), minimizando Σ l·|q|/σ.
- Prisma: puntos y segmentos dentro o fuera de un prisma de planta en L con una abertura pasante.
- Zona de movimiento de la GO 3D: el cubo |Δi| ≤ a·r cortado por el octaedro |Δx| + |Δy| + |Δz| ≤ b·r, con
  a = cos(π/8) y b = cos(π/8) + sin(π/8): sus vértices, las permutaciones de (±a, ±(b − a), 0)·r, están sobre la esfera
  (a² + (b − a)² = 1), así que el poliedro queda inscrito; en z = 0 es el octógono de la GO 2D (D-189).

Uso: python tests/oracles/derive_stm_solid.py
"""

import itertools
import json
import math
from pathlib import Path
from typing import Any

import numpy as np

OUT = Path(__file__).parent / "mechanics" / "stm_solid.json"


def _pyramid() -> dict:
    a, h, p, sigma = 600.0, 800.0, 1.0e6, 1.0
    nodes = [(0.0, 0.0, h), (-a, -a, 0.0), (a, -a, 0.0), (a, a, 0.0), (-a, a, 0.0)]
    bars = [(0, 1), (0, 2), (0, 3), (0, 4), (1, 2), (2, 3), (3, 4), (4, 1), (1, 3), (2, 4)]
    restraints = {1: (True, True, True), 2: (False, True, True), 3: (False, False, True), 4: (False, False, True)}
    free = [3 * n + axis for n in range(5) for axis in range(3) if not restraints.get(n, (False, False, False))[axis]]
    matrix = np.zeros((15, len(bars)))
    lengths = []
    for col, (i, j) in enumerate(bars):
        d = np.subtract(nodes[j], nodes[i])
        length = float(np.linalg.norm(d))
        lengths.append(length)
        matrix[3 * i:3 * i + 3, col] = -d / length
        matrix[3 * j:3 * j + 3, col] = d / length
    b = matrix[free]
    f = np.zeros(15)
    f[2] = -p
    f = f[free]
    rank = np.linalg.matrix_rank(b)
    best = math.inf
    for subset in itertools.combinations(range(len(bars)), rank):
        sub = b[:, subset]
        if np.linalg.matrix_rank(sub) < rank:
            continue
        q, *_ = np.linalg.lstsq(sub, f, rcond=None)
        if np.linalg.norm(sub @ q - f) > 1e-6 * p:
            continue
        best = min(best, sum(abs(v) * lengths[k] for v, k in zip(q, subset, strict=True)) / sigma)
    closed = p * (4 * a * a + h * h) / (h * sigma)
    return {"a": a, "h": h, "P": p, "sigma": sigma, "nodes": nodes, "bars": bars,
            "restraints": {str(k): list(v) for k, v in restraints.items()}, "volume": closed, "enumerated": best}


def _prism() -> dict:
    """Planta en L (0..3000 × 0..2000 menos 1500..3000 × 1000..2000) con una abertura 400..800 × 400..800, de z = 0 a 900."""
    outline = [[0.0, 0.0], [3000.0, 0.0], [3000.0, 1000.0], [1500.0, 1000.0], [1500.0, 2000.0], [0.0, 2000.0]]
    opening = [[400.0, 400.0], [800.0, 400.0], [800.0, 800.0], [400.0, 800.0]]
    points = [([100.0, 100.0, 450.0], True), ([2000.0, 1500.0, 450.0], False), ([600.0, 600.0, 450.0], False),
              ([100.0, 100.0, 950.0], False), ([1000.0, 1800.0, 0.0], True)]
    segments = [([100.0, 100.0, 100.0], [300.0, 1800.0, 800.0], True),  # pasa al lado de la abertura (x < 400)
                ([100.0, 600.0, 100.0], [1200.0, 600.0, 800.0], False),  # atraviesa la abertura
                ([1400.0, 1900.0, 100.0], [2900.0, 900.0, 100.0], False),  # corta la esquina entrante
                ([100.0, 100.0, 100.0], [100.0, 100.0, 1000.0], False)]  # sale por arriba
    return {"outline": outline, "openings": [opening], "z0": 0.0, "z1": 900.0, "points": points, "segments": segments}


def _zone() -> dict:
    a = math.cos(math.pi / 8)
    b = math.cos(math.pi / 8) + math.sin(math.pi / 8)
    vertices = sorted({tuple(s * v for s, v in zip(signs, perm, strict=True))
                       for perm in set(itertools.permutations((a, b - a, 0.0)))
                       for signs in itertools.product((1.0, -1.0), repeat=3)})
    return {"side": a, "diagonal": b, "vertices": [list(v) for v in vertices],
            "radii": [math.sqrt(sum(c * c for c in v)) for v in vertices]}


def main() -> None:
    out: dict[str, Any] = {"description": "Layout 3D (D-198): cabezal de 4 pilotes analítico y por enumeración, prisma y zona poliédrica.",
           "tolerance_rel": 1e-6, "pyramid": _pyramid(), "prism": _prism(), "zone": _zone()}
    OUT.write_text(json.dumps(out, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"escrito {OUT}: V = {out['pyramid']['volume']:.6e}, enumeración = {out['pyramid']['enumerated']:.6e}")


if __name__ == "__main__":
    main()
