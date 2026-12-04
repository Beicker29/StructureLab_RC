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
3. El muro completo, por configuración (talón, teoría, talud, sobrecarga, llave, pasiva y pantalla variable), con la
   cara del relleno vertical:
   - Estabilidad de los casos de servicio con sismo y de construcción sin relleno: las fuerzas una por una (pesos,
     empuje y sobrecarga, sus incrementos ΔPae y ΔPq, e inercias kh·W y −kv·W en los centroides de lo que entra como
     peso: concreto, suelo y sobrecarga del lado del muro), N, H, Mr y Mo alrededor del borde hacia el que van las
     inercias (clasificando cada fuerza por su sentido), FS, e y la presión de Bellos y Bakas, con los mínimos sísmicos.
     El suelo del lado del muro: con AB, todo el relleno hasta AB (con el talud); con AC, la cuña entre la cara, la cara
     superior del talón y AC menos la cuña de concreto del talón del lado del relleno; con la cara, ninguno. La
     sobrecarga q por área horizontal empuja K·q·cos α·sen β/sen(β + α)·H a la mitad del plano (Das, ec. 12.27–12.28) y
     pesa de C a B solo con AB. El deslizamiento hacia afuera cuenta la pasiva ½·Kp·γ·(hb + hk)²; con llave, μ' sobre la
     presión entre el borde de la puntera y la llave, μ sobre el resto, y el empuje estático prolongado hasta el fondo
     de la llave; hacia el relleno solo μ·N.
   - Pantalla: la presión lineal Pa·factor + ΔPae·E (ΔPae lineal con la resultante a 0.6H: la de arriba es 4 veces la de
     abajo) recortada en cero, más la inercia de la pantalla por encima de la sección (con su espesor variable).
   - Talón y puntera en las caras de la pantalla, con AB (Pv puntual en A) y con AC (Pv triangular y ΔPv lineal a lo
     largo de AC proyectados en planta; el suelo como la altura de la cuña menos la de la cuña de concreto).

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
SHAPE = 3.0  # ΔPae = p0·(1 + 3·y/H): la resultante a 0.6·H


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


# --- Geometría y empuje por configuración ------------------------------------------------------------------------
# Una configuración (cfg) cambia el muro base: heel (mm), method (rankine o coulomb), slope (°), surcharge (kPa), key
# (posición, ancho y profundidad en mm, y μ'), kp y gamma_front (pasiva) y stem_top y front_batter (pantalla variable
# con la cara del relleno vertical).


def _polygon(points: list[tuple[float, float]]) -> tuple[float, float, float]:
    """(área, x, z) de un polígono simple por la fórmula de Gauss."""
    area = cx = cz = 0.0
    for (x1, z1), (x2, z2) in zip(points, points[1:] + points[:1], strict=True):
        cross = x1 * z2 - x2 * z1
        area += cross
        cx += (x1 + x2) * cross
        cz += (z1 + z2) * cross
    area /= 2
    return abs(area), cx / (6 * area), cz / (6 * area)


def _geometry(cfg: dict) -> dict:
    """El corte en m: las caras de la pantalla, A, C, B, H' y θ_v."""
    tb, hb, hf, hs = (WALL[key] / 1e3 for key in ("stem_thickness", "base_thickness", "backfill_height", "stem_height"))
    toe, heel = cfg.get("toe", WALL["toe"]) / 1e3, cfg.get("heel", WALL["heel"]) / 1e3
    tt, batter = cfg.get("stem_top", WALL["stem_thickness"]) / 1e3, cfg.get("front_batter", 0.0) / 1e3
    back = toe + tb
    assert abs(toe + batter + tt - back) < 1e-12, "la cara del relleno debe ser vertical"
    width = back + heel
    tan_a = math.tan(math.radians(cfg.get("slope", 0.0)))
    z_c = hb + hf
    return {"toe": toe, "back": back, "width": width, "hb": hb, "hf": hf, "hs": hs, "tb": tb, "tt": tt, "batter": batter,
            "z_c": z_c, "H": z_c + heel * tan_a, "tan_a": tan_a, "alpha": cfg.get("slope", 0.0),
            "theta_v": atan(heel / z_c), "heel": heel}


