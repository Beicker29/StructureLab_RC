"""El refuerzo que propone el STM de un cabezal (fase F7d, D-201): con method = "stm" el usuario no declara la malla y el
STM la diseña a partir de su modelo.

Decisiones del usuario (plan de F7d):

- **Franjas:** una por cadena de tirantes horizontales colineales (D-196), de cara a cara menos el recubrimiento a lo
  largo de su eje, con las barras elegidas por el mayor Ats,req de la cadena (`choose_bars`, D-194/D-197, capas si hace
  falta). Las de las caras van de pilote a pilote, no en otras direcciones (D-224, corrige D-201), y tienen el ancho del
  pilote; las de la capa intermedia van en x o en y, con el ancho de la cara nodal wt = 2·(h − d) (D-185). Las franjas que
  se cruzan en planta van en niveles distintos (de abajo arriba por mayor Ats,req), apilados desde el recubrimiento; el
  centroide de cada tirante, con su nivel y sus capas (`_depths`), y el STM se repite con los nudos en el más alto
  (domain/pile_cap/stm.py).
- **Tirantes verticales:** bajo una columna, la mitad de sus barras (las que caen en su mitad del área) y, si no alcanzan por
  área o por anclaje, pasadores (D-213, domain/pile_cap/starters.py); sobre un pilote, `pile.anchorage`; sin ellos, el tirante
  queda sin barras (la verificación da INCOMPLETE).
- **La pila** (D-213, footing/mesh.mat_stack): la malla comparte el nivel de las franjas paralelas a ella y, si no lo hay, va
  encima; las barras verticales se apoyan sobre toda la pila inferior y las del pilote terminan bajo la superior. Una pata que
  no cabe cambia de extremo o de barra.
- **Malla de fondo** (fuera de las franjas): la regla mínima vigente de los cabezales (D-138/D-140): As = mín(As,min,
  ρt·b·h) por franja de 1 m sin demanda de flexión, con la separación máxima del perfil y la menor barra permitida. Si con
  las franjas no cumple las verificaciones por secciones (la franja central de un cabezal rectangular, D-217) o no alcanza para los
  tirantes que toma (D-224, mesh_ties.py), más densa.
- **Anulaciones** por posición, como en 2D (D-194): la franja cuyo eje pasa a menos de media separación de malla del
  punto toma las barras declaradas.
"""

import math
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from itertools import combinations

from structurelab_rc.design.footing.typology import dowel_choices
from structurelab_rc.design.pile_cap.mesh_ties import MESH_TIES, MeshTie, failing_directions, with_mesh_ties
from structurelab_rc.design.strut_and_tie.anchorage import ENDS, Anchored, Option, anchor
from structurelab_rc.design.strut_and_tie.ties import choose_bars
from structurelab_rc.domain.basis import Basis
from structurelab_rc.domain.footing.bands import BOTTOM, MIDDLE, PILES, TOP, Strip, end_cuts
from structurelab_rc.domain.footing.connection import Support
from structurelab_rc.domain.footing.detailing import leg_length
from structurelab_rc.domain.footing.flexure import band_fills_width
from structurelab_rc.domain.footing.mesh import layered_height, mat_rows, stacked_levels
from structurelab_rc.domain.pile_cap.placing import clashing_rows, overlapping, strip_slots
from structurelab_rc.domain.pile_cap.starters import (
    HOOKS,
    dowel_line,
    horizontal_room,
    leg_place,
    pile_bar_end,
    place_starters,
)
from structurelab_rc.domain.strut_and_tie.chains import tie_chains
from structurelab_rc.domain.strut_and_tie.checks import tie_development
from structurelab_rc.domain.strut_and_tie.details import TieBars, TieChain
from structurelab_rc.domain.strut_and_tie.scenarios import EnvelopeTie, Run, envelope
from structurelab_rc.domain.strut_and_tie.strengths import LpStresses, tie_requirements
from structurelab_rc.errors import StructuredError
from structurelab_rc.mechanics.polygon import ray_exit
from structurelab_rc.mechanics.stm.layout import LayoutResult
from structurelab_rc.model.catalog import RebarSpec
from structurelab_rc.model.footing import Band, BandLayer, BarSet, Dowels, Mat
from structurelab_rc.model.pile_cap import CapColumn, PileAnchorage, PileCap, Starter
from structurelab_rc.model.reinforcement import BarEnd
from structurelab_rc.model.strut_and_tie import StmReinforcement

_DIM = 3
_SPACING_STEP = 25.0  # mm: la separación de la malla de fondo se redondea hacia abajo a 25 mm
_MIN_SPACING = 100.0  # mm: con menos, se pasa a la barra siguiente
_PER_METRE = 1000.0  # mm
_SLACK = 1e-6
FACES = (BOTTOM, TOP, MIDDLE, PILES)  # las capas de acero horizontal, en el orden en que llegan sus cotas (D-210, D-225)
_INNER = (MIDDLE, PILES)
_ON_LINE = 1.0  # mm: lo que un tirante puede apartarse de la línea de dos pilotes y ser su franja
_PARTIAL = 1e-12  # fracción de barra que no obliga a una barra más


@dataclass(frozen=True)
class ProposedBand:
    """Una franja propuesta: la cadena de tirantes que arma (barras del layout y nudos), el eje en planta de extremo a
    extremo de las barras, el ancho, la cara (inferior o superior; o la capa intermedia,
    D-210, o la de los pilotes, D-225), el nivel en planta, la designación, el número de
    barras, las capas, Ats,req (el mayor de la cadena), el área colocada, si cabe, si es una anulación y la distancia de su
    cara al centroide de sus barras (con los niveles de abajo, D-201)."""

    bars: tuple[int, ...]
    nodes: tuple[int, ...]
    start: tuple[float, float]
    end: tuple[float, float]
    width: float
    face: str
    level: int
    designation: str
    count: int
    layers: int
    required: float
    area: float
    fits: bool
    override: bool = False
    depth: float = 0.0
    covers: tuple[tuple[int, tuple[int, ...], float], ...] = ()  # D-202: (escenario, barras de su cadena, su Ats,req)
    bar_end: BarEnd = "hook90"  # D-203: el extremo de sus barras, elegido (o el declarado)
    offset: float = 0.0  # D-210: lo que su tirante se aparta de la cota de su capa (mm)

    @property
    def angle(self) -> float:
        return math.atan2(self.end[1] - self.start[1], self.end[0] - self.start[0]) % math.pi


