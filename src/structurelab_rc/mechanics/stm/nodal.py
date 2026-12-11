"""Geometría de las zonas nodales del modelo de bielas y tirantes (fase F5b-1, D-192): neutra, sin φ ni coeficientes de
norma. Las fórmulas vienen del comentario de las dos normas, que el dominio cita en cada verificación (decisión del
usuario): el ancho de una biela en un nudo con placa, ws = h·cosθ + ℓ·sinθ, y la longitud disponible para anclar un
tirante hasta donde su centroide sale de la zona nodal extendida, ℓanc = e + ℓb/2 + (wt/2)/tanθ. Además, la distancia de
una biela a un borde paralelo del dominio (para clasificarla como de borde).
"""

import math
from collections.abc import Sequence

from structurelab_rc.mechanics.polygon import Point, convex_hull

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


def acute_angle(first: Sequence[float], second: Sequence[float]) -> float:
    """Ángulo agudo (rad) entre dos rectas de direcciones dadas (vectores no nulos, en 2D o, desde F7b, en 3D: la norma
    del producto cruz)."""
    if len(first) > 2:  # noqa: PLR2004
        x = first[1] * second[2] - first[2] * second[1]
        y = first[2] * second[0] - first[0] * second[2]
        z = first[0] * second[1] - first[1] * second[0]
        cross = math.sqrt(x * x + y * y + z * z)
        dot = sum(a * b for a, b in zip(first, second, strict=True))
        angle = math.atan2(cross, dot)
        return min(angle, math.pi - angle)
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


# --- Zonas nodales sin placa y bandas de bielas (fase F5b-2, D-193) ---


def _perpendicular(u: Point) -> Point:
    return (-u[1], u[0])


def _cross2(a: Point, b: Point) -> float:
    return a[0] * b[1] - a[1] * b[0]


def face_distances(directions: Sequence[Point], widths: Sequence[float], fixed: Sequence[float | None] = ()) -> list[float]:
    """Distancia del nudo a la cara de cada barra (mm): la cara es un segmento ⟂ a su dirección unitaria (hacia afuera
    del nudo), centrado en el eje, de ancho widths[i]; la distancia es la menor que evita que la cara corte la banda de
    una barra vecina (el cruce de los bordes de las dos bandas, a wi/2 y wj/2 del eje, en el lado de la otra). Con
    fuerzas y anchos de nudo hidrostático da sus caras (nudo en el circuncentro); si no, el nudo extendido. fixed: una
    distancia impuesta por cara (None: libre), como la de una cara apoyada en el borde."""
    count = len(directions)
    distances = [0.0] * count
    order = sorted(range(count), key=lambda i: math.atan2(directions[i][1], directions[i][0]))
    for position, i in enumerate(order):
        j = order[(position + 1) % count]
        if i == j:
            continue
        ui, uj = directions[i], directions[j]
        turn = _cross2(ui, uj)
        if turn <= _TOLERANCE:  # vecinas a 180° o más: no se tocan
            continue
        ni = _perpendicular(ui)  # hacia j (giro antihorario)
        nj = (-_perpendicular(uj)[0], -_perpendicular(uj)[1])  # hacia i
        # (wi/2)·ni + s·ui = (wj/2)·nj + t·uj
        rhs = (widths[j] / 2 * nj[0] - widths[i] / 2 * ni[0], widths[j] / 2 * nj[1] - widths[i] / 2 * ni[1])
        det = _cross2(ui, (-uj[0], -uj[1]))
        s = _cross2(rhs, (-uj[0], -uj[1])) / det
        t = _cross2(ui, rhs) / det
        distances[i] = max(distances[i], s)
        distances[j] = max(distances[j], t)
    for i, value in enumerate(fixed):
        if value is not None:
            distances[i] = value
    return distances


def face_segment(point: Point, direction: Point, width: float, distance: float) -> tuple[Point, Point]:
    """Los extremos de la cara de una barra: a la distancia dada del nudo, ⟂ a su dirección, de ancho width."""
    cx, cy = point[0] + distance * direction[0], point[1] + distance * direction[1]
    nx, ny = _perpendicular(direction)
    return (cx - width / 2 * nx, cy - width / 2 * ny), (cx + width / 2 * nx, cy + width / 2 * ny)


def nodal_polygon(point: Point, faces: Sequence[tuple[Point, Point]]) -> tuple[Point, ...]:
    """La zona nodal: la envolvente convexa de las caras y del nudo (antihoraria)."""
    return convex_hull((point, *(p for face in faces for p in face)))


