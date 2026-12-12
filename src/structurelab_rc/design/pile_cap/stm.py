"""El refuerzo que propone el STM de un cabezal (fase F7d, D-201): con method = "stm" el usuario no declara la malla y el
STM la diseña a partir de su modelo.

Decisiones del usuario (plan de F7d):

- **Franjas:** una por cadena de tirantes horizontales colineales (D-196), en la dirección del tirante (ortogonal,
  diagonal u oblicua), de cara a cara menos el recubrimiento a lo largo de su eje, con las barras elegidas por el mayor
  Ats,req de la cadena (`choose_bars`, D-194/D-197, capas si hace falta). Ancho: el del pilote si los dos extremos de la
  cadena son pilotes; si no, el de la cara nodal wt = 2·(h − d) (D-185). Las franjas que se cruzan en planta van en
  niveles distintos (de abajo arriba por mayor Ats,req), apilados desde el recubrimiento; el centroide de cada tirante,
  con su nivel y sus capas (`_depths`), y el STM se repite con los nudos en el más alto (domain/pile_cap/stm.py).
- **Tirantes verticales:** bajo una columna, la mitad de sus pasadores (los que caen en su mitad del área); sobre un
  pilote, `pile.anchorage`; sin ellos, el tirante queda sin barras (la verificación da INCOMPLETE).
- **Malla de fondo** (fuera de las franjas): la regla mínima vigente de los cabezales (D-138/D-140): As = mín(As,min,
  ρt·b·h) por franja de 1 m sin demanda de flexión, con la separación máxima del perfil y la menor barra permitida.
- **Anulaciones** por posición, como en 2D (D-194): la franja cuyo eje pasa a menos de media separación de malla del
  punto toma las barras declaradas.
"""

import math
from collections.abc import Sequence
from dataclasses import dataclass, field, replace

from structurelab_rc.design.strut_and_tie.ties import choose_bars
from structurelab_rc.domain.basis import Basis
from structurelab_rc.domain.strut_and_tie.chains import tie_chains
from structurelab_rc.domain.strut_and_tie.details import TieBars, TieChain
from structurelab_rc.domain.strut_and_tie.scenarios import EnvelopeTie, Run, envelope
from structurelab_rc.domain.strut_and_tie.strengths import LpStresses, tie_requirements
from structurelab_rc.mechanics.polygon import ray_exit
from structurelab_rc.mechanics.stm.layout import LayoutResult
from structurelab_rc.model.catalog import RebarSpec
from structurelab_rc.model.footing import Band, BarSet, Mat
from structurelab_rc.model.pile_cap import PileCap
from structurelab_rc.model.strut_and_tie import StmReinforcement

_DIM = 3
_SPACING_STEP = 25.0  # mm: la separación de la malla de fondo se redondea hacia abajo a 25 mm
_MIN_SPACING = 100.0  # mm: con menos, se pasa a la barra siguiente
_PER_METRE = 1000.0  # mm
_SLACK = 1e-6


