"""Verificaciones del modelo de bielas y tirantes con la geometría real (fase F5b-1, D-192): bielas, nudos con placa,
tirantes (área y anclaje), ángulo biela–tirante y refuerzo distribuido, por combinación, en los dos perfiles.

- Biela: Fus ≤ φ·Fns en cada extremo (ACI 23.4.1, 23.3.1(a); NSR C-A.3.1, C-A.2.6), con βs según su papel (borde,
  interior o tracción declarada) y el refuerzo distribuido; en NSR fce es la menor entre la del puntal y la del nudo
  (C-A.3.1). En un nudo con placa, Acs = ws·t con ws = h·cosθ + ℓ·sinθ (comentario: R23.2.6 / C-RA.1); en un nudo
  interior, INCOMPLETE con el ancho requerido hasta F5b-2. Una biela con los dos extremos en la misma placa es interna a
  esa zona nodal y no se verifica como biela.
- Nudo con placa (también el apoyo en tramo: varios nudos, una zona nodal, la reacción total): cada cara (placa, bielas
  y tirante, este con wt de R23.8.1 / C-RA.4.2) frente a φ·fce del nudo, con βn por su clase en la combinación y βc
  (ACI) del tronco 1:2 bajo la placa.
- Tirante: As colocado ≥ Ats,req de F5a (tie_requirements) y anclaje con la longitud disponible hasta donde el centroide
  sale de la zona nodal extendida (R23.8.4 / C-RA.4.3), con la longitud de desarrollo de domain/development.py.
- Ángulo entre biela y tirante en un nudo ≥ 25° (ACI 23.2.7; NSR C-A.2.5).
- Refuerzo distribuido (ACI Tabla 23.5.1, obligatorio salvo bielas restringidas; NSR C-A.3.3, solo para βs = 0.75): si
  no se cumple, las bielas interiores van con βs = 0.4 (ACI) o 0.60λ (NSR), y una biela que entonces no alcanza da FAIL
  con las dos salidas en la nota (decisión 4; sin repetir el LP).
- single_area (D-187) y el nivel sísmico que exige ACI 23.11 dan un solo Check BLOCKED.
"""

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field, replace

from structurelab_rc.codes.registry import StrutAndTie
from structurelab_rc.domain.basis import Basis
from structurelab_rc.domain.check import Check, check_from_errors
from structurelab_rc.domain.development import BarAnchorage, DevelopmentLength, developed_end, development_check, required_length
from structurelab_rc.domain.shear_strength import concrete_lambda
from structurelab_rc.domain.status import Status
from structurelab_rc.domain.strut_and_tie.classification import INTERIOR, node_kinds, strut_roles
from structurelab_rc.domain.strut_and_tie.details import RESTRAINT_CASES, Plate, StmDetails, TieBars
from structurelab_rc.domain.strut_and_tie.strengths import lp_stresses, tie_requirements
from structurelab_rc.errors import StructuredError, blocked, incomplete
from structurelab_rc.mechanics.polygon import Point, convex_hull, frustum_base, ray_exit, separation
from structurelab_rc.mechanics.stm import nodal
from structurelab_rc.mechanics.stm.domain import Domain
from structurelab_rc.mechanics.stm.layout import SINGLE_AREA, LayoutResult, Member
from structurelab_rc.model.catalog import RebarSpec

MODEL, STRUT, NODE, TIE_AREA, TIE_ANCHOR = "Bielas y tirantes", "Biela", "Nudo", "Tirante: area", "Tirante: anclaje"
ANGLE, DISTRIBUTED = "Angulo biela-tirante", "Refuerzo distribuido"
STRUT_FIT, TIE_FIT = "Biela: cabida", "Tirante: cabida"
_FIT = 0.5  # mm: tolerancia de los chequeos de cabida (dentro del dominio y traslapos)
_ZERO = 1e-9  # fracción de la mayor fuerza por debajo de la cual una barra no trabaja
_COLLINEAR = 1e-3  # rad: un tirante que sigue en línea recta por el nudo no se ancla allí
_INSIDE = 1.0  # mm: los rayos desde la placa salen un poco dentro del dominio
_EXITS = ("colocar el refuerzo distribuido (ACI 23.5; NSR C-A.3.3) para justificar βs = 0.75, o repetir el LP con la σc de "
          "esta categoria (lp_stresses(category=...))")


@dataclass(frozen=True)
class _Zone:
    """Una placa ya ubicada: sus nudos, la dirección de su superficie, la normal hacia adentro, su ancho fuera del plano y
    βc con A1 y A2."""

    plate: Plate
    nodes: frozenset[int]
    direction: Point
    normal: Point
    depth: float
    beta_c: float
    a1: float
    a2: float

    @property
    def label(self) -> str:
        nodes = sorted(self.nodes)
        return f"nudo {nodes[0]}" if len(nodes) == 1 else "nudos " + ", ".join(str(n) for n in nodes)


@dataclass(frozen=True)
class _Context:
    basis: Basis
    code: StrutAndTie
    clauses: dict[str, str]
    lam: float
    layout: LayoutResult
    loads: Sequence[Sequence[float]]
    details: StmDetails
    polygons: tuple[tuple[Point, ...], ...]
    zones: tuple[_Zone, ...]
    kinds: tuple[dict[int, str], ...]
    largest: float
    domain: Domain
    groups: tuple[frozenset[int], ...] = ()
    beta_s: dict[int, float] = field(default_factory=dict)
    cache: dict[tuple[int, int], "_Shape"] = field(default_factory=dict)

    @property
    def phi(self) -> float:
        return self.code.strength_reduction()

    @property
    def fc(self) -> float:
        return self.basis.materials.fc

    def zone_of(self, node: int) -> _Zone | None:
        return next((zone for zone in self.zones if node in zone.nodes), None)

    def group_of(self, node: int) -> frozenset[int]:
        """Los nudos que forman una sola zona con node: su placa, su grupo de subnudos o él solo."""
        zone = self.zone_of(node)
        if zone is not None:
            return zone.nodes
        return next((group for group in self.groups if node in group), frozenset({node}))

    def point(self, node: int) -> Point:
        x, y = self.layout.nodes[node][:2]
        return (x, y)

    def works(self, force: float) -> bool:
        return abs(force) > _ZERO * self.largest


