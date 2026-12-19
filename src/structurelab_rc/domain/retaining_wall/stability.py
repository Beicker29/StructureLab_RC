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
Título H de la NSR-10); en los casos con sismo y de construcción, la estabilidad y el contacto citan los del muro (D-177:
en la NSR-10, la tabla H.6.9-1), con los mínimos declarados.

Sismo (D-177): el empuje del caso (case_thrust) con su incremento ΔPae por seismic_factor, y las inercias de lo que entra
como peso (el concreto, el suelo y la sobrecarga del lado del muro): kh·W horizontal y −kv·W vertical en su centroide, por
seismic_factor. Con las inercias hacia afuera, el volcamiento es alrededor del borde de la puntera; hacia el relleno,
alrededor del extremo del talón. Al volcamiento, cada empuje va con su incremento como un solo cuerpo (Pa + ΔPae y
Pq + ΔPq, D-183) y cada inercia horizontal por su sentido; las verticales, todas en Mr. El deslizamiento va en el sentido de la resultante
horizontal (hacia el relleno, sin la pasiva ni la llave). Los casos con sismo usan los FS sísmicos y qa por
seismic_bearing_factor (D-079).
"""

from dataclasses import dataclass

from structurelab_rc.codes.registry import Profile
from structurelab_rc.domain.check import Check
from structurelab_rc.domain.footing.service import BEARING, CONTACT
from structurelab_rc.domain.footing.stability import OVERTURNING, SLIDING
from structurelab_rc.domain.retaining_wall.section import wall_section, weight
from structurelab_rc.domain.retaining_wall.thrust import Thrust, case_thrust
from structurelab_rc.domain.status import Status
from structurelab_rc.errors import StructuredError, incomplete, invalid_input
from structurelab_rc.mechanics.earth_pressure import passive_force
from structurelab_rc.mechanics.materials import NoEquilibrium
from structurelab_rc.mechanics.soil_pressure import SoilPressure, footing_pressure
from structurelab_rc.model.retaining_wall import RetainingSoil, RetainingWall, WallCase

STRIP = 1.0  # mm: la franja de muro sobre la que se resuelve la presión (todo es por unidad de ancho)
REPORT_STRIP = 1000.0  # mm: la franja de 1 m en que se reportan las revisiones, como la pantalla y la base
TOE_PIVOT, HEEL_PIVOT = "Alrededor del borde de la puntera", "Alrededor del extremo del talon"

Force = tuple[str, float, float, float, float]  # nombre, H hacia afuera y V hacia abajo (N/mm), su punto x y z (mm)
_THRUST_BODY = {"dPae": "Pa", "dPq": "Pq"}  # D-183: cada incremento sísmico va con su empuje estático al volcamiento


@dataclass(frozen=True)
class WallResultant:
    """Resultante de un caso sobre la base, por unidad de ancho: N (vertical, N/mm), H (horizontal, hacia afuera, N/mm),
    los momentos resistente y volcador alrededor del borde pivot (N·mm/mm; su x desde el borde de la puntera: 0 en la
    puntera, el ancho de la base en el extremo del talón, D-177), la pasiva (N/mm), las partes de N y las fuerzas."""

    n: float
    horizontal: float
    resisting: float
    overturning: float
    passive: float
    parts: tuple[tuple[str, float], ...]
    pivot: float = 0.0
    forces: tuple[Force, ...] = ()

    @property
    def x(self) -> float:
        """Distancia de la resultante al borde de la puntera (mm)."""
        arm = (self.resisting - self.overturning) / self.n
        return arm if self.pivot == 0 else self.pivot - arm

    def scaled(self, width: float) -> "WallResultant":
        """La misma resultante para un ancho de muro width (mm): fuerzas y momentos por width; x no cambia."""
        return WallResultant(self.n * width, self.horizontal * width, self.resisting * width, self.overturning * width,
                             self.passive * width, tuple((name, value * width) for name, value in self.parts), self.pivot,
                             tuple((name, h * width, v * width, x, z) for name, h, v, x, z in self.forces))


def wall_forces(wall: RetainingWall, soil: RetainingSoil, case: WallCase, thrust: Thrust) -> list[Force]:
    """Las fuerzas del caso con sus factores declarados (D-173, D-176, D-177), con el empuje del caso (case_thrust): los
    pesos del concreto (polígonos de la pantalla, la base y la llave), el suelo y la sobrecarga del lado del muro, el empuje
    del relleno y el de la sobrecarga en sus puntos y, con sismo, sus incrementos y las inercias."""
    section = wall_section(wall)
    gamma_c = soil.unit_weight_concrete
    bodies = [("pantalla", weight(section.stem(), gamma_c)), ("base", weight(section.base(), gamma_c)),
              ("llave", weight(section.shear_key(), gamma_c)),
              ("suelo", (thrust.soil_weight, thrust.soil_x, thrust.soil_z))]
    pushing, carried = wall.case_surcharge(case)
    over_x = thrust.surcharge_weight[1]
    if thrust.surcharge_weight[0] and carried:
        bodies.append(("sobrecarga", (thrust.surcharge_weight[0], over_x, section.surface_z(over_x))))
    # El suelo sobre el talón lleva siempre el factor del relleno (opción b de la decisión 9): la parte que P_a contiene
    # (el triángulo ABC con Chu) va con el factor del empuje dentro de P_a y se corrige aquí con (relleno − empuje); lo
    # mismo la sobrecarga con su factor del peso y el de su empuje (D-176).
    factor = {"pantalla": case.dead_factor, "base": case.dead_factor, "llave": case.dead_factor, "suelo": case.fill_factor,
              "sobrecarga": carried}
    forces: list[Force] = [(f"W {name}", 0.0, w * factor[name], x, z) for name, (w, x, z) in bodies]
    forces += [("W suelo ABC", 0.0, thrust.inside_weight * (case.fill_factor - case.earth_factor), thrust.inside_x, 0.0),
               ("W sobrecarga CB", 0.0, thrust.surcharge_inside[0] * (carried - pushing), thrust.surcharge_inside[1], 0.0),
               ("Pa", thrust.horizontal * case.earth_factor, thrust.vertical * case.earth_factor, *thrust.point),
               ("Pq", thrust.surcharge[0] * pushing, thrust.surcharge[1] * pushing, *thrust.surcharge[2])]
    seismic = thrust.seismic
    if seismic is not None:
        factor_e = case.seismic_factor or 0.0
        h, v, point = seismic.increment
        forces.append(("dPae", h * factor_e, v * factor_e, *point))
        if pushing:
            h, v, point = seismic.surcharge
            forces.append(("dPq", h * factor_e, v * factor_e, *point))
        forces += [(f"E {name}", seismic.kh * w * factor_e, -seismic.kv * w * factor_e, x, z) for name, (w, x, z) in bodies]
    return forces


def wall_resultant(wall: RetainingWall, soil: RetainingSoil, case: WallCase, thrust: Thrust) -> WallResultant:
    """La resultante del caso con el empuje estático thrust (el del caso sale de case_thrust): N, H y los momentos
    alrededor del borde hacia el que van las inercias (la puntera sin sismo o hacia afuera; el extremo del talón hacia el
    relleno), con cada cuerpo clasificado por el sentido de su momento horizontal (D-177; el empuje con su incremento,
    D-183)."""
    own = case_thrust(wall, soil, case, thrust)
    forces = wall_forces(wall, soil, case, own)
    width = wall.base_width
    pivot = width if case.seismic is not None and case.seismic.horizontal == "in" else 0.0
    # Las verticales van todas a Mr con su signo, W·(1 − kv) (D-177). De las horizontales, el empuje del relleno y su
    # incremento (Pa + ΔPae) son un solo cuerpo, el Pae de Mononobe–Okabe, y lo mismo el de la sobrecarga (Pq + ΔPq): su
    # momento neto va a Mo o a Mr según su signo; cada inercia kh·W, por su sentido (D-183).
    sense = -1.0 if pivot else 1.0
    tipping: dict[str, float] = {}  # momento horizontal de cada cuerpo, positivo si vuelca alrededor del pivote
    for name, h, _, _, z in forces:
        body = _THRUST_BODY.get(name, name)
        tipping[body] = tipping.get(body, 0.0) + sense * h * z
    vertical = sum(v * (width - x if pivot else x) for _, _, v, x, _ in forces)
    resisting = vertical + sum(-moment for moment in tipping.values() if moment < 0)
    overturning = sum(moment for moment in tipping.values() if moment > 0)
    passive = 0.0
    if soil.passive_coefficient is not None and soil.unit_weight_front is not None:
        # Sobre el espesor de la base y, con llave, hasta su fondo, sin el suelo sobre la puntera (manual, ejemplo 5).
        depth = wall.base_thickness + (wall.shear_key.depth if wall.shear_key is not None else 0.0)
        passive = passive_force(soil.passive_coefficient, soil.unit_weight_front, 0.0, depth, 0.0)
    total = {name: v for name, _, v, _, _ in forces}
    parts: tuple[tuple[str, float], ...] = (("W pantalla", total["W pantalla"]), ("W base", total["W base"] + total["W llave"]),
                                            ("W suelo", total["W suelo"] + total["W suelo ABC"]), ("Pv", total["Pa"]))
    if wall.surcharge is not None:  # D-176: el peso de la sobrecarga y la componente vertical de su empuje
        parts += (("W sobrecarga", total.get("W sobrecarga", 0.0) + total["W sobrecarga CB"]), ("Pv sobrecarga", total["Pq"]))
    if own.seismic is not None:  # D-177: el incremento del empuje y las inercias
        inertia = [(h, v) for name, h, v, _, _ in forces if name.startswith("E ")]
        increment = [(h, v) for name, h, v, _, _ in forces if name in ("dPae", "dPq")]
        parts += (("dPae H", sum(h for h, _ in increment)), ("dPae V", sum(v for _, v in increment)),
                  ("inercia H", sum(h for h, _ in inertia)), ("inercia V", sum(v for _, v in inertia)))
    return WallResultant(sum(v for _, _, v, _, _ in forces), sum(h for _, h, _, _, _ in forces), resisting, overturning,
                         passive, parts, pivot, tuple(forces))


def stability_checks(profile: Profile, wall: RetainingWall, soil: RetainingSoil, thrust: Thrust) -> list[Check]:
    """Presión, contacto, deslizamiento y volcamiento de cada caso de servicio."""
    clauses = profile.footing.clauses()
    cases = [case for case in wall.cases if case.kind == "service"]
    if not cases:
        error = incomplete("El muro no tiene casos de servicio", member=wall.id)
        return [Check(BEARING, Status.INCOMPLETE, (error,), clauses["bearing"], member=wall.id)]
    situations = profile.retaining_wall.clauses()
    return [check for case in cases
            for check in _case_checks(_situation_clauses(case, clauses, situations), wall, soil,
                                      (case, wall_resultant(wall, soil, case, thrust), thrust))]


def _situation_clauses(case: WallCase, footing: dict[str, str], wall: dict[str, str]) -> dict[str, str]:
    """Los numerales de la presión, la estabilidad y el contacto del caso: los de las zapatas en los casos estáticos (el
    contacto, el del perfil, D-206) y, en los casos con sismo y de construcción, los del muro (D-177; en la NSR-10, la
    tabla H.6.9-1)."""
    if case.seismic is not None:
        situation = "seismic"
    elif not case.backfill:
        situation = "construction"
    else:
        return {"bearing": footing["bearing"], "stability": footing["stability"], "contact": footing["contact"]}
    return {"bearing": footing["bearing"], "stability": wall[f"{situation}_stability"], "contact": wall[f"{situation}_contact"]}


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
                for name, clause in ((BEARING, clauses["bearing"]), (CONTACT, clauses["contact"]), (SLIDING, clauses["stability"]),
                                     (OVERTURNING, clauses["stability"]))]
    values += (("e", eccentricity), ("x resultante", resultant.x))
    fraction = pressure.contact_fraction()
    p_toe, p_heel = pressure.at(-width / 2, 0.0), pressure.at(width / 2, 0.0)
    sliding_factor, overturning_factor, min_contact = soil.case_minimums(case)
    allowable = soil.bearing_capacity(case.seismic is not None)
    friction = soil.friction_coefficient * resultant.n
    # Hacia el relleno (D-177) resiste solo la fricción: la pasiva del frente y la llave actúan contra el empuje.
    inward = resultant.horizontal < 0
    passive = 0.0 if inward else resultant.passive
    resistance, driving = friction + passive, abs(resultant.horizontal)
    key_values: tuple[tuple[str, float], ...] = ()
    key_errors: tuple[StructuredError, ...] = ()
    if wall.shear_key is not None and not inward:
        resistance, driving, key_values, key_errors = _keyed(wall, soil, (case, resultant, thrust), pressure)
    sliding_ok = sliding_factor * driving <= resistance
    overturning_ok = overturning_factor * resultant.overturning <= resultant.resisting
    sliding_note = "Hacia el relleno: sin la pasiva del frente ni la llave (D-177)" if inward else ""
    return [
        Check(BEARING, Status.PASS if pressure.pmax <= allowable else Status.FAIL, clause=clauses["bearing"],
              demand=pressure.pmax, capacity=allowable, unit="N/mm2",
              values=(*values, ("q puntera", p_toe), ("q talon", p_heel)), member=member, case=name),
        Check(CONTACT, Status.PASS if fraction >= min_contact else Status.FAIL, clause=clauses["contact"],
              demand=min_contact, capacity=fraction, values=(*values, ("contacto", fraction)), member=member, case=name),
        Check(SLIDING, Status.INCOMPLETE if key_errors else (Status.PASS if sliding_ok else Status.FAIL), key_errors,
              clause=clauses["stability"], demand=sliding_factor * driving, capacity=resistance, unit="N",
              values=(*values, *(key_values or (("mu N", friction),)), ("Pp", passive), ("R", resistance),
                      ("FS requerido", sliding_factor), *_safety(resistance, driving)), note=sliding_note,
              member=member, case=name),
        Check(OVERTURNING, Status.PASS if overturning_ok else Status.FAIL, clause=clauses["stability"],
              demand=overturning_factor * resultant.overturning, capacity=resultant.resisting, unit="N*mm",
              values=(*values, ("FS requerido", overturning_factor), *_safety(resultant.resisting, resultant.overturning)),
              note=HEEL_PIVOT if resultant.pivot else TOE_PIVOT, member=member, case=name),
    ]


def _keyed(wall: RetainingWall, soil: RetainingSoil, given: tuple[WallCase, WallResultant, Thrust],
           pressure: SoilPressure) -> tuple[float, float, tuple[tuple[str, float], ...], tuple[StructuredError, ...]]:
    """El deslizamiento con llave de cortante, como el manual ACI MNL-17(21), ejemplo 5 (D-176): la fricción suelo–suelo
    (la declarada en la llave) sobre la presión del suelo entre el borde de la puntera y la llave, la de suelo–concreto
    (μ) sobre el resto y la pasiva hasta el fondo de la llave; el empuje estático (el del relleno y el de la sobrecarga,
    con sus factores) llega hasta el fondo de la llave, con el mismo coeficiente y dirección. (resistencia, empuje,
    valores, errores), por franja de 1 m."""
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
    # La resultante horizontal del caso (con sismo, sus incrementos e inercias, D-177) más lo que el empuje estático gana
    # al llegar al fondo de la llave.
    driving = resultant.horizontal + (thrust.horizontal * case.earth_factor * (deeper**2 - 1)
                                      + thrust.surcharge[0] * pushing * (deeper - 1)) * REPORT_STRIP
    soil_soil, soil_concrete = key.soil_friction_coefficient * ahead, soil.friction_coefficient * (resultant.n - ahead)
    values = (("mu' P delante de la llave", soil_soil), ("mu P detras de la llave", soil_concrete),
              ("H hasta el fondo de la llave", driving))
    return soil_soil + soil_concrete + resultant.passive, driving, values, ()


def _safety(capacity: float, demand: float) -> tuple[tuple[str, float], ...]:
    """El factor de seguridad obtenido, si hay demanda."""
    return (("FS", capacity / demand),) if demand > 0 and capacity > 0 else ()
