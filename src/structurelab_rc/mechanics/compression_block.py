"""El equilibrio de una sección rectangular con un bloque de compresión de esfuerzo uniforme y barras que solo tiran (D-215), en N y
mm. Neutro: el esfuerzo límite llega ya calculado.

La carga (N, N·ex, N·ey), con N en compresión positiva, se equilibra con la parte de la sección a un lado de una recta, con un
esfuerzo que no pasa del límite. Si el bloque solo basta, su centroide queda en la excentricidad y las barras no trabajan. Si no,
el esfuerzo es el límite y las barras, en las cuatro esquinas de su línea, toman la menor tracción total que cierra el equilibrio.
La condición de mínimo deja tres casos, continuos entre sí:

- tiran dos esquinas de un lado y la recta es paralela a él;
- tira una sola esquina y la recta es oblicua;
- con tracción neta que las barras equilibran solas, no hay bloque y el reparto es el de norma mínima.

Las ecuaciones se resuelven con momentos positivos (compresión hacia +x y +y) y el resultado se refleja."""

import math
from collections.abc import Callable
from dataclasses import dataclass

from structurelab_rc.mechanics.polygon import Point, area_centroid, clip
from structurelab_rc.mechanics.roots import find_root

CORNERS = ((-1, -1), (1, -1), (1, 1), (-1, 1))
_LEVEL = 1e-13  # tolerancia relativa del nivel de la recta
_ANGLE = 1e-14  # rad
_ZERO = 1e-12  # fracción de la carga
_RIGHT = math.pi / 2

Load = tuple[float, float, float]
Part = tuple[float, float, float]  # x, y (mm) y fuerza (N, compresión positiva)


@dataclass(frozen=True)
class BlockState:
    """El esfuerzo del bloque (MPa), la tracción de las barras en cada esquina de CORNERS (N) y las cuatro partes del bloque, en el
    mismo orden: su centroide y su fuerza. Sin bloque, parts va vacío."""

    stress: float
    tension: tuple[float, ...]
    parts: tuple[Part, ...]


@dataclass(frozen=True)
class _Section:
    """La sección, sus barras en ±line, la carga con los momentos positivos y el esfuerzo límite."""

    size: Point
    line: Point
    load: Load
    limit: float

    @property
    def outline(self) -> tuple[Point, ...]:
        return tuple((sx * self.size[0] / 2, sy * self.size[1] / 2) for sx, sy in CORNERS)

    @property
    def scale(self) -> float:
        return max(abs(self.load[0]), self.load[1] / self.size[0], self.load[2] / self.size[1])

    def reach(self, u: Point) -> float:
        """Lo más lejos que llega la sección en la dirección u, de componentes positivas."""
        return u[0] * self.size[0] / 2 + u[1] * self.size[1] / 2


Found = tuple[float, tuple[float, ...], tuple[Point, ...]]  # el esfuerzo, las tracciones y el contorno del bloque


def _towards(angle: float) -> Point:
    """La dirección de la compresión, exacta en los dos ejes."""
    if angle <= 0.0:
        return 1.0, 0.0
    return (0.0, 1.0) if angle >= _RIGHT else (math.cos(angle), math.sin(angle))


def _root(function: Callable[[float], float], low: float, high: float, tolerance: Callable[[float], float]) -> float:
    """La raíz de una función creciente entre low y high; el extremo, si no cambia de signo."""
    first, last = function(low), function(high)
    if first >= 0:
        return low
    if last <= 0:
        return high
    return find_root(function, (low, high), (first, last), tolerance)


def _alone(section: _Section) -> Found | None:
    """El bloque sin barras: su centroide en la excentricidad. None si la carga sale de la sección o el esfuerzo pasa del límite."""
    total, first_x, first_y = section.load
    if total <= 0 or first_x >= total * section.size[0] / 2 or first_y >= total * section.size[1] / 2:
        return None
    target = first_x / total, first_y / total
    outline = section.outline

    def cut(angle: float) -> tuple[tuple[Point, ...], Point, Point]:
        u = _towards(angle)
        reach, along = section.reach(u), u[0] * target[0] + u[1] * target[1]

        def ahead(level: float) -> float:
            area, x, y = area_centroid(clip(outline, u, level))
            return (u[0] * x + u[1] * y if area > 0 else reach) - along

        block = clip(outline, u, _root(ahead, -reach, reach, lambda _: _LEVEL * reach))
        _, x, y = area_centroid(block)
        return block, u, (x, y)

    def aside(angle: float) -> float:
        _, u, (x, y) = cut(angle)
        return u[0] * (y - target[1]) - u[1] * (x - target[0])

    block = outline if target == (0.0, 0.0) else cut(_root(aside, 0.0, _RIGHT, lambda _: _ANGLE))[0]
    stress = total / area_centroid(block)[0]
    return None if stress > section.limit else (stress, (0.0,) * len(CORNERS), block)


def _only_bars(section: _Section) -> Found | None:
    """La tracción neta que las barras equilibran sin concreto: el reparto de norma mínima, sin barras comprimidas."""
    pull, x, y = -section.load[0], section.load[1] / section.line[0], section.load[2] / section.line[1]
    if pull <= 0:
        return None
    tension = tuple((pull - sx * x - sy * y) / 4 for sx, sy in CORNERS)
    if min(tension) < 0:  # la esquina hacia la que va el momento no trabaja: quedan tres
        right, above = (pull - x) / 2, (pull - y) / 2
        tension = (pull - right - above, right, 0.0, above)
    return None if min(tension) < 0 else (0.0, tension, ())