@dataclass(frozen=True)
class Vertical:
    """Un tirante vertical: la barra del layout, de dónde salen sus barras («column» o «pile»), el id de la columna o del
    pilote, y la designación y el número de barras (0 si faltan); extra, las del segundo grupo si las barras de la columna y los
    pasadores toman juntos el tirante (D-213)."""

    bar: int
    source: str
    owner: str
    designation: str
    count: int
    scenario: int = 0  # D-202: el escenario del layout de la barra
    required: float = 0.0  # D-203: su Ats,req (mm²)
    extra: tuple[tuple[str, int], ...] = ()


@dataclass(frozen=True)
class CapReinforcement:
    """El armado propuesto: franjas, verticales, las mallas (la inferior con sus franjas; la superior si el modelo pide
    tirantes arriba), el refuerzo de cada tirante para la verificación (barra del layout → TieBars) y avisos."""

    bands: tuple[ProposedBand, ...] = ()
    verticals: tuple[Vertical, ...] = ()
    bottom: Mat | None = None
    top: Mat | None = None
    tie_bars: dict[int, TieBars] = field(default_factory=dict)
    chains: tuple[TieChain, ...] = ()
    warnings: tuple[str, ...] = ()
    scenario_ties: tuple[dict[int, TieBars], ...] = ()  # D-202: el refuerzo de cada escenario (barra de su layout → TieBars)
    scenario_chains: tuple[tuple[TieChain, ...], ...] = ()  # D-202: las cadenas de cada escenario
    dowels: tuple[tuple[str, Dowels], ...] = ()  # D-203: los pasadores propuestos (id de la columna → pasadores)
    pile_anchorage: PileAnchorage | None = None  # D-203: el anclaje del pilote propuesto
    middle: BandLayer | None = None  # D-210: la capa intermedia, si el modelo la usa
    pile_layer: BandLayer | None = None  # D-225: la capa de los pilotes en tracción, si el modelo la usa
    starters: tuple[tuple[str, tuple[Starter, ...]], ...] = ()  # D-213: las barras que entran bajo cada columna, con su ubicación
    mesh_ties: tuple[MeshTie, ...] = ()  # D-224: los tirantes que toma la malla

    @property
    def depth(self) -> float:
        """El nivel que piden los nudos inferiores (decisión del usuario, D-201): el centroide ponderado de las franjas
        inferiores, Σ As·d / Σ As (d desde la cara inferior), como la d promedio de la malla de D-200; 0 sin franjas."""
        bands = [band for band in self.bands if band.face == "inferior" and band.area > 0]
        total = sum(band.area for band in bands)
        return sum(band.area * band.depth for band in bands) / total if total > 0 else 0.0


def _point(layout: LayoutResult, node: int) -> tuple[float, float, float]:
    x, y, z = layout.nodes[node][:_DIM]
    return x, y, z


def _kind(layout: LayoutResult, nodes: tuple[int, int], tolerance: float) -> str:
    """«h» (horizontal), «v» (vertical) u «o» (oblicuo en 3D) según la dirección de la barra."""
    a, b = _point(layout, nodes[0]), _point(layout, nodes[1])
    horizontal, vertical = math.hypot(b[0] - a[0], b[1] - a[1]), abs(b[2] - a[2])
    if vertical <= tolerance * horizontal:
        return "h"
    return "v" if horizontal <= tolerance * vertical else "o"


def _extend(cap: PileCap, point: tuple[float, float], outward: tuple[float, float]) -> tuple[float, float]:
    """El extremo de la barra: desde el nudo, por outward en planta, hasta la cara del cabezal menos el recubrimiento."""
    reach = ray_exit(point, outward, (cap.outline,))
    reach = 0.0 if math.isinf(reach) else max(reach - cap.cover, 0.0)
    return point[0] + reach * outward[0], point[1] + reach * outward[1]


def _unit(a: tuple[float, ...], b: tuple[float, ...]) -> tuple[float, float]:
    length = math.hypot(b[0] - a[0], b[1] - a[1]) or 1.0
    return (b[0] - a[0]) / length, (b[1] - a[1]) / length


def _on_pile(cap: PileCap, point: tuple[float, ...]) -> bool:
    return any(math.hypot(point[0] - pile.x, point[1] - pile.y) <= cap.pile.size / 2 + _SLACK for pile in cap.piles)


def _segments_cross(a: tuple[tuple[float, float], tuple[float, float]], b: tuple[tuple[float, float], tuple[float, float]]) -> bool:
    """Si dos ejes en planta se cortan (sin contar los extremos que se tocan)."""
    def side(p: tuple[float, float], q: tuple[float, float], r: tuple[float, float]) -> float:
        return (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])

    d1, d2 = side(*a, b[0]), side(*a, b[1])
    d3, d4 = side(*b, a[0]), side(*b, a[1])
    return d1 * d2 < -_SLACK and d3 * d4 < -_SLACK


@dataclass(frozen=True)
class _Chain:
    chain: TieChain
    start: tuple[float, float]
    end: tuple[float, float]
    width: float
    face: str
    required: float
    length: float
    offset: float = 0.0
    mesh: str = ""  # D-224: la dirección de las barras de la malla que lo toman («x» o «y»); vacío, una franja


def _mesh_direction(cap: PileCap, first: tuple[float, ...], last: tuple[float, ...]) -> str:
    """La dirección de las barras de la malla que toman un tirante (D-224): vacía si va sobre la línea de dos pilotes (una franja)."""
    ends = (first[0], first[1]), (last[0], last[1])
    if any(all(_distance(point, (a.x, a.y), (b.x, b.y)) <= _ON_LINE for point in ends) for a, b in combinations(cap.piles, 2)):
        return ""
    return "x" if abs(last[0] - first[0]) >= abs(last[1] - first[1]) else "y"


