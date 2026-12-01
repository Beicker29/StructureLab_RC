"""Empuje del relleno sobre el muro (D-173, decisión 9; D-176): el plano donde actúa, el coeficiente, el empuje y sus
componentes, y el suelo que cuenta como peso, por unidad de ancho.

El plano lo define el talón, no el tipo de muro (thrust_plane, una sola función). Sobre la geometría del corte
(section.py): A es el extremo del talón en la cara inferior de la base; B, el punto de la superficie del relleno sobre A
(AB, el trasdós virtual vertical, de altura H'); C, la corona de la cara del muro en contacto con el relleno. θ_v es la
inclinación de AC respecto a la vertical; talón largo: θ_v ≥ η (ec. 13.1); corto: θ_v < η; sin talón: proyección nula.
La misma regla vale con la cara del relleno inclinada y con talud (D-176): solo cambian C, H' y el suelo.

- Rankine: talón largo, AB con el Ka de Chu con θ = 0 (el de Rankine), inclinado α (Das fig. 13.4a y b); talón corto, AC
  con el Rankine generalizado de Chu (§12.4) con θ = +θ_v, inclinado β'_a respecto a la normal a AC. Chu en AC más la cuña
  equivale exactamente a Rankine en AB más el suelo sobre el talón.
- Coulomb (ec. 12.26): sin talón, la cara del relleno (prolongada hasta la cara inferior de la base) con el δ' declarado
  (Das fig. 13.4c); talón corto, AC con β = 90° − θ_v y δ = φ' (rotura suelo contra suelo), con la cuña; talón largo, AB
  con β = 90° y δ = α, que da lo mismo que Rankine.
- El coeficiente declarado y Ko actúan siempre sobre AB (Ko horizontal).
- Pesos (polígonos): el suelo del lado del muro respecto al plano se suma (con AB, todo el que está entre la cara y AB;
  con AC, la cuña entre la cara, la cara superior del talón y AC, menos la cuña de concreto del talón entre AC y AB, que
  P_a ya cuenta como suelo; con la cara, ninguno); el del lado del relleno ya está en P_a. Con Chu, el triángulo ABC que
  P_a contiene se corrige al factor del relleno (opción b).
- Sobrecarga uniforme q por área horizontal (D-176): el segundo término de la ec. 12.27–12.28, a la mitad del plano y en
  la dirección de P_a; su peso sobre la superficie del lado del muro se suma (con AB, de C a B) y, con Chu, la de CB que
  P_a contiene se corrige al factor del peso.

Las verificaciones no válidas por la fórmula (α > φ', c' > 0, Ko con talud) anulan el empuje y lo marcan en blocked.
Sobre la pantalla actúa la misma teoría, en el plano vertical por el pie de su cara del relleno con la altura del relleno
en la cara (decisión del usuario, D-176): Coulomb con β = 90° y el δ' declarado; Rankine (Chu con θ = 0) o el declarado
inclinados α; el reposo, horizontal.
"""

import math
from dataclasses import dataclass

from structurelab_rc.domain.retaining_wall.section import Polygon, WallSection, side, wall_section, weight
from structurelab_rc.mechanics.earth_pressure import (
    chu_active_coefficient,
    chu_inclination,
    coulomb_active_coefficient,
    jaky_at_rest_coefficient,
    mayne_kulhawy_at_rest_coefficient,
    rankine_wedge_angle,
    thrust,
)
from structurelab_rc.mechanics.polygon import Point
from structurelab_rc.model.retaining_wall import EarthPressure, RetainingSoil, RetainingWall

VERTICAL = math.pi / 2
COHESIVE_COULOMB = "Coulomb con c' > 0: la ec. 12.26 de Das es para c' = 0"
COHESIVE = "relleno cohesivo (c' > 0) no implementado (D-173)"
STEEP = "α > φ': el relleno no tiene solución con ninguna teoría"
SLOPED_AT_REST = "Ko con relleno inclinado: las ec. 13.5 y 13.7 de Das son para α = 0"
NO_HEEL, SHORT, LONG = "sin talón", "corto", "largo"


@dataclass(frozen=True)
class Plane:
    """El plano de empuje (decisión 9): heel (sin talón, corto o largo), name (la cara, AC o AB), β y δ (rad; P_a forma
    con la horizontal el ángulo 90° − β + δ; en AC con Chu, δ = β'_a), su altura vertical (mm), η y θ_v (rad), line (el
    pie y la cabeza del plano), soil (el suelo del lado del muro que cuenta como peso), sliver (la cuña de concreto del
    talón del lado del relleno, que se descuenta como suelo) e inside (el triángulo ABC que P_a contiene con Chu)."""

    heel: str
    name: str
    beta: float
    delta: float
    height: float
    eta: float
    theta_v: float
    line: tuple[Point, Point]
    soil: Polygon = ()
    sliver: Polygon = ()
    inside: Polygon = ()

    def at(self, fraction: float) -> Point:
        """El punto del plano a esa fracción de su altura desde el pie."""
        (x0, z0), (x1, z1) = self.line
        return x0 + (x1 - x0) * fraction, z0 + (z1 - z0) * fraction


