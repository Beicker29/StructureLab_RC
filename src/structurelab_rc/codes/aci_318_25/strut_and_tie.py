"""Modelos de bielas y tirantes según ACI CODE-318-25, capítulo 23 (fase F5a, D-191): φ, βs, βc, resistencia efectiva
de la biela y resistencia del tirante. Los nudos (23.9), los anchos y el refuerzo distribuido (23.5) van en F5b."""

import math

_PHI = 0.75
_STRESS_FACTOR = 0.85
_BETA_C_MAX = 2.0
_TIE_FY_MAX = 550.0
_BETA_S = {
    "tension_zone": 0.4,  # (a) en miembros o zonas a tracción
    "beam_column_joint": 0.75,  # (b) nudo viga-columna interior que cumple los capítulos 15 y 18
    "boundary": 1.0,  # (c) de borde
    "distributed_reinforcement": 0.75,  # (d) interior con el refuerzo de la Tabla 23.5.1 (a) o (b)
    "diagonal_tension_checked": 0.75,  # (e) interior sin ese refuerzo que cumple la ec. 23.4.4 (se verifica en F5b)
    "other": 0.4,  # (f) interior sin refuerzo ni 23.4.4
}


def clauses() -> dict[str, str]:
    return {
        "phi": "21.2.1(g)",
        "design": "23.3.1",
        "strut_coefficient": "Tabla 23.4.3(a)",
        "confinement": "Tabla 23.4.3(b)",
        "strut_strength": "23.4.3",
        "tie_strength": "23.7.2",
        "tie_fy": "Tabla 20.2.2.4(a)",
        "crossings": "23.2.5, 23.2.6",
    }


def strength_reduction() -> float:
    """Tabla 21.2.1(g): φ = 0.75 para bielas, tirantes, zonas nodales y áreas de apoyo del capítulo 23 (23.3.2)."""
    return _PHI


def default_strut_category() -> str:
    """La categoría de biela del LP por omisión ([M-3], D-191): la fila (d) de la Tabla 23.4.3(a) (βs = 0.75), que
    supone el refuerzo distribuido de la Tabla 23.5.1; F5b verifica ese refuerzo."""
    return "distributed_reinforcement"


def strut_coefficient(category: str, lam: float) -> float | None:
    """βs de la Tabla 23.4.3(a) por la categoría declarada: tension_zone 0.4, beam_column_joint 0.75, boundary 1.0,
    distributed_reinforcement 0.75, diagonal_tension_checked 0.75 (exige la ec. 23.4.4) y other 0.4. La tabla no tiene
    λ (lam se usa en NSR-10). None si la categoría no existe en el perfil."""
    return _BETA_S.get(category)


def confinement_factor(a1: float | None, a2: float | None) -> float:
    """βc de la Tabla 23.4.3(b): mín(√(A2/A1), 2.0) en el extremo de una biela unido a un nudo con superficie de apoyo de
    área A1 (A2 según 22.8.3); 1.0 en los demás casos (a1 o a2 None)."""
    if a1 is None or a2 is None:
        return 1.0
    return min(math.sqrt(a2 / a1), _BETA_C_MAX)


def strut_effective_strength(fc: float, beta_s: float, beta_c: float) -> float:
    """Ecuación (23.4.3): fce = 0.85·βc·βs·f'c, en MPa."""
    return _STRESS_FACTOR * beta_c * beta_s * fc


def tie_yield_limit() -> float:
    """Tabla 20.2.2.4(a), regiones diseñadas por bielas y tirantes: fy ≤ 550 MPa en los tirantes longitudinales."""
    return _TIE_FY_MAX


def tie_nominal_strength(ats: float, fy: float) -> float:
    """Ecuación (23.7.2) sin preesfuerzo (Atp = 0): Fnt = Ats·fy, con fy ≤ 550 MPa (Tabla 20.2.2.4(a)); en N."""
    return ats * min(fy, _TIE_FY_MAX)
