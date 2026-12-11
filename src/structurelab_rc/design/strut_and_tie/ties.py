"""Selección de las barras de los tirantes de una región de bielas y tirantes (fase F6a, D-194; decisiones del usuario en
la consulta y el plan de F6a).

- Con una designación d, cada tirante lleva n = máx(n_mín, ⌈Ats,req/Ab⌉) barras (Ats,req de F5a, tie_requirements), que
  deben caber en una capa a lo ancho del espesor: n·db + (n − 1)·s_libre ≤ t − 2·recubrimiento lateral.
- Se prefiere un mismo diámetro en los tirantes del elemento: entre las designaciones que caben en todos, la de menor
  volumen de acero Σ n·Ab·ℓ (empate: el menor diámetro). Si ninguna es común, cada tirante toma su menor área n·Ab entre
  las que caben (empate: menos barras, luego el menor diámetro).
- Un tirante sin ninguna designación que quepa se reporta con la mayor designación permitida y el mayor número de barras
  que entra (al menos una por capa), y su «Tirante: area» da FAIL con la salida en la nota (ajuste del usuario).
- Varias capas (D-197): hasta reinforcement.max_layers capas iguales y alineadas de ⌈n/k⌉ barras, que caben si cada capa
  cabe a lo ancho y la capa exterior respeta el recubrimiento lateral con el centroide en `cover` (D-185):
  cover − (k − 1)/2·(db + s_v) − db/2 ≥ recubrimiento, con s_v la separación libre entre capas del perfil (ACI 25.2.2;
  NSR C.7.6.2). Por etapas: todo lo anterior con una capa; solo si algo no cabe, con dos, y así hasta max_layers. El
  número de capas es único por cadena (ajuste del usuario).
- Anulación: las barras declaradas por el usuario para el tirante cuyo eje pasa a menos de media separación de malla del
  punto; si no hay ninguno, aviso. Las anuladas no entran en la designación común.
- El centroide del refuerzo queda a `cover` de la cara (D-185), así que wt = 2·cover (R23.8.1 / C-RA.4.2).
- Las barras mixed (tracción en alguna combinación) se tratan como tirantes con su mayor tracción.
- Por cadena (D-196, decisión del usuario): los tramos colineales (desvío ≤ reinforcement.chain_angle) son una barra
  continua y se eligen juntos, con el mayor Ats,req de sus tramos y el largo de la cadena; una anulación vale para toda
  la cadena de su tramo.
"""

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field

from structurelab_rc.domain.basis import Basis
from structurelab_rc.domain.strut_and_tie.chains import tie_chains
from structurelab_rc.domain.strut_and_tie.details import TieBars, TieChain
from structurelab_rc.domain.strut_and_tie.region import RegionAnalysis
from structurelab_rc.model.catalog import RebarSpec
from structurelab_rc.model.strut_and_tie import StmRegion, StmReinforcement

_SLACK = 1e-9  # mm: holgura de la cabida en una capa
_PARTIAL = 1e-12  # fracción de barra que no obliga a una barra más
WAY_OUT = "aumentar el espesor, usar un diámetro mayor, aumentar el cover o max_layers"

Choice = tuple[str, int, int, bool]  # designación, número total de barras, capas y si caben


@dataclass(frozen=True)
class TieChoice:
    """El refuerzo de un tirante: la barra del layout, sus nudos, Ats,req (mm²), su largo (mm), la designación, el número de
    barras (total), el área colocada (mm²), si caben, si es una anulación del usuario, su cadena y sus capas (D-197)."""

    bar: int
    nodes: tuple[int, int]
    required: float
    length: float
    designation: str
    count: int
    area: float
    fits: bool
    override: bool
    chain: int = 0  # índice de su cadena en TieSelection.chains (D-196)
    layers: int = 1  # capas iguales y alineadas (D-197)


@dataclass(frozen=True)
class TieSelection:
    """Las elecciones, la designación común (None si no la hay), los avisos, el refuerzo para la verificación (barra →
    TieBars), los tirantes que no caben en una capa (barra → nota con la salida) y las cadenas de tirantes (D-196)."""

    choices: tuple[TieChoice, ...] = ()
    common: str | None = None
    warnings: tuple[str, ...] = ()
    tie_bars: Mapping[int, TieBars] = field(default_factory=dict)
    unfit: Mapping[int, str] = field(default_factory=dict)
    chains: tuple[TieChain, ...] = ()


def _count(required: float, area: float, minimum: int) -> int:
    return max(minimum, math.ceil(required / area - _PARTIAL))


@dataclass(frozen=True)
class _Room:
    """Lo que limita la cabida: espesor, centroide (cover) y separación libre entre capas (mm)."""

    thickness: float
    cover: float
    layer_spacing: float


def _across(count: int, diameter: float, room: _Room, reinforcement: StmReinforcement) -> bool:
    width = room.thickness - 2 * reinforcement.side_cover
    return count * diameter + (count - 1) * reinforcement.clear_spacing <= width + _SLACK


