"""Deriva el oráculo del sismo pseudoestático del muro en voladizo (D-177).

No importa el paquete ni los oráculos vecinos. Unidades de trabajo: kN, m y kPa, por metro de muro; ángulos en grados.

1. Coeficientes (Das 2016, §12.8):
   - θ' = atan[kh/(1 − kv)] (ec. 12.44), con kh > 0 hacia afuera del relleno y kv > 0 hacia arriba.
   - Mononobe–Okabe (ec. 12.43), escrita tal cual: Kae = sen²(φ' + β − θ')/{cos θ'·sen²β·sen(β − θ' − δ')·[1 +
     √(sen(φ' + δ')·sen(φ' − θ' − α)/(sen(β − δ' − θ')·sen(α + β)))]²}. Comprobación: tabla 12.8 y el escenario 2.
   - Chu rotado (Rankine): el Ka de Chu (ec. 12.17) y su inclinación β'_a (ec. 12.15) en el marco rotado θ' (talud
     α + θ', plano θ + θ'), por el factor de Seed y Whitman sen²β'/(cos θ'·sen²β) (ec. 12.45). Comprobación: es igual a
     M–O con δ' = β'_a.
   - η_s = η(α + θ', φ') − θ', con η de la ec. 13.1; el talón es largo si θ_v ≥ η_s.
2. La matriz de los 24 casos del pedido: Rankine y Coulomb × sin talón, talón corto y largo × escenarios 1 y 2 × ±kv.
   Para cada uno: el plano, Kae, Pae = ½·γ·H²·(1 − kv)·Kae, su dirección y ΔPae = Pae − Pa (vectorial, sobre el mismo
   plano) a 0.6 de su altura.
3. Un muro completo (Rankine, relleno horizontal, pantalla constante):
   - Estabilidad de los casos de servicio con sismo (escenario 1 hacia arriba, escenario 2 hacia abajo) y de
     construcción sin relleno (afuera y abajo; adentro y arriba): las fuerzas una por una (pesos, empuje, ΔPae e
     inercias kh·W y −kv·W en los centroides), N, H, Mr y Mo alrededor del borde hacia el que van las inercias (puntera
     o extremo del talón, clasificando cada fuerza por su sentido), FS, e y la presión de Bellos y Bakas, con los
     mínimos sísmicos (FS y fracción de contacto).
   - Pantalla con dos casos mayorados: la presión lineal Pa·factor + ΔPae·E (ΔPae lineal con la resultante a 0.6H: la
     de arriba es 4 veces la de abajo) recortada en cero, más la inercia de la pantalla por encima de la sección.
   - Talón y puntera en la cara de la pantalla con un caso mayorado del escenario 1.

Uso: python tests/oracles/derive_wall_seismic.py
"""

import json
import math
from pathlib import Path

HERE = Path(__file__).parent
OUT = HERE / "mechanics" / "wall_seismic.json"

PHI, GAMMA_S, GAMMA_C = 30.0, 18.0, 24.0
KH, KV, KH_BUILD, KV_BUILD = 0.2, 0.1, 0.1, 0.05
WALL = {"stem_height": 5000.0, "stem_thickness": 400.0, "toe": 1000.0, "heel": 3500.0, "base_thickness": 600.0,
        "backfill_height": 5000.0}
SOIL = {"unit_weight_backfill": GAMMA_S, "friction_angle": PHI, "friction_coefficient": 0.5, "allowable_pressure_kPa": 250.0,
        "min_contact_fraction": 0.5, "sliding_safety_factor": 1.5, "overturning_safety_factor": 2.0,
        "sliding_safety_factor_seismic": 1.1, "overturning_safety_factor_seismic": 1.5, "min_contact_fraction_seismic": 0.75,
        "seismic_bearing_factor": 1.33}
SIGNS = {"out": 1.0, "in": -1.0, "up": 1.0, "down": -1.0}
WALL_FRICTION = 20.0  # δ' declarado con Coulomb (cara del muro y pantalla)


