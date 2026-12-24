"""La malla distribuida de las caras laterales de un cabezal con los pilotes en una fila (D-229; ACI 23.5): cuál se propone y dónde va
cada barra. De aquí la leen la verificación, el despiece, los planos y la memoria.

El cabezal con los pilotes en una fila trabaja como una viga de gran altura: el modelo está en el plano vertical de la fila y sus caras
laterales son las dos paralelas a él (R23.5.1). La malla es ortogonal, igual en las dos direcciones (Tabla 23.5.1(a)), en planos
paralelos a esas caras.

- **Horizontales:** a lo largo de la fila, por dentro de las patas de la malla transversal. Si una barra de la columna queda en su
  sitio, el plano se corre hacia adentro lo justo para pasar a su lado.
- **Verticales:** pegadas a las horizontales por dentro, desde encima de la pila inferior y de los ganchos de las barras de la columna
  hasta debajo de la pila superior. Cada una se corre lo menos posible para pasar entre las barras de la columna.
- **Capas de adentro (D-210, D-225):** las horizontales pasan por encima o por debajo.
- **Extremos:** gancho estándar en los dos (23.5.2(a), como en las regiones 2D), en el plano horizontal o en el transversal: de 90° si
  las patas de dos planos vecinos caben una frente a la otra y, si no, de 180°.

El cruce con las barras del pilote se corre en obra, como el de las franjas (D-221). Lo que no cabe da FAIL con el motivo."""

import math
from collections.abc import Sequence
from dataclasses import dataclass
from itertools import pairwise
from typing import Literal

from structurelab_rc.design.strut_and_tie.mesh import meshes
from structurelab_rc.detailing.schedule import bend_width
from structurelab_rc.domain.basis import Basis
from structurelab_rc.domain.check import Check
from structurelab_rc.domain.footing.bands import cap_layers, layer_levels
from structurelab_rc.domain.footing.detailing import bar_hook, leg_length
from structurelab_rc.domain.footing.mesh import layered_height, mat_stack
from structurelab_rc.domain.footing.verticals import vertical_points
from structurelab_rc.domain.pile_cap.starters import HOOKS, pile_bar_end
from structurelab_rc.domain.status import Status
from structurelab_rc.domain.strut_and_tie.details import DistributedMesh, MeshLayer
from structurelab_rc.mechanics.bar_placing import Obstacle, even_positions, fitted_positions, next_free
from structurelab_rc.model.pile_cap import PileCap, SideMesh
from structurelab_rc.model.reinforcement import BarEnd
from structurelab_rc.model.strut_and_tie import MESH_BARS

SIDE_MESH = "Malla lateral: acomodo"
_CLAUSE = "criterio del modulo (D-229)"
_ALIGNED = 1.0  # mm: lo que un pilote o una columna se puede apartar de la fila
_ACROSS = 0.02  # la parte transversal de la dirección de una franja desde la que sus barras llegan a las caras laterales
_SLACK = 1e-6


@dataclass(frozen=True)
class SidePlane:
    """Un plano de la malla: la distancia al eje de la fila de sus horizontales y de sus verticales, y hacia dónde van sus ganchos (±1)."""

    across: float
    inner: float
    way: float


@dataclass(frozen=True)
class SidePlacement:
    """Dónde va la malla (mm): los planos, de un lado al otro; la cota de cada horizontal y la posición de cada vertical a lo largo de la
    fila, las mismas en todos los planos; reach, la mitad del largo exterior de las horizontales; foot y top, las cotas donde empiezan y
    terminan las verticales; el gancho de los extremos, lo que ocupa a lo ancho y las direcciones en que no caben las barras."""

    diameter: float
    planes: tuple[SidePlane, ...]
    levels: tuple[float, ...]
    stations: tuple[float, ...]
    reach: float
    foot: float
    top: float
    end: BarEnd
    hook: float
    unfit: tuple[str, ...] = ()

    @property
    def plane_spacing(self) -> float:
        return max(b.across - a.across for a, b in pairwise(self.planes))

    @property
    def clear(self) -> float:
        """El menor espacio entre dos planos para los ganchos de las barras."""
        return min(b.across - a.across for a, b in pairwise(self.planes)) - self.diameter


def row_axis(cap: PileCap) -> Literal["x", "y"] | None:
    """El eje de la fila de pilotes, si todos y las columnas están en una paralela a x o a y en un cabezal rectangular; si no, None."""
    if len(cap.piles) < 2 or cap.clipped_corners:  # noqa: PLR2004 - una fila
        return None
    points = [(pile.x, pile.y) for pile in cap.piles] + [(column.offset_x, column.offset_y) for column in cap.columns]
    for axis, other in (("x", 1), ("y", 0)):
        values = [point[other] for point in points]
        if max(values) - min(values) <= _ALIGNED:
            return "x" if axis == "x" else "y"
    return None


