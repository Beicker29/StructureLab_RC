"""Barras de una región de bielas y tirantes para el despiece y el dibujo (fase F6c, D-196): las que revisa la
verificación, con los límites del perfil (ganchos estándar y empalme por traslapo con su clase) que usan los muros. El
despiece en sí (cortes, empalmes por longitud comercial, marcas y cartilla) es neutro, en detailing/.

Ejes de la región: los de la entrada (x, y en el plano, mm).

- Tirantes (decisión del usuario): una barra continua por cadena de tramos colineales (TieChain), con las barras elegidas
  para la cadena (D-196). Sigue los nudos de la cadena y, en cada extremo, el eje del último tramo hacia afuera hasta la
  cara (contorno o abertura) menos el recubrimiento lateral: el mismo extremo con el que la verificación mide el anclaje
  (ℓanc, checks._anchorage), así que el despiece y el anclaje coinciden. Ganchos de reinforcement.end en los dos
  extremos; se corta recta aunque la cadena se desvíe (≤ chain_angle).
- Malla a 0° (barras a lo largo de x) y a 90° (a lo largo de y): las líneas a la separación de la capa, centradas entre las
  caras extremas con la primera a recubrimiento + db/2 (uniform_positions de las zapatas); cada línea se recorta con el
  contorno y las aberturas y cada tramo de concreto es una barra de cara a cara menos el recubrimiento, con mesh.planes
  barras (una por plano) y los ganchos de mesh.end. Las capas con otro ángulo no se despiezan: aviso.
- Empalme (D-129, como los muros): la clase con As provisto / As requerido de la cadena en los tirantes; clase B en la
  malla (sin demanda por análisis, como las de retracción del muro). Mitad del acero empalmado en una sección si hay más
  de una barra.
- Las barras horizontales llevan el concreto fresco bajo ellas (su altura sobre la cara inferior de la región) para el
  factor de barra superior del empalme.
"""

import math
from dataclasses import dataclass

from structurelab_rc.design.strut_and_tie.ties import TieSelection
from structurelab_rc.detailing.schedule import BarRun, Hook
from structurelab_rc.domain.basis import Basis
from structurelab_rc.domain.development import BarAnchorage, lap_splice
from structurelab_rc.domain.footing.detailing import bar_hook, class_note
from structurelab_rc.domain.footing.mesh import uniform_positions
from structurelab_rc.domain.strut_and_tie.details import TieChain
from structurelab_rc.domain.strut_and_tie.region import RegionAnalysis
from structurelab_rc.errors import StructuredError
from structurelab_rc.mechanics.polygon import Point, area_centroid, contains, ray_exit, scanline
from structurelab_rc.model.strut_and_tie import StmRegion

TIE_GROUP = "tirante"
MESH_HORIZONTAL = "malla horizontal"
MESH_VERTICAL = "malla vertical"
_ANGLE_SLACK = 1e-6  # grados: una capa a 0° o 90°
_HORIZONTAL = 1e-3  # pendiente bajo la cual una barra es horizontal (concreto fresco bajo ella)
_PROBE = 100.0  # mm: punto de prueba del lado del gancho
_HALF_TURN = 180.0
_SAME_POINT = 1e-9  # mm: un nudo sobre la cara no agrega un tramo nulo al eje
_SHOWN_DEVIATION = 0.05  # grados: desvío de la cadena que se anota en la cartilla


@dataclass(frozen=True)
class StmBar:
    """Una línea de barras de la región: su corrida del despiece (count barras iguales), su eje de extremo a extremo
    (mm, en los ejes de la región) y, por extremo, la dirección unitaria hacia donde se dobla el gancho (None sin gancho)."""

    run: BarRun
    path: tuple[Point, ...]
    hook_sides: tuple[Point | None, Point | None] = (None, None)


@dataclass(frozen=True)
class StmDetailing:
    """Las barras de la región para la cartilla y el dibujo, y los avisos (capas de malla que no se despiezan)."""

    bars: tuple[StmBar, ...] = ()
    warnings: tuple[str, ...] = ()


def stm_concrete(region: StmRegion) -> float:
    """Volumen de concreto de la región: área del contorno menos las aberturas por el espesor, en mm³."""
    area = area_centroid(region.outline)[0] - sum(area_centroid(opening)[0] for opening in region.openings)
    return area * region.thickness


def _polygons(region: StmRegion) -> tuple[tuple[Point, ...], ...]:
    return (tuple(region.outline), *(tuple(opening) for opening in region.openings))


def _inside(region: StmRegion, point: Point) -> bool:
    return contains(point, region.outline) and not any(contains(point, opening) for opening in region.openings)


def _hook_side(region: StmRegion, end: Point, along: Point) -> Point:
    """La normal al eje en el extremo hacia el concreto: la del lado con concreto; con los dos, la que mira al centroide."""
    normal = (-along[1], along[0])
    _, cx, cy = area_centroid(region.outline)
    sides = [side for side in (normal, (-normal[0], -normal[1]))
             if _inside(region, (end[0] + _PROBE * side[0], end[1] + _PROBE * side[1]))]
    if len(sides) == 1:
        return sides[0]
    toward = (cx - end[0]) * normal[0] + (cy - end[1]) * normal[1]
    return normal if toward >= 0 else (-normal[0], -normal[1])


