"""El acomodo en planta del armado que propone el STM del cabezal (D-221, decisiones del usuario): ninguna barra ocupa el sitio de
otra. Dos barras que se cruzan se pueden tocar.

- **Franjas:** a lo ancho, sus barras van de borde a borde y se corren lo menos posible para pasar entre las barras verticales que las
  cruzan: las que entran bajo las columnas (cara superior y capas de adentro; las inferiores quedan bajo los ganchos, D-213) y las del
  pilote (cara inferior y capas de adentro).
- **Barras del pilote:** las que declara `pile.anchorage` o propone el STM, en un anillo (o un contorno cuadrado) a su recubrimiento
  más su refuerzo transversal, el menor que el perfil admite. En obra no se controla el giro de la canasta de un pilote circular: la
  franja tiene que caber con cualquiera, en cada pilote por separado (entre uno y otro la barra se acomoda). Por eso los planos las
  muestran sin correr y la memoria pide correrlas en obra. Sin esas barras no hay nada que revisar.
- **Patas de los ganchos bajo la columna:** hacia adentro y en dos niveles, primero las que van a lo largo de x (con las esquinas) y
  encima las de y; dos opuestas pasan una al lado de la otra con un giro pequeño (starters.py).
- **Malla superior:** cada fila se corre entera, sin cambiar la separación (footing/mesh.py).

Lo que no cabe da FAIL con el motivo. No se revisan las patas contra las barras de un pilote que quede bajo la columna, la mala
ubicación de los pilotes ni la malla de fondo en su cruce con las barras del pilote, que se corre en obra."""

import math
from collections.abc import Iterable, Sequence
from itertools import combinations

from structurelab_rc.domain.basis import Basis
from structurelab_rc.domain.check import Check
from structurelab_rc.domain.footing.bands import BOTTOM, TOP, Strip, band_lines, cap_layers, per_layer
from structurelab_rc.domain.footing.mesh import mat_rows
from structurelab_rc.domain.footing.verticals import group_points, vertical_points
from structurelab_rc.domain.pile_cap.side_mesh import side_mesh_checks
from structurelab_rc.domain.pile_cap.starters import Leg, bar_legs
from structurelab_rc.domain.status import Status
from structurelab_rc.mechanics.bar_placing import (
    Point,
    across,
    perimeter_points,
    ring_slots,
    slots,
)
from structurelab_rc.mechanics.stm.solid import segment_distance
from structurelab_rc.model.footing import Band
from structurelab_rc.model.pile_cap import PileCap

CLASH = "Barras: choque en planta"
_CLAUSE = "criterio del modulo (D-221)"
_SLACK = 1e-4  # mm
_ROUND = 6  # decimales de la excentricidad del pilote respecto a la franja: el ruido numérico no repite el cálculo


def _diameters(basis: Basis) -> dict[str, float]:
    return {bar.designation: bar.diameter_mm for bar in basis.bars}


def _pile_cover(basis: Basis, cap: PileCap) -> tuple[float, bool]:
    """El recubrimiento de las barras del pilote hasta su refuerzo transversal (mm) y si es el declarado; si no, el mínimo del perfil."""
    declared = cap.pile.cover
    return (basis.profile.detailing.pile_min_cover(), False) if declared is None else (declared, True)


def pile_ring(basis: Basis, cap: PileCap) -> tuple[float, int, float] | None:
    """Las barras del pilote: (distancia de su eje al centro, o al lado del contorno si es cuadrado, número, diámetro); None si el
    cabezal no las tiene. Al recubrimiento, declarado o el mínimo del perfil, se suma el refuerzo transversal (D-221)."""
    bars = cap.pile.anchorage
    if bars is None:
        return None
    detailing, diameters = basis.profile.detailing, _diameters(basis)
    own = diameters[bars.designation]
    cover, _ = _pile_cover(basis, cap)
    return max(cap.pile.size / 2 - cover - diameters[detailing.min_column_tie(own)] - own / 2, 0.0), bars.count, own


