"""Desarrollo de las mallas, aplastamiento y pasadores de zapatas aisladas (V3D.3; D-059, D-065).

Desarrollo: desde cada cara de la columna hasta el extremo de la barra, con la longitud disponible menos el
recubrimiento del extremo; la malla superior solo si algún caso produce momento negativo en esa dirección y, con el
STM, la inferior solo si alguno lo produce positivo (D-229). Factores
(D-071): ψe por el recubrimiento de las barras, ψcc de ganchos con el recubrimiento lateral de la barra extrema y el del
extremo, y As requerido/As suministrado con el As de required_mat_area si el perfil lo permite con el nivel sísmico.
Aplastamiento: cara superior de la zapata, A2 del tronco de pirámide 1:2 contenido en la base. Pasadores: área mínima,
anclaje a compresión hasta la malla inferior y la compresión que excede el aplastamiento. Las longitudes salen de
domain/development.py; el aplastamiento y los mínimos, de codes.
"""

from collections.abc import Sequence
from dataclasses import dataclass, replace

from structurelab_rc.domain.basis import Basis
from structurelab_rc.domain.check import Check
from structurelab_rc.domain.development import END_TEXT, BarAnchorage, developed_end, development_check, required_length
from structurelab_rc.domain.footing.flexure import (
    MAT_NAMES,
    FaceMoments,
    SectionRules,
    face_moments,
    footing_rules,
    has_positive_moment,
    required_mat_area,
    top_needed,
)
from structurelab_rc.domain.footing.loads import FactoredCase
from structurelab_rc.domain.footing.mesh import BarRow, mat_rows
from structurelab_rc.domain.status import Status
from structurelab_rc.errors import incomplete
from structurelab_rc.mechanics.polygon import frustum_base
from structurelab_rc.model.combined import CombinedFooting
from structurelab_rc.model.footing import Dowels, Footing, FootingBase, FootingBody
from structurelab_rc.model.pile_cap import PileCap, Starter

BEARING = "Aplastamiento"
DOWELS_AREA = "Pasadores: area minima"
DOWELS_ANCHORAGE = "Pasadores: anclaje a compresion"
DOWELS_EXCESS = "Pasadores: compresion sobre el aplastamiento"


def _available(footing: FootingBody, direction: str, supports: Sequence["Support"]) -> float:
    """Menor distancia de una cara de las columnas al borde, menos el recubrimiento del extremo (con varias columnas, la
    de cualquiera de ellas, D-143)."""
    half = (footing.lx if direction == "x" else footing.ly) / 2
    gaps = []
    for support in supports:
        centre, size = (support.x, support.cx) if direction == "x" else (support.y, support.cy)
        plus, minus = centre + size / 2, centre - size / 2
        gaps.append(min(half - plus, minus + half))
    return min(gaps) - footing.cover


def bar_anchorage(row: BarRow, layout: tuple[str, float, bool], footing: tuple[float, float], excess: float) -> BarAnchorage:
    """Anclaje de una fila de barras de zapata: layout = (extremo declarado, menor separación, malla inferior), footing =
    (h, recubrimiento) y excess = As requerido / As suministrado. La barra extrema queda al recubrimiento de la cara
    lateral y el extremo de la barra, al del extremo. El gancho de 135° se desarrolla como barra recta (D-134)."""
    end, spacing, bottom = layout
    h, cover = footing
    kind, angle = developed_end(end)
    face_cover = h - row.bar_depth - row.diameter / 2  # recubrimiento libre a la cara de la malla
    return BarAnchorage(row.diameter, kind, angle, cb=min(cover + row.diameter / 2, spacing / 2),
                        concrete_below=h - row.bar_depth if bottom else row.bar_depth, clear_cover=min(face_cover, cover),
                        clear_spacing=spacing - row.diameter, side_cover=cover, extension_cover=cover, excess=excess)


def _anchorage(basis: Basis, footing: FootingBody, mat_row: tuple[str, BarRow],
               cases: tuple[list[FaceMoments], SectionRules | None]) -> BarAnchorage:
    mat, row = mat_row
    spec = getattr(footing, mat)
    bar_set = getattr(spec, row.direction)
    spacing = min(bar_set.spacing, bar_set.band_spacing or bar_set.spacing)
    required = required_mat_area(basis.profile, basis.materials, footing, mat_row, cases)
    excess = 1.0 if required is None else min(required / row.area, 1.0)
    return bar_anchorage(row, (bar_set.end, spacing, mat == "bottom"), (footing.h, footing.cover), excess)


def _untensioned(footing: FootingBody, cases: list[FaceMoments], direction: str) -> bool:
    """Si en un cabezal con el STM ningún caso tracciona la malla inferior de una dirección en las caras de la columna, como la transversal
    con los pilotes en una fila: sin tracción calculada no hay qué desarrollar (ACI 25.4.1.1, NSR-10 C.12.1.1; D-229). Los tirantes se
    anclan en su propia verificación."""
    return isinstance(footing, PileCap) and footing.method == "stm" and not has_positive_moment(cases, direction)


