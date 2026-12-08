"""Geometría de las zonas nodales del modelo de bielas y tirantes (fase F5b-1, D-192): neutra, sin φ ni coeficientes de
norma. Las fórmulas vienen del comentario de las dos normas, que el dominio cita en cada verificación (decisión del
usuario): el ancho de una biela en un nudo con placa, ws = h·cosθ + ℓ·sinθ, y la longitud disponible para anclar un
tirante hasta donde su centroide sale de la zona nodal extendida, ℓanc = e + ℓb/2 + (wt/2)/tanθ. Además, la distancia de
una biela a un borde paralelo del dominio (para clasificarla como de borde).
"""

import math

from structurelab_rc.mechanics.polygon import Point

_TOLERANCE = 1e-12


def strut_end_width(height: float, length: float, angle: float) -> float:
    """Ancho de una biela en un nudo con placa, ws = h·cosθ + ℓ·sinθ (mm): h es el ancho de la cara perpendicular a la
    placa (el tirante, wt, o la cara trasera del nudo), ℓ la parte de la placa que toma la biela y θ (rad) el ángulo entre
    la biela y la placa."""
    return height * math.cos(angle) + length * math.sin(angle)


def anchorage_length(end: float, plate: float, tie: float, angle: float) -> float:
    """Longitud disponible para anclar un tirante en un nudo con placa, ℓanc = e + ℓb/2 + (wt/2)/tanθ (mm): e es la
    distancia del nudo al extremo de las barras (hacia afuera), ℓb el largo de la placa, wt el ancho del tirante y θ (rad)
    el ángulo entre la biela y el tirante; el último término es donde el centroide del tirante corta el borde de la biela
    (el límite de la zona nodal extendida)."""
    return end + plate / 2 + tie / 2 / math.tan(angle)


def acute_angle(first: Point, second: Point) -> float:
    """Ángulo agudo (rad) entre dos rectas de direcciones dadas (vectores no nulos)."""
    cross = first[0] * second[1] - first[1] * second[0]
    dot = first[0] * second[0] + first[1] * second[1]
    angle = math.atan2(abs(cross), dot)
    return min(angle, math.pi - angle)


def boundary_offset(start: Point, end: Point, polygons: tuple[tuple[Point, ...], ...], max_angle: float) -> float | None:
    """La menor distancia (mm) de la biela start–end a un lado de los polígonos que le sea paralelo (ángulo agudo ≤
    max_angle, en rad) y que la acompañe (las proyecciones se solapan): la mayor de las distancias de sus dos extremos a
    la recta del lado. None si ningún lado cumple."""
    direction = (end[0] - start[0], end[1] - start[1])
    best: float | None = None
    for polygon in polygons:
        for index, a in enumerate(polygon):
            b = polygon[(index + 1) % len(polygon)]
            edge = (b[0] - a[0], b[1] - a[1])
            length = math.hypot(*edge)
            if length < _TOLERANCE or acute_angle(direction, edge) > max_angle:
                continue
            ux, uy = edge[0] / length, edge[1] / length
            along = sorted(((p[0] - a[0]) * ux + (p[1] - a[1]) * uy) for p in (start, end))
            if along[1] <= 0 or along[0] >= length:
                continue
            offset = max(abs((p[0] - a[0]) * uy - (p[1] - a[1]) * ux) for p in (start, end))
            best = offset if best is None else min(best, offset)
    return best