def seismic_stop(basis: Basis) -> Check | None:
    """Lo que impide verificar las bielas y tirantes en el sistema sismorresistente (D-226; ACI 23.11.1(b)): los requisitos de
    23.11.2 a 23.11.5 no están implementados (BLOCKED), salvo que el sismo venga amplificado por el Ωo declarado; uno menor que
    el mínimo necesita la justificación del análisis detallado (INCOMPLETE)."""
    code = basis.profile.strut_and_tie
    minimum = code.min_overstrength()
    if minimum is None or not code.seismic_scope(basis.seismic_level):
        return None
    clauses, given = code.clauses(), basis.overstrength
    if given is None:
        error = blocked(f"Bielas y tirantes en el sistema sismorresistente ({clauses['seismic']}) no implementado; si el sismo de las "
                        f"cargas ya viene multiplicado por Ωo ≥ {minimum:g}, declare seismic.overstrength "
                        f"({clauses['overstrength']}, D-226)")
        return replace(check_from_errors(MODEL, (error,)), clause=clauses["seismic"])
    if given.factor < minimum and given.justification is None:
        error = incomplete(f"Ωo = {given.factor:g} < {minimum:g}: falta la justificación del análisis detallado que lo permite "
                           f"(seismic.overstrength.justification, {clauses['overstrength']}, D-226)")
        return replace(check_from_errors(MODEL, (error,)), clause=clauses["overstrength"])
    return None


def seismic_note(basis: Basis) -> str:
    """Con qué Ωo se omiten los requisitos sísmicos de las bielas y tirantes y lo que sigue aplicando (D-226); vacía si no aplica."""
    code, given = basis.profile.strut_and_tie, basis.overstrength
    if given is None or not code.seismic_scope(basis.seismic_level):
        return ""
    why = f", justificado por análisis detallado: {given.justification}" if given.justification is not None else ""
    return (f"Sismo de las cargas ya multiplicado por Ωo = {given.factor:g} (declarado{why}): no aplican 23.11.2 a 23.11.5 "
            f"({code.clauses()['overstrength']}); el Capítulo 18 sigue aplicando y no se verifica (D-226)")


def stm_checks(basis: Basis, layout: LayoutResult, domain: Domain, loads: Sequence[Sequence[float]],
               details: StmDetails) -> tuple[Check, ...]:
    """Las verificaciones de F5b-1 del layout con la geometría de details (D-192)."""
    code = basis.profile.strut_and_tie
    clauses = code.clauses()
    if layout.formulation == SINGLE_AREA:
        return (Check(MODEL, Status.BLOCKED, (blocked("single_area solo valida contra lo publicado; el diseño usa two_areas (D-187)"),)),)
    if (stopped := seismic_stop(basis)) is not None:
        return (stopped,)
    lam = concrete_lambda(basis.profile, basis.materials)
    if isinstance(lam, StructuredError):
        return (Check(MODEL, Status.BLOCKED, (lam,)),)
    polygons = (domain.outline, *domain.openings)
    zones = tuple(_zone(plate, layout, polygons, details, code) for plate in details.plates)
    largest = max((abs(f) for member in layout.members for f in member.forces), default=0.0)
    pulling = _pulling(layout, loads, zones)
    groups = tuple(frozenset(group) for group in details.node_groups)
    ctx = _Context(basis, code, clauses, lam, layout, loads, details, polygons, zones, node_kinds(layout, loads, pulling), largest,
                   domain, groups)
    roles = strut_roles(layout, domain, details)
    distributed, reinforced = _distributed(ctx, roles)
    beta_s = {bar: value for bar, role in roles.items() if (value := _strut_beta(ctx, role, reinforced.get(bar, False))) is not None}
    ctx = replace(ctx, beta_s=beta_s)
    checks = [distributed]
    checks += [_strut(ctx, member, roles[member.bar], reinforced.get(member.bar, False)) for member in layout.members
               if member.bar in roles and not _internal(ctx, member)]
    checks += [_zone_check(ctx, zone) for zone in zones]
    checks += _interior_nodes(ctx)
    checks += _ties(ctx)
    checks += _fits(ctx)
    checks += _angles(ctx)
    return tuple(checks)


# --- Placas ---


def _zone(plate: Plate, layout: LayoutResult, polygons: tuple[tuple[Point, ...], ...], details: StmDetails, code: StrutAndTie) -> _Zone:
    """Ubica la placa: su superficie es el borde más cercano a sus nudos en la dirección normal; βc con A1 = ℓb·bp y A2 la
    base del tronco 1:2 contenido en el elemento (ACI Tabla 23.4.3(b) y 22.8.3.2; NSR: 1.0)."""
    norm = math.hypot(*plate.direction)
    d = (plate.direction[0] / norm, plate.direction[1] / norm)
    xs = [layout.nodes[n][0] for n in plate.nodes]
    ys = [layout.nodes[n][1] for n in plate.nodes]
    center = (sum(xs) / len(xs), sum(ys) / len(ys))
    n1 = (-d[1], d[0])
    near_back = ray_exit(center, (-n1[0], -n1[1]), polygons)
    near_front = ray_exit(center, n1, polygons)
    normal, gap = (n1, near_back) if near_back <= near_front else ((-n1[0], -n1[1]), near_front)
    surface = (center[0] - gap * normal[0] + _INSIDE * normal[0], center[1] - gap * normal[1] + _INSIDE * normal[1])
    depth = plate.depth if plate.depth is not None else details.thickness
    gaps = [max(ray_exit(surface, (s * d[0], s * d[1]), polygons) - plate.length / 2, 0.0) for s in (1.0, -1.0)]
    outside = max((details.thickness - depth) / 2, 0.0)
    a1 = plate.length * depth
    a2 = frustum_base(plate.length, depth, ray_exit(surface, normal, polygons), (*gaps, outside, outside))
    return _Zone(plate, frozenset(plate.nodes), d, normal, depth, code.confinement_factor(a1, a2), a1, a2)


def _external(ctx_layout: LayoutResult, loads: Sequence[Sequence[float]], k: int, node: int) -> Point:
    """Carga más reacción sobre el nudo en la combinación k (N)."""
    reaction = ctx_layout.reactions[k].get(node, (0.0, 0.0))
    return (loads[k][2 * node] + reaction[0], loads[k][2 * node + 1] + reaction[1])


