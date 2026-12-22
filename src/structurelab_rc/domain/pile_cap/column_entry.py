"""Cómo entra al STM del cabezal una columna con momento (D-200, D-210): cinco puntos en su sección con un reparto lineal
de la carga (el centro y cuatro esquinas, como MNL-17 E5).

Con las esquinas a ±c/4 (el centroide de cada cuadrante) la entrada es la de D-200. Si alguna sale en tracción, no hay
presión que la transmita: la toman las barras que entran al cabezal, así que esa esquina pasa a su línea (el centroide de las
barras de la columna y de los pasadores que toman la tracción, starters.centroid_line, D-213) y el reparto se repite. Las
comprimidas se quedan en ±c/4: moverlas también reduciría el tirante inferior
(decisión del usuario, D-210). Se mueve una esquina por vez, la más traccionada (las empatadas por simetría, juntas): si se
movieran todas a la vez, en el caso biaxial alguna volvería a quedar comprimida (oráculo derive_pile_cap_column_points.py).
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass

from structurelab_rc.codes.registry import Detailing
from structurelab_rc.model.catalog import RebarSpec

SIGNS = ((-1, -1), (1, -1), (1, 1), (-1, 1))  # las esquinas, después del punto central
_ZERO = 1e-9  # fracción de la carga por debajo de la cual una esquina no trabaja
_TIE = 1e-6  # fracción de la carga con que dos esquinas se toman por igual de traccionadas

Point = tuple[float, float]


@dataclass(frozen=True)
class ColumnEntry:
    """La entrada de una columna en una combinación: los cinco puntos respecto a su eje (mm), la fuerza vertical de cada uno
    (N, hacia arriba positiva: compresión negativa), la fracción del cortante de cada uno (su resultante pasa por el eje, sin
    torsión), las esquinas en la línea de las barras traccionadas y el motivo si el reparto no vale."""

    points: tuple[Point, ...]
    forces: tuple[float, ...]
    shares: tuple[float, ...]
    moved: frozenset[int] = frozenset()
    problem: str = ""


def linear(points: Sequence[Point], load: tuple[float, float, float]) -> tuple[float, ...]:
    """El reparto lineal de load = (N, N·ex, N·ey) en los puntos, con el tensor completo (Σdx·dy no es nulo si se mueve una
    sola esquina): f = N/n + a·dx + b·dy desde el centroide de los puntos."""
    total, first_x, first_y = load
    count = len(points)
    cx, cy = math.fsum(p[0] for p in points) / count, math.fsum(p[1] for p in points) / count
    offsets = [(p[0] - cx, p[1] - cy) for p in points]
    sxx, syy = math.fsum(dx * dx for dx, _ in offsets), math.fsum(dy * dy for _, dy in offsets)
    sxy = math.fsum(dx * dy for dx, dy in offsets)
    mx, my = first_x - total * cx, first_y - total * cy
    det = sxx * syy - sxy * sxy
    a, b = (mx * syy - my * sxy) / det, (my * sxx - mx * sxy) / det
    return tuple(total / count + a * dx + b * dy for dx, dy in offsets)


def enter(size: tuple[float, float], line: Point, load: tuple[float, float, float]) -> ColumnEntry:
    """La entrada de una columna de sección size = (cx, cy) con load = (N, N·ex, N·ey), N en compresión positiva (N, N·mm), y
    las barras que toman su tracción a line = (x, y) de su eje."""
    scale = max(abs(load[0]), abs(load[1]) / size[0], abs(load[2]) / size[1])
    moved: set[int] = set()
    while True:
        points = [(0.0, 0.0)] + [(sx * (line[0] if i in moved else size[0] / 4), sy * (line[1] if i in moved else size[1] / 4))
                                  for i, (sx, sy) in enumerate(SIGNS)]
        pressed = linear(points, load)
        pulled = {i for i in range(len(SIGNS)) if pressed[1 + i] < -_ZERO * scale}
        if pulled <= moved:
            break
        lowest = min(pressed[1 + i] for i in pulled - moved)
        moved |= {i for i in pulled - moved if pressed[1 + i] <= lowest + _TIE * scale}
    problem = ""
    if pressed[0] < -_ZERO * scale:
        problem = ("tracción neta en la columna: también tira el punto central, donde no hay barras (D-210); su reparto en la "
                   "línea de las barras no está implementado")
    elif moved - pulled:
        problem = ("una esquina de la columna en la línea de las barras termina comprimida (flexión biaxial con una excentricidad "
                   "mayor que la columna, D-210)")
    return ColumnEntry(tuple(points), tuple(-value for value in pressed), linear(points, (1.0, 0.0, 0.0)), frozenset(moved), problem)


def column_bar_line(detailing: Detailing, bars: Sequence[RebarSpec], size: tuple[float, float], cover: float | None,
                    designation: str) -> tuple[Point, str]:
    """La distancia del eje de la columna a la línea de sus barras en x y en y, c/2 − recubrimiento − estribo − db/2, y el
    aviso si el recubrimiento no se declaró (D-210): cover va hasta el estribo; sin él, el mínimo del perfil. El estribo es el
    menor que el perfil admite para esa barra longitudinal."""
    specs = {spec.designation: spec for spec in bars}
    db = specs[designation].diameter_mm
    tie = detailing.min_column_tie(db)
    given = detailing.column_min_cover() if cover is None else cover
    offset = given + specs[tie].diameter_mm + db / 2
    notice = "" if cover is not None else (f"recubrimiento de la columna sin declarar (columns[].cover): se toma el mínimo, {given:.0f} mm "
                                           f"hasta el estribo {tie} ({detailing.clauses()['column_cover']})")
    return (size[0] / 2 - offset, size[1] / 2 - offset), notice