def _development_checks(
    basis: Basis, footing: FootingBody, rows: dict[str, dict[str, BarRow]], given: tuple[list[FaceMoments], SectionRules | None],
    supports: Sequence["Support"],
) -> list[Check]:
    cases, rules = given[0], given[1] or footing_rules(basis.profile, basis.materials, footing)
    checks = []
    for mat, mat_rows_ in rows.items():
        spec = getattr(footing, mat)
        for direction, row in mat_rows_.items():
            if mat == "top" and not top_needed(basis, footing, (cases, rules), direction):  # D-140
                continue
            if mat == "bottom" and _untensioned(footing, cases, direction):  # D-229
                continue
            bar = _anchorage(basis, footing, (mat, row), given)
            required = required_length(basis.profile, basis.materials, bar, basis.seismic_level)
            end = END_TEXT[getattr(spec, direction).end]
            name = f"Desarrollo malla {MAT_NAMES[mat]} (barras {direction})"
            checks.append(replace(development_check(name, required, _available(footing, direction, supports), f"Barras {end}"),
                                  member=footing.id))
    return checks


@dataclass(frozen=True)
class Support:
    """Columna (o pedestal) sobre la zapata: sección cx × cy centrada en (x, y), sus pasadores y la nota de sus checks.
    surface = (largo en X, ancho en Y, altura) de lo que la soporta, centrado en el origen, si no es la base con su
    espesor h: en la T invertida, la cara superior de la viga y su altura total (D-093). starters: en el cabezal con el STM, las
    barras de la columna y los pasadores con su ubicación (D-213), que reemplazan a dowels."""

    cx: float
    cy: float
    x: float
    y: float
    dowels: Dowels | None
    note: str
    surface: tuple[float, float, float] | None = None
    starters: tuple[Starter, ...] = ()


def bearing_area(footing: FootingBase, support: Support) -> tuple[float, float]:
    """A1 (columna) y A2: base del tronco de pirámide de pendiente 1:2 bajo A1, contenido en la zapata. En una planta
    trapezoidal o en T/L (D-164), los bordes −Y y +Y son los más estrechos en el largo que cubre el tronco."""
    length, width, depth = support.surface or (footing.lx, footing.ly, footing.h)
    hx, hy = length / 2, width / 2
    (first, last), (low, high) = (-hx, hx), (-hy, hy)
    if isinstance(footing, CombinedFooting) and footing.plan is not None and support.surface is None:
        first, last = footing.x_range
        low, high = footing.across(max(support.x - support.cx / 2 - 2 * depth, first),
                                   min(support.x + support.cx / 2 + 2 * depth, last))
    gaps = (last - (support.x + support.cx / 2), support.x - support.cx / 2 - first,
            high - (support.y + support.cy / 2), support.y - support.cy / 2 - low)
    return support.cx * support.cy, frustum_base(support.cx, support.cy, depth, gaps)


def bearing_checks(
    basis: Basis, footing: FootingBase, support: Support, given: tuple[list[tuple[str, float]], float | None]
) -> list[Check]:
    """Aplastamiento con la carga de la columna en cada caso, (caso, Pu), y la compresión que excede φBn sobre los
    pasadores (D-065)."""
    profile, materials = basis.profile, basis.materials
    loads, dowel_area = given
    a1, a2 = bearing_area(footing, support)
    bearing = profile.bearing
    phi = bearing.strength_reduction()
    capacity = phi * bearing.nominal_bearing(materials.fc, a1, a2)
    checks = []
    for case, pu in loads:
        if pu <= 0:
            continue
        checks.append(Check(BEARING, Status.PASS if pu <= capacity else Status.FAIL, clause=bearing.clauses()["bearing"],
                            member=footing.id, case=case, demand=pu, capacity=capacity, unit="N",
                            values=(("phi", phi), ("A1", a1), ("A2", a2)), note=support.note))
        if pu > capacity:
            # La compresión que excede φBn la toman los pasadores con φ del aplastamiento (D-065).
            required = (pu - capacity) / (phi * materials.fy)
            clause = profile.footing.clauses()["dowel_excess"]
            if dowel_area is None:
                error = incomplete("Faltan los pasadores (column.dowels) para tomar la compresion que excede el aplastamiento",
                                   member=footing.id, case=case)
                checks.append(Check(DOWELS_EXCESS, Status.INCOMPLETE, (error,), clause, member=footing.id, case=case,
                                    note=support.note))
            else:
                checks.append(Check(DOWELS_EXCESS, Status.PASS if dowel_area >= required else Status.FAIL, clause=clause,
                                    member=footing.id, case=case, demand=required, capacity=dowel_area, unit="mm2",
                                    note=support.note))
    return checks


