"""Verificación geotécnica con los casos de servicio (V3C; D-052, puntos 2, 3 y 5).

La presión bajo la zapata rígida sigue a Bellos y Bakas (2017) con la resultante de la columna, los pesos propios y las
sobrecargas, con los factores de la combinación de servicio (D-057). Se compara la presión máxima con la admisible y
la fracción de la base en contacto con el mínimo que declara el usuario, y se revisan el deslizamiento y el volcamiento
(D-070, `stability`); sin equilibrio (resultante fuera de la base o sin compresión) el caso es FAIL.
"""

from structurelab_rc.codes.registry import Profile
from structurelab_rc.domain.check import Check
from structurelab_rc.domain.footing.base import BaseResultant, base_resultant, combined_load, combined_resultant
from structurelab_rc.domain.footing.stability import OVERTURNING, SLIDING, overturning_check, sliding_check
from structurelab_rc.domain.status import Status
from structurelab_rc.errors import incomplete, invalid_input
from structurelab_rc.mechanics.materials import NoEquilibrium
from structurelab_rc.mechanics.soil_pressure import SoilPressure, footing_pressure, polygon_pressure
from structurelab_rc.model.combined import CombinedFooting
from structurelab_rc.model.footing import Footing, FootingBase, FootingLoad, Soil

BEARING = "Presion admisible del suelo"
CONTACT = "Contacto con el suelo"
_REGIONS = {"A": "triangular", "B": "pentagonal", "C": "total", "D": "trapezoidal en x", "E": "trapezoidal en y"}


def is_polygon(footing: FootingBase) -> bool:
    """Si la base es una planta trapezoidal o en T/L (D-164) y no el rectángulo lx × ly."""
    return isinstance(footing, CombinedFooting) and footing.plan is not None


def base_pressure(footing: FootingBase, load: float, ex: float, ey: float) -> SoilPressure:
    """La presión del suelo bajo la base: Bellos y Bakas en el rectángulo y sus mismas ecuaciones resueltas sobre la planta
    en la trapezoidal o en T/L (D-164)."""
    if isinstance(footing, CombinedFooting) and footing.plan is not None:
        return polygon_pressure(footing.outline, load, ex, ey)
    return footing_pressure(footing.lx, footing.ly, load, ex, ey)


def contact_region(pressure: SoilPressure) -> str:
    """La región de Bellos y Bakas (2017) en palabras, para la nota de la verificación; en una planta poligonal, si el
    contacto es total o parcial (D-164)."""
    if pressure.outline is not None:
        return (f"Contacto {pressure.region}: ecuaciones de equilibrio de Bellos y Bakas (2017) resueltas sobre la planta "
                "(D-164)")
    return f"Region {pressure.region} de Bellos y Bakas (2017): contacto {_REGIONS[pressure.region]}"


def corner_values(pressure: SoilPressure) -> tuple[tuple[str, float], ...]:
    """La presión en cada esquina, para la planta y las tablas de la memoria (D-080); en una planta poligonal, en cada
    vértice en el orden del contorno (D-164)."""
    if pressure.outline is not None:
        return tuple((f"p vertice {index}", value) for index, value in enumerate(pressure.vertices(), start=1))
    return tuple((f"p esquina {name}", value) for name, value in zip(("-x-y", "+x-y", "+x+y", "-x+y"), pressure.corners(),
                                                                     strict=True))


