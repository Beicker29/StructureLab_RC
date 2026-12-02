"""Presiones que actúan sobre el muro en voladizo en cada caso, de servicio y mayorado, con sus factores (D-175, D-176),
para la figura de cada combinación. Salen de las mismas funciones de la estabilidad; aquí no hay fórmulas nuevas.

- El empuje sobre el plano de la estabilidad (AB o AC, según el talón, D-173): triangular el del relleno (su intensidad
  al pie del plano, 2·P/H por altura vertical) y uniforme el de la sobrecarga (P_q/H), los dos en la dirección de P_a.
- El suelo que cuenta como peso: el polígono del lado del muro respecto al plano (y la cuña de concreto del talón que se
  descuenta como suelo).
- Las cargas de peso sobre la base, repartidas lineales por tramos: el suelo y la sobrecarga que cuentan como peso, con
  sus factores (sin Pv, que es parte del empuje).
- El peso propio del concreto como presión: el de la pantalla (γc·altura) sobre su corona y el de la base (γc·espesor).
- La presión del suelo de Bellos y Bakas con la resultante del caso (case_pressure), lineal en el largo en contacto.
- La resultante de cada presión, con su punto de aplicación, dirección y sentido: el empuje del relleno y el de la
  sobrecarga en sus puntos del plano, los pesos de la pantalla y de la base (con la llave), del suelo y de la sobrecarga
  en sus centroides, y la reacción del suelo N en la abscisa de la resultante. Las verticales suman N.

Por mm de muro, en N y mm; x desde el borde de la puntera, z desde la cara inferior de la base.
"""

import math
from dataclasses import dataclass

from structurelab_rc.domain.retaining_wall.base import case_pressure
from structurelab_rc.domain.retaining_wall.section import Linear, Polygon, columns, scaled, wall_section, weight
from structurelab_rc.domain.retaining_wall.stability import wall_forces, wall_resultant
from structurelab_rc.domain.retaining_wall.thrust import VERTICAL, Thrust, case_thrust, stability_thrust
from structurelab_rc.mechanics.materials import NoEquilibrium
from structurelab_rc.mechanics.polygon import Point
from structurelab_rc.model.retaining_wall import RetainingSoil, RetainingWall, WallCase

Force = tuple[str, float, float, float, float]  # nombre, Fx, Fz (N/mm, x hacia el talón, z hacia arriba) y su punto x, z (mm)
Profile = tuple[tuple[float, float], ...]
_SAME_X = 1e-6  # mm: dos abscisas más cercanas son la misma


@dataclass(frozen=True)
class CasePressures:
    """Las presiones de un caso: plane = (nombre, talón, pie, cabeza); push = (intensidad del empuje del relleno al pie del
    plano y la de la sobrecarga, N/mm² por altura vertical, y el ángulo de P_a con la horizontal, rad); soil y sliver, los
    polígonos del suelo que cuenta como peso y de la cuña de concreto que se descuenta; weights, las cargas de peso del
    suelo y la sobrecarga sobre la base en sus quiebres (x, N/mm²); concrete, el peso propio como presión de la pantalla y
    de la base (N/mm²); reaction = (q en el borde de la puntera, q en el extremo del talón, N/mm², y el tramo en contacto),
    None sin equilibrio; resultant = (x, N), None sin equilibrio; forces, las resultantes de cada presión."""

    case: str
    kind: str
    plane: tuple[str, str, Point, Point]
    push: tuple[float, float, float]
    soil: Polygon
    sliver: Polygon
    weights: Profile
    concrete: tuple[float, float]
    reaction: tuple[float, float, tuple[float, float]] | None
    resultant: tuple[float, float] | None
    forces: tuple[Force, ...]


def _profile(loads: list[Linear]) -> Profile:
    """La suma de cargas lineales por tramos en sus quiebres (con el salto en cada borde)."""
    stops: list[float] = []
    for at in sorted(at for start, end, _, _ in loads for at in (start, end)):
        if not stops or at - stops[-1] > _SAME_X:  # el recorte de los polígonos deja abscisas casi iguales
            stops.append(at)

    def intensity(x: float, side: int) -> float:
        total = 0.0
        for start, end, first, last in loads:
            inside = start - _SAME_X <= x < end - _SAME_X if side > 0 else start + _SAME_X < x <= end + _SAME_X
            if inside:
                total += first + (last - first) * (x - start) / (end - start)
        return total

    profile: list[tuple[float, float]] = []
    for x in stops:
        for side in (-1, 1):
            value = intensity(x, side)
            if not profile or profile[-1][0] != x or not math.isclose(profile[-1][1], value, rel_tol=1e-9, abs_tol=1e-12):
                profile.append((x, value))
    return tuple(profile)


