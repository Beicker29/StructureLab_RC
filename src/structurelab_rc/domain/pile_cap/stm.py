"""El modelo de bielas y tirantes 3D de un cabezal sobre pilotes (fase F7c, D-200): la entrada se genera desde el
cabezal y se verifica con F7a (layout en un prisma, D-198) y F7b (solid_checks, D-199).

Decisiones del usuario (consulta y plan de F7c):

- Método por cabezal (method = "stm"): el STM reemplaza el cortante en una y dos direcciones y los límites de la guía CRSI
  (ACI 13.2.6.5 y 13.4.6.5; NSR-10 C.15.5.3). En NSR-10, C.15.5.3 lo permite solo si ningún pilote está a más de 2·(h −
  empotramiento) del eje de la columna más cercana; si no, BLOCKED y el cabezal se verifica por secciones. Con el
  Apéndice C-A, los puntales van con C-A.3.2.2(b).
- ACI 23.4.4 por dirección (R13.2.6.5): en x y en y, en las caras de cada columna, Vu = el cortante del cuerpo libre con
  la reacción interpolada de 13.4.6.7 (FactoredCap.beyond, la misma fuente del cortante por secciones), bw = el ancho del
  cabezal en la cara, d = la altura efectiva promedio de la malla inferior (shear.cap_strength) y θ el ángulo de la
  diagonal proyectada en el plano (de la columna al pilote más lejano más allá de la cara, el menor θ) con el tirante.
  Si cumplen las dos direcciones, las bielas interiores van con la fila (e) de la Tabla 23.4.3(a) (βs = 0.75); si no,
  con la fila (f) (0.4).
- Malla distribuida (D-229, side_mesh.py): si una biela interior no está restringida a los lados (23.5.3(b)) o no se cumple 23.4.4, y los
  pilotes van en una fila, el modelo se repite con la malla de las caras laterales, λs = 1 y la fila (d); en otro arreglo, BLOCKED.
- Tirantes con la malla declarada (o diseñada) del cabezal: las barras de la dirección del tirante cuyo eje cae dentro
  del ancho del pilote, centrado en la línea del tirante (franja angosta: MNL-17 E5, Step 7; ACI 23.8.1 / NSR C-A.4.2).
  Ajuste del usuario al cerrar F7c: en el LP solo las barras alineadas con x o con y (a menos de chain_angle) pueden
  llevar acero (a_t = 0 en las demás, que trabajan solo como bielas). Un tirante sin malla en su cara: FAIL.

Hipótesis del módulo (la norma no las fija):

- Brazo 2d − h: los nudos inferiores en el centroide de la malla inferior (h − d sobre la cara inferior) y los superiores
  a la misma distancia de la cara superior; con MNL-17 E5 (h = 50 in, d = 39.5 in) da 29 in frente a los 29.5 in del
  libro (conservador).
- Entrada de la columna (D-215): el bloque de compresión de su sección y la tracción de las barras en su línea (column_entry.py), con
  un esfuerzo que no pasa de φ·0.85·f'c (φ del aplastamiento, sin √(A2/A1)). La sección va con las fuerzas declaradas de la columna,
  llevadas al nivel de los nudos superiores; el peso y la mala ubicación, que también bajan por ella (_resultants), solo se
  suman a la compresión. Si ningún bloque equilibra P y M, FAIL.
- Columna en tracción (D-210): si el modelo no cumple con el acero horizontal solo abajo y arriba, se repite con el nudo inferior de
  las barras que tiran elevado a z_min = el extremo exterior del gancho + ℓdh (lo de abajo es longitud de desarrollo, ACI 23.8.5) y
  una capa intermedia de barras en x y en y a esa cota; se propone solo si con ella cumple.
- Barras de la columna y pasadores (D-213, starters.py): primero solo las barras de la columna, con pasadores por el área que
  falte; si así el modelo falla por anclaje o por ángulo en todos los niveles, los pasadores toman toda la tracción. La cota y
  la línea que supone el modelo son las del armado que propone (_settled): si no coinciden, FAIL.
- Cargas: cada pilote en su nudo central con su reacción del cabezal rígido (cap_analysis, guía CRSI, como E5) con la
  mala ubicación del lado de la compresión (+ΔR, como el Vu de 23.4.4; ajuste del usuario) y las columnas, que cierran el
  equilibrio (ver _resultants). Tres apoyos mínimos de estabilidad quitan los modos rígidos; su reacción se
  reporta.
- El prisma de la verificación arranca en la cabeza de los pilotes (como E5): el concreto bajo ella rodea al pilote.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Generator, Sequence
from contextlib import closing
from dataclasses import dataclass, replace
from functools import partial
from itertools import combinations, pairwise
from typing import Literal

from structurelab_rc.design.pile_cap.mesh_ties import TOP, failing_directions, with_mesh_ties
from structurelab_rc.design.pile_cap.stm import CapReinforcement, anchored_span, clear_top, propose, top_mesh, with_pile_ends
from structurelab_rc.domain.basis import Basis
from structurelab_rc.domain.check import Check
from structurelab_rc.domain.footing.bands import cap_layers, layer_levels
from structurelab_rc.domain.footing.mesh import layered_height, mat_stack
from structurelab_rc.domain.pile_cap.column_entry import ColumnEntry, Force, column_bar_line, enter
from structurelab_rc.domain.pile_cap.flexure import flexure_checks
from structurelab_rc.domain.pile_cap.layouts import Built, Entries, Layouts, LayoutTask, Run
from structurelab_rc.domain.pile_cap.loads import CapAnalysis, FactoredCap, column_faces_along
from structurelab_rc.domain.pile_cap.outline import chord
from structurelab_rc.domain.pile_cap.placing import placing_checks
from structurelab_rc.domain.pile_cap.shear import CapStrength, cap_strength
from structurelab_rc.domain.pile_cap.side_mesh import propose_side_mesh, side_details
from structurelab_rc.domain.pile_cap.starters import centroid_line, leg_checks, pile_bar_end, place_starters
from structurelab_rc.domain.status import Status
from structurelab_rc.domain.strut_and_tie.checks import (
    ANGLE,
    DISTRIBUTED,
    STRUT,
    TIE_ANCHOR,
    seismic_note,
    seismic_stop,
    tie_development,
)
from structurelab_rc.domain.strut_and_tie.details import AreaPlate, SolidDetails, TieBars
from structurelab_rc.domain.strut_and_tie.region import reported_layout
from structurelab_rc.domain.strut_and_tie.solid_checks import (
    DIAGONAL_TENSION_CATEGORY,
    solid_checks,
    strut_clashes,
    strut_tie_angles,
)
from structurelab_rc.domain.strut_and_tie.strengths import lp_stresses
from structurelab_rc.errors import StructuredError, blocked, incomplete
from structurelab_rc.mechanics.stm.domain import TOLERANCE_FACTOR, effective_domain
from structurelab_rc.mechanics.stm.geometry import START_JOINT, START_LP, GeometryOptions, optimize_geometry
from structurelab_rc.mechanics.stm.ground import GroundStructure, ground_structure
from structurelab_rc.mechanics.stm.layout import LayoutOptions, LayoutResult, StrutCut, optimize_layout
from structurelab_rc.mechanics.stm.solid import PrismDomain, area_nodes, prism
from structurelab_rc.mechanics.stm.solver import OPTIMAL, SolverUnavailable
from structurelab_rc.model.footing import Dowels, Mat
from structurelab_rc.model.pile_cap import CapColumn, PileCap, Starter

CAP_STM = "Cabezal: bielas y tirantes"
DIAGONAL_TENSION = "Cabezal: cortante de las bielas"
TIE_BAND = "Tirante: franja"
COLUMN_BEARING = "Cabezal: aplastamiento en la columna"
INTERIOR = "interior"
_DIM = 3
_BAND_SLACK = 1e-6  # mm
_INITIAL = math.sqrt(3.0)  # member adding desde las diagonales del cubo de la malla (D-198)
_RESIDUAL = 1e-3  # fracción de la carga que pueden tomar los apoyos de estabilidad sin aviso
_AXES = ("x", "y")
_PLAN_AXES = ((1.0, 0.0, 0.0), (0.0, 1.0, 0.0))  # el desempate hacia los tirantes en x e y (D-201)
_PREFERENCE = 1e-6  # ε del desempate: no cambia el volumen más que esto
_PLATE_LEVEL = 0.5  # mm: un nudo en el nivel de una placa (la tolerancia de cabida de solid_checks), D-204
_LEVEL_PASSES = 5  # D-201: el STM inicial y hasta cuatro repeticiones con los nudos en el centroide de las franjas
_EXACT = 1e-6  # mm: la cota y la línea de las barras de la columna que supone el modelo son las del armado (D-213)
_LEVEL_TOLERANCE = 5.0  # mm: lo que el centroide de una franja puede quedar sobre los nudos sin repetir el STM
_REPAIRS = 4  # repeticiones del modelo sin las bielas que no caben o llegan muy cerca de un tirante (D-225)
_REPAIR_COST = 1.1  # lo que puede crecer el volumen en ellas; con más, las fuerzas dan un rodeo (medido, D-225)
_ANGLE_SLACK = 1e-9  # grados: la tolerancia de la verificación del ángulo
_LAYER_STEP = 50.0  # mm: cada subida de la capa intermedia sobre z_min cuando ahí el modelo no cumple (D-210)
_LAYER_RISES = 5  # subidas de la capa que se prueban después de z_min (D-210)
_HYPOTHESIS = ("Hipotesis del modulo: brazo 2d − h = {lever:.0f} mm (nudos inferiores en el centroide del refuerzo inferior, a "
               "h − d = {bottom:.0f} mm de la cara inferior, y superiores a la misma distancia de la cara superior), "
               "conservador frente a MNL-17 E5 (29 in con este criterio, 29.5 in en el libro); reacciones del cabezal "
               "rigido (guia CRSI, como E5) con la mala ubicacion (+ΔR); tirantes horizontales solo en las franjas de "
               "pilote a pilote, del ancho del pilote, y en la malla si con ellas no hay equilibrio "
               "(D-224), y verticales solo bajo la columna o sobre un pilote (D-201)")


@dataclass(frozen=True)
class DiagonalShear:
    """ACI 23.4.4 en una cara: caso, eje (0: x, 1: y), cara, Vu (N), φ·límite (N), tanθ, λs, bw y d (mm)."""

    case: str
    axis: int
    face: str
    vu: float
    capacity: float
    tan_theta: float
    lam_s: float
    bw: float
    d: float


@dataclass(frozen=True)
class CapScenario:
    """El modelo de un escenario (D-202): su rótulo (E1, E2…), sus casos mayorados, su layout, sus cargas por caso, sus
    placas y sus avisos."""

    label: str
    cases: tuple[str, ...]
    layout: LayoutResult
    loads: tuple[tuple[float, ...], ...]
    plates: tuple[tuple[str, AreaPlate], ...]
    warnings: tuple[str, ...] = ()


@dataclass(frozen=True)
class CapStm:
    """El STM de un cabezal: estado, verificaciones (con el miembro del cabezal), niveles de los nudos (mm), la fila de la
    Tabla 23.4.3(a) o la categoría de C-A.3.2 de las bielas interiores, layout, cargas por caso mayorado, rótulos de los
    casos, placas con su rótulo, 23.4.4 por cara, avisos, si el perfil permite el STM, el armado propuesto (D-201) y el
    cabezal con ese armado (la malla de fondo y las franjas), que usan las demás verificaciones, el resultado y el despiece."""

    status: Status
    checks: tuple[Check, ...]
    levels: tuple[float, float] = (0.0, 0.0)
    row: str = ""
    layout: LayoutResult | None = None
    loads: tuple[tuple[float, ...], ...] = ()
    cases: tuple[str, ...] = ()
    plates: tuple[tuple[str, AreaPlate], ...] = ()
    diagonal: tuple[DiagonalShear, ...] = ()
    warnings: tuple[str, ...] = ()
    permitted: bool = True
    reinforcement: CapReinforcement = CapReinforcement()
    cap: PileCap | None = None
    scenarios: tuple[CapScenario, ...] = ()  # D-202: un modelo por escenario (vacío con un solo modelo)
    tension: tuple[str, ...] = ()  # D-210: los casos con alguna esquina de la columna en tracción
    entries: tuple[tuple[str, str, ColumnEntry], ...] = ()  # D-215: caso, columna y cómo entra
    layer: float | None = None  # D-210: la cota de la capa intermedia, si el modelo la admite (mm sobre la cara inferior)
    hung: float | None = None  # D-225: la cota de la capa de los pilotes en tracción, si el modelo la admite (mm)
    unanchored: tuple[str, ...] = ()  # D-225: los pilotes cuyas barras no se anclan en el modelo
    pulling: tuple[str, ...] = ()  # D-225: los pilotes en tracción en algún caso
    lift: float = 0.0  # D-216: lo que suben las barras inferiores para que su centroide quede en los nudos (mm)
    cut: int = 0  # D-214: los modelos, de todos los intentos, que cortó el tope de la optimización geométrica

    @property
    def has_model(self) -> bool:
        return self.layout is not None or bool(self.scenarios)


def _stop(cap: PileCap, status: Status, error: StructuredError, clause: str = "") -> CapStm:
    return CapStm(status, (Check(CAP_STM, status, (error,), clause=clause, member=cap.id),))


# D-210: lo que la capa intermedia no arregla (la resistencia y el refuerzo de las bielas, 23.4.4 y el aplastamiento); si algo
# de esto falla sin ella, no se intenta
_BEYOND_THE_LAYER = frozenset({STRUT, DISTRIBUTED, DIAGONAL_TENSION, COLUMN_BEARING})


Starters = tuple[tuple[Starter, ...], ...]  # por columna, las barras que entran al cabezal (D-213)


@dataclass(frozen=True)
class _Dowelling:
    """Las barras verticales que supone un modelo (D-210, D-213): por columna, sus grupos y la distancia de su eje a la línea por
    donde entra la tracción; la cota de la capa intermedia y la de la capa de los pilotes (D-225; None: sin ella) y los avisos."""

    starters: Starters
    lines: tuple[tuple[float, float], ...]
    layer: float | None
    notices: tuple[str, ...]
    hung: float | None = None

    def matches(self, other: _Dowelling) -> bool:
        """Si los dos ponen la tracción en la misma línea y la capa en la misma cota (_EXACT)."""
        pairs = [(a, b) for mine, theirs in zip(self.lines, other.lines, strict=True) for a, b in zip(mine, theirs, strict=True)]
        pairs += [(a, b) for a, b in ((self.layer, other.layer), (self.hung, other.hung)) if a is not None and b is not None]
        return all(abs(a - b) <= _EXACT for a, b in pairs)


def initial_starters(basis: Basis, cap: PileCap, alone: bool) -> Starters:
    """Las barras que supone la primera pasada (D-213): las de la columna y los pasadores declarados, sobre la malla de cap; con
    alone, los pasadores toman toda la tracción y, sin declararlos, son los menores permitidos."""
    diameters = {spec.designation: spec.diameter_mm for spec in basis.bars}
    smallest = min((name for name in cap.stm.reinforcement.bars if name in diameters), key=lambda name: diameters[name])
    least = Dowels(designation=smallest, count=4, end="hook90") if alone else None
    return tuple(place_starters(basis, cap, column, column.dowels or least, alone) for column in cap.columns)


def _dowelling(basis: Basis, cap: PileCap, starters: Starters, rise: float | None,
               hung: float | None = None) -> _Dowelling | StructuredError:
    """La línea de la tracción de cada columna y, con rise, la cota de la capa: rise (mm) sobre z_min = la cota del gancho más alto más el
    mayor ℓdh de los grupos que toman la tracción, sin contar la zona nodal extendida (conservador, D-210, D-213). hung, la
    cota de la capa de los pilotes (D-225)."""
    specs = {spec.designation: spec for spec in basis.bars}
    lines, notices, needs = [], [], []
    for column, own in zip(cap.columns, starters, strict=True):
        lines.append(centroid_line(basis, own))
        if column.bars is not None:
            _, notice = column_bar_line(basis.profile.detailing, basis.bars, (column.cx, column.cy), column.cover, column.bars.designation)
            notices += [f"columna {column.id}: {notice}"] if notice else []
        for item in own:
            if rise is None or not item.tension:
                continue
            length = tie_development(basis, TieBars(item.designation, 1, cap.bottom_cover, end=item.end, cover=cap.cover),
                                     specs[item.designation])
            if isinstance(length, StructuredError):
                return length
            needs.append(item.seat + length.length)
    return _Dowelling(starters, tuple(lines), max(needs) + rise if rise is not None and needs else None, tuple(notices), hung)


def _allowed(basis: Basis, cap: PileCap, analysis: CapAnalysis) -> CapStrength | CapStm:
    """Lo que el STM necesita antes de armar el modelo: el permiso del perfil (D-200), las barras de cada columna (D-213) y los
    casos mayorados. Devuelve la d y el λ del cabezal o el STM detenido con su motivo."""
    rules = basis.profile.pile_cap
    clause = rules.clauses()["strut_and_tie"]
    depth_above = cap.h - cap.pile.embedment
    offset = max(min(math.dist((pile.x, pile.y), (c.offset_x, c.offset_y)) for c in cap.columns) for pile in cap.piles)
    if not rules.strut_and_tie_permitted(offset, depth_above):
        message = (f"{clause}: un pilote a {offset:.0f} mm del eje de la columna, mas de 2 veces la altura sobre "
                   f"el pilote ({depth_above:.0f} mm); el cabezal se verifica por secciones")
        return replace(_stop(cap, Status.BLOCKED, blocked(message, member=cap.id), clause), permitted=False)
    if (stopped := seismic_stop(basis)) is not None:  # D-226: sin el Ωo del sismo no se busca un modelo que no se puede verificar
        return _stop(cap, stopped.status, replace(stopped.errors[0], details={"member": cap.id}), stopped.clause)
    undeclared = [column.id for column in cap.columns if column.bars is None]
    if undeclared:  # decisión del usuario (D-213): no se suponen
        message = (f"Faltan las barras de la columna {', '.join(undeclared)} (columns[].bars): con el STM entran al cabezal con su "
                   "gancho y toman su traccion (D-213)")
        return _stop(cap, Status.INCOMPLETE, incomplete(message, member=cap.id))
    strength = cap_strength(basis, cap)
    if isinstance(strength, StructuredError):
        return _stop(cap, Status.BLOCKED, strength)
    if not analysis.factored:
        return _stop(cap, Status.INCOMPLETE, incomplete("El cabezal no tiene casos mayorados", member=cap.id))
    return strength


def cap_stm(basis: Basis, cap: PileCap, analysis: CapAnalysis, run: Run | None = None) -> CapStm:
    """El STM del cabezal (D-200): permiso del perfil, 23.4.4 por dirección, layout 3D y verificaciones de F7b. run resuelve los
    modelos de los escenarios (por omisión, en este proceso); ninguno se resuelve dos veces (D-214)."""
    layouts = Layouts(basis, run or solve_layouts)
    built = _searched(basis, cap, replace(analysis, layouts=layouts))
    if not layouts.cut:
        return built
    notice = (f"El tope de tiempo de la optimización geométrica (stm.time_limit) cortó {layouts.cut} modelos de los probados: con más "
              "tiempo el resultado podría ser otro (D-214)")
    return replace(built, cut=layouts.cut, warnings=(*built.warnings, notice))


def _searched(basis: Basis, cap: PileCap, analysis: CapAnalysis) -> CapStm:
    """El STM sin malla distribuida y, con los pilotes en una fila, otra vez con la malla de las caras laterales (D-229) si una biela no
    está restringida a los lados (ACI 23.5.3(b): la malla es obligatoria) o si no cumple 23.4.4 (queda solo si lo resuelve, λs = 1)."""
    built = _layered(basis, cap, analysis)
    unrestrained = any(check.name == DISTRIBUTED and check.status is Status.BLOCKED for check in built.checks)
    if built.cap is None or not (unrestrained or DIAGONAL_TENSION in _failed(built)):
        return built
    mesh = propose_side_mesh(basis, built.cap)
    if mesh is None:
        return built
    meshed = _layered(basis, cap.model_copy(update={"side_mesh": mesh}), analysis)
    return meshed if meshed.has_model and (unrestrained or DIAGONAL_TENSION not in _failed(meshed)) else built


def _layered(basis: Basis, cap: PileCap, analysis: CapAnalysis) -> CapStm:
    """El STM sin la capa intermedia y, si hace falta, con ella (D-210)."""
    strength = _allowed(basis, cap, analysis)
    if isinstance(strength, CapStm):
        return strength
    # D-201 (decisión del usuario): los nudos inferiores van en el centroide ponderado de las franjas inferiores (D-185);
    # si se aparta del nivel supuesto (al principio, el de la malla provisional), el STM se repite con ese nivel, hasta
    # _LEVEL_PASSES veces; si no converge o el brazo 2d − h deja de ser positivo, FAIL con el motivo.
    base = _anchored(basis, cap, analysis, strength, (initial_starters(basis, cap, False), None, cap.h - strength.depth))
    if not base.tension or base.status is not Status.FAIL or _failed(base) & _BEYOND_THE_LAYER:
        return base
    return _with_layer(basis, cap, analysis, strength, base)


def _hung_level(basis: Basis, cap: PileCap) -> float | None:
    """La cota más alta donde las barras del pilote ya están ancladas (D-225): el final de la barra, bajo la pila superior (D-213), menos
    su ℓdh (ACI 25.4.3, NSR-10 C.12.5), sin contar la zona nodal extendida (conservador, como la capa intermedia, D-210). None sin
    barras o si el gancho no está implementado para ellas."""
    bars = cap.pile.anchorage
    if bars is None:
        return None
    spec = next(item for item in basis.bars if item.designation == bars.designation)
    length = tie_development(basis, TieBars(bars.designation, 1, cap.bottom_cover, end="hook90", cover=cap.cover), spec)
    return None if isinstance(length, StructuredError) else pile_bar_end(basis, cap, cap.top) - length.length


def _anchored(basis: Basis, cap: PileCap, analysis: CapAnalysis, strength: CapStrength,  # noqa: PLR0913
              given: tuple[Starters, float | None, float], *, hung: float | None = None) -> CapStm:
    """_settled con los tirantes sobre los pilotes hasta donde sus barras se anclan (D-225): si en el modelo llegan a los nudos superiores
    y ahí no se anclan, se repite con esa cota de tope (hung) y, en los escenarios con un pilote en tracción, con una capa de franjas de
    pilote a pilote en ella. Si así no hay modelo, el primero con el motivo. Con hung, desde el principio."""
    if hung is not None:
        return _settled(basis, cap, analysis, strength, given, hung=hung)
    built = _settled(basis, cap, analysis, strength, given)
    level = _hung_level(basis, built.cap) if built.unanchored and built.cap is not None else None
    if level is None or built.cap is None:
        return built
    starters = tuple(column.starters for column in built.cap.columns)
    held = _settled(basis, cap, analysis, strength, (starters, given[1], built.reinforcement.depth or given[2]), hung=level)
    if held.has_model:
        return held
    first, *rest = built.checks
    note = f"{first.note}. Con los tirantes de los pilotes solo hasta {level:.0f} mm tampoco: {_reasons(held)} (D-225)"
    return replace(built, checks=(replace(first, note=note), *rest))


def _with_layer(basis: Basis, cap: PileCap, analysis: CapAnalysis, strength: CapStrength, base: CapStm) -> CapStm:
    """La columna en tracción que no cierra con el acero horizontal solo abajo y arriba (base): con la capa intermedia (D-210).
    Primero con las barras de la columna; si así falla el anclaje o el ángulo, con los pasadores tomando toda la tracción
    (D-213, decisión del usuario). Si nada cumple, base con los motivos."""
    start = base.reinforcement.depth or cap.h - strength.depth
    stacked = cap if base.cap is None else cap.model_copy(update={"bottom": base.cap.bottom})
    settled = initial_starters(basis, stacked, False) if base.cap is None else tuple(column.starters for column in base.cap.columns)
    tried = _raised(basis, cap, analysis, strength, (settled, start, _RISES, base.hung))
    reasons = [_tried_text("Con la capa intermedia tampoco cumple", tried, "D-210")]
    if tried[-1].status is not Status.PASS and any(_unanchored(built) for built in tried):
        held = next((built.hung for built in reversed(tried) if built.hung is not None), base.hung)
        rises = (None, *_RISES) if _failed(base) <= {TIE_ANCHOR, CAP_STM} else _RISES
        tried = _raised(basis, cap, analysis, strength, (initial_starters(basis, stacked, True), start, rises, held))
        reasons.append(_tried_text("Con pasadores que toman toda la tracción tampoco", tried, "D-213"))
    if tried[-1].status is Status.PASS:
        return tried[-1]
    first, *rest = base.checks
    return replace(base, checks=(replace(first, note=". ".join((first.note, *reasons))), *rest))


_RISES: tuple[float | None, ...] = tuple(step * _LAYER_STEP for step in range(_LAYER_RISES + 1))


def _failed(built: CapStm) -> set[str]:
    return {check.name for check in built.checks if check.status is not Status.PASS}


def _unanchored(built: CapStm) -> bool:
    """Si un intento falla por el anclaje o el ángulo de un tirante, o porque la capa a z_min no cabe bajo los nudos superiores: lo
    que pueden arreglar unas barras de menor diámetro (D-213)."""
    return bool(_failed(built) & {TIE_ANCHOR, ANGLE}) or (built.status is Status.INCOMPLETE and not built.has_model)


def _raised(basis: Basis, cap: PileCap, analysis: CapAnalysis, strength: CapStrength,
            given: tuple[Starters, float, Sequence[float | None], float | None]) -> list[CapStm]:
    """El STM con la capa intermedia en el nivel más bajo que cumple (D-210, decisión del usuario): en z_min y, si no cumple,
    cada _LAYER_STEP hacia arriba, hasta _LAYER_RISES veces; las barras quedan ancladas en todos. Devuelve los intentos: el último
    es el que cumple, si alguno. given = (las barras supuestas de cada columna, la distancia de partida de los nudos a la cara
    inferior, las subidas que se prueban, None sin la capa, y el tope de los tirantes de los pilotes, si ya hizo falta: el del primer
    intento que lo pide sigue en los demás, D-225)."""
    starters, start, rises, hung = given
    tried: list[CapStm] = []
    for rise in rises:
        tried.append(_anchored(basis, cap, analysis, strength, (starters, rise, start), hung=hung))
        hung = hung if tried[-1].hung is None else tried[-1].hung
        if tried[-1].status in {Status.PASS, Status.BLOCKED}:  # BLOCKED: no implementado, no depende del nivel
            break
    return tried


def _tried_text(lead: str, tried: Sequence[CapStm], decision: str) -> str:
    levels = [built.layer for built in tried if built.layer is not None]
    where = f", con la capa entre {min(levels):.0f} y {max(levels):.0f} mm" if levels else ""
    return f"{lead}: {_reasons(tried[0])}{where} ({decision})"


def _reasons(built: CapStm) -> str:
    """Las verificaciones que no cumplen, con cuántas veces, o el motivo de que no haya modelo."""
    failed = [check.name for check in built.checks if check.status is not Status.PASS and check.name != CAP_STM]
    if not failed:
        return "; ".join(dict.fromkeys(e.message for check in built.checks for e in check.errors)) or "sin modelo"
    return ", ".join(f"{name} ({failed.count(name)})" for name in dict.fromkeys(failed))


def _settled(basis: Basis, cap: PileCap, analysis: CapAnalysis, strength: CapStrength,  # noqa: PLR0913
             given: tuple[Starters, float | None, float], *, hung: float | None = None) -> CapStm:
    """El STM con los nudos inferiores en el centroide de sus franjas (D-201) y, con la columna en tracción, sus barras en la línea y
    a la cota del armado que propone (D-213); given = (barras supuestas de cada columna, la subida de la capa intermedia sobre
    z_min, o None sin ella, y la distancia de partida de los nudos a la cara inferior, D-210). Cada pasada supone lo que propuso
    la anterior; con hung (la cota supuesta de la capa de los pilotes, D-225), la capa baja si las barras del pilote o
    la pila superior que resultan lo piden, y no vuelve a subir: donde se anclan de más también cumplen. Si en _LEVEL_PASSES no
    coinciden, las barras suben hasta los nudos de una de ellas (_lifted, D-216) y, si no se puede, FAIL con el motivo."""
    starters, rise, needed = given
    reason = ""
    passes: list[tuple[float, float, Starters]] = []  # nudos supuestos, centroide que resulta y barras de la columna
    for _ in range(_LEVEL_PASSES):
        distance = needed
        assumed = _dowelling(basis, cap, starters, rise, hung)
        if isinstance(assumed, StructuredError):
            return _stop(cap, Status.BLOCKED, assumed)
        built = _cap_model(basis, cap, analysis, replace(strength, depth=cap.h - distance), assumed)
        if not built.has_model or built.cap is None:
            return built
        needed = built.reinforcement.depth or distance  # sin franjas inferiores, los nudos quedan donde estaban
        starters = tuple(column.starters for column in built.cap.columns)
        passes.append((distance, needed, starters))
        hung = _lowered(basis, built.cap, hung)
        proposed = _dowelling(basis, cap, starters, rise, hung)
        if isinstance(proposed, StructuredError):
            return _stop(cap, Status.BLOCKED, proposed)
        located = not (built.tension or hung is not None) or assumed.matches(proposed)
        if located and abs(needed - distance) <= _LEVEL_TOLERANCE:
            return built
        if cap.h - 2 * needed <= 0:
            return _unconverged(cap, built, f"con los nudos en el centroide de las franjas ({needed:.0f} mm de la cara inferior) el "
                                            f"brazo 2d − h = {cap.h - 2 * needed:.0f} mm no es positivo")
        reason = (f"tras {_LEVEL_PASSES} pasadas el centroide de las franjas ({needed:.1f} mm de la cara inferior) no coincide con el "
                  f"nivel de los nudos ({distance:.1f} mm) a {_LEVEL_TOLERANCE:.0f} mm" if located else
                  f"tras {_LEVEL_PASSES} pasadas la cota del gancho o la línea de las barras de la columna o del pilote que supone el "
                  "modelo no son las del armado que propone (D-213)")
    return _lifted(basis, cap, analysis, strength, (passes, rise, hung)) or _unconverged(cap, built, reason)


def _lowered(basis: Basis, cap: PileCap, hung: float | None) -> float | None:
    """La cota de la capa de los pilotes para el armado que resulta (D-225): la supuesta o, si con él se anclan más abajo, esa."""
    level = None if hung is None else _hung_level(basis, cap)
    return hung if hung is None or level is None else min(hung, level)


def _lifted(basis: Basis, cap: PileCap, analysis: CapAnalysis, strength: CapStrength,
            given: tuple[Sequence[tuple[float, float, Starters]], float | None, float | None]) -> CapStm | None:
    """El STM de la pasada cuyas barras quedan debajo de los nudos por menos distancia, con todo el refuerzo inferior subido hasta
    ellos (D-216, decisión del usuario): el eje del refuerzo coincide con el del tirante (ACI 23.8.1, NSR-10 C-A.4.2). Las pasadas
    oscilan porque las capas son un número entero. El nivel de los nudos no cambia; la subida se corrige si con ella cambian las
    barras elegidas. given = (las pasadas, la subida de la capa intermedia, la
    cota de la de los pilotes, D-225). None si en ninguna quedan debajo o si esa no cierra."""
    passes, rise, hung = given
    below = [item for item in passes if item[0] - item[1] > _LEVEL_TOLERANCE]
    if not below:
        return None
    distance, centroid, own = min(below, key=lambda item: item[0] - item[1])
    lift = distance - centroid
    for _ in range(_LEVEL_PASSES):
        raised = cap.model_copy(update={"bottom_cover": cap.bottom_cover + lift})
        assumed = _dowelling(basis, raised, own, rise, hung)
        if isinstance(assumed, StructuredError):
            return None
        built = _cap_model(basis, cap, analysis, replace(strength, depth=cap.h - distance), assumed, lift=lift)
        if not built.has_model or built.cap is None:
            return None
        own = tuple(column.starters for column in built.cap.columns)
        hung = _lowered(basis, built.cap, hung)
        proposed = _dowelling(basis, raised, own, rise, hung)
        gap = distance - (built.reinforcement.depth or distance)
        if abs(gap) <= _EXACT and not isinstance(proposed, StructuredError) and (not (built.tension or hung is not None)
                                                                                 or assumed.matches(proposed)):
            return built
        lift += gap
        if lift < 0:
            return None
    return None


def _unconverged(cap: PileCap, built: CapStm, reason: str) -> CapStm:
    """El último STM con un FAIL que explica por qué los nudos no quedaron en el centroide de las franjas (D-201)."""
    check = Check(CAP_STM, Status.FAIL, member=cap.id,
                  note=f"Nivel de los nudos (hipotesis del modulo): {reason}; aumentar h, las barras permitidas o max_layers")
    return replace(built, status=Status.FAIL, checks=(*built.checks, check))


def _pulled_piles(cap: PileCap, items: Sequence[FactoredCap]) -> tuple[str, ...]:
    """Los pilotes que quedan en tracción en alguno de los casos."""
    return tuple(pile.id for index, pile in enumerate(cap.piles) if any(item.reaction(index) < 0 for item in items))


def _no_room(dowels: _Dowelling, bottom: float, top: float) -> str | None:
    """Por qué las cotas de los nudos y de las capas (la de los pilotes, solo si alguno tira) no caben una sobre otra; None si caben."""
    if top <= bottom:
        return f"El brazo 2d − h = {top - bottom:.0f} mm no es positivo: el cabezal es muy delgado para el STM"
    if dowels.hung is not None and dowels.hung <= max(bottom, dowels.layer or 0.0):
        return (f"La capa de los pilotes en tracción ({dowels.hung:.0f} mm) no queda encima de las otras: sus barras no desarrollan en el "
                "cabezal")
    if dowels.layer is not None and dowels.layer >= top:
        return (f"La capa intermedia ({dowels.layer:.0f} mm) no cabe bajo los nudos superiores ({top:.0f} mm): las barras verticales no "
                "desarrollan en el cabezal")
    return None


def _head(basis: Basis, cap: PileCap, levels: tuple[float, float], lift: float) -> Check:
    """La fila del STM del cabezal con sus hipótesis: la cota de los nudos (levels), el Ωo del sismo (D-226) y lo que suben las barras
    inferiores (lift, D-216)."""
    bottom, top = levels
    notes = [_HYPOTHESIS.format(lever=top - bottom, bottom=bottom)]
    if seismic := seismic_note(basis):
        notes.append(seismic)
    if lift:
        notes.append(f"Las barras inferiores suben {lift:.1f} mm, con soportes más altos, para que su centroide quede en los nudos: "
                     f"recubrimiento inferior de {cap.bottom_cover:.1f} mm (D-216)")
    return Check(CAP_STM, Status.PASS, clause=basis.profile.pile_cap.clauses()["strut_and_tie"], member=cap.id, note=". ".join(notes))


def _cap_model(basis: Basis, cap: PileCap, analysis: CapAnalysis, strength: CapStrength,  # noqa: PLR0913, PLR0914
               dowels: _Dowelling | None = None, *, lift: float = 0.0) -> CapStm:
    """El STM con los nudos a h − d de las caras (d = strength.depth): 23.4.4, layout, armado propuesto y verificaciones;
    dowels, las barras verticales que supone (por omisión, las declaradas, sin capa intermedia); lift, lo que sube el refuerzo
    inferior (D-216): sus franjas, su malla y lo que se apoya en ellas salen del recubrimiento inferior, que crece eso."""
    if dowels is None:
        assumed = _dowelling(basis, cap, initial_starters(basis, cap, False), None)
        assert isinstance(assumed, _Dowelling)
        dowels = assumed
    declared = cap
    cap = cap.model_copy(update={"bottom_cover": cap.bottom_cover + lift, "columns": tuple(
        column.model_copy(update={"starters": own}) for column, own in zip(cap.columns, dowels.starters, strict=True))})
    clauses = basis.profile.pile_cap.clauses()
    # y la capa de los pilotes, si alguno tira (D-225)
    bottom, top, strips = cap.h - strength.depth, strength.depth, dowels.hung if _pulled_piles(cap, analysis.factored) else None
    if (reason := _no_room(replace(dowels, hung=strips), bottom, top)) is not None:
        return _stop(cap, Status.INCOMPLETE, incomplete(reason, member=cap.id))
    diagonal = _diagonal(basis, cap, analysis.factored, strength, top - bottom)
    code = basis.profile.strut_and_tie
    passes = bool(diagonal) and all(item.vu <= item.capacity for item in diagonal)
    meshed = cap.side_mesh is not None  # D-229
    row = DIAGONAL_TENSION_CATEGORY if passes and not meshed else (code.strut_category(INTERIOR, meshed) or "")
    head = _head(basis, cap, (bottom, top), lift)
    parts = _scenario_parts(cap, analysis.factored)
    entered, entries, bearing = _entered(basis, cap, parts, (bottom, top), dowels.lines)
    pulled = tuple(dict.fromkeys(case for case, _, entry in entries if entry.pulling))
    if any(check.status is Status.FAIL for check in bearing):  # sin equilibrio en la sección no hay modelo (D-215)
        return CapStm(Status.FAIL, (head, *_diagonal_checks(cap, diagonal, clauses), *bearing), (bottom, top), row,
                      diagonal=tuple(diagonal), tension=pulled, entries=entries)
    share = cap.stm.model_copy(update={"time_limit": cap.stm.time_limit / len(parts)})  # D-202: el tope de la GO, repartido
    own = declared if len(parts) == 1 else declared.model_copy(update={"stm": share})
    models = _models(analysis.layouts or Layouts(basis, solve_layouts), own, (parts, entered),
                     ((bottom, top), row, dowels.layer, dowels.hung))
    if isinstance(models, CapStm):
        return replace(models, checks=(head, *_diagonal_checks(cap, diagonal, clauses), *models.checks), levels=(bottom, top), row=row,
                       diagonal=tuple(diagonal), tension=pulled, entries=entries)
    stresses = lp_stresses(basis.profile, basis.materials.fc, basis.materials.fy, category=row or None,
                           concrete=basis.materials.concrete)
    layouts = [built[0] for _, _, built in models]
    real = prism(cap.outline, (), cap.pile.embedment, cap.h)
    offered = partial(propose, basis, cap, layouts, stresses, (bottom, top, dowels.layer, strips),
                      failing=partial(_failing_bottom, basis, cap, analysis))
    # D-203: el extremo y el diámetro de cada franja con el largo que mide la verificación del anclaje
    reach = _reach(basis, models, offered(), (real, _solid(basis, cap, row)))
    proposal = _with_top(basis, cap, analysis, (bool(pulled), bottom), offered(available=reach))
    designed = _designed(cap, proposal)
    found: list[Check] = []
    warnings: list[str] = []
    scenarios: list[CapScenario] = []
    unanchored: list[str] = []  # D-225
    for index, (label, items, (layout, loads, plates, own_warnings)) in enumerate(models):
        details = replace(_solid(basis, designed, row), plates=tuple(plate for _, plate in plates), ties=proposal.scenario_ties[index],
                          chains=proposal.scenario_chains[index])
        names = tuple(item.case.case for item in items)
        for check in solid_checks(basis, layout, real, loads, details):
            found.append(_scenario_check(_relabel(cap, check), label, names))
            unanchored += [item.owner for item in proposal.verticals if item.source == "pile" and item.scenario == index
                           and check.name == TIE_ANCHOR and check.status is Status.FAIL and item.bar == _bar_of(check)]
        warnings += [f"{label}: {warning}" if label else warning for warning in own_warnings]
        if label:
            scenarios.append(CapScenario(label, names, layout, loads, plates, tuple(own_warnings)))
    warnings += [*(dowels.notices if pulled else ()), *proposal.warnings]
    if warnings:
        head = replace(head, note=head.note + ". Avisos: " + "; ".join(warnings))
    checks = (head, *_diagonal_checks(cap, diagonal, clauses), *bearing, *found,
              *leg_checks(basis, designed, any(item.source == "pile" and item.count for item in proposal.verticals)),
              *_proposal_checks(cap, proposal, [label for label, _, _ in models]), *_stack_checks(basis, designed),
              *placing_checks(basis, designed))
    status = Status.FAIL if any(c.status is Status.FAIL for c in checks) else Status.PASS
    if scenarios:
        return CapStm(status, checks, (bottom, top), row, None, (), tuple(item.case.case for item in analysis.factored), (),
                      tuple(diagonal), tuple(warnings), reinforcement=proposal, cap=designed, scenarios=tuple(scenarios), tension=pulled,
                      layer=dowels.layer, entries=entries, lift=lift, hung=dowels.hung, unanchored=tuple(dict.fromkeys(unanchored)),
                      pulling=_pulled_piles(cap, analysis.factored))
    layout, loads, plates, _ = models[0][2]
    return CapStm(status, checks, (bottom, top), row, layout, loads, tuple(item.case.case for item in analysis.factored), plates,
                  tuple(diagonal), tuple(warnings), reinforcement=proposal, cap=designed, tension=pulled, layer=dowels.layer,
                  entries=entries, lift=lift, hung=dowels.hung, unanchored=tuple(dict.fromkeys(unanchored)),
                  pulling=_pulled_piles(cap, analysis.factored))


Models = list[tuple[str, tuple[FactoredCap, ...], Built]]  # por escenario: su rótulo, sus casos y su modelo


def _models(layouts: Layouts, cap: PileCap, scenarios: tuple[Sequence[tuple[str, tuple[FactoredCap, ...]]], Sequence[Entries]],
            given: tuple[tuple[float, float], str, float | None, float | None]) -> Models | CapStm:
    """El modelo de cada escenario, o el primero que no se pudo armar con su rótulo en las notas. scenarios = (rótulo y casos,
    entrada de las columnas); given = (cotas de los nudos inferiores y superiores, fila, cota de la capa intermedia, que solo
    cambia los escenarios con la columna en tracción, D-210, y el tope de los tirantes de los pilotes, que lleva su capa solo en los
    que tienen un pilote en tracción, D-225)."""
    parts, entered = scenarios
    levels, row, layer, hung = given
    tasks = [LayoutTask(cap, items, levels, row, layer if any(entry.pulling for own in entries for entry in own) else None, entries,
                        hung, bool(_pulled_piles(cap, items)))
             for (_, items), entries in zip(parts, entered, strict=True)]
    models: Models = []
    with closing(layouts.solve(tasks)) as solved:
        for (label, items), built in zip(parts, solved, strict=True):
            if isinstance(built, CapStm):
                return replace(built, checks=tuple(replace(check, note=f"{label}: {check.note}" if label else check.note)
                                                   for check in built.checks))
            models.append((label, items, built))
    return models


def _entered(basis: Basis, cap: PileCap, parts: Sequence[tuple[str, tuple[FactoredCap, ...]]], levels: tuple[float, float],
             lines: Sequence[tuple[float, float]]) -> tuple[list[Entries], tuple[tuple[str, str, ColumnEntry], ...], list[Check]]:
    """La entrada de las columnas (D-215): la de cada modelo, la lista de todas con su caso y su columna, y la revisión del concreto
    bajo cada columna."""
    limit = block_limit(basis)
    entered = [_entries(cap, items, levels, lines, limit) for _, items in parts]
    entries = tuple((item.case.case, column.id, entry) for (_, items), group in zip(parts, entered, strict=True)
                    for item, own in zip(items, group, strict=True) for column, entry in zip(cap.columns, own, strict=True))
    return entered, entries, _bearing_checks(basis, cap, entries, limit)


def _failing_bottom(basis: Basis, cap: PileCap, analysis: CapAnalysis, mat: Mat) -> tuple[str, ...]:
    """Las verificaciones por secciones que no cumple una malla inferior propuesta (D-217)."""
    checks = flexure_checks(basis, cap.model_copy(update={"bottom": mat}), analysis)
    return tuple(check.name for check in checks if "malla inferior" in check.name and check.status is Status.FAIL)


def _with_top(basis: Basis, cap: PileCap, analysis: CapAnalysis, given: tuple[bool, float],
              proposal: CapReinforcement) -> CapReinforcement:
    """La propuesta con la malla superior que pide el momento negativo por secciones (D-140, D-210): si sus verificaciones no
    cumplen sin ella y, con la columna en tracción, también la que acompaña a las franjas superiores, que así lleva solo su
    acero de flexión y no el de retracción (lo cubre la inferior, D-140). Con la pila superior definitiva, las barras del pilote
    terminan bajo ella (D-213). Sus barras pasan entre las verticales de la columna (D-221) y toman sus tirantes, si los hay (D-224).
    given = (si la columna tira, la distancia de los nudos a su cara)."""
    pulled, node = given
    designed = _designed(cap, proposal)

    def resists(top: Mat | None) -> bool:
        with_it = designed.model_copy(update={"top": top})
        if failing_directions(basis, with_it, proposal.mesh_ties, node, TOP):
            return False
        checks = flexure_checks(basis, with_it, analysis)
        return not any("malla superior" in check.name and check.status is Status.FAIL for check in checks)

    top = proposal.top
    if not resists(top) or (pulled and top is not None):
        top = top_mesh(basis, cap, top.bands if top is not None else (), resists)
    if top is not None:
        top = clear_top(basis, designed, top)
    ties = with_mesh_ties(basis, designed.model_copy(update={"top": top}), proposal.mesh_ties, node, proposal.scenario_ties)
    return with_pile_ends(basis, cap, replace(proposal, top=top, scenario_ties=ties, tie_bars=ties[0] if ties else {}))


def block_limit(basis: Basis) -> float:
    """El esfuerzo límite del bloque bajo la columna (MPa, D-215): φ·0.85·f'c, el aplastamiento del perfil sin el aumento por
    √(A2/A1) (A2 = A1), con el f'c del cabezal."""
    rules = basis.profile.bearing
    return rules.strength_reduction() * rules.nominal_bearing(basis.materials.fc, 1.0, 1.0)