def _unit(a: Point, b: Point) -> Point:
    length = math.hypot(b[0] - a[0], b[1] - a[1]) or 1.0
    return (b[0] - a[0]) / length, (b[1] - a[1]) / length


def _extended(region: StmRegion, point: Point, outward: Point) -> Point:
    """El extremo de la barra: desde el nudo, por outward, hasta la cara menos el recubrimiento lateral."""
    reach = ray_exit(point, outward, _polygons(region))
    reach = 0.0 if math.isinf(reach) else max(reach - region.reinforcement.side_cover, 0.0)
    return point[0] + reach * outward[0], point[1] + reach * outward[1]


def _length(path: tuple[Point, ...]) -> float:
    return sum(math.dist(a, b) for a, b in zip(path[:-1], path[1:], strict=True))


def _concrete_below(region: StmRegion, path: tuple[Point, ...]) -> float:
    """Concreto fresco bajo una barra horizontal (su altura sobre la cara inferior de la región); 0 si no es horizontal."""
    (x0, y0), (x1, y1) = path[0], path[-1]
    if abs(y1 - y0) > _HORIZONTAL * max(abs(x1 - x0), 1.0):
        return 0.0
    return min(y0, y1) - min(y for _, y in region.outline)


@dataclass(frozen=True)
class _Line:
    """Lo que define una línea de barras: grupo, designación, número, eje, ganchos, separación libre y As/As req."""

    group: str
    designation: str
    count: int
    path: tuple[Point, ...]
    end: str
    clear_spacing: float
    ratio: float | None
    note: str = ""


def _bar(basis: Basis, region: StmRegion, line: _Line) -> StmBar:
    """Una línea de barras con sus ganchos y su empalme (lap_splice, como los muros)."""
    spec = next(bar for bar in basis.bars if bar.designation == line.designation)
    db = spec.diameter_mm
    hook: Hook | None = bar_hook(basis, db, line.end)
    path = line.path
    sides: tuple[Point | None, Point | None] = (None, None)
    if hook is not None:
        sides = (_hook_side(region, path[0], _unit(path[0], path[1])), _hook_side(region, path[-1], _unit(path[-2], path[-1])))
    cover = region.reinforcement.side_cover
    anchorage = BarAnchorage(db, "straight", cb=min(cover + db / 2, (line.clear_spacing + db) / 2),
                             concrete_below=_concrete_below(region, path), clear_cover=cover, clear_spacing=line.clear_spacing)
    lap = lap_splice(basis.profile, basis.materials, anchorage, (1.0 if line.ratio is None else line.ratio,
                                                                  0.5 if line.count > 1 else 1.0))
    length = _length(path)
    if isinstance(lap, StructuredError):
        run = BarRun(line.group, line.designation, db, spec.mass_kg_m, line.count, length, (hook, hook), note=lap.message)
    else:
        note = "; ".join(filter(None, (class_note(lap[1], line.ratio), line.note)))
        run = BarRun(line.group, line.designation, db, spec.mass_kg_m, line.count, length, (hook, hook), lap[0], note=note)
    return StmBar(run, path, sides)


@dataclass(frozen=True)
class _Pick:
    """Las barras de una cadena: designación, número total, As/As req, capas y su paso (db + separación libre, mm)."""

    designation: str
    count: int
    ratio: float
    layers: int = 1
    pitch: float = 0.0
    end: str = "hook90"  # D-203: el extremo de la cadena o del tirante envolvente


def _layer_counts(count: int, layers: int) -> list[int]:
    """El número de barras de cada capa: iguales; si no se dividen exacto (una anulación), las primeras llevan una más."""
    base, extra = divmod(count, layers)
    return [base + (1 if i < extra else 0) for i in range(layers)]


@dataclass(frozen=True)
class _Axis:
    """El eje de una barra de tirante: su nombre, sus puntos, las barras del modelo que arma y la nota."""

    name: str
    points: tuple[Point, ...]
    bars: str
    note: str = ""


def _chain_axes(nodes: tuple[tuple[float, ...], ...], chains: tuple[TieChain, ...], picks: dict[int, _Pick]) -> list[tuple[_Axis, _Pick]]:
    """Los ejes de las cadenas de un solo modelo (D-196)."""
    out = []
    for index, chain in enumerate(chains):
        if index not in picks:
            continue
        note = f"cadena con desvío de {chain.deviation:.1f}°: se corta recta" if chain.deviation >= _SHOWN_DEVIATION else ""
        points = tuple((nodes[node][0], nodes[node][1]) for node in chain.nodes)
        out.append((_Axis(f"{TIE_GROUP} C{index + 1}", points, "barras " + ", ".join(str(bar) for bar in chain.bars), note), picks[index]))
    return out


