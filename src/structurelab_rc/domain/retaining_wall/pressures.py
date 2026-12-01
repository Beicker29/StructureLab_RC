"""Presiones que actúan sobre el muro en voladizo en cada caso, de servicio y mayorado, con sus factores (D-175), para
la figura de cada combinación. Salen de las mismas funciones de las verificaciones; aquí no hay fórmulas nuevas.

- Pantalla: el empuje lateral sobre la cara del relleno (stem_thrust), triangular desde la superficie del relleno hasta la
  cara superior de la base: su componente horizontal vale 2·factor·Ph/H en la base.
- Talón: las cargas hacia abajo sobre él sin su concreto (heel_loads: el suelo según su geometría y Pv), repartidas
  lineales por tramos, y las puntuales (Pv en AB).
- Base: la presión del suelo de Bellos y Bakas con la resultante del caso (case_pressure), lineal en el largo en contacto,
  y la resultante N en su abscisa.
- El empuje para la estabilidad (Ph y Pv en su plano).
- El peso propio del concreto como presión: el de la pantalla (γc·altura) sobre su espesor y el de la base (γc·espesor)
  en todo su ancho, con el factor del concreto.
- La resultante de cada presión, con su punto de aplicación, dirección y sentido: el empuje sobre la pantalla (a H/3 de
  la base de la pantalla), los pesos de la pantalla y de la base (en sus centroides), el peso del suelo sobre el talón y
  Pv (los de la estabilidad, en sus puntos) y la reacción del suelo (N, en la abscisa de la resultante).

Por mm de muro, en N y mm; x desde el borde de la puntera, z desde la cara inferior de la base.
"""

from dataclasses import dataclass

from structurelab_rc.domain.retaining_wall.base import case_pressure, heel_loads
from structurelab_rc.domain.retaining_wall.stability import wall_resultant
from structurelab_rc.domain.retaining_wall.thrust import Thrust, stability_thrust, stem_thrust
from structurelab_rc.mechanics.materials import NoEquilibrium
from structurelab_rc.model.retaining_wall import RetainingSoil, RetainingWall, WallCase


@dataclass(frozen=True)
class CasePressures:
    """Las presiones de un caso: lateral = (z de la superficie del relleno, z de la base de la pantalla, presión
    horizontal en la base, N/mm²); heel = (x, intensidad hacia abajo, N/mm²) en los quiebres de la carga del talón y
    heel_points = (x, fuerza, N/mm); soil = (q en el borde de la puntera, q en el extremo del talón, N/mm², y el tramo en
    contacto (x0, x1)), None sin equilibrio; resultant = (x, N, N/mm), None sin equilibrio; thrust = (Ph, Pv, N/mm) del
    empuje de la estabilidad con el factor del caso; forces = las resultantes de cada presión (nombre, Fx, Fz en N/mm, con
    x hacia el talón y z hacia arriba, y su punto (x, z))."""

    case: str
    kind: str
    lateral: tuple[float, float, float]
    heel: tuple[tuple[float, float], ...]
    heel_points: tuple[tuple[float, float], ...]
    soil: tuple[float, float, tuple[float, float]] | None
    resultant: tuple[float, float] | None
    thrust: tuple[float, float]
    concrete: tuple[float, float] = (0.0, 0.0)  # peso propio como presión, N/mm²: pantalla (γc·altura) y base (γc·espesor)
    forces: tuple["Force", ...] = ()


Force = tuple[str, float, float, float, float]  # nombre, Fx, Fz (N/mm) y su punto x, z (mm)
Profile = tuple[tuple[float, float], ...]


