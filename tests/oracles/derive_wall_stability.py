"""Deriva el oráculo de estabilidad y presiones del muro de contención en voladizo (D-173) para los dos perfiles.

No importa el paquete. Unidades de trabajo: kN, m y kPa, por metro de muro. Para cada caso de servicio:

1. Empuje (Das 2016, decisión 9 de D-173), con relleno horizontal (α = 0):
   - Rankine: Ka = tan²(45° − φ'/2), sobre el plano vertical por el extremo del talón (AB), horizontal, a H'/3, con
     H' = espesor de la base + relleno. El suelo que cuenta como peso es todo el relleno sobre el talón. Con talón corto
     el paquete usa Chu sobre AC más la cuña, que equivale exactamente a esto: la prueba comprueba la equivalencia.
   - Coulomb con talón corto (θ_v < η, con η = 45° − φ'/2 y θ_v = atan(talón/H')): plano AC, β = 90° − θ_v y δ = φ';
     Ka con la ec. 12.26 escrita aquí; a H'/3 sobre AC. El suelo que cuenta es la cuña entre la pantalla, la cara
     superior del talón y AC, menos la cuña de concreto del talón entre AC y AB.
   - Ko de Jaky: 1 − sen φ', sobre AB, horizontal. El coeficiente declarado, sobre AB, horizontal.
2. Pesos: pantalla y base con γc; suelo con γs; todo por su factor del caso. Momentos alrededor del borde de la puntera.
3. Volcamiento: Mr = Σ W·x + Pv·x_P contra Mo = Ph·y_P. Deslizamiento: R = μ·N + Pp, con Pp = ½·Kp·γf·hb² sobre el
   espesor de la base (si se declara), contra Ph.
4. Fase A2 (D-176), con Rankine o el coeficiente declarado (el modelo físico sobre AB, al que el paquete equivale con
   Chu sobre AC): pantalla trapecial (dos triángulos: espesor en la base y en la corona, retiro de la cara exterior);
   C en la cara del relleno a la altura del relleno; suelo sobre el talón como el rectángulo hasta C, la cuña sobre la
   cara del relleno inclinada y el triángulo del talud α hasta AB; H' = espesor de la base + relleno + talón·tan α; Ka de
   Rankine con talud, P_a paralelo al talud a H'/3; sobrecarga q por área horizontal como altura equivalente q/γ:
   Ka·q·H' paralelo al talud a H'/2 (su factor) y su peso q sobre la superficie de C a B (su factor del peso).
5. Llave de cortante (D-176, manual ejemplo 5): su peso con la base; la pasiva ½·Kp·γ·(hb + hk)² (sin el suelo sobre la
   puntera); la fricción μ' (suelo–suelo) sobre ∫q entre el borde de la puntera y la llave y μ sobre el resto; el empuje
   del relleno por ((H' + hk)/H')² y el de la sobrecarga por (H' + hk)/H'.
6. Presiones: x_r = (Mr − Mo)/N, e = x_r − B/2. Con |e| ≤ B/6, q = N/B·(1 ± 6e/B) y contacto total; con B/6 < |e| < B/2,
   triángulo de largo 3·(B/2 − |e|) y q_max = 2N/(3·(B/2 − |e|)).

Uso: python tests/oracles/derive_wall_stability.py
"""

import json
import math
from pathlib import Path

HERE = Path(__file__).parent
GAMMA_C = 23.56  # kN/m³
STABILITY = {"aci_318_25": ("13.3.1.1", "13.2.6.1"), "nsr_10": ("C.15.2.2", "Titulo H (remision), factores declarados (D-070)")}


def _coulomb(beta: float, phi: float, delta: float, alpha: float) -> float:
    """Ec. 12.26 de Das 2016 (ángulos en grados)."""
    b, p, d, a = (math.radians(value) for value in (beta, phi, delta, alpha))
    root = math.sqrt(math.sin(p + d) * math.sin(p - a) / (math.sin(b - d) * math.sin(a + b)))
    return math.sin(b + p) ** 2 / (math.sin(b) ** 2 * math.sin(b - d) * (1 + root) ** 2)


