"""Las franjas del STM en el plano del cabezal (D-223, pedido del usuario: separar vistas para que se lean).

- **Plantas:** una por cara con franjas (inferior, intermedia, de los pilotes, D-225, y superior), aparte de las de la malla; si una
  cara tiene más de cuatro y las hay rectas y oblicuas, dos. Cada barra de una capa en su sitio y con su largo (D-221, D-222), el
  código de la franja (I1, M1, T1, S1…) en un círculo fuera del contorno y las cotas de los ejes de las franjas rectas a los bordes. Se
  ven las barras verticales que las cruzan: en la superior y las capas de adentro, las de la columna; en la inferior y las capas de
  adentro, las del pilote. Las de un pilote circular, como el círculo a trazos en que van: el giro de su canasta no se conoce.
- **Cortes:** los puntos de las barras que cruzan el plano, con el código de su franja, y las franjas paralelas a él que lo tocan.
- **Cuadro de franjas:** barras, ancho, cota, largo de corte y marca, por franja y por largo."""

import math

from structurelab_rc.detailing.schedule import BarRun
from structurelab_rc.domain.basis import Basis
from structurelab_rc.domain.footing.bands import BOTTOM, MIDDLE, PILES, TOP, band_lines, cap_layers
from structurelab_rc.domain.footing.drawing import STRIP
from structurelab_rc.domain.footing.verticals import vertical_points
from structurelab_rc.domain.pile_cap.placing import pile_ring
from structurelab_rc.drawing.model import (
    DIMENSIONS,
    LABELS,
    PILE_CAP,
    Circle,
    Drawing,
    Entity,
    Leader,
    Line,
    Polyline,
    Text,
    View,
    bar_layer,
    metres,
)
from structurelab_rc.drawing.views import CUT_DOT, Marked, chain, column_rectangle, measure, table_view, view_title
from structurelab_rc.mechanics.bar_placing import Point, perimeter_points
from structurelab_rc.mechanics.polygon import ray_exit
from structurelab_rc.model.footing import Band
from structurelab_rc.model.pile_cap import PileCap

_CODES = {BOTTOM: "I", MIDDLE: "M", PILES: "T", TOP: "S"}
_MARK = 3.0  # mm de papel: radio del círculo del código de una franja
_FEW = 4  # hasta estas franjas, las rectas y las oblicuas de una cara van en la misma planta
_STEEP = math.radians(44.0)  # desde esta inclinación, el código va en el extremo de arriba
_STRAIGHT = math.radians(1.0)  # una franja a menos de esto de un eje se acota desde los bordes
_TABLE = (("Franja", 14.0), ("Barras", 16.0), ("Capas", 12.0), ("Ancho (m)", 18.0), ("z (m)", 14.0), ("L corte (m)", 22.0), ("Marca", 24.0))


def _faces(cap: PileCap) -> list[tuple[str, tuple[Band, ...]]]:
    owners = ((BOTTOM, cap.bottom.bands), *((face, layer.bands) for face, layer in cap_layers(cap)),
              (TOP, () if cap.top is None else cap.top.bands))
    return [(face, bands) for face, bands in owners if bands]


def _parallel(band: Band, axis: str) -> bool:
    turn = band.angle if axis == "x" else abs(math.pi / 2 - band.angle)
    return min(turn, math.pi - turn) <= _STRAIGHT


def _vertical_bars(cap: PileCap, basis: Basis, face: str) -> list[Entity]:
    """Las barras verticales que cruzan las franjas de una cara (D-221)."""
    diameters = {bar.designation: bar.diameter_mm for bar in basis.bars}
    names = {diameter: name for name, diameter in diameters.items()}
    entities: list[Entity] = []
    if face != BOTTOM:
        entities += [Circle(bar_layer(names[diameter]), point, diameter / 2)
                     for column in cap.columns for point, diameter in vertical_points(column, diameters)]
    ring = pile_ring(basis, cap) if face != TOP else None
    if ring is None:
        return entities
    line, count, own = ring
    for pile in cap.piles:
        if cap.pile.shape == "circular":
            entities.append(Circle(bar_layer(names[own]), (pile.x, pile.y), line, filled=False, dashed=True))
        else:
            entities += [Circle(bar_layer(names[own]), (pile.x + x, pile.y + y), own / 2) for x, y in perimeter_points((line, line), count)]
    return entities