def _pulling(layout: LayoutResult, loads: Sequence[Sequence[float]], zones: tuple[_Zone, ...]) -> list[tuple[int, int]]:
    """(combinación, nudo) cuya carga o reacción tira de su placa: cuenta como un tirante en la clase del nudo."""
    out = []
    for zone in zones:
        for k in range(len(loads)):
            for node in zone.nodes:
                fx, fy = _external(layout, loads, k, node)
                if fx * zone.normal[0] + fy * zone.normal[1] < -_ZERO * (abs(fx) + abs(fy) + 1.0):
                    out.append((k, node))
    return out


def _internal(ctx: _Context, member: Member) -> bool:
    """Una barra con los dos extremos en la misma placa o en el mismo grupo de subnudos es interna a esa zona nodal."""
    group = ctx.group_of(member.nodes[0])
    return len(group) > 1 and member.nodes[1] in group


def _away(ctx: _Context, member: Member, node: int) -> Point:
    """Dirección unitaria del miembro desde node hacia su otro extremo."""
    other = member.nodes[1] if member.nodes[0] == node else member.nodes[0]
    (x0, y0), (x1, y1) = ctx.point(node), ctx.point(other)
    length = math.hypot(x1 - x0, y1 - y0)
    return ((x1 - x0) / length, (y1 - y0) / length)


def _entering(ctx: _Context, zone: _Zone, k: int) -> list[tuple[Member, int]]:
    """Las barras que llegan a la zona desde afuera, con su nudo en la zona."""
    out = []
    for member in ctx.layout.members:
        inside = [node for node in member.nodes if node in zone.nodes]
        if len(inside) == 1 and ctx.works(member.forces[k]):
            out.append((member, inside[0]))
    return out


def _zone_kind(ctx: _Context, zone: _Zone, k: int) -> str:
    kinds = [ctx.kinds[k].get(node, "CCC") for node in zone.nodes]
    return max(kinds, key=("CCC", "CCT", "CTT").index)


def _node_fce(ctx: _Context, zone: _Zone | None, kind: str) -> float:
    beta_n = ctx.code.node_coefficient(kind) or 0.0
    return ctx.code.node_effective_strength(ctx.fc, beta_n, zone.beta_c if zone else 1.0)


def _tie_width(ctx: _Context, member: Member, required: float) -> float:
    """wt = 2·centroid_depth del refuerzo declarado (R23.8.1 / C-RA.4.2); sin refuerzo declarado, el ancho requerido."""
    bars = ctx.details.ties.get(member.bar)
    return 2 * bars.centroid_depth if bars else required


@dataclass(frozen=True)
class _Face:
    """Una cara de la zona: la barra (None: la placa), su fuerza (N), su ancho (mm) y, en una biela, su ws."""

    member: Member | None
    force: float
    width: float
    angle: float = 0.0


def _faces(ctx: _Context, zone: _Zone, k: int) -> tuple[list[_Face], float, float]:
    """Las caras de la zona en la combinación k (decisión 6): la placa se reparte entre las bielas en proporción a la
    componente de su fuerza normal a la placa; cada biela recibe ws = h·cosθ + ℓ·sinθ, con h el wt del tirante que se ancla
    en su nudo o, sin tirante, la cara trasera requerida por su componente paralela. Devuelve las caras, la fuerza normal
    total sobre la placa y fce del nudo."""
    fce = _node_fce(ctx, zone, _zone_kind(ctx, zone, k))
    t = ctx.details.thickness
    entering = _entering(ctx, zone, k)
    struts = [(m, n) for m, n in entering if m.forces[k] < 0]
    ties = [(m, n) for m, n in entering if m.forces[k] > 0]
    normal_sum = 0.0
    parts = []
    for member, node in struts:
        angle = nodal.acute_angle(_away(ctx, member, node), zone.direction)
        force = -member.forces[k]
        normal_sum += force * math.sin(angle)
        parts.append((member, node, force, angle))
    faces = []
    for member, node, force, angle in parts:
        share = zone.plate.length * force * math.sin(angle) / normal_sum if normal_sum > 0 else 0.0
        anchored = [m for m, n in ties if n == node]
        height = (_tie_width(ctx, anchored[0], anchored[0].forces[k] / (ctx.phi * fce * t)) if anchored
                  else force * math.cos(angle) / (ctx.phi * fce * t))
        faces.append(_Face(member, force, nodal.strut_end_width(height, share, angle), angle))
    for member, _ in ties:
        faces.append(_Face(member, member.forces[k], _tie_width(ctx, member, member.forces[k] / (ctx.phi * fce * t))))
    bearing = 0.0
    for node in zone.nodes:
        fx, fy = _external(ctx.layout, ctx.loads, k, node)
        bearing += fx * zone.normal[0] + fy * zone.normal[1]
    faces.append(_Face(None, abs(bearing), zone.plate.length))
    return faces, abs(bearing), fce


# --- Refuerzo distribuido ---


def spec_of(basis: Basis, designation: str) -> RebarSpec | None:
    """La barra del catálogo con esa designación (None si no está). Compartida con las verificaciones 3D (F7b)."""
    return next((spec for spec in basis.bars if spec.designation == designation), None)


def _spec(ctx: _Context, designation: str) -> RebarSpec | None:
    return spec_of(ctx.basis, designation)


def _strut_angle(ctx: _Context, member: Member) -> float:
    (x0, y0), (x1, y1) = ctx.point(member.nodes[0]), ctx.point(member.nodes[1])
    return math.atan2(y1 - y0, x1 - x0)


def restraint_cases(restraint: str | None, restrained_struts: Mapping[int, str],
                    bars: Sequence[int]) -> tuple[dict[int, str | None], list[str]]:
    """El caso de restricción lateral declarado (ACI 23.5.3 (a), (b) o (c)) de cada biela: el de la biela o, si no, el del
    elemento; y los casos declarados que no existen. Compartida con las verificaciones 3D (F7b)."""
    declared = [restraint, *restrained_struts.values()]
    invalid = sorted({case for case in declared if case is not None and case not in RESTRAINT_CASES})
    return {bar: restrained_struts.get(bar, restraint) for bar in bars}, invalid


def _restraints(ctx: _Context, interior: list[Member]) -> tuple[dict[int, str | None], list[str]]:
    return restraint_cases(ctx.details.restraint, ctx.details.restrained_struts, [m.bar for m in interior])


