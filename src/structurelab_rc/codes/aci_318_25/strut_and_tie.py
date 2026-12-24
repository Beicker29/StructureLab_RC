"""Modelos de bielas y tirantes según ACI CODE-318-25, capítulo 23 (fase F5a, D-191): φ, βs, βc, resistencia efectiva
de la biela y resistencia del tirante; y (fase F5b-1, D-192) βn y resistencia de las zonas nodales (23.9), ángulo
mínimo (23.2.7), refuerzo distribuido mínimo (23.5) y alcance sísmico (23.11)."""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass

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
        "strut_nominal": "23.4.1",
        "node_coefficient": "Tabla 23.9.2",
        "node_strength": "23.9.1, 23.9.2",
        "node_area": "23.9.4",
        "angle": "23.2.7",
        "distributed": "Tabla 23.5.1, 23.5.2",
        "restrained": "23.5.3",
        "anchorage": "23.8.5",
        "strut_width": "R23.2.6 (Fig. R23.2.6b)",
        "tie_width": "R23.8.1",
        "anchorage_length": "R23.8.4",
        "seismic": "23.11",
        "overstrength": "23.11.1(b)",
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


_BETA_N = {"CCC": 1.0, "CCT": 0.80, "CTT": 0.60}  # Tabla 23.9.2 (a), (b) y (c)
_MIN_ANGLE = 25.0
_GRID_RATIO = 0.0025
_MAX_SPACING = 300.0
_MIN_LAYER_ANGLE = 40.0
_TWO_PLANES_THICKNESS = 250.0
_MAX_PLANE_SPACING = 600.0
_GRID_LAYERS = 2  # malla ortogonal: dos capas
_MIN_PLANES = 2  # 23.5.2(d): al menos dos planos, uno cerca de cada cara
_MIN_OVERSTRENGTH = 2.5  # 23.11.1(b): Ωo
_ORTHOGONAL_TOLERANCE = 1.0  # grados: dos capas a 90° ± 1° forman la malla ortogonal de la fila (a)


@dataclass(frozen=True)
class DistributedResult:
    """Resultado del refuerzo distribuido mínimo: si cumple (None si el criterio no aplica), los valores calculados, el
    numeral y los motivos de incumplimiento."""

    satisfied: bool | None
    values: tuple[tuple[str, float], ...]
    clause: str
    reasons: tuple[str, ...] = ()


def strut_category(role: str, reinforced: bool) -> str | None:
    """La fila de la Tabla 23.4.3(a) de una biela según su papel en el modelo (D-192): boundary → (c) 1.0; interior → (d)
    0.75 con el refuerzo de la Tabla 23.5.1 (a) o (b), si no (f) 0.4; tension → (a) 0.4. None si el papel no existe."""
    if role == "boundary":
        return "boundary"
    if role == "interior":
        return "distributed_reinforcement" if reinforced else "other"
    if role == "tension":
        return "tension_zone"
    return None


def node_coefficient(kind: str) -> float | None:
    """βn de la Tabla 23.9.2: CCC (zona limitada por bielas, áreas de apoyo o ambas) 1.0; CCT (ancla un tirante) 0.80;
    CTT (ancla dos o más) 0.60. None si la clase no existe."""
    return _BETA_N.get(kind)


def node_effective_strength(fc: float, beta_n: float, beta_c: float) -> float:
    """Ecuación (23.9.2): fce = 0.85·βc·βn·f'c, en MPa (βc de la Tabla 23.4.3(b))."""
    return _STRESS_FACTOR * beta_c * beta_n * fc


def strut_nominal_strength(fce: float, acs: float) -> float:
    """Ecuación (23.4.1a), biela sin refuerzo longitudinal: Fns = fce·Acs, en N."""
    return fce * acs


def node_nominal_strength(fce: float, anz: float) -> float:
    """Ecuación (23.9.1): Fnn = fce·Anz, en N (Anz de 23.9.4)."""
    return fce * anz


def min_strut_tie_angle() -> float:
    """23.2.7: el ángulo entre los ejes de una biela y un tirante que llegan a un mismo nudo es al menos 25°."""
    return _MIN_ANGLE