def strip_slots(basis: Basis, cap: PileCap, strip: Strip, face: str, diameter: float) -> int | None:
    """Cuántas barras de ese diámetro caben en una capa de la franja entre las barras verticales que la cruzan; None si ninguna."""
    start, end, width = strip
    clear = cap.stm.reinforcement.clear_spacing
    found: list[int] = []
    ring = pile_ring(basis, cap)
    if face != TOP and ring is not None:
        found += [count for pile in cap.piles if (count := _pile_slots(cap, strip, (pile.x, pile.y), ring, diameter)) is not None]
    if face != BOTTOM:
        diameters = _diameters(basis)
        obstacles = across(start, end, [point for column in cap.columns for point in vertical_points(column, diameters)], width)
        if obstacles:
            found.append(slots(width, diameter, clear, obstacles))
    return min(found, default=None)


def _pile_slots(cap: PileCap, strip: Strip, centre: Point, ring: tuple[float, int, float], diameter: float) -> int | None:
    start, end, width = strip
    radius, count, own = ring
    clear, length = cap.stm.reinforcement.clear_spacing, math.dist(start, end)
    if cap.pile.shape == "square":
        points = [((centre[0] + x, centre[1] + y), own) for x, y in perimeter_points((radius, radius), count)]
        obstacles = across(start, end, points, width)
        return slots(width, diameter, clear, obstacles) if obstacles else None
    ux, uy = (end[0] - start[0]) / length, (end[1] - start[1]) / length
    dx, dy = centre[0] - start[0], centre[1] - start[1]
    along, offset = dx * ux + dy * uy, dy * ux - dx * uy
    reach = radius + own / 2
    if not -reach <= along <= length + reach or abs(offset) >= width / 2 + reach:
        return None
    return ring_slots(width, round(abs(offset), _ROUND), ring, diameter, clear)


def _faces(cap: PileCap) -> list[tuple[str, tuple[Band, ...]]]:
    mats = [(face, mat.bands) for face, mat in ((BOTTOM, cap.bottom), (TOP, cap.top)) if mat is not None]
    return mats + [(face, layer.bands) for face, layer in cap_layers(cap)]


def _check(cap: PileCap, given: tuple[float, float], unit: str, note: str, failed: bool | None = None) -> Check:
    demand, capacity = given
    wrong = demand > capacity + _SLACK if failed is None else failed
    return Check(CLASH, Status.FAIL if wrong else Status.PASS, clause=_CLAUSE, member=cap.id, demand=demand, capacity=capacity, unit=unit,
                 note=note)


def _strip_checks(basis: Basis, cap: PileCap) -> list[Check]:
    """La franja más apretada de cada cara: las barras de una capa frente a las que caben entre las verticales."""
    diameters, out = _diameters(basis), []
    for face, bands in _faces(cap):
        items = []
        for number, band in enumerate(bands, start=1):
            room = strip_slots(basis, cap, (band.start, band.end, band.width), face, diameters[band.designation])
            if room is not None:
                items.append((per_layer(band) - room, per_layer(band), room, f"franja {face} {number}: {band.count} {band.designation}"))
        if items:
            _, own, room, label = max(items)
            cover, given = _pile_cover(basis, cap)
            pile = f"las barras del pilote (recubrimiento de {cover:g} mm{'' if given else ', supuesto'}), con cualquier giro de su canasta"
            between = {BOTTOM: pile, TOP: "las barras verticales de la columna"}.get(face, "las barras verticales")
            out.append(_check(cap, (own, room), "", f"{label}, barras por capa entre {between}"))
    return out


def _shared_level_checks(basis: Basis, cap: PileCap) -> list[Check]:
    """FAIL si las barras de dos franjas del mismo nivel se tocan: las que se cruzan van en niveles distintos (D-201)."""
    diameters, out = _diameters(basis), []
    for face, bands in _faces(cap):
        for (i, one), (j, two) in combinations(enumerate(bands, start=1), 2):
            if one.level != two.level:
                continue
            needed = (diameters[one.designation] + diameters[two.designation]) / 2
            apart = min(segment_distance(*a, *b) for a in band_lines(basis, cap, one, face) for b in band_lines(basis, cap, two, face))
            if apart < needed - _SLACK:
                out.append(_check(cap, (needed, apart), "mm", f"franjas {face} {i} y {j}, en el mismo nivel: distancia entre ejes"))
    return out


