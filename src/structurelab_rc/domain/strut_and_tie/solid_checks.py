"""Verificaciones del modelo de bielas y tirantes en 3D (fase F7b, D-199), en los dos perfiles, para un layout en un
prisma (F7a, D-198) con placas en sus caras horizontales. Lo normativo (φ, 0.85, βs, βn, βc, el ángulo mínimo y los
límites de fy) viene de codes/<perfil>/strut_and_tie.py y development.py; lo que no depende de la dimensión (área y
anclaje de los tirantes, casos de restricción, βs por papel) se comparte con checks.py.

- Hipótesis del módulo (la norma no fija la forma; ACI 23.2.2 solo exige una geometría coherente): bielas de sección
  cuadrada (como supone MNL-17, E5) y zonas nodales sin placa como el cubo equivalente a su cara mayor.
- Placa: aplastamiento R ≤ φ·fce,n·A (ACI 23.9.1; NSR C-A.5.1) y cada cara de la zona frente a φ·fce,n, con βn por la
  clase del nudo en la combinación y βc (ACI) con A2 del tronco 1:2 dentro del prisma (Tabla 23.4.3(b), 22.8.3.2;
  D-192, decisión 8). La placa se reparte entre las bielas en proporción a la componente normal de su fuerza (Wight 9.ª
  ed., Ej. 17-1; D-192, decisión 6) y cada biela tiene Acs = Ai·sinθ + A_tr·cosθ (R23.2.6b / C-RA.1 con el ancho fuera
  del plano igual al lado de su parte de la placa): A_tr es la cara trasera, wt·√Ai con el tirante anclado (wt de
  R23.8.1 / C-RA.4.2) o, sin tirante, la requerida por la componente paralela, F·cosθ/(φ·fce,n).
- Biela: Fus ≤ φ·Fns en cada extremo (ACI 23.4.1; NSR C-A.3.1, con la menor entre puntal y nodo). Solo es de borde por
  declaración del usuario (en 3D no se clasifica sola). En un nudo sin placa, cada cara con el área que exige su barra,
  Fi/(φ·fce,i) (D-193 sin el espesor).
- Refuerzo distribuido: en ACI una biela interior queda sin malla exigida solo si está restringida: declarada (23.5.3) o por
  23.5.3(b) evaluada aquí, con el concreto a cada lado ≥ la mitad de su ancho en su tramo libre. Los lados son los paralelos al plano
  vertical que contiene la biela (R23.5.1): la holgura se mide horizontal (D-229). Con los pilotes en una fila, la malla de las caras
  laterales (details.mesh) cumple la Tabla 23.5.1(a) y las bielas van con βs = 0.75 (fila (d)); en los demás, las no restringidas
  dan BLOCKED. Sin malla, βs es el reducido.
- Cabida: la biela (cuadrada, de ancho √(F/(φ·fce))) dentro del prisma en su tramo libre y sin superponerse con otra que
  no comparta nudo (23.2.6 / C-A.2.4); el cubo de cada nudo sin placa dentro del prisma y sin superponerse; el eje de cada
  tirante dentro del prisma.
- Tirante: área (F5a) y anclaje con ℓanc = e + ℓb/2 + (wt/2)/tanθ (R23.8.4 / C-RA.4.3), con e hasta la salida del eje por
  el prisma; en un nudo sin placa, hasta el borde de su cubo.
- Ángulo biela–tirante ≥ el mínimo del perfil (ACI 23.2.7; NSR C-A.2.5).
"""

import math
from collections.abc import Iterator, Sequence
from dataclasses import dataclass, field, replace

from structurelab_rc.codes.registry import StrutAndTie
from structurelab_rc.domain.basis import Basis
from structurelab_rc.domain.check import Check
from structurelab_rc.domain.shear_strength import concrete_lambda
from structurelab_rc.domain.status import Status
from structurelab_rc.domain.strut_and_tie.checks import (
    ANGLE,
    DISTRIBUTED,
    MODEL,
    NODE,
    STRUT,
    STRUT_FIT,
    TIE_FIT,
    anchorage_check,
    restraint_cases,
    seismic_stop,
    spec_of,
    strut_beta,
    tie_areas,
)
from structurelab_rc.domain.strut_and_tie.classification import BOUNDARY, INTERIOR, node_kinds
from structurelab_rc.domain.strut_and_tie.details import AreaPlate, DistributedMesh, SolidDetails, TieBars
from structurelab_rc.errors import StructuredError, blocked
from structurelab_rc.mechanics.polygon import frustum_base, ray_exit
from structurelab_rc.mechanics.stm import nodal
from structurelab_rc.mechanics.stm.layout import SINGLE_AREA, LayoutResult, Member
from structurelab_rc.mechanics.stm.solid import CIRCLE, PrismDomain, segment_distance

Vector = tuple[float, float, float]
_DIM = 3  # ejes del prisma
_ZERO = 1e-9  # fracción de la mayor fuerza por debajo de la cual una barra no trabaja
_FIT = 0.5  # mm: tolerancia de los chequeos de cabida
_VERTICAL = 1e-6  # parte horizontal del eje bajo la cual una biela es vertical y no fija el plano del modelo
_COLLINEAR = 1e-3  # rad: un tirante que sigue en línea recta por el nudo no se ancla allí
_SAMPLES = 11  # puntos del tramo libre de una biela en los chequeos de cabida y de restricción
_HYPOTHESIS = "Hipotesis del modulo: biela de seccion cuadrada (la norma no fija la forma"
_CUBE = "Hipotesis del modulo: zona nodal como el cubo equivalente a su cara mayor (la norma no fija la forma)"
_REDUCED = ("Con el βs reducido no alcanza: aumentar la placa o la altura, declarar la restricción si existe, o repetir el LP "
            "con la σc de esta categoria (lp_stresses(category=...))")