def _thrust(cfg: dict, direction: tuple[str, str], kv_value: float = KV, kh_value: float = KH) -> dict:
    """El empuje estático y el sísmico (con los de la sobrecarga) sobre el plano que da η_s, sin factores. Con
    kh = kv = 0, el empuje estático sobre su propio plano."""
    g = _geometry(cfg)
    method, alpha = cfg.get("method", "rankine"), g["alpha"]
    kh, kv = SIGNS[direction[0]] * kh_value, SIGNS[direction[1]] * kv_value
    theta = inclination(kh, kv)
    eta_s = seismic_eta(PHI, alpha, theta)
    theta_v = g["theta_v"]
    kind = "sin talon" if g["heel"] == 0 else ("corto" if theta_v < eta_s else "largo")
    a, c = (g["width"], 0.0), (g["back"], g["z_c"])
    if method == "coulomb" and kind == "sin talon":
        plane, beta, delta, line, height = "cara", 90.0, WALL_FRICTION, (a, c), g["z_c"]
        static_k, seismic_k = coulomb(beta, PHI, delta, alpha), mononobe_okabe(beta, PHI, delta, alpha, theta)
        seismic_delta = delta
    elif kind == "corto":
        plane, beta, line, height = "AC", 90.0 - theta_v, (a, c), g["z_c"]
        if method == "coulomb":
            delta = seismic_delta = PHI
            static_k, seismic_k = coulomb(beta, PHI, PHI, alpha), mononobe_okabe(beta, PHI, PHI, alpha, theta)
        else:
            delta = chu_delta(PHI, alpha, theta_v)
            static_k = chu(PHI, alpha, theta_v)
            seismic_k = chu(PHI, alpha + theta, theta_v + theta) * seed_whitman(beta, theta)
            seismic_delta = chu_delta(PHI, alpha + theta, theta_v + theta)
    else:
        plane, beta, line, height = "AB", 90.0, (a, (a[0], g["H"])), g["H"]
        delta = alpha  # Rankine con talud (Chu con θ = 0): paralelo al talud
        static_k = chu(PHI, alpha, 0.0)
        seismic_k = chu(PHI, alpha + theta, theta) * seed_whitman(beta, theta)
        seismic_delta = chu_delta(PHI, alpha + theta, theta)
    q = cfg.get("surcharge", 0.0)
    geometric = cos(alpha) * sin(beta) / sin(beta + alpha) * height  # ec. 12.27–12.28, q por área horizontal
    pa, pq = 0.5 * static_k * GAMMA_S * height**2, static_k * q * geometric
    pae, pqe = 0.5 * seismic_k * GAMMA_S * height**2 * (1 - kv), seismic_k * q * geometric * (1 - kv)
    angle, seismic_angle = 90 - beta + delta, 90 - beta + seismic_delta

    def vector(force: float, along: float) -> tuple[float, float]:
        return force * cos(along), force * sin(along)

    def at(fraction: float) -> tuple[float, float]:
        (x0, z0), (x1, z1) = line
        return x0 + (x1 - x0) * fraction, z0 + (z1 - z0) * fraction

    static, total = vector(pa, angle), vector(pae, seismic_angle)
    static_q, total_q = vector(pq, angle), vector(pqe, seismic_angle)
    return {"heel_class": kind, "plane": plane, "theta": theta, "eta_s": eta_s, "kae": seismic_k, "pae": pae,
            "pa": static, "pa_point": at(1 / 3), "delta": (total[0] - static[0], total[1] - static[1]), "delta_point": at(0.6),
            "pq": static_q, "dq": (total_q[0] - static_q[0], total_q[1] - static_q[1]), "q_point": at(0.5),
            "beta": beta, "line": line, "height": height, "chu": method != "coulomb"}


