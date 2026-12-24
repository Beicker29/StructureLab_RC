"""Flujo de diseño de una región de bielas y tirantes del proyecto (fase F6a, D-194): de la entrada (model/strut_and_tie.py)
al layout y sus verificaciones.

1. Puntos de carga y apoyo proyectados al dominio efectivo (D-185): `cover` perpendicular a la cara declarada; se guardan
   el original, el proyectado y el desplazamiento. Los puntos de carga se numeran P1, P2… por su lugar (una carga en el
   mismo lugar en dos cargas base es el mismo punto).
2. Ground structure con esos puntos (F1); restricciones y cargas por tramos (F2, mechanics/stm/loads.py); combinaciones
   Ci = Σ ψij·Lj (F3).
3. σc y σt del perfil (F5a, lp_stresses); LP de dos áreas con member adding (F2) y, con `options.geometry`, la
   optimización geométrica con el posproceso de cruces de bielas (flujo por omisión de D-191; con joint_fraction > 0,
   desde el layout con longitud de nudo, D-188).
4. Placas (D-192): las de los apoyos y las cargas, en los nudos finales del layout por su nudo de origen (la GO no
   mueve los nudos cargados ni los apoyados, D-189). En un tramo, la placa es el tramo; si la GO dejó solo algunos de sus
   nudos, la placa queda centrada en ellos (simplificación de D-194, conservadora para el anclaje).
5. Verificaciones de F5b (stm_checks) sobre el contorno real (las bandas de los tirantes, wt = 2·cover, se miden contra
   el concreto, no contra el dominio retranqueado) con el refuerzo elegido por design/strut_and_tie/ties.py; los
   miembros de cada verificación llevan el id de la región («VGA1/barra 3»).

Sin datos suficientes o con un punto fuera del elemento, INCOMPLETE con el motivo; sin el extra opt, BLOCKED (D-186).

Escenarios (D-202): con `options.combinations = "scenarios"` y más de un escenario (grupos de combinaciones
proporcionales, model/scenarios.py), cada escenario corre este flujo completo con sus combinaciones (una copia de la
región), con el tope de tiempo de la GO repartido entre ellos; el refuerzo es la envolvente (design/strut_and_tie/ties.py)
y cada escenario se verifica con su modelo contra ese refuerzo (region_checks). Con "joint", un solo modelo (D-187).
"""

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace

from structurelab_rc.design.strut_and_tie.mesh import propose_mesh
from structurelab_rc.domain.basis import Basis
from structurelab_rc.domain.check import Check
from structurelab_rc.domain.status import Status, aggregate
from structurelab_rc.domain.strut_and_tie.checks import MODEL, TIE_AREA, seismic_note, stm_checks
from structurelab_rc.domain.strut_and_tie.details import DistributedMesh, MeshLayer, Plate, StmDetails, TieBars, TieChain
from structurelab_rc.domain.strut_and_tie.ends import leg_check, leg_room
from structurelab_rc.domain.strut_and_tie.strengths import LpStresses, TieDemand, lp_stresses, tie_requirements
from structurelab_rc.errors import StructuredError, blocked, incomplete
from structurelab_rc.mechanics.polygon import Point
from structurelab_rc.mechanics.stm.domain import TOLERANCE_FACTOR, Domain, effective_domain, project_point
from structurelab_rc.mechanics.stm.geometry import CROSSING, START_JOINT, START_LP, GeometryOptions, optimize_geometry
from structurelab_rc.mechanics.stm.ground import GroundStructure, ground_structure
from structurelab_rc.mechanics.stm.layout import LayoutOptions, LayoutResult, optimize_layout
from structurelab_rc.mechanics.stm.loads import combine, nodal_forces, nodes_on_segment, segment_restraints, uniform_load
from structurelab_rc.mechanics.stm.simplify import split_overlaps
from structurelab_rc.mechanics.stm.solver import OPTIMAL, SolverUnavailable
from structurelab_rc.model.strut_and_tie import StmPlaced, StmRegion