@dataclass(frozen=True)
class _Plate:
    """Una placa ya ubicada: sus nudos, su nivel y el sentido hacia el concreto (+1 en la cara inferior, −1 en la
    superior), su área, A2, βc y su lado menor (el diámetro en un círculo)."""

    plate: AreaPlate
    nodes: frozenset[int]
    inward: float
    area: float
    a2: float
    beta_c: float
    side: float

    @property
    def label(self) -> str:
        nodes = sorted(self.nodes)
        return f"nudo {nodes[0]}" if len(nodes) == 1 else "nudos " + ", ".join(str(n) for n in nodes)

    def extent(self, direction: Sequence[float]) -> float:
        """El largo de la placa en la dirección en planta de direction (el ancho de su proyección)."""
        horizontal = math.hypot(direction[0], direction[1])
        if self.plate.shape == CIRCLE or horizontal <= _ZERO:
            return self.side if horizontal <= _ZERO else self.plate.size[0]
        return (self.plate.size[0] * abs(direction[0]) + self.plate.size[1] * abs(direction[1])) / horizontal


@dataclass(frozen=True)
class _Faces:
    """Las caras de una zona con placa en una combinación: Acs de cada biela, el área de cada tirante, la reacción sobre
    la placa y fce del nudo."""

    struts: dict[int, float]
    ties: dict[int, float]
    bearing: float
    fce: float


def _away(nodes: Sequence[Sequence[float]], member: Member, node: int) -> Vector:
    """Dirección unitaria del miembro desde node hacia su otro extremo."""
    a, b = nodes[node], nodes[member.nodes[1] if member.nodes[0] == node else member.nodes[0]]
    length = math.dist(a, b)
    return ((b[0] - a[0]) / length, (b[1] - a[1]) / length, (b[2] - a[2]) / length)


@dataclass(frozen=True)
class _Context:
    basis: Basis
    code: StrutAndTie
    clauses: dict[str, str]
    lam: float
    layout: LayoutResult
    loads: Sequence[Sequence[float]]
    details: SolidDetails
    domain: PrismDomain
    plates: tuple[_Plate, ...]
    kinds: tuple[dict[int, str], ...]
    largest: float
    roles: dict[int, str] = field(default_factory=dict)
    beta_s: dict[int, float] = field(default_factory=dict)
    cache: dict[tuple[str, int, int], object] = field(default_factory=dict)

    @property
    def phi(self) -> float:
        return self.code.strength_reduction()

    @property
    def fc(self) -> float:
        return self.basis.materials.fc

    def point(self, node: int) -> Vector:
        x, y, z = self.layout.nodes[node][:_DIM]
        return (x, y, z)

    def works(self, force: float) -> bool:
        return abs(force) > _ZERO * self.largest

    def plate_of(self, node: int) -> _Plate | None:
        return next((plate for plate in self.plates if node in plate.nodes), None)

    def group_of(self, node: int) -> frozenset[int]:
        plate = self.plate_of(node)
        return plate.nodes if plate is not None else frozenset({node})

    def internal(self, member: Member) -> bool:
        group = self.group_of(member.nodes[0])
        return len(group) > 1 and member.nodes[1] in group

    def away(self, member: Member, node: int) -> Vector:
        """Dirección unitaria del miembro desde node hacia su otro extremo."""
        return _away(self.layout.nodes, member, node)

    def external(self, k: int, node: int) -> Vector:
        """Carga más reacción sobre el nudo en la combinación k (N)."""
        reaction = self.layout.reactions[k].get(node, (0.0, 0.0, 0.0))
        load = self.loads[k]
        start = _DIM * node
        return (load[start] + reaction[0], load[start + 1] + reaction[1], load[start + 2] + reaction[2])

    def node_fce(self, plate: _Plate | None, kind: str) -> float:
        beta_n = self.code.node_coefficient(kind) or 0.0
        return self.code.node_effective_strength(self.fc, beta_n, plate.beta_c if plate else 1.0)

    def strut_fce(self, bar: int) -> float:
        beta_s = self.beta_s.get(bar)
        return math.inf if beta_s is None else self.code.strut_effective_strength(self.fc, beta_s, 1.0)


def solid_checks(basis: Basis, layout: LayoutResult, domain: PrismDomain, loads: Sequence[Sequence[float]],
                 details: SolidDetails) -> tuple[Check, ...]:
    """Las verificaciones 3D de F7b del layout con las placas y el refuerzo de details (D-199)."""
    if layout.formulation == SINGLE_AREA:
        return (Check(MODEL, Status.BLOCKED, (blocked("single_area solo valida contra lo publicado; el diseño usa two_areas (D-187)"),)),)
    if (stopped := seismic_stop(basis)) is not None:
        return (stopped,)
    ctx = _context(basis, layout, domain, loads, details)
    if isinstance(ctx, StructuredError):
        return (Check(MODEL, Status.BLOCKED, (ctx,)),)
    struts = _struts(ctx)
    checks = [_distributed(ctx, struts)]
    checks += [_strut(ctx, member) for member in struts]
    checks += [_plate_check(ctx, plate) for plate in ctx.plates]
    checks += _interior_nodes(ctx)
    checks += _ties(ctx)
    checks += _fits(ctx, struts)
    checks += _angles(ctx)
    return tuple(checks)