def _heel_profile(wall: RetainingWall, soil: RetainingSoil, case: WallCase, thrust: Thrust) -> tuple[Profile, Profile]:
    """La carga del talón sin su concreto en los quiebres (suma de las lineales) y las puntuales."""
    linear, points = heel_loads(wall, soil, case, thrust)
    own = linear[1:]  # la primera es el concreto del talón
    stops = sorted({at for start, end, _, _ in own for at in (start, end)})

    def intensity(x: float, side: int) -> float:
        total = 0.0
        for start, end, first, last in own:
            inside = start <= x < end if side > 0 else start < x <= end
            if inside:
                total += first + (last - first) * (x - start) / (end - start)
        return total

    profile: list[tuple[float, float]] = []
    for x in stops:
        for side in (-1, 1):
            value = intensity(x, side)
            if not profile or profile[-1] != (x, value):
                profile.append((x, value))
    return tuple(profile), tuple((x, force) for force, x in points)


def _weights(wall: RetainingWall, soil: RetainingSoil, case: WallCase, thrust: Thrust) -> list[Force]:
    """Las resultantes de los pesos con los factores del caso, como en la estabilidad (wall_resultant): la pantalla y la
    base en sus centroides, el suelo sobre el talón (con la corrección del triángulo ABC) en su centroide y Pv en su
    punto."""
    gamma = soil.unit_weight_concrete * case.dead_factor
    stem, base = gamma * wall.stem_thickness * wall.stem_height, gamma * wall.base_width * wall.base_thickness
    forces: list[Force] = [("peso de la pantalla", 0.0, -stem, wall.toe + wall.stem_thickness / 2,
                            wall.base_thickness + wall.stem_height / 2),
                           ("peso de la base", 0.0, -base, wall.base_width / 2, wall.base_thickness / 2)]
    fill = thrust.soil_weight * case.fill_factor
    correction = thrust.inside_weight * (case.fill_factor - case.earth_factor)
    if fill + correction > 0:
        x = (fill * thrust.soil_x + correction * thrust.inside_x) / (fill + correction)
        forces.append(("peso del suelo", 0.0, -(fill + correction), x, wall.base_thickness))
    if thrust.vertical > 0:
        forces.append(("Pv del empuje", 0.0, -thrust.vertical * case.earth_factor, thrust.point[0], wall.base_thickness))
    return forces


def case_pressures(wall: RetainingWall, soil: RetainingSoil) -> list[CasePressures]:
    """Las presiones de cada caso declarado, en su orden."""
    stability, face = stability_thrust(wall, soil), stem_thrust(wall, soil)
    base_top = wall.base_thickness
    out = []
    for case in wall.cases:
        height = face.plane.height
        lateral = (base_top + height, base_top, 2 * case.earth_factor * face.horizontal / height if height > 0 else 0.0)
        heel, points = _heel_profile(wall, soil, case, stability) if wall.heel > 0 else ((), ())
        soil_side: tuple[float, float, tuple[float, float]] | None = None
        resultant: tuple[float, float] | None = None
        try:
            pressure = case_pressure(wall, soil, case, stability)
        except NoEquilibrium:
            pass
        else:
            half = wall.base_width / 2
            q_toe, q_heel = pressure.at(-half, 0.0), pressure.at(half, 0.0)
            low, high = -half, half
            if pressure.gx != 0:
                root = -pressure.p0 / pressure.gx
                low, high = (max(root, -half), half) if pressure.gx > 0 else (-half, min(root, half))
            soil_side = (q_toe, q_heel, (low + half, high + half))
            own = wall_resultant(wall, soil, case, stability)
            resultant = (own.x, own.n)
        # El empuje sobre la cara empuja el muro hacia la puntera (y hacia abajo si tiene componente vertical).
        forces: list[Force] = [("empuje en la pantalla", -face.horizontal * case.earth_factor, -face.vertical * case.earth_factor,
                                *face.point)]
        forces += _weights(wall, soil, case, stability)
        if resultant is not None:
            forces.append(("reaccion del suelo", 0.0, resultant[1], resultant[0], 0.0))
        out.append(CasePressures(case.case, case.kind, lateral, heel, points, soil_side, resultant,
                                 (stability.horizontal * case.earth_factor, stability.vertical * case.earth_factor),
                                 (soil.unit_weight_concrete * wall.stem_height * case.dead_factor,
                                  soil.unit_weight_concrete * wall.base_thickness * case.dead_factor), tuple(forces)))
    return out
