"""Geometría del corte del muro en voladizo (D-176): las caras de la pantalla, la superficie del relleno, el punto C y
los polígonos del concreto y del suelo, por unidad de ancho. Una sola descripción para todo muro: la pantalla de espesor
constante, la variable por una o las dos caras, el relleno horizontal o con talud y el muro sin puntera o sin talón son
casos de la misma geometría; las áreas y los centroides salen de area_centroid (mechanics/polygon.py), sin fórmulas de
rectángulo, triángulo o cuña aparte.

Ejes: x desde el borde de la puntera hacia el talón, z desde la cara inferior de la base, en mm.

- La pantalla: cara exterior de (toe, hb) a (toe + retiro, corona) y cara del relleno de (toe + espesor en la base, hb)
  a (toe + retiro + espesor en la corona, corona).
- C (D-173, decisión 9): la corona de la cara en contacto con el relleno, donde la superficie del relleno corta la cara
  del relleno (a backfill_height sobre la base). La superficie sube desde C con el talud α (talud infinito).
- A: el extremo del talón en la cara inferior de la base; B: el punto de la superficie sobre A (AB vertical, de altura
  H').
- El suelo detrás del muro hasta AB: entre la cara del relleno (de C a su pie), la cara superior del talón, AB y la
  superficie.
"""

import math
from dataclasses import dataclass

from structurelab_rc.mechanics.polygon import Point, area_centroid, clip
from structurelab_rc.model.retaining_wall import RetainingWall

Polygon = tuple[Point, ...]


@dataclass(frozen=True)
class WallSection:
    """El corte del muro: base de ancho width y espesor hb, pantalla de altura stem_height con sus caras (front y back,
    cada una (x en la base, x en la corona)), la altura del relleno en la cara (fill) y el talud alpha (rad)."""

    width: float
    hb: float
    stem_height: float
    front: tuple[float, float]
    back: tuple[float, float]
    fill: float
    alpha: float
    key: tuple[float, float, float] | None = None  # llave de cortante (D-176): (x de su cara del lado de la puntera, ancho, profundidad)

    @property
    def top(self) -> float:
        return self.hb + self.stem_height

    def back_x(self, z: float) -> float:
        """x de la cara del relleno a la altura z (lineal entre la base y la corona)."""
        return self.back[0] + (self.back[1] - self.back[0]) * (z - self.hb) / self.stem_height

    def front_x(self, z: float) -> float:
        """x de la cara exterior a la altura z."""
        return self.front[0] + (self.front[1] - self.front[0]) * (z - self.hb) / self.stem_height

    def thickness(self, z: float) -> float:
        """Espesor de la pantalla a la altura z."""
        return self.back_x(z) - self.front_x(z)

    @property
    def contact(self) -> Point:
        """C: la corona de la cara en contacto con el relleno."""
        z = self.hb + self.fill
        return self.back_x(z), z

    def surface_z(self, x: float) -> float:
        """z de la superficie del relleno en x (sube desde C con el talud)."""
        cx, cz = self.contact
        return cz + (x - cx) * math.tan(self.alpha)

    @property
    def heel_end(self) -> Point:
        """A: el extremo del talón en la cara inferior de la base."""
        return self.width, 0.0

    @property
    def above_heel_end(self) -> Point:
        """B: el punto de la superficie sobre A."""
        return self.width, self.surface_z(self.width)

    @property
    def retained_height(self) -> float:
        """H': la altura de AB, del fondo de la base a la superficie del relleno sobre A."""
        return self.surface_z(self.width)

    def stem(self) -> Polygon:
        return ((self.front[0], self.hb), (self.back[0], self.hb), (self.back[1], self.top), (self.front[1], self.top))

    def base(self) -> Polygon:
        return ((0.0, 0.0), (self.width, 0.0), (self.width, self.hb), (0.0, self.hb))

    def shear_key(self) -> Polygon:
        """La llave de cortante bajo la base (vacío sin llave)."""
        if self.key is None:
            return ()
        x, width, depth = self.key
        return ((x, -depth), (x + width, -depth), (x + width, 0.0), (x, 0.0))

    def backfill(self) -> Polygon:
        """El suelo detrás del muro hasta AB: la cara del relleno de su pie a C, la superficie hasta B y AB hasta la cara
        superior del talón (sin talón, la cuña sobre la cara del relleno inclinada)."""
        points = [(self.back[0], self.hb), (self.width, self.hb), self.above_heel_end, self.contact]
        return tuple(dict.fromkeys(points))  # sin talón, el pie de la cara y el de AB coinciden


