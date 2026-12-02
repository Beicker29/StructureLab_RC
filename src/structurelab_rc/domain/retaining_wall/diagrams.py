"""Diagramas de momento y cortante del muro en voladizo (D-175): la envolvente de los casos mayorados de la pantalla, la
puntera y el talón, por franja de 1 m, con las mismas funciones de las verificaciones (stem_section, toe y heel_section).

- Pantalla: posición = altura sobre la cara superior de la base, de la unión a la corona; M > 0 tracciona la cara del
  relleno y V es el empuje sobre la sección. Sección crítica: la unión con la base (flexión y cortante, D-173).
- Puntera: posición = distancia al borde de la puntera, del borde a la cara exterior de la pantalla; M > 0 tracciona la
  cara inferior y V > 0 hacia arriba (el del cuerpo libre entre el borde y la sección). Secciones críticas: la cara
  (flexión) y a d de ella (cortante).
- Talón: posición = distancia al borde de la puntera, de la cara del relleno de la pantalla al extremo; M > 0 tracciona la
  cara superior y V > 0 hacia abajo (el del cuerpo libre entre la sección y el extremo). Sección crítica: la cara.

Sin casos mayorados en equilibrio con el suelo no hay diagramas.
"""

from structurelab_rc.domain.basis import Basis
from structurelab_rc.domain.envelope import Envelope, Section, envelope, fixed
from structurelab_rc.domain.retaining_wall.base import case_pressure, heel_section, toe_section, toe_shear_section
from structurelab_rc.domain.retaining_wall.slab import STRIP
from structurelab_rc.domain.retaining_wall.stem import stem_section
from structurelab_rc.domain.retaining_wall.thrust import case_thrust, stability_thrust, stem_thrust
from structurelab_rc.mechanics.materials import NoEquilibrium
from structurelab_rc.model.retaining_wall import RetainingSoil, RetainingWall

_SAMPLES = 40  # intervalos de cada diagrama

STEM, TOE, HEEL = "Pantalla (por metro)", "Puntera (por metro)", "Talon (por metro)"


def _points(start: float, end: float, extra: tuple[float, ...] = ()) -> list[float]:
    return sorted({*(start + (end - start) * index / _SAMPLES for index in range(_SAMPLES + 1)), *extra})


def wall_diagrams(basis: Basis, wall: RetainingWall, soil: RetainingSoil) -> list[Envelope]:
    """Las envolventes de la pantalla, la puntera y el talón (las que existan); vacía sin casos mayorados en equilibrio."""
    cases = [case for case in wall.cases if case.kind == "factored"]
    thrust, face_thrust = stability_thrust(wall, soil), stem_thrust(wall, soil)
    try:
        pressures = [case_pressure(wall, soil, case, thrust) for case in cases]
    except NoEquilibrium:
        return []
    if not cases:
        return []
    names = [case.case for case in cases]
    count = len(cases)
    union: list[Section] = [(fixed(0.0, count), "union con la base")]
    heights = _points(0.0, wall.stem_height)
    stem = [[_sample(z, stem_section(wall, soil, own, z)) for z in heights]
            for own in ((case, case_thrust(wall, soil, case, face_thrust)) for case in cases)]
    diagrams = [envelope(STEM, stem, names, ([(0.0, "union con la base")], [(0, len(heights) - 1)], True), union)]
    if wall.toe > 0:
        at_d = toe_shear_section(basis, wall)
        sections: list[Section] = [(fixed(wall.toe, count), "cara exterior de la pantalla")]
        if at_d > 0:
            sections.insert(0, (fixed(at_d, count), "a d de la cara exterior"))
        positions = _points(0.0, wall.toe, (at_d,) if at_d > 0 else ())
        toe = [[_sample(x, toe_section(wall, soil, case, pressure, x)) for x in positions]
               for case, pressure in zip(cases, pressures, strict=True)]
        diagrams.append(envelope(TOE, toe, names, ([(wall.toe, "cara exterior de la pantalla")], [(0, len(positions) - 1)], True),
                                 sections))
    if wall.heel > 0:
        face = wall.toe + wall.stem_thickness
        positions = _points(face, wall.base_width)
        heel = [[_sample(x, heel_section(wall, soil, (case, thrust, pressure), x)) for x in positions]
                for case, pressure in zip(cases, pressures, strict=True)]
        diagrams.append(envelope(HEEL, heel, names, ([(face, "cara del relleno de la pantalla")], [(0, len(positions) - 1)], True),
                                 [(fixed(face, count), "cara del relleno de la pantalla")]))
    return diagrams


def _sample(position: float, section: tuple[float, float]) -> tuple[float, float, float]:
    """(posición, M, V) de la envolvente con (V, M) por mm de muro, llevados a la franja de 1 m."""
    return position, section[1] * STRIP, section[0] * STRIP