def _bearing_checks(basis: Basis, cap: PileCap, entries: Sequence[tuple[str, str, ColumnEntry]], limit: float) -> list[Check]:
    """El concreto bajo cada columna (D-215): la fuerza de su bloque de compresión frente a la que admite su área, en el caso que
    gobierna (a igual esfuerzo, el de mayor tracción en las barras). Si en algún caso ningún bloque equilibra P y M, FAIL."""
    clause = basis.profile.bearing.clauses()["bearing"]
    out = []
    for column in cap.columns:
        own = [(case, entry) for case, name, entry in entries if name == column.id]
        short = [case for case, entry in own if not entry.resists]
        if short:
            out.append(Check(COLUMN_BEARING, Status.FAIL, clause=clause, member=cap.id, case=short[0],
                             note=f"Columna {column.id}: el concreto bajo la columna no resiste P y M: aumentar la columna o f'c (con "
                                  f"{limit:.1f} MPa ningún bloque los equilibra en {', '.join(short)}; las barras no toman compresión, "
                                  "D-215)"))
            continue
        case, entry = max(own, key=lambda item: (item[1].stress, sum(item[1].tension)))
        if entry.stress <= 0:
            continue
        force = entry.block
        out.append(Check(COLUMN_BEARING, Status.PASS, clause=clause, member=cap.id, case=case, demand=force,
                         capacity=force * (limit / entry.stress), unit="N",
                         note=f"Columna {column.id}: bloque de compresión de {force / entry.stress:.0f} mm² con {entry.stress:.1f} de "
                              f"{limit:.1f} MPa, en equilibrio con P y M y la tracción de las barras (D-215)"))
    return out