@dataclass(frozen=True)
class Thrust:
    """El empuje sobre el plano, por unidad de ancho y sin factores: el plano, el coeficiente, el empuje del relleno y
    sus componentes horizontal y vertical (N/mm) con su punto (x, z), el de la sobrecarga (sus componentes y su punto),
    el peso del suelo del lado del muro (N/mm, con su x), el del triángulo ABC que P_a contiene (con su x), el peso de la
    sobrecarga del lado del muro y la de CB que P_a contiene (cada una (N/mm, x)) y blocked, el motivo si la fórmula no
    vale (empuje nulo; "" si vale)."""

    plane: Plane
    coefficient: float
    force: float
    horizontal: float
    vertical: float
    point: Point
    soil_weight: float
    soil_x: float
    inside_weight: float
    inside_x: float
    surcharge: tuple[float, float, Point] = (0.0, 0.0, (0.0, 0.0))
    surcharge_weight: tuple[float, float] = (0.0, 0.0)
    surcharge_inside: tuple[float, float] = (0.0, 0.0)
    blocked: str = ""


def thrust_plane(section: WallSection, pressure: EarthPressure, phi: float, alpha: float) -> Plane:
    """El plano de empuje que corresponde al talón y a la teoría declarada; la misma función para todo tipo de muro."""
    a, b, c = section.heel_end, section.above_heel_end, section.contact
    eta = rankine_wedge_angle(phi, alpha)
    theta_v = math.atan((a[0] - c[0]) / c[1])
    heel = NO_HEEL if section.width <= section.back[0] else (SHORT if theta_v < eta else LONG)
    coulomb = pressure.method == "coulomb"
    if coulomb and heel == NO_HEEL:  # la cara del relleno, prolongada hasta la cara inferior de la base (Das fig. 13.4c)
        assert pressure.wall_friction_angle is not None
        foot = (section.back_x(0.0), 0.0)
        face = math.atan((foot[0] - c[0]) / c[1])
        return Plane(heel, "cara", VERTICAL - face, pressure.wall_friction_angle, c[1], eta, face, (foot, c))
    if heel == SHORT and pressure.method in ("rankine", "coulomb"):
        # AC, de A a C: con Rankine, Chu (δ = β'_a) y el triángulo ABC que P_a contiene; con Coulomb, δ = φ'. Del lado del
        # muro, el suelo entre la cara, la cara superior del talón y AC, menos la cuña de concreto del talón del lado del
        # relleno (opción 2 de la decisión 9).
        delta = phi if coulomb else chu_inclination(phi, alpha, theta_v)
        soil = side(section.backfill(), (a, c), (0.0, section.hb))  # del lado del muro: la cara superior de la puntera
        sliver = side(section.base(), (a, c), (section.width, section.hb))
        inside = () if coulomb else (a, b, c)
        return Plane(heel, "AC", VERTICAL - theta_v, delta, c[1], eta, theta_v, (a, c), soil, sliver, inside)
    # AB: Rankine, Coulomb con talón largo, el coeficiente declarado o Ko; todo el suelo entre la cara y AB.
    delta = 0.0 if pressure.state == "at_rest" else alpha
    return Plane(heel, "AB", VERTICAL, delta, b[1], eta, theta_v, (a, b), section.backfill())


def _blocked(pressure: EarthPressure, soil: RetainingSoil, alpha: float) -> str:
    """Lo que invalida la fórmula de la teoría declarada (decisión 9)."""
    if alpha > soil.friction_angle:
        return STEEP
    if (soil.cohesion or 0.0) > 0:
        return COHESIVE_COULOMB if pressure.method == "coulomb" else COHESIVE
    if pressure.state == "at_rest" and alpha != 0:
        return SLOPED_AT_REST
    return ""


