"""Oráculo del pilote en tracción del cabezal (D-225), resuelto a mano y sin el paquete. Todas las armaduras son isostáticas, en el plano
y = 0, con una carga P hacia abajo.

- **Pilote que tira.** Los pilotes van en x = −s (A) y x = +s (B) y la carga en x = c > s, así que A tira con T = P·(c − s)/(2s) y B
  empuja con P + T. Las barras de A terminan en un nudo a la cota z. Ahí el equilibrio pide un tirante horizontal H = T·2s/z hasta la
  carga y una biela de B a ese nudo con √(T² + H²); la de la carga a B lleva √(P² + H²). Sin límite, el nudo va arriba (z = zt: el brazo
  mayor); si las barras solo se anclan hasta zh, el nudo baja a zh, H crece zt/zh y la carga baja hasta la capa por una biela vertical P.
- **Biela rasante.** Dos apoyos en ±s y la carga en el centro a z, con z/s = 0.6: la biela directa llega al tirante a atan(0.6) = 31.0°.
  Si no puede ir a menos de 35° (el ángulo del corte es un dato; con z/s < 0.5 el modelo de dos paneles ya es el de menor volumen y el
  corte no se notaría), dos paneles de s/2 con un tirante vertical P/2 en cada cuarto: atan(1.2) = 50.2°.
- **Barras superpuestas.** El nudo 0 fijo, el 1 y el 2 en la misma recta; F1 hacia el 0 en el nudo 1 y F2 hacia afuera en el 2. Con
  las barras 0–2 y 1–2, N12 = F1 y N02 = F2 − F1; la pieza real lleva F2 − F1 en el primer tramo y F2 en el segundo (la suma).
- **Cota de la capa:** donde termina la barra (bajo dos capas de malla superior) menos ℓdh, con las barras #6 y el factor 0.7 de
  recubrimiento: ACI 25.4.3.1 (constante 4.2, D-066) y NSR-10 C.12.5.2 y C.12.5.3(a).
- **Fila de la capa intermedia:** desde el recubrimiento lateral, el ℓdh de la barra permitida, #5.
- **Franjas de la capa, apiladas:** el centroide ponderado por áreas, en la cota de la capa.

Escribe mechanics/stm_pile_tension.json (N, mm, MPa)."""

import json
import math
from pathlib import Path
from typing import Any

SIGMA_T, SIGMA_C = 315.0, 14.0
S, C, ZT, ZH, P = 600.0, 1000.0, 1200.0, 800.0, 1.0e6
FLAT_S, FLAT_Z, FLAT_CUT = 1500.0, 900.0, 35.0
F1, F2 = 40.0e3, 100.0e3
FC, FY = 28.0, 420.0
H, COVER, LX = 1500.0, 75.0, 2000.0
BARS = {"#5": 15.9, "#6": 19.1, "#8": 25.4}


def pulling(z: float) -> dict[str, float]:
    """Las fuerzas (tracción positiva) y el volumen con el nudo del pilote que tira a la cota z."""
    pull = P * (C - S) / (2 * S)
    tie = pull * 2 * S / z
    back, down = math.hypot(pull, tie), math.hypot(P, tie)
    volume = (pull * z + tie * (S + C)) / SIGMA_T + (back * math.hypot(2 * S, z) + down * math.hypot(C - S, z) + P * (ZT - z)) / SIGMA_C
    # el equilibrio de B en vertical: las dos bielas suman la reacción P + T
    assert math.isclose(back * z / math.hypot(2 * S, z) + down * z / math.hypot(C - S, z), P + pull)
    return {"z": z, "pile": pull, "tie": tie, "back": -back, "down": -down, "volume": volume}


def flat() -> dict[str, Any]:
    half, panel = P / 2, FLAT_S / 2
    direct = {"angle": math.degrees(math.atan(FLAT_Z / FLAT_S)), "tie": half * FLAT_S / FLAT_Z,
              "strut": -half * math.hypot(FLAT_S, FLAT_Z) / FLAT_Z}
    direct["volume"] = direct["tie"] * 2 * FLAT_S / SIGMA_T - 2 * direct["strut"] * math.hypot(FLAT_S, FLAT_Z) / SIGMA_C
    chord, strut = half * panel / FLAT_Z, half * math.hypot(panel, FLAT_Z) / FLAT_Z
    panels = {"angle": math.degrees(math.atan(FLAT_Z / panel)), "outer_tie": chord, "inner_tie": 2 * chord, "hanger": half, "chord": -chord,
              "strut": -strut}
    panels["volume"] = ((2 * panel * chord + 2 * panel * 2 * chord + 2 * half * FLAT_Z) / SIGMA_T
                        + (2 * panel * chord + 4 * strut * math.hypot(panel, FLAT_Z)) / SIGMA_C)
    assert direct["volume"] < panels["volume"] and direct["angle"] < FLAT_CUT < panels["angle"]
    return {"s": FLAT_S, "z": FLAT_Z, "cut": FLAT_CUT, "P": P, "direct": direct, "panels": panels}


def hooks() -> dict[str, Any]:
    root, small = math.sqrt(FC), 0.7
    aci = {name: small * FY / (4.2 * root) * db for name, db in BARS.items()}
    nsr = {name: small * 0.24 * FY / root * db for name, db in BARS.items()}
    end = H - COVER - 2 * BARS["#5"]
    return {profile: {"level": end - own["#6"], "row": LX / 2 - COVER - own["#5"]}
            for profile, own in (("aci_318_25", aci), ("nsr_10", nsr))}


def stacked() -> dict[str, Any]:
    """Tres franjas de una capa: (nivel, barra, número), con el nivel de cada una y la cota de la capa."""
    level, strips = 900.0, [(1, "#8", 3), (0, "#6", 2), (2, "#5", 2)]
    base, centres = 0.0, {}
    for own, name, _ in sorted(strips):
        centres[own] = base + BARS[name] / 2
        base += BARS[name]
    weights = {own: count * BARS[name] ** 2 for own, name, count in strips}
    centroid = sum(weights[k] * centres[k] for k in centres) / sum(weights.values())
    return {"level": level, "strips": strips, "levels": [level + centres[own] - centroid for own, *_ in strips]}


if __name__ == "__main__":
    free, held = pulling(ZT), pulling(ZH)
    assert free["volume"] < held["volume"]  # sin límite, el LP elige el nudo de arriba
    data = {"sigma_t": SIGMA_T, "sigma_c": SIGMA_C, "pulling": {"s": S, "c": C, "zt": ZT, "zh": ZH, "P": P, "free": free, "held": held},
            "flat": flat(), "overlap": {"x": [0.0, 500.0, 1200.0], "F1": F1, "F2": F2, "first": F2 - F1, "second": F2},
            "hooks": {"fc": FC, "fy": FY, "h": H, "cover": COVER, "lx": LX, **hooks()}, "stacked": stacked()}
    out = Path(__file__).parent / "mechanics" / "stm_pile_tension.json"
    out.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps(data, ensure_ascii=False, indent=1))
