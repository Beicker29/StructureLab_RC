"""Escenarios de las combinaciones (fase F8a-1, D-202): dos combinaciones mayoradas son el mismo escenario si sus vectores de
carga son positivamente proporcionales, porque dan el mismo modelo de bielas y tirantes escalado. Las demás son
escenarios distintos y el analista elige si se resuelven con un solo modelo (joint, D-187) o con uno por escenario
(scenarios). Álgebra pura, sin φ ni numerales; la usan la validación de la entrada y el flujo del dominio.
"""

import math
from collections.abc import Sequence

_PARALLEL = 1e-9  # 1 − coseno por debajo del cual dos vectores son proporcionales
METHODS = ("joint", "scenarios")
CHOICE = ("con un solo modelo para todas las combinaciones (\"joint\", D-187) o con un modelo por escenario y el refuerzo "
          "envolvente (\"scenarios\", D-202)")


def proportional_groups(rows: Sequence[Sequence[float]]) -> tuple[tuple[int, ...], ...]:
    """Los escenarios de las filas (una por combinación): cada grupo, los índices de las filas positivamente proporcionales a
    su primera (coseno ≥ 1 − 10⁻⁹), en orden de aparición. Una fila nula es su propio escenario."""
    groups: list[list[int]] = []
    for index, row in enumerate(rows):
        norm = math.sqrt(sum(value * value for value in row))
        for group in groups:
            first = rows[group[0]]
            other = math.sqrt(sum(value * value for value in first))
            if norm > 0 and other > 0 and sum(a * b for a, b in zip(row, first, strict=True)) >= (1 - _PARALLEL) * norm * other:
                group.append(index)
                break
        else:
            groups.append([index])
    return tuple(tuple(group) for group in groups)


def required_method(owner: str, count: int) -> str:
    """El mensaje de validación cuando hay más de un escenario y no se declaró el método."""
    return (f"{owner} tiene {count} escenarios (combinaciones que no son proporcionales): declare combinations = \"joint\" o "
            f"\"scenarios\" para resolverlo {CHOICE}")