def _solid(basis: Basis, cap: PileCap, row: str) -> SolidDetails:
    """Lo que la verificación necesita de cap sin las placas ni las barras de los tirantes: el recubrimiento, si vale la fila (e) (D-200) y
    la malla de las caras laterales (D-229)."""
    mesh, thickness = side_details(basis, cap)
    return SolidDetails(cover=cap.cover, diagonal_tension=row == DIAGONAL_TENSION_CATEGORY, mesh=mesh, thickness=thickness)


def _reach(basis: Basis, models: Models, proposal: CapReinforcement,
           given: tuple[PrismDomain, SolidDetails]) -> dict[tuple[int, int], float]:
    """El largo disponible para anclar cada tirante (escenario, barra), el que mide la verificación (D-203): se corren las
    verificaciones con el armado provisional y se lee la capacidad de cada «Tirante: anclaje» (el menor de sus extremos;
    no depende del extremo de la barra)."""
    real, common = given
    out: dict[tuple[int, int], float] = {}
    for index, (_, _, (layout, loads, plates, _)) in enumerate(models):
        details = replace(common, plates=tuple(plate for _, plate in plates), ties=proposal.scenario_ties[index],
                          chains=proposal.scenario_chains[index])
        for check in solid_checks(basis, layout, real, loads, details):
            if check.name == TIE_ANCHOR and check.capacity is not None and (bar := _bar_of(check)) is not None:
                out[(index, bar)] = min(out.get((index, bar), math.inf), check.capacity)
    return out


