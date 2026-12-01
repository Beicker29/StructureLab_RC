"""Estabilidad del muro en voladizo y presiones bajo la base con los casos de servicio (D-173), por unidad de ancho.

Fuerzas de cada caso, con sus factores declarados: el peso del concreto (pantalla y base) por dead_factor; el suelo que
cuenta como peso según el caso de empuje (todo el relleno sobre el talón, o la cuña del caso 4b) por fill_factor; y el
empuje del relleno (componentes horizontal y vertical en su punto de aplicación) por earth_factor. El peso del suelo
sobre la puntera no cuenta (puede erosionarse o retirarse).

- Volcamiento alrededor del borde de la puntera (Das 2016, §13.5): momento resistente de los pesos y de la componente
  vertical del empuje contra el momento volcador de la componente horizontal. La pasiva no se cuenta, como en las
  zapatas (D-070).
- Deslizamiento (Das 2016, §13.6): resistencia μ·N más la pasiva frente a la puntera (si se declara), sobre el espesor
  de la base desde su cara superior, contra la componente horizontal del empuje.
- Presiones: la resultante N a la distancia (Mr − Mo)/N del borde de la puntera; la presión lineal sin tracción de
  Bellos y Bakas (la de las zapatas) sobre una franja de la base, comparada con qa, y la fracción de la base en contacto
  con la mínima declarada. Sin equilibrio (N ≤ 0 o la resultante fuera de la base), las cuatro revisiones fallan.

Los nombres de las revisiones y sus numerales son los de las zapatas (13.3.1.1 y 13.2.6.1 del ACI; C.15.2.2 y el
Título H de la NSR-10).
"""

from dataclasses import dataclass

from structurelab_rc.codes.registry import Profile
from structurelab_rc.domain.check import Check
from structurelab_rc.domain.footing.service import BEARING, CONTACT, CONTACT_CLAUSE
from structurelab_rc.domain.footing.stability import OVERTURNING, SLIDING
from structurelab_rc.domain.retaining_wall.section import wall_section, weight
from structurelab_rc.domain.retaining_wall.thrust import Thrust
from structurelab_rc.domain.status import Status
from structurelab_rc.errors import StructuredError, incomplete, invalid_input
from structurelab_rc.mechanics.earth_pressure import passive_force
from structurelab_rc.mechanics.materials import NoEquilibrium
from structurelab_rc.mechanics.soil_pressure import SoilPressure, footing_pressure
from structurelab_rc.model.retaining_wall import RetainingSoil, RetainingWall, WallCase

STRIP = 1.0  # mm: la franja de muro sobre la que se resuelve la presión (todo es por unidad de ancho)
REPORT_STRIP = 1000.0  # mm: la franja de 1 m en que se reportan las revisiones, como la pantalla y la base


@dataclass(frozen=True)
class WallResultant:
    """Resultante de un caso sobre la base, por unidad de ancho: N (vertical, N/mm), H (horizontal del empuje, N/mm),
    los momentos resistente y volcador alrededor del borde de la puntera (N·mm/mm), la pasiva (N/mm) y las partes de N."""

    n: float
    horizontal: float
    resisting: float
    overturning: float
    passive: float
    parts: tuple[tuple[str, float], ...]

    @property
    def x(self) -> float:
        """Distancia de la resultante al borde de la puntera (mm)."""
        return (self.resisting - self.overturning) / self.n

    def scaled(self, width: float) -> "WallResultant":
        """La misma resultante para un ancho de muro width (mm): fuerzas y momentos por width; x no cambia."""
        return WallResultant(self.n * width, self.horizontal * width, self.resisting * width, self.overturning * width,
                             self.passive * width, tuple((name, value * width) for name, value in self.parts))