def _deep(layers: int, diameter: float, room: _Room, reinforcement: StmReinforcement) -> bool:
    """La capa exterior respeta el recubrimiento lateral con el centroide del grupo en cover (D-185, D-197)."""
    outer = room.cover - (layers - 1) / 2 * (diameter + room.layer_spacing) - diameter / 2
    return outer >= reinforcement.side_cover - _SLACK


def _arrange(count: int, diameter: float, room: _Room, reinforcement: StmReinforcement, limit: int) -> tuple[int, int] | None:
    """(capas, barras en total) con el menor número de capas, hasta limit, en que caben count barras; None si no caben."""
    for layers in range(1, limit + 1):
        per = math.ceil(count / layers)
        if _across(per, diameter, room, reinforcement) and _deep(layers, diameter, room, reinforcement):
            return layers, layers * per
    return None


def _common(required: Sequence[float], lengths: Sequence[float], options: list[RebarSpec], room: _Room,  # noqa: PLR0913, PLR0917
            reinforcement: StmReinforcement, limit: int) -> tuple[str, list[Choice]] | None:
    """La designación común de menor volumen Σ n·Ab·ℓ (empate: el menor diámetro) con hasta limit capas, o None."""
    commons = []
    for spec in options:
        arranged = [_arrange(_count(r, spec.area_mm2, reinforcement.min_count), spec.diameter_mm, room, reinforcement, limit)
                    for r in required]
        if all(a is not None for a in arranged):
            fitted = [a for a in arranged if a is not None]
            volume = sum(total * spec.area_mm2 * length for (_, total), length in zip(fitted, lengths, strict=True))
            commons.append((volume, spec.diameter_mm, spec.designation, fitted))
    if not commons:
        return None
    _, _, name, fitted = min(commons)
    return name, [(name, total, layers, True) for layers, total in fitted]


def _each(required: float, options: list[RebarSpec], room: _Room, reinforcement: StmReinforcement, limit: int) -> Choice | None:
    """La menor área n·Ab con hasta limit capas (empate: menos barras, luego el menor diámetro), o None."""
    candidates = []
    for spec in options:
        arranged = _arrange(_count(required, spec.area_mm2, reinforcement.min_count), spec.diameter_mm, room, reinforcement, limit)
        if arranged is not None:
            candidates.append((arranged[1] * spec.area_mm2, arranged[1], spec.diameter_mm, spec.designation, arranged[0]))
    if not candidates:
        return None
    _, total, _, name, layers = min(candidates)
    return name, total, layers, True


def _unfit(options: list[RebarSpec], room: _Room, reinforcement: StmReinforcement) -> Choice:
    """La mayor designación, con el mayor número de barras por capa y de capas que entran (al menos uno), y no cabe."""
    largest = options[-1]
    width = room.thickness - 2 * reinforcement.side_cover
    most = max(1, math.floor((width + reinforcement.clear_spacing) / (largest.diameter_mm + reinforcement.clear_spacing) + _SLACK))
    layers = max((k for k in range(1, reinforcement.max_layers + 1) if _deep(k, largest.diameter_mm, room, reinforcement)),
                 default=1)
    return largest.designation, most * layers, layers, False


def choose_bars(required: Sequence[float], lengths: Sequence[float], thickness: float, reinforcement: StmReinforcement,  # noqa: PLR0913
                catalog: Sequence[RebarSpec], *, cover: float, layer_spacing: float) -> tuple[str | None, list[Choice]]:
    """La designación común (o None) y, por tirante, (designación, número total de barras, capas, si caben), con las reglas
    del módulo (D-194) y las capas por etapas (D-197): con una capa como límite, la designación común y si no la menor
    área por tirante cuando todos caben; si no, con dos capas, y así hasta max_layers; al final, lo que no cabe."""
    specs = {spec.designation: spec for spec in catalog}
    options = sorted((specs[name] for name in reinforcement.bars if name in specs), key=lambda spec: spec.diameter_mm)
    if not options:
        return None, []
    room = _Room(thickness, cover, layer_spacing)
    for limit in range(1, reinforcement.max_layers + 1):
        common = _common(required, lengths, options, room, reinforcement, limit)
        if common is not None:
            return common
        each = [_each(r, options, room, reinforcement, limit) for r in required]
        if all(choice is not None for choice in each):
            return None, [choice for choice in each if choice is not None]
    choices = []
    for r in required:
        choice = _each(r, options, room, reinforcement, reinforcement.max_layers)
        choices.append(choice if choice is not None else _unfit(options, room, reinforcement))
    return None, choices


def _declared(spec: RebarSpec | None, count: int, layers: int | None, room: _Room, reinforcement: StmReinforcement) -> tuple[int, bool]:
    """Capas y cabida de una anulación: las declaradas o, sin ellas, el menor número en que caben (D-197)."""
    if spec is None:
        return layers or 1, False
    if layers is not None:
        return layers, (_across(math.ceil(count / layers), spec.diameter_mm, room, reinforcement)
                        and _deep(layers, spec.diameter_mm, room, reinforcement))
    arranged = _arrange(count, spec.diameter_mm, room, reinforcement, reinforcement.max_layers)
    return (arranged[0], True) if arranged is not None else (1, False)


