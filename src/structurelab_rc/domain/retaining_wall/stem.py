"""Pantalla del muro en voladizo (D-173, fase A, etapa 3), por franja de 1 m de muro.

La pantalla es una losa en una dirección empotrada en la base (ACI 13.3.6.1; NSR-10 C.14.1.2, flexión según C.10). La
sección crítica de flexión y de cortante es la unión con la base (ACI 13.3.6.3; en la NSR-10, la misma por decisión del
usuario, como el manual ACI). Las demandas salen del empuje sobre la cara de la pantalla (stem_thrust) por el factor del
empuje de cada caso mayorado: Vu = P_h y Mu = P_h·H/3, con H la altura del relleno sobre la base, más la sobrecarga
(K·q·H a H/2) con su factor (D-176); la carga axial se desprecia (D-173). Las barras verticales de la cara del relleno
resisten la flexión, con d = espesor − recubrimiento − db/2.

Verificaciones, como el ejemplo 2 del manual ACI MNL-17(21), con las de losa de slab.py: flexión (φMn ≥ Mu) y tracción
controlada; As mínimo de losa y separación máxima; separación por agrietamiento; cortante sin refuerzo de cortante
(φVc ≥ Vu) y el límite de la sección; refuerzo horizontal de cada cara (la mitad de la cuantía del perfil en cada una) y su
separación; verticales de la cara exterior (la mitad del refuerzo de retracción) y su separación.
"""

from dataclasses import replace

from structurelab_rc.detailing.schedule import hook_leg
from structurelab_rc.domain.basis import Basis
from structurelab_rc.domain.check import Check
from structurelab_rc.domain.footing.detailing import bar_hook
from structurelab_rc.domain.retaining_wall.section import wall_section
from structurelab_rc.domain.retaining_wall.slab import (
    STRIP,
    Slab,
    flexure_checks,
    per_strip,
    reinforcement_checks,
    shear_checks,
    status,
)
from structurelab_rc.domain.retaining_wall.thrust import Thrust
from structurelab_rc.domain.status import Status
from structurelab_rc.errors import incomplete
from structurelab_rc.model.retaining_wall import RetainingWall

PART = "pantalla"
FLEXURE = f"Flexion {PART}"
STRAIN = f"Deformacion neta de traccion {PART}"
MINIMUM = f"Acero minimo {PART}"
SPACING = f"Separacion maxima {PART}"
CRACK = f"Separacion por agrietamiento {PART}"
SHEAR = f"Cortante {PART}"
SHEAR_SECTION = f"Dimensiones de la seccion por cortante {PART}"
HORIZONTAL = "Refuerzo horizontal pantalla"
HORIZONTAL_SPACING = "Separacion refuerzo horizontal pantalla"
FRONT = "Refuerzo vertical cara exterior pantalla"
FRONT_SPACING = "Separacion vertical cara exterior pantalla"
SECTION_NOTE = "Union de la pantalla con la base"
CROWN_BACK = "Gancho de la corona pantalla, cara del relleno"
CROWN_FRONT = "Gancho de la corona pantalla, cara exterior"


def stem_section(thrust: Thrust, factors: tuple[float, float], height: float) -> tuple[float, float]:
    """(V, M) de la pantalla a la altura height sobre la cara superior de la base, por mm de muro, con los factores
    (empuje, sobrecarga) de un caso: el empuje triangular del relleno que queda encima, de altura h = H − height (½·K·γ·h²,
    a h/3), y el rectangular de la sobrecarga (K·q·h, a h/2, D-176), sus componentes horizontales. En la unión
    (height = 0), Vu y Mu de las verificaciones. Por encima del relleno, nulos (D-175, diagramas)."""
    total = thrust.plane.height
    if total <= 0:
        return 0.0, 0.0
    depth = max(total - height, 0.0)
    earth, surcharge = factors
    soil = earth * thrust.horizontal * (depth / total) ** 2
    pushed = surcharge * thrust.surcharge[0] * depth / total
    return soil + pushed, soil * depth / 3 + pushed * depth / 2


def stem_demands(wall: RetainingWall, thrust: Thrust, kind: str = "factored",
                 height: float = 0.0) -> list[tuple[str, float, float]]:
    """(caso, Vu, Mu) por franja de 1 m (N y N·mm) de cada caso de ese tipo, a la altura height sobre la base (en la unión,
    por omisión)."""
    out = []
    for case in wall.cases:
        if case.kind == kind:
            shear, moment = stem_section(thrust, (case.earth_factor, wall.case_surcharge(case)[0]), height)
            out.append((case.case, shear * STRIP, moment * STRIP))
    return out


def stem_moment(wall: RetainingWall, thrust: Thrust) -> float:
    """El mayor Mu de la pantalla en la unión con la base por franja de 1 m (N·mm), el de su flexión; 0 sin casos
    mayorados. Lo usa el despiece para la clase de los empalmes (D-175)."""
    return max((mu for _, _, mu in stem_demands(wall, thrust)), default=0.0)