def _bar_of(check: Check) -> int | None:
    """La barra del modelo de una verificación de solid_checks, si es de una."""
    return int(check.member.split()[1]) if check.member.startswith("barra ") else None


def _designed(cap: PileCap, proposal: CapReinforcement) -> PileCap:
    """El cabezal con el armado propuesto (D-201, D-203): la malla de fondo con sus franjas, los pasadores propuestos de
    cada columna, las barras que entran bajo ella con su ubicación (D-213) y el anclaje propuesto del pilote."""
    dowels, starters = dict(proposal.dowels), dict(proposal.starters)
    columns = tuple(column.model_copy(update={"dowels": dowels.get(column.id, column.dowels), "starters": starters.get(column.id, ())})
                    for column in cap.columns)
    pile = cap.pile.model_copy(update={"anchorage": proposal.pile_anchorage}) if proposal.pile_anchorage is not None else cap.pile
    return cap.model_copy(update={"bottom": proposal.bottom or cap.bottom, "top": proposal.top, "columns": columns, "pile": pile,
                                   "middle": proposal.middle, "pile_layer": proposal.pile_layer})


def _scenario_parts(cap: PileCap, factored: Sequence[FactoredCap]) -> list[tuple[str, tuple[FactoredCap, ...]]]:
    """Los escenarios del cabezal (D-202, D-218): los casos mayorados de cada uno (por nombre); con uno solo, sin rótulo."""
    groups = cap.scenario_cases()
    if len(groups) <= 1:
        return [("", tuple(factored))]
    by_name = {item.case.case: item for item in factored}
    return [(f"E{index + 1}", tuple(by_name[name] for name in group if name in by_name)) for index, group in enumerate(groups)]


