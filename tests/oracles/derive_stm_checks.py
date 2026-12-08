"""Deriva el oráculo de las verificaciones de bielas, nudos y tirantes con la geometría real (fase F5b-1, D-192):
tests/oracles/aci_318_25/derived_stm_checks.json y tests/oracles/nsr_10/derived_stm_checks.json.

No importa el paquete. Tablas transcritas de los PDF de references/ (agentes de solo lectura, 2026-12-08):
- ACI CODE-318-25 (SI): Tabla 23.9.2 βn (1.0 / 0.80 / 0.60); ec. 23.9.2 fce = 0.85·βc·βn·f'c; 23.9.1 Fnn = fce·Anz;
  23.4.1a Fns = fce·Acs; 23.2.7 ángulo ≥ 25°; Tabla 23.5.1: malla ortogonal 0.0025 en cada dirección, una dirección
  0.0025/sin²α1; 23.5.2: s ≤ 300 mm, α1 ≥ 40°, dos planos si b > 250 mm, separación entre planos ≤ 600 mm.
- NSR-10 Título C: C-A.5.2.1–3 βn (1.0 / 0.80 / 0.60); ec. (C-A-8) fce = 0.85·βn·f'c (sin βc); (C-A-7) Fnn = fce·Anz;
  (C-A-2) Fns = fce·Acs; C-A.2.5 ángulo ≥ 25°; C-A.3.3.1 (f'c ≤ 40 MPa): Σ(Asi/(bs·si))·sen αi ≥ 0.003 (ec. C-A-4);
  C-A.3.3.2: en una sola dirección, α ≥ 40°.
- Comentario (D-192): ws = h·cosθ + ℓ·sinθ (ACI Fig. R23.2.6b; NSR Fig. C-RA.1.5); ℓanc = e + ℓb/2 + (wt/2)/tanθ
  (R23.8.4 / C-RA.4.3, como en Wight, Ej. 17-1).
- Wight 9.ª ed., Ej. 17-1 (viga de gran altura, ACI 318-25, in.-lb), convertido a SI con factores exactos; los valores
  del libro se comparan con tolerancia relativa de 1 % (decisión del usuario: redondeos del libro). Los valores que el
  libro trae cortados en el PDF se recalcularon (marcados «reconstruido»).

Uso: python tests/oracles/derive_stm_checks.py
"""

import json
import math
from pathlib import Path

ROOT = Path(__file__).parent
PHI = 0.75
IN, KIP, PSI = 25.4, 4448.2216152605, 0.0068947572931684  # mm, N, MPa
BETA_N = {"CCC": 1.0, "CCT": 0.80, "CTT": 0.60}


def _width(height: float, length: float, angle: float) -> float:
    """ws = h·cosθ + ℓ·sinθ, θ en grados."""
    return height * math.cos(math.radians(angle)) + length * math.sin(math.radians(angle))


def _anchorage(end: float, plate: float, tie: float, angle: float) -> float:
    """ℓanc = e + ℓb/2 + (wt/2)/tanθ."""
    return end + plate / 2 + tie / 2 / math.tan(math.radians(angle))


def _geometry() -> dict:
    widths = [{"height": h, "length": length, "angle": a, "ws": _width(h, length, a)}
              for h, length, a in ((150.0, 300.0, 55.0), (0.0, 400.0, 30.0), (200.0, 0.0, 45.0))]
    anchorage = [{"end": e, "plate": p, "tie": t, "angle": a, "available": _anchorage(e, p, t, a)}
                 for e, p, t, a in ((400.0, 450.0, 230.0, 55.1), (300.0, 200.0, 150.0, 40.0))]
    return {"widths": widths, "anchorage": anchorage}


def _nodes(beta_c: bool) -> list[dict]:
    out = []
    for kind, beta_n in BETA_N.items():
        for fc in (21.0, 28.0, 35.0):
            for bc in ((1.0, 1.5, 2.0) if beta_c else (1.0,)):
                fce = 0.85 * bc * beta_n * fc
                out.append({"kind": kind, "fc": fc, "beta_c": bc, "beta_n": beta_n, "fce": fce, "fnn_1000": fce * 1000.0})
    return out


def _aci_distributed() -> list[dict]:
    """Tabla 23.5.1 y 23.5.2: capas (área por separación, separación, ángulo absoluto en grados), espesor y la biela."""
    rows = []
    # malla ortogonal #13 (129 mm²) a 200 en dos caras, b = 300: 2·129/(300·200) = 0.0043 en cada dirección
    rows.append({"layers": [[258.0, 200.0, 0.0], [258.0, 200.0, 90.0]], "thickness": 300.0, "planes": 2, "plane_spacing": 220.0,
                 "strut_angle": 50.0, "ok": True, "ratios": [258.0 / (300 * 200), 258.0 / (300 * 200)]})
    # malla con una dirección por debajo de 0.0025: 2·71/(300·250) = 0.00189
    rows.append({"layers": [[142.0, 250.0, 0.0], [258.0, 200.0, 90.0]], "thickness": 300.0, "planes": 2, "plane_spacing": 220.0,
                 "strut_angle": 50.0, "ok": False, "ratios": [142.0 / (300 * 250), 258.0 / (300 * 200)]})
    # una dirección a 60° de la biela: 0.0025/sin²60 = 0.00333; 2·129/(300·200) = 0.0043 cumple
    rows.append({"layers": [[258.0, 200.0, 90.0]], "thickness": 300.0, "planes": 2, "plane_spacing": 220.0,
                 "strut_angle": 30.0, "ok": True, "ratios": [258.0 / (300 * 200)], "required": 0.0025 / math.sin(math.radians(60.0)) ** 2})
    # una dirección a 35° de la biela: α1 < 40° no cumple aunque la cuantía alcance
    rows.append({"layers": [[516.0, 200.0, 90.0]], "thickness": 300.0, "planes": 2, "plane_spacing": 220.0,
                 "strut_angle": 55.0, "ok": False, "ratios": [516.0 / (300 * 200)]})
    # separación de 350 > 300 no cumple
    rows.append({"layers": [[400.0, 350.0, 0.0], [400.0, 350.0, 90.0]], "thickness": 300.0, "planes": 2, "plane_spacing": 220.0,
                 "strut_angle": 50.0, "ok": False, "ratios": [400.0 / (300 * 350), 400.0 / (300 * 350)]})
    # b = 300 > 250 con un solo plano no cumple
    rows.append({"layers": [[258.0, 200.0, 0.0], [258.0, 200.0, 90.0]], "thickness": 300.0, "planes": 1, "plane_spacing": 0.0,
                 "strut_angle": 50.0, "ok": False, "ratios": [258.0 / (300 * 200), 258.0 / (300 * 200)]})
    return rows