def thrust(wall: dict, soil: dict) -> tuple[float, float, float, float, float]:
    """Sin factores: P_h, P_v, la x de P_a y el suelo que cuenta como peso con su x (kN/m y m, desde el borde de la
    puntera). También lo usa derive_wall_base.py."""
    t, toe, heel, hb, hf = (wall[key] / 1e3 for key in ("stem_thickness", "toe", "heel", "base_thickness", "backfill_height"))
    width, height = toe + t + heel, hb + hf
    gamma_s, phi = soil["unit_weight_backfill"], soil["friction_angle"]
    stem_face = toe + t
    method = wall["earth_pressure"]["method"]
    theta_v = math.degrees(math.atan(heel / height))
    eta = 45.0 - phi / 2
    if method == "coulomb" and theta_v < eta:
        # Talón corto con Coulomb: AC, β = 90° − θ_v y δ = φ'; P_a forma con la horizontal 90° − β + φ' y actúa a H'/3
        # sobre AC. Peso: la cuña de suelo entre la pantalla, la cara superior del talón y AC, menos la cuña de concreto
        # del talón entre AC y AB bajo la cara superior del talón.
        beta = 90.0 - theta_v
        ka = _coulomb(beta, phi, phi, 0.0)
        pa = 0.5 * ka * gamma_s * height**2
        angle = math.radians(90.0 - beta + phi)
        ph, pv = pa * math.cos(angle), pa * math.sin(angle)
        x_p = width + (stem_face - width) / 3
        edge = width + (stem_face - width) * hb / height  # donde AC corta la cara superior del talón
        wedge, wedge_x = 0.5 * (edge - stem_face) * hf, (2 * stem_face + edge) / 3
        sliver, sliver_x = 0.5 * hb * (width - edge), (2 * width + edge) / 3
        soil_weight = gamma_s * (wedge - sliver)
        soil_x = (wedge * wedge_x - sliver * sliver_x) / (wedge - sliver)
    else:
        if method == "declared":
            k = wall["earth_pressure"]["coefficient"]
        elif method == "jaky":
            k = 1 - math.sin(math.radians(phi))
        else:
            k = math.tan(math.radians(45.0 - phi / 2)) ** 2
        ph, pv, x_p = 0.5 * k * gamma_s * height**2, 0.0, width
        soil_weight, soil_x = gamma_s * heel * hf, stem_face + heel / 2
    return ph, pv, x_p, soil_weight, soil_x


def _geometry(wall: dict) -> dict:
    """Las caras de la pantalla, C y H' (m), D-176."""
    tb = wall["stem_thickness"] / 1e3
    tt = wall.get("stem_thickness_top", wall["stem_thickness"]) / 1e3
    batter = wall.get("stem_front_batter", 0.0) / 1e3
    toe, heel, hb, hs, hf = (wall[key] / 1e3 for key in ("toe", "heel", "base_thickness", "stem_height", "backfill_height"))
    front0, back0, front1 = toe, toe + tb, toe + batter
    back1 = front1 + tt
    width = back0 + heel
    x_c = back0 + (back1 - back0) * hf / hs
    tan_a = math.tan(math.radians(wall.get("backfill_slope", 0.0)))
    return {"tb": tb, "tt": tt, "front0": front0, "back0": back0, "front1": front1, "back1": back1, "width": width, "hb": hb,
            "hs": hs, "hf": hf, "x_c": x_c, "z_c": hb + hf, "tan_a": tan_a, "H": hb + hf + (width - x_c) * tan_a}


