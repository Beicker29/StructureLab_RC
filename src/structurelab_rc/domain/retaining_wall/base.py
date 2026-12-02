"""Base del muro en voladizo (D-173, fase A, etapa 4): talón, puntera, refuerzo longitudinal, altura mínima y desarrollo
del refuerzo, por franja de 1 m de muro.

La base es una zapata en una dirección (ACI 13.3.2.1, capítulos 7 y 9; NSR-10 C.15). Cargas de cada caso mayorado, con
sus factores declarados: las mismas de la estabilidad (wall_resultant), con la presión del suelo de Bellos y Bakas que
produce la resultante mayorada (como las zapatas, D-057).

- Talón, de la cara del relleno de la pantalla al extremo: carga neta (decisión 5 de D-173) = el peso de su concreto
  (dead_factor), el suelo que la estabilidad cuenta sobre el talón (fill_factor, con la corrección de la opción b) y la
  componente vertical del empuje (earth_factor), menos la presión del suelo sobre el talón. Momento y cortante en la cara
  de la pantalla (la junta se abre, ACI R13.3.6.3; decisión del usuario, como el manual): barras superiores en tracción.
- Puntera, del borde a la cara exterior de la pantalla: la presión del suelo menos el peso de su concreto (dead_factor);
  el suelo sobre la puntera no cuenta (puede erosionarse o retirarse). Momento en la cara (ACI 13.2.7.1; NSR-10
  C.15.4.2) y cortante a d de la cara (ACI 13.2.7.2; NSR-10 C.15.5.2): barras inferiores en tracción.
- Vc de las zapatas (ACI 13.2.6.2(a); NSR-10 el mayor de C.11.2.1 y C.11.2.2, D-030), decisión del usuario. As mínimo y
  separación máxima de la zapata en una dirección; agrietamiento de las vigas; altura mínima de las zapatas.
- Longitudinal: la cuantía de retracción y temperatura sobre la sección de la base (declarada en cada cara) y su
  separación.
- Desarrollo, como el manual: las barras de la pantalla dentro de la base (espesor − recubrimiento); las superiores del
  talón y las inferiores de la puntera a cada lado de la cara de la pantalla (el lado más corto, menos el recubrimiento).

Un momento de signo contrario al de la pieza (tracción en la otra cara) queda BLOCKED: no está en la fase A.
"""

from dataclasses import replace

from structurelab_rc.domain.basis import Basis
from structurelab_rc.domain.check import Check
from structurelab_rc.domain.development import BarAnchorage, developed_end, development_check, required_length
from structurelab_rc.domain.retaining_wall.section import Linear, columns, scaled, wall_section
from structurelab_rc.domain.retaining_wall.slab import (
    STRIP,
    Slab,
    flexure_checks,
    per_strip,
    reinforcement_checks,
    shear_checks,
    status,
)
from structurelab_rc.domain.retaining_wall.stability import STRIP as UNIT
from structurelab_rc.domain.retaining_wall.stability import wall_resultant
from structurelab_rc.domain.retaining_wall.thrust import SEISMIC_SHAPE, Thrust, case_thrust
from structurelab_rc.domain.status import Status
from structurelab_rc.errors import blocked, incomplete, invalid_input
from structurelab_rc.mechanics.materials import NoEquilibrium
from structurelab_rc.mechanics.soil_pressure import SoilPressure, footing_pressure
from structurelab_rc.model.footing import BarSet
from structurelab_rc.model.retaining_wall import RetainingSoil, RetainingWall, WallCase

HEEL, TOE, KEY = "talon", "puntera", "llave"
KEY_NOTE = "Llave en la cara inferior de la base"
KEY_DEVELOPMENT = "Desarrollo barras de la llave en la base"
HEEL_NOTE = "Talon en la cara de la pantalla (lado del relleno)"
TOE_NOTE = "Puntera en la cara exterior de la pantalla"
TOE_SHEAR_NOTE = "Puntera a d de la cara exterior de la pantalla"
LONGITUDINAL = "Refuerzo longitudinal base"
LONGITUDINAL_SPACING = "Separacion refuerzo longitudinal base"
DEPTH = "Altura minima base"
DOWEL = "Desarrollo barras de la pantalla en la base"
HEEL_DEVELOPMENT = "Desarrollo barras superiores talon"
TOE_DEVELOPMENT = "Desarrollo barras inferiores puntera"
LOADS = "Cargas de la base"


