"""Deriva el oráculo de los escenarios del modelo de bielas y tirantes (fase F8a-1, D-202):
tests/oracles/mechanics/stm_scenarios.json.

No importa el paquete. Casos:
- Agrupación: dos combinaciones son el mismo escenario si sus factores (por carga base) son positivamente proporcionales
  (dan el mismo modelo escalado); las demás, escenarios distintos. Se resuelve con el coseno entre las filas de Ψ.
- Dos escenarios sobre la misma viga de gran altura (apoyos A en (0, 0) y B en (L, 0), z = 1200 mm): en el escenario 1,
  P1 = 400 kN hacia abajo en C1 (1000, z); en el 2, P2 = 600 kN hacia abajo en C2 (2000, z). Cada uno es el triángulo de
  dos bielas y el tirante AB: T = P·x·(L − x)/(L·z). Los dos tirantes están en la misma línea: la envolvente es UN tirante
  con el mayor, no la suma.
- Un escenario que se invierte: P = 500 kN hacia arriba en C1. Las barras AC1 y C1B pasan a tirantes (T = V·ℓ/z, con V la
  reacción de su apoyo) y AB a biela: con el escenario 1 la envolvente tiene tres tirantes (AB, AC1 y C1B).
- Tramos sintéticos (en mm) para la regla de «mismo tirante» (decisión del usuario): paralelos dentro de 5°, ejes a no más
  de la mitad del menor ancho y tramos que se solapan o se tocan; el tirante envolvente va por el eje del que manda (el de
  mayor Ats,req) y cubre la unión de los tramos.

Uso: python tests/oracles/derive_stm_scenarios.py
"""

import json
import math
from pathlib import Path

OUT = Path(__file__).parent / "mechanics" / "stm_scenarios.json"
L, Z = 3000.0, 1200.0


def _groups() -> list[dict]:
    """Filas de Ψ (factores por carga base) y los grupos esperados (índices desde 0, en orden de aparición)."""
    return [
        {"rows": [[1.2, 1.6], [1.4, 0.0]], "groups": [[0], [1]]},  # viga_combinaciones: no proporcionales
        {"rows": [[1.2, 1.6], [0.6, 0.8], [1.4, 0.0]], "groups": [[0, 1], [2]]},  # la segunda es la mitad de la primera
        {"rows": [[1.0, 1.0], [-1.0, -1.0]], "groups": [[0], [1]]},  # opuestas: no positivamente proporcionales
        {"rows": [[1.2, 1.0, 1.0], [1.2, 1.0, -1.0], [0.9, 0.0, 1.0], [0.9, 0.0, -1.0], [2.4, 2.0, 2.0]],
         "groups": [[0, 4], [1], [2], [3]]},  # sismo que se invierte; la última es el doble de la primera
    ]


def _triangle(x: float, p: float) -> dict:
    """Carga p (N, positiva hacia abajo) en (x, z) sobre A y B: fuerzas (tracción positiva) de AC, CB y AB."""
    ra, rb = p * (L - x) / L, p * x / L
    ac, cb = math.hypot(x, Z), math.hypot(L - x, Z)
    return {"x": x, "P": p, "AC": -ra * ac / Z, "CB": -rb * cb / Z, "AB": ra * x / Z}


def _runs() -> list[dict]:
    """Tramos (escenario, inicio, fin, Ats,req, ancho) y los tirantes envolventes esperados (inicio, fin, Ats,req y los
    tramos que cubren)."""
    base = {"scenario": 0, "start": [0.0, 0.0], "end": [2000.0, 0.0], "required": 1000.0, "width": 100.0}
    return [
        {"name": "solapados, manda el primero",
         "runs": [base, {"scenario": 1, "start": [1500.0, 20.0], "end": [3000.0, 20.0], "required": 800.0, "width": 100.0}],
         "ties": [{"start": [0.0, 0.0], "end": [3000.0, 0.0], "required": 1000.0, "runs": [0, 1]}]},
        {"name": "solapados, manda el segundo (su eje)",
         "runs": [base, {"scenario": 1, "start": [1500.0, 20.0], "end": [3000.0, 20.0], "required": 1500.0, "width": 100.0}],
         "ties": [{"start": [0.0, 20.0], "end": [3000.0, 20.0], "required": 1500.0, "runs": [0, 1]}]},
        {"name": "a más de la mitad del ancho",
         "runs": [base, {"scenario": 1, "start": [500.0, 80.0], "end": [1500.0, 80.0], "required": 800.0, "width": 100.0}],
         "ties": [{"start": [0.0, 0.0], "end": [2000.0, 0.0], "required": 1000.0, "runs": [0]},
                  {"start": [500.0, 80.0], "end": [1500.0, 80.0], "required": 800.0, "runs": [1]}]},
        {"name": "colineales con un hueco",
         "runs": [base, {"scenario": 1, "start": [2100.0, 0.0], "end": [3000.0, 0.0], "required": 800.0, "width": 100.0}],
         "ties": [{"start": [0.0, 0.0], "end": [2000.0, 0.0], "required": 1000.0, "runs": [0]},
                  {"start": [2100.0, 0.0], "end": [3000.0, 0.0], "required": 800.0, "runs": [1]}]},
        {"name": "que se tocan",
         "runs": [base, {"scenario": 1, "start": [2000.0, 0.0], "end": [3000.0, 0.0], "required": 800.0, "width": 100.0}],
         "ties": [{"start": [0.0, 0.0], "end": [3000.0, 0.0], "required": 1000.0, "runs": [0, 1]}]},
        {"name": "a 10° (más que 5°)",
         "runs": [base, {"scenario": 1, "start": [0.0, 0.0],
                         "end": [2000.0 * math.cos(math.radians(10)), 2000.0 * math.sin(math.radians(10))],
                         "required": 800.0, "width": 100.0}],
         "ties": [{"start": [0.0, 0.0], "end": [2000.0, 0.0], "required": 1000.0, "runs": [0]},
                  {"start": [0.0, 0.0], "end": [2000.0 * math.cos(math.radians(10)), 2000.0 * math.sin(math.radians(10))],
                   "required": 800.0, "runs": [1]}]},
        {"name": "mismo escenario: no se funden",
         "runs": [base, {"scenario": 0, "start": [1500.0, 0.0], "end": [3000.0, 0.0], "required": 800.0, "width": 100.0}],
         "ties": [{"start": [0.0, 0.0], "end": [2000.0, 0.0], "required": 1000.0, "runs": [0]},
                  {"start": [1500.0, 0.0], "end": [3000.0, 0.0], "required": 800.0, "runs": [1]}]},
    ]


def main() -> None:
    down1, down2 = _triangle(1000.0, 400e3), _triangle(2000.0, 600e3)
    up = _triangle(1000.0, -500e3)
    out = {"description": "Escenarios del STM (D-202): agrupación de combinaciones proporcionales, envolvente de tirantes "
                          "(mismo tirante: el mayor, no la suma) y la regla de coincidencia.",
           "beam": {"L": L, "z": Z, "scenario_1": down1, "scenario_2": down2, "inverted": up,
                    "envelope_force": max(down1["AB"], down2["AB"])},
           "groups": _groups(), "max_angle": 5.0, "runs": _runs()}
    OUT.write_text(json.dumps(out, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"escrito {OUT}: T1 = {down1['AB'] / 1e3:.3f} kN, T2 = {down2['AB'] / 1e3:.3f} kN")


if __name__ == "__main__":
    main()