def _rankine_ab(wall: dict, soil: dict) -> dict:
    """Rankine (o K declarado) sobre AB con el suelo, el talud y la sobrecarga (D-176), sin factores, en kN/m y m."""
    g = _geometry(wall)
    phi, alpha = math.radians(soil["friction_angle"]), math.atan(g["tan_a"])
    if wall["earth_pressure"]["method"] == "declared":
        k = wall["earth_pressure"]["coefficient"]
    else:
        root = math.sqrt(math.cos(alpha) ** 2 - math.cos(phi) ** 2)
        k = math.cos(alpha) * (math.cos(alpha) - root) / (math.cos(alpha) + root)
    gamma, width, x_c = soil["unit_weight_backfill"], g["width"], g["x_c"]
    p_a = 0.5 * k * gamma * g["H"] ** 2
    rectangle = ((width - g["back0"]) * g["hf"], (width + g["back0"]) / 2)
    wedge = ((g["back0"] - x_c) * g["hf"] / 2, (2 * g["back0"] + x_c) / 3)
    slope = ((width - x_c) ** 2 * g["tan_a"] / 2, (x_c + 2 * width) / 3)
    area = sum(a for a, _ in (rectangle, wedge, slope))
    q = wall.get("surcharge", 0.0)
    return {"ph": p_a * math.cos(alpha), "pv": p_a * math.sin(alpha), "x_p": width, "y_p": g["H"] / 3,
            "soil": gamma * area, "soil_x": sum(a * x for a, x in (rectangle, wedge, slope)) / area,
            "qh": k * q * g["H"] * math.cos(alpha), "qv": k * q * g["H"] * math.sin(alpha), "y_q": g["H"] / 2,
            "q_weight": q * (width - x_c), "q_x": (x_c + width) / 2}


def own_height(wall: dict) -> float:
    """H' del plano AB (m), al que se prolonga el empuje con la llave."""
    return _geometry(wall)["H"]


def _expected(wall: dict, soil: dict, case: dict) -> dict:
    g = _geometry(wall)
    width, hb = g["width"], g["hb"]
    if wall["earth_pressure"]["method"] in ("rankine", "declared"):
        own = _rankine_ab(wall, soil)
    else:
        ph0, pv0, x_p0, soil_weight, soil_x = thrust(wall, soil)
        own = {"ph": ph0, "pv": pv0, "x_p": x_p0, "y_p": (hb + g["hf"]) / 3, "soil": soil_weight, "soil_x": soil_x,
               "qh": 0.0, "qv": 0.0, "y_q": 0.0, "q_weight": 0.0, "q_x": 0.0}
    dead = GAMMA_C * case["dead_factor"]
    stem_parts = ((g["tb"] * g["hs"] / 2, (g["front0"] + g["back0"] + g["back1"]) / 3),
                  (g["tt"] * g["hs"] / 2, (g["front0"] + g["back1"] + g["front1"]) / 3))
    stem = dead * sum(a for a, _ in stem_parts)
    stem_x = sum(a * x for a, x in stem_parts) / sum(a for a, _ in stem_parts)
    base = dead * width * hb
    key = wall.get("shear_key")
    key_weight = 0.0 if key is None else dead * key["width"] / 1e3 * key["depth"] / 1e3
    fill = own["soil"] * case["fill_factor"]
    pushing, carried = case.get("surcharge_factor", 0.0), case.get("surcharge_weight_factor", 0.0)
    ph = own["ph"] * case["earth_factor"] + own["qh"] * pushing
    pv = own["pv"] * case["earth_factor"] + own["qv"] * pushing
    q_weight = own["q_weight"] * carried
    n = stem + base + fill + pv + q_weight + key_weight
    key_x = 0.0 if key is None else (key["position"] + key["width"] / 2) / 1e3
    mr = (stem * stem_x + base * width / 2 + fill * own["soil_x"] + own["pv"] * case["earth_factor"] * own["x_p"]
          + own["qv"] * pushing * own["x_p"] + q_weight * own["q_x"] + key_weight * key_x)
    mo = own["ph"] * case["earth_factor"] * own["y_p"] + own["qh"] * pushing * own["y_q"]
    kp = soil.get("passive_coefficient")
    depth = hb + (0.0 if key is None else key["depth"] / 1e3)
    pp = 0.0 if kp is None else 0.5 * kp * soil["unit_weight_front"] * depth**2
    resistance = soil["friction_coefficient"] * n + pp
    driving = ph
    x_r = (mr - mo) / n
    e = x_r - width / 2
    common = {"N_kN": n, "H_kN": ph, "Mr_kNm": mr, "Mo_kNm": mo}
    if abs(e) >= width / 2:  # la resultante sale de la base: sin equilibrio, las cuatro revisiones fallan
        return {**common, "equilibrium": False, "bearing": "FAIL", "contact_status": "FAIL", "sliding": "FAIL",
                "overturning": "FAIL"}
    if abs(e) <= width / 6:
        q_toe, q_heel = n / width * (1 - 6 * e / width), n / width * (1 + 6 * e / width)
        contact = 1.0
        if key is not None:  # la llave: fricción por tramos y empuje hasta su fondo
            xk = key["position"] / 1e3
            ahead = q_toe * xk + (q_heel - q_toe) * xk**2 / (2 * width)
            resistance = key["soil_friction_coefficient"] * ahead + soil["friction_coefficient"] * (n - ahead) + pp
            deeper = (own_height(wall) + key["depth"] / 1e3) / own_height(wall)
            driving = (own["ph"] * case["earth_factor"] * deeper**2 + own["qh"] * pushing * deeper)
    else:
        length = 3 * (width / 2 - abs(e))
        q_peak = 2 * n / length
        q_toe, q_heel = (q_peak, 0.0) if e < 0 else (0.0, q_peak)
        contact = length / width
    q_max = max(q_toe, q_heel)
    return {**common, "equilibrium": True, "R_kN": resistance, "Pp_kN": pp, "e_m": e,
            "q_max_kPa": q_max, "q_toe_kPa": q_toe, "q_heel_kPa": q_heel, "contact": contact,
            "FS_overturning": mr / mo, "FS_sliding": resistance / driving,
            "bearing": "PASS" if q_max <= soil["allowable_pressure_kPa"] else "FAIL",
            "contact_status": "PASS" if contact >= soil["min_contact_fraction"] else "FAIL",
            "sliding": "PASS" if soil["sliding_safety_factor"] * driving <= resistance else "FAIL",
            "overturning": "PASS" if soil["overturning_safety_factor"] * mo <= mr else "FAIL"}


