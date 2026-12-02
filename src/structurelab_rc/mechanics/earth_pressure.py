"""Presión lateral de tierras, por unidad de ancho (N, mm, MPa; ángulos en radianes).

Pasiva de Rankine con coeficiente Kp dado: la presión a la profundidad z es Kp·γ·z + 2c·√Kp. Entre las profundidades top y
top + height:

    Pp = ½·Kp·γ·((top + height)² − top²) + 2c·√Kp·height

Coeficientes de empuje de un relleno granular (c' = 0), de B. M. Das, *Principles of Foundation Engineering*, 8.ª ed.,
2016 (capítulo 12 y §13.3), y *Principles of Geotechnical Engineering* SI, 8.ª ed., 2014 (§13.3):

- Rankine generalizado de Chu (§12.4, ec. 12.14, 12.15 y 12.17): Ka y la inclinación β'_a del empuje respecto a la
  normal a un plano inclinado θ respecto a la vertical. Rankine sobre un plano vertical con relleno inclinado α es su
  caso θ = 0 (Ka = cos α·(cos α − √(cos²α − cos²φ'))/(cos α + √(cos²α − cos²φ')), con β'_a = α; con α = 0,
  tan²(45° − φ'/2)): no tiene función aparte (D-176).
- Coulomb activo (ec. 12.26): β es el ángulo del plano respecto a la horizontal, medido abajo, del lado del muro, y δ'
  la inclinación del empuje respecto a la normal al plano.
- En reposo: Jaky, Ko = 1 − sen φ' (ec. 13.5), y Mayne y Kulhawy, Ko = (1 − sen φ')·OCR^(sen φ') (ec. 13.7).
- η (ec. 13.1): el ángulo con la vertical de la línea AC que limita la zona de corte de Rankine detrás del talón.
- El empuje con sobrecarga uniforme (ec. 12.27 y 12.28): Pa = ½·K·γ_eq·H² con γ_eq = γ + [sen β/sen(β + α)]·2q'/H, donde
  q' es la sobrecarga por área del talud; con q por área horizontal, q' = q·cos α (D-176). Sin sobrecarga, ½·K·γ·H².

Sismo pseudoestático (Das 2016, §12.8; D-177): el problema estático rotado θ' = atan[kh/(1 − kv)] (ec. 12.44), con kh > 0
hacia afuera del relleno y kv > 0 hacia arriba. Seed y Whitman (ec. 12.45): Kae = K(β − θ', α + θ')·sen²β'/(cos θ'·sen²β),
con K el coeficiente de la teoría en el marco rotado; con Coulomb es Mononobe–Okabe (ec. 12.43), y con Chu, el Rankine
rotado. Pae = ½·γ·H²·(1 − kv)·Kae.

Las funciones no revisan su rango de validez (α ≤ φ', c' = 0): eso lo decide quien las llama.
"""

import math


def passive_force(kp: float, unit_weight: float, top: float, height: float, cohesion: float) -> float:
    """Empuje pasivo por unidad de ancho (N/mm) sobre la altura height que empieza a la profundidad top."""
    return 0.5 * kp * unit_weight * ((top + height) ** 2 - top**2) + 2 * cohesion * math.sqrt(kp) * height


def _chu_psi(phi: float, alpha: float, theta: float) -> float:
    """ψ_a (Das 2016, ec. 12.14) = asen(sen α / sen φ') − α + 2θ."""
    return math.asin(math.sin(alpha) / math.sin(phi)) - alpha + 2 * theta


def chu_active_coefficient(phi: float, alpha: float, theta: float) -> float:
    """Ka de Rankine generalizado de Chu (Das 2016, ec. 12.17) sobre un plano inclinado θ respecto a la vertical (positivo
    como en la fig. 12.8), con relleno granular inclinado α."""
    psi = _chu_psi(phi, alpha, theta)
    root = math.sqrt(1 + math.sin(phi) ** 2 - 2 * math.sin(phi) * math.cos(psi))
    return math.cos(alpha - theta) * root / (math.cos(theta) ** 2 * (math.cos(alpha) + math.sqrt(math.sin(phi) ** 2
                                                                                                 - math.sin(alpha) ** 2)))


