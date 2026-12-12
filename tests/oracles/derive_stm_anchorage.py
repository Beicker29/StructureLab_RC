"""Deriva el oráculo de lo que propone la envolvente del STM (fase F8a-2, D-203): tests/oracles/mechanics/stm_anchorage.json.

No importa el paquete. Casos:
- Anclaje por grupo (franja del cabezal o cadena 2D), decisión del usuario: para cada opción de barras en orden (la elegida
  y luego los diámetros menores, cada una con su número y sus capas, si cabe), los extremos recto → gancho de 90° → gancho
  de 180°; la primera cuyo largo requerido no pasa del disponible. Con el extremo declarado, solo ese. Si nada alcanza, la
  primera opción con el último extremo probado y sin anclar (la verificación da FAIL con las salidas). Largos sintéticos.
- Pasadores bajo la columna (D-201, D-203): el área cubre el mínimo de siempre (0.005·Ag y la compresión que excede φBn,
  D-065) y 2 × el mayor Ats,req de los tirantes verticales bajo la columna (el tirante toma la mitad); número par, al menos
  4; la designación de menor área entre las permitidas. Si los declarados ya cubren, se conservan.
- Anclaje del pilote a tensión: n = máx(n_mín, ⌈Ats,req/Ab⌉) con la designación de menor área; si el declarado cubre, se
  conserva.

Áreas del catálogo (src/structurelab_rc/data/rebar.csv), copiadas aquí: #5 199, #6 284, #7 387, #8 510 mm².

Uso: python tests/oracles/derive_stm_anchorage.py
"""

import json
import math
from pathlib import Path

OUT = Path(__file__).parent / "mechanics" / "stm_anchorage.json"
AREAS = {"#5": 199.0, "#6": 284.0, "#7": 387.0, "#8": 510.0}
ENDS = ("straight", "hook90", "hook180")


def _anchor(options: list[list], required: dict[str, dict[str, float]], available: float, fixed: str | None) -> dict:
    ends = (fixed,) if fixed else ENDS
    for name, count, layers, fits in options:
        if not fits:
            continue
        for end in ends:
            if required[name][end] <= available:
                return {"designation": name, "count": count, "layers": layers, "end": end, "anchored": True}
    name, count, layers, _ = options[0]
    return {"designation": name, "count": count, "layers": layers, "end": ends[-1], "anchored": False}


def _anchorage_cases() -> list[dict]:
    required = {"#8": {"straight": 1400.0, "hook90": 480.0, "hook180": 470.0},
                "#7": {"straight": 1100.0, "hook90": 420.0, "hook180": 410.0},
                "#6": {"straight": 950.0, "hook90": 360.0, "hook180": 350.0}}
    options = [["#8", 4, 1, True], ["#7", 6, 1, True], ["#6", 8, 2, True]]
    cases = [("recto", 1500.0, None), ("gancho de 90°", 500.0, None), ("gancho de 180°", 475.0, None),
             ("diámetro menor con gancho", 430.0, None), ("dos diámetros menos", 355.0, None), ("no alcanza", 300.0, None),
             ("extremo declarado: 90° con diámetro menor", 430.0, "hook90"), ("extremo declarado recto que alcanza", 1500.0, "straight")]
    out = [{"name": name, "options": options, "required": required, "available": available, "fixed": fixed,
            "expected": _anchor(options, required, available, fixed)} for name, available, fixed in cases]
    unfit = [["#8", 4, 1, True], ["#7", 6, 1, False], ["#6", 8, 2, True]]
    out.append({"name": "salta la opción que no cabe", "options": unfit, "required": required, "available": 430.0, "fixed": None,
                "expected": _anchor(unfit, required, 430.0, None)})
    return out


def _dowels(ag: float, tie: float, declared: tuple[str, int] | None, names: list[str]) -> dict:
    need = max(0.005 * ag, 2 * tie)  # sin exceso de compresión sobre φBn en estos casos
    if declared is not None and declared[1] * AREAS[declared[0]] >= need - 1e-9:
        return {"designation": declared[0], "count": declared[1], "changed": False, "required": need}
    options = []
    for name in names:
        count = max(4, math.ceil(need / AREAS[name] - 1e-12))
        count += count % 2
        options.append((count * AREAS[name], name, count))
    area, name, count = min(options)
    return {"designation": name, "count": count, "changed": True, "required": need, "area": area}


def _pile(tie: float, declared: tuple[str, int] | None, names: list[str], minimum: int) -> dict:
    if declared is not None and declared[1] * AREAS[declared[0]] >= tie - 1e-9:
        return {"designation": declared[0], "count": declared[1], "changed": False}
    options = [(max(minimum, math.ceil(tie / AREAS[name] - 1e-12)) * AREAS[name], name, max(minimum, math.ceil(tie / AREAS[name] - 1e-12)))
               for name in names]
    area, name, count = min(options)
    return {"designation": name, "count": count, "changed": True, "area": area}


def main() -> None:
    names = ["#5", "#6", "#7", "#8"]
    dowels = [{"name": name, "cx": 500.0, "cy": 500.0, "tie": tie, "declared": declared, "bars": bars,
               "expected": _dowels(250000.0, tie, declared, bars)}
              for name, tie, declared, bars in (("el mínimo manda", 400.0, None, ["#6"]),
                                                ("el tirante manda, una barra", 1892.0, None, ["#6"]),
                                                ("el tirante manda, la de menor área", 1892.0, None, names),
                                                ("los declarados alcanzan", 1000.0, ("#6", 8), names),
                                                ("los declarados no alcanzan", 1892.0, ("#6", 8), names))]
    piles = [{"name": name, "tie": tie, "declared": declared, "bars": names, "min_count": 2,
              "expected": _pile(tie, declared, names, 2)}
             for name, tie, declared in (("propuesto", 1500.0, None), ("el declarado alcanza", 1500.0, ("#6", 6)),
                                         ("el declarado no alcanza", 2000.0, ("#6", 6)))]
    out = {"description": "Lo que propone la envolvente del STM (D-203): extremo y diámetro de anclaje, pasadores y anclaje del "
                          "pilote.", "areas": AREAS, "anchorage": _anchorage_cases(), "dowels": dowels, "piles": piles}
    OUT.write_text(json.dumps(out, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"escrito {OUT}")


if __name__ == "__main__":
    main()