def _matrix() -> list[dict]:
    """Los 24 casos: teoría × talón × escenario × sentido de kv."""
    heels = {"sin talon": 0.0, "corto": 1500.0, "largo": 3500.0}
    rows = []
    for method in ("rankine", "coulomb"):
        for label, heel in heels.items():
            for horizontal in ("out", "in"):
                for vertical in ("up", "down"):
                    own = _thrust({"method": method, "heel": heel}, (horizontal, vertical))
                    rows.append({"id": f"{method}-{label.replace(' ', '-')}-{horizontal}-{vertical}", "method": method,
                                 "heel": heel, "seismic": {"horizontal": horizontal, "vertical": vertical},
                                 "expected": {"heel_class": own["heel_class"], "plane": own["plane"], "theta": own["theta"],
                                              "eta_s": own["eta_s"], "kae": own["kae"], "pae_kN": own["pae"],
                                              "dpae_h_kN": own["delta"][0], "dpae_v_kN": own["delta"][1],
                                              "dpae_x_m": own["delta_point"][0], "dpae_z_m": own["delta_point"][1]}})
    return rows


def _soil_regions(g: dict, plane: str) -> list[tuple[list[tuple[float, float]], float]]:
    """Los polígonos de suelo del lado del muro con su signo: con AB, el relleno hasta AB; con AC, la cuña menos la cuña
    de concreto del talón; con la cara, ninguno."""
    back, width, hb, z_c = g["back"], g["width"], g["hb"], g["z_c"]
    if plane == "AB" and width > back:
        return [([(back, hb), (width, hb), (width, g["H"]), (back, z_c)], 1.0)]
    if plane == "AC":
        edge = width + (back - width) * hb / z_c  # donde AC corta la cara superior del talón
        return [([(back, hb), (edge, hb), (back, z_c)], 1.0), ([(edge, hb), (width, hb), (width, 0.0)], -1.0)]
    return []


def _forces(cfg: dict, case: dict) -> tuple[list[tuple[str, float, float, float, float]], dict]:
    """Las fuerzas del caso con sus factores: (nombre, H hacia afuera, V hacia abajo, x, z), en kN/m y m."""
    g = _geometry(cfg)
    backfill = case.get("backfill", True)
    kh_value, kv_value = (KH, KV) if backfill else (KH_BUILD, KV_BUILD)
    kh, kv = SIGNS[case["seismic"]["horizontal"]] * kh_value, SIGNS[case["seismic"]["vertical"]] * kv_value
    dead, fill, earth, e = case["dead_factor"], case["fill_factor"], case["earth_factor"], case["seismic_factor"]
    pushing = case.get("surcharge_factor", 0.0) if backfill else 0.0
    carried = case.get("surcharge_weight_factor", 0.0) if backfill else 0.0
    toe, back, hb, hs = g["toe"], g["back"], g["hb"], g["hs"]
    stem = _polygon([(toe, hb), (back, hb), (toe + g["batter"] + g["tt"], hb + hs), (toe + g["batter"], hb + hs)])
    bodies = [("pantalla", GAMMA_C * stem[0], stem[1], stem[2], dead),
              ("base", GAMMA_C * g["width"] * hb, g["width"] / 2, hb / 2, dead)]
    if "key" in cfg:
        position, key_width, depth = (value / 1e3 for value in cfg["key"][:3])
        bodies.append(("llave", GAMMA_C * key_width * depth, position + key_width / 2, -depth / 2, dead))
    thrust: dict = {}
    if backfill:
        thrust = _thrust(cfg, (case["seismic"]["horizontal"], case["seismic"]["vertical"]), kv_value)
        regions = [(_polygon(points), sign) for points, sign in _soil_regions(g, thrust["plane"])]
        if regions:
            area = sum(sign * shape[0] for shape, sign in regions)
            x = sum(sign * shape[0] * shape[1] for shape, sign in regions) / area
            z = sum(sign * shape[0] * shape[2] for shape, sign in regions) / area
            bodies.append(("suelo", GAMMA_S * area, x, z, fill))
        assert not (thrust["plane"] == "AC" and thrust["chu"]) or fill == earth  # sin la corrección del triángulo ABC
        q = cfg.get("surcharge", 0.0)
        if q and carried and thrust["plane"] == "AB":
            x = (back + g["width"]) / 2
            bodies.append(("sobrecarga", q * (g["width"] - back), x, g["z_c"] + (x - back) * g["tan_a"], carried))
    forces = [(f"W {name}", 0.0, w * factor, x, z) for name, w, x, z, factor in bodies]
    forces += [(f"kh W {name}", kh * w * e, -kv * w * e, x, z) for name, w, x, z, _ in bodies]
    if backfill:
        forces.append(("Pa", thrust["pa"][0] * earth, thrust["pa"][1] * earth, *thrust["pa_point"]))
        forces.append(("dPae", thrust["delta"][0] * e, thrust["delta"][1] * e, *thrust["delta_point"]))
        if pushing:
            forces.append(("Pq", thrust["pq"][0] * pushing, thrust["pq"][1] * pushing, *thrust["q_point"]))
            forces.append(("dPq", thrust["dq"][0] * e, thrust["dq"][1] * e, *thrust["q_point"]))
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


