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
- Tirantes con la malla declarada (o diseñada) del cabezal: las barras de la dirección del tirante cuyo eje cae dentro
  del ancho del pilote, centrado en la línea del tirante (franja angosta: MNL-17 E5, Step 7; ACI 23.8.1 / NSR C-A.4.2).
  Ajuste del usuario al cerrar F7c: en el LP solo las barras alineadas con x o con y (a menos de chain_angle) pueden
  llevar acero (a_t = 0 en las demás, que trabajan solo como bielas). Un tirante sin malla en su cara: FAIL.

Hipótesis del módulo (la norma no las fija):

- Brazo 2d − h: los nudos inferiores en el centroide de la malla inferior (h − d sobre la cara inferior) y los superiores
  a la misma distancia de la cara superior; con MNL-17 E5 (h = 50 in, d = 39.5 in) da 29 in frente a los 29.5 in del
  libro (conservador).
- Cargas: cada pilote en su nudo central con su reacción del cabezal rígido (cap_analysis, guía CRSI, como E5) con la
  mala ubicación del lado de la compresión (+ΔR, como el Vu de 23.4.4; ajuste del usuario) y cada columna en cinco nudos
  que cierran el equilibrio (ver _loads). Tres apoyos mínimos de estabilidad quitan los modos rígidos; su reacción se
  reporta.
- El prisma de la verificación arranca en la cabeza de los pilotes (como E5): el concreto bajo ella rodea al pilote.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass, replace
from typing import Literal

from structurelab_rc.domain.basis import Basis
from structurelab_rc.domain.check import Check
from structurelab_rc.domain.footing.mesh import BarRow, mat_rows
from structurelab_rc.domain.pile_cap.loads import CapAnalysis, FactoredCap, column_faces_along
from structurelab_rc.domain.pile_cap.outline import chord
from structurelab_rc.domain.pile_cap.shear import CapStrength, cap_strength
from structurelab_rc.domain.status import Status
from structurelab_rc.domain.strut_and_tie.chains import tie_chains
from structurelab_rc.domain.strut_and_tie.details import AreaPlate, SolidDetails, TieBars
from structurelab_rc.domain.strut_and_tie.region import reported_layout
from structurelab_rc.domain.strut_and_tie.solid_checks import DIAGONAL_TENSION_CATEGORY, solid_checks
from structurelab_rc.domain.strut_and_tie.strengths import lp_stresses, tie_requirements
from structurelab_rc.errors import StructuredError, blocked, incomplete
from structurelab_rc.mechanics.stm.domain import TOLERANCE_FACTOR, effective_domain
from structurelab_rc.mechanics.stm.geometry import START_JOINT, START_LP, GeometryOptions, optimize_geometry
from structurelab_rc.mechanics.stm.ground import GroundStructure, ground_structure
from structurelab_rc.mechanics.stm.layout import LayoutOptions, LayoutResult, optimize_layout
from structurelab_rc.mechanics.stm.solid import PrismDomain, prism
from structurelab_rc.mechanics.stm.solver import OPTIMAL, SolverUnavailable
from structurelab_rc.model.pile_cap import CapColumn, PileCap

CAP_STM = "Cabezal: bielas y tirantes"
DIAGONAL_TENSION = "Cabezal: cortante de las bielas"
TIE_BAND = "Tirante: franja"
INTERIOR = "interior"
_DIM = 3
_BAND_SLACK = 1e-6  # mm
_INITIAL = math.sqrt(3.0)  # member adding desde las diagonales del cubo de la malla (D-198)
_RESIDUAL = 1e-3  # fracción de la carga que pueden tomar los apoyos de estabilidad sin aviso
_AXES = ("x", "y")
# Las direcciones posibles de los tirantes: x e y (la malla del cabezal) y z (los pasadores de la columna o el anclaje del
# pilote: sin ellos, la tracción de una columna con gran excentricidad no tiene camino; D-200).
_MESH_AXES = ((1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0))
_HYPOTHESIS = ("Hipotesis del modulo: brazo 2d − h = {lever:.0f} mm (nudos inferiores en el centroide de la malla inferior, a "
               "h − d = {bottom:.0f} mm de la cara inferior, y superiores a la misma distancia de la cara superior), "
               "conservador frente a MNL-17 E5 (29 in con este criterio, 29.5 in en el libro); reacciones del cabezal "
               "rigido (guia CRSI, como E5) con la mala ubicacion (+ΔR); tirantes solo en x y en y (la malla); franja del "
               "tirante = ancho del pilote (E5, Step 7)")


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
class CapTie:
    """La franja de un tirante: la barra del layout, la dirección y la malla de la que toma barras ("" si ninguna), la
    línea del tirante y el ancho de la franja (mm), las posiciones de las barras que cuentan, su designación y su número."""

    bar: int
    direction: str
    mat: str
    line: float
    width: float
    positions: tuple[float, ...]
    designation: str
    count: int