def _side(section: _Section, axis: int) -> Found | str:
    """Dos esquinas del lado opuesto a la compresión, con el bloque paralelo a él (axis: 0, compresión hacia +x; 1, hacia +y). El
    motivo si no vale: "none", la sección no resiste; "other", no es este caso."""
    size, line, width = section.size[axis], section.line[axis], section.size[1 - axis] * section.limit
    needed = section.load[1 + axis] + section.load[0] * line  # el momento respecto a las barras que tiran
    if needed <= 0:
        return "other"
    lever = size / 2 + line
    inside = lever * lever - 2 * needed / width
    if inside < 0:
        return "none"
    depth = 2 * needed / width / (lever + math.sqrt(inside))
    total, shift = width * depth - section.load[0], section.load[2 - axis] / section.line[1 - axis]
    if total < 0 or total < shift:
        return "other"
    near, far = (total + shift) / 2, (total - shift) / 2
    u = (1.0, 0.0) if axis == 0 else (0.0, 1.0)
    return section.limit, (near, 0.0, 0.0, far) if axis == 0 else (near, far, 0.0, 0.0), clip(section.outline, u, size / 2 - depth)


def _corner(section: _Section) -> Found | None:
    """Una sola esquina, la opuesta a la compresión, con la recta oblicua: los momentos del bloque respecto a ella igualan los de la
    carga. None si en alguna dirección el concreto no alcanza: entonces ninguna recta equilibra sin comprimir barras."""
    (lx, ly), (total, first_x, first_y), limit, outline = section.line, section.load, section.limit, section.outline
    needed = first_x + total * lx, first_y + total * ly
    short = False

    def about(u: Point, level: float) -> Point:
        area, x, y = area_centroid(clip(outline, u, level))
        return limit * area * (x + lx) - needed[0], limit * area * (y + ly) - needed[1]

    def level_at(u: Point) -> float:
        nonlocal short
        reach, lowest = section.reach(u), -(u[0] * lx + u[1] * ly)

        def missing(level: float) -> float:  # creciente con level: el momento baja al achicar el bloque
            x, y = about(u, level)
            return -(u[0] * x + u[1] * y)

        short = short or missing(lowest) > 0
        return _root(missing, lowest, reach, lambda _: _LEVEL * reach)

    def aside(angle: float) -> float:
        u = _towards(angle)
        x, y = about(u, level_at(u))
        return u[0] * y - u[1] * x

    angle = _root(aside, 0.0, _RIGHT, lambda _: _ANGLE)
    u = _towards(angle)
    block = clip(outline, u, level_at(u))
    pull = limit * area_centroid(block)[0] - total
    if short or pull < -_ZERO * section.scale:  # cerraría solo con esa esquina comprimida
        return None
    return limit, (max(pull, 0.0), 0.0, 0.0, 0.0), block


def _solve(section: _Section) -> Found | None:
    found = _alone(section) or _only_bars(section)
    if found is not None:
        return found
    for axis in (0, 1):
        side = _side(section, axis)
        if side == "none":
            return None
        if not isinstance(side, str):
            return side
    return _corner(section)


def _quarters(block: tuple[Point, ...], stress: float) -> tuple[Part, ...]:
    """Las cuatro partes del bloque, en el orden de CORNERS: las que dejan las paralelas a los ejes por su centroide."""
    _, cx, cy = area_centroid(block)
    out = []
    for sx, sy in CORNERS:
        area, x, y = area_centroid(clip(clip(block, (float(sx), 0.0), sx * cx), (0.0, float(sy)), sy * cy))
        if area > 0:
            out.append((x, y, stress * area))
    return tuple(out)


def block_state(size: Point, line: Point, load: Load, limit: float) -> BlockState | None:
    """El bloque y la tracción de las barras de una sección size con las barras en (±line[0], ±line[1]) y la carga
    load = (N, N·ex, N·ey); limit, el esfuerzo del concreto (MPa). None si el concreto no alcanza para ninguna tracción."""
    sx, sy = (-1.0 if load[1] < 0 else 1.0), (-1.0 if load[2] < 0 else 1.0)
    section = _Section(size, line, (load[0], abs(load[1]), abs(load[2])), limit)
    if section.scale == 0:
        return BlockState(0.0, (0.0,) * len(CORNERS), ())
    found = _solve(section)
    if found is None:
        return None
    stress, tension, block = found
    order = [CORNERS.index((round(sx * a), round(sy * b))) for a, b in CORNERS]  # la esquina reflejada de cada una
    pulls = [value if value > _ZERO * section.scale else 0.0 for value in tension]
    parts = _quarters(block, stress) if block else ()
    if len(parts) == len(CORNERS):
        parts = tuple((sx * parts[i][0], sy * parts[i][1], parts[i][2]) for i in order)
    else:
        parts = tuple((sx * x, sy * y, force) for x, y, force in parts)
    return BlockState(stress, tuple(pulls[i] for i in order), parts)
