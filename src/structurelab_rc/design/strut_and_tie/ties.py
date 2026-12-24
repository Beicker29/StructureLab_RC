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
- Escenarios (D-202): con un modelo por escenario, las cadenas de todos se funden en los tirantes envolventes (el mismo
  tirante en la misma posición se pone una vez, con el mayor Ats,req) y cada uno se elige como una cadena.
- Anclaje (D-203, decisión del usuario): por cadena o tirante envolvente, recto → gancho de 90° → gancho de 180° →
  diámetro menor con más barras, el primero que ancla con el largo que mide la verificación (design/strut_and_tie/
  anchorage.py); con `end` declarado, fijo.
- Por cadena (D-196, decisión del usuario): los tramos colineales (desvío ≤ reinforcement.chain_angle) son una barra
  continua y se eligen juntos, con el mayor Ats,req de sus tramos y el largo de la cadena; una anulación vale para toda
  la cadena de su tramo.
"""

import math
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from functools import partial

from structurelab_rc.design.strut_and_tie.anchorage import ENDS, Option, anchor
from structurelab_rc.domain.basis import Basis
from structurelab_rc.domain.footing.detailing import leg_length
from structurelab_rc.domain.strut_and_tie.chains import tie_chains
from structurelab_rc.domain.strut_and_tie.checks import TIE_ANCHOR, tie_development
from structurelab_rc.domain.strut_and_tie.details import TieBars, TieChain
from structurelab_rc.domain.strut_and_tie.ends import leg_room
from structurelab_rc.domain.strut_and_tie.region import RegionAnalysis, ScenarioTies, region_checks
from structurelab_rc.domain.strut_and_tie.scenarios import EnvelopeTie, Run, envelope, scenario_runs
from structurelab_rc.domain.strut_and_tie.strengths import TieDemand
from structurelab_rc.errors import StructuredError
from structurelab_rc.mechanics.bar_placing import slots
from structurelab_rc.mechanics.stm.layout import LayoutResult
from structurelab_rc.model.catalog import RebarSpec
from structurelab_rc.model.reinforcement import BarEnd
from structurelab_rc.model.strut_and_tie import StmRegion, StmReinforcement

_SLACK = 1e-9  # mm: holgura de la cabida en una capa
_PARTIAL = 1e-12  # fracción de barra que no obliga a una barra más
WAY_OUT = "aumentar el espesor, usar un diámetro mayor, aumentar el cover o max_layers"

Choice = tuple[str, int, int, bool]  # designación, número total de barras, capas y si caben
Fits = Callable[[int, int, float], bool]  # tirante (su índice), barras por capa y diámetro: si caben entre las que los cruzan (D-221)
Picked = tuple[Choice, bool, BarEnd]  # la elección, si es una anulación y el extremo (D-203)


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
    end: BarEnd = "hook90"  # D-203: el extremo elegido (o el declarado)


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
    envelope: tuple["EnvelopeChoice", ...] = ()  # D-202: los tirantes envolventes de los escenarios
    scenarios: tuple["TieSelection", ...] = ()  # D-202: el refuerzo de cada escenario (el de su tirante envolvente)


@dataclass(frozen=True)
class EnvelopeChoice:
    """Un tirante envolvente (D-202) con sus barras: designación, número total, capas, área colocada (mm²), si caben y si
    es una anulación del usuario."""

    tie: EnvelopeTie
    designation: str
    count: int
    layers: int
    area: float
    fits: bool
    override: bool
    end: BarEnd = "hook90"  # D-203


def _count(required: float, area: float, minimum: int) -> int:
    return max(minimum, math.ceil(required / area - _PARTIAL))


@dataclass(frozen=True)
class _Room:
    """Lo que limita la cabida: espesor, centroide (cover) y separación libre entre capas (mm)."""

    thickness: float
    cover: float
    layer_spacing: float
    fits: Fits | None = None  # D-221


def _across(count: int, diameter: float, room: _Room, reinforcement: StmReinforcement) -> bool:
    width = room.thickness - 2 * reinforcement.side_cover
    return count * diameter + (count - 1) * reinforcement.clear_spacing <= width + _SLACK


def _deep(layers: int, diameter: float, room: _Room, reinforcement: StmReinforcement) -> bool:
    """La capa exterior respeta el recubrimiento lateral con el centroide del grupo en cover (D-185, D-197)."""
    outer = room.cover - (layers - 1) / 2 * (diameter + room.layer_spacing) - diameter / 2
    return outer >= reinforcement.side_cover - _SLACK


def _arrange(count: int, diameter: float, room: _Room, reinforcement: StmReinforcement, limit: int,  # noqa: PLR0913, PLR0917
             index: int = 0) -> tuple[int, int] | None:
    """(capas, barras en total) con el menor número de capas, hasta limit, en que caben count barras del tirante index; None si no
    caben."""
    for layers in range(1, limit + 1):
        per = math.ceil(count / layers)
        if (_across(per, diameter, room, reinforcement) and _deep(layers, diameter, room, reinforcement)
                and (room.fits is None or room.fits(index, per, diameter))):
            return layers, layers * per
    return None


def _common(required: Sequence[float], lengths: Sequence[float], options: list[RebarSpec], room: _Room,  # noqa: PLR0913, PLR0917
            reinforcement: StmReinforcement, limit: int) -> tuple[str, list[Choice]] | None:
    """La designación común de menor volumen Σ n·Ab·ℓ (empate: el menor diámetro) con hasta limit capas, o None."""
    commons = []
    for spec in options:
        arranged = [_arrange(_count(r, spec.area_mm2, reinforcement.min_count), spec.diameter_mm, room, reinforcement, limit, index)
                    for index, r in enumerate(required)]
        if all(a is not None for a in arranged):
            fitted = [a for a in arranged if a is not None]
            volume = sum(total * spec.area_mm2 * length for (_, total), length in zip(fitted, lengths, strict=True))
            commons.append((volume, spec.diameter_mm, spec.designation, fitted))
    if not commons:
        return None
    _, _, name, fitted = min(commons)
    return name, [(name, total, layers, True) for layers, total in fitted]


def _each(required: float, options: list[RebarSpec], room: _Room, reinforcement: StmReinforcement, limit: int,  # noqa: PLR0913, PLR0917
          index: int = 0) -> Choice | None:
    """La menor área n·Ab con hasta limit capas (empate: menos barras, luego el menor diámetro), o None."""
    candidates = []
    for spec in options:
        arranged = _arrange(_count(required, spec.area_mm2, reinforcement.min_count), spec.diameter_mm, room, reinforcement, limit, index)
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
                catalog: Sequence[RebarSpec], *, cover: float, layer_spacing: float,
                fits: Fits | None = None) -> tuple[str | None, list[Choice]]:
    """La designación común (o None) y, por tirante, (designación, número total de barras, capas, si caben), con las reglas
    del módulo (D-194) y las capas por etapas (D-197): con una capa como límite, la designación común y si no la menor
    área por tirante cuando todos caben; si no, con dos capas, y así hasta max_layers; al final, lo que no cabe. fits, lo que cabe
    entre las barras que cruzan cada tirante (D-221)."""
    specs = {spec.designation: spec for spec in catalog}
    options = sorted((specs[name] for name in reinforcement.bars if name in specs), key=lambda spec: spec.diameter_mm)
    if not options:
        return None, []
    room = _Room(thickness, cover, layer_spacing, fits)
    for limit in range(1, reinforcement.max_layers + 1):
        common = _common(required, lengths, options, room, reinforcement, limit)
        if common is not None:
            return common
        each = [_each(r, options, room, reinforcement, limit, index) for index, r in enumerate(required)]
        if all(choice is not None for choice in each):
            return None, [choice for choice in each if choice is not None]
    choices = []
    for index, r in enumerate(required):
        choice = _each(r, options, room, reinforcement, reinforcement.max_layers, index)
        choices.append(choice if choice is not None else _unfit(options, room, reinforcement))
    return None, choices


def _width(region: StmRegion, basis: Basis) -> tuple[float, Fits | None]:
    """El espesor en que caben los tirantes y, si la malla tiene planos interiores, lo que cabe entre ellos (D-221): los tirantes van por
    dentro de los planos de las caras, que ocupan una barra de cada capa desde el recubrimiento lateral."""
    mesh = region.mesh
    if mesh is None:
        return region.thickness, None
    diameters = {spec.designation: spec.diameter_mm for spec in basis.bars}
    plane = sum(diameters.get(layer.designation, 0.0) for layer in mesh.layers)
    cover, clear = region.reinforcement.side_cover, region.reinforcement.clear_spacing
    if mesh.planes == 1:
        free, inner = region.thickness, [(0.0, plane)]
    else:
        free, outer = region.thickness - 2 * plane, region.thickness / 2 - cover - plane / 2
        inner = [(-outer + 2 * outer * index / (mesh.planes - 1), plane) for index in range(1, mesh.planes - 1)]
    if not inner:
        return free, None
    return free, lambda _, count, diameter: count <= slots(free - 2 * cover, diameter, clear, inner)


def _declared(spec: RebarSpec | None, count: int, layers: int | None, room: _Room, reinforcement: StmReinforcement) -> tuple[int, bool]:
    """Capas y cabida de una anulación: las declaradas o, sin ellas, el menor número en que caben (D-197)."""
    if spec is None:
        return layers or 1, False
    if layers is not None:
        per = math.ceil(count / layers)
        return layers, (_across(per, spec.diameter_mm, room, reinforcement)
                        and (room.fits is None or room.fits(0, per, spec.diameter_mm))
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


def _chosen(region: StmRegion, basis: Basis, required: Sequence[float], lengths: Sequence[float],
            overridden: Mapping[int, tuple[str, int, int | None]]) -> tuple[str | None, dict[int, Picked]]:
    """Las barras de cada grupo (cadena o tirante envolvente): las anuladas por el usuario y, para los demás, choose_bars
    con el catálogo y la separación entre capas del perfil (D-194, D-197); la designación común."""
    reinforcement, catalog = region.reinforcement, basis.bars
    thickness, inside = _width(region, basis)
    layer_spacing = basis.profile.development.min_layer_spacing()
    specs = {spec.designation: spec for spec in catalog}
    automatic = [index for index in range(len(required)) if index not in overridden]
    common, picked = choose_bars([required[index] for index in automatic], [lengths[index] for index in automatic], thickness,
                                 reinforcement, catalog, cover=region.cover, layer_spacing=layer_spacing, fits=inside)
    end = reinforcement.end or ENDS[0]  # el provisional, para medir el largo disponible (no depende del extremo)
    chosen: dict[int, Picked] = {index: (choice, False, end) for index, choice in zip(automatic, picked, strict=True)}
    room = _Room(thickness, region.cover, layer_spacing, inside)
    for index, (name, count, declared_layers) in overridden.items():
        layers, fits = _declared(specs.get(name), count, declared_layers, room, reinforcement)
        chosen[index] = ((name, count, layers, fits), True, end)
    return common, chosen


@dataclass(frozen=True)
class _Assigned:
    choices: list[TieChoice]
    tie_bars: dict[int, TieBars]
    unfit: dict[int, str]


def _assign(region: StmRegion, basis: Basis, layout: LayoutResult, ties: Sequence[TieDemand],  # noqa: PLR0913, PLR0917
            group_of: Mapping[int, int], chain_of: Mapping[int, int], chosen: Mapping[int, Picked]) -> _Assigned:
    """El refuerzo de cada tirante del layout: el de su grupo (group_of, barra → grupo), con su cadena (chain_of)."""
    reinforcement = region.reinforcement
    specs = {spec.designation: spec for spec in basis.bars}
    layer_spacing = basis.profile.development.min_layer_spacing()
    members = {member.bar: member for member in layout.members}
    out = _Assigned([], {}, {})
    for tie in ties:
        (name, count, layers, fits), declared, end = chosen[group_of[tie.bar]]
        nodes = members[tie.bar].nodes
        area = count * specs[name].area_mm2 if name in specs else 0.0
        length = math.dist(layout.nodes[nodes[0]][:2], layout.nodes[nodes[1]][:2])
        out.choices.append(TieChoice(tie.bar, nodes, tie.area, length, name, count, area, fits, declared, chain_of[tie.bar], layers, end))
        out.tie_bars[tie.bar] = TieBars(name, count, region.cover, end=end, cover=reinforcement.side_cover,
                                        clear_spacing=reinforcement.clear_spacing, layers=layers, layer_spacing=layer_spacing)
        if not fits:
            out.unfit[tie.bar] = (f"No caben {count} barras {name} en {layers} capa(s) con el espesor de {region.thickness:g} mm"
                                  f"{', los planos de la malla' if region.mesh is not None else ''} y el "
                                  f"centroide a {region.cover:g} mm de la cara (máx. {reinforcement.max_layers} capas): {WAY_OUT}")
    return out


def select_ties(analysis: RegionAnalysis, basis: Basis) -> TieSelection:
    """Las barras de cada tirante de la región (D-194), por cadena (D-196): los tramos colineales de una cadena llevan las
    mismas barras y las mismas capas (D-197), elegidas con el mayor Ats,req de sus tramos y el largo de la cadena;
    anulaciones por posición y, para las demás cadenas, choose_bars con el catálogo y la separación entre capas del
    perfil. Con escenarios (D-202), las del refuerzo envolvente (select_envelope)."""
    if analysis.scenarios:
        return select_envelope(analysis, basis)
    layout, region = analysis.layout, analysis.region
    if layout is None or not analysis.ties:
        return TieSelection()
    members = {member.bar: member for member in layout.members}
    geometry = {tie.bar: (layout.nodes[members[tie.bar].nodes[0]], layout.nodes[members[tie.bar].nodes[1]]) for tie in analysis.ties}
    lengths = {bar: math.dist(a[:2], b[:2]) for bar, (a, b) in geometry.items()}
    chains = tie_chains(layout, [tie.bar for tie in analysis.ties], region.reinforcement.chain_angle)
    chain_of = {bar: index for index, chain in enumerate(chains) for bar in chain.bars}
    demand = {tie.bar: tie.area for tie in analysis.ties}
    overridden, warnings = _overrides(region, geometry, chain_of)
    required = [max(demand[bar] for bar in chain.bars) for chain in chains]
    chain_lengths = [sum(lengths[bar] for bar in chain.bars) for chain in chains]
    common, chosen = _chosen(region, basis, required, chain_lengths, overridden)
    probe = _assign(region, basis, layout, analysis.ties, chain_of, chain_of, chosen)
    reach = _available(basis, analysis, [(probe.tie_bars, {}, chains)])
    groups = {index: min((reach[("", bar)] for bar in chain.bars if ("", bar) in reach), default=math.inf)
              for index, chain in enumerate(chains)}
    points = [[(layout.nodes[node][0], layout.nodes[node][1]) for node in chain.nodes] for chain in chains]
    chosen = _anchored(region, basis, chosen, (required, chain_lengths, [leg_room(region, axis) for axis in points]), groups)
    assigned = _assign(region, basis, layout, analysis.ties, chain_of, chain_of, chosen)
    return TieSelection(tuple(assigned.choices), common, tuple(warnings), assigned.tie_bars, assigned.unfit, chains)


def select_envelope(analysis: RegionAnalysis, basis: Basis) -> TieSelection:
    """El refuerzo envolvente de los escenarios (D-202, decisión del usuario): las cadenas de cada escenario se funden en
    los tirantes envolventes (domain/strut_and_tie/scenarios.py: el mismo tirante en la misma posición se pone una vez, con
    el mayor Ats,req, nunca la suma), se eligen las barras de cada uno con las reglas de D-194/D-197 y cada tirante de cada
    escenario recibe las de su tirante envolvente."""
    region = analysis.region
    reinforcement = region.reinforcement
    runs: list[Run] = []
    chains_of: list[tuple[TieChain, ...]] = []
    for index, part in enumerate(analysis.scenarios):
        if part.layout is None or not part.ties:
            chains_of.append(())
            continue
        demand = {tie.bar: tie.area for tie in part.ties}
        chains = tie_chains(part.layout, list(demand), reinforcement.chain_angle)
        chains_of.append(chains)
        runs += scenario_runs(part.layout, chains, demand, index, 2 * region.cover)
    ties = envelope(runs, reinforcement.chain_angle)
    overridden, warnings = _overrides(region, {index: (tie.start, tie.end) for index, tie in enumerate(ties)},
                                      {index: index for index in range(len(ties))})
    required, tie_lengths = [tie.required for tie in ties], [tie.length for tie in ties]
    common, chosen = _chosen(region, basis, required, tie_lengths, overridden)
    owner = {(run.scenario, run.index): index for index, tie in enumerate(ties) for run in tie.runs_data}
    probes = [_scenario_assign(region, basis, part, chains_of[index], owner, index, chosen)
              for index, part in enumerate(analysis.scenarios)]
    reach = _available(basis, analysis, [(own.tie_bars, own.unfit, own.chains) for own in probes])
    groups: dict[int, float] = {}
    for index, probe in enumerate(probes):
        for chain_index, chain in enumerate(probe.chains):
            values = [reach[(f"E{index + 1}", bar)] for bar in chain.bars if (f"E{index + 1}", bar) in reach]
            key = owner[(index, chain_index)]
            groups[key] = min([groups.get(key, math.inf), *values])
    rooms = [leg_room(region, [(tie.start[0], tie.start[1]), (tie.end[0], tie.end[1])]) for tie in ties]
    chosen = _anchored(region, basis, chosen, (required, tie_lengths, rooms), groups)
    specs = {spec.designation: spec for spec in basis.bars}
    items = []
    for index, tie in enumerate(ties):
        (name, count, layers, fits), declared, end = chosen[index]
        area = count * specs[name].area_mm2 if name in specs else 0.0
        items.append(EnvelopeChoice(tie, name, count, layers, area, fits, declared, end))
    own = []
    for index, part in enumerate(analysis.scenarios):
        own.append(_scenario_assign(region, basis, part, chains_of[index], owner, index, chosen, common))
    return TieSelection(common=common, warnings=tuple(warnings), envelope=tuple(items), scenarios=tuple(own))


def _scenario_assign(region: StmRegion, basis: Basis, part: RegionAnalysis, chains: tuple[TieChain, ...],  # noqa: PLR0913, PLR0917
                     owner: Mapping[tuple[int, int], int], index: int, chosen: Mapping[int, Picked],
                     common: str | None = None) -> TieSelection:
    """El refuerzo de los tirantes de un escenario: el de su tirante envolvente."""
    if part.layout is None or not part.ties:
        return TieSelection()
    chain_of = {bar: c for c, chain in enumerate(chains) for bar in chain.bars}
    group_of = {bar: owner[(index, c)] for bar, c in chain_of.items()}
    assigned = _assign(region, basis, part.layout, part.ties, group_of, chain_of, chosen)
    return TieSelection(tuple(assigned.choices), common, (), assigned.tie_bars, assigned.unfit, chains)


def _available(basis: Basis, analysis: RegionAnalysis, scenarios: Sequence[ScenarioTies]) -> dict[tuple[str, int], float]:
    """El largo disponible para anclar en cada extremo de tirante, el mismo que mide la verificación (D-203): se corren las
    verificaciones con el refuerzo provisional y se lee la capacidad de cada «Tirante: anclaje» (no depende del extremo).
    Clave: (escenario, barra) → el menor de sus extremos; el escenario es "" con un solo modelo."""
    if analysis.scenarios:
        checks = region_checks(basis, analysis, {}, {}, (), (), scenarios=scenarios)
    else:
        ties, unfit, chains = scenarios[0]
        checks = region_checks(basis, analysis, ties, unfit, (), chains)
    out: dict[tuple[str, int], float] = {}
    for check in checks:
        if check.name != TIE_ANCHOR or check.capacity is None:
            continue
        parts = check.member.split("/")[1:]
        label = parts[0] if len(parts) > 1 else ""
        bar = int(parts[-1].split()[1])
        out[(label, bar)] = min(out.get((label, bar), math.inf), check.capacity)
    return out


def _anchored(region: StmRegion, basis: Basis, chosen: Mapping[int, Picked], given: tuple[Sequence[float], ...],
              available: Mapping[int, float]) -> dict[int, Picked]:
    """El extremo y, si hace falta, el diámetro de cada grupo (cadena o tirante envolvente) con la regla de
    design/strut_and_tie/anchorage.py: las opciones son la elegida y las designaciones permitidas de menor diámetro (con su
    número y sus capas por choose_bars); con una anulación, solo la anulada; con `end` declarado, solo ese extremo. Un gancho
    cuya pata no cabe en la región no sirve (D-221). given = (Ats,req, largo y alto para la pata de cada grupo)."""
    reinforcement = region.reinforcement
    specs = {spec.designation: spec for spec in basis.bars}
    layer_spacing = basis.profile.development.min_layer_spacing()
    required, lengths, rooms = given
    width, fits = _width(region, basis)

    def need(name: str, end: BarEnd, room: float) -> float | None:
        spec = specs.get(name)
        if spec is None or leg_length(basis, name, end) > room:
            return None
        bars = TieBars(name, 1, region.cover, end=end, cover=reinforcement.side_cover, clear_spacing=reinforcement.clear_spacing)
        length = tie_development(basis, bars, spec)
        return None if isinstance(length, StructuredError) else length.length

    out: dict[int, Picked] = {}
    for index, (choice, declared, _) in chosen.items():
        options: list[Option] = [choice]
        if not declared and choice[0] in specs:
            smaller = sorted((specs[name] for name in reinforcement.bars
                              if name in specs and specs[name].diameter_mm < specs[choice[0]].diameter_mm),
                             key=lambda spec: -spec.diameter_mm)
            for spec in smaller:
                _, picked = choose_bars([required[index]], [lengths[index]], width, reinforcement, [spec],
                                        cover=region.cover, layer_spacing=layer_spacing, fits=fits)
                options += picked
        found = anchor(options, partial(need, room=rooms[index]), available.get(index, math.inf), reinforcement.end)
        out[index] = ((found.designation, found.count, found.layers, found.fits), declared, found.end)
    return out