def sin(deg: float) -> float:
    return math.sin(math.radians(deg))


def cos(deg: float) -> float:
    return math.cos(math.radians(deg))


def asin(value: float) -> float:
    return math.degrees(math.asin(value))


def atan(value: float) -> float:
    return math.degrees(math.atan(value))


def inclination(kh: float, kv: float) -> float:
    """θ' (ec. 12.44)."""
    return atan(kh / (1 - kv))


def mononobe_okabe(beta: float, phi: float, delta: float, alpha: float, theta: float) -> float:
    """Kae de la ec. 12.43 de Das 2016, escrita tal cual."""
    root = math.sqrt(sin(phi + delta) * sin(phi - theta - alpha) / (sin(beta - delta - theta) * sin(alpha + beta)))
    return sin(phi + beta - theta) ** 2 / (cos(theta) * sin(beta) ** 2 * sin(beta - theta - delta) * (1 + root) ** 2)


def coulomb(beta: float, phi: float, delta: float, alpha: float) -> float:
    """Ka de Coulomb (ec. 12.26): M–O con θ' = 0."""
    return mononobe_okabe(beta, phi, delta, alpha, 0.0)


def _psi(phi: float, alpha: float, theta: float) -> float:
    return asin(sin(alpha) / sin(phi)) - alpha + 2 * theta


def chu(phi: float, alpha: float, theta: float) -> float:
    """Ka de Chu (ec. 12.17) sobre un plano inclinado θ respecto a la vertical, relleno con talud α."""
    psi = _psi(phi, alpha, theta)
    root = math.sqrt(1 + sin(phi) ** 2 - 2 * sin(phi) * cos(psi))
    return cos(alpha - theta) * root / (cos(theta) ** 2 * (cos(alpha) + math.sqrt(sin(phi) ** 2 - sin(alpha) ** 2)))


def chu_delta(phi: float, alpha: float, theta: float) -> float:
    """β'_a (ec. 12.15)."""
    psi = _psi(phi, alpha, theta)
    return atan(sin(phi) * sin(psi) / (1 - sin(phi) * cos(psi)))


def eta(phi: float, alpha: float) -> float:
    """η (ec. 13.1)."""
    return 45 + alpha / 2 - phi / 2 - 0.5 * asin(sin(alpha) / sin(phi))


def seismic_eta(phi: float, alpha: float, theta: float) -> float:
    """η_s = η(α + θ', φ') − θ' (D-177)."""
    return eta(phi, alpha + theta) - theta


def seed_whitman(beta: float, theta: float) -> float:
    """El factor de la ec. 12.45: sen²β'/(cos θ'·sen²β), β' = β − θ'."""
    return sin(beta - theta) ** 2 / (cos(theta) * sin(beta) ** 2)


def _checks() -> dict:
    """Tabla 12.8 de Das (β = 90°, kv = 0, δ' = 0, α = 0, φ' = 30°), escenario 2 y η_s, y la igualdad Chu = M–O."""
    table = {str(kh): mononobe_okabe(90.0, 30.0, 0.0, 0.0, inclination(kh, 0.0)) for kh in (0.1, 0.2, 0.3)}
    for kh, printed in (("0.1", 0.397), ("0.2", 0.473), ("0.3", 0.569)):
        assert abs(table[kh] - printed) < 6e-4, (kh, table[kh])
    scenario_2 = mononobe_okabe(90.0, 30.0, 0.0, 0.0, inclination(-0.2, 0.0))
    assert abs(scenario_2 - 0.235) < 6e-4
    theta = inclination(0.2, 0.0)
    eta_s = seismic_eta(30.0, 0.0, theta)
    assert abs(eta_s - 12.80) < 6e-3
    # Chu rotado = M–O con δ' = β'_a, en AB (θ = θ') y en un plano inclinado (θ_v + θ'), con talud y con θ' < 0.
    for alpha, plane, rotation in ((0.0, 0.0, 11.31), (10.0, 0.0, 8.0), (0.0, 15.0, -10.3), (5.0, 20.0, 6.0)):
        rotated = chu(30.0, alpha + rotation, plane + rotation) * seed_whitman(90.0 - plane, rotation)
        delta = chu_delta(30.0, alpha + rotation, plane + rotation)
        assert abs(rotated - mononobe_okabe(90.0 - plane, 30.0, delta, alpha, rotation)) < 1e-12, (alpha, plane, rotation)
    return {"table_12_8": table, "scenario_2": scenario_2, "theta": theta, "eta": eta(30.0, theta), "eta_s": eta_s}