def _context(basis: Basis, layout: LayoutResult, domain: PrismDomain, loads: Sequence[Sequence[float]],
             details: SolidDetails) -> _Context | StructuredError:
    """El modelo con sus placas, la clase de sus nudos y la βs de sus bielas; el error, si el λ del concreto no está definido."""
    code = basis.profile.strut_and_tie
    lam = concrete_lambda(basis.profile, basis.materials)
    if isinstance(lam, StructuredError):
        return lam
    plates = tuple(_locate(plate, layout, domain, details, code) for plate in details.plates)
    largest = max((abs(f) for member in layout.members for f in member.forces), default=0.0)
    ctx = _Context(basis, code, code.clauses(), lam, layout, loads, details, domain, plates, (), largest)
    ctx = replace(ctx, kinds=node_kinds(layout, loads, _pulling(ctx)))
    roles = {m.bar: details.roles.get(m.bar, INTERIOR) for m in layout.members if m.kind in {"strut", "mixed"}}
    beta_s = {bar: value for bar, role in roles.items() if (value := _beta(code, lam, role, details)) is not None}
    return replace(ctx, roles=roles, beta_s=beta_s)


def _struts(ctx: _Context) -> list[Member]:
    return [m for m in ctx.layout.members if m.bar in ctx.roles and not ctx.internal(m)]


def strut_clashes(basis: Basis, layout: LayoutResult, domain: PrismDomain, loads: Sequence[Sequence[float]],
                  details: SolidDetails) -> list[tuple[Member, Member]]:
    """Las parejas de bielas que se superponen sin compartir nudo, con el criterio de la verificación de cabida (`_fits`)."""
    ctx = _context(basis, layout, domain, loads, details)
    if isinstance(ctx, StructuredError):
        return []
    struts = _struts(ctx)
    members = {member.bar: member for member in struts}
    return [(members[bar], members[other]) for bar, others in _overlaps(ctx, struts).items() for other in others if bar < other]


DIAGONAL_TENSION_CATEGORY = "diagonal_tension_checked"  # fila (e) de la Tabla 23.4.3(a), en el vocabulario de ACI


def _beta(code: StrutAndTie, lam: float, role: str, details: SolidDetails) -> float | None:
    """βs: con la malla distribuida (details.mesh, D-229), la de las bielas reforzadas; sin ella, la fila (e) de la Tabla 23.4.3(a) para
    las bielas interiores si el elemento cumple ACI 23.4.4 (details.diagonal_tension, D-200) y el perfil tiene esa fila; si no, la del
    papel (strut_beta)."""
    if details.mesh is not None:
        return strut_beta(code, lam, role, True)
    if details.diagonal_tension and role == INTERIOR:
        value = code.strut_coefficient(DIAGONAL_TENSION_CATEGORY, lam)
        if value is not None:
            return value
    return strut_beta(code, lam, role, False)


# --- Placas ---


def _locate(plate: AreaPlate, layout: LayoutResult, domain: PrismDomain, details: SolidDetails, code: StrutAndTie) -> _Plate:
    """Ubica la placa en la cara (inferior o superior) más cercana a sus nudos; βc (ACI) con A1 = el área de la placa y A2
    la base del tronco 1:2 en el prisma, con el mismo retiro en todos los lados (Tabla 23.4.3(b), 22.8.3.2; D-192,
    decisión 8). En una placa circular, βc = 1 (sin aumento: la opción conservadora); con confinement=False, 1."""
    xs = [layout.nodes[n][0] for n in plate.nodes]
    ys = [layout.nodes[n][1] for n in plate.nodes]
    zs = [layout.nodes[n][2] for n in plate.nodes]
    center = plate.center or (sum(xs) / len(xs), sum(ys) / len(ys))
    level = sum(zs) / len(zs)
    inward = 1.0 if level - domain.z0 <= domain.z1 - level else -1.0
    if plate.shape == CIRCLE:
        area = math.pi * (plate.size[0] / 2) ** 2
        return _Plate(plate, frozenset(plate.nodes), inward, area, area, 1.0, plate.size[0])
    a, b = plate.size
    gaps = tuple(max(ray_exit(center, direction, domain.polygons) - half, 0.0)
                 for direction, half in (((1.0, 0.0), a / 2), ((-1.0, 0.0), a / 2), ((0.0, 1.0), b / 2), ((0.0, -1.0), b / 2)))
    area = a * b
    a2 = frustum_base(a, b, domain.z1 - domain.z0, gaps)
    beta_c = code.confinement_factor(area, a2) if details.confinement else 1.0
    return _Plate(plate, frozenset(plate.nodes), inward, area, a2, beta_c, min(a, b))


def _pulling(ctx: _Context) -> list[tuple[int, int]]:
    """(combinación, nudo) cuya carga o reacción tira de su placa: cuenta como un tirante en la clase del nudo."""
    out = []
    for plate in ctx.plates:
        for k in range(len(ctx.loads)):
            for node in plate.nodes:
                force = ctx.external(k, node)
                if force[2] * plate.inward < -_ZERO * (sum(abs(c) for c in force) + 1.0):
                    out.append((k, node))
    return out


def _zone_kind(ctx: _Context, nodes: frozenset[int], k: int) -> str:
    kinds = [ctx.kinds[k].get(node, "CCC") for node in nodes]
    return max(kinds, key=("CCC", "CCT", "CTT").index)


def _entering(ctx: _Context, plate: _Plate, k: int) -> list[tuple[Member, int]]:
    """Las barras que llegan a la zona de la placa desde afuera, con su nudo en la zona."""
    out = []
    for member in ctx.layout.members:
        inside = [node for node in member.nodes if node in plate.nodes]
        if len(inside) == 1 and ctx.works(member.forces[k]):
            out.append((member, inside[0]))
    return out