def _distributed(ctx: _Context, roles: dict[int, tuple[str, bool]]) -> tuple[Check, dict[int, bool]]:  # noqa: C901, PLR0911, PLR0912
    """El Check del refuerzo distribuido y qué bielas interiores quedan con βs = 0.75 (barra → cumple). Las bielas
    restringidas según ACI 23.5.3 no exigen malla (Tabla 23.5.1, fila (c)); sin ella van con la fila (f) de la Tabla
    23.4.3(a)."""
    clause = ctx.clauses["distributed"]
    interior = [m for m in ctx.layout.members if roles.get(m.bar, ("", False))[0] == INTERIOR and not _internal(ctx, m)]
    mesh = ctx.details.mesh
    required = ctx.code.distributed_required()
    cases, invalid = _restraints(ctx, interior)
    if invalid and required:
        error = blocked(f"Caso de restricción {', '.join(invalid)} inexistente: {ctx.clauses['restrained']} admite a, b o c")
        return Check(DISTRIBUTED, Status.BLOCKED, (error,), clause=ctx.clauses["restrained"]), {}
    restrained = sorted((bar, case) for bar, case in cases.items() if case is not None)
    restrained_text = ("Bielas restringidas, sin malla exigida (" + ctx.clauses["restrained"] + "): "
                       + ", ".join(f"barra {bar} ({case})" for bar, case in restrained)) if restrained and required else ""
    cited = ", ".join(sorted({f"{ctx.clauses['restrained']}({case})" for _, case in restrained})) if restrained and required else ""
    clause = f"{clause}; {cited}" if cited else clause
    needing = [m.bar for m in interior if cases[m.bar] is None]
    if mesh is None:
        note = "; ".join(t for t in (restrained_text, "Sin refuerzo distribuido: las bielas interiores van con el βs reducido") if t)
        if required and needing:
            missing = f"Falta el refuerzo distribuido mínimo en las bielas no restringidas: {', '.join(f'barra {b}' for b in needing)}"
            return Check(DISTRIBUTED, Status.FAIL, clause=clause, note=f"{missing}. {note}"), {}
        return Check(DISTRIBUTED, Status.PASS, clause=clause, note=note), {}
    layers = []
    for layer in mesh.layers:
        spec = _spec(ctx, layer.designation)
        if spec is None:
            error = incomplete(f"La barra {layer.designation} del refuerzo distribuido no está en el catálogo")
            return Check(DISTRIBUTED, Status.INCOMPLETE, (error,), clause=clause), {}
        layers.append((mesh.planes * spec.area_mm2, layer.spacing, layer.angle))
    angles = [(m.bar, _strut_angle(ctx, m)) for m in interior] or [(-1, 0.0)]
    results = {bar: ctx.code.distributed_reinforcement(tuple(layers), ctx.details.thickness, ctx.fc, angle, mesh.planes,
                                                       mesh.plane_spacing) for bar, angle in angles}
    reinforced = {bar: result.satisfied is True for bar, result in results.items() if bar >= 0}
    governing = next((r for r in results.values() if r.satisfied is not True), next(iter(results.values())))
    if governing.satisfied is None:
        return Check(DISTRIBUTED, Status.BLOCKED, (blocked("; ".join(governing.reasons)),), clause=governing.clause,
                     values=governing.values), reinforced
    failed = [bar for bar, ok in reinforced.items() if not ok]
    status = Status.FAIL if required and any(bar in needing for bar in failed) else Status.PASS
    notes = ["; ".join(governing.reasons), restrained_text]
    if failed:
        notes.append(f"Bielas con βs reducido: {', '.join(str(b) for b in failed)}")
    return Check(DISTRIBUTED, status, clause=f"{governing.clause}; {cited}" if cited else governing.clause, values=governing.values,
                 note=". ".join(n for n in notes if n)), reinforced


# --- Bielas ---


@dataclass(frozen=True)
class _End:
    node: int
    fce: float
    width: float  # ws con placa; en un nudo interior, el ancho de su cara (D-193)


def strut_beta(code: StrutAndTie, lam: float, role: str, reinforced: bool) -> float | None:
    """βs del perfil por el papel de la biela y su refuerzo distribuido (None si el papel no existe en el perfil).
    Compartida con las verificaciones 3D (F7b)."""
    category = code.strut_category(role, reinforced)
    return code.strut_coefficient(category, lam) if category else None


def _strut_beta(ctx: _Context, role: tuple[str, bool], reinforced: bool) -> float | None:
    return strut_beta(ctx.code, ctx.lam, role[0], reinforced)


def _strut_ends(ctx: _Context, member: Member, k: int, fce_strut: float, beta_s: float) -> list[_End]:
    """Los dos extremos de la biela en la combinación k: fce del extremo y su ancho (ws con placa; en un nudo interior,
    el ancho de su cara, D-193)."""
    ends = []
    for node in member.nodes:
        zone = ctx.zone_of(node)
        kind = ctx.kinds[k].get(node, "CCC")
        fce = fce_strut if zone is None else ctx.code.strut_effective_strength(ctx.fc, beta_s, zone.beta_c)
        if not ctx.code.distributed_required():  # NSR C-A.3.1: la menor entre la del puntal y la del nodo
            fce = min(fce, _node_fce(ctx, zone, kind if zone is None else _zone_kind(ctx, zone, k)))
        if zone is not None:
            width = next(face.width for face in _faces(ctx, zone, k)[0] if face.member is not None and face.member.bar == member.bar)
        else:
            width = next(face.width for face in _shape(ctx, node, k).faces if face.key == member.bar)
        ends.append(_End(node, fce, width))
    return ends