FACE_TOLERANCE = 1e-6  # en separaciones de malla: un punto declarado a menos de esto de una cara está sobre ella
WORKING = 1e-6  # fracción de la mayor fuerza por encima de la cual una barra trabaja (debajo, ruido del LP)
KEEP_MARGIN = 0.5  # el umbral queda a la mitad del área relativa de la barra con fuerza más fina
SCENARIOS = "scenarios"  # D-202: un modelo por escenario
INITIAL_LENGTH = 1.5  # largo del conjunto inicial del member adding, en separaciones de malla (HGS19: vecinos y diagonales)


@dataclass(frozen=True)
class RegionPoint:
    """Un punto de apoyo o de carga: su rótulo, el declarado, el proyectado al dominio efectivo y el desplazamiento (mm)."""

    label: str
    original: Point
    projected: Point
    offset: Point


@dataclass(frozen=True)
class RegionAnalysis:
    """El flujo de una región: estado (PASS si hay layout; INCOMPLETE o BLOCKED con errores), puntos, tensiones del LP,
    layout final con sus cargas por combinación (vectores de los nudos finales), placas con sus rótulos, los nudos finales
    de cada apoyo, el resumen de la GO (motivo de parada y cruces de bielas que quedan sin nudo), avisos y los tirantes
    con su área requerida."""

    region: StmRegion
    status: Status
    errors: tuple[StructuredError, ...] = ()
    points: tuple[RegionPoint, ...] = ()
    stresses: LpStresses | None = None
    layout: LayoutResult | None = None
    loads: tuple[tuple[float, ...], ...] = ()
    plates: tuple[Plate, ...] = ()
    plate_labels: tuple[str, ...] = ()
    supports: tuple[tuple[str, tuple[int, ...]], ...] = ()
    stop_reason: str = ""
    crossings_remaining: int = 0
    warnings: tuple[str, ...] = ()
    ties: tuple[TieDemand, ...] = ()
    scenarios: tuple["RegionAnalysis", ...] = ()  # D-202: el análisis de cada escenario (vacío con un solo modelo)
    proposed_mesh: bool = False  # D-219: region.mesh la propuso el programa (design/strut_and_tie/mesh.py)

    def support_reactions(self, k: int) -> dict[str, tuple[float, float]]:
        """La reacción total (N) de cada apoyo en la combinación k: la suma de las de sus nudos."""
        if self.layout is None:
            return {}
        out = {}
        for label, nodes in self.supports:
            forces = [self.layout.reactions[k].get(node, (0.0, 0.0)) for node in nodes]
            out[label] = (sum(f[0] for f in forces), sum(f[1] for f in forces))
        return out


@dataclass
class _Built:
    """Lo que se arma antes del LP: los puntos con su nudo, la ground structure, restricciones, cargas y placas de
    origen."""

    points: list[RegionPoint]
    node_of: dict[str, int]
    gs: GroundStructure
    restraints: dict[int, tuple[bool, ...]]
    loads: tuple[tuple[float, ...], ...]
    plates: list[tuple[str, frozenset[int], float, Point, float | None]]  # rótulo, nudos de origen, largo, dirección, ancho
    supports: list[tuple[str, frozenset[int]]]


def _incomplete(region: StmRegion, message: str) -> RegionAnalysis:
    return RegionAnalysis(region, Status.INCOMPLETE, (incomplete(message, member=region.id),))


def scenario_label(index: int) -> str:
    """El rótulo del escenario (D-202): E1, E2…"""
    return f"E{index + 1}"


def region_analysis(basis: Basis, region: StmRegion) -> RegionAnalysis:
    """El flujo de la región (D-194): un solo modelo o, con scenarios y más de un escenario, uno por escenario (D-202), con la
    malla distribuida que propone el programa si no se declara (D-219)."""
    mesh = propose_mesh(basis, region)
    if mesh is None:
        return _modelled(basis, region)
    return replace(_modelled(basis, region.model_copy(update={"mesh": mesh})), proposed_mesh=True)