def wall_section(wall: RetainingWall) -> WallSection:
    """La geometría del muro declarado."""
    front = (wall.toe, wall.toe + wall.front_batter)
    back = (wall.toe + wall.stem_thickness, wall.toe + wall.front_batter + wall.crown_thickness)
    key = None if wall.shear_key is None else (wall.shear_key.position, wall.shear_key.width, wall.shear_key.depth)
    return WallSection(wall.base_width, wall.base_thickness, wall.stem_height, front, back, wall.backfill_height,
                       wall.backfill_slope, key)


def side(polygon: Polygon, line: tuple[Point, Point], keep: Point) -> Polygon:
    """La parte del polígono del lado de la recta line (dos puntos) donde está keep."""
    (x1, z1), (x2, z2) = line
    normal = (z2 - z1, x1 - x2)  # perpendicular a la recta
    level = normal[0] * x1 + normal[1] * z1
    sign = 1.0 if normal[0] * keep[0] + normal[1] * keep[1] >= level else -1.0
    return clip(polygon, (sign * normal[0], sign * normal[1]), sign * level)


def weight(polygon: Polygon, unit_weight: float) -> tuple[float, float, float]:
    """(peso por unidad de ancho, x y z del centroide) de un polígono de peso unitario dado; (0, 0, 0) si es vacío. La z
    ubica su inercia sísmica (D-177)."""
    if len(polygon) < 3:  # noqa: PLR2004 - un polígono necesita tres vértices
        return 0.0, 0.0, 0.0
    area, x, z = area_centroid(polygon)
    return area * unit_weight, x, z


Linear = tuple[float, float, float, float]  # tramo lineal: (x inicial, x final, valor en cada uno)


def columns(polygon: Polygon) -> list[Linear]:
    """La altura vertical de un polígono convexo en cada x, por tramos lineales entre las x de sus vértices: multiplicada
    por un peso unitario es la carga vertical repartida que el polígono ejerce sobre lo que está debajo (D-176)."""
    if len(polygon) < 3:  # noqa: PLR2004 - un polígono necesita tres vértices
        return []
    stops = sorted({x for x, _ in polygon})
    edges = [((x1, z1), (x2, z2)) for (x1, z1), (x2, z2) in zip(polygon, (*polygon[1:], polygon[0]), strict=True) if x1 != x2]

    def piece(a: float, b: float) -> Linear:
        # Los bordes no verticales que cubren el tramo [a, b]: en un polígono convexo, el de arriba y el de abajo.
        spans = [(z1 + (z2 - z1) * (a - x1) / (x2 - x1), z1 + (z2 - z1) * (b - x1) / (x2 - x1))
                 for (x1, z1), (x2, z2) in edges if min(x1, x2) <= a and max(x1, x2) >= b]
        at_a, at_b = [first for first, _ in spans], [last for _, last in spans]
        return a, b, max(at_a) - min(at_a), max(at_b) - min(at_b)

    return [piece(a, b) for a, b in zip(stops, stops[1:], strict=False) if b > a]


def scaled(loads: list[Linear], factor: float) -> list[Linear]:
    """Los tramos multiplicados por un factor (un peso unitario por un factor de carga)."""
    return [(a, b, first * factor, last * factor) for a, b, first, last in loads]
