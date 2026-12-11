"""Dominio del modelo de bielas y tirantes (fase F1, D-184): el polígono con aberturas, su retranqueo por el
recubrimiento, la proyección de los puntos de carga y apoyo y la malla de nudos, en mm.

- Dominio efectivo: el contorno corrido `cover` hacia adentro y cada abertura corrida `cover` hacia afuera (Xia et al.
  2024, el recubrimiento como retranqueo; docs/stm/NOTES.md, X24). `cover` es la distancia de la cara al centroide del
  tirante (recubrimiento libre + estribo + db/2).
- Proyección (decisión del usuario, consulta de F1): un punto declarado en una cara se mueve `cover` perpendicular a esa
  cara; en una esquina, al vértice retranqueado; un punto interior no se mueve.
- Malla (decisión del usuario, plan de F1): origen en la esquina inferior izquierda de la caja del dominio retranqueado y
  ajustada por eje (n = ⌈L/spacing⌉, s = L/n), así que las filas y columnas extremas caen en las líneas de tirante.

Solo 2D (polígonos). Las coordenadas de los nudos son tuplas, para que la ground structure pueda extenderse a 3D (F7).
Toda comparación geométrica usa una tolerancia explícita `tol` (en mm).
"""

import math
from dataclasses import dataclass
from functools import cached_property

from structurelab_rc.mechanics.polygon import Point, area_centroid, contains, convex_hull, inset

Polygon = tuple[Point, ...]

PARAMETER = 1e-12  # tolerancia adimensional en parámetros de segmento y en productos de vectores unitarios
TOLERANCE_FACTOR = 1e-9  # tol = 1e-9 · la longitud de referencia (la separación de la malla o el tamaño del dominio)


def _edges(polygon: Polygon) -> list[tuple[Point, Point]]:
    return list(zip(polygon, (*polygon[1:], polygon[0]), strict=True))


def _signed_area(polygon: Polygon) -> float:
    return sum(x1 * y2 - x2 * y1 for (x1, y1), (x2, y2) in _edges(polygon)) / 2


def _counterclockwise(polygon: Polygon) -> Polygon:
    return polygon if _signed_area(polygon) > 0 else tuple(reversed(polygon))


def _segment_distance(point: Point, a: Point, b: Point) -> float:
    dx, dy = b[0] - a[0], b[1] - a[1]
    length = dx * dx + dy * dy
    t = 0.0 if length == 0 else max(0.0, min(1.0, ((point[0] - a[0]) * dx + (point[1] - a[1]) * dy) / length))
    return math.hypot(point[0] - a[0] - t * dx, point[1] - a[1] - t * dy)


def _on_boundary(point: Point, polygon: Polygon, tol: float) -> bool:
    return any(_segment_distance(point, a, b) <= tol for a, b in _edges(polygon))


def _strictly_inside(point: Point, polygon: Polygon, tol: float) -> bool:
    """Dentro del polígono y a más de tol de su borde."""
    return not _on_boundary(point, polygon, tol) and contains(point, polygon)


def _box(points: Polygon) -> tuple[float, float, float, float]:
    xs, ys = [p[0] for p in points], [p[1] for p in points]
    return min(xs), min(ys), max(xs), max(ys)


def _cuts(a: Point, b: Point, polygon: Polygon) -> list[float]:
    """Los parámetros t ∈ [0, 1] del segmento ab en sus cruces con los lados del polígono, con 0 y 1."""
    dx, dy = b[0] - a[0], b[1] - a[1]
    cuts = {0.0, 1.0}
    for (x1, y1), (x2, y2) in _edges(polygon):
        ex, ey = x2 - x1, y2 - y1
        den = dx * ey - dy * ex
        if den == 0:
            continue
        t = ((x1 - a[0]) * ey - (y1 - a[1]) * ex) / den
        u = ((x1 - a[0]) * dy - (y1 - a[1]) * dx) / den
        if 0.0 < t < 1.0 and -PARAMETER <= u <= 1.0 + PARAMETER:
            cuts.add(t)
    return sorted(cuts)