def _stability(cfg: dict, case: dict) -> dict:
    """N, H, Mr y Mo alrededor del borde hacia el que van las inercias, FS, e y presiones, con los FS sísmicos."""
    forces, thrust = _forces(cfg, case)
    g = _geometry(cfg)
    width = g["width"]
    n = sum(v for _, _, v, _, _ in forces)
    horizontal = sum(h for _, h, _, _, _ in forces)
    net_toe = sum(v * x - h * z for _, h, v, x, z in forces)
    heel_pivot = case["seismic"]["horizontal"] == "in"
    # D-183: Pae = Pa + ΔPae (y Pq + ΔPq) es una sola fuerza al volcamiento; las inercias kh·W, cada una por su sentido.
    pae = [f for f in forces if f[0] in ("Pa", "dPae")]
    pqe = [f for f in forces if f[0] in ("Pq", "dPq")]
    others = [[f] for f in forces if f[0] not in ("Pa", "dPae", "Pq", "dPq")]
    groups = [g for g in (pae, pqe, *others) if g]
    if heel_pivot:
        arms = [sum(-h * z for _, h, _, _, z in g) for g in groups]  # positivo: vuelca alrededor del talón
        resisting = sum(v * (width - x) for _, _, v, x, _ in forces)
    else:
        arms = [sum(h * z for _, h, _, _, z in g) for g in groups]
        resisting = sum(v * x for _, _, v, x, _ in forces)
    resisting += sum(-m for m in arms if m < 0)
    overturning = sum(m for m in arms if m > 0)
    x_r = net_toe / n if n > 0 else float("nan")
    e = x_r - width / 2
    # Sin equilibrio (N ≤ 0 o la resultante fuera de la base) las cuatro revisiones fallan: no hay presión que calcular.
    assert n > 0 and abs(e) < width / 2, f"sin equilibrio: N = {n}, e = {e}, B/2 = {width / 2}"
    q_toe, q_heel, contact, slope = _pressure(n, e, width)
    mu = SOIL["friction_coefficient"]
    if horizontal < 0:  # hacia el relleno: sin la pasiva del frente ni la llave
        resistance, driving = mu * n, -horizontal
    else:
        depth = g["hb"] + (cfg["key"][2] / 1e3 if "key" in cfg else 0.0)
        passive = 0.5 * cfg["kp"] * cfg["gamma_front"] * depth**2 if "kp" in cfg else 0.0
        resistance, driving = mu * n + passive, horizontal
        if "key" in cfg:
            # μ' delante de la llave y μ detrás; el empuje estático (relleno y sobrecarga) hasta el fondo de la llave.
            plane_static = _thrust(cfg, ("out", "up"), 0.0, 0.0)
            ahead = _clipped(q_toe, slope, 0.0, cfg["key"][0] / 1e3)[0]
            resistance = cfg["key"][3] * ahead + mu * (n - ahead) + passive
            deeper = (plane_static["height"] + cfg["key"][2] / 1e3) / plane_static["height"]
            pushing = case.get("surcharge_factor", 0.0)
            driving = (horizontal + plane_static["pa"][0] * case["earth_factor"] * (deeper**2 - 1)
                       + plane_static["pq"][0] * pushing * (deeper - 1))
    fs_sliding, fs_overturning = resistance / driving, resisting / overturning
    capacity = SOIL["allowable_pressure_kPa"] * SOIL["seismic_bearing_factor"]
    return {"N_kN": n, "H_kN": horizontal, "Mr_kNm": resisting, "Mo_kNm": overturning, "e_m": e, "x_m": x_r,
            "q_max_kPa": max(q_toe, q_heel), "q_toe_kPa": q_toe, "q_heel_kPa": q_heel, "contact": contact,
            "FS_sliding": fs_sliding, "FS_overturning": fs_overturning,
            "bearing": "PASS" if max(q_toe, q_heel) <= capacity else "FAIL",
            "contact_status": "PASS" if contact >= SOIL["min_contact_fraction_seismic"] else "FAIL",
            "sliding": "PASS" if fs_sliding >= SOIL["sliding_safety_factor_seismic"] else "FAIL",
            "overturning": "PASS" if fs_overturning >= SOIL["overturning_safety_factor_seismic"] else "FAIL",
            "pivot": "talon" if heel_pivot else "puntera", "plane": thrust.get("plane", "")}


