"""Cómo entra al STM del cabezal una columna con momento (D-215, reemplaza la decisión 1 de D-210): con las fuerzas de su sección,
una sola regla para todas las combinaciones.

- P y los momentos: el bloque rectangular de compresión y la tracción de las barras en su línea (el centroide de las barras de la
  columna y de los pasadores que la toman, starters.centroid_line, D-213), en equilibrio exacto (mechanics/compression_block.py).
  Las barras no toman compresión (decisión del usuario).
- La compresión entra por los centroides de las cuatro partes de un bloque: el de la sección o, si por la columna baja además carga del
  cabezal (su peso, el relleno, las sobrecargas y la mala ubicación, D-200), el que tiene su centroide en la resultante de las dos.
  Esa carga no entra en la revisión de la sección: aliviaría la tracción de las barras. Centrada, los cuadrantes, a ±c/4.
- El cortante entra con el bloque, en proporción a la compresión de cada parte, más el giro que deja su resultante en el eje, sin
  torsión; sin bloque (tracción neta), igual con las barras que tiran (hipótesis del módulo: la norma no lo fija).
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass

from structurelab_rc.codes.registry import Detailing
from structurelab_rc.mechanics.compression_block import CORNERS, Load, Part, block_state
from structurelab_rc.model.catalog import RebarSpec

_ZERO = 1e-9  # fracción de la carga por debajo de la cual un momento, un cortante o una esquina no trabajan

Point = tuple[float, float]
Force = tuple[float, float, float]


@dataclass(frozen=True)
class ColumnEntry:
    """La entrada de una columna en una combinación, respecto a su eje: las fuerzas de su sección (N, N·ex, N·ey, con N en compresión
    positiva, y el cortante Vx, Vy; N y N·mm), la carga del cabezal que baja por ella (N, N·ex, N·ey), el esfuerzo (MPa) y la fuerza
    del bloque de la sección, las cuatro partes por donde entra toda la compresión (centroide y fuerza), la línea de las barras y la
    tracción en cada esquina de CORNERS (N). resists: si el concreto alcanza."""

    load: tuple[float, float, float, float, float]
    line: Point
    extra: Load = (0.0, 0.0, 0.0)
    stress: float = 0.0
    block: float = 0.0
    parts: tuple[Part, ...] = ()
    tension: tuple[float, ...] = (0.0,) * len(CORNERS)
    resists: bool = True

    @property
    def corners(self) -> tuple[Point, ...]:
        return tuple((sx * self.line[0], sy * self.line[1]) for sx, sy in CORNERS)

    @property
    def pulling(self) -> tuple[Point, ...]:
        """Las esquinas de la línea de las barras que tiran."""
        return tuple(point for point, value in zip(self.corners, self.tension, strict=True) if value > 0)

    @property
    def forces(self) -> tuple[tuple[Point, Force], ...]:
        """Los puntos cargados y su fuerza sobre el cabezal (N; hacia arriba positiva)."""
        vx, vy = self.load[3:]
        pulls = [(x, y, value) for (x, y), value in zip(self.corners, self.tension, strict=True) if value > 0]
        carry = self.parts or pulls  # las que llevan el cortante, con su fuerza por peso
        total = math.fsum(force for *_, force in carry) or 1.0
        cx, cy = (math.fsum(item[axis] * item[2] for item in carry) / total for axis in (0, 1))
        polar = math.fsum(((x - cx) ** 2 + (y - cy) ** 2) * force for x, y, force in carry) / total
        turn = (cy * vx - cx * vy) / polar if polar > 0 else 0.0  # lleva la resultante del centroide de carry al eje
        shear = [((x, y), ((vx - turn * (y - cy)) * force / total, (vy + turn * (x - cx)) * force / total)) for x, y, force in carry]
        if not self.parts:
            return tuple((point, (*own, value)) for (point, own), (*_, value) in zip(shear, pulls, strict=True))
        return (*((point, (*own, -force)) for (point, own), (*_, force) in zip(shear, self.parts, strict=True)),
                *(((x, y), (0.0, 0.0, value)) for x, y, value in pulls))


def enter(size: Point, line: Point, load: tuple[float, float, float, float, float], limit: float,
          extra: Load = (0.0, 0.0, 0.0)) -> ColumnEntry:
    """La entrada de una columna de sección size = (cx, cy) con load = (N, N·ex, N·ey, Vx, Vy), sus barras a line = (x, y) de su eje,
    el esfuerzo límite del concreto (MPa) y extra = (N, N·ex, N·ey), la carga del cabezal que baja por ella."""
    scale = max(abs(load[0]), abs(load[1]) / size[0], abs(load[2]) / size[1], abs(extra[0]))
    lengths = (1.0, *size, 1.0, 1.0)
    total, first_x, first_y, vx, vy = (value if abs(value) > _ZERO * scale * length else 0.0
                                       for value, length in zip(load, lengths, strict=True))
    given = (total, first_x, first_y, vx, vy)
    added = tuple(value if abs(value) > _ZERO * scale * length else 0.0 for value, length in zip(extra, lengths[:3], strict=True))
    more = (added[0], added[1], added[2])
    state = block_state(size, line, given[:3], limit)
    if state is None:
        return ColumnEntry(given, line, more, resists=False)
    pulls = tuple(value if value > _ZERO * scale else 0.0 for value in state.tension)
    block = math.fsum(part[2] for part in state.parts)
    parts: tuple[Part, ...] = state.parts
    if any(more):  # toda la compresión, por el bloque de su resultante
        pressed = [*state.parts, (0.0, 0.0, more[0])]
        whole = block_state(size, line, (math.fsum(f for *_, f in pressed), math.fsum(x * f for x, _, f in pressed) + more[1],
                                         math.fsum(y * f for _, y, f in pressed) + more[2]), math.inf)
        if whole is None or any(whole.tension):
            return ColumnEntry(given, line, more, resists=False)
        parts = whole.parts
    return ColumnEntry(given, line, more, state.stress, block, parts, pulls)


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
