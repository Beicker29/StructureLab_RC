"""Selección de las barras de los tirantes de una región de bielas y tirantes (fase F6a, D-194; decisiones del usuario en
la consulta y el plan de F6a).

- Con una designación d, cada tirante lleva n = máx(n_mín, ⌈Ats,req/Ab⌉) barras (Ats,req de F5a, tie_requirements), que
  deben caber en una capa a lo ancho del espesor: n·db + (n − 1)·s_libre ≤ t − 2·recubrimiento lateral.
- Se prefiere un mismo diámetro en los tirantes del elemento: entre las designaciones que caben en todos, la de menor
  volumen de acero Σ n·Ab·ℓ (empate: el menor diámetro). Si ninguna es común, cada tirante toma su menor área n·Ab entre
  las que caben (empate: menos barras, luego el menor diámetro).
- Un tirante sin ninguna designación que quepa se reporta con la mayor designación permitida y el mayor número de barras
  que entra en una capa (al menos una), y su «Tirante: area» da FAIL con la salida en la nota (ajuste del usuario).
  Pendiente: tirantes en varias capas (SPEC).
- Anulación: las barras declaradas por el usuario para el tirante cuyo eje pasa a menos de media separación de malla del
  punto; si no hay ninguno, aviso. Las anuladas no entran en la designación común.
- El centroide del refuerzo queda a `cover` de la cara (D-185), así que wt = 2·cover (R23.8.1 / C-RA.4.2).
- Las barras mixed (tracción en alguna combinación) se tratan como tirantes con su mayor tracción.
"""

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field

from structurelab_rc.domain.strut_and_tie.details import TieBars
from structurelab_rc.domain.strut_and_tie.region import RegionAnalysis
from structurelab_rc.model.catalog import RebarSpec
from structurelab_rc.model.strut_and_tie import StmReinforcement

_SLACK = 1e-9  # mm: holgura de la cabida en una capa
_PARTIAL = 1e-12  # fracción de barra que no obliga a una barra más
WAY_OUT = "aumentar el espesor, usar un diámetro mayor o declarar el cover para dos capas"

Choice = tuple[str, int, bool]  # designación, número de barras y si caben en una capa


@dataclass(frozen=True)
class TieChoice:
    """El refuerzo de un tirante: la barra del layout, sus nudos, Ats,req (mm²), su largo (mm), la designación, el número de
    barras, el área colocada (mm²), si caben en una capa y si es una anulación del usuario."""

    bar: int
    nodes: tuple[int, int]
    required: float
    length: float
    designation: str
    count: int
    area: float
    fits: bool
    override: bool


@dataclass(frozen=True)
class TieSelection:
    """Las elecciones, la designación común (None si no la hay), los avisos, el refuerzo para la verificación (barra →
    TieBars) y los tirantes que no caben en una capa (barra → nota con la salida)."""

    choices: tuple[TieChoice, ...] = ()
    common: str | None = None
    warnings: tuple[str, ...] = ()
    tie_bars: Mapping[int, TieBars] = field(default_factory=dict)
    unfit: Mapping[int, str] = field(default_factory=dict)


def _count(required: float, area: float, minimum: int) -> int:
    return max(minimum, math.ceil(required / area - _PARTIAL))


def _fits(count: int, diameter: float, thickness: float, reinforcement: StmReinforcement) -> bool:
    width = thickness - 2 * reinforcement.side_cover
    return count * diameter + (count - 1) * reinforcement.clear_spacing <= width + _SLACK