def _stem(cfg: dict, case: dict, z: float) -> tuple[float, float]:
    """(V, M) de la pantalla a z (m sobre la base), positivos con tracción en la cara del relleno, kN y kN·m por metro."""
    g = _geometry(cfg)
    hf, hs = g["hf"], g["hs"]
    kh, kv = SIGNS[case["seismic"]["horizontal"]] * KH, SIGNS[case["seismic"]["vertical"]] * KV
    theta = inclination(kh, kv)
    if cfg.get("method") == "coulomb":  # plano vertical con el δ' declarado: Coulomb y M–O
        delta = WALL_FRICTION
        pa = 0.5 * coulomb(90.0, PHI, delta, 0.0) * GAMMA_S * hf**2 * cos(delta)
        pae_h = 0.5 * mononobe_okabe(90.0, PHI, delta, 0.0, theta) * GAMMA_S * hf**2 * (1 - kv) * cos(delta)
    else:  # Rankine con α = 0: horizontal; el sísmico, Chu rotado
        pa = 0.5 * math.tan(math.radians(45 - PHI / 2)) ** 2 * GAMMA_S * hf**2
        kae = chu(PHI, theta, theta) * seed_whitman(90.0, theta)
        pae_h = 0.5 * kae * GAMMA_S * hf**2 * (1 - kv) * cos(chu_delta(PHI, theta, theta))
    p0 = (pae_h - pa) / ((1 + SHAPE / 2) * hf)  # ΔPae lineal: p0 abajo, 4·p0 arriba, resultante a 0.6·hf
    earth, e = case["earth_factor"], case["seismic_factor"]
    # p(y) = earth·2·Pa/hf²·(hf − y) + e·p0·(1 + 3y/hf), con y desde la cara superior de la base; recortada en cero.
    f0 = earth * 2 * pa / hf + e * p0
    slope = -earth * 2 * pa / hf**2 + e * p0 * SHAPE / hf
    force, first = _clipped(f0, slope, z, hf)
    shear, moment = force, first - force * z
    # Inercia de la pantalla por encima de z, con el espesor t(y) = tb + (tt − tb)·y/hs.
    a, b, span = g["tb"], (g["tt"] - g["tb"]) / hs, hs - z
    mass = a * span + b * (hs**2 - z**2) / 2
    lever = (a + b * z) * span**2 / 2 + b * span**3 / 3
    unit = kh * e * GAMMA_C
    return shear + unit * mass, moment + unit * lever