def _scenario_check(check: Check, label: str, names: Sequence[str]) -> Check:
    """Con escenarios (D-202), la verificación lleva el escenario al principio de la nota y su caso por nombre."""
    if not label:
        return check
    case = check.case
    if case is not None and case.isdigit() and int(case) < len(names):
        case = names[int(case)]
    return replace(check, note=f"{label}: {check.note}" if check.note else label, case=case)


def _proposal_checks(cap: PileCap, proposal: CapReinforcement, labels: Sequence[str] = ("",)) -> list[Check]:
    """Lo que el armado propuesto no resuelve: una franja que no cabe ni con max_layers (FAIL, con la salida) y un tirante
    vertical sin pasadores o sin el anclaje del pilote (INCOMPLETE, D-201); con escenarios, el del vertical en su rótulo."""
    out = []
    for band in proposal.bands:
        if not band.fits:
            out.append(Check(TIE_BAND, Status.FAIL, clause="23.8.1 / C-A.4.2", member=cap.id,
                             note=f"barras {', '.join(map(str, band.bars))}: {band.count} {band.designation} no caben en la franja de "
                                  f"{band.width:.0f} mm ni en {cap.stm.reinforcement.max_layers} capas: aumentar max_layers, la altura "
                                  "o las barras permitidas"))
        if band.offset > _LEVEL_TOLERANCE:  # D-210: el eje del refuerzo es el del tirante (ACI 23.8.1, NSR-10 C-A.4.2)
            out.append(Check(TIE_BAND, Status.FAIL, clause="23.8.1 / C-A.4.2", member=cap.id, demand=band.offset, capacity=_LEVEL_TOLERANCE,
                             unit="mm", note=f"barras {', '.join(map(str, band.bars))}: el tirante se aparta {band.offset:.0f} mm de "
                                             f"la capa {band.face} que lo arma"))
    for vertical in proposal.verticals:
        if vertical.count:
            continue
        missing = "las barras de la columna" if vertical.source == "column" else "pile.anchorage (las barras del pilote ancladas)"
        label = labels[vertical.scenario] if vertical.scenario < len(labels) else ""
        where = f"{label}, barra {vertical.bar}" if label else f"barra {vertical.bar}"
        error = incomplete(f"El tirante vertical ({where}) sobre {vertical.source} {vertical.owner} necesita {missing}", member=cap.id)
        out.append(Check(TIE_BAND, Status.INCOMPLETE, (error,), clause="23.8.1 / C-A.4.2", member=cap.id))
    return out