def base_checks(basis: Basis, wall: RetainingWall, soil: RetainingSoil, thrust: Thrust) -> list[Check]:
    """Las verificaciones de la base con el empuje de la estabilidad (thrust, sin factores, por mm de muro)."""
    cases = [case for case in wall.cases if case.kind == "factored"]
    if not cases:
        error = incomplete("La base no tiene casos mayorados", member=wall.id)
        checks = [Check(LOADS, Status.INCOMPLETE, (error,), basis.profile.footing.clauses()["strength"], member=wall.id)]
    else:
        checks = _strength_checks(basis, wall, soil, (thrust, cases))
    return checks + _detailing_checks(basis, wall, base_moments(wall, soil, thrust, "service")) + key_checks(basis, wall, soil)


def key_section(wall: RetainingWall, soil: RetainingSoil, factor: float) -> tuple[float, float]:
    """(V, M) de la llave de cortante en su unión con la base por mm de muro (D-176): la pasiva Kp·γ·z sobre su cara del
    lado de la puntera, de la profundidad hb (sin el suelo sobre la puntera, como el manual) a hb + profundidad de la
    llave, por el factor; la llave es un voladizo desde la cara inferior de la base."""
    key = wall.shear_key
    assert key is not None and soil.passive_coefficient is not None and soil.unit_weight_front is not None
    unit = soil.passive_coefficient * soil.unit_weight_front * factor
    hb, depth = wall.base_thickness, key.depth
    return unit * (hb * depth + depth**2 / 2), unit * (hb * depth**2 / 2 + depth**3 / 3)


def key_checks(basis: Basis, wall: RetainingWall, soil: RetainingSoil) -> list[Check]:
    """La llave de cortante como voladizo bajo la pasiva (D-176, manual ACI MNL-17(21), ejemplo 5): flexión y cortante
    en la unión con la base con los casos mayorados (la pasiva por el factor del empuje), mínimos, separaciones y
    agrietamiento con los de servicio, y el desarrollo de sus barras en la base. Sin llave, ninguna."""
    key = wall.shear_key
    if key is None:
        return []
    profile, materials = basis.profile, basis.materials
    clauses, footing = profile.retaining_wall.clauses(), profile.footing.clauses()
    if soil.passive_coefficient is None:
        error = incomplete("La llave de cortante necesita la pasiva del frente (passive_coefficient y unit_weight_front)",
                           member=wall.id)
        return [Check(f"Flexion {KEY}", Status.INCOMPLETE, (error,), clauses["base_strength"], member=wall.id)]
    slab = Slab(KEY, key.width, key.cover, key.bars, wall.id, KEY_NOTE)
    factored: list[tuple[str, float, float]] = []
    for case in wall.cases:
        if case.kind == "factored":
            shear, moment = key_section(wall, soil, case.earth_factor)
            factored.append((case.case, shear * STRIP, moment * STRIP))
    checks = flexure_checks(basis, slab, [(case, m) for case, _, m in factored],
                            (clauses["base_strength"], clauses["base_net_tensile_strain"]))
    checks += shear_checks(basis, slab, factored, (profile.footing.one_way_concrete_shear, footing["one_way_shear"]))
    service = [key_section(wall, soil, case.earth_factor)[1] * STRIP for case in wall.cases if case.kind == "service"]
    rules = (profile.footing.min_reinforcement_ratio(materials.fy), profile.footing.combined_max_bar_spacing(key.width),
             max(service, default=None))
    checks += reinforcement_checks(basis, slab, rules, (footing["combined_min_reinforcement"], footing["combined_spacing"],
                                                        clauses["base_crack_spacing"]))
    bar = _anchorage(basis, key.bars, wall.base_cover, 0.0)
    available = wall.base_thickness - wall.base_cover
    checks.append(replace(development_check(KEY_DEVELOPMENT, required_length(profile, materials, bar, basis.seismic_level),
                                            available, "Dentro de la base: espesor menos recubrimiento"), member=wall.id))
    return checks


