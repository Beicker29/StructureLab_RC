"""Las franjas del STM en el plano del cabezal (D-223, pedido del usuario: separar vistas para que se lean).

- **Plantas:** una por cara con franjas (inferior, intermedia, de los pilotes, D-225, y superior), aparte de las de la malla; si una
  cara tiene más de cuatro y las hay rectas y oblicuas, dos. Cada barra de una capa en su sitio y con su largo (D-221, D-222), el
  código de la franja (I1, M1, T1, S1…) en un círculo fuera del contorno y las cotas de los ejes de las franjas rectas a los bordes. Se
  ven las barras verticales que las cruzan: en la superior y las capas de adentro, las de la columna; en la inferior y las capas de
  adentro, las del pilote. Las de un pilote circular, como el círculo a trazos en que van: el giro de su canasta no se conoce.
- **Cortes:** aparte de los de las mallas (D-227): cada barra que cruza el plano, en su sitio y en su capa, con el código de su franja al
  lado; la barra más cercana de las franjas paralelas a él que lo tocan, y las cotas de la capa más baja de cada cara.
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
    OUTLINE,
    PILE_CAP,
    Circle,
    Drawing,
    Entity,
    Line,
    Polyline,
    Text,
    View,
    bar_layer,
    metres,
)
from structurelab_rc.drawing.views import CUT_DOT, Marked, chain, column_rectangle, measure, rectangle, table_view, view_title
from structurelab_rc.mechanics.bar_placing import Point, perimeter_points
from structurelab_rc.mechanics.polygon import boundary_distance, ray_exit
from structurelab_rc.model.footing import Band
from structurelab_rc.model.pile_cap import PileCap

_CODES = {BOTTOM: "I", MIDDLE: "M", PILES: "T", TOP: "S"}
_MARK = 3.0  # mm de papel: radio del círculo del código de una franja
_STUB = 8.0  # mm de papel: arranque de la columna en un corte de las franjas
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
    prolongación del eje: por el extremo de la derecha o, en las empinadas, por el de arriba, y sin montarse en otro ni en el borde."""
    first, last = sorted((band.start, band.end), key=lambda point: point[1] if _STEEP <= band.angle <= math.pi - _STEEP else point[0])
    length = math.dist(first, last)
    ux, uy = (last[0] - first[0]) / length, (last[1] - first[1]) / length
    middle = (first[0] + last[0]) / 2, (first[1] + last[1]) / 2
    radius = drawing.paper(_MARK)
    edge = ray_exit(middle, (ux, uy), (cap.outline,))
    reach = edge + 1.5 * radius
    while (boundary_distance((middle[0] + reach * ux, middle[1] + reach * uy), cap.outline) < 1.2 * radius
           or any(math.dist((middle[0] + reach * ux, middle[1] + reach * uy), other) < 2.2 * radius for other in taken)):
        reach += 0.5 * radius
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


def _bar_levels(band: Band, z: float, diameter: float) -> list[float]:
    """La cota de cada capa de una franja con el centro en z (D-197)."""
    step = diameter + band.layer_spacing
    return [z + (index - (band.layers - 1) / 2) * step for index in range(band.layers)]


def _crossings(lines: list[tuple[Point, Point]], along: int, at: float) -> list[float]:
    """Dónde corta el plano a cada barra de una capa, a lo largo del corte."""
    out = []
    for line in lines:
        low, high = sorted(line, key=lambda point: point[1 - along])
        if low[1 - along] <= at <= high[1 - along]:
            share = (at - low[1 - along]) / (high[1 - along] - low[1 - along])
            out.append(low[along] + share * (high[along] - low[along]))
    return out


def _joined(codes: list[tuple[float, str]], height: float) -> list[tuple[float, str]]:
    """Los códigos de una cara en su renglón, cada uno en el centro de sus barras; los que se montarían van en un solo rótulo."""
    groups: list[list[tuple[float, str]]] = []

    def text(group: list[tuple[float, str]]) -> tuple[float, str]:
        return math.fsum(x for x, _ in group) / len(group), ", ".join(sorted((code for _, code in group), key=lambda code: int(code[1:])))

    for x, code in sorted(codes):
        if groups:
            previous, own = text(groups[-1])
            if x - previous < 0.35 * height * (len(own) + len(code) + 2):
                groups[-1].append((x, code))
                continue
        groups.append([(x, code)])
    return [text(group) for group in groups]


def band_section(drawing: Drawing, cap: PileCap, basis: Basis, given: tuple[str, list[BarRun], list[Entity]]) -> View:
    """El corte por el centro de las columnas solo con las franjas (D-227), aparte del de las mallas; given = (el eje a lo largo del
    corte, las corridas del despiece, los pilotes)."""
    axis, runs, piles = given
    along, across = (0, 1) if axis == "x" else (1, 0)
    half = (cap.lx if axis == "x" else cap.ly) / 2
    offsets = [(column.offset_x, column.offset_y)[across] for column in cap.columns]
    at = sum(offsets) / len(offsets)
    height, gap, radius = drawing.text_height(small=True), drawing.gap(), drawing.paper(CUT_DOT)
    diameters = {bar.designation: bar.diameter_mm for bar in basis.bars}
    name = f"{axis.upper()}-{axis.upper()}"
    view = View(f"corte_franjas_{axis}", f"Franjas del STM, corte {name} {cap.id}",
                [rectangle(PILE_CAP, (-half, 0.0), (half, cap.h)), *piles])
    for column in cap.columns:
        centre, size = (column.offset_x, column.offset_y)[along], (column.cx, column.cy)[along]
        view.entities += [Line(OUTLINE, (centre + side * size / 2, cap.h), (centre + side * size / 2, cap.h + drawing.paper(_STUB)))
                          for side in (-1, 1)]
    centres = {_strip_of(run.group): run.placement.level for run in runs if run.group.startswith(STRIP) and run.placement is not None}
    stops = [0.0, cap.h]
    for face, bands in _faces(cap):
        codes: list[tuple[float, str]] = []
        beside: list[str] = []  # las franjas paralelas al corte, con su código a la derecha
        levels: list[float] = []
        for number, band in enumerate(bands, start=1):
            layer, code = bar_layer(band.designation), f"{_CODES[face]}{number}"
            own, lines = _bar_levels(band, centres[face, number], diameters[band.designation]), band_lines(basis, cap, band, face)
            levels += own
            if _parallel(band, axis):
                nearest = min(lines, key=lambda line: abs(line[0][across] - at))
                if abs((band.start[across] + band.end[across]) / 2 - at) <= band.width / 2:
                    view.entities += [Polyline(layer, ((nearest[0][along], z), (nearest[1][along], z))) for z in own]
                    beside.append(code)
                continue
            cuts = _crossings(lines, along, at)
            view.entities += [Circle(layer, (u, z), radius) for u in cuts for z in own]
            if cuts:
                codes.append((math.fsum(cuts) / len(cuts), code))
        row = min(levels) - 1.6 * height if face == TOP else max(levels) + 0.7 * height
        view.entities += [Text(LABELS, (u, row), text, height, align="center") for u, text in _joined(codes, height)]
        if beside:
            view.entities.append(Text(LABELS, (half + 0.3 * gap, math.fsum(levels) / len(levels) - height / 2), ", ".join(beside), height))
        stops.append(min(levels))
    view.entities += chain(stops, ("y", -half), ((-1.0, 0.0), 0.6 * gap), height)
    view.entities.append(measure(((-half, 0.0), (-half, cap.h)), (-1.0, 0.0), 1.3 * gap, height))
    view_title(drawing, view, text=f"FRANJAS STM - CORTE {name}")
    return view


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