def _stack_checks(basis: Basis, cap: PileCap) -> list[Check]:
    """FAIL si el paquete de barras de una cara, con sus franjas en niveles, es más alto que el cabezal menos el recubrimiento de la
    otra cara (D-216): puede pasar con muchas franjas que se cruzan. También si dos capas del cabezal, o una y la pila de una cara, ocupan
    la misma altura (D-225)."""
    out = []
    diameters = {spec.designation: spec.diameter_mm for spec in basis.bars}
    spans = [("la pila inferior", 0.0, mat_stack(cap.bottom, basis.bars, cap.bottom_cover).top)]
    for face, layer in cap_layers(cap):
        halves = [layered_height(band.layers, diameters[band.designation], band.layer_spacing) / 2 for band in layer.bands]
        centres = layer_levels(layer, face, diameters)
        spans.append((f"la capa {face}", min(z - half for z, half in zip(centres, halves, strict=True)),
                      max(z + half for z, half in zip(centres, halves, strict=True))))
    spans.append(("la pila superior", pile_bar_end(basis, cap, cap.top), cap.h))
    if len(spans) > 2:  # noqa: PLR2004 - con capas adentro
        out += [Check(TIE_BAND, Status.FAIL, clause="23.8.1 / C-A.4.2", member=cap.id, demand=below[2], capacity=above[1], unit="mm",
                      note=f"las barras de {below[0]} y de {above[0]} ocupan la misma altura: aumentar h (D-225)")
                for below, above in pairwise(sorted(spans, key=lambda item: item[1])) if below[2] > above[1] + _BAND_SLACK]
    for face, mat, start, other in (("inferior", cap.bottom, cap.bottom_cover, cap.cover),
                                    ("superior", cap.top, cap.cover, cap.bottom_cover)):
        if mat is None or (top := mat_stack(mat, basis.bars, start).top) <= cap.h - other:
            continue
        levels = len({band.level for band in mat.bands})
        out.append(Check(TIE_BAND, Status.FAIL, clause="23.8.1 / C-A.4.2", member=cap.id, demand=top, capacity=cap.h - other, unit="mm",
                         note=f"el refuerzo de la cara {face} no cabe en el cabezal: {len(mat.bands)} franjas en {levels} niveles; "
                              "aumentar h"))
    return out


def _relabel(cap: PileCap, check: Check) -> Check:
    """Las verificaciones del cabezal llevan su id como miembro; la barra o el nudo del modelo pasan a la nota."""
    if not check.member:
        return replace(check, member=cap.id)
    note = f"{check.member}: {check.note}" if check.note else check.member
    return replace(check, member=cap.id, note=note)


# --- ACI 23.4.4 por dirección ---


def _diagonal(basis: Basis, cap: PileCap, factored: Sequence[FactoredCap], strength: CapStrength, lever: float) -> list[DiagonalShear]:
    """23.4.4 en las caras de cada columna de cada caso mayorado (decisión del usuario, D-200); vacío en el perfil que no
    tiene el límite. Con la malla de las caras laterales, λs = 1 (23.4.4.1(a), D-229)."""
    rules = basis.profile.pile_cap
    phi = basis.profile.strut_and_tie.strength_reduction()
    fc, d, lam = basis.materials.fc, strength.depth, strength.lam
    out: list[DiagonalShear] = []
    for item in factored:
        for axis in (0, 1):
            for column in cap.columns:
                for plane, outward, label in column_faces_along(column, axis):
                    found = _face(cap, column, (axis, plane, outward), lever)
                    if found is None or item.missing(axis, plane, outward):
                        continue
                    tan_theta, bw = found
                    vu = abs(item.beyond(axis, plane, outward)[0])
                    limit = rules.diagonal_tension_limit(fc=fc, lam=lam, d=d, bw=bw, tan_theta=tan_theta,
                                                         distributed=cap.side_mesh is not None)
                    full = rules.diagonal_tension_limit(fc=fc, lam=lam, d=d, bw=bw, tan_theta=tan_theta, distributed=True)
                    if limit is None or full is None:
                        return []
                    face = label if len(cap.columns) == 1 else f"{label} de {column.id}"
                    out.append(DiagonalShear(item.case.case, axis, face, vu, phi * limit, tan_theta, limit / full, bw, d))
    return out


def _face(cap: PileCap, column: CapColumn, plane: tuple[int, float, float], lever: float) -> tuple[float, float] | None:
    """tanθ de la diagonal proyectada en el plano (de la columna al pilote más lejano más allá de la cara: el menor θ) y bw
    (el ancho del cabezal en la cara); None sin pilotes más allá."""
    axis, at, outward = plane
    centre = (column.offset_x, column.offset_y)[axis]
    arms = [abs((pile.x, pile.y)[axis] - centre) for pile in cap.piles if outward * ((pile.x, pile.y)[axis] - at) > 0]
    if not arms or max(arms) <= 0:
        return None
    span = chord(cap, axis, at)
    bw = span[1] - span[0] if span else (cap.ly if axis == 0 else cap.lx)
    return lever / max(arms), bw


def _diagonal_checks(cap: PileCap, items: Sequence[DiagonalShear], clauses: dict[str, str]) -> list[Check]:
    """Una verificación por dirección, la cara y el caso de mayor razón Vu/φ·límite."""
    out = []
    for axis in (0, 1):
        found = [item for item in items if item.axis == axis]
        if not found:
            continue
        worst = max(found, key=lambda item: item.vu / item.capacity)
        status = Status.PASS if worst.vu <= worst.capacity else Status.FAIL
        if cap.side_mesh is not None:
            row = "con la malla de las caras laterales λs = 1 (23.4.4.1(a)) y las bielas van con la fila (d) de la Tabla 23.4.3(a) (D-229)"
        else:
            row = ("fila (e) de la Tabla 23.4.3(a) si cumplen las dos direcciones" if status is Status.PASS else
                   "no cumple: las bielas interiores van con la fila (f) de la Tabla 23.4.3(a)")
        out.append(Check(DIAGONAL_TENSION, status, clause=clauses["diagonal_tension"], member=cap.id, case=worst.case,
                         demand=worst.vu, capacity=worst.capacity, unit="N",
                         values=(("direccion", float(axis)), ("tan theta", worst.tan_theta), ("lambda s", worst.lam_s),
                                 ("bw", worst.bw), ("d", worst.d)),
                         note=f"Direccion {_AXES[axis]}, cara {worst.face}; θ de la diagonal proyectada en el plano; {row}"))
    return out


# --- Layout ---


def _entries(cap: PileCap, factored: Sequence[FactoredCap], levels: tuple[float, float], lines: Sequence[tuple[float, float]],
             limit: float) -> Entries:
    """La entrada de cada columna en cada combinación (column_entry.enter), con las fuerzas que le deja el equilibrio del cabezal."""
    return tuple(tuple(enter((column.cx, column.cy), line, load, limit, extra)
                       for column, line, (load, extra) in zip(cap.columns, lines, _resultants(cap, item, levels)[1], strict=True))
                 for item in factored)


def solve_layouts(basis: Basis, tasks: Sequence[LayoutTask]) -> Generator[Built | CapStm, None, None]:
    """Los modelos de tasks, uno tras otro en este proceso (layouts.Run, D-214)."""
    for task in tasks:
        yield solve_layout(basis, task)


