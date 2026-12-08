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
from collections.abc import Sequence
from dataclasses import dataclass, replace

from structurelab_rc.codes.registry import StrutAndTie
from structurelab_rc.domain.basis import Basis
from structurelab_rc.domain.check import Check
from structurelab_rc.domain.development import BarAnchorage, developed_end, development_check, required_length
from structurelab_rc.domain.shear_strength import concrete_lambda
from structurelab_rc.domain.status import Status
from structurelab_rc.domain.strut_and_tie.classification import INTERIOR, node_kinds, strut_roles
from structurelab_rc.domain.strut_and_tie.details import RESTRAINT_CASES, Plate, StmDetails, TieBars
from structurelab_rc.domain.strut_and_tie.strengths import lp_stresses, tie_requirements
from structurelab_rc.errors import StructuredError, blocked, incomplete
from structurelab_rc.mechanics.polygon import Point, frustum_base, ray_exit
from structurelab_rc.mechanics.stm import nodal
from structurelab_rc.mechanics.stm.domain import Domain
from structurelab_rc.mechanics.stm.layout import SINGLE_AREA, LayoutResult, Member
from structurelab_rc.model.catalog import RebarSpec

MODEL, STRUT, NODE, TIE_AREA, TIE_ANCHOR = "Bielas y tirantes", "Biela", "Nudo", "Tirante: area", "Tirante: anclaje"
ANGLE, DISTRIBUTED = "Angulo biela-tirante", "Refuerzo distribuido"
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

    @property
    def phi(self) -> float:
        return self.code.strength_reduction()

    @property
    def fc(self) -> float:
        return self.basis.materials.fc

    def zone_of(self, node: int) -> _Zone | None:
        return next((zone for zone in self.zones if node in zone.nodes), None)

    def point(self, node: int) -> Point:
        x, y = self.layout.nodes[node][:2]
        return (x, y)

    def works(self, force: float) -> bool:
        return abs(force) > _ZERO * self.largest


def stm_checks(basis: Basis, layout: LayoutResult, domain: Domain, loads: Sequence[Sequence[float]],
               details: StmDetails) -> tuple[Check, ...]:
    """Las verificaciones de F5b-1 del layout con la geometría de details (D-192)."""
    code = basis.profile.strut_and_tie
    clauses = code.clauses()
    if layout.formulation == SINGLE_AREA:
        return (Check(MODEL, Status.BLOCKED, (blocked("single_area solo valida contra lo publicado; el diseño usa two_areas (D-187)"),)),)
    if code.seismic_scope(basis.seismic_level):
        error = blocked(f"Bielas y tirantes en el sistema sismorresistente ({clauses['seismic']}) no implementado")
        return (Check(MODEL, Status.BLOCKED, (error,), clause=clauses["seismic"]),)
    lam = concrete_lambda(basis.profile, basis.materials)
    if isinstance(lam, StructuredError):
        return (Check(MODEL, Status.BLOCKED, (lam,)),)
    polygons = (domain.outline, *domain.openings)
    zones = tuple(_zone(plate, layout, polygons, details, code) for plate in details.plates)
    largest = max((abs(f) for member in layout.members for f in member.forces), default=0.0)
    pulling = _pulling(layout, loads, zones)
    ctx = _Context(basis, code, clauses, lam, layout, loads, details, polygons, zones, node_kinds(layout, loads, pulling), largest)
    roles = strut_roles(layout, domain, details)
    distributed, reinforced = _distributed(ctx, roles)
    checks = [distributed]
    checks += [_strut(ctx, member, roles[member.bar], reinforced.get(member.bar, False)) for member in layout.members
               if member.bar in roles and not _internal(ctx, member)]
    checks += [_zone_check(ctx, zone) for zone in zones]
    checks += _interior_nodes(ctx)
    checks += _ties(ctx)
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
    """Una barra con los dos extremos en la misma placa es interna a esa zona nodal."""
    zone = ctx.zone_of(member.nodes[0])
    return zone is not None and member.nodes[1] in zone.nodes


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


def _spec(ctx: _Context, designation: str) -> RebarSpec | None:
    return next((spec for spec in ctx.basis.bars if spec.designation == designation), None)