def _modelled(basis: Basis, region: StmRegion) -> RegionAnalysis:
    """El modelo de la región o el de cada escenario (D-202)."""
    groups = region.scenarios()
    if region.options.combinations != SCENARIOS or len(groups) <= 1:
        return _analysis(basis, region)
    options = region.options.model_copy(update={"time_limit": region.options.time_limit / len(groups)})
    parts = tuple(_analysis(basis, region.model_copy(update={"combinations": tuple(region.combinations[i] for i in group),
                                                              "options": options})) for group in groups)
    status = aggregate(part.status for part in parts)
    errors = tuple(error for part in parts for error in part.errors)
    warnings = tuple(f"{scenario_label(index)}: {warning}" for index, part in enumerate(parts) for warning in part.warnings)
    return RegionAnalysis(region, status, errors, parts[0].points, parts[0].stresses, warnings=warnings, scenarios=parts)


def _analysis(basis: Basis, region: StmRegion) -> RegionAnalysis:
    """El flujo de la región con todas sus combinaciones en un solo modelo, hasta el layout final y sus placas (D-194)."""
    stresses = lp_stresses(basis.profile, basis.materials.fc, basis.materials.fy, concrete=basis.materials.concrete)
    if stresses.status is not Status.PASS:
        return RegionAnalysis(region, stresses.status, stresses.errors, stresses=stresses)
    try:
        built = _build(region)
    except ValueError as error:
        return _incomplete(region, str(error))
    options = region.options
    layout_options = LayoutOptions(stresses.sigma_t, stresses.sigma_c, initial_length=INITIAL_LENGTH * region.grid_spacing,
                                   joint_fraction=options.joint_fraction)
    try:
        if options.geometry:
            start = START_JOINT if options.joint_fraction > 0 else START_LP
            geometry = optimize_geometry(built.gs, built.restraints, built.loads, layout_options,
                                         GeometryOptions(spacing=region.grid_spacing, start=start, time_limit=options.time_limit),
                                         effective_domain(region.outline, region.openings, region.cover))
            layout, loads, origin = geometry.layout, geometry.loads, geometry.origin
            stop, remaining, warnings = geometry.stop_reason, geometry.crossings_remaining, list(geometry.warnings)
            # la GO resuelve su último LP sin longitud de nudo (D-189): el re-LP de los miembros, igual
            ground, restraints = geometry.ground, geometry.restraints
            final_options = replace(layout_options, joint_fraction=0.0, initial_length=None)
        else:
            layout = optimize_layout(built.gs, built.restraints, built.loads, layout_options)
            loads, origin = built.loads, tuple(range(len(built.gs.nodes)))
            stop, remaining, warnings = "", 0, list(layout.warnings)
            ground, restraints, final_options = built.gs, built.restraints, layout_options
        if layout.status == OPTIMAL:
            layout = reported_layout(ground, restraints, loads, layout, final_options, warnings)
    except SolverUnavailable as error:
        return RegionAnalysis(region, Status.BLOCKED, (blocked(str(error), member=region.id),), stresses=stresses)
    except ValueError as error:
        return _incomplete(region, f"No se obtuvo el modelo de bielas y tirantes: {error}")
    if layout.status != OPTIMAL:
        return _incomplete(region, f"El LP no encontró un modelo de bielas y tirantes ({layout.status}): revise los apoyos y las cargas")
    final = {old: tuple(j for j, o in enumerate(origin) if o in old) for old in {nodes for _, nodes, *_ in built.plates}
             | {nodes for _, nodes in built.supports}}
    plates, labels, notes = [], [], list(warnings)
    for label, nodes, length, direction, depth in built.plates:
        if not final[nodes]:
            notes.append(f"La placa de {label} no quedó sobre ningún nudo del modelo final: no se verifica")
            continue
        plates.append(Plate(final[nodes], length, direction, depth))
        labels.append(label)
    supports = tuple((label, final[nodes]) for label, nodes in built.supports)
    return RegionAnalysis(region, Status.PASS, (), tuple(built.points), stresses, layout, tuple(tuple(load) for load in loads),
                          tuple(plates), tuple(labels), supports, stop, remaining, tuple(notes),
                          tie_requirements(layout, stresses).ties)


