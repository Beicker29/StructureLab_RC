"""Deriva el oráculo de las tensiones normativas del LP de bielas y tirantes y del área de los tirantes (fase F5a, D-191):
tests/oracles/aci_318_25/derived_stm_strengths.json y tests/oracles/nsr_10/derived_stm_strengths.json.

No importa el paquete. Tablas transcritas de los PDF de references/:
- ACI CODE-318-25: Tabla 21.2.1(g) φ = 0.75; ec. 23.4.3 fce = 0.85·βc·βs·f'c; Tabla 23.4.3(a) βs (a) zona a tracción 0.4,
  (b) nudo viga-columna 0.75, (c) de borde 1.0, (d) interior con refuerzo de la Tabla 23.5.1 0.75, (e) interior que
  cumple 23.4.4 0.75, (f) los demás interiores 0.4; Tabla 23.4.3(b) βc = mín(√(A2/A1), 2.0) con superficie de apoyo,
  1.0 sin ella; ec. 23.7.2 Fnt = Ats·fy (sin preesfuerzo); Tabla 20.2.2.4(a) fy ≤ 550 MPa para los tirantes.
- NSR-10 Título C: C.9.3.2.6 φ = 0.75; ec. (C-A-3) fce = 0.85·βs·f'c; C-A.3.2.1 sección uniforme 1.0; C-A.3.2.2(a)
  botella con refuerzo de C-A.3.3 0.75; C-A.3.2.2(b) botella sin él 0.60λ; C-A.3.2.3 a tracción 0.40; C-A.3.2.4 los
  demás 0.60λ; sin βc; ec. (C-A-6) Fnt = Ats·fy (sin preesfuerzo); C.9.4 fy ≤ 550 MPa.
Tensiones del LP ([M-3], D-191): σt = φ·mín(fy, 550) y σc = φ·fce; área requerida de un tirante, Ats = Fu/(φ·mín(fy, 550)).

Uso: python tests/oracles/derive_stm_strengths.py
"""

import json
import math
from pathlib import Path

ROOT = Path(__file__).parent
PHI = 0.75
FY_MAX = 550.0
ACI_BETA_S = {"tension_zone": 0.4, "beam_column_joint": 0.75, "boundary": 1.0, "distributed_reinforcement": 0.75,
              "diagonal_tension_checked": 0.75, "other": 0.4}
NSR_BETA_S = {"uniform": lambda lam: 1.0, "bottle_reinforced": lambda lam: 0.75, "bottle_unreinforced": lambda lam: 0.60 * lam,
              "tension": lambda lam: 0.40, "other": lambda lam: 0.60 * lam}


def _aci() -> dict:
    beta_c = [{"a1": a1, "a2": a2, "beta_c": min(math.sqrt(a2 / a1), 2.0) if a1 is not None and a2 is not None else 1.0}
              for a1, a2 in ((None, None), (1.0, 1.0), (1.0, 3.0), (1.0, 9.0))]
    stresses = [{"fc": fc, "fy": fy, "category": "distributed_reinforcement", "beta_c": bc,
                 "fce": 0.85 * bc * 0.75 * fc, "sigma_c": PHI * 0.85 * bc * 0.75 * fc, "sigma_t": PHI * min(fy, FY_MAX)}
                for fc in (21.0, 28.0, 35.0) for fy in (420.0, 690.0) for bc in (1.0, 2.0)]
    return {"phi": PHI, "fy_max": FY_MAX, "beta_s": [{"category": c, "lam": 1.0, "beta_s": v} for c, v in ACI_BETA_S.items()],
            "beta_c": beta_c, "stresses": stresses, "default_category": "distributed_reinforcement", "ties": _ties()}


def _nsr() -> dict:
    beta_s = [{"category": c, "lam": lam, "beta_s": f(lam)} for c, f in NSR_BETA_S.items() for lam in (1.0, 0.75)]
    beta_c = [{"a1": a1, "a2": a2, "beta_c": 1.0} for a1, a2 in ((None, None), (1.0, 9.0))]
    stresses = [{"fc": fc, "fy": fy, "category": "bottle_reinforced", "beta_c": 1.0,
                 "fce": 0.85 * 0.75 * fc, "sigma_c": PHI * 0.85 * 0.75 * fc, "sigma_t": PHI * min(fy, FY_MAX)}
                for fc in (21.0, 28.0, 35.0) for fy in (420.0, 690.0)]
    return {"phi": PHI, "fy_max": FY_MAX, "beta_s": beta_s, "beta_c": beta_c, "stresses": stresses,
            "default_category": "bottle_reinforced", "ties": _ties()}


def _ties() -> list[dict]:
    """Área requerida Ats = Fu/(φ·mín(fy, 550)) y resistencia nominal Ats·mín(fy, 550)."""
    return [{"force": force, "fy": fy, "area": force / (PHI * min(fy, FY_MAX)), "nominal_1000": 1000.0 * min(fy, FY_MAX)}
            for force in (500e3, 1.2e6) for fy in (420.0, 690.0)]


def main() -> None:
    for folder, data in (("aci_318_25", _aci()), ("nsr_10", _nsr())):
        out = {"description": "φ, βs, βc, fce, σc y σt del LP y área de los tirantes, de las tablas del PDF de la norma (D-191).",
               "tolerance_rel": 1e-12, **data}
        (ROOT / folder / "derived_stm_strengths.json").write_text(json.dumps(out, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
