"""Deriva el oráculo de los diagramas del muro en voladizo (D-175): V y M de la pantalla, la puntera y el talón en
varias secciones, por franja de 1 m (N y N·mm), con el caso mayorado.

No importa el paquete; usa los oráculos vecinos (derive_wall_base.py: la presión y su integral, el muro y el suelo;
derive_wall_stability.py: el empuje sin factores) y escribe aquí lo propio del diagrama:

1. Pantalla, a la altura z sobre la base, con h = H − z el relleno encima: V = factor·P_h·(h/H)² y M = V·h/3 (el empuje
   triangular sobre la cara; P_h de Rankine, o de Coulomb con δ' como derive_wall_stem.py).
2. Puntera, a x del borde: V = ∫q − peso del concreto y M respecto a la sección.
3. Talón, a x entre la cara y el extremo, cuerpo libre de x al extremo, positivos hacia abajo y con tracción arriba:
   - Rankine o K declarado con relleno horizontal (el modelo físico, sin Chu): el suelo uniforme γ·hf sobre el talón y el
     concreto uniforme; P_v = 0. El paquete usa Chu sobre AC con la cuña, el triángulo ABC y P_v repartidos según su
     geometría: con relleno horizontal es exactamente lo mismo en cada x.
   - Coulomb con talón corto: la cuña de suelo de altura hf·(1 − s/e) hasta e (donde AC corta la cara superior del
     talón), menos la de concreto del talón entre AC y AB (altura hb·(s − e)/(talón − e)), y P_v repartido triangular a lo
     largo de AC (creciente hacia A), proyectado en planta (decisión del usuario, D-175).

Uso: python tests/oracles/derive_wall_diagrams.py
"""

import json
import math
from pathlib import Path

from derive_wall_base import FACTORED, SOIL, _integral, _pressure, _wall  # type: ignore[import-not-found]
from derive_wall_stability import GAMMA_C, thrust  # type: ignore[import-not-found]

HERE = Path(__file__).parent
STRIP = 1000.0
KN, KNM = 1e3, 1e6  # kN/m → N por franja de 1 m; kN·m/m → N·mm por franja


def _coulomb(beta: float, phi: float, delta: float) -> float:
    """Ec. 12.26 de Das 2016 con relleno horizontal (ángulos en grados)."""
    b, p, d = (math.radians(value) for value in (beta, phi, delta))
    root = math.sqrt(math.sin(p + d) * math.sin(p) / (math.sin(b - d) * math.sin(b)))
    return math.sin(b + p) ** 2 / (math.sin(b) ** 2 * math.sin(b - d) * (1 + root) ** 2)


def _stem(wall: dict, soil: dict, case: dict, z: float) -> tuple[float, float]:
    """(V, M) de la pantalla a z (mm) sobre la base, en N y N·mm por franja."""
    height = wall["backfill_height"]
    gamma, phi = soil["unit_weight_backfill"] * 1e-6, soil["friction_angle"]
    pressure = wall["earth_pressure"]
    if pressure["method"] == "coulomb":
        delta = pressure["wall_friction_angle"]
        ph = 0.5 * _coulomb(90.0, phi, delta) * gamma * height**2 * math.cos(math.radians(delta))
    elif pressure["method"] == "declared":
        ph = 0.5 * pressure["coefficient"] * gamma * height**2
    else:
        ph = 0.5 * math.tan(math.radians(45.0 - phi / 2)) ** 2 * gamma * height**2
    depth = max(height - z, 0.0)
    shear = case["earth_factor"] * ph * STRIP * (depth / height) ** 2
    return shear, shear * depth / 3


def _toe(wall: dict, soil: dict, case: dict, x: float) -> tuple[float, float]:
    """(V, M) de la puntera a x (mm) del borde."""
    section = x / 1e3
    if section <= 0:
        return 0.0, 0.0
    q = _pressure(wall, soil, case)
    weight = GAMMA_C * wall["base_thickness"] / 1e3 * case["dead_factor"]
    force, static = _integral(q, 0.0, section)
    return (force - weight * section) * KN, (force * section - static - weight * section**2 / 2) * KNM