def _dropped(layout: LayoutResult) -> bool:
    """Si alguna barra con fuerza en alguna combinación quedó fuera de los miembros (el filtro de área, D-186)."""
    members = {member.bar for member in layout.members}
    largest = max((abs(force) for forces in layout.forces for force in forces), default=0.0)
    return any(abs(force) > WORKING * largest for forces in layout.forces for bar, force in enumerate(forces) if bar not in members)


def _keeping(layout: LayoutResult) -> float:
    """El umbral de área (fracción de la mayor área total) que retiene todas las barras con fuerza."""
    if layout.areas is not None:
        areas = list(layout.areas)
    else:
        areas = [a + c for a, c in zip(layout.steel_areas or (), layout.concrete_areas or (), strict=True)]
    largest = max(areas, default=0.0)
    force = max((abs(value) for forces in layout.forces for value in forces), default=0.0)
    working = [areas[bar] for bar in range(len(areas))
               if any(abs(forces[bar]) > WORKING * force for forces in layout.forces)]
    if not working or largest <= 0:
        return 0.0
    return KEEP_MARGIN * min(working) / largest


def reported_layout(gs: GroundStructure, restraints: Mapping[int, tuple[bool, ...]], loads: Sequence[Sequence[float]],  # noqa: PLR0913, PLR0917
              layout: LayoutResult, options: LayoutOptions, warnings: list[str]) -> LayoutResult:
    """El modelo reportado en equilibrio (ajuste del usuario, D-194). Con dos áreas, el filtro de los miembros (umbral
    relativo a la mayor área total, que es la de concreto de una biela, D-186) dejaba fuera tirantes de acero con fuerza.
    Si eso pasa, el LP se repite sobre la ground structure del modelo (la armadura final de la GO o la del LP) con el
    umbral bajado lo justo para retener toda barra que trabaje por encima del ruido (WORKING de la mayor fuerza). Es el
    mismo LP, así que da la misma solución con todas sus barras reportadas. El re-LP sobre el subconjunto estricto de las
    retenidas resultó infactible en la armadura de la GO: su geometría cierra el equilibrio exacto con barras de ruido
    (~0.05 N, área nula) al nivel de la tolerancia del LP; lo que queda sin reportar es ese ruido. Dos barras colineales
    superpuestas se reportan como una sola pieza por tramos, con la suma de sus fuerzas donde coinciden (split_overlaps, D-225)."""
    layout = _retained(gs, restraints, loads, layout, options, warnings)
    split = split_overlaps(gs, layout, CROSSING)
    if split is None:
        return layout
    single = replace(options, initial_length=None, joint_fraction=0.0, threshold=min(options.threshold, _keeping(layout)))
    parts = optimize_layout(split, restraints, loads, single)
    if parts.status != OPTIMAL:
        warnings.append(f"El LP con las barras superpuestas partidas no es óptimo ({parts.status}): se reporta el anterior")
        return layout
    return parts


def _retained(gs: GroundStructure, restraints: Mapping[int, tuple[bool, ...]], loads: Sequence[Sequence[float]],  # noqa: PLR0913, PLR0917
              layout: LayoutResult, options: LayoutOptions, warnings: list[str]) -> LayoutResult:
    """El modelo con todas sus barras con fuerza (D-194; ver reported_layout)."""
    if not _dropped(layout):
        return layout
    retained = optimize_layout(gs, restraints, loads, replace(options, threshold=min(options.threshold, _keeping(layout))))
    if retained.status != OPTIMAL:
        warnings.append(f"El LP con el umbral de área bajado no es óptimo ({retained.status}): se reporta el anterior")
        return layout
    if _dropped(retained):
        warnings.append("Quedan barras con fuerza fuera de los miembros tras bajar el umbral de área")
    return retained