@dataclass(frozen=True)
class CapStm:
    """El STM de un cabezal: estado, verificaciones (con el miembro del cabezal), niveles de los nudos (mm), la fila de la
    Tabla 23.4.3(a) o la categoría de C-A.3.2 de las bielas interiores, layout, cargas por caso mayorado, rótulos de los
    casos, placas con su rótulo, franjas de los tirantes, 23.4.4 por cara, avisos y si el perfil permite el STM."""

    status: Status
    checks: tuple[Check, ...]
    levels: tuple[float, float] = (0.0, 0.0)
    row: str = ""
    layout: LayoutResult | None = None
    loads: tuple[tuple[float, ...], ...] = ()
    cases: tuple[str, ...] = ()
    plates: tuple[tuple[str, AreaPlate], ...] = ()
    ties: tuple[CapTie, ...] = ()
    diagonal: tuple[DiagonalShear, ...] = ()
    warnings: tuple[str, ...] = ()
    permitted: bool = True


def tie_band(row: BarRow, line: float, width: float) -> tuple[float, ...]:
    """Las barras de la fila cuyo eje cae dentro de la franja de ancho width centrada en line (D-200)."""
    return tuple(p for p in row.positions if abs(p - line) <= width / 2 + _BAND_SLACK)


def _stop(cap: PileCap, status: Status, error: StructuredError, clause: str = "") -> CapStm:
    return CapStm(status, (Check(CAP_STM, status, (error,), clause=clause, member=cap.id),))


