"""Las barras de un cabezal para el despiece: las de la zapata aislada (domain/footing/detailing.py, con las franjas y las barras de la
columna del STM) y, si la lleva, la malla de las caras laterales (D-229), al final para no mover las marcas de las demás."""

from dataclasses import replace

from structurelab_rc.detailing.schedule import BarRun, Placement
from structurelab_rc.domain.basis import Basis
from structurelab_rc.domain.development import BarAnchorage, lap_splice
from structurelab_rc.domain.footing.detailing import Envelope, Spans, bar_hooks, class_note, footing_runs
from structurelab_rc.domain.pile_cap.side_mesh import side_placement
from structurelab_rc.errors import StructuredError
from structurelab_rc.model.pile_cap import PileCap

SIDE_GROUP = "malla lateral "  # el grupo de las barras de la malla de las caras laterales, que se dibujan aparte
HORIZONTAL, VERTICAL = SIDE_GROUP + "horizontal", SIDE_GROUP + "vertical"


def cap_runs(basis: Basis, cap: PileCap, envelope: Envelope | None, spans: Spans | None = None) -> list[BarRun]:
    """Todas las barras del cabezal."""
    return [*footing_runs(basis, cap, envelope, spans), *_side_runs(basis, cap)]


def _side_runs(basis: Basis, cap: PileCap) -> list[BarRun]:
    """Las horizontales y las verticales de la malla lateral, en todos sus planos; el sitio que se guarda es el de un plano exterior. El
    empalme, si hace falta, de clase B, con la separación de la malla y, en las horizontales, como barras superiores."""
    mesh, place = cap.side_mesh, side_placement(basis, cap)
    if mesh is None or place is None:
        return []
    spec = next(bar for bar in basis.bars if bar.designation == mesh.designation)
    plane, hooks = place.planes[0], bar_hooks(basis, spec.diameter_mm, place.end)
    spots = ((HORIZONTAL, len(place.levels), 2 * place.reach, cap.h,
              Placement(mesh.axis, place.levels, plane.across, (-place.reach, place.reach), vertical=True)),
             (VERTICAL, len(place.stations), place.top - place.foot, 0.0,
              Placement("vertical", place.stations, plane.inner, (place.foot, place.top), (plane.way, plane.way))))
    runs = []
    for group, count, length, below, spot in spots:
        bar = BarAnchorage(spec.diameter_mm, "straight", cb=min(cap.cover + spec.diameter_mm / 2, mesh.spacing / 2), concrete_below=below,
                           clear_cover=cap.cover, clear_spacing=mesh.spacing - spec.diameter_mm)
        lap = lap_splice(basis.profile, basis.materials, bar, (1.0, 0.5))
        run = BarRun(group, mesh.designation, spec.diameter_mm, spec.mass_kg_m, mesh.planes * count, length, hooks, placement=spot)
        runs.append(replace(run, note=lap.message) if isinstance(lap, StructuredError)
                    else replace(run, lap=lap[0], note=class_note(lap[1], None)))
    return runs
