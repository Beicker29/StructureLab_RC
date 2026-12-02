"""Verificaciones del muro de contención en voladizo (D-173, fase A).

El empuje (decisión 9) queda BLOCKED si la fórmula de la teoría declarada no vale para el muro (c' > 0 con Coulomb,
α > φ', Ko con talud) o, en un caso con sismo, si el de D-177 no vale (Ko, K declarado, |α + θ'| > φ'); si no, la
estabilidad y las presiones de cada caso de servicio, y la pantalla y la base (talón, puntera, longitudinal y desarrollo)
con los casos mayorados.
"""

from structurelab_rc.domain.basis import Basis
from structurelab_rc.domain.check import Check
from structurelab_rc.domain.retaining_wall.base import base_checks
from structurelab_rc.domain.retaining_wall.stability import stability_checks
from structurelab_rc.domain.retaining_wall.stem import stem_checks
from structurelab_rc.domain.retaining_wall.thrust import case_thrust, stability_thrust, stem_thrust
from structurelab_rc.domain.status import Status
from structurelab_rc.errors import blocked
from structurelab_rc.model.retaining_wall import RetainingSoil, RetainingWall

THRUST = "Empuje del relleno"
CLAUSE = "D-173"


def retaining_wall_checks(basis: Basis, wall: RetainingWall, soil: RetainingSoil) -> list[Check]:
    thrust = stability_thrust(wall, soil)
    for own, case in [(thrust, None), *((case_thrust(wall, soil, case, thrust), case) for case in wall.cases)]:
        if own.blocked:
            name = None if case is None else case.case
            error = blocked(own.blocked, member=wall.id) if name is None else blocked(own.blocked, member=wall.id, case=name)
            return [Check(THRUST, Status.BLOCKED, (error,), CLAUSE, note=f"plano {own.plane.name}", member=wall.id, case=name)]
    return [*stability_checks(basis.profile, wall, soil, thrust), *stem_checks(basis, wall, soil, stem_thrust(wall, soil)),
            *base_checks(basis, wall, soil, thrust)]