def cap_stm(basis: Basis, cap: PileCap, analysis: CapAnalysis) -> CapStm:
    """El STM del cabezal (D-200): permiso del perfil, 23.4.4 por dirección, layout 3D y verificaciones de F7b."""
    rules = basis.profile.pile_cap
    clauses = rules.clauses()
    depth_above = cap.h - cap.pile.embedment
    offset = max(min(math.dist((pile.x, pile.y), (c.offset_x, c.offset_y)) for c in cap.columns) for pile in cap.piles)
    if not rules.strut_and_tie_permitted(offset, depth_above):
        message = (f"{clauses['strut_and_tie']}: un pilote a {offset:.0f} mm del eje de la columna, mas de 2 veces la altura sobre "
                   f"el pilote ({depth_above:.0f} mm); el cabezal se verifica por secciones")
        stopped = _stop(cap, Status.BLOCKED, blocked(message, member=cap.id), clauses["strut_and_tie"])
        return replace(stopped, permitted=False)
    strength = cap_strength(basis, cap)
    if isinstance(strength, StructuredError):
        return _stop(cap, Status.BLOCKED, strength)
    bottom, top = cap.h - strength.depth, strength.depth
    if top <= bottom:
        return _stop(cap, Status.INCOMPLETE, incomplete(f"El brazo 2d − h = {top - bottom:.0f} mm no es positivo: el cabezal es muy "
                                                        "delgado para el STM", member=cap.id))
    if not analysis.factored:
        return _stop(cap, Status.INCOMPLETE, incomplete("El cabezal no tiene casos mayorados", member=cap.id))
    diagonal = _diagonal(basis, cap, analysis.factored, strength, top - bottom)
    code = basis.profile.strut_and_tie
    passes = bool(diagonal) and all(item.vu <= item.capacity for item in diagonal)
    row = DIAGONAL_TENSION_CATEGORY if passes else (code.strut_category(INTERIOR, False) or "")
    head = Check(CAP_STM, Status.PASS, clause=clauses["strut_and_tie"], member=cap.id,
                 note=_HYPOTHESIS.format(lever=top - bottom, bottom=bottom))
    built = _layout(basis, cap, analysis.factored, (bottom, top), row)
    if isinstance(built, CapStm):
        return replace(built, checks=(head, *_diagonal_checks(cap, diagonal, clauses), *built.checks), levels=(bottom, top), row=row,
                       diagonal=tuple(diagonal))
    layout, loads, plates, warnings = built
    ties, tie_bars, band_checks = _ties(basis, cap, layout, (bottom, top), row)
    chains = tie_chains(layout, [tie.bar for tie in ties], cap.stm.chain_angle)
    details = SolidDetails(cover=cap.cover, plates=tuple(plate for _, plate in plates), ties=tie_bars, chains=chains,
                           diagonal_tension=row == DIAGONAL_TENSION_CATEGORY)
    real = prism(cap.outline, (), cap.pile.embedment, cap.h)
    found = [_relabel(cap, check) for check in solid_checks(basis, layout, real, loads, details)]
    if warnings:
        head = replace(head, note=head.note + ". Avisos: " + "; ".join(warnings))
    checks = (head, *_diagonal_checks(cap, diagonal, clauses), *found, *band_checks)
    status = Status.FAIL if any(c.status is Status.FAIL for c in checks) else Status.PASS
    return CapStm(status, checks, (bottom, top), row, layout, loads, tuple(item.case.case for item in analysis.factored), plates,
                  tuple(ties), tuple(diagonal), tuple(warnings))


def _relabel(cap: PileCap, check: Check) -> Check:
    """Las verificaciones del cabezal llevan su id como miembro; la barra o el nudo del modelo pasan a la nota."""
    if not check.member:
        return replace(check, member=cap.id)
    note = f"{check.member}: {check.note}" if check.note else check.member
    return replace(check, member=cap.id, note=note)


# --- ACI 23.4.4 por dirección ---


def _diagonal(basis: Basis, cap: PileCap, factored: Sequence[FactoredCap], strength: CapStrength, lever: float) -> list[DiagonalShear]:
    """23.4.4 en las caras de cada columna de cada caso mayorado (decisión del usuario, D-200); vacío en el perfil que no
    tiene el límite."""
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
                    limit = rules.diagonal_tension_limit(fc=fc, lam=lam, d=d, bw=bw, tan_theta=tan_theta, distributed=False)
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
        row = ("fila (e) de la Tabla 23.4.3(a) si cumplen las dos direcciones" if status is Status.PASS else
               "no cumple: las bielas interiores van con la fila (f) de la Tabla 23.4.3(a)")
        out.append(Check(DIAGONAL_TENSION, status, clause=clauses["diagonal_tension"], member=cap.id, case=worst.case,
                         demand=worst.vu, capacity=worst.capacity, unit="N",
                         values=(("direccion", float(axis)), ("tan theta", worst.tan_theta), ("lambda s", worst.lam_s),
                                 ("bw", worst.bw), ("d", worst.d)),
                         note=f"Direccion {_AXES[axis]}, cara {worst.face}; θ de la diagonal proyectada en el plano; {row}"))
    return out


# --- Layout ---


Built = tuple[LayoutResult, tuple[tuple[float, ...], ...], tuple[tuple[str, AreaPlate], ...], list[str]]


