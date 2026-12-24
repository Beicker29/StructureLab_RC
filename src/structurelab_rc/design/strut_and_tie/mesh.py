"""La malla de refuerzo distribuido que propone una región de bielas y tirantes en 2D (D-219, decisión del usuario: en el STM el
programa propone todo el refuerzo).

Malla ortogonal a 0° y 90°, igual en las dos direcciones, que cumple el refuerzo distribuido del perfil para una biela en
cualquier dirección (ACI Tabla 23.5.1(a) y 23.5.2; NSR-10 C-A.3.3.1), así que vale para todos los escenarios y las bielas interiores
van con βs = 0.75. Un plano por cara lateral (ACI 23.5.2(d); NSR-10 C.11.7.4), más los interiores que pida la separación máxima
entre planos, y separación de las barras hasta la del perfil (300 mm: ACI 23.5.2(b), NSR-10 C.11.7.4). Entre las barras de
reinforcement.mesh_bars, la de menor acero; a igual acero, la mayor separación. La malla declarada por el usuario prevalece."""

import math
from collections.abc import Sequence

from structurelab_rc.domain.basis import Basis
from structurelab_rc.model.catalog import RebarSpec
from structurelab_rc.model.strut_and_tie import StmMesh, StmMeshLayer, StmRegion

_STEP = 25.0  # mm: las separaciones van de 25 en 25 mm
_MIN_SPACING = 100.0  # mm
_FACES = 2
_EXTRA_PLANES = 20  # planos de más que se prueban antes de rendirse
_ANGLES = (0.0, math.pi / 4, math.pi / 2)  # la biela más desfavorable de una malla ortogonal pareja va a lo largo de una capa


def propose_mesh(basis: Basis, region: StmRegion) -> StmMesh | None:
    """La malla propuesta de la región; None si no se propone: el usuario la declaró, declaró las bielas restringidas (ACI 23.5.3:
    no la exigen) o ninguna cumple (NSR-10 con f'c > 40 MPa, donde C-A.3.3.1 no aplica)."""
    if region.mesh is not None or region.restraint is not None:
        return None
    return next(iter(meshes(basis, region.thickness, region.reinforcement.side_cover, region.reinforcement.mesh_bars)), None)


def meshes(basis: Basis, thickness: float, side_cover: float, names: Sequence[str]) -> list[StmMesh]:
    """Las mallas ortogonales con el mínimo de planos que cumplen el refuerzo distribuido del perfil en un ancho thickness, de la de menor
    acero a la de mayor; side_cover, de la cara lateral a la barra (mm). También las de las caras laterales del cabezal (D-229)."""
    specs = [bar for bar in basis.bars if bar.designation in names]
    for extra in range(_EXTRA_PLANES):
        found = [option for spec in specs for option in _options(basis, (thickness, side_cover), spec, extra)]
        if found:
            return [mesh for _, _, mesh in sorted(found, key=lambda option: option[:2])]
    return []


def _options(basis: Basis, given: tuple[float, float], spec: RebarSpec, extra: int) -> list[tuple[float, float, StmMesh]]:
    """Las mallas de una barra que cumplen: (acero por unidad de ancho, −separación, malla), con extra planos sobre los mínimos;
    given = (ancho, recubrimiento lateral)."""
    thickness, side_cover = given
    deep = basis.profile.deep_beam
    room = thickness - 2 * side_cover - spec.diameter_mm
    if room <= 0:
        return []
    between = deep.max_curtain_spacing(thickness)
    planes = max(_FACES, 1 + (math.ceil(room / between) if between is not None else 1)) + extra
    out = []
    spacing = math.floor(deep.max_distributed_spacing(math.inf) / _STEP) * _STEP
    while spacing >= _MIN_SPACING:
        area = planes * spec.area_mm2
        layers = tuple((area, spacing, angle) for angle in (0.0, 90.0))
        if all(basis.profile.strut_and_tie.distributed_reinforcement(layers, thickness, basis.materials.fc, angle, planes,
                                                                     room / (planes - 1)).satisfied is True for angle in _ANGLES):
            out.append((area / spacing, -spacing, StmMesh(
                layers=tuple(StmMeshLayer(designation=spec.designation, spacing=spacing, angle=angle) for _, _, angle in layers),
                planes=planes, plane_spacing=room / (planes - 1))))
        spacing -= _STEP
    return out
