"""La malla de las caras laterales en el plano del cabezal (D-229), en dos vistas propias, con la presentación del refuerzo de las plantas y
los cortes (D-158, D-166):

- **Refuerzo lateral:** una cara vista de frente, como una planta (`plan_view`): una horizontal y una vertical representativas, con su
  línea de distribución y su rótulo afuera con una llamada, como las plantas del STM (D-227). Las cantidades son las de todos los planos.
- **Corte:** los planos a lo ancho, cada barra en su sitio (domain/pile_cap/side_mesh.py), con el arranque de la columna, los pilotes y las
  cotas de los planos debajo de ellos."""

from dataclasses import replace

from structurelab_rc.detailing.schedule import Placement
from structurelab_rc.domain.basis import Basis
from structurelab_rc.domain.footing.drawing import column_stub
from structurelab_rc.domain.pile_cap.detailing import SIDE_GROUP
from structurelab_rc.domain.pile_cap.side_mesh import SidePlacement, side_placement
from structurelab_rc.drawing.model import DIMENSIONS, PILE_CAP, Circle, Drawing, Entity, Leader, Polyline, View, bar_layer
from structurelab_rc.drawing.views import CUT_DOT, Marked, chain, label_marks, label_text, plan_view, rectangle, view_title
from structurelab_rc.model.pile_cap import PileCap

_LABEL_STEP = 2.5  # alturas de texto entre dos rótulos


def side_views(drawing: Drawing, cap: PileCap, basis: Basis, given: tuple[list[Marked], dict[str, list[Entity]]]) -> list[View]:
    """La cara y el corte de la malla lateral; ninguno si el cabezal no la lleva. given = (las corridas con sus marcas, los pilotes del
    corte paralelo a cada eje)."""
    marked, piles = given
    mesh, place = cap.side_mesh, side_placement(basis, cap)
    if mesh is None or place is None:
        return []
    bars = [item for item in marked if item.run.group.startswith(SIDE_GROUP)]
    half = (cap.lx if mesh.axis == "x" else cap.ly) / 2
    spots = (Placement("x", place.levels, 0.0, (-place.reach, place.reach)), Placement("y", place.stations, 0.0, (place.foot, place.top)))
    faced = [replace(item, family=item.run.group, run=replace(item.run, placement=spot)) for item, spot in zip(bars, spots, strict=True)]
    names = ("malla_lateral", f"Refuerzo lateral {cap.id}", f"REFUERZO LATERAL ({mesh.planes} PLANOS)")
    face = plan_view(drawing, names, ([rectangle(PILE_CAP, (-half, 0.0), (half, cap.h))], []), faced, (0.0, False))
    return [face, _section(drawing, cap, place, ("y" if mesh.axis == "x" else "x", bars, piles))]


def _section(drawing: Drawing, cap: PileCap, place: SidePlacement, given: tuple[str, list[Marked], dict[str, list[Entity]]]) -> View:
    """El corte transversal: las horizontales como puntos y una vertical por plano, con sus ganchos."""
    axis, bars, piles = given
    along, name = 0 if axis == "x" else 1, f"{axis.upper()}-{axis.upper()}"
    half = (cap.lx, cap.ly)[along] / 2
    height, gap, layer = drawing.text_height(small=True), drawing.gap(), bar_layer(bars[0].run.designation)
    view = View("corte_malla_lateral", f"Refuerzo lateral, corte {name} {cap.id}", [rectangle(PILE_CAP, (-half, 0.0), (half, cap.h))])
    for column in cap.columns:
        view.entities += column_stub(drawing, (column.offset_x, column.offset_y)[along], (column.cx, column.cy)[along],
                                     (cap.h, cap.pedestal_height))
    view.entities += piles[axis]
    below = view.bounds()[1]
    low, high = place.foot + place.diameter / 2, place.top - place.diameter / 2
    for plane in place.planes:
        tail = plane.inner + plane.way * place.hook
        view.entities.append(Polyline(layer, ((tail, low), (plane.inner, low), (plane.inner, high), (tail, high))))
        view.entities += [Circle(layer, (plane.across, z), drawing.paper(CUT_DOT)) for z in place.levels]
    last = place.planes[-1]
    targets = ((last.across, place.levels[-1]), (last.inner, (place.levels[0] + place.levels[1]) / 2))
    for index, (item, target) in enumerate(zip(bars, targets, strict=True)):
        at = (half + 1.4 * gap, cap.h - index * _LABEL_STEP * height)
        view.entities.append(Leader(DIMENSIONS, at, label_text([item]), height, (target,), label_marks([item])))
    view.entities += chain([-half, *(plane.across for plane in place.planes), half], ("x", below), ((0.0, -1.0), 0.6 * gap), height)
    view.entities += chain([0.0, place.foot, place.top, cap.h], ("y", -half), ((-1.0, 0.0), 0.6 * gap), height)
    view_title(drawing, view, text=f"REFUERZO LATERAL - CORTE {name}")
    return view