def _linear(a: float, b: float, wa: float, wb: float, x: float) -> tuple[float, float]:
    """Fuerza y momento respecto a x de la carga lineal de wa en a a wb en b (kN/m por m, m), en la parte más allá de x."""
    low = max(a, x)
    if low >= b:
        return 0.0, 0.0
    w_low = wa + (wb - wa) * (low - a) / (b - a)
    # Trapecio entre low y b: rectángulo de w_low más triángulo de (wb − w_low).
    span = b - low
    rectangle, triangle = w_low * span, (wb - w_low) * span / 2
    return rectangle + triangle, rectangle * (low - x + span / 2) + triangle * (low - x + 2 * span / 3)


def _heel(wall: dict, soil: dict, case: dict, x: float) -> tuple[float, float]:
    """(V, M) del talón a x (mm) del borde de la puntera, cuerpo libre de x al extremo."""
    t, toe, heel, hb, hf = (wall[key] / 1e3 for key in ("stem_thickness", "toe", "heel", "base_thickness", "backfill_height"))
    face, width, section = toe + t, toe + t + heel, x / 1e3
    gamma_s = soil["unit_weight_backfill"]
    concrete = GAMMA_C * hb * case["dead_factor"]
    loads = [(face, width, concrete, concrete)]
    if wall["earth_pressure"]["method"] == "coulomb":
        _, pv, _, _, _ = thrust(wall, soil)
        edge = heel * hf / (hb + hf)  # desde la cara, donde AC corta la cara superior del talón
        fill = gamma_s * case["fill_factor"]
        loads += [(face, face + edge, fill * hf, 0.0), (face + edge, width, 0.0, -fill * hb),
                  (face, width, 0.0, 2 * pv * case["earth_factor"] / heel)]
    else:
        fill = gamma_s * hf * case["fill_factor"]
        loads.append((face, width, fill, fill))
    parts = [_linear(*load, section) for load in loads]
    q = _pressure(wall, soil, case)
    force, static = _integral(q, section, width)
    shear = sum(part[0] for part in parts) - force
    moment = sum(part[1] for part in parts) - (static - force * section)
    return shear * KN, moment * KNM


CASES = [
    ("manual-ejemplo-2", "el ejemplo 2 del manual (Rankine; el paquete usa Chu sobre AC con las cargas según su geometría)",
     _wall(), SOIL),
    ("talon-corto-coulomb", "talón corto con Coulomb: la cuña, la cuña de concreto y Pv repartido a lo largo de AC",
     _wall(heel=1200.0, earth_pressure={"state": "active", "method": "coulomb", "wall_friction_angle": 20.0}),
     {**SOIL, "cohesion": 0.0}),
    ("contacto-parcial", "K declarado sobre AB con contacto parcial: el talón sin presión cerca de su extremo",
     _wall(toe=300.0, heel=1300.0, earth_pressure={"state": "active", "method": "declared", "coefficient": 0.25}), SOIL),
]


def _sections(wall: dict) -> dict[str, list[float]]:
    face = wall["toe"] + wall["stem_thickness"]
    width = face + wall["heel"]
    return {"stem": [0.0, wall["stem_height"] / 3, 2 * wall["stem_height"] / 3, wall["stem_height"]],
            "toe": [0.0, wall["toe"] / 3, wall["toe"] / 2, wall["toe"]],
            "heel": [face, face + wall["heel"] / 4, face + wall["heel"] / 2, face + 3 * wall["heel"] / 4, width]}


def main() -> None:
    cases = []
    for case_id, text, wall, soil in CASES:
        sections = _sections(wall)
        functions = {"stem": _stem, "toe": _toe, "heel": _heel}
        expected = {part: [{"position": at, "V": function(wall, soil, FACTORED, at)[0], "M": function(wall, soil, FACTORED, at)[1]}
                           for at in sections[part]] for part, function in functions.items()}
        cases.append({"id": case_id, "description": text, "wall": wall, "soil": soil, "factored": FACTORED, "expected": expected})
    data = {"description": "Diagramas del muro en voladizo (D-175): V y M de la pantalla, la puntera y el talón por franja de 1 m "
                           "(N y N·mm), con fórmulas cerradas escritas aquí.", "unit_weight_concrete_kNm3": GAMMA_C,
            "tolerance_rel": 1e-9, "cases": cases}
    (HERE / "mechanics" / "wall_diagrams.json").write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