def _acute(first: float, second: float) -> float:
    """Ángulo agudo entre dos rectas de direcciones dadas en grados."""
    d = abs(first - second) % 180.0
    return min(d, 180.0 - d)


def _nsr_index(layers: list[list[float]], thickness: float, strut: float) -> float:
    return sum(area / (thickness * s) * abs(math.sin(math.radians(angle - strut))) for area, s, angle in layers)


def _nsr_distributed() -> list[dict]:
    """(C-A-4): Σ(Asi/(bs·si))·sen αi ≥ 0.003, con αi el ángulo entre la capa i y la biela; C-A.3.3.2."""
    cases = [([[258.0, 200.0, 0.0], [258.0, 200.0, 90.0]], 300.0, 50.0, 28.0),
             ([[142.0, 250.0, 0.0], [142.0, 250.0, 90.0]], 300.0, 50.0, 28.0),
             ([[516.0, 200.0, 90.0]], 300.0, 55.0, 28.0),
             ([[516.0, 200.0, 90.0]], 300.0, 20.0, 28.0)]
    rows = []
    for layers, b, strut, fc in cases:
        index = _nsr_index(layers, b, strut)
        single_ok = len(layers) > 1 or _acute(layers[0][2], strut) >= 40.0
        rows.append({"layers": layers, "thickness": b, "planes": 2, "plane_spacing": 220.0, "strut_angle": strut, "fc": fc,
                     "index": index, "ok": index >= 0.003 and single_ok})
    rows.append({"layers": cases[0][0], "thickness": 300.0, "planes": 2, "plane_spacing": 220.0, "strut_angle": 50.0, "fc": 42.0,
                 "index": None, "ok": None})
    return rows


def _wight() -> dict:
    """Wight 9.ª ed., Ej. 17-1: entradas y resultados del libro en SI (tolerancia 1 %)."""
    b = 36 * IN
    fc, fy = 4000 * PSI, 60000 * PSI
    ra, rc = 611 * KIP, 382 * KIP
    a_b1 = math.degrees(math.atan2(97.2, 67.9))
    b2_c = math.degrees(math.atan2(97.2, 109.0))
    return {
        "source": "Wight 9.ª ed., Ej. 17-1 (ACI 318-25), in.-lb convertido a SI",
        "inputs": {"thickness": b, "height": 108 * IN, "fc": fc, "fy": fy, "pu": 993 * KIP, "ra": ra, "rc": rc,
                   "a_b1": [67.9 * IN, 97.2 * IN], "b2_c": [109.0 * IN, 97.2 * IN], "plate_a": 18 * IN, "tie_width": 9 * IN,
                   "plate_b": 24 * IN},
        "book": {
            "fce_cct": 2720 * PSI, "fce_ccc": 3400 * PSI, "fce_strut": 2550 * PSI,
            "angle_a_b1": 55.1, "angle_b2_c": 41.7,
            "force_a_b1": 745 * KIP, "force_b2_c": 574 * KIP, "tie_force": 427 * KIP,
            "width_a_b1": 10.8 * IN, "width_b2_c": 8.3 * IN, "plate_b1": 6.66 * IN, "plate_b2": 4.16 * IN,
            "ats": 9.49 * IN ** 2, "ws_a_final": _width(9 * IN, 18 * IN, 55.1), "ratio_mesh": 4 * 0.20 / (36 * 8),
        },
        "reconstructed": ["force_b2_c", "ws_a_final"],
        "derived": {"angle_a_b1": a_b1, "angle_b2_c": b2_c, "force_a_b1": ra / math.sin(math.radians(a_b1)),
                    "force_b2_c": rc / math.sin(math.radians(b2_c)), "tie_force": ra / math.tan(math.radians(a_b1))},
        "tolerance_rel": 0.01,
    }


def main() -> None:
    aci = {"phi": PHI, "angle_min": 25.0, "nodes": _nodes(beta_c=True), "distributed": _aci_distributed(), **_geometry(),
           "wight": _wight()}
    nsr = {"phi": PHI, "angle_min": 25.0, "nodes": _nodes(beta_c=False), "distributed": _nsr_distributed(), **_geometry()}
    for folder, data in (("aci_318_25", aci), ("nsr_10", nsr)):
        out = {"description": "βn, fce y Fnn de los nudos, refuerzo distribuido, ws, ℓanc y (ACI) Wight Ej. 17-1 en SI (D-192).",
               "tolerance_rel": 1e-9, **data}
        (ROOT / folder / "derived_stm_checks.json").write_text(json.dumps(out, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