def _beyond(load: tuple[float, float, float, float], section: float) -> tuple[float, float]:
    """Fuerza y momento respecto a section de la parte de una carga lineal (x0, x1, w0, w1) más allá de section."""
    x0, x1, w0, w1 = load
    if x1 <= section:
        return 0.0, 0.0
    if x0 < section:
        w0, x0 = w0 + (w1 - w0) * (section - x0) / (x1 - x0), section
    span = x1 - x0
    force = (w0 + w1) / 2 * span
    centroid = x0 + (span * (w0 + 2 * w1) / (3 * (w0 + w1)) if w0 + w1 else span / 2)
    return force, force * (centroid - section)


def _heel_toe(cfg: dict, case: dict) -> dict:
    """(V, M) del talón en la cara del relleno (tracción arriba) y de la puntera en la cara exterior (tracción abajo). En la
    construcción sin relleno (D-177) solo pesa el concreto, con el kv de construcción; el talón puede quedar con el
    momento invertido (M < 0, tracción abajo)."""
    forces, thrust = _forces(cfg, case)
    g = _geometry(cfg)
    width, back, toe, hb, z_c = g["width"], g["back"], g["toe"], g["hb"], g["z_c"]
    n = sum(v for _, _, v, _, _ in forces)
    e = sum(v * x - h * z for _, h, v, x, z in forces) / n - width / 2
    q_toe, _, _, slope = _pressure(n, e, width)
    backfill = case.get("backfill", True)
    kv = SIGNS[case["seismic"]["vertical"]] * (KV if backfill else KV_BUILD)
    factor_e, earth = case["seismic_factor"], case["earth_factor"]
    dead, fill = case["dead_factor"] - kv * factor_e, case["fill_factor"] - kv * factor_e
    concrete = GAMMA_C * hb * dead  # por m², uniforme en la base
    loads = [(back, width, concrete, concrete)]
    span = width - back
    if not backfill:
        point = (0.0, width)
    elif thrust["plane"] == "AB":
        h0, h1 = g["hf"], g["hf"] + span * g["tan_a"]  # la altura del relleno sobre la cara superior del talón
        loads.append((back, width, GAMMA_S * h0 * fill, GAMMA_S * h1 * fill))
        point = (thrust["pa"][1] * earth + thrust["delta"][1] * factor_e, width)  # Pv y ΔPv en A
    else:
        edge = width + (back - width) * hb / z_c
        loads.append((back, edge, GAMMA_S * g["hf"] * fill, 0.0))  # la cuña de suelo sobre el talón
        loads.append((edge, width, 0.0, -GAMMA_S * hb * fill))  # menos la cuña de concreto del lado del relleno
        loads.append((back, width, 0.0, 2 * thrust["pa"][1] * earth / span))  # Pv triangular a lo largo de AC
        at_a = thrust["delta"][1] * factor_e / (span * (1 + SHAPE / 2))
        loads.append((back, width, at_a * (1 + SHAPE), at_a))  # ΔPv: en C, (1 + c) veces la de A
        point = (0.0, width)
    parts = [_beyond(load, back) for load in loads]
    force = sum(part[0] for part in parts) + point[0]
    moment = sum(part[1] for part in parts) + point[0] * (point[1] - back)
    reaction, first = _clipped(q_toe, slope, back, width)
    heel_v, heel_m = force - reaction, moment - (first - reaction * back)
    reaction, first = _clipped(q_toe, slope, 0.0, toe)
    toe_v = reaction - concrete * toe
    toe_m = reaction * toe - first - concrete * toe**2 / 2
    return {"heel_V_kN": heel_v, "heel_M_kNm": heel_m, "toe_V_kN": toe_v, "toe_M_kNm": toe_m, "plane": thrust.get("plane")}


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
# Construcción mayorada sin relleno (D-181): el talón queda con el momento invertido (tracción abajo).
CONSTRUCTION = [
    {"case": "1.2D+1.0E construccion, afuera, kv abajo", "kind": "factored", "dead_factor": 1.2, "fill_factor": 1.2,
     "earth_factor": 1.2, "seismic": {"horizontal": "out", "vertical": "down"}, "seismic_factor": 1.0, "backfill": False},
    {"case": "0.9D+1.0E construccion, adentro, kv arriba", "kind": "factored", "dead_factor": 0.9, "fill_factor": 0.9,
     "earth_factor": 0.9, "seismic": {"horizontal": "in", "vertical": "up"}, "seismic_factor": 1.0, "backfill": False},
]
# La pantalla con Coulomb en el escenario 2: M–O reduce el empuje y la parte alta se invierte (cara exterior).
COULOMB_STEM = {**FACTORED[1], "case": "0.9D+0.9H+1.0E escenario 2, Coulomb", "method": "coulomb"}
STEM_HEIGHTS = (0.0, 2.5, 4.0, 4.5)