def wall_resultant(wall: RetainingWall, soil: RetainingSoil, case: WallCase, thrust: Thrust) -> WallResultant:
    """Las fuerzas del caso con sus factores declarados (D-173, D-176) y sus momentos alrededor del borde de la puntera:
    los pesos del concreto (polígonos de la pantalla y la base), el suelo y la sobrecarga del lado del muro, y el empuje
    del relleno y el de la sobrecarga en sus puntos."""
    section = wall_section(wall)
    gamma = soil.unit_weight_concrete * case.dead_factor
    stem, stem_x = weight(section.stem(), gamma)
    base, base_x = weight(section.base(), gamma)
    if section.key is not None:  # la llave de cortante con la base (D-176)
        key, key_x = weight(section.shear_key(), gamma)
        base, base_x = base + key, (base * base_x + key * key_x) / (base + key)
    # El suelo sobre el talón lleva siempre el factor del relleno (opción b de la decisión 9): la parte que P_a contiene
    # (el triángulo ABC con Chu) va con el factor del empuje dentro de P_a y se corrige aquí con (relleno − empuje); lo
    # mismo la sobrecarga con su factor del peso y el de su empuje (D-176).
    pushing, carried = wall.case_surcharge(case)
    correction = thrust.inside_weight * (case.fill_factor - case.earth_factor)
    fill = thrust.soil_weight * case.fill_factor + correction
    over = (thrust.surcharge_weight[0] * carried, thrust.surcharge_inside[0] * (carried - pushing))
    vertical, horizontal = thrust.vertical * case.earth_factor, thrust.horizontal * case.earth_factor
    q_horizontal, q_vertical, (q_x, q_z) = thrust.surcharge
    q_horizontal, q_vertical = q_horizontal * pushing, q_vertical * pushing
    x_thrust, y_thrust = thrust.point
    resisting = (stem * stem_x + base * base_x + thrust.soil_weight * case.fill_factor * thrust.soil_x
                 + correction * thrust.inside_x + vertical * x_thrust + over[0] * thrust.surcharge_weight[1]
                 + over[1] * thrust.surcharge_inside[1] + q_vertical * q_x)
    passive = 0.0
    if soil.passive_coefficient is not None and soil.unit_weight_front is not None:
        # Sobre el espesor de la base y, con llave, hasta su fondo, sin el suelo sobre la puntera (manual, ejemplo 5).
        depth = wall.base_thickness + (wall.shear_key.depth if wall.shear_key is not None else 0.0)
        passive = passive_force(soil.passive_coefficient, soil.unit_weight_front, 0.0, depth, 0.0)
    parts: tuple[tuple[str, float], ...] = (("W pantalla", stem), ("W base", base), ("W suelo", fill), ("Pv", vertical))
    if wall.surcharge is not None:  # D-176: el peso de la sobrecarga y la componente vertical de su empuje
        parts += (("W sobrecarga", sum(over)), ("Pv sobrecarga", q_vertical))
    return WallResultant(stem + base + fill + vertical + sum(over) + q_vertical, horizontal + q_horizontal, resisting,
                         horizontal * y_thrust + q_horizontal * q_z, passive, parts)


def stability_checks(profile: Profile, wall: RetainingWall, soil: RetainingSoil, thrust: Thrust) -> list[Check]:
    """Presión, contacto, deslizamiento y volcamiento de cada caso de servicio."""
    clauses = profile.footing.clauses()
    cases = [case for case in wall.cases if case.kind == "service"]
    if not cases:
        error = incomplete("El muro no tiene casos de servicio", member=wall.id)
        return [Check(BEARING, Status.INCOMPLETE, (error,), clauses["bearing"], member=wall.id)]
    return [check for case in cases
            for check in _case_checks(clauses, wall, soil, (case, wall_resultant(wall, soil, case, thrust), thrust))]


