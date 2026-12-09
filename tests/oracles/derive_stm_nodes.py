"""Deriva el oráculo geométrico de las zonas nodales sin placa (fase F5b-2, D-193): tests/oracles/mechanics/stm_nodes.json.

No importa el paquete. Casos con solución cerrada:
- Nudo hidrostático (caras ⟂ a las barras, anchos ∝ fuerzas): el triángulo de las caras tiene el nudo en su circuncentro
  (Wight 9.ª ed., p. 2306). Triángulo rectángulo 3-4-5 (circuncentro en el punto medio de la hipotenusa: distancias 1.5,
  2 y 0, área 6) y equilátero de lado w (distancia w/(2√3) a cada cara, área √3/4·w²).
- Subdivisión de Wight (pp. 2313–2315): cuatro fuerzas; se combinan las dos vecinas de menor ángulo.
- Tramo de un eje dentro de una unión de polígonos convexos (para ℓanc en un nudo interior).
- Botella: a media longitud, bef = a + ℓ/6 (Wight, Ec. 17-2).

Uso: python tests/oracles/derive_stm_nodes.py
"""

import json
import math
from pathlib import Path

OUT = Path(__file__).parent / "mechanics" / "stm_nodes.json"


def _hydrostatic() -> list[dict]:
    right = {"point": [2.0, 1.5], "directions": [[0.0, -1.0], [-1.0, 0.0], [0.6, 0.8]], "widths": [4.0, 3.0, 5.0],
             "distances": [1.5, 2.0, 0.0], "area": 6.0}
    w = 300.0
    angles = [math.pi / 2 + k * 2 * math.pi / 3 for k in range(3)]
    equilateral = {"point": [0.0, 0.0], "directions": [[math.cos(a), math.sin(a)] for a in angles], "widths": [w, w, w],
                   "distances": [w / (2 * math.sqrt(3))] * 3, "area": math.sqrt(3) / 4 * w * w}
    return [right, equilateral]


def _pairs() -> list[dict]:
    """Dos barras a 90° (x e y) con caras de 2 y 4: el borde de la banda de x hacia y está en y = 1 y el de y hacia x en
    x = 2; se cruzan en (2, 1): las caras quedan a 2 (la de x) y a 1 (la de y). Sin otra vecina, cada distancia sale solo
    de este par."""
    return [{"directions": [[1.0, 0.0], [0.0, 1.0]], "widths": [2.0, 4.0], "distances": [2.0, 1.0]}]


def _segments() -> list[dict]:
    """La cara de una barra en +x, de ancho 2, a 3 del nudo en el origen: de (3, −1) a (3, 1)."""
    return [{"point": [0.0, 0.0], "direction": [1.0, 0.0], "width": 2.0, "distance": 3.0, "segment": [[3.0, -1.0], [3.0, 1.0]]}]


def _resultants() -> list[dict]:
    """Cuatro fuerzas sobre el nudo en equilibrio: (1, 0), (0, 1), (−1, 0.1), (0, −1.1). Las vecinas de menor ángulo son
    (0, 1) y (−1, 0.1) (84.3°): su resultante (−1, 1.1) es la cara interna; quedan tres."""
    return [{"forces": [[1.0, 0.0], [0.0, 1.0], [-1.0, 0.1], [0.0, -1.1]], "internal": [[-1.0, 1.1]]}]


def _extent() -> list[dict]:
    """Dos cuadrados contiguos de lado 100 (x de 0 a 100 y de 100 a 200) y un tercero separado (de 250 a 300): desde
    (50, 50) hacia +x el eje sigue dentro hasta x = 200 (150); hacia −x, hasta x = 0 (50)."""
    squares = [[[0.0, 0.0], [100.0, 0.0], [100.0, 100.0], [0.0, 100.0]],
               [[100.0, 0.0], [200.0, 0.0], [200.0, 100.0], [100.0, 100.0]],
               [[250.0, 0.0], [300.0, 0.0], [300.0, 100.0], [250.0, 100.0]]]
    return [{"point": [50.0, 50.0], "direction": [1.0, 0.0], "polygons": squares, "extent": 150.0},
            {"point": [50.0, 50.0], "direction": [-1.0, 0.0], "polygons": squares, "extent": 50.0},
            {"point": [500.0, 50.0], "direction": [1.0, 0.0], "polygons": squares, "extent": 0.0}]


def _bottle() -> list[dict]:
    """Caras de 200 y 100 mm separadas 1200 mm sobre el eje x: bef = 200 + 1200/6 = 400 a media longitud."""
    return [{"start": [[0.0, -100.0], [0.0, 100.0]], "end": [[1200.0, -50.0], [1200.0, 50.0]], "mid_width": 400.0}]


def main() -> None:
    out = {"description": "Zonas nodales sin placa: nudos hidrostáticos, subdivisión de Wight, tramo de eje y botella (D-193).",
           "tolerance_rel": 1e-9, "hydrostatic": _hydrostatic(), "pairs": _pairs(), "segments": _segments(),
           "resultants": _resultants(), "extent": _extent(), "bottle": _bottle()}
    OUT.write_text(json.dumps(out, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