def _geometry(heel: float) -> dict:
    """El corte en m: la cara del relleno, A, C, H y θ_v (relleno horizontal, pantalla constante)."""
    toe, t, hb, hf = (WALL[key] / 1e3 for key in ("toe", "stem_thickness", "base_thickness", "backfill_height"))
    back, width = toe + t, toe + t + heel
    height = hb + hf
    return {"toe": toe, "back": back, "width": width, "hb": hb, "hf": hf, "H": height, "theta_v": atan((width - back) / height)}


def _thrust(method: str, heel: float, direction: tuple[str, str], kv_value: float = KV) -> dict:
    """El empuje estático y el sísmico sobre el plano que da η_s (decisión 6 de D-177), sin factores."""
    g = _geometry(heel)
    kh, kv = SIGNS[direction[0]] * KH, SIGNS[direction[1]] * kv_value
    theta = inclination(kh, kv)
    eta_s = seismic_eta(PHI, 0.0, theta)
    theta_v = g["theta_v"]
    kind = "sin talon" if heel == 0 else ("corto" if theta_v < eta_s else "largo")
    a, c = (g["width"], 0.0), (g["back"], g["H"])
    if method == "coulomb" and kind == "sin talon":
        plane, beta, delta, line = "cara", 90.0, WALL_FRICTION, (a, c)
        static_k, seismic_k, seismic_delta = coulomb(beta, PHI, delta, 0.0), mononobe_okabe(beta, PHI, delta, 0.0, theta), delta
    elif kind == "corto":
        plane, beta, line = "AC", 90.0 - theta_v, (a, c)
        if method == "coulomb":
            delta = seismic_delta = PHI
            static_k, seismic_k = coulomb(beta, PHI, PHI, 0.0), mononobe_okabe(beta, PHI, PHI, 0.0, theta)
        else:
            delta = chu_delta(PHI, 0.0, theta_v)
            static_k = chu(PHI, 0.0, theta_v)
            seismic_k = chu(PHI, theta, theta_v + theta) * seed_whitman(beta, theta)
            seismic_delta = chu_delta(PHI, theta, theta_v + theta)
    else:
        plane, beta, delta, line = "AB", 90.0, 0.0, (a, (a[0], g["H"]))
        static_k = math.tan(math.radians(45 - PHI / 2)) ** 2
        seismic_k = chu(PHI, theta, theta) * seed_whitman(beta, theta)
        seismic_delta = chu_delta(PHI, theta, theta)
    height = g["H"]
    pa = 0.5 * static_k * GAMMA_S * height**2
    pae = 0.5 * seismic_k * GAMMA_S * height**2 * (1 - kv)
    angle, seismic_angle = 90 - beta + delta, 90 - beta + seismic_delta
    static = (pa * cos(angle), pa * sin(angle))
    total = (pae * cos(seismic_angle), pae * sin(seismic_angle))

    def at(fraction: float) -> tuple[float, float]:
        (x0, z0), (x1, z1) = line
        return x0 + (x1 - x0) * fraction, z0 + (z1 - z0) * fraction

    return {"heel_class": kind, "plane": plane, "theta": theta, "eta_s": eta_s, "kae": seismic_k, "pae": pae,
            "pa": static, "pa_point": at(1 / 3), "delta": (total[0] - static[0], total[1] - static[1]), "delta_point": at(0.6),
            "beta": beta, "line": line}