def _code_at(drawing: Drawing, cap: PileCap, band: Band, taken: list[Point]) -> tuple[Point, Point]:
    """El comienzo de la llamada, en el borde del contorno sobre el eje de la franja, y el centro del círculo de su código, en la
    prolongación del eje: por el extremo de la derecha o, en las empinadas, por el de arriba, y sin montarse en otro."""
    first, last = sorted((band.start, band.end), key=lambda point: point[1] if _STEEP <= band.angle <= math.pi - _STEEP else point[0])
    length = math.dist(first, last)
    ux, uy = (last[0] - first[0]) / length, (last[1] - first[1]) / length
    middle = (first[0] + last[0]) / 2, (first[1] + last[1]) / 2
    radius = drawing.paper(_MARK)
    edge = ray_exit(middle, (ux, uy), (cap.outline,))
    reach = edge + 1.5 * radius
    while any(math.dist((middle[0] + reach * ux, middle[1] + reach * uy), other) < 2.2 * radius for other in taken):
        reach += radius
    return (middle[0] + (edge - cap.cover) * ux, middle[1] + (edge - cap.cover) * uy), (middle[0] + reach * ux, middle[1] + reach * uy)


def _plan(drawing: Drawing, cap: PileCap, basis: Basis, given: tuple[str, str, dict[int, Band]]) -> View:
    """Las franjas de given = (cara, «», «rectas» u «oblicuas», número → franja)."""
    face, kind, numbered = given
    bands = list(numbered.values())
    height, gap = drawing.text_height(small=True), drawing.gap()
    columns: list[Entity] = [Polyline(DIMENSIONS, column_rectangle(
        (column.offset_x - column.cx / 2, column.offset_y - column.cy / 2),
        (column.offset_x + column.cx / 2, column.offset_y + column.cy / 2)).points, closed=True, dashed=True) for column in cap.columns]
    level = "".join(f" z={layer.level / 1000:.2f}" for name, layer in cap_layers(cap) if name == face)
    view = View(f"planta_franjas_{face}{'_' if kind else ''}{kind}", f"Franjas del STM, capa {face} {cap.id}{level} {kind}".strip(),
                [Polyline(PILE_CAP, tuple(cap.outline), closed=True), *columns, *_vertical_bars(cap, basis, face)])
    taken: list[Point] = []
    radius = drawing.paper(_MARK)
    for number, band in numbered.items():
        view.entities += [Polyline(bar_layer(band.designation), line) for line in band_lines(basis, cap, band, face)]
        end, at = _code_at(drawing, cap, band, taken)
        taken.append(at)
        share = 1 - radius / math.dist(end, at)
        view.entities += [Line(DIMENSIONS, end, (end[0] + share * (at[0] - end[0]), end[1] + share * (at[1] - end[1]))),
                          Circle(DIMENSIONS, at, radius, filled=False),
                          Text(LABELS, (at[0], at[1] - height / 2), f"{_CODES[face]}{number}", height, align="center")]
    x0, x1, y0, y1 = -cap.lx / 2, cap.lx / 2, -cap.ly / 2, cap.ly / 2
    across = [(band.start[0] + band.end[0]) / 2 for band in bands if _parallel(band, "y")]
    along = [(band.start[1] + band.end[1]) / 2 for band in bands if _parallel(band, "x")]
    for stops, line, side in (([x0, *across, x1], ("x", y0), (0.0, -1.0)), ([y0, *along, y1], ("y", x0), (-1.0, 0.0))):
        ends = (((x0, y0), (x1, y0)) if line[0] == "x" else ((x0, y0), (x0, y1)))
        if len(stops) > len(ends):
            view.entities += chain(stops, line, (side, 0.6 * gap), height)
        view.entities.append(measure(ends, side, 1.3 * gap, height))
    view_title(drawing, view, text=f"FRANJAS STM - CAPA {face.upper()}{level} {kind.upper()}".strip())
    return view


def band_plans(drawing: Drawing, cap: PileCap, basis: Basis) -> list[View]:
    """Las plantas de las franjas de cada cara; ninguna sin STM."""
    out = []
    for face, bands in _faces(cap):
        numbered = dict(enumerate(bands, start=1))
        straight = {number: band for number, band in numbered.items() if _parallel(band, "x") or _parallel(band, "y")}
        oblique = {number: band for number, band in numbered.items() if number not in straight}
        if len(bands) > _FEW and straight and oblique:
            out += [_plan(drawing, cap, basis, (face, "rectas", straight)), _plan(drawing, cap, basis, (face, "oblicuas", oblique))]
        else:
            out.append(_plan(drawing, cap, basis, (face, "", numbered)))
    return out


