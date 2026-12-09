"""Vistas de una región de bielas y tirantes (fase F6c, D-196) en el formato de los demás elementos (D-150, D-158): capas
de la plantilla, una por diámetro de barra, rótulos con la L de la cartilla y su marca, cotas en metros y la cartilla con
croquis. La geometría de las barras sale de domain/strut_and_tie/detailing.py (StmBar); el dibujo usa las piezas neutras
de drawing/views.py.

Ejes: los de la región (x, y en el plano, mm), en alzado.

- Refuerzo de los tirantes: el contorno y las aberturas, cada barra por su eje con las patas de los ganchos de la
  cartilla dobladas hacia el concreto, las cotas generales y un rótulo por barra, apilados a la derecha con su llamada.
- Malla: el contorno y las aberturas, todas las barras a 0° y 90° y un rótulo por marca, apilados a la derecha con una
  llamada a una barra de la marca.
- Cartilla con croquis.
"""

import math

from structurelab_rc.detailing.schedule import BarRun, Piece, ScheduleRow, run_marks
from structurelab_rc.domain.strut_and_tie.detailing import TIE_GROUP, StmBar
from structurelab_rc.drawing.model import DIMENSIONS, OUTLINE, Drawing, Entity, Leader, Point, Polyline, View, bar_layer, metres
from structurelab_rc.drawing.views import cartilla_view, measure, piece_legs, view_title
from structurelab_rc.model.strut_and_tie import StmRegion

_LABEL_STEP = 1.8  # separación de los rótulos apilados, en alturas de texto
_SAME = 0.5  # mm: una polilínea que mide la longitud de corte lleva su marca


def region_title(region: StmRegion) -> str:
    """El título del elemento en el DXF: el id y el espesor."""
    return f"{region.id} e={metres(region.thickness)}"


def _concrete(region: StmRegion) -> list[Entity]:
    return [Polyline(OUTLINE, tuple(region.outline), closed=True),
            *(Polyline(OUTLINE, tuple(opening), closed=True) for opening in region.openings)]


def _drawn(bar: StmBar, piece: Piece | None) -> tuple[Point, ...]:
    """El eje de la barra con las patas de sus ganchos (las B y C de la cartilla) dobladas hacia el concreto."""
    points = list(bar.path)
    if piece is None:
        return tuple(points)
    start, _, end = piece_legs(piece)
    first, last = bar.hook_sides
    if first is not None and start > 0:
        points.insert(0, (points[0][0] + start * first[0], points[0][1] + start * first[1]))
    if last is not None and end > 0:
        points.append((points[-1][0] + end * last[0], points[-1][1] + end * last[1]))
    return tuple(points)


def _length(points: tuple[Point, ...]) -> float:
    return sum(math.dist(a, b) for a, b in zip(points[:-1], points[1:], strict=True))


def _middle(path: tuple[Point, ...]) -> Point:
    """El punto medio del tramo más largo del eje."""
    a, b = max(zip(path[:-1], path[1:], strict=True), key=lambda pair: math.dist(*pair))
    return (a[0] + b[0]) / 2, (a[1] + b[1]) / 2


def _box(region: StmRegion) -> tuple[float, float, float, float]:
    xs, ys = [x for x, _ in region.outline], [y for _, y in region.outline]
    return min(xs), min(ys), max(xs), max(ys)


def _bars_view(drawing: Drawing, region: StmRegion, items: list[tuple[StmBar, tuple[str, ...], list[Piece]]],
               names: tuple[str, str], per_mark: bool) -> View:
    """Una vista con el concreto, las barras de items (barra, marcas, piezas de la cartilla) y los rótulos apilados a la
    derecha: uno por barra o, con per_mark, uno por marca con la cantidad total."""
    view = View(*names, _concrete(region))
    x0, y0, x1, y1 = _box(region)
    height, gap = drawing.text_height(small=True), drawing.gap()
    labels: dict[str, tuple[Point, str, int, tuple[str, ...]]] = {}
    for bar, marks, pieces in items:
        piece = pieces[0] if len(pieces) == 1 else None
        points = _drawn(bar, piece)
        mark = marks[0] if piece is not None and abs(_length(points) - piece.cut_length) < _SAME else ""
        view.entities.append(Polyline(bar_layer(bar.run.designation), points, mark=mark))
        key = ", ".join(marks) if per_mark else f"{bar.run.group} {', '.join(marks)}"
        if key not in labels:  # la llamada va a la primera barra de la marca (con per_mark) o a su barra
            lengths = "+".join(metres(item.cut_length) for item in pieces)
            labels[key] = (_middle(bar.path), f"{bar.run.designation} L={lengths} ({', '.join(marks)})", 0, marks)
        target, text, count, own = labels[key]
        labels[key] = (target, text, count + bar.run.count, own)
    ordered = sorted(labels.values(), key=lambda value: (-value[0][1], value[0][0]))
    for index, (target, text, count, own) in enumerate(ordered):
        at = (x1 + 2 * gap, y1 - index * _LABEL_STEP * height)
        view.entities.append(Leader(DIMENSIONS, at, f"{count}{text}", height, (target,), own if len(own) == 1 else ()))
    view.entities += [measure(((x0, y1), (x1, y1)), (0.0, 1.0), gap, height), measure(((x0, y0), (x0, y1)), (-1.0, 0.0), gap, height)]
    view_title(drawing, view)
    return view


def stm_views(drawing: Drawing, region: StmRegion, runs: list[BarRun], rows: tuple[list[ScheduleRow], float], units: int, *,  # noqa: PLR0913
              bars: tuple[StmBar, ...]) -> list[View]:
    """Las vistas del tipo de una región (D-196): refuerzo de los tirantes, malla y cartilla; rows = (cartilla, longitud
    comercial); units, las veces que se construye el tipo (D-159); bars, las barras de region_bars en el orden de runs."""
    schedule, stock = rows
    by_mark = {row.mark: row.piece for row in schedule}
    marks = run_marks(region.id, runs, stock)
    drawing.titles[region.id] = region_title(region)
    items = [(bar, own, [by_mark[mark] for mark in own]) for bar, own in zip(bars, marks, strict=True)]
    ties = [item for item in items if item[0].run.group.startswith(TIE_GROUP)]
    mesh = [item for item in items if not item[0].run.group.startswith(TIE_GROUP)]
    views = [_bars_view(drawing, region, ties, ("tirantes", "Refuerzo de los tirantes"), per_mark=False) if ties else None,
             _bars_view(drawing, region, mesh, ("malla", "Malla del refuerzo distribuido"), per_mark=True) if mesh else None,
             cartilla_view(drawing, region.id, schedule, units)]
    return [view for view in views if view is not None and view.entities]