@dataclass(frozen=True)
class ProposedBand:
    """Una franja propuesta: la cadena de tirantes que arma (barras del layout y nudos), el eje en planta de extremo a
    extremo de las barras, el ancho, la cara (inferior o superior), el nivel en planta, la designación, el número de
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

    @property
    def angle(self) -> float:
        return math.atan2(self.end[1] - self.start[1], self.end[0] - self.start[0]) % math.pi


@dataclass(frozen=True)
class Vertical:
    """Un tirante vertical: la barra del layout, de dónde salen sus barras («column» o «pile»), el id de la columna o del
    pilote, y la designación y el número de barras (0 si faltan)."""

    bar: int
    source: str
    owner: str
    designation: str
    count: int
    scenario: int = 0  # D-202: el escenario del layout de la barra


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


def _chains(cap: PileCap, layout: LayoutResult, demands: dict[int, float], levels: tuple[float, float]) -> list[_Chain]:
    """Las cadenas de tirantes horizontales con su eje extendido, su ancho, su cara y su Ats,req."""
    bottom, top = levels
    members = {member.bar: member for member in layout.members}
    tolerance = math.tan(math.radians(cap.stm.chain_angle))
    horizontal = [bar for bar in demands if _kind(layout, members[bar].nodes, tolerance) == "h"]
    out = []
    for chain in tie_chains(layout, horizontal, cap.stm.chain_angle):
        first, last = _point(layout, chain.nodes[0]), _point(layout, chain.nodes[-1])
        second, before = _point(layout, chain.nodes[1]), _point(layout, chain.nodes[-2])
        start = _extend(cap, first[:2], _unit(second, first))
        end = _extend(cap, last[:2], _unit(before, last))
        width = cap.pile.size if _on_pile(cap, first) and _on_pile(cap, last) else 2 * bottom
        level = (first[2] + last[2]) / 2
        face = "inferior" if abs(level - bottom) <= abs(level - top) else "superior"
        out.append(_Chain(chain, start, end, width, face, max(demands[bar] for bar in chain.bars), math.dist(start, end)))
    return out


def _reinforcement(cap: PileCap) -> StmReinforcement:
    """Las opciones de la selección de D-194/D-197 para las franjas del cabezal: el recubrimiento libre es el de la cara
    inferior sobre los pilotes (bottom_cover)."""
    options = cap.stm.reinforcement
    return StmReinforcement(bars=options.bars, min_count=options.min_count, end=options.end, side_cover=cap.bottom_cover,
                            clear_spacing=options.clear_spacing, max_layers=options.max_layers)


def _choose(basis: Basis, cap: PileCap, chains: list[_Chain]) -> list[tuple[str, int, int, bool]]:
    """Las barras de cada cadena: choose_bars con el ancho de su franja (agrupadas por ancho, para la designación común).
    Las capas se apilan desde el recubrimiento hacia arriba (`_depths`), no alrededor del nivel supuesto de los nudos: el
    centroide se pasa como la mitad de la altura, para que la profundidad no limite (solo max_layers)."""
    reinforcement = _reinforcement(cap)
    layer_spacing = basis.profile.development.min_layer_spacing()
    picked: dict[int, tuple[str, int, int, bool]] = {}
    for width in sorted({item.width for item in chains}):
        group = [index for index, item in enumerate(chains) if item.width == width]
        _, choices = choose_bars([chains[i].required for i in group], [chains[i].length for i in group],
                                 width + 2 * reinforcement.side_cover, reinforcement, basis.bars, cover=cap.h / 2,
                                 layer_spacing=layer_spacing)
        for index, choice in zip(group, choices, strict=True):
            picked[index] = choice
    return [picked[index] for index in range(len(chains))]


def _distance(point: tuple[float, float], a: tuple[float, float], b: tuple[float, float]) -> float:
    dx, dy = b[0] - a[0], b[1] - a[1]
    t = max(0.0, min(1.0, ((point[0] - a[0]) * dx + (point[1] - a[1]) * dy) / (dx * dx + dy * dy or 1.0)))
    return math.hypot(point[0] - a[0] - t * dx, point[1] - a[1] - t * dy)


def _levels(chains: list[_Chain]) -> list[int]:
    """El nivel en planta de cada franja: de mayor a menor Ats,req, el menor nivel sin otra franja que la cruce."""
    order = sorted(range(len(chains)), key=lambda i: -chains[i].required)
    levels: dict[int, int] = {}
    for index in order:
        taken = {levels[other] for other in levels if chains[other].face == chains[index].face
                 and _segments_cross((chains[index].start, chains[index].end), (chains[other].start, chains[other].end))}
        levels[index] = next(level for level in range(len(chains) + 1) if level not in taken)
    return [levels[index] for index in range(len(chains))]


def _mesh(basis: Basis, cap: PileCap, bands: tuple[Band, ...]) -> Mat:
    """La malla de fondo (D-140, decisión del usuario): As = mín(As,min, ρt·b·h) por metro, separación ≤ la máxima del
    perfil, la menor barra permitida; con las franjas de la cara."""
    profile, materials = basis.profile, basis.materials
    specs = {spec.designation: spec for spec in basis.bars}
    options = sorted((specs[name] for name in cap.stm.reinforcement.bars if name in specs), key=lambda spec: spec.diameter_mm)
    limit = min(profile.footing.max_bar_spacing(cap.h), profile.footing.shrinkage_temperature_max_spacing(cap.h))
    ratio = profile.footing.shrinkage_temperature_ratio(materials.fy)
    chosen = options[-1], _MIN_SPACING
    for spec in options:
        depth = cap.h - cap.bottom_face_cover - spec.diameter_mm / 2
        required = min(profile.flexure.min_flexural_reinforcement(materials.fc, materials.fy, _PER_METRE, depth),
                       ratio * _PER_METRE * cap.h)
        spacing = min(limit, math.floor(spec.area_mm2 * _PER_METRE / required / _SPACING_STEP) * _SPACING_STEP)
        if spacing >= _MIN_SPACING:
            chosen = spec, spacing
            break
    spec, spacing = chosen
    bar_set = BarSet(designation=spec.designation, spacing=spacing, end=cap.stm.reinforcement.end)
    return Mat(first="x", x=bar_set, y=bar_set, bands=bands)


def _depths(cap: PileCap, bands: list[ProposedBand], specs: dict[str, RebarSpec], layer_spacing: float) -> list[ProposedBand]:
    """La distancia de la cara al centroide de cada franja (D-201, coherente con D-185): los niveles en planta se apilan
    desde el recubrimiento de su cara (bottom_cover abajo, cover arriba), barra sobre barra donde se cruzan; cada nivel
    ocupa la altura de su franja más alta, n·db + (n − 1)·s con n capas a la separación libre s entre capas."""
    def height(band: ProposedBand) -> float:
        spec = specs.get(band.designation)
        diameter = spec.diameter_mm if spec is not None else 0.0
        return band.layers * diameter + (band.layers - 1) * layer_spacing

    out = []
    for band in bands:
        start = cap.bottom_cover if band.face == "inferior" else cap.cover
        below: dict[int, float] = {}
        for other in bands:
            if other.face == band.face and other.level < band.level:
                below[other.level] = max(below.get(other.level, 0.0), height(other))
        out.append(replace(band, depth=start + sum(below.values()) + height(band) / 2))
    return out


def _verticals(cap: PileCap, layout: LayoutResult, bars: Sequence[int], bottom: float) -> tuple[list[Vertical], dict[int, TieBars]]:
    """Los tirantes verticales: la mitad de los pasadores de la columna o el anclaje del pilote (decisión del usuario)."""
    out, ties = [], {}
    members = {member.bar: member for member in layout.members}
    for bar in bars:
        a = _point(layout, members[bar].nodes[0])
        column = next((c for c in cap.columns
                       if abs(a[0] - c.offset_x) <= c.cx / 2 + _SLACK and abs(a[1] - c.offset_y) <= c.cy / 2 + _SLACK), None)
        if column is not None:
            dowels = column.dowels
            designation, count = (dowels.designation, max(1, dowels.count // 2)) if dowels is not None else ("", 0)
            out.append(Vertical(bar, "column", column.id, designation, count))
        else:
            pile = min(cap.piles, key=lambda p: math.hypot(a[0] - p.x, a[1] - p.y))
            anchorage = cap.pile.anchorage
            designation, count = (anchorage.designation, anchorage.count) if anchorage is not None else ("", 0)
            out.append(Vertical(bar, "pile", pile.id, designation, count))
        if out[-1].count:
            ties[bar] = TieBars(out[-1].designation, out[-1].count, bottom, end="hook90", cover=cap.cover)
    return out, ties


def _envelope_chains(cap: PileCap, layouts: Sequence[LayoutResult], stresses: LpStresses,
                     levels: tuple[float, float]) -> tuple[list[_Chain], list[EnvelopeTie], list[list[_Chain]]]:
    """Las cadenas de cada escenario y su envolvente (D-202, domain/strut_and_tie/scenarios.py): el mismo tirante en la misma
    posición (en la misma cara) es una sola franja, con el mayor Ats,req y la unión de los tramos; con un solo layout, las
    cadenas de siempre (D-201)."""
    per: list[list[_Chain]] = []
    runs: list[Run] = []
    for index, layout in enumerate(layouts):
        demands = {demand.bar: demand.area for demand in tie_requirements(layout, stresses).ties}
        chains = _chains(cap, layout, demands, levels)
        per.append(chains)
        runs += [Run(index, c, item.start, item.end, item.required, item.width, item.face) for c, item in enumerate(chains)]
    ties = list(envelope(runs, cap.stm.chain_angle))
    merged = []
    for tie in ties:
        lead = per[tie.runs_data[tie.runs.index(tie.governing)].scenario][tie.runs_data[tie.runs.index(tie.governing)].index]
        start, end = (tie.start[0], tie.start[1]), (tie.end[0], tie.end[1])
        merged.append(replace(lead, start=start, end=end, required=tie.required, length=math.dist(start, end)))
    return merged, ties, per


def propose(basis: Basis, cap: PileCap, layouts: Sequence[LayoutResult], stresses: LpStresses,
            levels: tuple[float, float]) -> CapReinforcement:
    """El armado que propone el STM para los layouts del cabezal (D-201): uno con un solo modelo o uno por escenario, con
    las franjas de su envolvente (D-202)."""
    bottom, _ = levels
    tolerance = math.tan(math.radians(cap.stm.chain_angle))
    chains, ties, per = _envelope_chains(cap, layouts, stresses, levels)
    picks = _choose(basis, cap, chains) if chains else []
    plan_levels = _levels(chains)
    specs = {spec.designation: spec for spec in basis.bars}
    layer_spacing = basis.profile.development.min_layer_spacing()
    warnings: list[str] = []
    overridden: dict[int, tuple[str, int, int | None]] = {}
    for override in cap.stm.reinforcement.overrides:
        near = [i for i, item in enumerate(chains) if _distance(override.point, item.start, item.end) <= cap.stm.grid_spacing / 2]
        if near:
            overridden[min(near, key=lambda i: _distance(override.point, chains[i].start, chains[i].end))] = (
                override.designation, override.count, override.layers)
        else:
            warnings.append(f"La anulación en ({override.point[0]:g}, {override.point[1]:g}) no encontró una franja: no se aplicó")
    proposed = []
    for index, (item, (name, count, layers, fits)) in enumerate(zip(chains, picks, strict=True)):
        declared = index in overridden
        if declared:
            name, count, override_layers = overridden[index]
            layers = override_layers or layers
        spec = specs.get(name)
        area = count * spec.area_mm2 if spec is not None else 0.0
        covers = tuple((run.scenario, per[run.scenario][run.index].chain.bars, run.required) for run in ties[index].runs_data)
        proposed.append(ProposedBand(item.chain.bars, item.chain.nodes, item.start, item.end, item.width, item.face, plan_levels[index],
                                     name, count, layers, item.required, area, fits, declared, covers=covers))
    proposed = _depths(cap, proposed, specs, layer_spacing)
    scenario_ties: list[dict[int, TieBars]] = [{} for _ in layouts]
    for band in proposed:
        for scenario, bars, _ in band.covers:
            for bar in bars:
                scenario_ties[scenario][bar] = TieBars(band.designation, band.count, band.depth, end=cap.stm.reinforcement.end,
                                                       cover=cap.cover, clear_spacing=cap.stm.reinforcement.clear_spacing,
                                                       layers=band.layers, layer_spacing=layer_spacing)
    verticals: list[Vertical] = []
    for scenario, layout in enumerate(layouts):
        members = {member.bar: member for member in layout.members}
        demands = [demand.bar for demand in tie_requirements(layout, stresses).ties]
        found, vertical_ties = _verticals(cap, layout, [bar for bar in demands if _kind(layout, members[bar].nodes, tolerance) == "v"],
                                          bottom)
        verticals += [replace(item, scenario=scenario) for item in found]
        scenario_ties[scenario].update(vertical_ties)
    bands = {face: tuple(Band(start=b.start, end=b.end, width=b.width, designation=b.designation, count=b.count, layers=b.layers,
                              level=b.level, bar_end=cap.stm.reinforcement.end, required=b.required)
                         for b in proposed if b.face == face) for face in ("inferior", "superior")}
    bottom_mesh = _mesh(basis, cap, bands["inferior"])
    top_mesh = _mesh(basis, cap, bands["superior"]) if bands["superior"] else None
    scenario_chains = tuple(tuple(item.chain for item in chains_of) for chains_of in per)
    return CapReinforcement(tuple(proposed), tuple(verticals), bottom_mesh, top_mesh, scenario_ties[0] if scenario_ties else {},
                            scenario_chains[0] if scenario_chains else (), tuple(warnings), tuple(scenario_ties), scenario_chains)