def _face(point: Point, polygons: Sequence[Sequence[Point]], tol: float) -> Point | None:
    """La dirección unitaria de la cara sobre la que está el punto declarado (None si no está sobre ninguna)."""
    for polygon in polygons:
        for a, b in zip(polygon, (*polygon[1:], polygon[0]), strict=True):
            dx, dy = b[0] - a[0], b[1] - a[1]
            length = math.hypot(dx, dy)
            t = max(0.0, min(1.0, ((point[0] - a[0]) * dx + (point[1] - a[1]) * dy) / (length * length)))
            if math.hypot(point[0] - a[0] - t * dx, point[1] - a[1] - t * dy) <= tol:
                return (dx / length, dy / length)
    return None


class _Points:
    """Los puntos proyectados de la región, con rótulo único por lugar (D-194)."""

    def __init__(self, region: StmRegion) -> None:
        self.region = region
        self.tol = TOLERANCE_FACTOR * max(max(abs(c) for p in region.outline for c in p), region.grid_spacing)
        self.items: list[RegionPoint] = []
        self.loads = 0

    def add(self, label: str, point: Point) -> RegionPoint:
        for item in self.items:
            if math.dist(item.original, point) <= self.tol:
                return item
        projected = project_point(point, self.region.outline, self.region.openings, self.region.cover, self.tol)
        item = RegionPoint(label, point, projected.projected, projected.offset)
        self.items.append(item)
        return item

    def load(self, point: Point) -> RegionPoint:
        for item in self.items:
            if math.dist(item.original, point) <= self.tol:
                return item
        self.loads += 1
        return self.add(f"P{self.loads}", point)


def _ends(placed: StmPlaced) -> tuple[Point, Point]:
    assert placed.start is not None and placed.end is not None
    return placed.start, placed.end


_Place = tuple[RegionPoint, RegionPoint | None]  # el punto (o el inicio del tramo) y el fin del tramo
_Origin = tuple[str, frozenset[int], float, Point, float | None]  # rótulo, nudos de origen, largo, dirección, ancho


def _places(region: StmRegion, points: _Points) -> tuple[list[_Place], list[list[_Place]]]:
    """Los lugares de los apoyos y de las fuerzas de cada carga base, ya proyectados (D-185)."""
    supports: list[_Place] = []
    for support in region.supports:
        if support.segment:
            start, end = _ends(support)
            supports.append((points.add(f"{support.id} inicio", start), points.add(f"{support.id} fin", end)))
        else:
            assert support.point is not None
            supports.append((points.add(support.id, support.point), None))
    loads: list[list[_Place]] = []
    for load in region.loads:
        here: list[_Place] = []
        for force in load.forces:
            if force.segment:
                start, end = _ends(force)
                here.append((points.load(start), points.load(end)))
            else:
                assert force.point is not None
                here.append((points.load(force.point), None))
        loads.append(here)
    return supports, loads


class _Context:
    """La ground structure armada y lo que necesitan las restricciones, las cargas y las placas."""

    def __init__(self, region: StmRegion, gs: GroundStructure, node_of: dict[str, int]) -> None:
        self.region, self.gs, self.node_of = region, gs, node_of
        self.tol = TOLERANCE_FACTOR * region.grid_spacing
        self.real = (region.outline, *region.openings)

    def nodes(self, place: _Place) -> frozenset[int]:
        first, last = place
        if last is None:
            return frozenset({self.node_of[first.label]})
        return frozenset(nodes_on_segment(self.gs.nodes, first.projected, last.projected, self.tol))

    def plate(self, label: str, placed: StmPlaced, place: _Place) -> _Origin | None:
        """La placa de un apoyo o de una fuerza: en un tramo, el tramo (con el largo y el ancho de su placa, si la declara);
        en un punto, solo si declara placa, con la dirección de la cara del punto declarado. ValueError si un punto con
        placa no está sobre una cara."""
        first, last = place
        depth = placed.plate.depth if placed.plate is not None else None
        if last is not None:
            dx, dy = last.original[0] - first.original[0], last.original[1] - first.original[1]
            length = math.hypot(dx, dy)
            chosen = placed.plate.length if placed.plate is not None else length
            return label, self.nodes(place), chosen, (dx / length, dy / length), depth
        if placed.plate is None:
            return None
        direction = _face(first.original, self.real, FACE_TOLERANCE * self.region.grid_spacing)
        if direction is None:
            raise ValueError(f"La placa de {label} necesita estar sobre una cara del elemento")
        return label, self.nodes(place), placed.plate.length, direction, depth