def _matrix() -> list[dict]:
    """Los 24 casos: teoría × talón × escenario × sentido de kv."""
    heels = {"sin talon": 0.0, "corto": 1.5, "largo": 3.5}
    rows = []
    for method in ("rankine", "coulomb"):
        for label, heel in heels.items():
            for horizontal in ("out", "in"):
                for vertical in ("up", "down"):
                    own = _thrust(method, heel, (horizontal, vertical))
                    rows.append({"id": f"{method}-{label.replace(' ', '-')}-{horizontal}-{vertical}", "method": method,
                                 "heel": heel * 1e3, "seismic": {"horizontal": horizontal, "vertical": vertical},
                                 "expected": {"heel_class": own["heel_class"], "plane": own["plane"], "theta": own["theta"],
                                              "eta_s": own["eta_s"], "kae": own["kae"], "pae_kN": own["pae"],
                                              "dpae_h_kN": own["delta"][0], "dpae_v_kN": own["delta"][1],
                                              "dpae_x_m": own["delta_point"][0], "dpae_z_m": own["delta_point"][1]}})
    return rows


def _triangle(points: tuple[tuple[float, float], ...]) -> tuple[float, float, float]:
    """(área, x, z) de un triángulo."""
    (x1, z1), (x2, z2), (x3, z3) = points
    area = abs((x2 - x1) * (z3 - z1) - (x3 - x1) * (z2 - z1)) / 2
    return area, (x1 + x2 + x3) / 3, (z1 + z2 + z3) / 3


def _forces(case: dict) -> tuple[list[tuple[str, float, float, float, float]], dict]:
    """Las fuerzas del caso con sus factores: (nombre, H hacia afuera, V hacia abajo, x, z), en kN/m y m."""
    g = _geometry(WALL["heel"] / 1e3)
    hs = WALL["stem_height"] / 1e3
    backfill = case.get("backfill", True)
    kh_value, kv_value = (KH, KV) if backfill else (KH_BUILD, KV_BUILD)
    kh, kv = SIGNS[case["seismic"]["horizontal"]] * kh_value, SIGNS[case["seismic"]["vertical"]] * kv_value
    dead, fill, earth, e = case["dead_factor"], case["fill_factor"], case["earth_factor"], case["seismic_factor"]
    stem = (GAMMA_C * (g["back"] - g["toe"]) * hs, (g["toe"] + g["back"]) / 2, g["hb"] + hs / 2)
    base = (GAMMA_C * g["width"] * g["hb"], g["width"] / 2, g["hb"] / 2)
    weights = [("pantalla", *stem), ("base", *base)]
    thrust: dict = {}
    if backfill:
        thrust = _thrust("rankine", WALL["heel"] / 1e3, (case["seismic"]["horizontal"], case["seismic"]["vertical"]),
                         kv_value)
        if thrust["plane"] == "AB":
            area, x, z = (g["width"] - g["back"]) * g["hf"], (g["width"] + g["back"]) / 2, g["hb"] + g["hf"] / 2
            weights.append(("suelo", GAMMA_S * area, x, z))
        else:
            # AC: la cuña entre la cara, la cara superior del talón y AC, menos la cuña de concreto del talón del lado del
            # relleno; el triángulo ABC queda en P_a (con fill = earth su corrección es nula).
            edge = g["width"] + (g["back"] - g["width"]) * g["hb"] / g["H"]
            wedge = _triangle(((g["back"], g["hb"]), (edge, g["hb"]), (g["back"], g["H"])))
            sliver = _triangle(((edge, g["hb"]), (g["width"], g["hb"]), (g["width"], 0.0)))
            area = wedge[0] - sliver[0]
            x = (wedge[0] * wedge[1] - sliver[0] * sliver[1]) / area
            z = (wedge[0] * wedge[2] - sliver[0] * sliver[2]) / area
            weights.append(("suelo", GAMMA_S * area, x, z))
            assert fill == earth
    factor = {"pantalla": dead, "base": dead, "suelo": fill}
    forces = [(f"W {name}", 0.0, w * factor[name], x, z) for name, w, x, z in weights]
    forces += [(f"kh W {name}", kh * w * e, -kv * w * e, x, z) for name, w, x, z in weights]
    if backfill:
        forces.append(("Pa", thrust["pa"][0] * earth, thrust["pa"][1] * earth, *thrust["pa_point"]))
        forces.append(("dPae", thrust["delta"][0] * e, thrust["delta"][1] * e, *thrust["delta_point"]))
    return forces, thrust