def _strut(ctx: _Context, member: Member, role: tuple[str, bool], reinforced: bool) -> Check:
    """Fus ≤ φ·Fns en cada extremo y combinación (la que gobierna en el Check)."""
    name, label = STRUT, f"barra {member.bar}"
    beta_s = ctx.beta_s.get(member.bar)
    clause = "; ".join(ctx.clauses[key] for key in ("strut_nominal", "strut_strength", "strut_coefficient", "strut_width"))
    if beta_s is None:
        return Check(name, Status.BLOCKED, (blocked(f"El papel de biela «{role[0]}» no existe en {ctx.basis.profile.id}"),),
                     clause=clause, member=label)
    fce_strut = ctx.code.strut_effective_strength(ctx.fc, beta_s, 1.0)
    t = ctx.details.thickness
    worst: tuple[float, int, _End, float] | None = None
    widths: dict[int, float] = {}
    for k, force in enumerate(member.forces):
        if force >= 0 or not ctx.works(force):
            continue
        for end in _strut_ends(ctx, member, k, fce_strut, beta_s):
            widths[end.node] = max(widths.get(end.node, 0.0), end.width)
            ratio = -force / (ctx.phi * ctx.code.strut_nominal_strength(end.fce, end.width * t)) if end.width > 0 else math.inf
            if worst is None or ratio > worst[0]:
                worst = (ratio, k, end, -force)
    if worst is None:
        return Check(name, Status.PASS, clause=clause, member=label, note="No trabaja a compresión")
    ratio, k, end, force = worst
    required = force / (ctx.phi * end.fce * t)
    values = (("beta s", beta_s), ("fce", end.fce), ("w req", required), *((f"ws nudo {n}", w) for n, w in sorted(widths.items())))
    notes = []
    if role[1]:
        notes.append("Biela clasificada como de borde automaticamente; verificar")
    status = Status.FAIL if ratio > 1 + 1e-9 else Status.PASS
    if status == Status.FAIL and role[0] == INTERIOR and not reinforced:
        notes.append(f"Con el βs reducido no alcanza: {_EXITS}")
    capacity = force / ratio if 0 < ratio < math.inf else None
    return Check(name, status, clause=clause, member=label, case=str(k), demand=force, capacity=capacity, unit="N",
                 values=values, note="; ".join(notes))


# --- Nudos ---


def _zone_check(ctx: _Context, zone: _Zone) -> Check:
    """Cada cara de la zona frente a φ·fce del nudo, por combinación; R y l req de la placa en la que gobierna."""
    clause_keys = ["node_strength", "node_coefficient", "node_area", "strut_width", "confinement"]
    worst: tuple[float, int, float, float, float] | None = None
    has_tie = False
    for k in range(len(ctx.loads)):
        faces, bearing, fce = _faces(ctx, zone, k)
        has_tie = has_tie or any(face.member is not None and face.force > 0 and face.member.forces[k] > 0 for face in faces)
        stresses = [face.force / (face.width * (zone.depth if face.member is None else ctx.details.thickness))
                    for face in faces if face.width > 0]
        ratio = max(stresses, default=0.0) / (ctx.phi * fce)
        if worst is None or ratio > worst[0]:
            worst = (ratio, k, fce, bearing, max(stresses, default=0.0))
    if has_tie:
        clause_keys.append("tie_width")
    clause = "; ".join(ctx.clauses[key] for key in clause_keys)
    assert worst is not None
    ratio, k, fce, bearing, stress = worst
    values = (("fce", fce), ("beta c", zone.beta_c), ("A1", zone.a1), ("A2", zone.a2), ("R placa", bearing),
              ("l req", bearing / (ctx.phi * fce * zone.depth)))
    return Check(NODE, Status.FAIL if ratio > 1 else Status.PASS, clause=clause, member=zone.label, case=str(k), demand=stress,
                 capacity=ctx.phi * fce, unit="MPa", values=values)


@dataclass(frozen=True)
class _NodeFace:
    """Una cara de un nudo: la barra (−1: la carga o reacción), su dirección hacia afuera del nudo, el ancho que exige su
    fuerza, el que se usa (en un tirante, el wt del refuerzo si es mayor) y la distancia impuesta (cara sobre el borde)."""

    key: int
    direction: Point
    required: float
    width: float
    fixed: float | None = None


@dataclass(frozen=True)
class _Shape:
    """La zona de un nudo en una combinación: sus caras, sus distancias, sus segmentos, el polígono y los anchos de las
    caras internas de la subdivisión de Wight."""

    faces: tuple[_NodeFace, ...]
    distances: tuple[float, ...]
    segments: tuple[tuple[Point, Point], ...]
    polygon: tuple[Point, ...]
    internal: tuple[float, ...] = ()


def _strut_fce(ctx: _Context, member: Member) -> float:
    beta_s = ctx.beta_s.get(member.bar)
    return math.inf if beta_s is None else ctx.code.strut_effective_strength(ctx.fc, beta_s, 1.0)


def _net(entries: list[tuple[Member, Point, float]], member: Member, direction: Point, force: float) -> float:
    """La fuerza de la cara: si otro tirante sigue en línea recta por el nudo, la diferencia (la zona nodal desarrolla la
    diferencia entre los tirantes de uno y otro lado, NSR C-A.4.3.1; MNL-17 E2, Step 12). Una biela que sigue de largo
    pasa con su fuerza completa."""
    for other, u, f in entries:
        if other.bar != member.bar and force > 0 and f > 0 and direction[0] * u[0] + direction[1] * u[1] < 0 \
                and nodal.acute_angle(direction, u) < _COLLINEAR:
            return abs(abs(force) - abs(f))
    return abs(force)


def _interior_faces(ctx: _Context, node: int, k: int) -> list[_NodeFace]:
    """Las caras de un nudo sin placa en la combinación k (D-193, decisión 1): wi = Fi/(φ·fce,i·t), con fce,i la menor
    entre la de la biela y la del nudo (βc = 1); el tirante con su wt si es mayor; la carga o reacción, con la del nudo y
    apoyada en el borde si este queda al alcance de la zona (decisión 4)."""
    point, t = ctx.point(node), ctx.details.thickness
    fce_node = _node_fce(ctx, None, ctx.kinds[k].get(node, "CCC"))
    entries = [(m, _away(ctx, m, node), m.forces[k]) for m in ctx.layout.members
               if node in m.nodes and ctx.works(m.forces[k]) and not _internal(ctx, m)]
    faces = []
    for member, u, force in entries:
        fce = min(_strut_fce(ctx, member), fce_node) if force < 0 else fce_node
        required = _net(entries, member, u, force) / (ctx.phi * fce * t)
        bars = ctx.details.ties.get(member.bar) if force > 0 else None
        faces.append(_NodeFace(member.bar, u, required, max(required, 2 * bars.centroid_depth) if bars else required))
    fx, fy = _external(ctx.layout, ctx.loads, k, node)
    magnitude = math.hypot(fx, fy)
    if magnitude > _ZERO * ctx.largest:
        u = (-fx / magnitude, -fy / magnitude)
        required = magnitude / (ctx.phi * fce_node * t)
        reach = max((face.width for face in faces), default=required)
        gap = ray_exit(point, u, ctx.polygons)
        faces.append(_NodeFace(-1, u, required, required, gap if gap <= reach else None))
    return faces