def _weights(wall: RetainingWall, soil: RetainingSoil, case: WallCase, thrust: Thrust) -> tuple[list[Linear], list[Force]]:
    """Las cargas de peso del suelo y de la sobrecarga sobre la base y las resultantes de todos los pesos, con los factores
    del caso, como en la estabilidad (wall_resultant): el suelo del lado del muro menos la cuña de concreto, el triángulo
    ABC con (relleno − empuje), la sobrecarga del lado del muro y la de CB con (peso − empuje)."""
    section = wall_section(wall)
    plane, gamma = thrust.plane, soil.unit_weight_backfill
    pushing, carried = wall.case_surcharge(case)
    loads = (scaled(columns(plane.soil), gamma * case.fill_factor) + scaled(columns(plane.sliver), -gamma * case.fill_factor)
             + scaled(columns(plane.inside), gamma * (case.fill_factor - case.earth_factor)))
    q, cx, width = wall.surcharge or 0.0, section.contact[0], section.width
    over = q * (carried if plane.name == "AB" else 0.0) + q * ((carried - pushing) if plane.inside else 0.0)
    if over and width > cx:
        loads.append((cx, width, over, over))
    dead = soil.unit_weight_concrete * case.dead_factor
    stem, stem_x, stem_z = weight(section.stem(), dead)
    base, base_x, _ = weight(section.base(), dead)
    key, key_x, _ = weight(section.shear_key(), dead)
    forces: list[Force] = [("peso de la pantalla", 0.0, -stem, stem_x, stem_z),
                           ("peso de la base", 0.0, -(base + key), (base * base_x + key * key_x) / (base + key), section.hb / 2)]
    fill = thrust.soil_weight * case.fill_factor + thrust.inside_weight * (case.fill_factor - case.earth_factor)
    if fill > 0:
        x = (thrust.soil_weight * case.fill_factor * thrust.soil_x
             + thrust.inside_weight * (case.fill_factor - case.earth_factor) * thrust.inside_x) / fill
        forces.append(("peso del suelo", 0.0, -fill, x, section.hb))
    if over and width > cx:
        forces.append(("peso de la sobrecarga", 0.0, -over * (width - cx), (cx + width) / 2, section.surface_z((cx + width) / 2)))
    return loads, forces


def _seismic_forces(wall: RetainingWall, soil: RetainingSoil, case: WallCase, thrust: Thrust) -> list[Force]:
    """D-177: el incremento ΔPae (con el de la sobrecarga) y la inercia de lo que entra como peso, una sola resultante
    (las de todos los cuerpos son paralelas) en su centroide, con seismic_factor; las de la estabilidad (wall_forces)."""
    forces = wall_forces(wall, soil, case, thrust)
    increment = [force for force in forces if force[0] in ("dPae", "dPq")]
    inertia = [force for force in forces if force[0].startswith("E ") and (force[1] or force[2])]
    out: list[Force] = [("incremento sismico del empuje", -h, -v, x, z) for _, h, v, x, z in increment]
    weight_sum = sum(math.hypot(h, v) for _, h, v, _, _ in inertia)
    if weight_sum:
        x = sum(math.hypot(h, v) * x for _, h, v, x, _ in inertia) / weight_sum
        z = sum(math.hypot(h, v) * z for _, h, v, _, z in inertia) / weight_sum
        out.append(("inercia sismica", -sum(h for _, h, _, _, _ in inertia), -sum(v for _, _, v, _, _ in inertia), x, z))
    return out


def case_pressures(wall: RetainingWall, soil: RetainingSoil) -> list[CasePressures]:
    """Las presiones de cada caso declarado, en su orden, con el empuje del caso (case_thrust, D-177)."""
    static, section = stability_thrust(wall, soil), wall_section(wall)
    out = []
    for case in wall.cases:
        thrust = case_thrust(wall, soil, case, static)
        plane = thrust.plane
        angle = VERTICAL - plane.beta + plane.delta
        pushing, _ = wall.case_surcharge(case)
        height = plane.height
        push = (2 * thrust.force * case.earth_factor / height, math.hypot(*thrust.surcharge[:2]) * pushing / height, angle)
        loads, forces = _weights(wall, soil, case, thrust)
        forces.insert(0, ("empuje del relleno", -thrust.horizontal * case.earth_factor, -thrust.vertical * case.earth_factor,
                          *thrust.point))
        if wall.surcharge:
            forces.insert(1, ("empuje de la sobrecarga", -thrust.surcharge[0] * pushing, -thrust.surcharge[1] * pushing,
                              *thrust.surcharge[2]))
        if thrust.seismic is not None:
            forces += _seismic_forces(wall, soil, case, thrust)
        reaction: tuple[float, float, tuple[float, float]] | None = None
        resultant: tuple[float, float] | None = None
        try:
            pressure = case_pressure(wall, soil, case, static)
        except NoEquilibrium:
            pass
        else:
            half = section.width / 2
            low, high = -half, half
            if pressure.gx != 0:
                root = -pressure.p0 / pressure.gx
                low, high = (max(root, -half), half) if pressure.gx > 0 else (-half, min(root, half))
            reaction = (pressure.at(-half, 0.0), pressure.at(half, 0.0), (low + half, high + half))
            own = wall_resultant(wall, soil, case, static)
            resultant = (own.x, own.n)
            forces.append(("reaccion del suelo", 0.0, own.n, own.x, 0.0))
        out.append(CasePressures(case.case, case.kind, (plane.name, plane.heel, *plane.line), push, plane.soil, plane.sliver,
                                 _profile(loads), (soil.unit_weight_concrete * wall.stem_height * case.dead_factor,
                                                   soil.unit_weight_concrete * wall.base_thickness * case.dead_factor),
                                 reaction, resultant, tuple(forces)))
    return out