def _nearest(legs: Iterable[tuple[Leg, Leg]]) -> tuple[float, float, str] | None:
    """La pareja de patas del mismo nivel más apretada: (distancia necesaria, distancia, rótulo)."""
    items = [(segment_distance(a.start, a.end, b.start, b.end), (a.diameter + b.diameter) / 2) for a, b in legs]
    if not items:
        return None
    apart, needed = min(items, key=lambda item: item[0] - item[1])
    return needed, apart, "patas de los ganchos del mismo nivel"


def _vertical_checks(basis: Basis, cap: PileCap) -> list[Check]:
    """Las barras que entran bajo cada columna: entre sí y las patas de sus ganchos, de cada nivel."""
    diameters, out = _diameters(basis), []
    for column in cap.columns:
        points = [(point, diameters[item.designation]) for item in column.starters for point in group_points(column)[item.group]]
        if not points:
            continue
        found = [((a[1] + b[1]) / 2, math.dist(a[0], b[0]), "barras verticales") for a, b in combinations(points, 2)]
        legs = bar_legs(basis, column)
        pair = _nearest((a, b) for a, b in combinations(legs, 2) if a.along == b.along)
        # las barras con la pata a lo largo de y empiezan encima de las patas de x, si están en dos niveles
        above = {leg.start for leg in legs if leg.along == "y"} if any(item.rise > 0 for item in column.starters) else set()
        shanks = [((leg.diameter + diameter) / 2, segment_distance(leg.start, leg.end, point, point), "una pata y la barra de al lado")
                  for leg in legs for point, diameter in points if point != leg.start and not (leg.along == "x" and point in above)]
        found += ([pair] if pair is not None else []) + shanks
        if found:
            needed, apart, label = min(found, key=lambda item: item[1] - item[0])
            out.append(_check(cap, (needed, apart), "mm", f"columna {column.id}, {label}: distancia entre ejes"))
    return out


def clashing_rows(basis: Basis, cap: PileCap) -> list[tuple[str, float, float]]:
    """Las filas de la malla superior con una barra en el sitio de una vertical: (dirección, distancia necesaria, distancia)."""
    if cap.top is None:
        return []
    diameters, out = _diameters(basis), []
    points = [point for column in cap.columns for point in vertical_points(column, diameters)]
    for direction, row in mat_rows(cap, cap.top, basis.bars).items():
        axis = 1 if direction == "x" else 0
        pairs = [((row.diameter + own) / 2, abs(position - point[axis])) for position in row.positions for point, own in points]
        if pairs:
            needed, apart = min(pairs, key=lambda item: item[1] - item[0])
            if apart < needed - _SLACK:
                out.append((direction, needed, apart))
    return out


def placing_checks(basis: Basis, cap: PileCap) -> list[Check]:
    """El acomodo del armado propuesto (D-221): franjas, barras verticales y sus patas, franjas del mismo nivel, malla superior y
    malla de las caras laterales (D-229)."""
    rows = [_check(cap, (needed, apart), "mm", f"malla superior {direction} con las barras de la columna: distancia entre ejes")
            for direction, needed, apart in clashing_rows(basis, cap)]
    return [*_strip_checks(basis, cap), *_vertical_checks(basis, cap), *_shared_level_checks(basis, cap), *rows,
            *side_mesh_checks(basis, cap)]


def overlapping(a: Strip, b: Strip) -> bool:
    """Si las huellas en planta de dos franjas se montan (ejes separadores de dos rectángulos): van en niveles distintos aunque sus ejes
    no se crucen (D-221)."""
    def corners(strip: Strip) -> Sequence[Point]:
        (x0, y0), (x1, y1), width = strip
        length = math.dist(strip[0], strip[1])
        nx, ny = -(y1 - y0) / length * width / 2, (x1 - x0) / length * width / 2
        return (x0 + nx, y0 + ny), (x1 + nx, y1 + ny), (x1 - nx, y1 - ny), (x0 - nx, y0 - ny)

    first, second = corners(a), corners(b)
    for own in (first, second):
        for p, q in ((own[0], own[1]), (own[1], own[2])):
            ex, ey = q[0] - p[0], q[1] - p[1]
            size = math.hypot(ex, ey)
            one = [(x * ex + y * ey) / size for x, y in first]
            two = [(x * ex + y * ey) / size for x, y in second]
            if max(one) <= min(two) + _SLACK or max(two) <= min(one) + _SLACK:
                return False
    return True
