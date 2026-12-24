"""Modelos puntal-tensor según NSR-10, Apéndice C-A (fase F5a, D-191): φ, βs, resistencia efectiva del puntal y
resistencia del tensor; y (fase F5b-1, D-192) βn y resistencia de las zonas nodales (C-A.5), ángulo mínimo (C-A.2.5)
y refuerzo que atraviesa los puntales (C-A.3.3)."""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass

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
        "strut_nominal": "C-A.3.1",
        "node_coefficient": "C-A.5.2",
        "node_strength": "C-A.5.1, C-A.5.2",
        "node_area": "C-A.5.1",
        "angle": "C-A.2.5",
        "distributed": "C-A.3.3",
        "restrained": "C-A.3.3",
        "anchorage": "C-A.4.3",
        "strut_width": "C-RA.1 (Fig. C-RA.1.5)",
        "tie_width": "C-RA.4.2",
        "anchorage_length": "C-RA.4.3",
        "seismic": "C-A",
        "overstrength": "",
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


_BETA_N = {"CCC": 1.0, "CCT": 0.80, "CTT": 0.60}  # C-A.5.2.1, C-A.5.2.2 y C-A.5.2.3
_MIN_ANGLE = 25.0
_CROSSING_INDEX = 0.003
_FC_LIMIT = 40.0
_MIN_LAYER_ANGLE = 40.0


@dataclass(frozen=True)
class DistributedResult:
    """Resultado del refuerzo que atraviesa el puntal: si cumple (None si el criterio no aplica), los valores calculados,
    el numeral y los motivos de incumplimiento."""

    satisfied: bool | None
    values: tuple[tuple[str, float], ...]
    clause: str
    reasons: tuple[str, ...] = ()


def strut_category(role: str, reinforced: bool) -> str | None:
    """La categoría de C-A.3.2 de un puntal según su papel en el modelo (D-192): boundary → sección uniforme
    (C-A.3.2.1) 1.0; interior → botella con el refuerzo de C-A.3.3 (C-A.3.2.2(a)) 0.75, si no sin él (C-A.3.2.2(b))
    0.60λ; tension → C-A.3.2.3, 0.40. None si el papel no existe."""
    if role == "boundary":
        return "uniform"
    if role == "interior":
        return "bottle_reinforced" if reinforced else "bottle_unreinforced"
    if role == "tension":
        return "tension"
    return None


def node_coefficient(kind: str) -> float | None:
    """βn de C-A.5.2: C-C-C (zona limitada por puntales o áreas de apoyo) 1.0 (C-A.5.2.1); C-C-T (ancla un tensor) 0.80
    (C-A.5.2.2); C-T-T (ancla dos o más) 0.60 (C-A.5.2.3). None si la clase no existe."""
    return _BETA_N.get(kind)


def node_effective_strength(fc: float, beta_n: float, beta_c: float) -> float:
    """Ecuación (C-A-8): fce = 0.85·βn·f'c, en MPa; beta_c es 1.0 en este perfil (confinement_factor) y no entra."""
    return _STRESS_FACTOR * beta_n * fc


def strut_nominal_strength(fce: float, acs: float) -> float:
    """Ecuación (C-A-2): Fns = fce·Acs, en N (puntal sin refuerzo longitudinal)."""
    return fce * acs


def node_nominal_strength(fce: float, anz: float) -> float:
    """C-A.5.1 (rotulada «(A-7)» en el original): Fnn = fce·Anz, en N."""
    return fce * anz


def min_strut_tie_angle() -> float:
    """C-A.2.5: el ángulo entre los ejes de un puntal y un tensor que llegan a un mismo nodo no es menor de 25°."""
    return _MIN_ANGLE


def _acute(first: float, second: float) -> float:
    """Ángulo agudo entre dos rectas de direcciones dadas en radianes, en grados."""
    d = math.degrees(abs(first - second)) % 180.0
    return min(d, 180.0 - d)


def distributed_reinforcement(layers: Sequence[tuple[float, float, float]], thickness: float, fc: float,  # noqa: PLR0913, PLR0917
                              strut_angle: float, planes: int, plane_spacing: float) -> DistributedResult:
    """C-A.3.3.1, ec. (C-A-4), para un puntal de dirección strut_angle (rad): Σ(Asi/(bs·si))·sen αi ≥ 0.003, con αi el
    ángulo entre la capa i y el eje del puntal; layers: (área de la capa por separación en mm², separación en mm,
    dirección en grados desde x). Solo con f'c ≤ 40 MPa (si no, None: C-A.3.3 general no está implementado). C-A.3.3.2:
    en una sola dirección, α ≥ 40°. planes y plane_spacing no intervienen en este perfil."""
    if fc > _FC_LIMIT:
        return DistributedResult(None, (), "C-A.3.3.1", (f"f'c = {fc:g} MPa > {_FC_LIMIT:g} MPa: C-A.3.3.1 no aplica",))
    angles = [_acute(math.radians(direction), strut_angle) for _, _, direction in layers]
    index = sum(area / (thickness * spacing) * math.sin(math.radians(alpha))
                for (area, spacing, _), alpha in zip(layers, angles, strict=True))
    values = (*((f"alpha {i + 1} [deg]", alpha) for i, alpha in enumerate(angles)), ("indice", index), ("indice min", _CROSSING_INDEX))
    reasons = []
    if index < _CROSSING_INDEX:
        reasons.append(f"Σ(Asi/(bs·si))·sen αi = {index:.5f} < {_CROSSING_INDEX} (C-A-4)")
    if len(layers) == 1 and angles[0] < _MIN_LAYER_ANGLE:
        reasons.append(f"refuerzo en una dirección a {angles[0]:.1f}° < {_MIN_LAYER_ANGLE:g}° del puntal (C-A.3.3.2)")
    return DistributedResult(not reasons, tuple(values), "C-A.3.3.1, C-A.3.3.2", tuple(reasons))


def seismic_scope(level: str) -> bool:
    """El Apéndice C-A no tiene requisitos sísmicos propios: nunca."""
    return False


def min_overstrength() -> float | None:
    """El Apéndice C-A no tiene requisitos sísmicos que un Ωo permita omitir: ninguno."""
    return None


def distributed_required() -> bool:
    """C-A.3.3: el refuerzo que atraviesa el puntal solo se exige si se usa βs = 0.75 de C-A.3.2.2(a); sin él, el puntal
    va con 0.60λ (C-A.3.2.2(b))."""
    return False
