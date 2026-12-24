"""Acomodo en planta de barras que se cruzan (D-221): dónde van las barras verticales de un contorno y dónde caben, entre ellas,
las horizontales de una franja o de una malla. Geometría pura, en mm; no conoce normas ni elementos.

Dos barras que se cruzan se pueden tocar (se amarran), pero no ocupar el mismo sitio: entre sus ejes queda al menos la suma de sus
radios. Un obstáculo es (posición de la barra vertical a lo ancho de la franja, su diámetro)."""

import math
from collections.abc import Callable, Sequence
from functools import lru_cache

Point = tuple[float, float]
Obstacle = tuple[float, float]

_SLACK = 1e-6  # mm
_CORNERS = 4
_BISECTIONS = 60
_TURNS = 400  # giros que se prueban en un paso de barra de un anillo; el obstáculo crece lo que se mueve entre dos


def _side_bars(line: Point, extra: int) -> tuple[int, int]:
    """Las barras por lado, sin las esquinas, en los lados paralelos a x y en los paralelos a y, para extra // 2 pares: el reparto
    con la menor separación máxima; a igual separación, el más parejo y luego el de más barras en los paralelos a y."""
    pairs = extra // 2
    options = []
    for along_x in range(pairs + 1):
        along_y = pairs - along_x
        widest = max(2 * line[0] / (along_x + 1), 2 * line[1] / (along_y + 1))
        options.append((round(widest, 6), abs(along_x - along_y), along_x, along_y))
    _, _, along_x, along_y = min(options)
    return along_x, along_y


def perimeter_points(line: Point, count: int) -> tuple[Point, ...]:
    """count barras en el rectángulo de semilados line, centrado en el origen, en orden antihorario desde (−x, −y): una en cada
    esquina y las demás repartidas por los lados, simétricas (_side_bars); si sobra una, en el lado de abajo o el de la izquierda, el
    que quede con la mayor separación. Con menos de cuatro, en esquinas opuestas primero."""
    a, b = line
    corners = [(-a, -b), (a, b), (a, -b), (-a, b)]
    if count < _CORNERS:
        return tuple(corners[:count])
    extra = count - _CORNERS
    along_x, along_y = _side_bars(line, extra)
    sides = [along_x, along_y, along_x, along_y]  # abajo, derecha, arriba, izquierda
    if extra % 2:
        sides[0 if 2 * a / (along_x + 1) > 2 * b / (along_y + 1) else 3] += 1
    out: list[Point] = []
    turn = [(-a, -b), (a, -b), (a, b), (-a, b), (-a, -b)]
    for (start, end), inner in zip(zip(turn[:-1], turn[1:], strict=True), sides, strict=True):
        steps = inner + 1
        out += [(start[0] + (end[0] - start[0]) * k / steps, start[1] + (end[1] - start[1]) * k / steps) for k in range(steps)]
    return tuple(out)


def _along(line: Point, point: Point) -> float:
    """El recorrido antihorario desde (−x, −y) hasta la proyección de point en el rectángulo de semilados line."""
    a, b = line
    x, y = max(-a, min(a, point[0])), max(-b, min(b, point[1]))
    gaps = {"bottom": abs(y + b), "right": abs(x - a), "top": abs(y - b), "left": abs(x + a)}
    side = min(gaps, key=lambda name: gaps[name])
    if side == "bottom":
        return x + a
    if side == "right":
        return 2 * a + y + b
    return 2 * a + 2 * b + a - x if side == "top" else 4 * a + 2 * b + b - y


def _at(line: Point, along: float) -> Point:
    a, b = line
    along %= 4 * (a + b)
    for length, point, step in ((2 * a, (-a, -b), (1.0, 0.0)), (2 * b, (a, -b), (0.0, 1.0)), (2 * a, (a, b), (-1.0, 0.0))):
        if along <= length:
            return point[0] + step[0] * along, point[1] + step[1] * along
        along -= length
    return -a, b - along