def _soil(**change: object) -> dict:
    """El suelo del ejemplo 2 del manual ACI MNL-17(21) en SI (sin el peso del concreto, que va en concrete)."""
    return {"unit_weight_backfill": 17.28, "friction_angle": 35.0, "friction_coefficient": 0.5, "allowable_pressure_kPa": 143.64,
            "min_contact_fraction": 1.0, "sliding_safety_factor": 1.5, "overturning_safety_factor": 2.0, **change}


def _wall(**change: object) -> dict:
    """El muro del ejemplo 2 del manual con la base de 24 in (la revisada), en mm."""
    return {"stem_height": 4876.8, "stem_thickness": 381.0, "toe": 762.0, "heel": 1676.4, "base_thickness": 609.6,
            "backfill_height": 4876.8, "earth_pressure": {"state": "active", "method": "rankine"}, **change}


SERVICE = {"case": "D+H", "kind": "service", "dead_factor": 1.0, "fill_factor": 1.0, "earth_factor": 1.0}
COULOMB = {"state": "active", "method": "coulomb", "wall_friction_angle": 20.0}
CASES = [
    ("manual-ejemplo-2", "el ejemplo 2 del manual con la base de 24 in: cumple todo", _wall(), _soil(), SERVICE),
    ("pasiva", "la pasiva frente a la puntera suma al deslizamiento", _wall(), _soil(passive_coefficient=3.69,
                                                                                   unit_weight_front=17.28), SERVICE),
    ("talon-corto-coulomb", "talón corto con Coulomb: plano AC con δ = φ', la cuña y la componente vertical",
     _wall(heel=1200.0, earth_pressure=COULOMB), _soil(cohesion=0.0), SERVICE),
    ("reposo-jaky", "Ko de Jaky: el empuje crece y el deslizamiento no cumple", _wall(earth_pressure={"state": "at_rest",
                                                                                                   "method": "jaky"}),
     _soil(), SERVICE),
    ("contacto-parcial", "puntera corta y talón corto con Ka declarado: la resultante sale del tercio medio",
     _wall(toe=300.0, heel=1300.0, earth_pressure={"state": "active", "method": "declared", "coefficient": 0.25}),
     _soil(min_contact_fraction=0.5, allowable_pressure_kPa=400.0), SERVICE),
    ("sin-equilibrio", "Ka declarado grande: la resultante sale de la base y las cuatro revisiones fallan",
     _wall(toe=300.0, heel=1300.0, earth_pressure={"state": "active", "method": "declared", "coefficient": 0.6}),
     _soil(min_contact_fraction=0.5, allowable_pressure_kPa=400.0), SERVICE),
    ("factores", "factores de servicio distintos de 1 en el peso y el empuje",
     _wall(), _soil(), {"case": "0.9D+H", "kind": "service", "dead_factor": 0.9, "fill_factor": 0.9, "earth_factor": 1.0}),
    ("talud", "relleno inclinado 10° (D-176): H' en el extremo del talón, el triángulo del talud y P_a paralelo al talud",
     _wall(backfill_slope=10.0, heel=2600.0), _soil(min_contact_fraction=0.5, allowable_pressure_kPa=400.0), SERVICE),
    ("sobrecarga", "sobrecarga de 14.4 kPa (D-176): empuje Ka·q·H' a H'/2 y su peso sobre el talón con factores propios",
     _wall(surcharge=14.4), _soil(min_contact_fraction=0.5, allowable_pressure_kPa=400.0),
     {**SERVICE, "surcharge_factor": 1.0, "surcharge_weight_factor": 0.0}),
    ("pantalla-variable", "pantalla de 381 mm en la base y 250 mm en la corona, retiro exterior de 60 mm (las dos caras "
     "inclinadas), talud de 5° y sobrecarga con su peso (D-176)",
     _wall(stem_thickness_top=250.0, stem_front_batter=60.0, backfill_slope=5.0, surcharge=10.0, heel=2600.0),
     _soil(min_contact_fraction=0.5, allowable_pressure_kPa=400.0),
     {**SERVICE, "surcharge_factor": 1.0, "surcharge_weight_factor": 1.0}),
    ("llave", "llave de cortante como el manual, ejemplo 5 (D-176): talón largo (AB), pasiva hasta el fondo de la llave, "
     "fricción suelo–suelo delante de ella y empuje hasta su fondo",
     _wall(heel=2600.0, shear_key={"position": 914.4, "width": 508.0, "depth": 381.0, "soil_friction_coefficient": 0.7,
                                   "bars": {"designation": "#7", "spacing": 304.8, "end": "hook90"}, "cover": 76.2}),
     _soil(passive_coefficient=3.69, unit_weight_front=17.28, min_contact_fraction=0.5, allowable_pressure_kPa=400.0), SERVICE),
    ("sin-puntera", "muro en el lindero sin puntera (D-176, manual ejemplo 6): el talón largo sostiene el muro",
     _wall(toe=0.0, heel=2600.0), _soil(min_contact_fraction=0.5, allowable_pressure_kPa=400.0), SERVICE),
    ("factores-distintos", "talón corto con talud: Chu sobre AC con factores del relleno y del empuje distintos y la "
     "sobrecarga con factores distintos (D-176, opción b). La ruta de AC equivale a la de AB en N, H, la línea de la "
     "resultante y las presiones; Mr y Mo por separado (y el FS al volcamiento) dependen de la ruta y no se comparan",
     _wall(backfill_slope=8.0, surcharge=12.0), _soil(min_contact_fraction=0.5, allowable_pressure_kPa=400.0),
     {"case": "0.9D+H+0.5L", "kind": "service", "dead_factor": 0.9, "fill_factor": 0.9, "earth_factor": 1.0,
      "surcharge_factor": 0.5, "surcharge_weight_factor": 0.25}),
]


def main() -> None:
    cases = [{"id": case_id, "description": text, "wall": wall, "soil": soil, "case": case,
              "expected": _expected(wall, soil, case), "resultant_only": case_id == "factores-distintos"}
             for case_id, text, wall, soil, case in CASES]
    for folder, (bearing, stability) in STABILITY.items():
        data = {"description": "Estabilidad y presiones del muro en voladizo con casos de servicio (D-173). Empuje de Rankine, "
                               "Coulomb (ec. 12.26) o Jaky escritos aquí; presión trapezoidal o triangular cerrada.",
                "unit_weight_concrete_kNm3": GAMMA_C, "bearing_clause": bearing, "stability_clause": stability,
                "tolerance_rel": 1e-9, "cases": cases}
        (HERE / folder / "derived_wall_stability.json").write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n",
                                                                   encoding="utf-8")


if __name__ == "__main__":
    main()
