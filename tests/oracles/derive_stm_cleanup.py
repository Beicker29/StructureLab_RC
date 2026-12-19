"""Deriva el oráculo de la limpieza del modelo 3D del STM (fase F8a-3, D-204): tests/oracles/mechanics/stm_cleanup.json.

No importa el paquete. Caso:
- Reutilización: si el punto de cruce de dos barras coincide con un nudo que ya existe (y que no es de ellas), las dos
  barras se parten en ese nudo y no se crea otro encima (en 2D y en 3D). Antes del ajuste, el posproceso de cruces creaba
  un nudo duplicado, p. ej. en el centro de la columna de un cabezal, donde se cortan las diagonales entre sus cuatro
  puntos de carga.

Las vías descartadas de F8a-3 para los cruces por ancho en 3D (nudo en el punto medio, reconexión, lazo de HG15,
prohibir la biela más débil) y la fusión por zonas no dejan oráculo: no entraron al código (D-204).

Uso: python tests/oracles/derive_stm_cleanup.py
"""

import json
from pathlib import Path

OUT = Path(__file__).parent / "mechanics" / "stm_cleanup.json"


def _reuse_cases() -> list[dict[str, object]]:
    """Las barras 0–1 y 2–3 se cortan en (500, 0[, 0]), donde ya está el nudo 4, que no es de ninguna: el resultado son
    los mismos cinco nudos y las cuatro mitades hacia el nudo 4."""
    nodes3 = [[0, 0, 0], [1000, 0, 0], [500, -500, 0], [500, 500, 0], [500, 0, 0]]
    nodes2 = [node[:2] for node in nodes3]
    expected = sorted([[0, 4], [1, 4], [2, 4], [3, 4]])
    return [{"name": f"cruce sobre un nudo existente ({len(nodes[0])}D)", "nodes": nodes, "bars": [[0, 1], [2, 3]],
             "expected": {"nodes": len(nodes), "bars": expected}} for nodes in (nodes2, nodes3)]


def main() -> None:
    OUT.write_text(json.dumps({"reuse": _reuse_cases()}, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