def _clipped(f0: float, slope: float, a: float, b: float) -> tuple[float, float]:
    """(∫q dx, ∫q·x dx) de q = max(0, f0 + slope·x) entre a y b."""
    if slope:
        zero = -f0 / slope
        if slope > 0:
            a = max(a, zero)
        else:
            b = min(b, zero)
    if b <= a or (not slope and f0 <= 0):
        return 0.0, 0.0
    first = f0 * (b - a) + slope * (b**2 - a**2) / 2
    second = f0 * (b**2 - a**2) / 2 + slope * (b**3 - a**3) / 3
    return first, second


def _pressure(n: float, e: float, width: float) -> tuple[float, float, float, float]:
    """(q en la puntera, q en el talón, contacto, pendiente) de Bellos y Bakas en una franja, e desde el centro hacia el
    talón; q(x) = max(0, q_toe + pendiente·x)."""
    if abs(e) <= width / 6:
        q_toe, q_heel = n / width * (1 - 6 * e / width), n / width * (1 + 6 * e / width)
        return q_toe, q_heel, 1.0, (q_heel - q_toe) / width
    length = 3 * (width / 2 - abs(e))
    peak = 2 * n / length
    if e > 0:  # máxima en el talón
        return 0.0, peak, length / width, peak / length
    return peak, 0.0, length / width, -peak / length


def _stability(case: dict) -> dict:
    """N, H, Mr y Mo alrededor del borde hacia el que van las inercias, FS, e y presiones, con los FS sísmicos."""
    forces, thrust = _forces(case)
    g = _geometry(WALL["heel"] / 1e3)
    width = g["width"]
    n = sum(v for _, _, v, _, _ in forces)
    horizontal = sum(h for _, h, _, _, _ in forces)
    net_toe = sum(v * x - h * z for _, h, v, x, z in forces)
    heel_pivot = case["seismic"]["horizontal"] == "in"
    if heel_pivot:
        resisting = sum(v * (width - x) for _, _, v, x, _ in forces) + sum(h * z for _, h, _, _, z in forces if h > 0)
        overturning = sum(-h * z for _, h, _, _, z in forces if h < 0)
    else:
        resisting = sum(v * x for _, _, v, x, _ in forces) + sum(-h * z for _, h, _, _, z in forces if h < 0)
        overturning = sum(h * z for _, h, _, _, z in forces if h > 0)
    x_r = net_toe / n
    e = x_r - width / 2
    q_toe, q_heel, contact, _ = _pressure(n, e, width)
    passive = 0.0
    resistance = SOIL["friction_coefficient"] * n + (passive if horizontal > 0 else 0.0)
    fs_sliding, fs_overturning = resistance / abs(horizontal), resisting / overturning
    capacity = SOIL["allowable_pressure_kPa"] * SOIL["seismic_bearing_factor"]
    return {"N_kN": n, "H_kN": horizontal, "Mr_kNm": resisting, "Mo_kNm": overturning, "e_m": e, "x_m": x_r,
            "q_max_kPa": max(q_toe, q_heel), "q_toe_kPa": q_toe, "q_heel_kPa": q_heel, "contact": contact,
            "FS_sliding": fs_sliding, "FS_overturning": fs_overturning,
            "bearing": "PASS" if max(q_toe, q_heel) <= capacity else "FAIL",
            "contact_status": "PASS" if contact >= SOIL["min_contact_fraction_seismic"] else "FAIL",
            "sliding": "PASS" if fs_sliding >= SOIL["sliding_safety_factor_seismic"] else "FAIL",
            "overturning": "PASS" if fs_overturning >= SOIL["overturning_safety_factor_seismic"] else "FAIL",
            "pivot": "talon" if heel_pivot else "puntera", "plane": thrust.get("plane", "")}