def _tie_face(ctx: _Context, member: Member, width: float, required: float) -> float:
    """El área de la cara de un tirante: wt·ancho con su refuerzo declarado (wt = 2·centroid_depth, R23.8.1 / C-RA.4.2);
    sin él, la requerida."""
    bars = ctx.details.ties.get(member.bar)
    return 2 * bars.centroid_depth * width if bars else required


def _faces(ctx: _Context, plate: _Plate, k: int) -> _Faces:
    """Las caras de la zona de la placa en la combinación k (ver el docstring del módulo), con caché."""
    key = ("faces", min(plate.nodes), k)
    if key in ctx.cache:
        cached = ctx.cache[key]
        assert isinstance(cached, _Faces)
        return cached
    fce = ctx.node_fce(plate, _zone_kind(ctx, plate.nodes, k))
    entering = _entering(ctx, plate, k)
    ties = [(m, n) for m, n in entering if m.forces[k] > 0]
    parts = []
    for member, node in entering:
        if member.forces[k] < 0:
            angle = math.asin(min(abs(ctx.away(member, node)[2]), 1.0))
            parts.append((member, node, -member.forces[k], angle))
    normal_sum = sum(force * math.sin(angle) for _, _, force, angle in parts)
    struts = {}
    for member, node, force, angle in parts:
        share = plate.area * force * math.sin(angle) / normal_sum if normal_sum > 0 else 0.0
        anchored = [m for m, n in ties if n == node]
        if anchored:
            width = math.sqrt(share) if share > 0 else plate.side
            back = max(_tie_face(ctx, m, width, m.forces[k] / (ctx.phi * fce)) for m in anchored)
        else:
            back = force * math.cos(angle) / (ctx.phi * fce)
        struts[member.bar] = share * math.sin(angle) + back * math.cos(angle)
    tie_faces = {m.bar: _tie_face(ctx, m, plate.side, m.forces[k] / (ctx.phi * fce)) for m, _ in ties}
    bearing = abs(sum(ctx.external(k, node)[2] for node in plate.nodes))
    faces = _Faces(struts, tie_faces, bearing, fce)
    ctx.cache[key] = faces
    return faces


def _plate_check(ctx: _Context, plate: _Plate) -> Check:
    """La reacción sobre la placa y cada cara de la zona frente a φ·fce del nudo, por combinación."""
    keys = ["node_strength", "node_coefficient", "node_area", "strut_width", "confinement"]
    worst: tuple[float, int, _Faces, float] | None = None
    for k in range(len(ctx.loads)):
        faces = _faces(ctx, plate, k)
        members = {m.bar: m for m in ctx.layout.members}
        stresses = [faces.bearing / plate.area]
        stresses += [-members[bar].forces[k] / area for bar, area in faces.struts.items() if area > 0]
        stresses += [members[bar].forces[k] / area for bar, area in faces.ties.items() if area > 0]
        ratio = max(stresses) / (ctx.phi * faces.fce)
        if worst is None or ratio > worst[0]:
            worst = (ratio, k, faces, max(stresses))
    assert worst is not None
    ratio, k, faces, stress = worst
    if faces.ties:
        keys.append("tie_width")
    clause = "; ".join(ctx.clauses[key] for key in keys)
    values = (("fce", faces.fce), ("beta c", plate.beta_c), ("A1", plate.area), ("A2", plate.a2), ("R placa", faces.bearing),
              ("A req", faces.bearing / (ctx.phi * faces.fce)))
    return Check(NODE, Status.FAIL if ratio > 1 + _ZERO else Status.PASS, clause=clause, member=plate.label, case=str(k), demand=stress,
                 capacity=ctx.phi * faces.fce, unit="MPa", values=values)


# --- Nudos sin placa ---


def _interior_faces(ctx: _Context, node: int, k: int) -> dict[int, float]:
    """Las áreas de las caras de un nudo sin placa en la combinación k (D-193 sin el espesor): Fi/(φ·fce,i), con fce,i la
    menor entre la de la biela y la del nudo; un tirante que sigue en línea recta por el nudo, con la diferencia (NSR
    C-A.4.3.1; MNL-17 E2); la carga o reacción (clave −1), con la del nudo."""
    key = ("interior", node, k)
    if key in ctx.cache:
        cached = ctx.cache[key]
        assert isinstance(cached, dict)
        return cached
    fce_node = ctx.node_fce(None, ctx.kinds[k].get(node, "CCC"))
    entries = [(m, ctx.away(m, node), m.forces[k]) for m in ctx.layout.members
               if node in m.nodes and ctx.works(m.forces[k]) and not ctx.internal(m)]
    faces: dict[int, float] = {}
    for member, u, force in entries:
        fce = min(ctx.strut_fce(member.bar), fce_node) if force < 0 else fce_node
        net = abs(force)
        for other, v, f in entries:
            if other.bar != member.bar and force > 0 and f > 0 and sum(a * b for a, b in zip(u, v, strict=True)) < 0 \
                    and nodal.acute_angle(u, v) < _COLLINEAR:
                net = abs(abs(force) - abs(f))
        faces[member.bar] = net / (ctx.phi * fce)
    magnitude = math.sqrt(sum(c * c for c in ctx.external(k, node)))
    if magnitude > _ZERO * ctx.largest:
        faces[-1] = magnitude / (ctx.phi * fce_node)
    ctx.cache[key] = faces
    return faces


def _cube(ctx: _Context, node: int) -> float:
    """El lado del cubo de la zona del nudo (el de su cara mayor en cualquier combinación); en una placa, además el lado
    de la placa."""
    plate = ctx.plate_of(node)
    sides = []
    for k in range(len(ctx.loads)):
        if plate is not None:
            faces = _faces(ctx, plate, k)
            sides += [math.sqrt(area) for area in (*faces.struts.values(), *faces.ties.values()) if area > 0]
        else:
            sides += [math.sqrt(area) for area in _interior_faces(ctx, node, k).values() if area > 0]
    if plate is not None:
        sides.append(math.sqrt(plate.area))
    return max(sides, default=0.0)