def _support_data(ctx: _Context, places: list[_Place]) -> tuple[dict[int, tuple[bool, ...]], list[tuple[str, frozenset[int]]],
                                                                list[_Origin]]:
    """Restricciones (los ejes de varios apoyos sobre un nudo se suman), los nudos de cada apoyo y sus placas."""
    restraints: dict[int, tuple[bool, ...]] = {}
    supports: list[tuple[str, frozenset[int]]] = []
    plates: list[_Origin] = []
    for support, place in zip(ctx.region.supports, places, strict=True):
        first, last = place
        found = ({ctx.node_of[first.label]: support.fixed} if last is None
                 else segment_restraints(ctx.gs.nodes, first.projected, last.projected, support.fixed, ctx.tol))
        for node, axes in found.items():
            old = restraints.get(node, (False, False))
            restraints[node] = tuple(a or b for a, b in zip(old, axes, strict=True))
        supports.append((support.id, frozenset(found)))
        plate = ctx.plate(support.id, support, place)
        if plate is not None:
            plates.append(plate)
    return restraints, supports, plates


def _load_data(ctx: _Context, places: list[list[_Place]], plates: list[_Origin]) -> list[tuple[float, ...]]:
    """El vector nodal de cada carga base (los tramos, repartidos por longitud tributaria, D-186); agrega a plates las de
    las fuerzas (una por lugar)."""
    base = []
    for load, here in zip(ctx.region.loads, places, strict=True):
        forces: dict[int, list[float]] = {}
        for force, place in zip(load.forces, here, strict=True):
            first, last = place
            shares = ({ctx.node_of[first.label]: force.force} if last is None
                      else uniform_load(ctx.gs.nodes, first.projected, last.projected, force.force, ctx.tol))
            for node, value in shares.items():
                total = forces.setdefault(node, [0.0, 0.0])
                total[0] += value[0]
                total[1] += value[1]
            label = first.label if last is None else f"{first.label}-{last.label}"
            plate = ctx.plate(label, force, place)
            if plate is not None and not any(item[1] == plate[1] for item in plates):
                plates.append(plate)
        base.append(nodal_forces(len(ctx.gs.nodes), 2, forces))
    return base


def _build(region: StmRegion) -> _Built:
    """Proyecta los puntos y arma la ground structure, las restricciones, las cargas por combinación y las placas de
    origen. ValueError (con el motivo) si un punto está fuera o el dominio no es válido."""
    points = _Points(region)
    support_places, load_places = _places(region, points)
    domain = effective_domain(region.outline, region.openings, region.cover)
    gs = ground_structure(domain, region.grid_spacing, tuple(item.projected for item in points.items),
                          overlapping=region.options.joint_fraction > 0)
    ctx = _Context(region, gs, {item.label: node for item, node in zip(points.items, gs.extra_nodes, strict=True)})
    restraints, supports, plates = _support_data(ctx, support_places)
    base = _load_data(ctx, load_places, plates)
    psi = [[combination.factors.get(load.id, 0.0) for load in region.loads] for combination in region.combinations]
    return _Built(points.items, ctx.node_of, gs, restraints, combine(base, psi), plates, supports)


ScenarioTies = tuple[Mapping[int, TieBars], Mapping[int, str], Sequence[TieChain]]  # refuerzo, no caben y cadenas (D-202)