def _stem(case: dict, z: float) -> tuple[float, float]:
    """(V, M) de la pantalla a z (m sobre la base), positivos con tracción en la cara del relleno, kN y kN·m por metro."""
    hf, hs, t = (WALL[key] / 1e3 for key in ("backfill_height", "stem_height", "stem_thickness"))
    kh, kv = SIGNS[case["seismic"]["horizontal"]] * KH, SIGNS[case["seismic"]["vertical"]] * KV
    theta = inclination(kh, kv)
    if case.get("method") == "coulomb":  # plano vertical con el δ' declarado: Coulomb y M–O
        delta = WALL_FRICTION
        pa = 0.5 * coulomb(90.0, PHI, delta, 0.0) * GAMMA_S * hf**2 * cos(delta)
        pae_h = 0.5 * mononobe_okabe(90.0, PHI, delta, 0.0, theta) * GAMMA_S * hf**2 * (1 - kv) * cos(delta)
    else:  # Rankine con α = 0: horizontal; el sísmico, Chu rotado
        pa = 0.5 * math.tan(math.radians(45 - PHI / 2)) ** 2 * GAMMA_S * hf**2
        kae = chu(PHI, theta, theta) * seed_whitman(90.0, theta)
        pae_h = 0.5 * kae * GAMMA_S * hf**2 * (1 - kv) * cos(chu_delta(PHI, theta, theta))
    p0 = (pae_h - pa) / (2.5 * hf)  # ΔPae lineal: p0 abajo, 4·p0 arriba, resultante a 0.6·hf
    earth, e = case["earth_factor"], case["seismic_factor"]
    # p(y) = earth·2·Pa/hf²·(hf − y) + e·p0·(1 + 3y/hf), con y desde la cara superior de la base; recortada en cero.
    f0 = earth * 2 * pa / hf + e * p0
    slope = -earth * 2 * pa / hf**2 + e * p0 * 3 / hf
    force, first = _clipped(f0, slope, z, hf)
    shear, moment = force, first - force * z
    inertia = kh * e * GAMMA_C * t * (hs - z)
    return shear + inertia, moment + inertia * (hs - z) / 2


def _heel_toe(case: dict) -> dict:
    """(V, M) del talón en la cara del relleno (tracción arriba) y de la puntera en la cara exterior (tracción abajo)."""
    forces, thrust = _forces(case)
    assert thrust["plane"] == "AB"
    g = _geometry(WALL["heel"] / 1e3)
    width, back, toe, hb = g["width"], g["back"], g["toe"], g["hb"]
    n = sum(v for _, _, v, _, _ in forces)
    e = sum(v * x - h * z for _, h, v, x, z in forces) / n - width / 2
    q_toe, _, _, slope = _pressure(n, e, width)
    kv = SIGNS[case["seismic"]["vertical"]] * KV
    dead = case["dead_factor"] - kv * case["seismic_factor"]
    fill = case["fill_factor"] - kv * case["seismic_factor"]
    concrete, soil = GAMMA_C * hb * dead, GAMMA_S * g["hf"] * fill  # por m², uniformes sobre el talón
    span = width - back
    loads = (concrete + soil) * span
    point = thrust["pa"][1] * case["earth_factor"] + thrust["delta"][1] * case["seismic_factor"]  # en A
    reaction, first = _clipped(q_toe, slope, back, width)
    heel_v = loads + point - reaction
    heel_m = loads * span / 2 + point * span - (first - reaction * back)
    reaction, first = _clipped(q_toe, slope, 0.0, toe)
    toe_v = reaction - concrete * toe
    toe_m = reaction * toe - first - concrete * toe**2 / 2
    return {"heel_V_kN": heel_v, "heel_M_kNm": heel_m, "toe_V_kN": toe_v, "toe_M_kNm": toe_m}