def _coefficient(pressure: EarthPressure, phi: float, plane: Plane, alpha: float) -> float:
    """El coeficiente de la teoría declarada sobre el plano: Chu con el θ del plano (0 en un plano vertical, el Rankine
    de siempre), Coulomb con su β y δ, Ko o el declarado."""
    if pressure.method == "declared":
        assert pressure.coefficient is not None
        return pressure.coefficient
    if pressure.method == "jaky":
        return jaky_at_rest_coefficient(phi)
    if pressure.method == "mayne_kulhawy":
        assert pressure.ocr is not None
        return mayne_kulhawy_at_rest_coefficient(phi, pressure.ocr)
    if pressure.method == "coulomb":
        return coulomb_active_coefficient(plane.beta, phi, plane.delta, alpha)
    return chu_active_coefficient(phi, alpha, plane.theta_v if plane.name == "AC" else 0.0)


def _combined(parts: list[tuple[float, float]]) -> tuple[float, float]:
    """Peso y x de varias partes (las negativas se descuentan); (0, 0) si suman cero."""
    total = sum(force for force, _ in parts)
    return (total, sum(force * x for force, x in parts) / total) if total else (0.0, 0.0)


def _thrust(wall: RetainingWall, soil: RetainingSoil, plane: Plane, given: tuple[float, str]) -> Thrust:
    """El empuje del relleno y el de la sobrecarga sobre el plano, con sus componentes (forman con la horizontal el ángulo
    90° − β + δ), y los pesos del lado del muro. given = (α, motivo de BLOCKED)."""
    alpha, blocked = given
    gamma, q = soil.unit_weight_backfill, wall.surcharge or 0.0
    coefficient = force = pushed = 0.0
    if not blocked:
        coefficient = _coefficient(wall.earth_pressure, soil.friction_angle, plane, alpha)
        force, pushed = thrust(coefficient, gamma, plane.height, (q, plane.beta, alpha))
    angle = VERTICAL - plane.beta + plane.delta
    cos, sin = math.cos(angle), math.sin(angle)
    soil_part = _combined([weight(plane.soil, gamma), (-weight(plane.sliver, gamma)[0], weight(plane.sliver, gamma)[1])])
    inside = weight(plane.inside, gamma)
    # La sobrecarga sobre la superficie de C a B: del lado del muro con AB; con Chu, P_a la contiene (se corrige).
    section = wall_section(wall)
    cx, width = section.contact[0], section.width
    over = (q * (width - cx), (cx + width) / 2) if q and width > cx else (0.0, 0.0)
    surcharge_weight = over if plane.name == "AB" else (0.0, 0.0)
    surcharge_inside = over if plane.inside else (0.0, 0.0)
    return Thrust(plane, coefficient, force, force * cos, force * sin, plane.at(1 / 3), *soil_part, *inside,
                  (pushed * cos, pushed * sin, plane.at(1 / 2)), surcharge_weight, surcharge_inside, blocked)


def stability_thrust(wall: RetainingWall, soil: RetainingSoil) -> Thrust:
    """El empuje para la estabilidad: el plano de thrust_plane sobre la geometría del muro, con su talud."""
    pressure, alpha = wall.earth_pressure, wall.backfill_slope
    blocked = _blocked(pressure, soil, alpha)
    used = 0.0 if blocked == STEEP else alpha
    plane = thrust_plane(wall_section(wall), pressure, soil.friction_angle, used)
    return _thrust(wall, soil, plane, (used, blocked))


def stem_thrust(wall: RetainingWall, soil: RetainingSoil) -> Thrust:
    """El empuje sobre la pantalla (para su diseño), con la misma teoría, en el plano vertical por el pie de su cara del
    relleno y con la altura del relleno en la cara (D-176): Coulomb con β = 90° y el δ' declarado; Rankine (Chu con θ = 0)
    o el declarado inclinados α; el reposo, horizontal. Sin suelo que cuente como peso (el que queda sobre una cara
    inclinada se desprecia en la pantalla, del lado de la seguridad)."""
    pressure, alpha = wall.earth_pressure, wall.backfill_slope
    blocked = _blocked(pressure, soil, alpha)
    used = 0.0 if blocked == STEEP else alpha
    if pressure.method == "coulomb":
        assert pressure.wall_friction_angle is not None
        delta = pressure.wall_friction_angle
    else:
        delta = 0.0 if pressure.state == "at_rest" else used
    section = wall_section(wall)
    foot = (section.back[0], section.hb)
    plane = Plane(NO_HEEL, "cara de la pantalla", VERTICAL, delta, wall.backfill_height,
                  rankine_wedge_angle(soil.friction_angle, used), 0.0, (foot, (foot[0], foot[1] + wall.backfill_height)))
    own = _thrust(wall, soil, plane, (used, blocked))
    return Thrust(own.plane, own.coefficient, own.force, own.horizontal, own.vertical, own.point, 0.0, 0.0, 0.0, 0.0,
                  own.surcharge, blocked=blocked)