def _pieces(a: Point, b: Point, polygon: Polygon) -> list[Point]:
    """Los puntos medios de los tramos del segmento ab entre sus cruces con los lados del polígono."""
    ordered = _cuts(a, b, polygon)
    return [(a[0] + (s + t) / 2 * (b[0] - a[0]), a[1] + (s + t) / 2 * (b[1] - a[1]))
            for s, t in zip(ordered, ordered[1:], strict=False) if t - s > PARAMETER]


@dataclass(frozen=True)
class Domain:
    """Dominio efectivo: contorno y aberturas antihorarios, en mm (las aberturas, ya ampliadas por el recubrimiento)."""

    outline: Polygon
    openings: tuple[Polygon, ...] = ()

    @cached_property
    def convex(self) -> bool:
        """Si el contorno es convexo (área igual a la de su envolvente; como He, Gilbert y Song 2019, sección 3.5)."""
        hull = area_centroid(convex_hull(self.outline))[0]
        return math.isclose(hull, area_centroid(self.outline)[0], rel_tol=1e-12)

    def grid(self, spacing: float) -> "tuple[GridNode, ...]":
        """La malla de nudos del dominio (grid_nodes); el prisma 3D tiene la misma interfaz (F7a, D-198)."""
        return grid_nodes(self, spacing)

    def contains_point(self, point: Point, tol: float) -> bool:
        """Dentro del contorno o sobre su borde, y fuera del interior de toda abertura (su borde sí vale)."""
        if not (_on_boundary(point, self.outline, tol) or contains(point, self.outline)):
            return False
        return not any(_strictly_inside(point, opening, tol) for opening in self.openings)

    def contains_segment(self, a: Point, b: Point, tol: float) -> bool:
        """El segmento ab entero dentro del contorno cerrado y sin tramo en el interior de una abertura (puede ir por el
        borde de una abertura; He, Gilbert y Song 2019, sección 4.7). Supone a y b dentro del dominio."""
        if not self.convex and not all(_on_boundary(m, self.outline, tol) or contains(m, self.outline)
                                       for m in _pieces(a, b, self.outline)):
            return False
        for opening in self.openings:
            x0, y0, x1, y1 = _box(opening)
            if max(a[0], b[0]) <= x0 + tol or min(a[0], b[0]) >= x1 - tol or max(a[1], b[1]) <= y0 + tol \
                    or min(a[1], b[1]) >= y1 - tol:
                continue
            if any(_strictly_inside(m, opening, tol) for m in _pieces(a, b, opening)):
                return False
        return True


@dataclass(frozen=True)
class ProjectedPoint:
    """Un punto de carga o apoyo: el declarado, el proyectado al dominio efectivo y el desplazamiento (mm). F5 revisa el
    nudo en la cara real con el original."""

    original: Point
    projected: Point
    offset: Point


@dataclass(frozen=True)
class GridNode:
    """Nudo de la malla: índices enteros (uno por eje) y coordenadas (mm)."""

    index: tuple[int, ...]
    point: tuple[float, ...]


def _reference(outline: Polygon) -> float:
    x0, y0, x1, y1 = _box(outline)
    return max(x1 - x0, y1 - y0)


def effective_domain(outline: Polygon, openings: tuple[Polygon, ...] = (), cover: float = 0.0) -> Domain:
    """El dominio efectivo: contorno corrido `cover` hacia adentro y aberturas corridas `cover` hacia afuera, con
    `polygon.inset` (contornos convexos y escalonados con esquinas entrantes rectas). ValueError si el contorno
    retranqueado degenera o si una abertura ampliada toca o sale de él."""
    outer = _counterclockwise(outline)
    holes = tuple(_counterclockwise(opening) for opening in openings)
    tol = TOLERANCE_FACTOR * _reference(outer)
    inner = inset(outer, cover) if cover else outer
    degenerate = _signed_area(inner) <= tol or any(
        (b[0] - a[0]) * (d[0] - c[0]) + (b[1] - a[1]) * (d[1] - c[1]) <= 0
        for (a, b), (c, d) in zip(_edges(outer), _edges(inner), strict=True))
    if degenerate:
        raise ValueError(f"El recubrimiento de {cover:g} mm degenera el contorno del elemento")
    grown = tuple(inset(hole, -cover) if cover else hole for hole in holes)
    for number, hole in enumerate(grown, start=1):
        touches = not all(_strictly_inside(p, inner, tol) for p in hole) or any(
            _segment_distance(p, a, b) <= tol for p in inner for a, b in _edges(hole))
        if touches:
            raise ValueError(f"La abertura {number}, ampliada en el recubrimiento ({cover:g} mm), toca o sale del contorno "
                             "retranqueado")
    return Domain(inner, grown)