def _acute(first: float, second: float) -> float:
    """Ángulo agudo entre dos rectas de direcciones dadas en radianes, en grados."""
    d = math.degrees(abs(first - second)) % 180.0
    return min(d, 180.0 - d)


def distributed_reinforcement(layers: Sequence[tuple[float, float, float]], thickness: float, fc: float,  # noqa: PLR0913, PLR0917
                              strut_angle: float, planes: int, plane_spacing: float) -> DistributedResult:
    """Tabla 23.5.1 y 23.5.2 (b)–(e) para una biela de dirección strut_angle (rad). layers: (área de la capa en todos los
    planos por separación, en mm²; separación, mm; dirección, grados desde x). Malla ortogonal (dos capas a 90°): 0.0025
    en cada dirección (fila (a)); una dirección: 0.0025/sin²α1 (fila (b)), con α1 el ángulo con la biela ≥ 40°
    (23.5.2(c)). Separaciones ≤ 300 mm (23.5.2(b)); con b > 250 mm, al menos dos planos (23.5.2(d)) a no más de 600 mm
    (23.5.2(e)). La cuantía es sobre toda la sección (23.5.2). fc no interviene en este perfil."""
    ratios = [area / (thickness * spacing) for area, spacing, _ in layers]
    values: list[tuple[str, float]] = [(f"rho capa {i + 1}", ratio) for i, ratio in enumerate(ratios)]
    reasons: list[str] = []
    if len(layers) == _GRID_LAYERS and abs(_acute(math.radians(layers[0][2]), math.radians(layers[1][2])) - 90.0) <= _ORTHOGONAL_TOLERANCE:
        values.append(("rho min", _GRID_RATIO))
        if min(ratios) < _GRID_RATIO:
            reasons.append(f"malla ortogonal con cuantía {min(ratios):.5f} < {_GRID_RATIO} (Tabla 23.5.1(a))")
        clause = "Tabla 23.5.1(a)"
    elif len(layers) == 1:
        alpha = _acute(math.radians(layers[0][2]), strut_angle)
        required = _GRID_RATIO / math.sin(math.radians(alpha)) ** 2 if alpha > 0 else math.inf
        values += [("alpha1 [deg]", alpha), ("rho min", required)]
        if alpha < _MIN_LAYER_ANGLE:
            reasons.append(f"ángulo con la biela {alpha:.1f}° < {_MIN_LAYER_ANGLE:g}° (23.5.2(c))")
        if ratios[0] < required:
            reasons.append(f"cuantía {ratios[0]:.5f} < 0.0025/sin²α1 = {required:.5f} (Tabla 23.5.1(b))")
        clause = "Tabla 23.5.1(b)"
    else:
        return DistributedResult(False, tuple(values), "Tabla 23.5.1",
                                 ("la Tabla 23.5.1 solo admite una malla ortogonal o una sola dirección",))
    if any(spacing > _MAX_SPACING for _, spacing, _ in layers):
        reasons.append(f"separación > {_MAX_SPACING:g} mm (23.5.2(b))")
    if thickness > _TWO_PLANES_THICKNESS and planes < _MIN_PLANES:
        reasons.append(f"espesor > {_TWO_PLANES_THICKNESS:g} mm con un solo plano (23.5.2(d))")
    if planes >= _MIN_PLANES and plane_spacing > _MAX_PLANE_SPACING:
        reasons.append(f"separación entre planos > {_MAX_PLANE_SPACING:g} mm (23.5.2(e))")
    return DistributedResult(not reasons, tuple(values), f"{clause}; 23.5.2", tuple(reasons))


def seismic_scope(level: str) -> bool:
    """23.11: las regiones del sistema sismorresistente en SDC D, E o F (nivel special del perfil) siguen 23.11."""
    return level == "special"


def min_overstrength() -> float | None:
    """23.11.1(b): el Ωo mínimo del sismo E con el que no aplican 23.11.2 a 23.11.5 (sin análisis detallado que justifique uno
    menor). El Capítulo 18 sigue aplicando (23.11.1(a))."""
    return _MIN_OVERSTRENGTH


def distributed_required() -> bool:
    """23.5.1: en las regiones D diseñadas por bielas y tirantes, el refuerzo distribuido mínimo de la Tabla 23.5.1 es
    obligatorio (salvo bielas restringidas, fila (c) y 23.5.3)."""
    return True