def base_moments(wall: RetainingWall, soil: RetainingSoil, thrust: Thrust, kind: str) -> dict[str, float | None]:
    """El mayor momento del talón y de la puntera en la cara de la pantalla (N·mm por franja de 1 m) en los casos de
    ese tipo: los de servicio para el agrietamiento y los mayorados para la clase de los empalmes del despiece (D-175);
    None si no hay casos de ese tipo con equilibrio."""
    heel: list[float] = []
    toe: list[float] = []
    for case in wall.cases:
        if case.kind != kind:
            continue
        try:
            pressure = case_pressure(wall, soil, case, thrust)
        except NoEquilibrium:
            continue
        heel.append(_heel(wall, soil, case, thrust, pressure)[1] * STRIP)
        toe.append(toe_section(wall, soil, case, pressure, wall.toe)[1] * STRIP)
    return {HEEL: max(heel, default=None), TOE: max(toe, default=None)}


def case_pressure(wall: RetainingWall, soil: RetainingSoil, case: WallCase, thrust: Thrust) -> SoilPressure:
    """La presión del suelo con la resultante del caso, con sus factores (lanza NoEquilibrium si no hay equilibrio)."""
    resultant = wall_resultant(wall, soil, case, thrust)
    if resultant.n <= 0:
        raise NoEquilibrium("la carga mayorada sobre el suelo no es de compresion")
    return footing_pressure(wall.base_width, UNIT, resultant.n * UNIT, resultant.x - wall.base_width / 2, 0.0)


def _soil(pressure: SoilPressure, wall: RetainingWall, span: tuple[float, float]) -> tuple[float, float]:
    """Fuerza del suelo entre las abscisas span (mm desde el borde de la puntera) y su momento estático respecto al borde,
    por mm de muro."""
    a, b = (x - wall.base_width / 2 for x in span)
    half = UNIT / 2
    force, moment, _ = pressure.resultant(((a, -half), (b, -half), (b, half), (a, half)))
    return force / UNIT, (moment + force * wall.base_width / 2) / UNIT


def _heel(wall: RetainingWall, soil: RetainingSoil, case: WallCase, thrust: Thrust, pressure: SoilPressure) -> tuple[float, float]:
    """(Vu, Mu) del talón en la cara de la pantalla por mm de muro: positivos hacia abajo y con tracción arriba."""
    return heel_section(wall, soil, (case, thrust, pressure), wall.toe + wall.stem_thickness)


def _beyond(load: Linear, section: float) -> tuple[float, float]:
    """Fuerza y momento respecto a section de la parte de la carga lineal más allá de section (hacia el extremo del
    talón)."""
    start, end, first, last = load
    low = max(section, start)
    if low >= end:
        return 0.0, 0.0
    at_low = first + (last - first) * (low - start) / (end - start)
    span = end - low
    return (at_low + last) / 2 * span, span**2 * (at_low + 2 * last) / 6 + (at_low + last) / 2 * span * (low - section)


def vertical_inertia(wall: RetainingWall, case: WallCase) -> float:
    """kv·seismic_factor del caso (D-177): lo que se resta del factor de cada peso por su inercia vertical; 0 sin sismo."""
    return wall.case_seismic(case)[1] * (case.seismic_factor or 0.0)