def dowel_checks(basis: Basis, footing: FootingBase, support: Support, bottom: tuple[BarRow, BarRow]) -> tuple[list[Check], float | None]:
    """Área mínima de los pasadores y su anclaje a compresión hasta la malla inferior (bottom: las dos filas, la de la
    cara primero)."""
    profile, materials, bars = basis.profile, basis.materials, basis.bars
    dowels = support.dowels
    clause = profile.footing.clauses()["dowels"]
    if support.starters:
        return _starter_checks(basis, footing, support)
    if dowels is None:
        error = incomplete("Faltan los pasadores (column.dowels); no se suponen (D-059)", member=footing.id)
        return [Check(DOWELS_AREA, Status.INCOMPLETE, (error,), clause, member=footing.id, note=support.note)], None
    spec = {bar.designation: bar for bar in bars}[dowels.designation]
    area = dowels.count * spec.area_mm2
    required = profile.footing.dowel_min_ratio() * support.cx * support.cy
    checks = [Check(DOWELS_AREA, Status.PASS if area >= required else Status.FAIL, clause=clause, member=footing.id,
                    demand=required, capacity=area, unit="mm2", note=support.note)]
    # Los pasadores bajan hasta la malla inferior y se apoyan en ella; su gancho no cuenta a compresión (D-065).
    first, second = bottom
    depth = footing.h if support.surface is None else support.surface[2]
    face = footing.bottom_face_cover if isinstance(footing, FootingBody) else footing.cover  # sobre los pilotes en el cabezal
    available = depth - face - first.diameter - second.diameter
    required_ldc = required_length(profile, materials, BarAnchorage(spec.diameter_mm, "compression"), basis.seismic_level)
    checks.append(replace(development_check(DOWELS_ANCHORAGE, required_ldc, available), member=footing.id, note=support.note))
    return checks, area


def _starter_checks(basis: Basis, footing: FootingBase, support: Support) -> tuple[list[Check], float]:
    """Lo mismo en el cabezal con el STM (D-213): el área mínima con las barras de la columna y los pasadores juntos, y el
    anclaje a compresión de cada grupo, desde la cara superior hasta la cota de su gancho."""
    specs = {bar.designation: bar for bar in basis.bars}
    area = sum(item.count * specs[item.designation].area_mm2 for item in support.starters)
    required = basis.profile.footing.dowel_min_ratio() * support.cx * support.cy
    names = " y ".join(item.title for item in support.starters)
    checks = [Check(DOWELS_AREA, Status.PASS if area >= required else Status.FAIL, clause=basis.profile.footing.clauses()["dowels"],
                    member=footing.id, demand=required, capacity=area, unit="mm2", note="; ".join(filter(None, (support.note, names))))]
    for item in support.starters:
        bar = BarAnchorage(specs[item.designation].diameter_mm, "compression")
        required_ldc = required_length(basis.profile, basis.materials, bar, basis.seismic_level)
        checks.append(replace(development_check(DOWELS_ANCHORAGE, required_ldc, footing.h - item.seat), member=footing.id,
                              note="; ".join(filter(None, (support.note, f"{item.title} {item.designation}")))))
    return checks, area


def footing_support(footing: Footing) -> Support:
    """La columna de una zapata aislada como apoyo."""
    column = footing.column
    return Support(column.cx, column.cy, column.offset_x, column.offset_y, column.dowels, "")


def connection_checks(basis: Basis, footing: Footing, cases: list[FactoredCase]) -> list[Check]:
    moments = [face_moments(footing, case) for case in cases]
    loads = [(case.case, case.load.p) for case in cases]
    return column_connection_checks(basis, footing, (moments, None), [(footing_support(footing), loads)])


def column_connection_checks(basis: Basis, footing: FootingBody, given: tuple[list[FaceMoments], SectionRules | None],
                             columns: Sequence[tuple[Support, list[tuple[str, float]]]]) -> list[Check]:
    """Desarrollo de las mallas con los momentos ya calculados (y las reglas de su As mínimo, las de la zapata si son
    None) desde las caras de las columnas; pasadores y aplastamiento de cada columna con su carga en cada caso, (caso,
    Pu): también el cabezal de una o varias columnas (D-138, D-143)."""
    rows = {"bottom": mat_rows(footing, footing.bottom, basis.bars)}
    if footing.top is not None:
        rows["top"] = mat_rows(footing, footing.top, basis.bars)
    bottom = rows["bottom"]
    first = footing.bottom.first
    checks = _development_checks(basis, footing, rows, given, [support for support, _ in columns])
    for support, loads in columns:
        dowels, dowel_area = dowel_checks(basis, footing, support, (bottom[first], bottom["y" if first == "x" else "x"]))
        checks += [*dowels, *bearing_checks(basis, footing, support, (loads, dowel_area))]
    return checks