def _layout(basis: Basis, cap: PileCap, factored: Sequence[FactoredCap], levels: tuple[float, float], row: str) -> Built | CapStm:  # noqa: C901
    """El layout 3D del cabezal (F7a) con las cargas de cada caso mayorado."""
    bottom, top = levels
    materials = basis.materials
    stresses = lp_stresses(basis.profile, materials.fc, materials.fy, category=row or None, concrete=materials.concrete)
    if stresses.status is not Status.PASS:
        return CapStm(stresses.status, (Check(CAP_STM, stresses.status, stresses.errors, member=cap.id),))
    options = cap.stm
    spacing = options.grid_spacing
    try:
        domain = PrismDomain(effective_domain(cap.outline, (), cap.cover), bottom, top)
        piles = tuple((pile.x, pile.y, bottom) for pile in cap.piles)
        columns = tuple((column.offset_x, column.offset_y, top) for column in cap.columns)
        # Cuatro puntos más en cada columna (±c/4): su área recibe el par que cierra el equilibrio.
        quarters = tuple((column.offset_x + sx * column.cx / 4, column.offset_y + sy * column.cy / 4, top)
                         for column in cap.columns for sx, sy in ((-1, -1), (1, -1), (1, 1), (-1, 1)))
        gs = ground_structure(domain, spacing, (*piles, *columns, *quarters), overlapping=options.joint_fraction > 0)
    except ValueError as error:
        return _stop(cap, Status.INCOMPLETE, incomplete(f"No se armo el dominio del STM: {error}", member=cap.id))
    tol = TOLERANCE_FACTOR * max(cap.lx, cap.ly, spacing)
    shape: Literal["rectangle", "circle"] = "circle" if cap.pile.shape == "circular" else "rectangle"
    # Cada pilote en su nudo central y cada columna en sus cinco puntos (centro y ±c/4): cargas concentradas, como E5.
    pile_nodes = [[extra] for extra in gs.extra_nodes[:len(piles)]]
    count = len(cap.columns)
    centres, quarter = gs.extra_nodes[len(piles):len(piles) + count], gs.extra_nodes[len(piles) + count:]
    column_nodes = [[centre, *quarter[4 * i:4 * i + 4]] for i, centre in enumerate(centres)]
    loads = tuple(_loads(cap, item, (pile_nodes, column_nodes), gs) for item in factored)
    restraints = _stability(gs, list(gs.extra_nodes[:len(piles) + len(columns)]), tol)
    # Solo las barras alineadas con x, y (la malla) o z (pasadores o anclaje) llevan acero, a menos de chain_angle (D-200,
    # ajuste del usuario; ACI 23.8.1 / NSR C-A.4.2). Las demás trabajan solo como bielas.
    layout_options = LayoutOptions(stresses.sigma_t, stresses.sigma_c, initial_length=_INITIAL * spacing,
                                   joint_fraction=options.joint_fraction, tie_axes=_MESH_AXES,
                                   tie_angle=math.radians(options.chain_angle))
    try:
        solved = _solve(cap, (gs, restraints, loads), layout_options, domain)
        if isinstance(solved, str):  # el conjunto inicial del member adding no ancla los tirantes: el LP completo
            solved = _solve(cap, (gs, restraints, loads), replace(layout_options, initial_length=None), domain)
    except SolverUnavailable as error:
        return _stop(cap, Status.BLOCKED, blocked(str(error), member=cap.id))
    if isinstance(solved, str):
        return _stop(cap, Status.INCOMPLETE, incomplete(f"No se obtuvo el modelo de bielas y tirantes: {solved}", member=cap.id))
    layout, loads, origin, warnings = solved
    warnings += _residual(layout, loads, factored)
    final = {old: tuple(j for j, o in enumerate(origin) if o in old) for old in map(frozenset, (*pile_nodes, *column_nodes))}
    plates: list[tuple[str, AreaPlate]] = []
    for pile, nodes in zip(cap.piles, pile_nodes, strict=True):
        if final[frozenset(nodes)]:
            plates.append((f"pilote {pile.id}", AreaPlate(final[frozenset(nodes)], (cap.pile.size, cap.pile.size), shape)))
    for column, nodes in zip(cap.columns, column_nodes, strict=True):
        if final[frozenset(nodes)]:
            plates.append((f"columna {column.id}", AreaPlate(final[frozenset(nodes)], (column.cx, column.cy))))
    return layout, tuple(tuple(load) for load in loads), tuple(plates), warnings


Solved = tuple[LayoutResult, tuple[tuple[float, ...], ...], tuple[int | None, ...], list[str]]