def _shape(ctx: _Context, node: int, k: int) -> _Shape:
    """La zona de un nudo sin placa en la combinación k (decisiones 2 y 3), con caché."""
    key = (node, k)
    if key in ctx.cache:
        return ctx.cache[key]
    point = ctx.point(node)
    faces = _interior_faces(ctx, node, k)
    distances = nodal.face_distances([f.direction for f in faces], [f.width for f in faces], [f.fixed for f in faces])
    segments = tuple(nodal.face_segment(point, f.direction, f.width, d) for f, d in zip(faces, distances, strict=True))
    fx, fy = _external(ctx.layout, ctx.loads, k, node)
    vectors = [(m.forces[k] * u[0], m.forces[k] * u[1]) for m in ctx.layout.members if node in m.nodes and not _internal(ctx, m)
               for u in (_away(ctx, m, node),)] + [(fx, fy)]
    fce_node = _node_fce(ctx, None, ctx.kinds[k].get(node, "CCC"))
    internal = tuple(math.hypot(*r) / (ctx.phi * fce_node * ctx.details.thickness) for r in nodal.resultants(vectors))
    shape = _Shape(tuple(faces), tuple(distances), segments, nodal.nodal_polygon(point, segments), internal)
    ctx.cache[key] = shape
    return shape


def _plate_shape(ctx: _Context, zone: _Zone, k: int) -> tuple[tuple[Point, ...], dict[tuple[int, int], tuple[Point, Point]]]:
    """La zona de una placa en la combinación k: la placa sobre el borde y, en cada nudo, las caras de las barras que
    llegan (ws de las bielas, wt de los tirantes) a la distancia que evita cruzarse con la placa y entre ellas. Devuelve
    el polígono y el segmento de cada cara por (nudo, barra)."""
    widths = {face.member.bar: face.width for face in _faces(ctx, zone, k)[0] if face.member is not None}
    xs = [ctx.point(n)[0] for n in zone.nodes]
    ys = [ctx.point(n)[1] for n in zone.nodes]
    center = (sum(xs) / len(xs), sum(ys) / len(ys))
    outward = (-zone.normal[0], -zone.normal[1])
    gap = ray_exit(center, outward, ctx.polygons)
    surface = (center[0] + gap * outward[0], center[1] + gap * outward[1])
    points: list[Point] = list(nodal.face_segment(surface, outward, zone.plate.length, 0.0))
    segments: dict[tuple[int, int], tuple[Point, Point]] = {}
    for node in zone.nodes:
        point = ctx.point(node)
        members = [(m, _away(ctx, m, node)) for m in ctx.layout.members if node in m.nodes and m.bar in widths and not _internal(ctx, m)]
        directions = [u for _, u in members] + [outward]
        sizes = [widths[m.bar] for m, _ in members] + [zone.plate.length]
        fixed: list[float | None] = [None] * len(members) + [ray_exit(point, outward, ctx.polygons)]
        distances = nodal.face_distances(directions, sizes, fixed)
        for (member, u), width, distance in zip(members, sizes, distances, strict=False):
            segments[(node, member.bar)] = nodal.face_segment(point, u, width, distance)
            points.extend(segments[(node, member.bar)])
        points.append(point)
    return convex_hull(tuple(points)), segments


@dataclass(frozen=True)
class _Envelope:
    """La zona de un nudo (o de su placa) con todas las combinaciones: el polígono y, por barra, el segmento de su cara
    más ancha."""

    polygon: tuple[Point, ...]
    faces: dict[int, tuple[Point, Point]]


def _envelope(ctx: _Context, node: int) -> _Envelope:
    zone = ctx.zone_of(node)
    point = ctx.point(node)
    points: list[Point] = [point]
    widest: dict[int, tuple[Point, Point]] = {}

    def keep(bar: int, segment: tuple[Point, Point]) -> None:
        if bar >= 0 and (bar not in widest or math.dist(*segment) > math.dist(*widest[bar])):
            widest[bar] = segment

    for k in range(len(ctx.loads)):
        if zone is not None:
            polygon, segments = _plate_shape(ctx, zone, k)
            points.extend(polygon)
            for (owner, bar), segment in segments.items():
                if owner == node:
                    keep(bar, segment)
            continue
        shape = _shape(ctx, node, k)
        points.extend(shape.polygon)
        for face, segment in zip(shape.faces, shape.segments, strict=True):
            keep(face.key, segment)
    return _Envelope(convex_hull(tuple(points)), widest)


def _inside(ctx: _Context, polygon: tuple[Point, ...]) -> bool:
    """Si el polígono queda dentro del dominio (sus vértices y sus lados), con la tolerancia de cabida."""
    if not all(ctx.domain.contains_point(p, _FIT) for p in polygon):
        return False
    return all(ctx.domain.contains_segment(a, polygon[(i + 1) % len(polygon)], _FIT) for i, a in enumerate(polygon))


def _overlaps(first: tuple[Point, ...], second: tuple[Point, ...]) -> bool:
    return len(first) >= 3 and len(second) >= 3 and separation(first, second) < -_FIT  # noqa: PLR2004


def _interior_nodes(ctx: _Context) -> list[Check]:
    """Los nudos sin placa (solos o en grupos de subnudos, D-193): cada cara con el ancho que exige su barra, la zona
    nodal construida con ellas y su cabida: dentro del dominio y sin superponerse con las zonas de otros nudos."""
    nodes = sorted({n for m in ctx.layout.members for n in m.nodes})
    envelopes = {node: _envelope(ctx, node) for node in nodes}
    done: set[int] = set()
    out = []
    for node in nodes:
        if ctx.zone_of(node) is not None or node in done:
            continue
        group = sorted(ctx.group_of(node))
        done.update(group)
        values: list[tuple[str, float]] = []
        problems = []
        for member_node in group:
            values += _face_values(ctx, member_node, len(group) > 1)
            if not _inside(ctx, envelopes[member_node].polygon):
                problems.append(f"la zona del nudo {member_node} sale del dominio")
            for other in nodes:
                if other not in ctx.group_of(member_node) and _overlaps(envelopes[member_node].polygon, envelopes[other].polygon):
                    problems.append(f"la zona del nudo {member_node} se superpone con la del nudo {other}")
        label = f"nudo {group[0]}" if len(group) == 1 else "nudos " + ", ".join(str(n) for n in group)
        clause = "; ".join((ctx.clauses["node_strength"], ctx.clauses["node_coefficient"], ctx.clauses["node_area"],
                            "Wight 9.ª ed. 17.6 (nudos hidrostáticos, subdivisión)"))
        out.append(Check(NODE, Status.FAIL if problems else Status.PASS, clause=clause, member=label, values=tuple(values),
                         note="; ".join(dict.fromkeys(problems))))
    return out