def stem_checks(basis: Basis, wall: RetainingWall, thrust: Thrust) -> list[Check]:
    """Las verificaciones de la pantalla con el empuje sobre su cara (thrust, sin factores, por mm de muro)."""
    rules, clauses = basis.profile.retaining_wall, basis.profile.retaining_wall.clauses()
    slab = Slab(PART, wall.stem_thickness, wall.stem_cover, wall.stem.back, wall.id, SECTION_NOTE)
    demands = stem_demands(wall, thrust)
    if not demands:
        error = incomplete("La pantalla no tiene casos mayorados", member=wall.id)
        checks = [Check(FLEXURE, Status.INCOMPLETE, (error,), clauses["stem_strength"], member=wall.id)]
    else:
        checks = _strength_checks(basis, wall, thrust, slab)
    service = [mu for _, _, mu in stem_demands(wall, thrust, "service")]
    rule_values = (rules.stem_min_reinforcement_ratio(basis.materials.fy), rules.stem_max_spacing(wall.stem_thickness),
                   max(service, default=None))
    checks += reinforcement_checks(basis, slab, rule_values,
                                   (clauses["stem_min_reinforcement"], clauses["stem_spacing"], clauses["stem_crack_spacing"]))
    return checks + _distribution_checks(basis, wall) + _crown_checks(basis, wall)


_SECTIONS = 10  # tramos de la pantalla de espesor variable en que se revisa la resistencia (D-176)


def _strength_checks(basis: Basis, wall: RetainingWall, thrust: Thrust, slab: Slab) -> list[Check]:
    """Flexión y cortante: en la unión con la base (ACI 13.3.6.3); con espesor variable, también en cada décimo de la
    altura del relleno con el espesor (y la d) de esa altura, y de cada verificación queda la sección que gobierna
    (D-176)."""
    rules, clauses = basis.profile.retaining_wall, basis.profile.retaining_wall.clauses()
    section = wall_section(wall)
    constant = wall.crown_thickness == wall.stem_thickness
    heights = [0.0] if constant else [wall.backfill_height * index / _SECTIONS for index in range(_SECTIONS)]
    found: dict[str, list[Check]] = {}
    for height in heights:
        thickness = section.thickness(section.hb + height)
        own = slab if height == 0 else replace(slab, thickness=thickness,
                                                note=f"A {height:.0f} mm sobre la base, espesor {thickness:.0f} mm")
        demands = stem_demands(wall, thrust, height=height)
        for check in (*flexure_checks(basis, own, [(case, mu) for case, _, mu in demands],
                                      (clauses["stem_strength"], clauses["stem_net_tensile_strain"])),
                      *shear_checks(basis, own, demands, (rules.stem_concrete_shear, clauses["stem_shear"]))):
            found.setdefault(check.name, []).append(check)
    return [max(options, key=_severity) for options in found.values()]


_SEVERITY = {Status.FAIL: 3, Status.INCOMPLETE: 2, Status.BLOCKED: 1, Status.PASS: 0}


def _severity(check: Check) -> tuple[int, float]:
    """El orden de gravedad de una verificación: su estado y la razón demanda/capacidad."""
    ratio = (check.demand or 0.0) / check.capacity if check.capacity else 0.0
    return _SEVERITY[check.status], ratio


def _crown_checks(basis: Basis, wall: RetainingWall) -> list[Check]:
    """El gancho declarado de la corona de las verticales de cada cara cabe en la pantalla (decisión del usuario, D-175):
    su pata dibujada (la L del de 90° o el ancho exterior de la U del de 180°, la de la cartilla) frente al espesor menos
    los dos recubrimientos. Sin gancho declarado, ninguna."""
    crown = wall.stem.crown_end
    if crown is None:
        return []
    clause = f"{basis.profile.detailing.clauses()['hook']}; cabe en la pantalla (D-175)"
    room = wall.crown_thickness - 2 * wall.stem_cover  # el espesor de la corona (D-176)
    checks = []
    for name, bars in ((CROWN_BACK, wall.stem.back), (CROWN_FRONT, wall.stem.front)):
        _, diameter = per_strip(basis, bars)
        hook = bar_hook(basis, diameter, crown)
        assert hook is not None
        leg = hook_leg(hook, diameter)
        note = "" if leg <= room else "no cabe: use un gancho de 180 grados o una pantalla mas gruesa"
        checks.append(Check(name, status(leg <= room), clause=clause, demand=leg, capacity=room, unit="mm",
                            values=(("db", diameter),), note=note, member=wall.id))
    return checks


def _distribution_checks(basis: Basis, wall: RetainingWall) -> list[Check]:
    """Refuerzo horizontal de cada cara y verticales de la cara exterior, con sus separaciones."""
    materials, rules = basis.materials, basis.profile.retaining_wall
    clauses = rules.clauses()
    member, thickness = wall.id, wall.stem_thickness
    horizontal, horizontal_db = per_strip(basis, wall.stem.horizontal)
    each_face = rules.stem_horizontal_ratio(materials.fy, horizontal_db) * STRIP * thickness / 2
    front, _ = per_strip(basis, wall.stem.front)
    front_required = rules.stem_front_ratio(materials.fy) * STRIP * thickness
    horizontal_max, front_max = rules.stem_horizontal_max_spacing(thickness), rules.stem_front_max_spacing(thickness)
    return [
        Check(HORIZONTAL, status(horizontal >= each_face), clause=clauses["stem_horizontal"], demand=each_face,
              capacity=horizontal, unit="mm2/m", note="En cada cara: la mitad de la cuantia, sobre el area bruta", member=member),
        Check(HORIZONTAL_SPACING, status(wall.stem.horizontal.spacing <= horizontal_max), clause=clauses["stem_horizontal"],
              demand=wall.stem.horizontal.spacing, capacity=horizontal_max, unit="mm", member=member),
        Check(FRONT, status(front >= front_required), clause=clauses["stem_front"], demand=front_required, capacity=front,
              unit="mm2/m", member=member),
        Check(FRONT_SPACING, status(wall.stem.front.spacing <= front_max), clause=clauses["stem_front"],
              demand=wall.stem.front.spacing, capacity=front_max, unit="mm", member=member),
    ]
