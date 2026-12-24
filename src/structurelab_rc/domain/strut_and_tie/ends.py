"""Los extremos de las barras de los tirantes de una región 2D (D-196, D-221): hasta dónde llegan, hacia dónde se dobla su gancho y
cuánto alto hay para la pata. Los comparten la selección de las barras, la verificación de la pata y el despiece."""

import math
from collections.abc import Mapping, Sequence

from structurelab_rc.domain.basis import Basis
from structurelab_rc.domain.check import Check
from structurelab_rc.domain.footing.detailing import leg_length
from structurelab_rc.domain.status import Status
from structurelab_rc.domain.strut_and_tie.details import TieBars
from structurelab_rc.mechanics.polygon import Point, area_centroid, contains, ray_exit
from structurelab_rc.model.strut_and_tie import StmRegion

HOOK_FIT = "Gancho: cabida de la pata"
_PROBE = 100.0  # mm: punto de prueba del lado del gancho
_SLACK = 1e-6  # mm


def polygons(region: StmRegion) -> tuple[tuple[Point, ...], ...]:
    return (tuple(region.outline), *(tuple(opening) for opening in region.openings))


def _inside(region: StmRegion, point: Point) -> bool:
    return contains(point, region.outline) and not any(contains(point, opening) for opening in region.openings)


def hook_side(region: StmRegion, end: Point, along: Point) -> Point:
    """La normal al eje en el extremo hacia el concreto: la del lado con concreto; con los dos, la que mira al centroide."""
    normal = (-along[1], along[0])
    _, cx, cy = area_centroid(region.outline)
    sides = [side for side in (normal, (-normal[0], -normal[1]))
             if _inside(region, (end[0] + _PROBE * side[0], end[1] + _PROBE * side[1]))]
    if len(sides) == 1:
        return sides[0]
    toward = (cx - end[0]) * normal[0] + (cy - end[1]) * normal[1]
    return normal if toward >= 0 else (-normal[0], -normal[1])


def unit(a: Point, b: Point) -> Point:
    length = math.hypot(b[0] - a[0], b[1] - a[1]) or 1.0
    return (b[0] - a[0]) / length, (b[1] - a[1]) / length


def extended(region: StmRegion, point: Point, outward: Point) -> Point:
    """El extremo de la barra: desde el nudo, por outward, hasta la cara menos el recubrimiento lateral."""
    reach = ray_exit(point, outward, polygons(region))
    reach = 0.0 if math.isinf(reach) else max(reach - region.reinforcement.side_cover, 0.0)
    return point[0] + reach * outward[0], point[1] + reach * outward[1]


def leg_room(region: StmRegion, axis: Sequence[Point]) -> float:
    """El alto para la pata del gancho de una barra con ese eje (sus nudos), el menor de sus dos extremos (D-221): desde el eje de la
    barra, hacia donde se dobla, hasta la cara o la abertura menos el recubrimiento, en mm. La pata se mide desde la cara exterior de
    la barra: el medio diámetro que falta queda del lado de la seguridad."""
    rooms = []
    for point, inner in ((axis[0], axis[1]), (axis[-1], axis[-2])):
        outward = unit(inner, point)
        end = extended(region, point, outward)
        reach = ray_exit(end, hook_side(region, end, (-outward[0], -outward[1])), polygons(region))
        rooms.append(0.0 if math.isinf(reach) else reach - region.reinforcement.side_cover)
    return max(min(rooms), 0.0)


def leg_check(basis: Basis, region: StmRegion, ties: Mapping[str, tuple[TieBars, float]]) -> list[Check]:
    """La pata más apretada de los ganchos de los tirantes, frente a su alto (D-221): ties son, por tirante, sus barras y leg_room."""
    items = [(length, room, f"{name}, {bars.designation}") for name, (bars, room) in ties.items()
             if (length := leg_length(basis, bars.designation, bars.end)) > 0]
    if not items:
        return []
    length, room, label = max(items, key=lambda item: item[0] - item[1])
    clause = f"{basis.profile.detailing.clauses()['hook']}; cabe en la region (D-221)"
    return [Check(HOOK_FIT, Status.PASS if length <= room + _SLACK else Status.FAIL, clause=clause, demand=length,
                  capacity=room, unit="mm", note=label)]