def _face_values(ctx: _Context, node: int, grouped: bool) -> list[tuple[str, float]]:
    """Los anchos exigidos de las caras del nudo (el mayor entre combinaciones) y los de sus caras internas."""
    required: dict[int, float] = {}
    internal = 0.0
    for k in range(len(ctx.loads)):
        shape = _shape(ctx, node, k)
        for face in shape.faces:
            required[face.key] = max(required.get(face.key, 0.0), face.required)
        internal = max([internal, *shape.internal])
    values = [(f"w barra {key}", width) for key, width in sorted(required.items()) if key >= 0]
    if -1 in required:
        values.append((f"w carga nudo {node}" if grouped else "w carga", required[-1]))
    if internal > 0:
        values.append((f"w interna nudo {node}" if grouped else "w interna", internal))
    return values


def _fits(ctx: _Context) -> list[Check]:
    """La cabida de cada biela (el trapecio entre las caras de sus extremos: dentro del dominio, sin superponerse con
    otra biela que no comparta un nudo ni con zonas ajenas, 23.2.6 / C-A.2.4) y de cada tirante (dentro del dominio;
    puede cruzar bielas, 23.2.5 / C-A.2.4). La botella (bef = a + ℓ/6) que no cabe es solo una nota (decisión del
    usuario)."""
    nodes = sorted({n for m in ctx.layout.members for n in m.nodes})
    envelopes = {node: _envelope(ctx, node) for node in nodes}
    bands: dict[int, tuple[Member, tuple[Point, ...], tuple[Point, ...]]] = {}
    for member in ctx.layout.members:
        if _internal(ctx, member):
            continue
        a, b = member.nodes
        if member.bar not in envelopes[a].faces or member.bar not in envelopes[b].faces:
            continue
        start, end = envelopes[a].faces[member.bar], envelopes[b].faces[member.bar]
        bands[member.bar] = (member, nodal.strut_band(start, end), nodal.bottle_band(start, end))
    out = []
    for bar, (member, band, bottle) in bands.items():
        strut = member.kind in {"strut", "mixed"}
        problems = [] if _inside(ctx, band) else ["la banda sale del dominio"]
        if strut:
            ends = ctx.group_of(member.nodes[0]) | ctx.group_of(member.nodes[1])
            for other, (other_member, other_band, _) in bands.items():
                shared = ends & (ctx.group_of(other_member.nodes[0]) | ctx.group_of(other_member.nodes[1]))
                if other != bar and other_member.kind in {"strut", "mixed"} and not shared and _overlaps(band, other_band):
                    problems.append(f"se superpone con la biela {other}")
            problems += [f"se superpone con la zona del nudo {n}" for n in nodes if n not in ends and _overlaps(band, envelopes[n].polygon)]
        notes = list(dict.fromkeys(problems))
        if strut and not _inside(ctx, bottle):
            notes.append("la botella (bef = a + ℓ/6, Wight Ec. 17-2) no cabe: menos expansión transversal")
        clause = (f"{ctx.clauses['crossings']}; 23.2.2" if ctx.clauses["crossings"].startswith("23") else ctx.clauses["crossings"])
        out.append(Check(STRUT_FIT if strut else TIE_FIT, Status.FAIL if problems else Status.PASS, clause=clause,
                         member=f"barra {bar}", note="; ".join(notes)))
    return out


# --- Tirantes ---


@dataclass(frozen=True)
class TieArea:
    """El Check del área de un tirante y, si su refuerzo está declarado y en el catálogo, lo que su anclaje necesita."""

    check: Check
    member: Member
    combination: int
    bars: TieBars | None = None
    spec: RebarSpec | None = None


def tie_areas(basis: Basis, layout: LayoutResult, ties: Mapping[int, TieBars]) -> list[TieArea]:
    """As colocado (el de todos sus grupos, D-213) ≥ Ats,req de F5a (tie_requirements, φ y fy del perfil) en cada tirante;
    INCOMPLETE sin refuerzo declarado o con una barra fuera del catálogo. Compartida con las verificaciones 3D (F7b)."""
    clause = basis.profile.strut_and_tie.clauses()["tie_strength"]
    materials = basis.materials
    demands = tie_requirements(layout, lp_stresses(basis.profile, materials.fc, materials.fy)).ties
    members = {m.bar: m for m in layout.members}
    out = []
    for demand in demands:
        member = members[demand.bar]
        bars = ties.get(demand.bar)
        label = f"barra {demand.bar}"
        groups = (bars, *bars.extra) if bars is not None else ()
        specs = [spec_of(basis, group.designation) for group in groups]
        if bars is None or None in specs:
            text = "Refuerzo del tirante no declarado" if bars is None else f"La barra {bars.designation} no está en el catálogo"
            out.append(TieArea(Check(TIE_AREA, Status.INCOMPLETE, (incomplete(text),), clause=clause, member=label), member,
                               demand.combination))
            continue
        provided = sum(group.count * spec.area_mm2 for group, spec in zip(groups, specs, strict=True) if spec is not None)
        check = Check(TIE_AREA, Status.PASS if provided >= demand.area else Status.FAIL, clause=clause, member=label,
                      case=str(demand.combination), demand=demand.area, capacity=provided, unit="mm2")
        out.append(TieArea(check, member, demand.combination, bars, specs[0]))
    return out