def _cube_inside(ctx: _Context, center: Vector, side: float) -> bool:
    h = side / 2
    corners = [(center[0] + sx * h, center[1] + sy * h, center[2] + sz * h) for sx in (-1, 1) for sy in (-1, 1) for sz in (-1, 1)]
    if not all(ctx.domain.contains_point(c, _FIT) for c in corners):
        return False
    return all(ctx.domain.contains_segment(a, b, _FIT) for i, a in enumerate(corners) for b in corners[i + 1:]
               if sum(x != y for x, y in zip(a, b, strict=True)) == 1)


def _interior_nodes(ctx: _Context) -> list[Check]:
    """Los nudos sin placa: cada cara con el área que exige su barra (por construcción) y la cabida de su cubo: dentro
    del prisma y sin superponerse con el de otro nudo sin placa."""
    nodes = sorted({n for m in ctx.layout.members for n in m.nodes if ctx.plate_of(n) is None})
    cubes = {node: _cube(ctx, node) for node in nodes}
    clause = "; ".join((ctx.clauses["node_strength"], ctx.clauses["node_coefficient"], ctx.clauses["node_area"]))
    out = []
    for node in nodes:
        required: dict[int, float] = {}
        for k in range(len(ctx.loads)):
            for key, area in _interior_faces(ctx, node, k).items():
                required[key] = max(required.get(key, 0.0), area)
        problems = [] if _cube_inside(ctx, ctx.point(node), cubes[node]) else [f"la zona del nudo {node} sale del prisma"]
        for other in nodes:
            gap = [abs(a - b) for a, b in zip(ctx.point(node), ctx.point(other), strict=True)]
            if other != node and all(g < (cubes[node] + cubes[other]) / 2 - _FIT for g in gap):
                problems.append(f"la zona del nudo {node} se superpone con la del nudo {other}")
        values = tuple((f"A barra {key}" if key >= 0 else "A carga", area) for key, area in sorted(required.items(), reverse=True))
        out.append(Check(NODE, Status.FAIL if problems else Status.PASS, clause=clause, member=f"nudo {node}", values=values,
                         note="; ".join([*problems, _CUBE])))
    return out


# --- Refuerzo distribuido y restricción ---


def _width(ctx: _Context, member: Member) -> float:
    """El ancho de la biela cuadrada en su tramo libre: √(máx|F|/(φ·fce)), con fce de la biela (βc = 1)."""
    force = max((-f for f in member.forces if f < 0), default=0.0)
    fce = ctx.strut_fce(member.bar)
    return math.sqrt(force / (ctx.phi * fce)) if force > 0 and fce < math.inf else 0.0


def _free(ctx: _Context, member: Member) -> list[Vector]:
    """Puntos del tramo libre de la biela: entre donde su eje sale del cubo de cada extremo (hipótesis del módulo); si
    los cubos se tocan, el punto medio."""
    a, b = ctx.point(member.nodes[0]), ctx.point(member.nodes[1])
    length = math.dist(a, b)
    axis = ctx.away(member, member.nodes[0])
    reach = max(abs(c) for c in axis)
    start = _cube(ctx, member.nodes[0]) / 2 / reach
    end = length - _cube(ctx, member.nodes[1]) / 2 / reach
    if end <= start:
        start = end = length / 2
    steps = _SAMPLES - 1
    return [tuple(a[i] + axis[i] * (start + (end - start) * j / steps) for i in range(_DIM)) for j in range(_SAMPLES)]  # type: ignore[misc]


def _restrained(ctx: _Context, member: Member) -> bool:
    """ACI 23.5.3(b): el concreto se extiende a cada lado de la biela al menos la mitad de su ancho, es decir, la holgura
    hasta el contorno es ≥ w en todo el tramo libre. Los lados son los paralelos al plano del modelo, el vertical que contiene la biela y
    su pilote (R23.5.1): la holgura va en la horizontal perpendicular a él (D-229); en una biela vertical, en cualquiera."""
    width = _width(ctx, member)
    axis = ctx.away(member, member.nodes[0])
    horizontal = math.hypot(axis[0], axis[1])
    if horizontal <= _VERTICAL:
        return all(ctx.domain.clearance(p, axis) >= width - _FIT for p in _free(ctx, member))
    side = (-axis[1] / horizontal, axis[0] / horizontal)
    return all(ray_exit((p[0], p[1]), (way * side[0], way * side[1]), ctx.domain.polygons) >= width - _FIT
               for p in _free(ctx, member) for way in (1.0, -1.0))


def _meshed(ctx: _Context, interior: list[Member], mesh: DistributedMesh) -> Check:
    """La malla de las caras laterales de un elemento con el modelo en un plano vertical (D-229): la Tabla 23.5.1 y 23.5.2 para cada
    biela interior, con el ángulo de su eje sobre la horizontal; manda la primera que no cumple."""
    layers = []
    for layer in mesh.layers:
        spec = spec_of(ctx.basis, layer.designation)
        assert spec is not None  # la propone el programa con barras del catálogo
        layers.append((mesh.planes * spec.area_mm2, layer.spacing, layer.angle))
    angles = [math.atan2(abs(axis[2]), math.hypot(axis[0], axis[1])) for m in interior for axis in (ctx.away(m, m.nodes[0]),)] or [0.0]
    results = [ctx.code.distributed_reinforcement(tuple(layers), ctx.details.thickness, ctx.fc, angle, mesh.planes, mesh.plane_spacing)
               for angle in angles]
    worst = next((result for result in results if result.satisfied is not True), results[0])
    note = (f"Malla de las caras laterales: {mesh.layers[0].designation} a {mesh.layers[0].spacing:.0f} mm, horizontal y vertical, en "
            f"{mesh.planes} planos (D-229)")
    return Check(DISTRIBUTED, Status.PASS if worst.satisfied else Status.FAIL, clause=worst.clause, values=worst.values,
                 note=". ".join((note, *worst.reasons)))