def _chains(cap: PileCap, layout: LayoutResult, demands: dict[int, float], levels: Mapping[str, float]) -> list[_Chain]:
    """Las cadenas de tirantes horizontales con su eje extendido, su ancho, su cara (la capa de cota más cercana: inferior,
    superior, intermedia, D-210, o la de los pilotes, D-225), su Ats,req y lo que se apartan de esa cota."""
    bottom = levels[BOTTOM]
    members = {member.bar: member for member in layout.members}
    tolerance = math.tan(math.radians(cap.stm.chain_angle))
    horizontal = [bar for bar in demands if _kind(layout, members[bar].nodes, tolerance) == "h"]
    out = []
    for chain in tie_chains(layout, horizontal, cap.stm.chain_angle):
        first, last = _point(layout, chain.nodes[0]), _point(layout, chain.nodes[-1])
        second, before = _point(layout, chain.nodes[1]), _point(layout, chain.nodes[-2])
        start = _extend(cap, first[:2], _unit(second, first))
        end = _extend(cap, last[:2], _unit(before, last))
        level = (first[2] + last[2]) / 2
        near = min(levels, key=lambda face: abs(level - levels[face]))
        mesh = "" if near in _INNER else _mesh_direction(cap, first, last)
        between = not _mesh_direction(cap, first, last) if near == PILES else _on_pile(cap, first) and _on_pile(cap, last)
        piled = near not in _INNER or between
        width = cap.pile.size if piled and not mesh else 2 * bottom
        away = max(abs(_point(layout, node)[2] - levels[near]) for node in chain.nodes)
        out.append(_Chain(chain, start, end, width, near, max(demands[bar] for bar in chain.bars), math.dist(start, end), away,
                          mesh))
    return out


def _reinforcement(cap: PileCap) -> StmReinforcement:
    """Las opciones de la selección de D-194/D-197 para las franjas del cabezal: el recubrimiento libre es el de la cara
    inferior sobre los pilotes (bottom_cover)."""
    options = cap.stm.reinforcement
    return StmReinforcement(bars=options.bars, min_count=options.min_count, end=options.end, side_cover=cap.bottom_cover,
                            clear_spacing=options.clear_spacing, max_layers=options.max_layers)


def _between(basis: Basis, cap: PileCap, chains: Sequence[_Chain]) -> Callable[[int, int, float], bool]:
    """Si las barras de una capa de cada franja caben entre las verticales que la cruzan (D-221, domain/pile_cap/placing.py)."""
    def fits(index: int, count: int, diameter: float) -> bool:
        item = chains[index]
        room = strip_slots(basis, cap, (item.start, item.end, item.width), item.face, diameter)
        return room is None or count <= room

    return fits


def _choose(basis: Basis, cap: PileCap, chains: list[_Chain]) -> list[tuple[str, int, int, bool]]:
    """Las barras de cada cadena: choose_bars con el ancho de su franja (agrupadas por ancho, para la designación común).
    Las capas se apilan desde el recubrimiento hacia arriba (`_depths`), no alrededor del nivel supuesto de los nudos: el
    centroide se pasa como la mitad de la altura, para que la profundidad no limite (solo max_layers)."""
    reinforcement = _reinforcement(cap)
    layer_spacing = basis.profile.development.min_layer_spacing()
    picked: dict[int, tuple[str, int, int, bool]] = {}
    for width in sorted({item.width for item in chains}):
        group = [index for index, item in enumerate(chains) if item.width == width]
        fits = _between(basis, cap, [chains[index] for index in group])
        _, choices = choose_bars([chains[i].required for i in group], [chains[i].length for i in group],
                                 width + 2 * reinforcement.side_cover, reinforcement, basis.bars, cover=cap.h / 2,
                                 layer_spacing=layer_spacing, fits=fits)
        for index, choice in zip(group, choices, strict=True):
            picked[index] = choice
    return [picked[index] for index in range(len(chains))]


def _distance(point: tuple[float, float], a: tuple[float, float], b: tuple[float, float]) -> float:
    dx, dy = b[0] - a[0], b[1] - a[1]
    t = max(0.0, min(1.0, ((point[0] - a[0]) * dx + (point[1] - a[1]) * dy) / (dx * dx + dy * dy or 1.0)))
    return math.hypot(point[0] - a[0] - t * dx, point[1] - a[1] - t * dy)


def _strip(item: _Chain) -> Strip:
    return item.start, item.end, item.width


def _levels(chains: list[_Chain]) -> list[int]:
    """El nivel en planta de cada franja: de mayor a menor Ats,req, el menor nivel sin otra franja que la cruce ni se
    monte sobre ella en planta (D-221)."""
    order = sorted(range(len(chains)), key=lambda i: -chains[i].required)
    levels: dict[int, int] = {}
    for index in order:
        taken = {levels[other] for other in levels if chains[other].face == chains[index].face
                 and (_segments_cross((chains[index].start, chains[index].end), (chains[other].start, chains[other].end))
                      or overlapping(_strip(chains[index]), _strip(chains[other])))}
        levels[index] = next(level for level in range(len(chains) + 1) if level not in taken)
    return [levels[index] for index in range(len(chains))]


def top_mesh(basis: Basis, cap: PileCap, bands: tuple[Band, ...], resists: Callable[[Mat], bool]) -> Mat:
    """La malla superior para el momento negativo por secciones (D-140, D-210): la menor barra permitida a la mayor separación
    con que resists la acepta (las verificaciones de flexión de la malla superior, que cuentan las franjas con As·cos²θ y
    las barras de la malla solo fuera de ellas); si ninguna alcanza, la mayor barra a la separación mínima."""
    specs = {spec.designation: spec for spec in basis.bars}
    names = sorted((name for name in cap.stm.reinforcement.bars if name in specs), key=lambda name: specs[name].diameter_mm)
    limit = _max_spacing(basis, cap)
    for name in names:
        spacing = math.floor(limit / _SPACING_STEP) * _SPACING_STEP
        while spacing >= _MIN_SPACING:
            if resists(found := _background(cap, name, spacing, bands)):
                return found
            spacing -= _SPACING_STEP
    return _background(cap, names[-1], _MIN_SPACING, bands)


def clear_top(basis: Basis, cap: PileCap, mat: Mat) -> Mat:
    """La malla superior con sus barras entre las verticales de la columna (D-221): si una fila no lo logra corriéndose entera, más junta
    en esa dirección, de 25 en 25 mm; si con ninguna separación se puede, igual, y la verificación lo dice. cap lleva las barras que
    entran bajo la columna."""
    found = mat
    while rows := clashing_rows(basis, cap.model_copy(update={"top": found})):
        denser: dict[str, BarSet] = {}
        for direction, _, _ in rows:
            own: BarSet = getattr(found, direction)
            if own.spacing - _SPACING_STEP < _MIN_SPACING:
                return mat
            denser[direction] = own.model_copy(update={"spacing": own.spacing - _SPACING_STEP})
        found = found.model_copy(update=denser)
    return found