def strut_band(start: tuple[Point, Point], end: tuple[Point, Point]) -> tuple[Point, ...]:
    """La banda de una barra entre las caras de sus extremos: el trapecio (idealización ahusada)."""
    return convex_hull((*start, *end))


def bottle_band(start: tuple[Point, Point], end: tuple[Point, Point]) -> tuple[Point, ...]:
    """La biela en botella entre las caras de sus extremos: a media longitud, bef = a + ℓ/6, con a el mayor ancho de
    extremo y ℓ el largo entre caras (hipótesis de Wight, Ec. 17-2; el dominio la cita)."""
    (a0, a1), (b0, b1) = start, end
    sc = ((a0[0] + a1[0]) / 2, (a0[1] + a1[1]) / 2)
    ec = ((b0[0] + b1[0]) / 2, (b0[1] + b1[1]) / 2)
    length = math.hypot(ec[0] - sc[0], ec[1] - sc[1])
    if length < _TOLERANCE:
        return strut_band(start, end)
    u = ((ec[0] - sc[0]) / length, (ec[1] - sc[1]) / length)
    n = _perpendicular(u)
    a = max(math.dist(a0, a1), math.dist(b0, b1))
    half = (a + length / 6) / 2
    mid = ((sc[0] + ec[0]) / 2, (sc[1] + ec[1]) / 2)
    return convex_hull((*start, *end, (mid[0] + half * n[0], mid[1] + half * n[1]), (mid[0] - half * n[0], mid[1] - half * n[1])))


def resultants(forces: Sequence[Point]) -> list[Point]:
    """Subdivisión de Wight (pp. 2313–2315): con más de tres fuerzas sobre el nudo (vectores que actúan sobre él), se
    combinan las dos angularmente vecinas de menor ángulo en su resultante hasta que quedan tres; devuelve las
    resultantes internas, una por subnudo."""
    remaining = [f for f in forces if math.hypot(*f) > _TOLERANCE]
    internal = []
    while len(remaining) > 3:  # noqa: PLR2004
        order = sorted(range(len(remaining)), key=lambda i: math.atan2(remaining[i][1], remaining[i][0]))
        best: tuple[float, int, int] | None = None
        for position, i in enumerate(order):
            j = order[(position + 1) % len(order)]
            angle = acute_angle(remaining[i], remaining[j]) if _cross2(remaining[i], remaining[j]) >= 0 else math.pi
            if best is None or angle < best[0]:
                best = (angle, i, j)
        assert best is not None
        _, i, j = best
        combined = (remaining[i][0] + remaining[j][0], remaining[i][1] + remaining[j][1])
        internal.append(combined)
        remaining = [f for k, f in enumerate(remaining) if k not in {i, j}] + [combined]
    return internal


def _line_interval(point: Point, direction: Point, polygon: Sequence[Point]) -> tuple[float, float] | None:
    """El tramo [t0, t1] de la recta point + t·direction dentro de un polígono convexo (Cyrus–Beck)."""
    area = sum(_cross2(polygon[k], polygon[(k + 1) % len(polygon)]) for k in range(len(polygon)))
    sign = 1.0 if area >= 0 else -1.0
    t0, t1 = -math.inf, math.inf
    for k, a in enumerate(polygon):
        b = polygon[(k + 1) % len(polygon)]
        edge = (b[0] - a[0], b[1] - a[1])
        inward = (-edge[1] * sign, edge[0] * sign)
        num = (point[0] - a[0]) * inward[0] + (point[1] - a[1]) * inward[1]
        den = direction[0] * inward[0] + direction[1] * inward[1]
        if abs(den) < _TOLERANCE:
            if num < 0:
                return None
            continue
        t = -num / den
        if den > 0:
            t0 = max(t0, t)
        else:
            t1 = min(t1, t)
    return (t0, t1) if t0 <= t1 else None


def axis_extent(point: Point, direction: Point, polygons: Sequence[Sequence[Point]]) -> float:
    """Hasta dónde llega, desde point y por direction, el tramo continuo del eje dentro de la unión de polígonos
    convexos (mm); 0 si point no está en ninguno. Da el límite de la zona nodal extendida sobre el eje de un tirante."""
    intervals = [iv for polygon in polygons if len(polygon) >= 3 and (iv := _line_interval(point, direction, polygon))]  # noqa: PLR2004
    reach = 0.0
    if not any(t0 <= _TOLERANCE <= t1 or t0 <= 0.0 <= t1 for t0, t1 in intervals):
        return 0.0
    changed = True
    while changed:
        changed = False
        for t0, t1 in intervals:
            if t0 <= reach + 1e-9 and t1 > reach:
                reach, changed = t1, True
    return reach