def solve_layout(basis: Basis, task: LayoutTask) -> Built | CapStm:  # noqa: C901, PLR0914
    """El layout 3D del cabezal (F7a) con las cargas de cada caso mayorado. El armado construible (D-210): el acero horizontal, solo
    en las cotas de sus capas (los nudos de una capa no cambian de cota); con la capa intermedia, el vertical bajo la
    columna, solo por encima de ella; el vertical sobre un pilote, solo hasta donde se anclan sus barras (task.hung, D-225), con una capa
    ahí si algún pilote tira (task.strips)."""
    cap, factored, (bottom, top), row, layer, entries = task.cap, task.factored, task.levels, task.row, task.layer, task.entries
    ceiling, hung, materials = task.hung, task.hung if task.strips else None, basis.materials
    stresses = lp_stresses(basis.profile, materials.fc, materials.fy, category=row or None, concrete=materials.concrete)
    if stresses.status is not Status.PASS:
        return CapStm(stresses.status, (Check(CAP_STM, stresses.status, stresses.errors, member=cap.id),))
    options = cap.stm
    spacing = options.grid_spacing
    piles = tuple((pile.x, pile.y, bottom) for pile in cap.piles)
    # Los puntos de cada columna: en cada combinación, los de su bloque y los de sus barras (D-215).
    entry_points = [tuple(dict.fromkeys((column.offset_x + x, column.offset_y + y, top)
                                        for own in entries for (x, y), _ in own[index].forces))
                    for index, column in enumerate(cap.columns)]
    firsts = tuple(points[0] for points in entry_points if points)
    pulled = tuple(dict.fromkeys((column.offset_x + x, column.offset_y + y) for own in entries
                                 for column, entry in zip(cap.columns, own, strict=True) for x, y in entry.pulling))
    # D-201: la vertical de cada pilote y de las barras que tiran, para que sus tirantes z (anclaje y pasadores) tengan barra aunque
    # no caigan sobre la malla.
    plumb = (*((x, y, top) for x, y, _ in piles), *((x, y, bottom) for x, y in pulled))
    wanted = (*piles, *firsts, *(point for points in entry_points for point in points[1:]), *plumb)
    try:
        domain = PrismDomain(effective_domain(cap.outline, (), cap.cover), bottom, top)
        if layer is not None:  # la capa: las filas y las columnas que pasan por las esquinas traccionadas, con los nudos inferiores
            plan = [node.point for node in domain.grid(spacing) if node.point[2] == bottom] + [p for p in wanted if p[2] == bottom]
            wanted = (*wanted, *_layer_points(basis, cap, (plan, pulled), layer, bottom))
        if hung is not None:
            wanted = tuple(dict.fromkeys((*wanted, *_strip_points(cap, hung, spacing))))
        gs = ground_structure(domain, spacing, wanted, overlapping=options.joint_fraction > 0)
    except ValueError as error:
        return _stop(cap, Status.INCOMPLETE, incomplete(f"No se armo el dominio del STM: {error}", member=cap.id))
    tol = TOLERANCE_FACTOR * max(cap.lx, cap.ly, spacing)
    shape: Literal["rectangle", "circle"] = "circle" if cap.pile.shape == "circular" else "rectangle"
    # Cada pilote en su nudo central y cada columna en sus puntos: cargas concentradas, como E5.
    node_of = dict(zip(wanted, gs.extra_nodes, strict=True))
    loads = tuple(_loads(cap, item, own, task.levels, (node_of, len(gs.nodes))) for item, own in zip(factored, entries, strict=True))
    restraints = _stability(gs, list(gs.extra_nodes[:len(piles) + len(firsts)]), tol)
    # D-224 (decisión del usuario, corrige D-201): los tirantes de las caras van donde el cabezal lleva su armado principal, las franjas
    # de pilote a pilote (ACI 23.8.1, NSR-10 C-A.4.2: el eje del refuerzo es el del tirante) y, solo si con ellas no hay equilibrio,
    # también la malla, en x o en y (design/pile_cap/mesh_ties.py); los de la capa intermedia, en x o en y
    # (D-210); los verticales, solo bajo la columna o sobre un pilote (pasadores o anclaje, D-201).
    layout_options = LayoutOptions(stresses.sigma_t, stresses.sigma_c, initial_length=_INITIAL * spacing,
                                   joint_fraction=options.joint_fraction, vertical_steel_zones=_vertical_zones(cap),
                                   vertical_angle=math.radians(options.chain_angle), preferred_axes=_PLAN_AXES,
                                   preference=_PREFERENCE,
                                   vertical_steel_floors=() if layer is None else ((layer,) * len(cap.columns) + (-math.inf,) * len(piles)),
                                   vertical_steel_ceilings=(() if ceiling is None else
                                                            ((math.inf,) * len(cap.columns) + (ceiling,) * len(piles))),
                                   horizontal_steel_levels=((bottom, False), (top, False), *(() if layer is None else ((layer, True),)),
                                                            *(() if hung is None else ((hung, False),))),
                                   steel_lines=tuple(((a.x, a.y), (b.x, b.y)) for a, b in combinations(cap.piles, 2)))
    # las placas: (rótulo, nudos de origen, centro, tamaño)
    areas: list[PlateArea] = [(f"pilote {pile.id}", [node_of[at]], at, (cap.pile.size, cap.pile.size), shape)
                              for pile, at in zip(cap.piles, piles, strict=True)]
    areas += [(f"columna {column.id}", [node_of[point] for point in points], (column.offset_x, column.offset_y, top),
               (column.cx, column.cy), "rectangle") for column, points in zip(cap.columns, entry_points, strict=True)]
    plates_of = partial(_plates, areas)
    real, common = prism(cap.outline, (), cap.pile.embedment, cap.h), _solid(basis, cap, row)

    def faults(solved: Solved) -> list[StrutCut]:
        details = replace(common, plates=tuple(plate for _, plate in plates_of(solved)))
        return _faults(basis, cap, gs, solved, (details, real))

    try:
        solved: Solved | str = ""
        for mesh in (False, True):
            for initial in (layout_options.initial_length, None):  # None, si el conjunto inicial no ancla los tirantes: el LP completo
                if isinstance(solved, str):
                    solved = _solve_open(cap, (gs, restraints, loads), replace(layout_options, mesh_steel=mesh, initial_length=initial),
                                         (domain, (domain.z0, domain.z1, layer, hung)), faults)
    except SolverUnavailable as error:
        return _stop(cap, Status.BLOCKED, blocked(str(error), member=cap.id))
    if isinstance(solved, str):
        return _stop(cap, Status.INCOMPLETE, incomplete(f"No se obtuvo el modelo de bielas y tirantes: {solved}", member=cap.id))
    layout, loads, origin, warnings = solved
    warnings += _residual(layout, loads, factored)
    return layout, tuple(tuple(load) for load in loads), plates_of(solved), warnings


PlateArea = tuple[str, list[int], tuple[float, float, float], tuple[float, float], Literal["rectangle", "circle"]]


def _plates(areas: Sequence[PlateArea], solved: Solved) -> tuple[tuple[str, AreaPlate], ...]:
    """Las placas de un modelo (D-204): cada una toma sus nudos de origen y todo nudo del modelo dentro de su área y en su nivel (los que la
    optimización geométrica o un cruce dejaron allí); las bielas entre ellos son internas a la zona (D-192)."""
    layout, _, origin, _ = solved
    used = {node for member in layout.members for node in member.nodes}
    out = []
    for name, nodes, centre, size, form in areas:
        inside = {j for j in area_nodes(layout.nodes, centre, size, form, _PLATE_LEVEL) if j in used}
        taken = tuple(sorted({j for j, o in enumerate(origin) if o in nodes} | inside))
        if taken:
            out.append((name, AreaPlate(taken, size, form, centre[:2])))
    return tuple(out)


def _layer_points(basis: Basis, cap: PileCap, given: tuple[Sequence[tuple[float, ...]], Sequence[tuple[float, float]]], layer: float,
                  bottom: float) -> list[tuple[float, float, float]]:
    """Los nudos de la capa intermedia (D-210): las filas y las columnas que pasan por los puntos por donde tira la columna, con los
    nudos inferiores. Un tirante solo puede terminar donde sus barras se anclan (ACI 23.8.2, NSR-10 C-A.4.3): en cada fila, los nudos
    llegan hasta donde la menor barra permitida, con el extremo declarado o el mejor de los posibles, alcanza su longitud de
    desarrollo (D-225). given = (nudos inferiores, puntos por donde tira la columna)."""
    plan, pulled = given
    out: dict[tuple[float, float, float], None] = {}
    for x, y in pulled:
        for axis, at in ((0, y), (1, x)):
            limits = anchored_span(basis, cap, ((x, y), axis), (2 * bottom, layer))
            stops = sorted({point[axis] for point in plan if limits[0] < point[axis] < limits[1]} | {*limits, (x, y)[axis]})
            out |= dict.fromkeys((stop, at, layer) if axis == 0 else (at, stop, layer) for stop in stops)
    return sorted(out)


def _strip_points(cap: PileCap, level: float, spacing: float) -> list[tuple[float, float, float]]:
    """Los nudos de la capa de los pilotes (D-225): sobre las líneas de pilote a pilote, cada spacing o menos."""
    points = []
    for a, b in combinations(cap.piles, 2):
        parts = max(1, math.ceil(math.dist((a.x, a.y), (b.x, b.y)) / spacing - _BAND_SLACK))
        points += [(a.x + (b.x - a.x) * k / parts, a.y + (b.y - a.y) * k / parts, level) for k in range(parts + 1)]
    return points


def _vertical_zones(cap: PileCap) -> tuple[tuple[float, float, float, float], ...]:
    """Las zonas en planta donde una barra vertical puede llevar acero (D-201): cada columna (sus pasadores) y cada pilote
    (su anclaje; el círculo, por el cuadrado circunscrito)."""
    columns = tuple((c.offset_x, c.offset_y, c.cx / 2, c.cy / 2) for c in cap.columns)
    return (*columns, *((p.x, p.y, cap.pile.size / 2, cap.pile.size / 2) for p in cap.piles))


Solved = tuple[LayoutResult, tuple[tuple[float, ...], ...], tuple[int | None, ...], list[str]]


def _solve_open(cap: PileCap, problem: tuple[GroundStructure, dict[int, tuple[bool, ...]], tuple[tuple[float, ...], ...]],
                layout_options: LayoutOptions, given: tuple[PrismDomain, tuple[float | None, ...]],
                faults: Callable[[Solved], list[StrutCut]]) -> Solved | str:
    """El modelo de _solve con una geometría que se pueda verificar (D-225): el LP no sabe que una biela no puede llegar a menos de 25° de
    un tirante de su nudo (ACI 23.2.7, NSR-10 C-A.2.5) ni que dos bielas no pueden ocupar el mismo sitio. Donde pasa (faults), se repite
    sin esas bielas, hasta _REPAIRS veces y sin que el volumen pase de _REPAIR_COST veces el mínimo. Es otro modelo en equilibrio, no otra
    condición. Devuelve el que menos casos deja, el primero si empatan, y las verificaciones dicen lo que quede."""
    solved = _solve(cap, problem, layout_options, given)
    if isinstance(solved, str):
        return solved
    limit = _REPAIR_COST * solved[0].volume
    best, fewest = solved, math.inf
    cuts: dict[StrutCut, None] = {}
    for repair in range(_REPAIRS + 1):
        if repair:
            solved = _solve(cap, problem, replace(layout_options, strut_cuts=tuple(cuts)), given)
        if isinstance(solved, str) or solved[0].volume > limit:
            break
        found = faults(solved)
        if len(found) < fewest:
            best, fewest = solved, len(found)
        if not found:
            break
        cuts |= dict.fromkeys(found)
    return best