# Casos del muro completo que faltaban (ROADMAP, problema 3): cada uno es (id, configuración, caso de servicio).
SURCHARGE_CASE = {**SERVICE[0], "case": "D+H+L+E escenario 1, sobrecarga", "surcharge_factor": 1.0,
                  "surcharge_weight_factor": 1.0}
EXTRA_STABILITY: list[tuple[str, dict, dict]] = [
    ("sobrecarga", {"surcharge": 10.0}, SURCHARGE_CASE),
    ("talud", {"slope": 10.0}, {**SERVICE[0], "case": "D+H+E escenario 1, talud de 10 grados"}),
    # Talón corto con sismo (θ_v = 8.1° < η_s = 10.9°) y una puntera de 3 m para que la resultante quede en la base.
    ("coulomb-talon-corto", {"method": "coulomb", "heel": 800.0, "toe": 3000.0},
     {**SERVICE[0], "case": "D+H+E escenario 1, Coulomb, AC"}),
    ("llave", {"key": (1000.0, 400.0, 400.0, 0.7), "kp": 3.0, "gamma_front": 18.0},
     {**SERVICE[0], "case": "D+H+E escenario 1, llave de cortante"}),
    ("hacia-el-relleno-con-pasiva", {"kp": 3.0, "gamma_front": 18.0},
     {**SERVICE[3], "case": "D+E construccion, adentro y arriba, con pasiva"}),
    ("afuera-con-pasiva", {"kp": 3.0, "gamma_front": 18.0},
     {**SERVICE[2], "case": "D+E construccion, afuera y abajo, con pasiva"}),
]
TAPERED = {"stem_top": 250.0, "front_batter": 150.0}  # pantalla de 400 a 250 mm, con la cara exterior inclinada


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
        "stability": [{"case": case, "expected": _stability({}, case)} for case in SERVICE],
        "stem": [{"case": case, "expected": [{"z_m": z, "V_kN": v, "M_kNm": m} for z in STEM_HEIGHTS
                                             for v, m in [_stem(case, case, z)]]}
                 for case in (*FACTORED, COULOMB_STEM)],
        "base": {"case": FACTORED[0], "expected": _heel_toe({}, FACTORED[0])},
        "stability_extra": [{"id": name, "config": cfg, "case": case, "expected": _stability(cfg, case)}
                            for name, cfg, case in EXTRA_STABILITY],
        "base_ac": {"case": FACTORED[1], "expected": _heel_toe({}, FACTORED[1])},
        "base_construction": [{"case": case, "expected": _heel_toe({}, case)} for case in CONSTRUCTION],
        "stem_tapered": {"config": TAPERED, "case": FACTORED[0],
                         "expected": [{"z_m": z, "V_kN": v, "M_kNm": m} for z in STEM_HEIGHTS
                                      for v, m in [_stem(TAPERED, FACTORED[0], z)]]},
    }
    OUT.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"escrito {OUT}")


if __name__ == "__main__":
    main()