def _distributed(ctx: _Context, struts: list[Member]) -> Check:
    """El refuerzo distribuido en 3D: la malla de las caras laterales, si el elemento la lleva (D-229). Sin malla, las bielas
    interiores van con el βs reducido; en ACI, las que no están restringidas (declaradas o por 23.5.3(b)) dan BLOCKED."""
    interior = [m for m in struts if ctx.roles.get(m.bar) == INTERIOR]
    if ctx.details.mesh is not None:
        return _meshed(ctx, interior, ctx.details.mesh)
    clause = f"{ctx.clauses['distributed']}; {ctx.clauses['restrained']}"
    reduced = "Sin refuerzo distribuido: las bielas interiores van con el βs reducido"
    if not ctx.code.distributed_required():
        return Check(DISTRIBUTED, Status.PASS, clause=ctx.clauses["distributed"], note=reduced)
    cases, invalid = restraint_cases(ctx.details.restraint, ctx.details.restrained_struts, [m.bar for m in interior])
    if invalid:
        error = blocked(f"Caso de restricción {', '.join(invalid)} inexistente: {ctx.clauses['restrained']} admite a, b o c")
        return Check(DISTRIBUTED, Status.BLOCKED, (error,), clause=ctx.clauses["restrained"])
    declared = sorted(bar for bar, case in cases.items() if case is not None)
    automatic = [m.bar for m in interior if cases[m.bar] is None and _restrained(ctx, m)]
    free = [m.bar for m in interior if cases[m.bar] is None and m.bar not in automatic]
    notes = []
    if declared:
        notes.append("Bielas restringidas declaradas: " + ", ".join(f"barra {bar} ({cases[bar]})" for bar in declared))
    if automatic:
        notes.append(f"Bielas restringidas por {ctx.clauses['restrained']}(b), evaluada automaticamente (el concreto a cada "
                     "lado ≥ la mitad del ancho): " + ", ".join(f"barra {bar}" for bar in automatic))
    notes.append(reduced)
    if free:
        error = blocked(f"Refuerzo distribuido ({ctx.clauses['distributed']}) solo implementado con los pilotes en una fila paralela a x o "
                        "a y (D-229): amplíe el elemento hasta que el concreto a cada lado de la biela sea al menos la mitad de su ancho; "
                        "bielas no restringidas: "
                        + ", ".join(f"barra {bar}" for bar in free))
        return Check(DISTRIBUTED, Status.BLOCKED, (error,), clause=clause, note=". ".join(notes))
    return Check(DISTRIBUTED, Status.PASS, clause=clause, note=". ".join(notes))


# --- Bielas ---


def _geometry_clause(ctx: _Context) -> str:
    """La cláusula de la geometría coherente del modelo: ACI 23.2.2; en NSR, la de los cruces (C-A.2.4)."""
    return "23.2.2" if ctx.clauses["crossings"].startswith("23") else ctx.clauses["crossings"]


def _strut_end(ctx: _Context, member: Member, node: int, k: int, beta_s: float) -> tuple[float, float]:
    """fce y Acs del extremo de la biela en node en la combinación k."""
    plate = ctx.plate_of(node)
    force = -member.forces[k]
    if plate is None:
        fce_node = ctx.node_fce(None, ctx.kinds[k].get(node, "CCC"))
        fce = ctx.strut_fce(member.bar)
        if not ctx.code.distributed_required():  # NSR C-A.3.1: la menor entre la del puntal y la del nodo
            fce = min(fce, fce_node)
        return fce, force / (ctx.phi * min(ctx.strut_fce(member.bar), fce_node))
    fce = ctx.code.strut_effective_strength(ctx.fc, beta_s, plate.beta_c)
    if not ctx.code.distributed_required():
        fce = min(fce, ctx.node_fce(plate, _zone_kind(ctx, plate.nodes, k)))
    return fce, _faces(ctx, plate, k).struts.get(member.bar, 0.0)


def _strut(ctx: _Context, member: Member) -> Check:
    """Fus ≤ φ·Fns en cada extremo y combinación (la que gobierna en el Check)."""
    label, role = f"barra {member.bar}", ctx.roles[member.bar]
    beta_s = ctx.beta_s.get(member.bar)
    clause = "; ".join([*(ctx.clauses[key] for key in ("strut_nominal", "strut_strength", "strut_coefficient", "strut_width")),
                        "reparto de la placa: Wight 9.ª ed., Ej. 17-1 (D-192)"])
    if beta_s is None:
        return Check(STRUT, Status.BLOCKED, (blocked(f"El papel de biela «{role}» no existe en {ctx.basis.profile.id}"),),
                     clause=clause, member=label)
    worst: tuple[float, int, float, float] | None = None
    areas: dict[int, float] = {}
    capacities: dict[int, float] = {}
    for k, force in enumerate(member.forces):
        if force >= 0 or not ctx.works(force):
            continue
        for node in member.nodes:
            fce, acs = _strut_end(ctx, member, node, k, beta_s)
            capacity = ctx.phi * ctx.code.strut_nominal_strength(fce, acs)
            areas[node] = max(areas.get(node, 0.0), acs)
            capacities[node] = min(capacities.get(node, math.inf), capacity)
            ratio = -force / capacity if capacity > 0 else math.inf
            if worst is None or ratio > worst[0]:
                worst = (ratio, k, fce, -force)
    hypothesis = f"{_HYPOTHESIS}; {_geometry_clause(ctx)} solo exige una geometria coherente)"
    if worst is None:
        return Check(STRUT, Status.PASS, clause=clause, member=label, note=f"No trabaja a compresión; {hypothesis}")
    ratio, k, fce, force = worst
    values = (("beta s", beta_s), ("fce", fce), ("A req", force / (ctx.phi * ctx.strut_fce(member.bar))),
              *((f"Acs nudo {n}", a) for n, a in sorted(areas.items())), *((f"phi Fns nudo {n}", c) for n, c in sorted(capacities.items())))
    notes = [hypothesis]
    if role == BOUNDARY:
        notes.append("Biela declarada de borde por el usuario")
    status = Status.FAIL if ratio > 1 + _ZERO else Status.PASS
    if status == Status.FAIL and role == INTERIOR:
        notes.append(_REDUCED)
    governing = force / ratio if 0 < ratio < math.inf else None
    return Check(STRUT, status, clause=clause, member=label, case=str(k), demand=force, capacity=governing, unit="N", values=values,
                 note="; ".join(notes))


