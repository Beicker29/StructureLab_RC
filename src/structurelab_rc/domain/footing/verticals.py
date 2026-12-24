"""Dónde va en planta cada barra vertical que entra a un cabezal bajo una columna (D-221): la única fuente de esas posiciones, que
leen el acomodo de las franjas y de la malla superior, las verificaciones de choque y los planos.

La línea y el número de barras de cada grupo son los de D-213 (Starter); el número lo declara el usuario y su reparto en el
contorno es del diseño de la columna, así que se supone el usual: una en cada esquina y las demás parejas por los lados. Los
pasadores van en los huecos que dejan las barras de la columna."""

from collections.abc import Mapping

from structurelab_rc.mechanics.bar_placing import Point, interleaved_points, perimeter_points
from structurelab_rc.model.pile_cap import CapColumn


def group_points(column: CapColumn) -> dict[str, tuple[Point, ...]]:
    """Las barras de cada grupo que entra bajo la columna, respecto a su eje, en mm."""
    found: dict[str, tuple[Point, ...]] = {}
    for item in sorted(column.starters, key=lambda own: own.group != "column"):  # primero las de la columna
        found[item.group] = (perimeter_points(item.line, item.count) if item.group == "column"
                             else interleaved_points(item.line, item.count, found.get("column", ())))
    return found


def vertical_points(column: CapColumn, diameters: Mapping[str, float]) -> tuple[tuple[Point, float], ...]:
    """Todas las barras que entran bajo la columna: ((x, y) respecto al centroide del cabezal, diámetro), en mm."""
    points = group_points(column)
    return tuple(((x + column.offset_x, y + column.offset_y), diameters[item.designation])
                 for item in column.starters for x, y in points[item.group])