def _max_spacing(basis: Basis, cap: PileCap) -> float:
    """La separación máxima de las barras de una malla del cabezal (mm): la de las mallas y la de retracción del perfil."""
    footing = basis.profile.footing
    return min(footing.max_bar_spacing(cap.h), footing.shrinkage_temperature_max_spacing(cap.h))


def _background(cap: PileCap, designation: str, spacing: float, bands: tuple[Band, ...]) -> Mat:
    """La malla de una cara con las mismas barras en x y en y, y sus franjas."""
    bar_set = BarSet(designation=designation, spacing=spacing, end=cap.stm.reinforcement.end or "hook90")
    return Mat(first="x", x=bar_set, y=bar_set, bands=bands)


def _mesh(basis: Basis, cap: PileCap, bands: tuple[Band, ...]) -> Mat:
    """La malla de fondo (D-140, decisión del usuario): As = mín(As,min, ρt·b·h) por metro, separación ≤ la máxima del
    perfil, la menor barra permitida; con las franjas de la cara. La separación baja de 25 en 25 mm hasta que las barras que
    caben entre los recubrimientos laterales, con las franjas, cubren ese mínimo en el ancho (D-210)."""
    profile, materials = basis.profile, basis.materials
    specs = {spec.designation: spec for spec in basis.bars}
    options = sorted((specs[name] for name in cap.stm.reinforcement.bars if name in specs), key=lambda spec: spec.diameter_mm)
    limit = _max_spacing(basis, cap)
    ratio = profile.footing.shrinkage_temperature_ratio(materials.fy)

    def covers(mat: Mat) -> bool:
        rows = mat_rows(cap.model_copy(update={"bottom": mat}), mat, basis.bars).values()
        return all(row.area >= min(profile.flexure.min_flexural_reinforcement(materials.fc, materials.fy, row.width, row.depth),
                                   ratio * row.width * cap.h) for row in rows)

    for spec in options:
        depth = cap.h - cap.bottom_face_cover - spec.diameter_mm / 2
        required = min(profile.flexure.min_flexural_reinforcement(materials.fc, materials.fy, _PER_METRE, depth),
                       ratio * _PER_METRE * cap.h)
        spacing = min(limit, math.floor(spec.area_mm2 * _PER_METRE / required / _SPACING_STEP) * _SPACING_STEP)
        while spacing >= _MIN_SPACING:
            if covers(found := _background(cap, spec.designation, spacing, bands)):
                return found
            spacing -= _SPACING_STEP
    return _background(cap, options[-1].designation, _MIN_SPACING, bands)


_BY_AREA = (MESH_TIES, "Flexion", "Acero minimo", "Franja central", "Fuera de la franja central")  # lo que resuelve una malla más densa


def bottom_mesh(basis: Basis, cap: PileCap, bands: tuple[Band, ...], failing: Callable[[Mat], Sequence[str]] | None = None) -> Mat:
    """La malla inferior (D-217, decisión del usuario: el STM propone todo el refuerzo): la de fondo (`_mesh`) y, si sus
    verificaciones por secciones no cumplen (failing da los nombres de las que fallan), con las barras más juntas en la dirección
    que lo pide, de 25 en 25 mm: solo las de la franja central (band_spacing) si es ella la que falta, y todas si no. Al llegar a
    la separación mínima, la barra siguiente. Si ninguna alcanza, la mayor barra a la separación mínima."""
    base = _mesh(basis, cap, bands)
    mat = base
    while failing is not None and (names := [name for name in failing(mat) if name.startswith(_BY_AREA)]):
        denser = mat.model_copy(update={direction: _denser(basis, cap, (mat, base), direction, own) for direction in ("x", "y")
                                        if (own := [name for name in names if name.endswith(f"(barras {direction})")])})
        if denser == mat:
            break
        mat = denser
    return mat


def _denser(basis: Basis, cap: PileCap, mats: tuple[Mat, Mat], direction: str, names: Sequence[str]) -> BarSet:
    """Las barras de una dirección con el paso siguiente de `bottom_mesh`; mats = (la malla actual, la de fondo)."""
    own: BarSet = getattr(mats[0], direction)
    central = all(name.startswith("Franja central") for name in names) and not band_fills_width(
        cap, mat_rows(cap.model_copy(update={"bottom": mats[0]}), mats[0], basis.bars)[direction])
    current = (own.band_spacing or own.spacing) if central else own.spacing
    if current - _SPACING_STEP >= _MIN_SPACING:
        return own.model_copy(update={"band_spacing" if central else "spacing": current - _SPACING_STEP})
    specs = {spec.designation: spec for spec in basis.bars}
    larger = sorted((specs[name] for name in cap.stm.reinforcement.bars
                     if name in specs and specs[name].diameter_mm > specs[own.designation].diameter_mm), key=lambda spec: spec.diameter_mm)
    if not larger:
        return own
    first: BarSet = getattr(mats[1], direction)  # la barra siguiente empieza con al menos el acero de la malla de fondo
    equal = first.spacing * larger[0].area_mm2 / specs[first.designation].area_mm2
    spacing = min(_max_spacing(basis, cap), math.floor(equal / _SPACING_STEP) * _SPACING_STEP)
    return first.model_copy(update={"designation": larger[0].designation, "spacing": spacing})


def _depths(cap: PileCap, bands: list[ProposedBand], specs: dict[str, RebarSpec], layer_spacing: float,
            levels_of: Mapping[str, float]) -> list[ProposedBand]:
    """La distancia de la cara al centroide de cada franja (D-201, coherente con D-185): los niveles en planta se apilan
    desde el recubrimiento de su cara (bottom_cover abajo, cover arriba), barra sobre barra donde se cruzan; cada nivel
    ocupa la altura de su franja más alta, n·db + (n − 1)·s con n capas a la separación libre s entre capas. En las
    capas de adentro, la cota de la capa (levels_of, D-210, D-225)."""
    def height(band: ProposedBand) -> float:
        spec = specs.get(band.designation)
        return layered_height(band.layers, spec.diameter_mm if spec is not None else 0.0, layer_spacing)

    levels = {face: stacked_levels([(band.level, height(band)) for band in bands if band.face == face], start)
              for face, start in ((FACES[0], cap.bottom_cover), (FACES[1], cap.cover))}
    return [replace(band, depth=levels_of[band.face] if band.face in _INNER else levels[band.face][band.level][0] + height(band) / 2)
            for band in bands]