def _faces(point: Point, polygons: tuple[tuple[Polygon, float], ...], tol: float) -> list[tuple[float, float]]:
    """Las normales hacia el interior del dominio de las caras sobre las que está el punto."""
    normals: list[tuple[float, float]] = []
    for polygon, side in polygons:
        for a, b in _edges(polygon):
            if _segment_distance(point, a, b) <= tol:
                length = math.hypot(b[0] - a[0], b[1] - a[1])
                normal = (-side * (b[1] - a[1]) / length, side * (b[0] - a[0]) / length)
                if not any(abs(n[0] * normal[1] - n[1] * normal[0]) <= PARAMETER and n[0] * normal[0] + n[1] * normal[1] > 0
                           for n in normals):
                    normals.append(normal)
    return normals


def project_point(point: Point, outline: Polygon, openings: tuple[Polygon, ...] = (), cover: float = 0.0,
                  tol: float | None = None) -> ProjectedPoint:
    """Proyecta un punto de carga o apoyo al dominio efectivo (decisión del usuario, consulta de F1): sobre una cara, se
    mueve `cover` por su normal hacia adentro (perpendicular a la cara declarada, no al punto más cercano); en una
    esquina (dos caras), al cruce de las dos caras corridas (el vértice retranqueado); un punto interior no se mueve.
    ValueError si el punto está fuera del elemento o si el proyectado queda fuera del dominio efectivo."""
    outer = _counterclockwise(outline)
    holes = tuple(_counterclockwise(opening) for opening in openings)
    tol = TOLERANCE_FACTOR * _reference(outer) if tol is None else tol
    inside = (_on_boundary(point, outer, tol) or contains(point, outer)) and not any(
        _strictly_inside(point, hole, tol) for hole in holes)
    if not inside:
        raise ValueError(f"El punto ({point[0]:g}, {point[1]:g}) está fuera del elemento")
    normals = _faces(point, ((outer, 1.0), *((hole, -1.0) for hole in holes)), tol)
    if not normals or not cover:
        projected = point
    elif len(normals) == 1:
        projected = (point[0] + cover * normals[0][0], point[1] + cover * normals[0][1])
    else:
        (a1, b1), (a2, b2) = normals[0], normals[1]
        det = a1 * b2 - a2 * b1
        # n·(x − p) = cover en las dos caras: el desplazamiento resuelve el sistema de 2 × 2.
        dx, dy = cover * (b2 - b1) / det, cover * (a1 - a2) / det
        projected = (point[0] + dx, point[1] + dy)
    domain = effective_domain(outline, openings, cover)
    if not domain.contains_point(projected, tol):
        raise ValueError(f"El punto ({point[0]:g}, {point[1]:g}) proyectado en el recubrimiento queda fuera del dominio "
                         "efectivo")
    return ProjectedPoint(point, projected, (projected[0] - point[0], projected[1] - point[1]))


def _axis(low: float, high: float, spacing: float) -> list[float]:
    """Coordenadas de un eje: n = ⌈L/spacing⌉ divisiones iguales de L = high − low (spacing es la separación máxima)."""
    count = max(1, math.ceil((high - low) / spacing - TOLERANCE_FACTOR))
    step = (high - low) / count
    return [low + i * step for i in range(count)] + [high]


def grid_nodes(domain: Domain, spacing: float) -> tuple[GridNode, ...]:
    """La malla de nudos dentro del dominio efectivo (o sobre su borde, como el `intersects` de He, Gilbert y Song 2019):
    origen en la esquina inferior izquierda de su caja y separación ajustada por eje (decisión del usuario, plan de F1)."""
    tol = TOLERANCE_FACTOR * spacing
    x0, y0, x1, y1 = _box(domain.outline)
    xs, ys = _axis(x0, x1, spacing), _axis(y0, y1, spacing)
    return tuple(GridNode((i, j), (x, y)) for j, y in enumerate(ys) for i, x in enumerate(xs)
                 if domain.contains_point((x, y), tol))