SERVICE = [
    {"case": "D+H+E escenario 1, kv arriba", "kind": "service", "dead_factor": 1.0, "fill_factor": 1.0, "earth_factor": 1.0,
     "seismic": {"horizontal": "out", "vertical": "up"}, "seismic_factor": 1.0},
    {"case": "D+H+E escenario 2, kv abajo", "kind": "service", "dead_factor": 1.0, "fill_factor": 1.0, "earth_factor": 1.0,
     "seismic": {"horizontal": "in", "vertical": "down"}, "seismic_factor": 1.0},
    {"case": "D+E construccion, afuera y abajo", "kind": "service", "dead_factor": 1.0, "fill_factor": 1.0, "earth_factor": 1.0,
     "seismic": {"horizontal": "out", "vertical": "down"}, "seismic_factor": 1.0, "backfill": False},
    {"case": "D+E construccion, adentro y arriba", "kind": "service", "dead_factor": 1.0, "fill_factor": 1.0,
     "earth_factor": 1.0, "seismic": {"horizontal": "in", "vertical": "up"}, "seismic_factor": 1.0, "backfill": False},
]
FACTORED = [
    {"case": "1.2D+1.6H+1.0E escenario 1", "kind": "factored", "dead_factor": 1.2, "fill_factor": 1.6, "earth_factor": 1.6,
     "seismic": {"horizontal": "out", "vertical": "up"}, "seismic_factor": 1.0},
    {"case": "0.9D+0.9H+1.0E escenario 2", "kind": "factored", "dead_factor": 0.9, "fill_factor": 0.9, "earth_factor": 0.9,
     "seismic": {"horizontal": "in", "vertical": "down"}, "seismic_factor": 1.0},
]
# La pantalla con Coulomb en el escenario 2: M–O reduce el empuje y la parte alta se invierte (cara exterior).
COULOMB_STEM = {**FACTORED[1], "case": "0.9D+0.9H+1.0E escenario 2, Coulomb", "method": "coulomb"}
STEM_HEIGHTS = (0.0, 2.5, 4.0, 4.5)


def main() -> None:
    data = {
        "description": "Sismo pseudoestático del muro en voladizo (D-177): derive_wall_seismic.py, sin el paquete. kN, m y "
                       "kPa por metro de muro; ángulos en grados.",
        "tolerance_rel": 1e-9,
        "checks": _checks(),
        "phi": PHI, "unit_weight_backfill": GAMMA_S, "unit_weight_concrete": GAMMA_C,
        "seismic": {"kh": KH, "kv": KV, "kh_construction": KH_BUILD, "kv_construction": KV_BUILD},
        "wall": WALL, "soil": SOIL, "coulomb_wall_friction": WALL_FRICTION,
        "matrix": _matrix(),
        "stability": [{"case": case, "expected": _stability(case)} for case in SERVICE],
        "stem": [{"case": case, "expected": [{"z_m": z, "V_kN": v, "M_kNm": m} for z in STEM_HEIGHTS for v, m in [_stem(case, z)]]}
                 for case in (*FACTORED, COULOMB_STEM)],
        "base": {"case": FACTORED[0], "expected": _heel_toe(FACTORED[0])},
    }
    OUT.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"escrito {OUT}")


if __name__ == "__main__":
    main()