# --- Cabida ---


def _overlaps(ctx: _Context, struts: list[Member]) -> dict[int, list[int]]:
    """Por biela, las otras con las que se superpone en su tramo libre sin compartir nudo."""
    free = {m.bar: _free(ctx, m) for m in struts}
    widths = {m.bar: _width(ctx, m) for m in struts}
    out: dict[int, list[int]] = {m.bar: [] for m in struts}
    for member in struts:
        ends = ctx.group_of(member.nodes[0]) | ctx.group_of(member.nodes[1])
        for other in struts:
            if other.bar == member.bar or ends & (ctx.group_of(other.nodes[0]) | ctx.group_of(other.nodes[1])):
                continue
            gap = segment_distance(free[member.bar][0], free[member.bar][-1], free[other.bar][0], free[other.bar][-1])
            if gap < (widths[member.bar] + widths[other.bar]) / 2 - _FIT:
                out[member.bar].append(other.bar)
    return out


def _fits(ctx: _Context, struts: list[Member]) -> list[Check]:
    """La cabida de cada biela (dentro del prisma en su tramo libre, con la mitad de su ancho, y sin superponerse con otra
    que no comparta nudo) y del eje de cada tirante (dentro del prisma; puede cruzar bielas, 23.2.5 / C-A.2.4)."""
    clause = f"{ctx.clauses['crossings']}; {_geometry_clause(ctx)}" if _geometry_clause(ctx) != ctx.clauses["crossings"] \
        else ctx.clauses["crossings"]
    hypothesis = f"{_HYPOTHESIS}; {_geometry_clause(ctx)} solo exige una geometria coherente)"
    overlaps = _overlaps(ctx, struts)
    out = []
    for member in struts:
        axis = ctx.away(member, member.nodes[0])
        problems = [] if all(ctx.domain.clearance(p, axis) >= _width(ctx, member) / 2 - _FIT for p in _free(ctx, member)) \
            else ["la biela sale del prisma"]
        problems += [f"se superpone con la biela {other}" for other in overlaps[member.bar]]
        out.append(Check(STRUT_FIT, Status.FAIL if problems else Status.PASS, clause=clause, member=f"barra {member.bar}",
                         note="; ".join([*problems, hypothesis])))
    for member in ctx.layout.members:
        if member.kind not in {"tie", "mixed"} or ctx.internal(member):
            continue
        inside = ctx.domain.contains_segment(ctx.point(member.nodes[0]), ctx.point(member.nodes[1]), _FIT)
        out.append(Check(TIE_FIT, Status.PASS if inside else Status.FAIL, clause=clause, member=f"barra {member.bar}",
                         note="" if inside else "el eje del tirante sale del prisma"))
    return out


# --- Tirantes ---


_STEEP = 0.5  # componente z desde la que un tirante es vertical y termina en la cota de sus barras (D-213)


def _ties(ctx: _Context) -> list[Check]:
    out = []
    for tie in tie_areas(ctx.basis, ctx.layout, ctx.details.ties):
        out.append(tie.check)
        if tie.bars is not None and tie.spec is not None:
            for node in tie.member.nodes:
                if not _ends_at(ctx, tie.member, node, tie.combination):
                    continue
                clause = f"{ctx.clauses['anchorage']}; {ctx.clauses['anchorage_length']}"
                for bars in (tie.bars, *tie.bars.extra):  # cada grupo del tirante se ancla por su cuenta (D-213)
                    spec = spec_of(ctx.basis, bars.designation)
                    assert spec is not None  # tie_areas ya las buscó en el catálogo
                    available = _available(ctx, tie.member, node, bars, tie.combination)
                    if math.isinf(available):  # la barra no termina en este extremo: sigue en el pilote (D-225)
                        continue
                    check = anchorage_check(ctx.basis, bars, spec, available, f"barra {tie.member.bar} nudo {node}", clause,
                                            tie.combination)
                    out.append(replace(check, note="; ".join(filter(None, (bars.designation, check.note)))) if tie.bars.extra else check)
    return out


def _ends_at(ctx: _Context, member: Member, node: int, k: int) -> bool:
    """El tirante termina en el nudo si es un extremo de su cadena (D-196) o, sin cadenas, si ningún otro tirante sigue en
    línea recta desde allí en la combinación k."""
    chain = next((chain for chain in ctx.details.chains if member.bar in chain.bars), None)
    if chain is not None:
        return node in {chain.nodes[0], chain.nodes[-1]}
    direction = ctx.away(member, node)
    return not any(other.bar != member.bar and node in other.nodes and other.forces[k] > 0
                   and nodal.acute_angle(direction, ctx.away(other, node)) < _COLLINEAR for other in ctx.layout.members)