def _diameters(basis: Basis) -> dict[str, float]:
    return {bar.designation: bar.diameter_mm for bar in basis.bars}


def _widest(basis: Basis, cap: PileCap, direction: str) -> float:
    """El mayor diámetro de las barras horizontales del cabezal que van en una dirección: el de las patas que suben o bajan por las caras
    perpendiculares a ella."""
    diameters = _diameters(basis)
    mats = [mat for mat in (cap.bottom, cap.top) if mat is not None]
    names = [getattr(mat, direction).designation for mat in mats]
    bands = [band for mat in mats for band in mat.bands] + [band for _, layer in cap_layers(cap) for band in layer.bands]
    names += [band.designation for band in bands if abs((math.cos if direction == "x" else math.sin)(band.angle)) > _ACROSS]
    return max(diameters[name] for name in names)


def _side_cover(basis: Basis, cap: PileCap, axis: str) -> float:
    """De la cara lateral a la malla: el recubrimiento y la pata de las barras transversales (mm)."""
    return cap.cover + _widest(basis, cap, "y" if axis == "x" else "x")


def _width(cap: PileCap, axis: str) -> float:
    return cap.ly if axis == "x" else cap.lx


def propose_side_mesh(basis: Basis, cap: PileCap) -> SideMesh | None:
    """La malla del cabezal con el resto de su armado ya propuesto: de las que cumplen la Tabla 23.5.1(a) y 23.5.2 (design/strut_and_tie/
    mesh.py, como en las regiones 2D), la de menor acero que se puede acomodar o, si ninguna, la de menor acero. None si los pilotes no
    están en una fila."""
    axis = row_axis(cap)
    if axis is None:
        return None
    options = [SideMesh(axis=axis, designation=item.layers[0].designation, spacing=item.layers[0].spacing, planes=item.planes)
               for item in meshes(basis, _width(cap, axis), _side_cover(basis, cap, axis), MESH_BARS)]
    fits = (option for option in options
            if all(check.status is Status.PASS for check in side_mesh_checks(basis, cap.model_copy(update={"side_mesh": option}))))
    return next(fits, options[0] if options else None)


def _planes(across: float, count: int, diameter: float, obstacles: Sequence[Obstacle]) -> tuple[SidePlane, ...]:
    """Los planos entre −across y across, el lugar de los exteriores: estos se corren hacia adentro para pasar al lado de las barras de la
    columna; los interiores, repartidos entre ellos, hacia el lado más cercano."""
    low, high = next_free(-across, diameter, obstacles, 1), next_free(across, diameter, obstacles, -1)
    places = [low]
    for index in range(1, count - 1):
        ideal = low + (high - low) * index / (count - 1)
        places.append(min((next_free(ideal, diameter, obstacles, step) for step in (1, -1)), key=lambda place: abs(place - ideal)))
    ways = [1.0] * (count - 1) + [-1.0]
    return tuple(SidePlane(place, place + way * diameter, way) for place, way in zip((*places, high), ways, strict=True))


def _spread(room: float, mesh: SideMesh, given: tuple[float, float], obstacles: Sequence[Obstacle]) -> tuple[tuple[float, ...], bool]:
    """Las barras de una dirección a lo largo de room, de extremo a extremo a la separación de la malla o menos, corridas para no ocupar el
    sitio de los obstáculos, y si caben; given = (diámetro, separación libre mínima)."""
    diameter, clear = given
    count = max(math.ceil((room - diameter) / mesh.spacing - _SLACK), 1) + 1
    found = fitted_positions(count, room, diameter, clear, obstacles)
    return (even_positions(count, room, diameter), False) if found is None else (found, True)


def _foot(basis: Basis, cap: PileCap) -> float:
    """Donde se apoyan las verticales: la pila inferior o, encima de ella, los ganchos de las barras de la columna (D-213, D-221)."""
    diameters = _diameters(basis)
    hooks = [item.foot + item.rise + diameters[item.designation] for column in cap.columns for item in column.starters
             if leg_length(basis, item.designation, item.end) > 0]
    return max(mat_stack(cap.bottom, basis.bars, cap.bottom_face_cover).top, *hooks, 0.0)