def _strut_angle(ctx: _Context, member: Member) -> float:
    (x0, y0), (x1, y1) = ctx.point(member.nodes[0]), ctx.point(member.nodes[1])
    return math.atan2(y1 - y0, x1 - x0)


def _restraints(ctx: _Context, interior: list[Member]) -> tuple[dict[int, str | None], list[str]]:
    """El caso de restricción lateral (ACI 23.5.3 (a), (b) o (c)) de cada biela interior: el declarado para la biela o,
    si no, el del elemento; y los casos declarados que no existen."""
    declared = [ctx.details.restraint, *ctx.details.restrained_struts.values()]
    invalid = sorted({case for case in declared if case is not None and case not in RESTRAINT_CASES})
    return {m.bar: ctx.details.restrained_struts.get(m.bar, ctx.details.restraint) for m in interior}, invalid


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
    width: float | None  # ws con placa; None en un nudo interior


def _strut_ends(ctx: _Context, member: Member, k: int, fce_strut: float, beta_s: float) -> list[_End]:
    ends = []
    for node in member.nodes:
        zone = ctx.zone_of(node)
        kind = ctx.kinds[k].get(node, "CCC")
        fce = fce_strut if zone is None else ctx.code.strut_effective_strength(ctx.fc, beta_s, zone.beta_c)
        if not ctx.code.distributed_required():  # NSR C-A.3.1: la menor entre la del puntal y la del nodo
            fce = min(fce, _node_fce(ctx, zone, kind if zone is None else _zone_kind(ctx, zone, k)))
        width = None
        if zone is not None:
            width = next(face.width for face in _faces(ctx, zone, k)[0] if face.member is not None and face.member.bar == member.bar)
        ends.append(_End(node, fce, width))
    return ends