def end_cut(bars: TieBars, outward: Sequence[float]) -> float:
    """Lo que la barra más corta de la franja termina antes que su eje en el extremo que mira hacia outward, en mm (D-222)."""
    return next((cut for (x, y), cut in bars.cuts if x * outward[0] + y * outward[1] > 0), 0.0)


def _available(ctx: _Context, member: Member, node: int, bars: TieBars, k: int) -> float:
    """La longitud disponible para anclar: con placa, ℓanc = e + ℓb/2 + (wt/2)/tanθ con el menor ángulo entre el tirante y
    las bielas de la zona (R23.8.4 / C-RA.4.3); sin placa, e más el tramo del eje dentro de la zona nodal extendida. e llega
    hasta el extremo físico de la barra: su cota si se conoce (low y high, D-213; sin fin, las del pilote,
    que siguen en él, D-225) o, si no, la salida del eje por el prisma
    menos el recubrimiento y lo que termina antes la barra más corta de la franja (D-222)."""
    away = ctx.away(member, node)
    outward = (-away[0], -away[1], -away[2])
    limit = bars.low if outward[2] < 0 else bars.high
    if limit is not None and abs(outward[2]) > _STEEP:
        end = (limit - ctx.point(node)[2]) / outward[2]
    else:
        end = ctx.domain.ray_exit(ctx.point(node), outward) - bars.cover - end_cut(bars, outward)
    plate = ctx.plate_of(node)
    if plate is None:
        return end + _extended_reach(ctx, member, node, k)
    wt = 2 * bars.centroid_depth
    angles = [nodal.acute_angle(away, ctx.away(m, n)) for m, n in _entering(ctx, plate, k) if m.forces[k] < 0]
    length = plate.extent(away)
    return min((nodal.anchorage_length(end, length, wt, a) for a in angles if a > 0),
               default=nodal.anchorage_length(end, length, wt, math.pi / 2))


def _extended_reach(ctx: _Context, member: Member, node: int, k: int) -> float:
    """El tramo del eje del tirante, hacia el vano, dentro de la zona nodal extendida de un nudo sin placa (ACI 23.8.5 y
    R23.8.4, NSR-10 C-RA.4.3; en 2D, D-193): el cubo del nudo unido a las bielas que llegan a él en la combinación k, cada una
    un prisma de sección cuadrada del ancho que pide su fuerza (se toma el círculo inscrito, que no depende de cómo gire la
    sección). Todas contienen el nudo y son convexas, así que el tramo es el mayor de los suyos; no pasa del otro nudo del
    tirante (D-210)."""
    away = ctx.away(member, node)
    reach = _cube(ctx, node) / 2 / max(abs(c) for c in away)
    for other in ctx.layout.members:
        force = -other.forces[k]
        if other.bar == member.bar or node not in other.nodes or force <= 0 or not ctx.works(force) or ctx.internal(other):
            continue
        width = math.sqrt(force / (ctx.phi * ctx.strut_fce(other.bar)))
        reach = max(reach, _prism_reach(away, ctx.away(other, node), width, math.dist(*(ctx.point(n) for n in other.nodes))))
    return min(reach, math.dist(*(ctx.point(n) for n in member.nodes)))


def _prism_reach(axis: Sequence[float], strut: Sequence[float], width: float, length: float) -> float:
    """Hasta dónde un eje que sale del extremo de una biela sigue dentro de ella: w/(2·senθ), con θ entre los dos, sin pasar
    de su largo (length/cosθ); 0 si van en sentidos opuestos."""
    cosine = sum(a * b for a, b in zip(axis, strut, strict=True))
    if cosine <= 0:
        return 0.0
    sine = math.sqrt(max(0.0, 1.0 - cosine * cosine))
    return min(width / 2 / sine if sine > 0 else math.inf, length / cosine)


# --- Ángulos ---


def strut_tie_angles(layout: LayoutResult) -> Iterator[tuple[int, int, float, Vector]]:
    """Cada biela y cada tirante que llegan al mismo nudo en una combinación: (nudo, combinación, ángulo agudo entre los dos en
    grados, dirección del tirante desde el nudo)."""
    largest = max((abs(force) for member in layout.members for force in member.forces), default=0.0)
    ends: dict[int, list[Member]] = {}
    for member in layout.members:
        for node in member.nodes:
            ends.setdefault(node, []).append(member)
    for node in sorted(ends):
        for k in range(len(layout.members[0].forces)):
            working = [(m, _away(layout.nodes, m, node)) for m in ends[node] if abs(m.forces[k]) > _ZERO * largest]
            for strut, towards in working:
                if strut.forces[k] < 0:
                    yield from ((node, k, math.degrees(nodal.acute_angle(towards, way)), way) for tie, way in working if tie.forces[k] > 0)


def _angles(ctx: _Context) -> list[Check]:
    """El menor ángulo entre una biela y un tirante que llegan al mismo nudo, en cualquier combinación."""
    limit = ctx.code.min_strut_tie_angle()
    smallest: dict[int, tuple[float, int]] = {}
    for node, k, angle, _ in strut_tie_angles(ctx.layout):
        if node not in smallest or angle < smallest[node][0]:
            smallest[node] = (angle, k)
    return [Check(ANGLE, Status.FAIL if angle < limit - _ZERO else Status.PASS, clause=ctx.clauses["angle"],
                  member=f"nudo {node}", case=str(k), demand=limit, capacity=angle, unit="deg",
                  values=(("theta min", angle),)) for node, (angle, k) in smallest.items()]