def _solve(cap: PileCap, problem: tuple[GroundStructure, dict[int, tuple[bool, ...]], tuple[tuple[float, ...], ...]],
           layout_options: LayoutOptions, domain: PrismDomain) -> Solved | str:
    """El layout (con la GO si se pide) y el modelo reportado en equilibrio (region.reported_layout): (layout, cargas,
    origen de cada nudo final, avisos), o el motivo si el LP no es óptimo. SolverUnavailable pasa."""
    gs, restraints, loads = problem
    options = cap.stm
    warnings: list[str] = []
    try:
        if options.geometry:
            start = START_JOINT if options.joint_fraction > 0 else START_LP
            geometry = optimize_geometry(gs, restraints, loads, layout_options,
                                         GeometryOptions(spacing=options.grid_spacing, start=start, time_limit=options.time_limit),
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


def _spread(vector: list[float], nodes: Sequence[int], force: tuple[float, float, float]) -> None:
    for node in nodes:
        for axis in range(_DIM):
            vector[_DIM * node + axis] += force[axis] / len(nodes)


def _loads(cap: PileCap, item: FactoredCap, areas: tuple[list[list[int]], list[list[int]]], gs: GroundStructure) -> tuple[float, ...]:
    """Las fuerzas nodales de un caso (D-200). Las reacciones de los pilotes (cabezal rígido, con +ΔR) hacia
    arriba en su nudo, con su fuerza horizontal (la declarada con las cargas de los pilotes; con las de las columnas, el
    cortante de las columnas repartido por igual, como la guía CRSI). Las columnas cierran el equilibrio del cabezal: la
    vertical de cada una (la declarada, ajustada al total, así que el peso del cabezal, el relleno y las sobrecargas baja
    por las columnas: conservador, E5 lo desprecia), el cortante contrario al de los pilotes y el par que anula el
    momento resultante, repartido linealmente en sus nudos (sus momentos declarados quedan dentro de ese par, el que
    equilibra las reacciones del cabezal rígido)."""
    pile_nodes, column_nodes = areas
    vector = [0.0] * (_DIM * len(gs.nodes))
    forces = item.case.forces
    count = len(cap.piles)
    columns = [load for load in item.case.columns if load is not None]
    shear_x, shear_y = sum(load.vx for load in columns), sum(load.vy for load in columns)
    for index, nodes in enumerate(pile_nodes):
        horizontal = forces.shears[index] if cap.from_piles else (-shear_x / count, -shear_y / count)
        # con la mala ubicación del lado de la compresión (+ΔR), como el Vu de 23.4.4 (ajuste del usuario, D-200)
        _spread(vector, nodes, (horizontal[0], horizontal[1], item.reaction(index)))
    totals = [sum(vector[axis::_DIM]) for axis in range(_DIM)]
    declared = [value if (value := item.verticals[i]) is not None else item.case.bearing[i] for i in range(len(cap.columns))]
    known = sum(value for value in declared if value is not None)
    shares = [(value / known if known > 0 and value is not None else 1.0 / len(cap.columns)) for value in declared] \
        if all(value is not None for value in declared) and known > 0 else [1.0 / len(cap.columns)] * len(cap.columns)
    for share, nodes in zip(shares, column_nodes, strict=True):
        _spread(vector, nodes, (-totals[0] * share, -totals[1] * share, -totals[2] * share))
    about_x, about_y = _moments(vector, gs)
    for nodes in column_nodes:
        _couple(vector, gs, nodes, (-about_x / len(column_nodes), -about_y / len(column_nodes)))
    return tuple(vector)


def _moments(vector: Sequence[float], gs: GroundStructure) -> tuple[float, float]:
    """Mx = Σ(y·Fz − z·Fy) y My = Σ(z·Fx − x·Fz) de las fuerzas nodales respecto al origen (N·mm)."""
    mx = my = 0.0
    for node, (x, y, z) in enumerate(gs.nodes):
        fx, fy, fz = vector[_DIM * node:_DIM * node + _DIM]
        mx += y * fz - z * fy
        my += z * fx - x * fz
    return mx, my


def _couple(vector: list[float], gs: GroundStructure, nodes: Sequence[int], moment: tuple[float, float]) -> None:
    """Un par (Mx, My) como fuerzas verticales lineales en los nudos (su resultante es nula): Fz = Mx·dy/Σdy² − My·dx/Σdx²,
    con dx y dy desde el centroide de los nudos."""
    xs, ys = [gs.nodes[n][0] for n in nodes], [gs.nodes[n][1] for n in nodes]
    cx, cy = sum(xs) / len(xs), sum(ys) / len(ys)
    sxx, syy = sum((x - cx) ** 2 for x in xs), sum((y - cy) ** 2 for y in ys)
    for node, x, y in zip(nodes, xs, ys, strict=True):
        vector[_DIM * node + 2] += (moment[0] * (y - cy) / syy if syy > 0 else 0.0) - (moment[1] * (x - cx) / sxx if sxx > 0 else 0.0)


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


# --- Tirantes ---


def _ties(basis: Basis, cap: PileCap, layout: LayoutResult, levels: tuple[float, float],
          row: str) -> tuple[list[CapTie], dict[int, TieBars], list[Check]]:
    """La franja de cada tirante en la malla de su dirección y cara (D-200)."""
    bottom, top = levels
    materials = basis.materials
    stresses = lp_stresses(basis.profile, materials.fc, materials.fy, category=row or None, concrete=materials.concrete)
    demands = tie_requirements(layout, stresses).ties
    members = {member.bar: member for member in layout.members}
    tolerance = math.tan(math.radians(cap.stm.chain_angle))
    mats = {"inferior": (cap.bottom, mat_rows(cap, cap.bottom, basis.bars)),
            "superior": (cap.top, mat_rows(cap, cap.top, basis.bars) if cap.top is not None else {})}
    ties, bars, checks = [], {}, []
    for demand in demands:
        a, b = (layout.nodes[n] for n in members[demand.bar].nodes)
        dx, dy, dz = (b[i] - a[i] for i in range(_DIM))
        horizontal = math.hypot(dx, dy)
        if horizontal <= tolerance * abs(dz):
            direction = "z"
        elif abs(dz) <= tolerance * horizontal:
            direction = "x" if abs(dy) <= tolerance * abs(dx) else "y" if abs(dx) <= tolerance * abs(dy) else ""
        else:
            direction = ""
        face = "inferior" if abs((a[2] + b[2]) / 2 - bottom) <= abs((a[2] + b[2]) / 2 - top) else "superior"
        mat, rows = mats[face]
        found = rows.get(direction) if direction in _AXES else None
        if mat is None or found is None:
            reason = {"": "no es paralelo a x, y ni z",
                      "z": "es vertical (pasadores de la columna o anclaje del pilote; su armado queda para F7d)"}.get(
                direction, f"no tiene malla {face}")
            checks.append(Check(TIE_BAND, Status.FAIL, clause="23.8.1 / C-A.4.2", member=cap.id,
                                note=f"barra {demand.bar}: el tirante {reason}; la malla del cabezal no le da refuerzo"))
            ties.append(CapTie(demand.bar, "", "", 0.0, cap.pile.size, (), "", 0))
            # sin barras: «Tirante: area» da FAIL (As = 0), no INCOMPLETE
            bars[demand.bar] = TieBars(cap.bottom.x.designation, 0, cap.h - mats["inferior"][1]["x"].depth, cover=cap.cover)
            continue
        line = (a[1] + b[1]) / 2 if direction == "x" else (a[0] + b[0]) / 2
        positions = tie_band(found, line, cap.pile.size)
        bar_set = getattr(mat, direction)
        depth = cap.h - found.depth  # d se mide desde la cara opuesta: el centroide queda a h − d de su cara
        ties.append(CapTie(demand.bar, direction, face, line, cap.pile.size, positions, found.designation, len(positions)))
        bars[demand.bar] = TieBars(found.designation, len(positions), depth, end=bar_set.end, cover=cap.cover,
                                   clear_spacing=max(bar_set.spacing - found.diameter, 0.0))
    return ties, bars, checks