def _tie_lines(region: StmRegion, axes: list[tuple[_Axis, _Pick]]) -> list[_Line]:
    """Una línea por eje y por capa (D-196, D-197): las capas son paralelas al eje del tirante, simétricas alrededor de él
    (el centroide en `cover`, D-185), a un paso db + s_v."""
    out = []
    for item, pick in axes:
        axis = list(item.points)
        along = _unit(axis[0], axis[-1])
        normal = (-along[1], along[0])
        bars, note = item.bars, item.note
        for layer, count in enumerate(_layer_counts(pick.count, pick.layers)):
            shift = (layer - (pick.layers - 1) / 2) * pick.pitch
            points = [(x + shift * normal[0], y + shift * normal[1]) for x, y in axis]
            start = _extended(region, points[0], _unit(points[1], points[0]))
            end = _extended(region, points[-1], _unit(points[-2], points[-1]))
            raw = (start, *points, end)
            path = tuple(point for i, point in enumerate(raw) if i == 0 or math.dist(point, raw[i - 1]) > _SAME_POINT)
            name = item.name + (f" capa {layer + 1}" if pick.layers > 1 else "")
            out.append(_Line(f"{name} ({bars})", pick.designation, count, path, pick.end,
                             region.reinforcement.clear_spacing, pick.ratio, note))
    return out


def _mesh_lines(region: StmRegion, basis: Basis) -> tuple[list[_Line], list[str]]:
    """Las líneas de la malla a 0° y 90° y los avisos de las capas con otro ángulo."""
    mesh = region.mesh
    if mesh is None:
        return [], []
    cover = region.reinforcement.side_cover
    xs, ys = [x for x, _ in region.outline], [y for _, y in region.outline]
    lines, warnings = [], []
    for layer in mesh.layers:
        angle = layer.angle % _HALF_TURN
        vertical = abs(angle - 90.0) < _ANGLE_SLACK
        if not vertical and min(angle, _HALF_TURN - angle) > _ANGLE_SLACK:
            warnings.append(f"La capa de malla {layer.designation} a {layer.angle:g}° no se despieza: solo 0° y 90° (D-196)")
            continue
        db = next(bar.diameter_mm for bar in basis.bars if bar.designation == layer.designation)
        low, high = (min(xs), max(xs)) if vertical else (min(ys), max(ys))
        for level in uniform_positions(low + cover + db / 2, high - cover - db / 2, layer.spacing):
            for start, end in scanline(_polygons(region), level, vertical):
                if end - start - 2 * cover <= 0:
                    continue
                a, b = start + cover, end - cover
                path: tuple[Point, ...] = ((level, a), (level, b)) if vertical else ((a, level), (b, level))
                lines.append(_Line(MESH_VERTICAL if vertical else MESH_HORIZONTAL, layer.designation, mesh.planes, path, mesh.end,
                                   layer.spacing - db, None))
    return lines, warnings


def region_bars(basis: Basis, analysis: RegionAnalysis, selection: TieSelection) -> StmDetailing:
    """Las barras de la región (D-196): una línea por cadena de tirantes, con las barras elegidas para la cadena y As
    provisto/As requerido con el mayor Ats,req de sus tramos, y la malla a 0° y 90°. Sin modelo, solo la malla."""
    region = analysis.region
    spacing = basis.profile.development.min_layer_spacing()
    diameters = {spec.designation: spec.diameter_mm for spec in basis.bars}
    picks: dict[int, _Pick] = {}
    for choice in selection.choices:
        required = max(other.required for other in selection.choices if other.chain == choice.chain)
        picks[choice.chain] = _Pick(choice.designation, choice.count, choice.area / required if required > 0 else math.inf,
                                    choice.layers, diameters.get(choice.designation, 0.0) + spacing, choice.end)
    if selection.envelope:  # D-202: una barra por tirante envolvente
        axes = []
        for index, item in enumerate(selection.envelope):
            pick = _Pick(item.designation, item.count, item.area / item.tie.required if item.tie.required > 0 else math.inf,
                         item.layers, diameters.get(item.designation, 0.0) + spacing, item.end)
            scenarios = ", ".join(sorted({f"E{run.scenario + 1}" for run in item.tie.runs_data}))
            points = ((item.tie.start[0], item.tie.start[1]), (item.tie.end[0], item.tie.end[1]))
            axes.append((_Axis(f"{TIE_GROUP} T{index + 1}", points, f"escenarios {scenarios}"), pick))
        lines = _tie_lines(region, axes)
    else:
        lines = [] if analysis.layout is None else _tie_lines(region, _chain_axes(analysis.layout.nodes, selection.chains, picks))
    mesh, warnings = _mesh_lines(region, basis)
    bars = [_bar(basis, region, line) for line in [*lines, *mesh]]
    return StmDetailing(tuple(bar for bar in bars if bar.run.count > 0 and bar.run.length > 0), tuple(warnings))