def _vertical_demands(cap: PileCap, layout: LayoutResult, bars: Sequence[int], demands: Mapping[int, float],
                      scenario: int) -> list[Vertical]:
    """Los tirantes verticales de un layout: bajo qué columna o sobre qué pilote están y su Ats,req (sin barras todavía)."""
    out = []
    members = {member.bar: member for member in layout.members}
    for bar in bars:
        a = _point(layout, members[bar].nodes[0])
        column = next((c for c in cap.columns
                       if abs(a[0] - c.offset_x) <= c.cx / 2 + _SLACK and abs(a[1] - c.offset_y) <= c.cy / 2 + _SLACK), None)
        if column is not None:
            out.append(Vertical(bar, "column", column.id, "", 0, scenario, demands[bar]))
        else:
            pile = min(cap.piles, key=lambda p: math.hypot(a[0] - p.x, a[1] - p.y))
            out.append(Vertical(bar, "pile", pile.id, "", 0, scenario, demands[bar]))
    return out


def _fits_around(line: tuple[float, float], diameter: float, count: int, clear: float) -> bool:
    """Si count barras caben en el contorno rectangular de su línea con la separación libre clear."""
    return count <= math.floor(4 * (line[0] + line[1]) / (diameter + clear) + _SLACK)


def propose_dowels(basis: Basis, cap: PileCap, column: CapColumn, tie_area: float, designations: Sequence[str], *,  # noqa: PLR0913
                   credit: float = 0.0, alone: bool = False) -> tuple[Dowels | None, bool]:
    """Los pasadores de la columna con su tirante vertical (D-203, D-213, decisiones del usuario): cubren el mínimo de siempre
    (dowel_choices: 0.005·Ag y la compresión sobre φBn, D-065), descontado credit, el área de las barras de la columna, y 2 ×
    tie_area, lo que les toca del mayor tirante vertical (cada uno toma la mitad, D-201). Los declarados, y los de la pasada
    anterior (column.starters), se conservan si alcanzan: entre pasadas solo crecen. Si no, los de menor área entre las
    designaciones permitidas que caben alrededor de su línea y cuya pata cabe; con alone (los pasadores solos, porque las barras
    de la columna no se anclan), los de menor diámetro, que se anclan en menos largo. Devuelve los pasadores (None si no hacen
    falta) y si cambian los declarados."""
    support = Support(column.cx, column.cy, column.offset_x, column.offset_y, column.dowels, "")
    loads = [load.p for load in column.loads if load.kind == "factored"]
    previous = next((item for item in column.starters if item.group == "dowels"), None)
    current = column.dowels if previous is None else Dowels(designation=previous.designation, count=previous.count, end=previous.end)
    if current is not None:
        own = dowel_choices(basis, cap, support, loads, ([current.designation], current.end), minimum=2 * tie_area, credit=credit)
        if not own:
            return column.dowels, False
        if own[0]["count"] <= current.count:
            return current, current != column.dowels
    ends = HOOKS if column.dowels is None else (column.dowels.end,)
    options = dowel_choices(basis, cap, support, loads, (list(designations), ends[0]), minimum=2 * tie_area, credit=credit)
    if not options:
        return None, False
    specs = {spec.designation: spec for spec in basis.bars}
    if alone:
        options.sort(key=lambda option: specs[option["designation"]].diameter_mm)
    line = dowel_line(cap, column)
    for option in options:
        end, _, fits = leg_place(basis, cap, (column, line), option["designation"], ends)
        if fits and _fits_around(line, specs[option["designation"]].diameter_mm, option["count"], cap.stm.reinforcement.clear_spacing):
            return Dowels(designation=option["designation"], count=option["count"], end=end), True
    return Dowels(**options[0]), True


def propose_pile_anchorage(basis: Basis, cap: PileCap, tie_area: float, designations: Sequence[str],
                           minimum: int) -> tuple[PileAnchorage, bool]:
    """El anclaje del pilote a tensión (D-203): n = máx(n_mín, ⌈Ats,req/Ab⌉) con la designación de menor área; el declarado
    se conserva si alcanza. Se prefieren las barras cuya pata cabe sobre el pilote (D-213). Devuelve el anclaje y si cambió."""
    specs = {spec.designation: spec for spec in basis.bars}
    declared = cap.pile.anchorage
    own = specs.get(declared.designation) if declared is not None else None
    if declared is not None and own is not None and declared.count * own.area_mm2 >= tie_area - _SLACK:
        return declared, False
    options = []
    for name in designations:
        if name in specs:
            count = max(minimum, math.ceil(tie_area / specs[name].area_mm2 - _PARTIAL))
            options.append((leg_length(basis, name, "hook90") > cap.pile.size, count * specs[name].area_mm2, name, count))
    _, _, name, count = min(options)
    return PileAnchorage(designation=name, count=count), True


def _all_verticals(cap: PileCap, layouts: Sequence[LayoutResult], stresses: LpStresses, tolerance: float) -> list[Vertical]:
    """Los tirantes verticales de todos los escenarios (D-202), sin barras todavía."""
    out: list[Vertical] = []
    for scenario, layout in enumerate(layouts):
        members = {member.bar: member for member in layout.members}
        demands = {demand.bar: demand.area for demand in tie_requirements(layout, stresses).ties}
        out += _vertical_demands(cap, layout, [bar for bar in demands if _kind(layout, members[bar].nodes, tolerance) == "v"],
                                 demands, scenario)
    return out


def _pile_need(verticals: Sequence[Vertical]) -> float:
    return max((v.required for v in verticals if v.source == "pile"), default=0.0)


def _with_pile_bars(basis: Basis, cap: PileCap, verticals: Sequence[Vertical]) -> PileCap:
    """El cabezal con las barras del pilote que va a llevar: las declaradas o, si un tirante vertical pide más, las propuestas (D-203)."""
    need = _pile_need(verticals)
    if need <= 0:
        return cap
    options = cap.stm.reinforcement
    bars, _ = propose_pile_anchorage(basis, cap, need, options.bars, options.min_count)
    return cap.model_copy(update={"pile": cap.pile.model_copy(update={"anchorage": bars})})