def _ties(ctx: _Context) -> list[Check]:
    out = []
    for tie in tie_areas(ctx.basis, ctx.layout, ctx.details.ties):
        out.append(tie.check)
        if tie.bars is not None and tie.spec is not None:
            out += [_anchorage(ctx, tie.member, node, tie.bars, tie.spec, tie.combination) for node in tie.member.nodes
                    if _ends_at(ctx, tie.member, node, tie.combination)]
    return out


def _ends_at(ctx: _Context, member: Member, node: int, k: int) -> bool:
    """El tirante termina en el nudo si es un extremo de su cadena (D-196: en los nudos intermedios la barra es continua y
    no se revisa anclaje); sin cadenas declaradas, si ningún otro tirante sigue en línea recta desde allí (10⁻³ rad) en la
    combinación k."""
    chain = next((chain for chain in ctx.details.chains if member.bar in chain.bars), None)
    if chain is not None:
        return node in {chain.nodes[0], chain.nodes[-1]}
    direction = _away(ctx, member, node)
    for other in ctx.layout.members:
        if other.bar == member.bar or node not in other.nodes or other.forces[k] <= 0:
            continue
        if nodal.acute_angle(direction, _away(ctx, other, node)) < _COLLINEAR:
            return False
    return True


def _anchorage(ctx: _Context, member: Member, node: int, bars: TieBars, spec: RebarSpec, k: int) -> Check:  # noqa: PLR0913, PLR0917
    """Anclaje en un nudo con placa: longitud disponible ℓanc (R23.8.4 / C-RA.4.3) frente a la de desarrollo."""
    label = f"barra {member.bar} nudo {node}"
    clause = f"{ctx.clauses['anchorage']}; {ctx.clauses['anchorage_length']}"
    zone = ctx.zone_of(node)
    away = _away(ctx, member, node)
    outward = (-away[0], -away[1])
    end = ray_exit(ctx.point(node), outward, ctx.polygons) - bars.cover
    wt = 2 * bars.centroid_depth
    if zone is None:  # nudo interior (D-193): hasta donde el eje sale de la zona nodal extendida
        available = end + _extended_reach(ctx, member, node, away)
    else:
        angles = [nodal.acute_angle(away, _away(ctx, m, n)) for m, n in _entering(ctx, zone, k) if m.forces[k] < 0]
        available = min((nodal.anchorage_length(end, zone.plate.length, wt, a) for a in angles if a > 0),
                        default=nodal.anchorage_length(end, zone.plate.length, wt, math.pi / 2))
    return anchorage_check(ctx.basis, bars, spec, available, label, clause, k)


def tie_development(basis: Basis, bars: TieBars, spec: RebarSpec) -> DevelopmentLength | StructuredError:
    """La longitud de desarrollo del refuerzo del tirante con su extremo (domain/development.py, con el perfil). La usan la
    verificación del anclaje y la elección del extremo y del diámetro (D-203)."""
    shape, hook_angle = developed_end(bars.end)
    db = spec.diameter_mm
    anchorage = BarAnchorage(db, shape, hook_angle, cb=bars.cover + db / 2, clear_cover=bars.cover,
                             clear_spacing=bars.clear_spacing, side_cover=bars.cover, extension_cover=bars.cover)
    return required_length(basis.profile, basis.materials, anchorage, basis.seismic_level)


ANCHOR_EXITS = ("aumentar el largo del elemento más allá del nudo, aumentar la altura o permitir barras de menor diámetro "
                "(el extremo y el diámetro se eligen solos: recto, gancho de 90°, gancho de 180° y luego diámetros menores, "
                "D-203)")


def anchorage_check(basis: Basis, bars: TieBars, spec: RebarSpec, available: float, label: str, clause: str,  # noqa: PLR0913, PLR0917
                    k: int) -> Check:
    """La longitud disponible frente a la de desarrollo del refuerzo del tirante. Compartida con las verificaciones 3D
    (F7b); si falla, la nota lleva las salidas (D-203)."""
    check = development_check(TIE_ANCHOR, tie_development(basis, bars, spec), available)
    if check.status is Status.FAIL:
        check = replace(check, note="; ".join(filter(None, (check.note, f"No alcanza: {ANCHOR_EXITS}"))))
    return replace(check, member=label, case=str(k), clause=f"{clause}; {check.clause}" if check.clause else clause)


def _extended_reach(ctx: _Context, member: Member, node: int, away: Point) -> float:
    """El tramo del eje del tirante, hacia el vano, dentro de la zona nodal extendida: la zona del nudo unida a las bandas
    de las bielas que llegan a él (R23.8.4 / C-RA.4.3; D-193, decisión 8)."""
    envelope = _envelope(ctx, node)
    polygons = [envelope.polygon]
    for other in ctx.layout.members:
        if other.bar == member.bar or node not in other.nodes or other.kind not in {"strut", "mixed"} or _internal(ctx, other):
            continue
        far = other.nodes[1] if other.nodes[0] == node else other.nodes[0]
        far_faces = _envelope(ctx, far).faces
        if other.bar in envelope.faces and other.bar in far_faces:
            polygons.append(nodal.strut_band(envelope.faces[other.bar], far_faces[other.bar]))
    return nodal.axis_extent(ctx.point(node), away, polygons)


# --- Ángulos ---


def _angles(ctx: _Context) -> list[Check]:
    """El menor ángulo entre una biela y un tirante que llegan al mismo nudo, en cualquier combinación."""
    limit = ctx.code.min_strut_tie_angle()
    out = []
    for node in sorted({n for m in ctx.layout.members for n in m.nodes}):
        smallest: tuple[float, int] | None = None
        at = [m for m in ctx.layout.members if node in m.nodes]
        for k in range(len(ctx.loads)):
            struts = [_away(ctx, m, node) for m in at if m.forces[k] < 0 and ctx.works(m.forces[k])]
            ties = [_away(ctx, m, node) for m in at if m.forces[k] > 0 and ctx.works(m.forces[k])]
            for s in struts:
                for t in ties:
                    angle = math.degrees(nodal.acute_angle(s, t))
                    if smallest is None or angle < smallest[0]:
                        smallest = (angle, k)
        if smallest is None:
            continue
        angle, k = smallest
        out.append(Check(ANGLE, Status.FAIL if angle < limit - 1e-9 else Status.PASS, clause=ctx.clauses["angle"],
                         member=f"nudo {node}", case=str(k), demand=limit, capacity=angle, unit="deg", values=(("theta min", angle),)))
    return out