def interleaved_points(line: Point, count: int, others: Sequence[Point]) -> tuple[Point, ...]:
    """count barras en el rectángulo de semilados line, en los huecos que dejan others (las barras de otro contorno del mismo
    centro): repartidas parejo entre los huecos y, dentro de cada uno, a distancias iguales. Sin others, las de perimeter_points."""
    if not others:
        return perimeter_points(line, count)
    total = 4 * (line[0] + line[1])
    marks = sorted(_along(line, point) for point in others)
    gaps = [(start, (marks[(i + 1) % len(marks)] - start) % total or total) for i, start in enumerate(marks)]
    chosen = [index * len(gaps) // count for index in range(count)]
    out = []
    for gap, (start, length) in enumerate(gaps):
        own = chosen.count(gap)
        out += [_at(line, start + length * (k + 1) / (own + 1)) for k in range(own)]
    return tuple(out)


def across(start: Point, end: Point, points: Sequence[tuple[Point, float]], width: float) -> tuple[Obstacle, ...]:
    """Las barras verticales ((x, y), diámetro) que caen en la huella de una franja de start a end y ancho width, como obstáculos a
    lo ancho de ella (positivos a la izquierda de su eje), de menor a mayor."""
    length = math.dist(start, end)
    ux, uy = (end[0] - start[0]) / length, (end[1] - start[1]) / length
    out = []
    for (x, y), diameter in points:
        dx, dy = x - start[0], y - start[1]
        t, u = dx * ux + dy * uy, dy * ux - dx * uy
        if -diameter / 2 <= t <= length + diameter / 2 and abs(u) < (width + diameter) / 2:
            out.append((u, diameter))
    return tuple(sorted(out))


def next_free(position: float, diameter: float, obstacles: Sequence[Obstacle], step: int) -> float:
    """La primera posición libre desde position hacia la derecha (step = 1) o hacia la izquierda (−1)."""
    moved = True
    while moved:
        moved = False
        for centre, other in obstacles:
            reach = (diameter + other) / 2
            if abs(position - centre) < reach - _SLACK:
                position, moved = centre + step * reach, True
    return position


def slots(width: float, diameter: float, clear: float, obstacles: Sequence[Obstacle]) -> int:
    """Cuántas barras paralelas caben a lo ancho de una franja, a la separación libre clear entre sí y sin ocupar el sitio de los
    obstáculos: de izquierda a derecha, cada una en el primer sitio libre, que es el máximo."""
    limit, count = (width - diameter) / 2, 0
    position = next_free(-limit, diameter, obstacles, 1)
    while position <= limit + _SLACK:
        count += 1
        position = next_free(position + diameter + clear, diameter, obstacles, 1)
    return count


def even_positions(count: int, width: float, diameter: float) -> tuple[float, ...]:
    """count barras a lo ancho de una franja, de borde a borde; una sola, en el eje."""
    if count == 1:
        return (0.0,)
    room = width - diameter
    return tuple(-room / 2 + room * k / (count - 1) for k in range(count))


def fitted_positions(count: int, width: float, diameter: float, clear: float, obstacles: Sequence[Obstacle]) -> tuple[float, ...] | None:
    """Las posiciones de even_positions corridas lo menos posible para no ocupar el sitio de los obstáculos ni bajar de la separación
    libre clear (el menor corrimiento máximo); None si no caben. En el mismo orden."""
    ideal = even_positions(count, width, diameter)
    limit, pitch = (width - diameter) / 2, diameter + clear

    def swept(shift: float, step: int) -> list[float] | None:
        """Lo más a la izquierda (step = 1) o a la derecha (−1) que puede ir cada barra sin correrse más de shift."""
        out: list[float] = []
        for target in ideal if step == 1 else reversed(ideal):
            edge = max(step * target - shift, -limit)
            if out:
                edge = max(edge, step * out[-1] + pitch)
            place = step * next_free(step * edge, diameter, obstacles, step)
            if place > min(step * target + shift, limit) + _SLACK:
                return None
            out.append(step * place)
        return out

    if swept(width, 1) is None:
        return None
    low, high = 0.0, width
    if swept(0.0, 1) is None:
        for _ in range(_BISECTIONS):
            middle = (low + high) / 2
            low, high = (low, middle) if swept(middle, 1) is not None else (middle, high)
        high += 10 * _SLACK  # el límite, con holgura para barrerlo también desde la derecha
    else:
        high = 0.0
    first, last = swept(high, 1), swept(high, -1)
    assert first is not None and last is not None
    last.reverse()
    out: list[float] = []
    for target, left, right in zip(ideal, first, last, strict=True):
        edge = max(left, out[-1] + pitch) if out else left
        wanted = min(max(target, edge), right)
        options = [place for place in (next_free(wanted, diameter, obstacles, 1), next_free(wanted, diameter, obstacles, -1))
                   if edge - _SLACK <= place <= right + _SLACK]
        out.append(min(options, key=lambda place: (abs(place - target), place), default=left))
    return tuple(out)


def shifted_row(positions: Sequence[float], diameter: float, limits: tuple[float, float], obstacles: Sequence[Obstacle],
                kept: Callable[[Sequence[float]], Sequence[float]]) -> tuple[float, ...] | None:
    """Una fila de barras corrida entera, sin cambiar su separación, lo menos posible para que las que quedan (kept) no ocupen el sitio
    de los obstáculos; limits, el rango en que caben sus ejes. None si con ningún corrimiento se puede."""
    if not positions:
        return tuple(positions)
    low, high = limits[0] - positions[0], limits[1] - positions[-1]
    moves = {0.0} | {centre + side * (diameter + other) / 2 - position for centre, other in obstacles for side in (-1, 1)
                     for position in positions}
    for move in sorted(moves, key=lambda value: (abs(value), value)):
        if not low - _SLACK <= move <= high + _SLACK:
            continue
        row = tuple(position + move for position in positions)
        if all(abs(position - centre) >= (diameter + other) / 2 - _SLACK for position in kept(row) for centre, other in obstacles):
            return row
    return None


@lru_cache(maxsize=65536)
def ring_slots(width: float, offset: float, ring: tuple[float, int, float], diameter: float, clear: float) -> int:
    """Cuántas barras caben a lo ancho de una franja que atraviesa un anillo (radio, número, diámetro) con el centro a offset de su
    eje, con el giro más desfavorable del anillo. Se prueban _TURNS giros en un paso de barra; entre dos, una barra se mueve menos de
    medio paso de giro por el radio, y cada obstáculo crece eso, así que vale para cualquier giro (del lado de la seguridad)."""
    radius, count, own = ring
    step = 2 * math.pi / count / _TURNS
    swollen = own + radius * step  # medio paso a cada lado
    fewest = None
    for turn in range(_TURNS):
        obstacles = [(offset + radius * math.sin(step * turn + 2 * math.pi * k / count), swollen) for k in range(count)]
        found = slots(width, diameter, clear, obstacles)
        fewest = found if fewest is None else min(fewest, found)
    assert fewest is not None
    return fewest