def _case_checks(profile: Profile, footing: FootingBase, soil: Soil, load: FootingLoad, resultant: BaseResultant) -> list[Check]:
    """Un caso de servicio con su resultante en la base; load da el nombre del caso, la marca de sismo y la fuerza
    horizontal total."""
    values: tuple[tuple[str, float], ...] = (("N", resultant.n), ("Mx base", resultant.mx), ("My base", resultant.my))
    bearing_clause = profile.footing.clauses()["bearing"]
    stability_clause = profile.footing.clauses()["stability"]
    contact_clause = profile.footing.clauses()["contact"]  # D-206
    ex, ey = resultant.ex, resultant.ey
    try:
        if ex is None or ey is None:
            raise NoEquilibrium("la carga de servicio sobre el suelo no es de compresion")
        pressure = base_pressure(footing, resultant.n, ex, ey)
    except NoEquilibrium as error:
        failure = invalid_input(f"Sin equilibrio con el suelo: {error}", member=footing.id, case=load.case)
        return [
            Check(BEARING, Status.FAIL, (failure,), bearing_clause, values=values, member=footing.id, case=load.case),
            Check(CONTACT, Status.FAIL, (failure,), contact_clause, values=values, member=footing.id, case=load.case),
            Check(SLIDING, Status.FAIL, (failure,), stability_clause, values=values, member=footing.id, case=load.case),
            Check(OVERTURNING, Status.FAIL, (failure,), stability_clause, values=values, member=footing.id, case=load.case),
        ]
    values += (("ex", ex), ("ey", ey))
    fraction = pressure.contact_fraction()
    capacity = soil.bearing_capacity(load.seismic)
    bearing_ok = pressure.pmax <= capacity
    contact_ok = fraction >= soil.min_contact_fraction
    region = contact_region(pressure)
    bearing_values = (*values, *corner_values(pressure))  # presión en cada esquina, para la planta de la memoria (D-080)
    bearing_note = region
    if load.seismic and soil.seismic_bearing_factor != 1.0:
        bearing_values = (*bearing_values, ("qa", soil.allowable_pressure), ("factor sismo qa", soil.seismic_bearing_factor))
        bearing_note = f"{region}; combinacion con sismo: qa x {soil.seismic_bearing_factor:g} (D-079)"
    return [
        Check(BEARING, Status.PASS if bearing_ok else Status.FAIL, clause=bearing_clause, demand=pressure.pmax,
              capacity=capacity, unit="N/mm2", values=bearing_values, note=bearing_note, member=footing.id, case=load.case),
        # La razón es el mínimo exigido sobre la fracción en contacto: cumple con razón ≤ 1.
        # Áreas en contacto y mínima (D-103): la comparación que la memoria muestra en la combinación de menor contacto.
        Check(CONTACT, Status.PASS if contact_ok else Status.FAIL, clause=contact_clause, demand=soil.min_contact_fraction,
              capacity=fraction, values=(*values, ("contacto", fraction), ("A contacto", fraction * footing.area),
                                         ("A minima", soil.min_contact_fraction * footing.area)),
              note=region, member=footing.id, case=load.case),
        sliding_check(stability_clause, footing, soil, load, (resultant, fraction)),
        overturning_check(stability_clause, footing, soil, load, resultant),
    ]


def service_checks(profile: Profile, footing: Footing, soil: Soil) -> list[Check]:
    loads = [load for load in footing.loads if load.kind == "service"]
    if not loads:
        error = incomplete("La zapata no tiene casos de servicio", member=footing.id)
        return [Check(BEARING, Status.INCOMPLETE, (error,), profile.footing.clauses()["bearing"], member=footing.id)]
    return [check for load in loads for check in _case_checks(profile, footing, soil, load, base_resultant(footing, soil, load))]


def combined_service_checks(profile: Profile, footing: CombinedFooting, soil: Soil) -> list[Check]:
    """La misma revisión geotécnica para una zapata combinada (D-080), con la resultante de las columnas; la fuerza
    horizontal del deslizamiento es la suma de las dos."""
    cases = [loads for loads in footing.cases() if loads[0].kind == "service"]
    if not cases:
        error = incomplete("La zapata combinada no tiene casos de servicio", member=footing.id)
        return [Check(BEARING, Status.INCOMPLETE, (error,), profile.footing.clauses()["bearing"], member=footing.id)]
    checks = []
    for loads in cases:
        checks += _case_checks(profile, footing, soil, combined_load(loads), combined_resultant(footing, soil, loads))
    return checks