def _faults(basis: Basis, cap: PileCap, gs: GroundStructure, solved: Solved, details: tuple[SolidDetails, PrismDomain]) -> list[StrutCut]:
    """Las bielas de un modelo que _solve_open quita (D-225): las que llegan a un tirante con menos del ángulo mínimo y, de cada dos que
    se superponen, la de menor fuerza, con las que salen del mismo nudo a menos de chain_angle de ella."""
    layout, loads, origin, _ = solved
    limit = basis.profile.strut_and_tie.min_strut_tie_angle()
    found = [StrutCut(tuple(layout.nodes[node]), way, math.radians(limit)) for node, _, angle, way in strut_tie_angles(layout)
             if angle < limit - _ANGLE_SLACK]
    for pair in strut_clashes(basis, layout, details[1], loads, details[0]):
        weak = min(pair, key=lambda member: -min(member.forces))
        a, b = (layout.nodes[node] for node in weak.nodes)
        way = tuple((q - p) / math.dist(a, b) for p, q in zip(a, b, strict=True))
        source = next((origin[node] for node in weak.nodes if origin[node] is not None), None)
        if source is not None:
            found.append(StrutCut(tuple(gs.nodes[source]), way, math.radians(cap.stm.chain_angle)))
    return list(dict.fromkeys(found))


def _solve(cap: PileCap, problem: tuple[GroundStructure, dict[int, tuple[bool, ...]], tuple[tuple[float, ...], ...]],
           layout_options: LayoutOptions, given: tuple[PrismDomain, tuple[float | None, ...]]) -> Solved | str:
    """El layout (con la GO si se pide) y el modelo reportado en equilibrio (region.reported_layout): (layout, cargas,
    origen de cada nudo final, avisos), o el motivo si el LP no es óptimo. SolverUnavailable pasa. El área de cada columna es una sola
    zona nodal: las bielas que quedan enteras en ella se cruzan sin nudo (D-215). given = (el prisma, las cotas de las capas)."""
    gs, restraints, loads = problem
    domain, steel = given
    options = cap.stm
    warnings: list[str] = []
    try:
        if options.geometry:
            start = START_JOINT if options.joint_fraction > 0 else START_LP
            geometry = optimize_geometry(gs, restraints, loads, layout_options,
                                         GeometryOptions(spacing=options.grid_spacing, start=start, time_limit=options.time_limit,
                                                         movable=_movable(gs, restraints, loads, steel),
                                                         nodal_areas=tuple(((c.offset_x, c.offset_y, domain.z1), (c.cx, c.cy))
                                                                           for c in cap.columns)),
                                         domain)
            layout, final_loads, origin = geometry.layout, geometry.loads, geometry.origin
            ground, final_restraints = geometry.ground, geometry.restraints
            warnings += list(geometry.warnings)
            final_options = replace(layout_options, joint_fraction=0.0, initial_length=None)
        else:
            layout = optimize_layout(gs, restraints, loads, layout_options)
            final_loads, origin, ground = loads, tuple(range(len(gs.nodes))), gs
            final_restraints, final_options = restraints, layout_options
            warnings += list(layout.warnings)
    except ValueError as error:
        return str(error)
    if layout.status != OPTIMAL:
        return f"el LP no encontro un modelo ({layout.status})"
    layout = reported_layout(ground, final_restraints, final_loads, layout, final_options, warnings)
    return layout, tuple(tuple(load) for load in final_loads), tuple(origin), warnings


def _movable(gs: GroundStructure, restraints: dict[int, tuple[bool, ...]], loads: Sequence[Sequence[float]],
             levels: Sequence[float | None]) -> dict[int, tuple[bool, ...]]:
    """Los nudos de las capas de acero no se mueven en la GO: sus tirantes van por la línea de sus barras (D-210, D-224)."""
    out: dict[int, tuple[bool, ...]] = {}
    for node, point in enumerate(gs.nodes):
        if any(restraints.get(node, ())) or any(load[_DIM * node + axis] != 0.0 for load in loads for axis in range(_DIM)):
            continue
        if any(level is not None and abs(point[2] - level) <= _BAND_SLACK for level in levels):
            out[node] = (False, False, False)
    return out


ColumnLoad = tuple[tuple[float, float, float, float, float], tuple[float, float, float]]  # las de su sección y las del cabezal


def _resultants(cap: PileCap, item: FactoredCap, levels: tuple[float, float]) -> tuple[list[Force], list[ColumnLoad]]:
    """Las fuerzas de un caso (D-200): la de cada pilote y, por columna, las de su sección (N, N·ex, N·ey, Vx, Vy) y la carga del
    cabezal que baja por ella (N, N·ex, N·ey; column_entry.enter).

    Las reacciones de los pilotes (cabezal rígido, con +ΔR) van hacia arriba en su nudo, con su fuerza horizontal (la declarada con
    las cargas de los pilotes; con las de las columnas, el cortante de las columnas repartido por igual, como la guía CRSI). Las
    columnas cierran el equilibrio del cabezal en el nivel de los nudos superiores: la vertical de cada una es la declarada, ajustada
    al total, así que el peso del cabezal, el relleno, las sobrecargas y +ΔR bajan por ellas (conservador, E5 lo desprecia), y el
    cortante, el contrario al de los pilotes. La sección va con P, Mx y My declarados, llevados a ese nivel con su cortante (D-215); lo
    que falta para cerrar los momentos se reparte por igual. Sin las cargas de alguna columna (cargas de los pilotes), todo lo que
    da el equilibrio es de la sección."""
    bottom, top = levels
    forces = item.case.forces
    count, number = len(cap.piles), len(cap.columns)
    known = [load for load in item.case.columns if load is not None]
    shear_x, shear_y = sum(load.vx for load in known), sum(load.vy for load in known)
    # con la mala ubicación del lado de la compresión (+ΔR), como el Vu de 23.4.4 (ajuste del usuario, D-200)
    piles = [(*(forces.shears[index] if cap.from_piles else (-shear_x / count, -shear_y / count)), item.reaction(index))
             for index in range(count)]
    totals = [math.fsum(force[axis] for force in piles) for axis in range(_DIM)]
    declared = [value if (value := item.verticals[i]) is not None else item.case.bearing[i] for i in range(number)]
    whole = sum(value for value in declared if value is not None)
    shares = [(value / whole if whole > 0 and value is not None else 1.0 / number) for value in declared] \
        if all(value is not None for value in declared) and whole > 0 else [1.0 / number] * number
    # Σ(x·Fz − z·Fx) y Σ(y·Fz − z·Fy) de los pilotes y de las columnas en su eje: lo que falta es el momento de las columnas
    about = [math.fsum((*((pile.x, pile.y)[axis] * force[2] - bottom * force[axis] for pile, force in zip(cap.piles, piles, strict=True)),
                        *(-share * ((column.offset_x, column.offset_y)[axis] * totals[2] - top * totals[axis])
                          for column, share in zip(cap.columns, shares, strict=True)))) for axis in range(2)]
    shears = [(-totals[0] * share, -totals[1] * share) for share in shares]
    if len(known) < number or any(totals[2] * share < load.p for share, load in zip(shares, known, strict=True)):
        return piles, [((totals[2] * share, about[0] / number, about[1] / number, *shear), (0.0, 0.0, 0.0))
                       for share, shear in zip(shares, shears, strict=True)]
    lever = cap.h + cap.pedestal_height - top
    own = [(load.p, load.my + lever * load.vx, -load.mx + lever * load.vy) for load in known]
    rest = [(about[axis] - math.fsum(moments[1 + axis] for moments in own)) / number for axis in range(2)]
    return piles, [((*section, *shear), (totals[2] * share - section[0], rest[0], rest[1]))
                   for section, share, shear in zip(own, shares, shears, strict=True)]


def _loads(cap: PileCap, item: FactoredCap, entries: tuple[ColumnEntry, ...], levels: tuple[float, float],
           given: tuple[dict[tuple[float, float, float], int], int]) -> tuple[float, ...]:
    """Las fuerzas nodales de una combinación: las de los pilotes y las de la entrada de cada columna; given = (nudo de cada
    punto, número de nudos)."""
    node_of, size = given
    vector = [0.0] * (_DIM * size)
    applied = [((pile.x, pile.y, levels[0]), force) for pile, force in zip(cap.piles, _resultants(cap, item, levels)[0], strict=True)]
    applied += [((column.offset_x + x, column.offset_y + y, levels[1]), force)
                for column, entry in zip(cap.columns, entries, strict=True) for (x, y), force in entry.forces]
    for point, force in applied:
        for axis, value in enumerate(force):
            vector[_DIM * node_of[point] + axis] += value
    return tuple(vector)


def _stability(gs: GroundStructure, candidates: list[int], tol: float) -> dict[int, tuple[bool, ...]]:
    """Tres apoyos mínimos que quitan los modos rígidos (D-198): x, y, z en el primer pilote; en el más lejano de él, z y
    el eje horizontal perpendicular a la recta que los une (y si se separan más en x, x si no); y z en el nudo más lejano
    de esa recta (un pilote o una columna; si todos están alineados, cualquier nudo de la malla)."""
    a = candidates[0]
    pa = gs.nodes[a]
    b = max(candidates, key=lambda n: math.dist(gs.nodes[n][:2], pa[:2]))
    pb = gs.nodes[b]
    along_x = abs(pb[0] - pa[0]) >= abs(pb[1] - pa[1])
    restraints: dict[int, tuple[bool, ...]] = {a: (True, True, True), b: (False, True, True) if along_x else (True, False, True)}
    length = math.dist(pa[:2], pb[:2]) or 1.0

    def off_line(n: int) -> float:
        p = gs.nodes[n]
        return abs((pb[0] - pa[0]) * (p[1] - pa[1]) - (pb[1] - pa[1]) * (p[0] - pa[0])) / length

    pool = [n for n in candidates if n not in restraints]
    c = max(pool, key=off_line) if pool else None
    if c is None or off_line(c) <= tol:
        c = max((n for n in range(len(gs.nodes)) if n not in restraints), key=off_line)
    restraints[c] = (False, False, True)
    return restraints


def _residual(layout: LayoutResult, loads: Sequence[Sequence[float]], factored: Sequence[FactoredCap]) -> list[str]:
    """Aviso si los apoyos de estabilidad toman más que una fracción de la carga (cargas que no cierran el equilibrio:
    momento que el grupo no resiste, cargas de pilotes sin las de la columna)."""
    out = []
    for k, load in enumerate(loads):
        total = sum(abs(value) for value in load)
        taken = sum(abs(value) for force in layout.reactions[k].values() for value in force)
        if total > 0 and taken > _RESIDUAL * total:
            out.append(f"Los apoyos de estabilidad toman {taken / 1e3:.1f} kN en {factored[k].case.case}: las cargas no cierran el "
                       "equilibrio del cabezal")
    return out