def choose_bars(required: Sequence[float], lengths: Sequence[float], thickness: float, reinforcement: StmReinforcement,
                catalog: Sequence[RebarSpec]) -> tuple[str | None, list[Choice]]:
    """La designación común (o None) y, por tirante, (designación, número de barras, si caben en una capa), con las reglas
    del módulo (D-194)."""
    specs = {spec.designation: spec for spec in catalog}
    options = sorted((specs[name] for name in reinforcement.bars if name in specs), key=lambda spec: spec.diameter_mm)
    if not options:
        return None, []
    minimum = reinforcement.min_count
    commons = []
    for spec in options:
        counts = [_count(r, spec.area_mm2, minimum) for r in required]
        if all(_fits(n, spec.diameter_mm, thickness, reinforcement) for n in counts):
            volume = sum(n * spec.area_mm2 * length for n, length in zip(counts, lengths, strict=True))
            commons.append((volume, spec.diameter_mm, spec.designation, counts))
    if commons:
        _, _, name, counts = min(commons)
        return name, [(name, n, True) for n in counts]
    choices: list[Choice] = []
    for r in required:
        candidates = [(n * spec.area_mm2, n, spec.diameter_mm, spec.designation) for spec in options
                      if _fits(n := _count(r, spec.area_mm2, minimum), spec.diameter_mm, thickness, reinforcement)]
        if candidates:
            _, n, _, name = min(candidates)
            choices.append((name, n, True))
            continue
        largest = options[-1]
        width = thickness - 2 * reinforcement.side_cover
        most = max(1, math.floor((width + reinforcement.clear_spacing) / (largest.diameter_mm + reinforcement.clear_spacing) + _SLACK))
        choices.append((largest.designation, most, False))
    return None, choices


def _distance(point: tuple[float, float], a: tuple[float, ...], b: tuple[float, ...]) -> float:
    dx, dy = b[0] - a[0], b[1] - a[1]
    t = max(0.0, min(1.0, ((point[0] - a[0]) * dx + (point[1] - a[1]) * dy) / (dx * dx + dy * dy)))
    return math.hypot(point[0] - a[0] - t * dx, point[1] - a[1] - t * dy)


def select_ties(analysis: RegionAnalysis, catalog: Sequence[RebarSpec]) -> TieSelection:
    """Las barras de cada tirante de la región (D-194): anulaciones por posición y, para los demás, choose_bars."""
    layout, region = analysis.layout, analysis.region
    if layout is None or not analysis.ties:
        return TieSelection()
    reinforcement, thickness = region.reinforcement, region.thickness
    specs = {spec.designation: spec for spec in catalog}
    members = {member.bar: member for member in layout.members}
    geometry = {tie.bar: (layout.nodes[members[tie.bar].nodes[0]], layout.nodes[members[tie.bar].nodes[1]]) for tie in analysis.ties}
    tolerance = region.grid_spacing / 2
    overridden: dict[int, tuple[str, int]] = {}
    warnings = []
    for override in reinforcement.overrides:
        distances = {bar: _distance(override.point, *ends) for bar, ends in geometry.items()}
        bar = min(distances, key=lambda key: (distances[key], key))
        if distances[bar] <= tolerance:
            overridden[bar] = (override.designation, override.count)
        else:
            x, y = override.point
            warnings.append(f"La anulación de barras en ({x:g}, {y:g}) no encontró un tirante a menos de {tolerance:g} mm: no se "
                            "aplicó")
    automatic = [tie for tie in analysis.ties if tie.bar not in overridden]
    lengths = {bar: math.dist(a[:2], b[:2]) for bar, (a, b) in geometry.items()}
    common, picked = choose_bars([tie.area for tie in automatic], [lengths[tie.bar] for tie in automatic], thickness, reinforcement,
                                 catalog)
    chosen: dict[int, tuple[Choice, bool]] = {tie.bar: (choice, False) for tie, choice in zip(automatic, picked, strict=True)}
    for bar, (name, count) in overridden.items():
        spec = specs.get(name)
        fits = spec is not None and _fits(count, spec.diameter_mm, thickness, reinforcement)
        chosen[bar] = ((name, count, fits), True)
    choices, tie_bars, unfit = [], {}, {}
    for tie in analysis.ties:
        if tie.bar not in chosen:
            continue
        (name, count, fits), declared = chosen[tie.bar]
        area = count * specs[name].area_mm2 if name in specs else 0.0
        choices.append(TieChoice(tie.bar, members[tie.bar].nodes, tie.area, lengths[tie.bar], name, count, area, fits, declared))
        tie_bars[tie.bar] = TieBars(name, count, region.cover, end=reinforcement.end, cover=reinforcement.side_cover,
                                    clear_spacing=reinforcement.clear_spacing)
        if not fits:
            unfit[tie.bar] = (f"No caben {count} barras {name} en una capa a lo ancho del espesor ({thickness:g} mm): {WAY_OUT}")
    return TieSelection(tuple(choices), common, tuple(warnings), tie_bars, unfit)