def _distance(point: tuple[float, float], a: tuple[float, ...], b: tuple[float, ...]) -> float:
    dx, dy = b[0] - a[0], b[1] - a[1]
    t = max(0.0, min(1.0, ((point[0] - a[0]) * dx + (point[1] - a[1]) * dy) / (dx * dx + dy * dy)))
    return math.hypot(point[0] - a[0] - t * dx, point[1] - a[1] - t * dy)


def _overrides(region: StmRegion, geometry: Mapping[int, tuple[tuple[float, ...], tuple[float, ...]]],
               chain_of: Mapping[int, int]) -> tuple[dict[int, tuple[str, int, int | None]], list[str]]:
    """Cadena → (designación, número de barras, capas o None) de las anulaciones (D-194; D-196: la del tramo vale para toda su cadena) y
    los avisos de las que no encontraron tirante o caen en una cadena ya anulada."""
    tolerance = region.grid_spacing / 2
    overridden: dict[int, tuple[str, int, int | None]] = {}
    warnings = []
    for override in region.reinforcement.overrides:
        x, y = override.point
        distances = {bar: _distance(override.point, *ends) for bar, ends in geometry.items()}
        bar = min(distances, key=lambda key: (distances[key], key))
        if distances[bar] > tolerance:
            warnings.append(f"La anulación de barras en ({x:g}, {y:g}) no encontró un tirante a menos de {tolerance:g} mm: no se "
                            "aplicó")
        elif chain_of[bar] in overridden:
            warnings.append(f"La anulación de barras en ({x:g}, {y:g}) cae en una cadena ya anulada: no se aplicó")
        else:
            overridden[chain_of[bar]] = (override.designation, override.count, override.layers)
    return overridden, warnings


def select_ties(analysis: RegionAnalysis, basis: Basis) -> TieSelection:
    """Las barras de cada tirante de la región (D-194), por cadena (D-196): los tramos colineales de una cadena llevan las
    mismas barras y las mismas capas (D-197), elegidas con el mayor Ats,req de sus tramos y el largo de la cadena;
    anulaciones por posición y, para las demás cadenas, choose_bars con el catálogo y la separación entre capas del
    perfil."""
    layout, region = analysis.layout, analysis.region
    catalog = basis.bars
    layer_spacing = basis.profile.development.min_layer_spacing()
    if layout is None or not analysis.ties:
        return TieSelection()
    reinforcement, thickness = region.reinforcement, region.thickness
    specs = {spec.designation: spec for spec in catalog}
    members = {member.bar: member for member in layout.members}
    geometry = {tie.bar: (layout.nodes[members[tie.bar].nodes[0]], layout.nodes[members[tie.bar].nodes[1]]) for tie in analysis.ties}
    lengths = {bar: math.dist(a[:2], b[:2]) for bar, (a, b) in geometry.items()}
    chains = tie_chains(layout, [tie.bar for tie in analysis.ties], reinforcement.chain_angle)
    chain_of = {bar: index for index, chain in enumerate(chains) for bar in chain.bars}
    demand = {tie.bar: tie.area for tie in analysis.ties}
    overridden, warnings = _overrides(region, geometry, chain_of)
    automatic = [index for index in range(len(chains)) if index not in overridden]
    common, picked = choose_bars([max(demand[bar] for bar in chains[index].bars) for index in automatic],
                                 [sum(lengths[bar] for bar in chains[index].bars) for index in automatic], thickness, reinforcement,
                                 catalog, cover=region.cover, layer_spacing=layer_spacing)
    chosen: dict[int, tuple[Choice, bool]] = {index: (choice, False) for index, choice in zip(automatic, picked, strict=True)}
    room = _Room(thickness, region.cover, layer_spacing)
    for index, (name, count, declared_layers) in overridden.items():
        layers, fits = _declared(specs.get(name), count, declared_layers, room, reinforcement)
        chosen[index] = ((name, count, layers, fits), True)
    choices, tie_bars, unfit = [], {}, {}
    for tie in analysis.ties:
        index = chain_of[tie.bar]
        (name, count, layers, fits), declared = chosen[index]
        area = count * specs[name].area_mm2 if name in specs else 0.0
        choices.append(TieChoice(tie.bar, members[tie.bar].nodes, tie.area, lengths[tie.bar], name, count, area, fits, declared,
                                 index, layers))
        tie_bars[tie.bar] = TieBars(name, count, region.cover, end=reinforcement.end, cover=reinforcement.side_cover,
                                    clear_spacing=reinforcement.clear_spacing, layers=layers, layer_spacing=layer_spacing)
        if not fits:
            unfit[tie.bar] = (f"No caben {count} barras {name} en {layers} capa(s) con el espesor de {thickness:g} mm y el "
                              f"centroide a {region.cover:g} mm de la cara (máx. {reinforcement.max_layers} capas): {WAY_OUT}")
    return TieSelection(tuple(choices), common, tuple(warnings), tie_bars, unfit, chains)