def _hook_size(basis: Basis, designation: str, diameter: float, end: BarEnd) -> float:
    """Lo que ocupa el gancho perpendicular a la barra: la pata con 90° y el ancho del doblez con 180° (mm)."""
    hook = bar_hook(basis, diameter, end)
    assert hook is not None
    return leg_length(basis, designation, end) if end == "hook90" else bend_width(hook, diameter)


def side_placement(basis: Basis, cap: PileCap) -> SidePlacement | None:
    """Dónde va cada barra de la malla de cap (side_mesh); None si no la lleva."""
    mesh = cap.side_mesh
    if mesh is None:
        return None
    diameters, along = _diameters(basis), 0 if mesh.axis == "x" else 1
    diameter, clear = diameters[mesh.designation], cap.stm.reinforcement.clear_spacing
    bars = [(point[along], point[1 - along], own) for column in cap.columns for point, own in vertical_points(column, diameters)]
    outer = _width(cap, mesh.axis) / 2 - _side_cover(basis, cap, mesh.axis) - diameter / 2
    planes = _planes(outer, mesh.planes, diameter, [(across, own) for _, across, own in bars])
    gap = min(b.across - a.across for a, b in pairwise(planes)) - diameter
    sizes = {end: _hook_size(basis, mesh.designation, diameter, end) for end in HOOKS}
    end = next((name for name in HOOKS if 2 * sizes[name] <= gap + _SLACK), HOOKS[-1])

    def crossed(across: float, own: float) -> bool:
        """Si una barra de la columna está donde van las verticales de un plano o las patas de sus ganchos."""
        reach = (diameter + own) / 2
        return any(min(p.inner, p.inner + p.way * sizes[end]) - reach < across < max(p.inner, p.inner + p.way * sizes[end]) + reach
                   for p in planes)

    foot, top = _foot(basis, cap), pile_bar_end(basis, cap, cap.top)
    reach = (cap.lx if mesh.axis == "x" else cap.ly) / 2 - cap.cover - _widest(basis, cap, mesh.axis)
    layers = [(z - (foot + top) / 2, layered_height(band.layers, diameters[band.designation], band.layer_spacing))
              for face, layer in cap_layers(cap) for band, z in zip(layer.bands, layer_levels(layer, face, diameters), strict=True)]
    levels, high = _spread(top - foot, mesh, (diameter, clear), sorted(layers))
    # las verticales de los extremos, por dentro del gancho de las horizontales
    stations, wide = _spread(2 * (reach - diameter), mesh, (diameter, clear),
                             sorted((at, own) for at, across, own in bars if crossed(across, own)))
    unfit = tuple(name for name, fits in (("horizontales", high), ("verticales", wide)) if not fits)
    return SidePlacement(diameter, planes, tuple(z + (foot + top) / 2 for z in levels), stations, reach, foot, top, end, sizes[end], unfit)


def side_details(basis: Basis, cap: PileCap) -> tuple[DistributedMesh | None, float]:
    """La malla de cap y su ancho para la verificación de las bielas (SolidDetails); sin ella, (None, 0)."""
    mesh, place = cap.side_mesh, side_placement(basis, cap)
    if mesh is None or place is None:
        return None, 0.0
    layers = tuple(MeshLayer(mesh.designation, mesh.spacing, angle) for angle in (0.0, 90.0))
    return DistributedMesh(layers, mesh.planes, place.plane_spacing), _width(cap, mesh.axis)


def side_mesh_checks(basis: Basis, cap: PileCap) -> list[Check]:
    """Si la malla lateral cabe (D-229): cada dirección entre las demás barras, la mayor separación después de correrlas (23.5.2(b)) y los
    ganchos de dos planos vecinos frente a frente."""
    place = side_placement(basis, cap)
    if place is None:
        return []
    out = [Check(SIDE_MESH, Status.FAIL, clause=_CLAUSE, member=cap.id, note=f"las barras {name} no caben entre las demás del cabezal")
           for name in place.unfit]
    limit = basis.profile.deep_beam.max_distributed_spacing(math.inf)
    widest = max(b - a for row in (place.levels, place.stations) for a, b in pairwise(row))
    for demand, capacity, note in ((widest, limit, "mayor separación entre barras, ya corridas para pasar entre las demás"),
                                   (2 * place.hook, place.clear, "ganchos de dos planos vecinos, uno frente al otro")):
        out.append(Check(SIDE_MESH, Status.PASS if demand <= capacity + _SLACK else Status.FAIL, clause=_CLAUSE, member=cap.id,
                         demand=demand, capacity=capacity, unit="mm", note=note))
    return out
