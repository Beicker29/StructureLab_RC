"""Modelos puntal-tensor según NSR-10, Apéndice C-A (fase F5a, D-191): φ, βs, resistencia efectiva del puntal y
resistencia del tensor. Las zonas nodales (C-A.5), los anchos y el refuerzo de C-A.3.3 van en F5b."""

_PHI = 0.75
_STRESS_FACTOR = 0.85
_TIE_FY_MAX = 550.0
_LAMBDA_FACTOR = 0.60
_BETA_S = {
    "uniform": 1.0,  # C-A.3.2.1: sección transversal uniforme
    "bottle_reinforced": 0.75,  # C-A.3.2.2(a): botella con refuerzo que cumple C-A.3.3
    "tension": 0.40,  # C-A.3.2.3: en elementos sometidos a tracción o alas en tracción
}
_BETA_S_LAMBDA = {"bottle_unreinforced", "other"}  # C-A.3.2.2(b) y C-A.3.2.4: 0.60λ


def clauses() -> dict[str, str]:
    return {
        "phi": "C.9.3.2.6",
        "design": "C-A.2.6",
        "strut_coefficient": "C-A.3.2.1 a C-A.3.2.4",
        "confinement": "C-A.3.2",
        "strut_strength": "C-A.3.2",
        "tie_strength": "C-A.4.1",
        "tie_fy": "C.9.4",
        "crossings": "C-A.2.4",
    }


def strength_reduction() -> float:
    """C.9.3.2.6: φ = 0.75 para los modelos puntal-tensor y sus puntales, tensores, zonas de nodos y áreas de apoyo
    (C-A.2.6, ec. C-A-1)."""
    return _PHI


def default_strut_category() -> str:
    """La categoría de biela del LP por omisión ([M-3], D-191): C-A.3.2.2(a) (βs = 0.75), que supone el refuerzo de
    C-A.3.3; F5b verifica ese refuerzo."""
    return "bottle_reinforced"


def strut_coefficient(category: str, lam: float) -> float | None:
    """βs de C-A.3.2 por la categoría declarada: uniform 1.0 (C-A.3.2.1), bottle_reinforced 0.75 (C-A.3.2.2(a)),
    bottle_unreinforced 0.60λ (C-A.3.2.2(b)), tension 0.40 (C-A.3.2.3) y other 0.60λ (C-A.3.2.4); λ de C.8.6.1. None si
    la categoría no existe en el perfil."""
    if category in _BETA_S_LAMBDA:
        return _LAMBDA_FACTOR * lam
    return _BETA_S.get(category)


def confinement_factor(a1: float | None, a2: float | None) -> float:
    """C-A.3.2 (ec. C-A-3) no tiene factor de confinamiento: 1.0 siempre (no se usa la Tabla 23.4.3(b) del ACI 318-25;
    sin respaldo cruzado). a1 y a2 no se usan."""
    return 1.0


def strut_effective_strength(fc: float, beta_s: float, beta_c: float) -> float:
    """Ecuación (C-A-3): fce = 0.85·βs·f'c, en MPa; beta_c es 1.0 en este perfil (confinement_factor) y no entra."""
    return _STRESS_FACTOR * beta_s * fc


def tie_yield_limit() -> float:
    """C.9.4: fy ≤ 550 MPa en los cálculos de diseño."""
    return _TIE_FY_MAX


def tie_nominal_strength(ats: float, fy: float) -> float:
    """Ecuación (C-A-6) sin preesfuerzo (Atp = 0): Fnt = Ats·fy, con fy ≤ 550 MPa (C.9.4); en N."""
    return ats * min(fy, _TIE_FY_MAX)