def _strip_of(group: str) -> tuple[str, int]:
    """La cara y el número de la franja de un grupo del despiece: «franja inferior 2 (1)» → (inferior, 2)."""
    _, face, number, *_ = group.split(" ")
    return face, int(number)


def _spread(marks: list[tuple[Point, str]], height: float) -> list[tuple[float, str, list[Point]]]:
    """La x de cada rótulo de una fila, lo más cerca posible de su punto y sin montarse en el vecino; los puntos en la misma vertical
    comparten rótulo."""
    groups: list[tuple[str, list[Point]]] = []
    for point, code in sorted(marks):
        if groups and point[0] - groups[-1][1][0][0] < height / 2:
            groups[-1] = f"{groups[-1][0]}, {code}", [*groups[-1][1], point]
        else:
            groups.append((code, [point]))
    before = [0.0]  # lo que ocupan los rótulos anteriores de la fila
    for text, _ in groups:
        before.append(before[-1] + 0.7 * height * (len(text) + 1.5))
    blocks: list[list[float]] = []  # corridas de rótulos pegados: lo que cada uno pide para el comienzo de la fila
    for (_, points), offset in zip(groups, before, strict=False):
        blocks.append([points[0][0] - offset])
        while len(blocks) > 1 and math.fsum(blocks[-2]) / len(blocks[-2]) > math.fsum(blocks[-1]) / len(blocks[-1]):
            last = blocks.pop()
            blocks[-1] += last
    starts = [math.fsum(block) / len(block) for block in blocks for _ in block]
    return [(start + offset, text, points) for start, offset, (text, points) in zip(starts, before, groups, strict=False)]


def section_bands(drawing: Drawing, cap: PileCap, runs: list[BarRun], given: tuple[str, float, tuple[str, ...]]) -> list[Entity]:
    """Las franjas en el corte por el centro de las columnas; given = (el eje a lo largo del corte, la cota de la fila de sus códigos,
    las caras que se dibujan)."""
    axis, row, faces = given
    along, across = (0, 1) if axis == "x" else (1, 0)
    offsets = [(column.offset_x, column.offset_y)[across] for column in cap.columns]
    at = sum(offsets) / len(offsets)
    levels = {_strip_of(run.group): run.placement.level for run in runs if run.group.startswith(STRIP) and run.placement is not None}
    entities: list[Entity] = []
    marks: list[tuple[Point, str]] = []
    radius, height = drawing.paper(CUT_DOT), drawing.text_height(small=True)
    for face, number, band in [(face, k, band) for face, bands in _faces(cap) if face in faces for k, band in enumerate(bands, start=1)]:
        z, code = levels[face, number], f"{_CODES[face]}{number}"
        low, high = sorted((band.start, band.end), key=lambda point: point[across])
        if _parallel(band, axis):
            if abs((low[across] + high[across]) / 2 - at) <= band.width / 2:
                ends = sorted((low[along], high[along]))
                entities.append(Polyline(bar_layer(band.designation), ((ends[0], z), (ends[1], z))))
                marks.append(((ends[1], z), code))
        elif low[across] <= at <= high[across]:
            share = (at - low[across]) / (high[across] - low[across])
            centre = low[along] + share * (high[along] - low[along])
            entities.append(Circle(bar_layer(band.designation), (centre, z), radius))
            marks.append(((centre, z), code))
    return entities + [Leader(DIMENSIONS, (x, row), text, height, tuple(points)) for x, text, points in _spread(marks, height)]


def band_table(drawing: Drawing, cap: PileCap, marked: list[Marked]) -> View:
    """El cuadro de franjas: una fila por cada largo de sus barras."""
    bands = dict(_faces(cap))
    rows = []
    for item in marked:
        if not item.run.group.startswith(STRIP):
            continue
        face, number = _strip_of(item.run.group)
        band = bands[face][number - 1]
        rows.append([f"{_CODES[face]}{number}", f"{item.run.count}{item.run.designation}", str(band.layers), metres(band.width),
                     metres(round(item.place.level)), "+".join(metres(length) for length in item.lengths), ", ".join(item.marks)])
    return table_view(drawing, ("cuadro_franjas", f"Cuadro de franjas del STM {cap.id}"), _TABLE, rows)