def heel_loads(wall: RetainingWall, soil: RetainingSoil, case: WallCase, thrust: Thrust) -> tuple[list[Linear], list[tuple[float, float]]]:
    """Las cargas hacia abajo sobre la base con su forma (decisión del usuario, D-175, diagramas; D-176), en mm desde el
    borde de la puntera: las repartidas lineales (la primera, el concreto de la base) y las puntuales (fuerza, x), con los
    factores del caso y el empuje del caso (case_thrust sobre el estático thrust). Salen de los polígonos del plano de
    empuje, así que su resultante es la de la estabilidad: el suelo del lado del muro como la altura de relleno sobre cada
    x, menos la cuña de concreto del talón del lado del relleno; el triángulo ABC con (relleno − empuje); Pv repartido a lo
    largo de AC como el empuje triangular (creciendo hacia A), proyectado en planta, o puntual en AB; y la sobrecarga: su
    peso de C a B, la de CB que P_a contiene con (peso − empuje) y la componente vertical de su empuje, uniforme a lo largo
    de AC o puntual en AB. Con sismo (D-177), cada peso con (factor − kv·E) y el incremento vertical ΔPae repartido como
    su presión (con la resultante a 0.6 de AC desde A) o puntual en AB, y el de la sobrecarga como su empuje."""
    section = wall_section(wall)
    lift = vertical_inertia(wall, case)
    linear = scaled(columns(section.base()) + columns(section.shear_key()), soil.unit_weight_concrete * (case.dead_factor - lift))
    points: list[tuple[float, float]] = []
    if wall.heel <= 0:
        return linear, points
    thrust = case_thrust(wall, soil, case, thrust)
    gamma, fill = soil.unit_weight_backfill, case.fill_factor - lift
    plane = thrust.plane
    linear += scaled(columns(plane.soil), gamma * fill) + scaled(columns(plane.sliver), -gamma * fill)
    linear += scaled(columns(plane.inside), gamma * (case.fill_factor - case.earth_factor))
    pushing, carried = wall.case_surcharge(case)
    cx, width = section.contact[0], section.width
    q = wall.surcharge or 0.0
    q_vertical = thrust.surcharge[1] * pushing
    seismic, factor_e = thrust.seismic, case.seismic_factor or 0.0
    rise = seismic.increment[1] * factor_e if seismic is not None else 0.0
    q_rise = seismic.surcharge[1] * factor_e if seismic is not None and pushing else 0.0
    if plane.name == "AC":
        span = width - cx
        linear.append((cx, width, 0.0, 2 * thrust.vertical * case.earth_factor / span))
        if rise:  # la presión de ΔPae: en C, (1 + c) veces la de A
            at_a = rise / (span * (1 + SEISMIC_SHAPE / 2))
            linear.append((cx, width, at_a * (1 + SEISMIC_SHAPE), at_a))
        if q:
            linear += [(cx, width, (q_vertical + q_rise) / span, (q_vertical + q_rise) / span)]
            if plane.inside:
                linear.append((cx, width, q * (carried - pushing), q * (carried - pushing)))
    else:
        points.append((thrust.vertical * case.earth_factor + q_vertical + rise + q_rise, thrust.point[0]))
        if q and width > cx:
            over = q * (carried - (lift if carried else 0.0))
            linear.append((cx, width, over, over))
    return linear, points


def heel_section(wall: RetainingWall, soil: RetainingSoil, given: tuple[WallCase, Thrust, SoilPressure], x: float) -> tuple[float, float]:
    """(V, M) del talón en la sección x (mm desde el borde de la puntera, entre la cara de la pantalla y el extremo) por mm
    de muro, del cuerpo libre entre x y el extremo: positivos hacia abajo y con tracción arriba."""
    case, thrust, pressure = given
    linear, points = heel_loads(wall, soil, case, thrust)
    parts = [_beyond(load, x) for load in linear] + [(force, force * (at - x)) for force, at in points if at > x]
    force, moment = _soil(pressure, wall, (x, wall.base_width))
    return sum(part[0] for part in parts) - force, sum(part[1] for part in parts) - (moment - force * x)


def toe_section(wall: RetainingWall, soil: RetainingSoil, case: WallCase, pressure: SoilPressure, section: float) -> tuple[float, float]:
    """(Vu, Mu) de la puntera en la sección a section (mm desde el borde) por mm de muro: positivos hacia arriba y con
    tracción abajo. Fuera de la puntera (section ≤ 0), nulos."""
    if section <= 0:
        return 0.0, 0.0
    # El concreto entre el borde y la sección: la base y, si está ahí, la llave de cortante (D-176).
    shape = wall_section(wall)
    dead = case.dead_factor - vertical_inertia(wall, case)  # D-177: con su inercia vertical
    concrete = [_before(load, section) for load in scaled(columns(shape.base()) + columns(shape.shear_key()),
                                                          soil.unit_weight_concrete * dead)]
    force, moment = _soil(pressure, wall, (0.0, section))
    return force - sum(f for f, _ in concrete), force * section - moment - sum(m for _, m in concrete)