def chu_inclination(phi: float, alpha: float, theta: float) -> float:
    """β'_a (Das 2016, ec. 12.15): la inclinación del empuje de Chu respecto a la normal al plano."""
    psi = _chu_psi(phi, alpha, theta)
    return math.atan(math.sin(phi) * math.sin(psi) / (1 - math.sin(phi) * math.cos(psi)))


def coulomb_active_coefficient(beta: float, phi: float, delta: float, alpha: float) -> float:
    """Ka de Coulomb (Das 2016, ec. 12.26) sobre un plano a β de la horizontal, con el empuje inclinado δ' respecto a su
    normal y el relleno granular inclinado α."""
    root = math.sqrt(math.sin(phi + delta) * math.sin(phi - alpha) / (math.sin(beta - delta) * math.sin(alpha + beta)))
    return math.sin(beta + phi) ** 2 / (math.sin(beta) ** 2 * math.sin(beta - delta) * (1 + root) ** 2)


def seismic_inclination(kh: float, kv: float) -> float:
    """θ' (Das 2016, ec. 12.44): la inclinación de la gravedad efectiva, con kh y kv con su signo."""
    return math.atan(kh / (1 - kv))


def seed_whitman_factor(beta: float, theta: float) -> float:
    """El factor de Seed y Whitman (Das 2016, ec. 12.45), sen²(β − θ')/(cos θ'·sen²β): pasa el coeficiente del marco
    rotado θ' al real."""
    return math.sin(beta - theta) ** 2 / (math.cos(theta) * math.sin(beta) ** 2)


def mononobe_okabe_coefficient(beta: float, phi: float, delta: float, alpha: float, theta: float) -> float:
    """Kae de Mononobe–Okabe (Das 2016, ec. 12.43): el Ka de Coulomb en el marco rotado θ' (β − θ', α + θ') por el factor
    de Seed y Whitman (ec. 12.45)."""
    return coulomb_active_coefficient(beta - theta, phi, delta, alpha + theta) * seed_whitman_factor(beta, theta)


def jaky_at_rest_coefficient(phi: float) -> float:
    """Ko de Jaky, suelo normalmente consolidado (Das 2014, ec. 13.5)."""
    return 1 - math.sin(phi)


def mayne_kulhawy_at_rest_coefficient(phi: float, ocr: float) -> float:
    """Ko de Mayne y Kulhawy con la relación de sobreconsolidación OCR (Das 2014, ec. 13.7)."""
    return (1 - math.sin(phi)) * math.pow(ocr, math.sin(phi))


def rankine_wedge_angle(phi: float, alpha: float) -> float:
    """η (Das 2016, ec. 13.1): 45° + α/2 − φ'/2 − ½·asen(sen α / sen φ')."""
    return math.pi / 4 + alpha / 2 - phi / 2 - 0.5 * math.asin(math.sin(alpha) / math.sin(phi))


def thrust(coefficient: float, unit_weight: float, height: float, surcharge: tuple[float, float, float] = (0.0, 0.0, 0.0),
           ) -> tuple[float, float]:
    """El empuje por unidad de ancho (N/mm) sobre un plano de altura vertical H (Das 2016, ec. 12.27 y 12.28), en sus dos
    términos, que llevan factores distintos: (½·K·γ·H², el de la sobrecarga K·q·cos α·[sen β/sen(β + α)]·H); surcharge =
    (q por área horizontal, β del plano respecto a la horizontal, α del talud). El primero actúa a H/3 y el segundo a
    H/2, los dos en la misma dirección."""
    q, beta, alpha = surcharge
    soil = 0.5 * coefficient * unit_weight * height**2
    return soil, (coefficient * q * math.cos(alpha) * math.sin(beta) / math.sin(beta + alpha) * height if q else 0.0)