def _case_checks(clauses: dict[str, str], wall: RetainingWall, soil: RetainingSoil,
                 given: tuple[WallCase, WallResultant, Thrust]) -> list[Check]:
    """Las cuatro revisiones de un caso; las fuerzas y momentos se reportan por franja de 1 m de muro, como la pantalla
    y la base (el cálculo es por mm)."""
    case, unit_resultant, thrust = given
    resultant = unit_resultant.scaled(REPORT_STRIP)
    member, name = wall.id, case.case
    where = {"member": member, "case": name}
    width = wall.base_width
    values = (*resultant.parts, ("N", resultant.n), ("H", resultant.horizontal), ("Mr", resultant.resisting),
              ("Mo", resultant.overturning))
    try:
        if resultant.n <= 0:
            raise NoEquilibrium("la carga de servicio sobre el suelo no es de compresion")
        eccentricity = resultant.x - width / 2
        pressure = footing_pressure(width, STRIP, unit_resultant.n * STRIP, eccentricity, 0.0)
    except NoEquilibrium as error:
        failure = invalid_input(f"Sin equilibrio con el suelo: {error}", **where)
        return [Check(name, Status.FAIL, (failure,), clause, values=values, member=member, case=name)
                for name, clause in ((BEARING, clauses["bearing"]), (CONTACT, CONTACT_CLAUSE), (SLIDING, clauses["stability"]),
                                     (OVERTURNING, clauses["stability"]))]
    values += (("e", eccentricity), ("x resultante", resultant.x))
    fraction = pressure.contact_fraction()
    p_toe, p_heel = pressure.at(-width / 2, 0.0), pressure.at(width / 2, 0.0)
    friction = soil.friction_coefficient * resultant.n
    resistance, driving = friction + resultant.passive, resultant.horizontal
    key_values: tuple[tuple[str, float], ...] = ()
    key_errors: tuple[StructuredError, ...] = ()
    if wall.shear_key is not None:
        resistance, driving, key_values, key_errors = _keyed(wall, soil, (case, resultant, thrust), pressure)
    sliding_ok = soil.sliding_safety_factor * driving <= resistance
    overturning_ok = soil.overturning_safety_factor * resultant.overturning <= resultant.resisting
    return [
        Check(BEARING, Status.PASS if pressure.pmax <= soil.allowable_pressure else Status.FAIL, clause=clauses["bearing"],
              demand=pressure.pmax, capacity=soil.allowable_pressure, unit="N/mm2",
              values=(*values, ("q puntera", p_toe), ("q talon", p_heel)), member=member, case=name),
        Check(CONTACT, Status.PASS if fraction >= soil.min_contact_fraction else Status.FAIL, clause=CONTACT_CLAUSE,
              demand=soil.min_contact_fraction, capacity=fraction, values=(*values, ("contacto", fraction)), member=member, case=name),
        Check(SLIDING, Status.INCOMPLETE if key_errors else (Status.PASS if sliding_ok else Status.FAIL), key_errors,
              clause=clauses["stability"], demand=soil.sliding_safety_factor * driving, capacity=resistance, unit="N",
              values=(*values, *(key_values or (("mu N", friction),)), ("Pp", resultant.passive), ("R", resistance),
                      ("FS requerido", soil.sliding_safety_factor), *_safety(resistance, driving)), member=member, case=name),
        Check(OVERTURNING, Status.PASS if overturning_ok else Status.FAIL, clause=clauses["stability"],
              demand=soil.overturning_safety_factor * resultant.overturning, capacity=resultant.resisting, unit="N*mm",
              values=(*values, ("FS requerido", soil.overturning_safety_factor),
                      *_safety(resultant.resisting, resultant.overturning)),
              note="Alrededor del borde de la puntera", member=member, case=name),
    ]


def _keyed(wall: RetainingWall, soil: RetainingSoil, given: tuple[WallCase, WallResultant, Thrust],
           pressure: SoilPressure) -> tuple[float, float, tuple[tuple[str, float], ...], tuple[StructuredError, ...]]:
    """El deslizamiento con llave de cortante, como el manual ACI MNL-17(21), ejemplo 5 (D-176): la fricción suelo–suelo
    (la declarada en la llave) sobre la presión del suelo entre el borde de la puntera y la llave, la de suelo–concreto
    (μ) sobre el resto y la pasiva hasta el fondo de la llave; el empuje (el del relleno y el de la sobrecarga, con sus
    factores) llega hasta el fondo de la llave, con el mismo coeficiente y dirección. (resistencia, empuje, valores,
    errores), por franja de 1 m."""
    case, resultant, thrust = given
    key = wall.shear_key
    assert key is not None
    if soil.passive_coefficient is None:
        error = incomplete("La llave de cortante necesita la pasiva del frente (passive_coefficient y unit_weight_front)",
                           member=wall.id, case=case.case)
        return 0.0, resultant.horizontal, (), (error,)
    half = wall.base_width / 2
    ahead, _, _ = pressure.resultant(((-half, -STRIP / 2), (key.position - half, -STRIP / 2), (key.position - half, STRIP / 2),
                                      (-half, STRIP / 2)))
    ahead *= REPORT_STRIP / STRIP
    height = thrust.plane.height
    deeper = (height + key.depth) / height
    pushing, _ = wall.case_surcharge(case)
    driving = (thrust.horizontal * case.earth_factor * deeper**2 + thrust.surcharge[0] * pushing * deeper) * REPORT_STRIP
    soil_soil, soil_concrete = key.soil_friction_coefficient * ahead, soil.friction_coefficient * (resultant.n - ahead)
    values = (("mu' P delante de la llave", soil_soil), ("mu P detras de la llave", soil_concrete),
              ("H hasta el fondo de la llave", driving))
    return soil_soil + soil_concrete + resultant.passive, driving, values, ()


def _safety(capacity: float, demand: float) -> tuple[tuple[str, float], ...]:
    """El factor de seguridad obtenido, si hay demanda."""
    return (("FS", capacity / demand),) if demand > 0 and capacity > 0 else ()