def region_checks(basis: Basis, analysis: RegionAnalysis, ties: Mapping[int, TieBars], unfit: Mapping[int, str],  # noqa: PLR0913, PLR0917
                  warnings: Sequence[str] = (), chains: Sequence[TieChain] = (), *,
                  scenarios: Sequence[ScenarioTies] = ()) -> tuple[Check, ...]:
    """Las verificaciones de F5b de la región con el refuerzo elegido (D-194): el de los tirantes (ties), la malla propuesta o
    declarada (D-219) y la restricción declarada; con las cadenas de tirantes, el anclaje solo en sus extremos (D-196). Un
    tirante de unfit (sin barras que quepan en una capa) da FAIL en «Tirante: area» con la salida en la nota. Los avisos del
    flujo y de la selección van en la nota de «Bielas y tirantes». Cada verificación lleva el id de la región en su miembro."""
    region = analysis.region
    if analysis.scenarios:
        return _scenario_checks(basis, analysis, scenarios, warnings)
    if analysis.status is not Status.PASS or analysis.layout is None or analysis.stresses is None:
        return (Check(MODEL, analysis.status, analysis.errors, member=region.id),)
    mesh = None if region.mesh is None else DistributedMesh(
        tuple(MeshLayer(layer.designation, layer.spacing, layer.angle) for layer in region.mesh.layers), region.mesh.planes,
        region.mesh.plane_spacing)
    details = StmDetails(thickness=region.thickness, cover=region.cover, plates=analysis.plates, ties=dict(ties), mesh=mesh,
                         restraint=region.restraint, chains=tuple(chains))
    real = effective_domain(region.outline, region.openings, 0.0)
    found = list(stm_checks(basis, analysis.layout, Domain(real.outline, real.openings), analysis.loads, details))
    found.insert(0, tie_requirements(analysis.layout, analysis.stresses).check)
    found += leg_check(basis, region, _end_legs(region, analysis.layout, ties, chains))
    notes = [*analysis.warnings, *warnings]
    if notes:
        found.insert(0, Check(MODEL, Status.PASS, note="Avisos: " + "; ".join(notes)))
    if note := seismic_note(basis):
        found.insert(0, Check(MODEL, Status.PASS, clause=basis.profile.strut_and_tie.clauses()["overstrength"], note=note))
    out = []
    for check in found:
        bar = check.member.removeprefix("barra ")
        if check.name == TIE_AREA and bar.isdigit() and int(bar) in unfit:
            check = replace(check, status=Status.FAIL, note="; ".join(filter(None, (check.note, unfit[int(bar)]))))
        out.append(replace(check, member=f"{region.id}/{check.member}" if check.member else region.id))
    return tuple(out)


def _end_legs(region: StmRegion, layout: LayoutResult, ties: Mapping[int, TieBars],
              chains: Sequence[TieChain]) -> dict[str, tuple[TieBars, float]]:
    """Las barras de cada cadena de tirantes (o de cada tirante, sin cadenas) y el alto para la pata de su gancho (D-221)."""
    members = {member.bar: member.nodes for member in layout.members}
    axes = [(chain.bars[0], chain.nodes) for chain in chains] or [(bar, members[bar]) for bar in ties]
    return {f"barra {bar}": (ties[bar], leg_room(region, [(layout.nodes[node][0], layout.nodes[node][1]) for node in nodes]))
            for bar, nodes in axes if bar in ties}


def _scenario_checks(basis: Basis, analysis: RegionAnalysis, scenarios: Sequence[ScenarioTies],
                     warnings: Sequence[str]) -> tuple[Check, ...]:
    """Cada escenario con su modelo contra el refuerzo envolvente (D-202): sus verificaciones llevan el escenario en el
    miembro («VGA1/E1/barra 3») y su combinación por id (la del escenario, no la de la región)."""
    region = analysis.region
    out: list[Check] = []
    if warnings:
        out.append(Check(MODEL, Status.PASS, member=region.id, note="Avisos: " + "; ".join(warnings)))
    for index, part in enumerate(analysis.scenarios):
        label = scenario_label(index)
        ties, unfit, chains = scenarios[index] if index < len(scenarios) else ({}, {}, ())
        names = [combination.id for combination in part.region.combinations]
        for check in region_checks(basis, part, ties, unfit, (), chains):
            member = check.member.removeprefix(region.id).removeprefix("/")
            case = check.case
            if case is not None and case.isdigit() and int(case) < len(names):
                case = names[int(case)]
            out.append(replace(check, member=f"{region.id}/{label}" + (f"/{member}" if member else ""), case=case))
    return tuple(out)