def _before(load: Linear, section: float) -> tuple[float, float]:
    """Fuerza y momento respecto a section de la parte de la carga lineal entre su inicio y section (hacia la puntera)."""
    start, end, first, last = load
    high = min(section, end)
    if high <= start:
        return 0.0, 0.0
    at_high = first + (last - first) * (high - start) / (end - start)
    span = high - start
    force = (first + at_high) / 2 * span
    # Centroide del trapecio medido desde su extremo high, más la distancia de high a la sección.
    arm = span * (at_high + 2 * first) / (3 * (first + at_high)) if first + at_high else 0.0
    return force, force * (arm + section - high)


def toe_shear_section(basis: Basis, wall: RetainingWall) -> float:
    """La sección del cortante de la puntera: a d de la cara exterior de la pantalla (mm desde el borde)."""
    _, bottom_db = per_strip(basis, wall.base.bottom)
    return wall.toe - (wall.base_thickness - wall.base_cover - bottom_db / 2)


def _strength_checks(basis: Basis, wall: RetainingWall, soil: RetainingSoil, given: tuple[Thrust, list[WallCase]]) -> list[Check]:
    """Flexión y cortante del talón y de la puntera en cada caso mayorado."""
    thrust, cases = given
    profile = basis.profile
    clauses, footing = profile.retaining_wall.clauses(), profile.footing.clauses()
    heel = Slab(HEEL, wall.base_thickness, wall.base_cover, wall.base.top, wall.id, HEEL_NOTE)
    toe = Slab(TOE, wall.base_thickness, wall.base_cover, wall.base.bottom, wall.id, TOE_NOTE)
    at_d = toe_shear_section(basis, wall)
    demands: dict[str, list[tuple[str, float, float]]] = {"heel": [], "toe": [], "toe shear": []}
    checks: list[Check] = []
    for case in cases:
        where = {"member": wall.id, "case": case.case}
        try:
            pressure = case_pressure(wall, soil, case, thrust)
        except NoEquilibrium as error:
            failure = invalid_input(f"Sin equilibrio con el suelo en el caso mayorado: {error}", **where)
            checks.append(Check(LOADS, Status.FAIL, (failure,), footing["strength"], member=wall.id, case=case.case))
            continue
        demands["heel"].append((case.case, *_heel(wall, soil, case, thrust, pressure)))
        demands["toe"].append((case.case, *toe_section(wall, soil, case, pressure, wall.toe)))
        demands["toe shear"].append((case.case, *toe_section(wall, soil, case, pressure, at_d)))
    flexure = (clauses["base_strength"], clauses["base_net_tensile_strain"])
    parts = [(heel, "heel", "heel", clauses["heel_shear"])] if wall.heel > 0 else []  # sin talón o sin puntera (D-176)
    parts += [(toe, "toe", "toe shear", footing["one_way_shear"])] if wall.toe > 0 else []
    for slab, key, shear_key, shear_clause in parts:
        positive = [(case, v * STRIP, m * STRIP) for case, v, m in demands[key] if m >= 0]
        checks += [Check(f"Flexion {slab.part}", Status.BLOCKED,
                         (blocked(f"momento de signo contrario en {slab.part} (traccion en la otra cara): no esta en la "
                                  "fase A (D-173)", member=wall.id, case=case),), flexure[0], member=wall.id, case=case)
                   for case, _, m in demands[key] if m < 0]
        if positive:
            checks += flexure_checks(basis, slab, [(case, m) for case, _, m in positive], flexure)
        shears = [(case, abs(v) * STRIP, abs(m) * STRIP) for case, v, m in demands[shear_key]]
        note = TOE_SHEAR_NOTE if slab.part == TOE else slab.note
        checks += shear_checks(basis, replace(slab, note=note), shears, (profile.footing.one_way_concrete_shear, shear_clause))
    return checks