def _dowel_notice(basis: Basis, column: CapColumn, dowels: Dowels, need: float, alone: bool) -> str:
    """El aviso de los pasadores propuestos (D-203, D-213): por qué se agregan a las barras de la columna y si la tracción pide
    más que esas barras (área o diámetro), que es diseño de la columna."""
    specs = {spec.designation: spec for spec in basis.bars}
    text = f"Pasadores de la columna {column.id} propuestos: {dowels.count} {dowels.designation}"
    if column.bars is None or column.bars.designation not in specs:
        return text
    bars, own = specs[column.bars.designation], specs[dowels.designation]
    named, area = f"{column.bars.count} {column.bars.designation}", column.bars.count * bars.area_mm2
    reason = (f"sus {named} no se anclan en el cabezal y los pasadores toman toda la tracción" if alone
              else f"sus {named} no alcanzan el área que hace falta")
    if 2 * need > area + _SLACK or own.diameter_mm > bars.diameter_mm + _SLACK:
        reason += (f"; el tirante vertical pide {2 * need:.0f} mm² y pasadores de {own.diameter_mm:g} mm, más que las barras de la "
                   f"columna ({area:.0f} mm², {bars.diameter_mm:g} mm): es diseño de la columna")
    return f"{text}; {reason}"


def _entering(basis: Basis, cap: PileCap, column: CapColumn, need: float) -> tuple[Dowels | None, bool, bool, tuple[Starter, ...]]:
    """Los grupos de barras que entran al cabezal bajo la columna (D-213) para su mayor Ats,req vertical, need: sus barras, con
    la mitad en cada tirante, y los pasadores por lo que falte; o, si el modelo supone que las barras de la columna no toman la
    tracción (column.starters), los pasadores por todo. Devuelve los pasadores, si cambian los declarados, si van solos y los
    grupos con su ubicación."""
    areas = {spec.designation: spec.area_mm2 for spec in basis.bars}
    alone = any(item.group == "column" and not item.tension for item in column.starters)
    single = areas[column.bars.designation] if column.bars is not None else 0.0
    count = column.bars.count if column.bars is not None else 0
    missing = need if alone else max(need - count // 2 * single, 0.0)
    dowels, changed = propose_dowels(basis, cap, column, missing, cap.stm.reinforcement.bars, credit=count * single, alone=alone)
    return dowels, changed, alone, place_starters(basis, cap, column, dowels, alone)


def _starter_ties(cap: PileCap, starters: Sequence[Starter], bottom: float) -> TieBars | None:
    """Las barras de un tirante vertical bajo la columna: la mitad de cada grupo que toma la tracción (D-201, D-213), hasta la
    cota de su gancho más alto (D-221); None si no hay ninguno."""
    groups = [TieBars(item.designation, max(1, item.count // 2), bottom, end=item.end, cover=cap.cover, low=item.seat)
              for item in starters if item.tension]
    return replace(groups[0], extra=tuple(groups[1:])) if groups else None


def _verticals(basis: Basis, cap: PileCap, verticals: list[Vertical],
               bottom: float) -> tuple[list[Vertical], list[dict[int, TieBars]], CapReinforcement]:
    """Las barras de los tirantes verticales (D-201, D-203, D-213): bajo la columna, la mitad de sus barras y de sus pasadores;
    sobre un pilote, el anclaje del pilote, propuesto si el declarado no alcanza. cap lleva ya la malla inferior propuesta, que
    fija la cota de los ganchos. Devuelve los verticales con sus barras, el refuerzo de cada uno por escenario y lo propuesto
    (pasadores, grupos con su ubicación, anclaje y avisos)."""
    options = cap.stm.reinforcement
    warnings: list[str] = []
    dowels: list[tuple[str, Dowels]] = []
    starters: dict[str, tuple[Starter, ...]] = {}
    for column in cap.columns:
        need = max((v.required for v in verticals if v.source == "column" and v.owner == column.id), default=0.0)
        found, changed, alone, starters[column.id] = _entering(basis, cap, column, need)
        if changed and found is not None:
            dowels.append((column.id, found))
            warnings.append(_dowel_notice(basis, column, found, need, alone))
    pile_need = _pile_need(verticals)
    anchorage = cap.pile.anchorage
    proposed_pile = None
    if pile_need > 0:
        anchorage, changed = propose_pile_anchorage(basis, cap, pile_need, options.bars, options.min_count)
        if changed:
            proposed_pile = anchorage
            warnings.append(f"Anclaje del pilote propuesto por sus tirantes verticales: {anchorage.count} {anchorage.designation}; "
                            "el refuerzo del pilote es diseño del pilote")
    pile_bars = None if anchorage is None else TieBars(anchorage.designation, anchorage.count, bottom, end="hook90", cover=cap.cover)
    out, ties = [], [dict[int, TieBars]() for _ in range(max((v.scenario for v in verticals), default=-1) + 1)]
    for vertical in verticals:
        bars = _starter_ties(cap, starters[vertical.owner], bottom) if vertical.source == "column" else pile_bars
        if bars is None:
            out.append(vertical)
            continue
        out.append(replace(vertical, designation=bars.designation, count=bars.count,
                           extra=tuple((group.designation, group.count) for group in bars.extra)))
        ties[vertical.scenario][vertical.bar] = bars
    return out, ties, CapReinforcement(dowels=tuple(dowels), pile_anchorage=proposed_pile, warnings=tuple(warnings),
                                       starters=tuple(starters.items()))


def with_pile_ends(basis: Basis, cap: PileCap, proposal: CapReinforcement) -> CapReinforcement:
    """La propuesta con las barras del pilote terminadas bajo la pila superior definitiva (D-213): la cota hasta la que se anclan
    los tirantes verticales sobre un pilote. Por abajo no terminan en el cabezal: siguen en el pilote, y su largo ahí es diseño del
    pilote (D-225)."""
    high = pile_bar_end(basis, cap, proposal.top)
    piles = {(item.scenario, item.bar) for item in proposal.verticals if item.source == "pile" and item.count}
    if not piles:
        return proposal
    ties = tuple({bar: replace(bars, high=high, low=-math.inf) if (index, bar) in piles else bars for bar, bars in own.items()}
                 for index, own in enumerate(proposal.scenario_ties))
    return replace(proposal, scenario_ties=ties, tie_bars=ties[0])


def _envelope_chains(cap: PileCap, layouts: Sequence[LayoutResult], stresses: LpStresses,
                     levels: Mapping[str, float]) -> tuple[list[_Chain], list[EnvelopeTie], list[list[_Chain]]]:
    """Las cadenas de cada escenario y su envolvente (D-202, domain/strut_and_tie/scenarios.py): el mismo tirante en la misma
    posición (en la misma cara) es una sola franja, con el mayor Ats,req y la unión de los tramos; con un solo layout, las
    cadenas de siempre (D-201)."""
    per: list[list[_Chain]] = []
    runs: list[Run] = []
    for index, layout in enumerate(layouts):
        demands = {demand.bar: demand.area for demand in tie_requirements(layout, stresses).ties}
        chains = _chains(cap, layout, demands, levels)
        per.append(chains)
        runs += [Run(index, c, item.start, item.end, item.required, item.width, item.face) for c, item in enumerate(chains)
                 if not item.mesh]
    ties = list(envelope(runs, cap.stm.chain_angle))
    merged = []
    for tie in ties:
        lead = per[tie.runs_data[tie.runs.index(tie.governing)].scenario][tie.runs_data[tie.runs.index(tie.governing)].index]
        start, end = (tie.start[0], tie.start[1]), (tie.end[0], tie.end[1])
        merged.append(replace(lead, start=start, end=end, required=tie.required, length=math.dist(start, end)))
    return merged, ties, per


def _mesh_ties(per: Sequence[Sequence[_Chain]]) -> tuple[MeshTie, ...]:
    """Los tirantes de cada escenario que toma la malla (D-224); el que se desvía θ de sus barras (hasta chain_angle) pide 1/cos²θ más
    (la barra aporta As·cos²θ, D-201)."""
    out = []
    for scenario, chains in enumerate(per):
        for item in chains:
            if item.mesh:
                along, across = (0, 1) if item.mesh == "x" else (1, 0)
                span = sorted((item.start[along], item.end[along]))
                cosine = (span[1] - span[0]) / item.length
                out.append(MeshTie(scenario, item.chain.bars, item.face, item.mesh, (item.start[across] + item.end[across]) / 2,
                                   (span[0], span[1]), item.width, item.required / cosine**2))
    return tuple(out)


def _anchor_band(basis: Basis, cap: PileCap, chain: _Chain, pick: tuple[str, int, int, bool], given: tuple[float, float]) -> Anchored:
    """El extremo y, si hace falta, el diámetro de una franja (D-203, design/strut_and_tie/anchorage.py): la elegida y las
    barras permitidas de menor diámetro (su número y sus capas por choose_bars con el ancho de la franja). given = (el largo
    disponible, el alto para la pata, D-213)."""
    available, room = given
    reinforcement = _reinforcement(cap)
    specs = {spec.designation: spec for spec in basis.bars}
    layer_spacing = basis.profile.development.min_layer_spacing()
    options: list[Option] = [pick]
    if pick[0] in specs:
        limit = specs[pick[0]].diameter_mm
        smaller = [specs[name] for name in reinforcement.bars if name in specs and specs[name].diameter_mm < limit]
        for spec in sorted(smaller, key=lambda spec: -spec.diameter_mm):
            _, found = choose_bars([chain.required], [chain.length], chain.width + 2 * reinforcement.side_cover, reinforcement, [spec],
                                   cover=cap.h / 2, layer_spacing=layer_spacing, fits=_between(basis, cap, [chain]))
            options += found
    return anchor(options, lambda name, end: _need(basis, cap, name, end, (room, _strip(chain))), available, cap.stm.reinforcement.end)


def _overrides(cap: PileCap, chains: list[_Chain]) -> tuple[dict[int, tuple[str, int, int | None]], list[str]]:
    """Franja → barras de las anulaciones por posición (D-201) y los avisos de las que no encontraron franja."""
    overridden: dict[int, tuple[str, int, int | None]] = {}
    warnings = []
    for override in cap.stm.reinforcement.overrides:
        near = [i for i, item in enumerate(chains) if _distance(override.point, item.start, item.end) <= cap.stm.grid_spacing / 2]
        if near:
            overridden[min(near, key=lambda i: _distance(override.point, chains[i].start, chains[i].end))] = (
                override.designation, override.count, override.layers)
        else:
            warnings.append(f"La anulación en ({override.point[0]:g}, {override.point[1]:g}) no encontró una franja: no se aplicó")
    return overridden, warnings


def _band_choice(basis: Basis, cap: PileCap, item: _Chain, pick: tuple[tuple[str, int, int, bool], bool],
                 given: tuple[float | None, float]) -> tuple[str, int, int, bool, BarEnd]:
    """Las barras y el extremo de una franja: sin el largo disponible (reach), el extremo provisional; con él, el que ancla
    (D-203) y cuya pata cabe en el alto room (D-213), y con una anulación, solo su extremo. given = (reach, room)."""
    reach, room = given
    (name, count, layers, fits), declared = pick
    if reach is None:
        return name, count, layers, fits, cap.stm.reinforcement.end or ENDS[0]
    if declared:
        found = anchor([(name, count, layers, fits)], lambda n, e: _need(basis, cap, n, e, (room, _strip(item))), reach,
                       cap.stm.reinforcement.end)
    else:
        found = _anchor_band(basis, cap, item, (name, count, layers, fits), (reach, room))
    return found.designation, found.count, found.layers, found.fits, found.end


def propose(basis: Basis, cap: PileCap, layouts: Sequence[LayoutResult], stresses: LpStresses,  # noqa: PLR0913, PLR0914
            levels: tuple[float | None, ...], *, available: Mapping[tuple[int, int], float] | None = None,
            failing: Callable[[Mat], Sequence[str]] | None = None) -> CapReinforcement:
    """El armado que propone el STM para los layouts del cabezal (D-201): uno con un solo modelo o uno por escenario, con
    las franjas de su envolvente (D-202). Con available ((escenario, barra) → el largo disponible para anclar que midió la
    verificación), el extremo y el diámetro de cada franja (D-203); sin él, el extremo provisional. levels son las cotas de
    las capas inferior y superior y, si las hay, la de la intermedia (con la columna en tracción, D-210) y la de los pilotes en
    tracción (D-225), en el orden de FACES. failing son las verificaciones por
    secciones que no cumple una malla inferior (D-217); sin él, la de fondo."""
    levels_of = {face: level for face, level in zip(FACES, levels, strict=False) if level is not None}
    bottom = levels_of[BOTTOM]
    tolerance = math.tan(math.radians(cap.stm.chain_angle))
    demanded = _all_verticals(cap, layouts, stresses, tolerance)
    placed = _with_pile_bars(basis, cap, demanded)  # D-221: las franjas caben entre las barras del pilote que lleve
    chains, ties, per = _envelope_chains(cap, layouts, stresses, levels_of)
    picks = _choose(basis, placed, chains) if chains else []
    plan_levels = _levels(chains)
    specs = {spec.designation: spec for spec in basis.bars}
    layer_spacing = basis.profile.development.min_layer_spacing()
    overridden, warnings = _overrides(cap, chains)
    room_levels = {**levels_of, BOTTOM: cap.bottom_cover, TOP: cap.cover}
    proposed = []
    for index, (item, (name, count, layers, fits)) in enumerate(zip(chains, picks, strict=True)):
        declared = index in overridden
        if declared:
            name, count, override_layers = overridden[index]
            layers = override_layers or layers
        covers = tuple((run.scenario, per[run.scenario][run.index].chain.bars, run.required) for run in ties[index].runs_data)
        reach = None if available is None else min(
            (available[(scenario, bar)] for scenario, bars, _ in covers for bar in bars if (scenario, bar) in available), default=math.inf)
        name, count, layers, fits, end = _band_choice(basis, placed, item, ((name, count, layers, fits), declared),
                                                      (reach, horizontal_room(cap, item.face, room_levels[item.face])))
        spec = specs.get(name)
        area = count * spec.area_mm2 if spec is not None else 0.0
        proposed.append(ProposedBand(item.chain.bars, item.chain.nodes, item.start, item.end, item.width, item.face, plan_levels[index],
                                     name, count, layers, item.required, area, fits, declared, covers=covers, bar_end=end,
                                     offset=item.offset))
    proposed = _depths(cap, proposed, specs, layer_spacing, levels_of)
    scenario_ties: list[dict[int, TieBars]] = [{} for _ in layouts]
    for band in proposed:
        spec = specs.get(band.designation)
        # el armado provisional (sin available) mide el largo hasta el extremo del eje; el recorte ya va en lo que necesita cada barra
        cuts = () if available is None or spec is None else end_cuts(cap, (band.start, band.end, band.width), spec.diameter_mm)
        for scenario, bars, _ in band.covers:
            for bar in bars:
                scenario_ties[scenario][bar] = TieBars(band.designation, band.count, band.depth, end=band.bar_end,
                                                       cover=cap.cover, clear_spacing=cap.stm.reinforcement.clear_spacing,
                                                       layers=band.layers, layer_spacing=layer_spacing, cuts=cuts)
    bands = {face: tuple(Band(start=b.start, end=b.end, width=b.width, designation=b.designation, count=b.count, layers=b.layers,
                              layer_spacing=layer_spacing, level=b.level, bar_end=b.bar_end, required=b.required)
                         for b in proposed if b.face == face) for face in FACES}
    meshed = _mesh_ties(per)

    def lacking(mat: Mat) -> tuple[str, ...]:
        short = failing_directions(basis, cap.model_copy(update={"bottom": mat}), meshed, bottom, FACES[0])
        return *(failing(mat) if failing is not None else ()), *short

    lower = bottom_mesh(basis, cap, bands["inferior"], lacking)
    verticals, vertical_ties, given = _verticals(basis, cap.model_copy(update={"bottom": lower}), demanded, bottom)
    for scenario, own in enumerate(vertical_ties):
        scenario_ties[scenario].update(own)
    upper = _mesh(basis, cap, bands["superior"]) if bands["superior"] else None
    scenario_ties = list(with_mesh_ties(basis, cap.model_copy(update={"bottom": lower, "top": upper}), meshed, bottom, scenario_ties))
    scenario_chains = tuple(tuple(item.chain for item in chains_of) for chains_of in per)
    return CapReinforcement(tuple(proposed), tuple(verticals), lower, upper, scenario_ties[0] if scenario_ties else {},
                            scenario_chains[0] if scenario_chains else (), (*warnings, *given.warnings), tuple(scenario_ties),
                            scenario_chains, given.dowels, given.pile_anchorage,
                            starters=given.starters, mesh_ties=meshed,
                            **{name: BandLayer(level=levels_of[face], bands=bands[face]) if bands[face] else None
                               for name, face in (("middle", MIDDLE), ("pile_layer", PILES))})


def anchored_span(basis: Basis, cap: PileCap, line: tuple[tuple[float, float], int], given: tuple[float, float]) -> tuple[float, float]:
    """Entre qué coordenadas puede terminar un tirante de una capa de adentro que pasa por un punto y va a lo largo de un eje (line = (ese
    punto, 0 para x y 1 para y)): donde la barra permitida que menos largo pide, con el extremo declarado o el mejor de los posibles,
    todavía se ancla antes del recubrimiento (ACI 23.8.2, NSR-10 C-A.4.3), sin contar la zona nodal extendida (D-225). given = (el ancho
    de su franja, la cota de la capa). Si no cabe ninguna, el punto."""
    point, axis = line
    width, level = given
    way = (1.0, 0.0) if axis == 0 else (0.0, 1.0)
    strip = _extend(cap, point, (-way[0], -way[1])), _extend(cap, point, way), width
    options = cap.stm.reinforcement
    ends = (options.end,) if options.end else ENDS
    room = horizontal_room(cap, MIDDLE, level)
    needs = [need for name in options.bars for end in ends if (need := _need(basis, cap, name, end, (room, strip))) is not None]
    if not needs:
        return point[axis], point[axis]
    return min(strip[0][axis] + min(needs), point[axis]), max(strip[1][axis] - min(needs), point[axis])


def _need(basis: Basis, cap: PileCap, name: str, end: BarEnd, given: tuple[float, Strip]) -> float | None:
    """El largo que necesita, desde el eje de la franja, una barra con su extremo: el de desarrollo (D-203) más lo que la barra más corta
    termina antes que el eje (D-222); None si su pata no cabe en el alto libre (D-213). given = (ese alto, la franja)."""
    room, strip = given
    spec = next((item for item in basis.bars if item.designation == name), None)
    if spec is None or leg_length(basis, name, end) > room:
        return None
    length = tie_development(basis, TieBars(name, 1, cap.bottom_cover, end=end, cover=cap.cover,
                                            clear_spacing=cap.stm.reinforcement.clear_spacing), spec)
    if isinstance(length, StructuredError):
        return None
    return length.length + max(cut for _, cut in end_cuts(cap, strip, spec.diameter_mm))