def _strut(ctx: _Context, member: Member, role: tuple[str, bool], reinforced: bool) -> Check:
    """Fus ≤ φ·Fns en cada extremo y combinación (la que gobierna en el Check)."""
    name, label = STRUT, f"barra {member.bar}"
    category = ctx.code.strut_category(role[0], reinforced)
    beta_s = ctx.code.strut_coefficient(category, ctx.lam) if category else None
    clause = "; ".join(ctx.clauses[key] for key in ("strut_nominal", "strut_strength", "strut_coefficient", "strut_width"))
    if beta_s is None:
        return Check(name, Status.BLOCKED, (blocked(f"El papel de biela «{role[0]}» no existe en {ctx.basis.profile.id}"),),
                     clause=clause, member=label)
    fce_strut = ctx.code.strut_effective_strength(ctx.fc, beta_s, 1.0)
    t = ctx.details.thickness
    worst: tuple[float, int, _End, float] | None = None
    widths: dict[int, float] = {}
    pending = False
    for k, force in enumerate(member.forces):
        if force >= 0 or not ctx.works(force):
            continue
        for end in _strut_ends(ctx, member, k, fce_strut, beta_s):
            if end.width is None:
                pending = True
                ratio = 0.0
            else:
                widths[end.node] = end.width
                ratio = -force / (ctx.phi * ctx.code.strut_nominal_strength(end.fce, end.width * t))
            if worst is None or ratio > worst[0] or (worst[0] == 0.0 and end.width is None):
                worst = (ratio, k, end, -force)
    if worst is None:
        return Check(name, Status.PASS, clause=clause, member=label, note="No trabaja a compresión")
    ratio, k, end, force = worst
    required = force / (ctx.phi * end.fce * t)
    values = (("beta s", beta_s), ("fce", end.fce), ("w req", required), *((f"ws nudo {n}", w) for n, w in sorted(widths.items())))
    notes = []
    if role[1]:
        notes.append("Biela clasificada como de borde automaticamente; verificar")
    status = Status.FAIL if ratio > 1 else Status.PASS
    errors: tuple[StructuredError, ...] = ()
    if status == Status.FAIL and role[0] == INTERIOR and not reinforced:
        notes.append(f"Con el βs reducido no alcanza: {_EXITS}")
    if status == Status.PASS and pending:
        status = Status.INCOMPLETE
        errors = (incomplete("Extremo en un nudo interior sin placa: la geometría del nudo queda pendiente (F5b-2)"),)
    capacity = force / ratio if ratio > 0 else None
    return Check(name, status, errors, clause=clause, member=label, case=str(k), demand=force, capacity=capacity, unit="N",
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


def _interior_nodes(ctx: _Context) -> list[Check]:
    """Los nudos sin placa: INCOMPLETE con el ancho requerido de cada cara (F5b-2)."""
    t = ctx.details.thickness
    out = []
    for node in sorted({n for m in ctx.layout.members for n in m.nodes}):
        if ctx.zone_of(node) is not None:
            continue
        values = []
        for member in ctx.layout.members:
            if node not in member.nodes:
                continue
            widths = [abs(f) / (ctx.phi * _node_fce(ctx, None, ctx.kinds[k].get(node, "CCC")) * t)
                      for k, f in enumerate(member.forces) if ctx.works(f)]
            if widths:
                values.append((f"w req barra {member.bar}", max(widths)))
        error = incomplete("Nudo interior sin placa: la geometría de la zona nodal queda pendiente (F5b-2)")
        out.append(Check(NODE, Status.INCOMPLETE, (error,), clause=ctx.clauses["node_strength"], member=f"nudo {node}",
                         values=tuple(values)))
    return out


# --- Tirantes ---


def _ties(ctx: _Context) -> list[Check]:
    materials = ctx.basis.materials
    demands = tie_requirements(ctx.layout, lp_stresses(ctx.basis.profile, materials.fc, materials.fy)).ties
    members = {m.bar: m for m in ctx.layout.members}
    out = []
    for demand in demands:
        member = members[demand.bar]
        bars = ctx.details.ties.get(demand.bar)
        label = f"barra {demand.bar}"
        spec = _spec(ctx, bars.designation) if bars else None
        if bars is None or spec is None:
            text = "Refuerzo del tirante no declarado" if bars is None else f"La barra {bars.designation} no está en el catálogo"
            out.append(Check(TIE_AREA, Status.INCOMPLETE, (incomplete(text),), clause=ctx.clauses["tie_strength"], member=label))
            continue
        provided = bars.count * spec.area_mm2
        out.append(Check(TIE_AREA, Status.PASS if provided >= demand.area else Status.FAIL, clause=ctx.clauses["tie_strength"],
                         member=label, case=str(demand.combination), demand=demand.area, capacity=provided, unit="mm2"))
        out += [_anchorage(ctx, member, node, bars, spec, demand.combination) for node in member.nodes
                if _ends_at(ctx, member, node, demand.combination)]
    return out


def _ends_at(ctx: _Context, member: Member, node: int, k: int) -> bool:
    """El tirante termina en el nudo si ningún otro tirante sigue en línea recta desde allí."""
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
    if zone is None:
        error = incomplete("Anclaje en un nudo interior sin placa: queda pendiente con su geometría (F5b-2)")
        return Check(TIE_ANCHOR, Status.INCOMPLETE, (error,), clause=clause, member=label)
    away = _away(ctx, member, node)
    outward = (-away[0], -away[1])
    end = ray_exit(ctx.point(node), outward, ctx.polygons) - bars.cover
    wt = 2 * bars.centroid_depth
    angles = [nodal.acute_angle(away, _away(ctx, m, n)) for m, n in _entering(ctx, zone, k) if m.forces[k] < 0]
    available = min((nodal.anchorage_length(end, zone.plate.length, wt, a) for a in angles if a > 0),
                    default=nodal.anchorage_length(end, zone.plate.length, wt, math.pi / 2))
    shape, hook_angle = developed_end(bars.end)
    db = spec.diameter_mm
    anchorage = BarAnchorage(db, shape, hook_angle, cb=bars.cover + db / 2, clear_cover=bars.cover,
                             clear_spacing=bars.clear_spacing, side_cover=bars.cover, extension_cover=bars.cover)
    required = required_length(ctx.basis.profile, ctx.basis.materials, anchorage, ctx.basis.seismic_level)
    check = development_check(TIE_ANCHOR, required, available)
    return replace(check, member=label, case=str(k), clause=f"{clause}; {check.clause}" if check.clause else clause)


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