def _detailing_checks(basis: Basis, wall: RetainingWall, service: dict[str, float | None]) -> list[Check]:
    """Mínimos y separaciones de las barras de flexión (el agrietamiento con el momento de servicio de cada pieza), el
    longitudinal, la altura mínima y el desarrollo."""
    profile, materials = basis.profile, basis.materials
    clauses, footing = profile.retaining_wall.clauses(), profile.footing.clauses()
    thickness, cover, member = wall.base_thickness, wall.base_cover, wall.id
    rules = (profile.footing.min_reinforcement_ratio(materials.fy), profile.footing.combined_max_bar_spacing(thickness))
    rule_clauses = (footing["combined_min_reinforcement"], footing["combined_spacing"], clauses["base_crack_spacing"])
    present = [(HEEL, wall.base.top, HEEL_NOTE)] if wall.heel > 0 else []  # sin talón o sin puntera (D-176)
    present += [(TOE, wall.base.bottom, TOE_NOTE)] if wall.toe > 0 else []
    checks = [check for part, bars, note in present
              for check in reinforcement_checks(basis, Slab(part, thickness, cover, bars, member, note),
                                                (*rules, service[part]), rule_clauses)]
    bar_area, _ = per_strip(basis, wall.base.longitudinal)
    provided = 2 * bar_area / STRIP * wall.base_width  # en cada cara, a lo ancho de la base
    required = profile.footing.shrinkage_temperature_ratio(materials.fy) * thickness * wall.base_width
    largest = profile.footing.shrinkage_temperature_max_spacing(thickness)
    _, bottom_db = per_strip(basis, wall.base.bottom)
    depth = thickness - cover - bottom_db / 2
    checks += [
        Check(LONGITUDINAL, status(provided >= required), clause=footing["shrinkage_temperature"], demand=required,
              capacity=provided, unit="mm2", note="Sobre la seccion de la base; barras en cada cara", member=member),
        Check(LONGITUDINAL_SPACING, status(wall.base.longitudinal.spacing <= largest), clause=footing["shrinkage_temperature"],
              demand=wall.base.longitudinal.spacing, capacity=largest, unit="mm", member=member),
        Check(DEPTH, status(depth >= profile.footing.min_depth()), clause=footing["min_depth"], demand=profile.footing.min_depth(),
              capacity=depth, unit="mm", note="Sobre las barras inferiores", member=member),
    ]
    return checks + _development_checks(basis, wall)


def _anchorage(basis: Basis, bars: BarSet, cover: float, concrete_below: float) -> BarAnchorage:
    """La barra que se desarrolla, con su extremo declarado: recubrimiento libre cover a la cara, a los lados y sobre la
    extensión del gancho, y concrete_below de concreto fresco bajo ella (ψt)."""
    _, diameter = per_strip(basis, bars)
    kind, angle = developed_end(bars.end)
    return BarAnchorage(diameter, kind, angle, cb=min(cover + diameter / 2, bars.spacing / 2), concrete_below=concrete_below,
                        clear_cover=cover, clear_spacing=bars.spacing - diameter, side_cover=cover, extension_cover=cover)


def _development_checks(basis: Basis, wall: RetainingWall) -> list[Check]:
    """Desarrollo de las barras de la pantalla en la base y de las de flexión de la base a cada lado de la pantalla."""
    profile, materials, level = basis.profile, basis.materials, basis.seismic_level
    cover, thickness, member = wall.base_cover, wall.base_thickness, wall.id
    _, top_db = per_strip(basis, wall.base.top)
    rows = (
        (DOWEL, _anchorage(basis, wall.stem.back, cover, 0.0), thickness - cover,
         "Dentro de la base, hasta la malla inferior: espesor menos recubrimiento"),
        (HEEL_DEVELOPMENT, _anchorage(basis, wall.base.top, cover, thickness - cover - top_db / 2),
         min(wall.heel, wall.toe + wall.stem_thickness) - cover,
         "A cada lado de la cara de la pantalla: el lado mas corto menos el recubrimiento"),
        (TOE_DEVELOPMENT, _anchorage(basis, wall.base.bottom, cover, 0.0),
         min(wall.toe, wall.stem_thickness + wall.heel) - cover,
         "A cada lado de la cara de la pantalla: el lado mas corto menos el recubrimiento"),
    )
    present = {DOWEL: True, HEEL_DEVELOPMENT: wall.heel > 0, TOE_DEVELOPMENT: wall.toe > 0}  # D-176
    return [replace(development_check(name, required_length(profile, materials, bar, level), available, note), member=member)
            for name, bar, available, note in rows if present[name]]
