"""Las barras de una franja del cabezal, una por una en planta: la única fuente de su sitio y de su largo, que leen el diseño, las
verificaciones, el despiece y los planos.

- **A lo ancho (D-221):** de borde a borde de la franja y, si las cruzan barras de la columna, corridas lo menos posible para pasar
  entre ellas; con las del pilote se corren en obra (domain/pile_cap/placing.py).
- **A lo largo (D-222, decisión del usuario):** cada barra termina donde su extremo, con todo su ancho, queda al recubrimiento de los
  lados del contorno, sin pasar del extremo del eje de la franja. En una franja oblicua, o junto a una esquina recortada, las exteriores
  son más cortas. El anclaje de la franja se revisa con la más corta (end_cuts).
- **A lo alto, dentro del cabezal:** las de la capa intermedia (D-210) y las de la capa de los pilotes (D-225), con layer_levels."""

import math
from collections.abc import Mapping
from typing import Protocol

from structurelab_rc.domain.basis import Basis
from structurelab_rc.domain.footing.mesh import layered_height, stacked_levels
from structurelab_rc.domain.footing.verticals import vertical_points
from structurelab_rc.mechanics.bar_placing import Point, across, even_positions, fitted_positions
from structurelab_rc.mechanics.polygon import contains, inset, ray_exit
from structurelab_rc.model.footing import Band, BandLayer
from structurelab_rc.model.pile_cap import PileCap

BOTTOM, TOP, MIDDLE, PILES = "inferior", "superior", "intermedia", "pilotes"
Strip = tuple[Point, Point, float]  # inicio y fin de su eje y ancho
Cuts = tuple[tuple[Point, float], tuple[Point, float]]  # de cada extremo: su dirección hacia afuera y lo que pierde la más corta (mm)
_SAME_LENGTH = 1.0  # mm: dos barras con menos diferencia de largo van juntas en la cartilla


class Outline(Protocol):
    """El contorno en planta de un cabezal y su recubrimiento lateral (mm)."""

    @property
    def outline(self) -> tuple[Point, ...]: ...

    @property
    def cover(self) -> float: ...


def cap_layers(cap: PileCap) -> list[tuple[str, BandLayer]]:
    """Las capas de barras dentro del cabezal, de abajo arriba: la intermedia (D-210) y la de los pilotes (D-225)."""
    return [(face, layer) for face, layer in ((MIDDLE, cap.middle), (PILES, cap.pile_layer)) if layer is not None]


def layer_levels(layer: BandLayer, face: str, diameters: Mapping[str, float]) -> list[float]:
    """La cota del eje de cada franja de una capa (mm sobre la cara inferior). En la intermedia (D-210), a los dos lados de la cota de
    la capa: el nivel 0 debajo y el 1 encima. En la de los pilotes (D-225), que en un cabezal de tres pilotes tiene tres niveles, apiladas
    con su centroide ponderado, Σ As·z / Σ As, en la cota de la capa, como las franjas inferiores (D-201)."""
    own = [diameters[band.designation] for band in layer.bands]
    if face == MIDDLE:
        return [layer.level + diameter / 2 * (1 if band.level else -1) for band, diameter in zip(layer.bands, own, strict=True)]
    heights = [layered_height(band.layers, diameter, band.layer_spacing) for band, diameter in zip(layer.bands, own, strict=True)]
    stack = stacked_levels([(band.level, height) for band, height in zip(layer.bands, heights, strict=True)], 0.0)
    centres = [stack[band.level][0] + height / 2 for band, height in zip(layer.bands, heights, strict=True)]
    areas = [band.count * diameter**2 for band, diameter in zip(layer.bands, own, strict=True)]
    centroid = math.fsum(area * centre for area, centre in zip(areas, centres, strict=True)) / math.fsum(areas)
    return [layer.level + centre - centroid for centre in centres]


def per_layer(band: Band) -> int:
    return math.ceil(band.count / band.layers)


def band_positions(basis: Basis, cap: PileCap, band: Band, face: str) -> tuple[float, ...]:
    """Dónde va cada barra de una capa de la franja, a lo ancho desde su eje (positivo a la izquierda, de band.start a band.end), en mm:
    corridas para pasar entre las barras de la columna; con las del pilote, de borde a borde (se corren en obra)."""
    diameters = {bar.designation: bar.diameter_mm for bar in basis.bars}
    diameter, count = diameters[band.designation], per_layer(band)
    even = even_positions(count, band.width, diameter)
    if face == BOTTOM:
        return even
    obstacles = across(band.start, band.end, [point for column in cap.columns for point in vertical_points(column, diameters)], band.width)
    return fitted_positions(count, band.width, diameter, cap.stm.reinforcement.clear_spacing, obstacles) or even


def _bar_ends(cap: Outline, strip: Strip, at: float, diameter: float) -> tuple[float, float]:
    """Lo que la barra a la distancia at del eje pierde en el inicio y en el fin de la franja, en mm (D-222)."""
    start, end, _ = strip
    length = math.dist(start, end)
    ux, uy = (end[0] - start[0]) / length, (end[1] - start[1]) / length
    middle = ((start[0] + end[0]) / 2 - at * uy, (start[1] + end[1]) / 2 + at * ux)
    edge = inset(cap.outline, cap.cover)
    sides = [(middle[0] - side * uy, middle[1] + side * ux) for side in (-diameter / 2, diameter / 2)]
    if not all(contains(point, edge) for point in sides):
        return length / 2, length / 2  # ni en su mitad cabe dentro del recubrimiento
    first, last = (min(length / 2, *(ray_exit(point, way, (edge,)) for point in sides)) for way in ((-ux, -uy), (ux, uy)))
    return length / 2 - first, length / 2 - last


def end_cuts(cap: Outline, strip: Strip, diameter: float) -> Cuts:
    """Lo que la barra más corta de la franja pierde en cada extremo de su eje (D-222). En un contorno convexo es una de las dos
    exteriores, así que no depende de cuántas barras lleve."""
    start, end, width = strip
    length = math.dist(start, end)
    ux, uy = (end[0] - start[0]) / length, (end[1] - start[1]) / length
    outer = [_bar_ends(cap, strip, side * (width - diameter) / 2, diameter) for side in (-1.0, 1.0)]
    return ((-ux, -uy), max(first for first, _ in outer)), ((ux, uy), max(last for _, last in outer))


def band_lines(basis: Basis, cap: PileCap, band: Band, face: str) -> list[tuple[Point, Point]]:
    """El eje en planta de cada barra de una capa de la franja, de extremo a extremo (D-221, D-222)."""
    diameter = next(bar.diameter_mm for bar in basis.bars if bar.designation == band.designation)
    length = math.dist(band.start, band.end)
    ux, uy = (band.end[0] - band.start[0]) / length, (band.end[1] - band.start[1]) / length
    out = []
    for at in band_positions(basis, cap, band, face):
        first, last = _bar_ends(cap, (band.start, band.end, band.width), at, diameter)
        out.append(((band.start[0] + first * ux - at * uy, band.start[1] + first * uy + at * ux),
                    (band.end[0] - last * ux - at * uy, band.end[1] - last * uy + at * ux)))
    return out


def band_groups(basis: Basis, cap: PileCap, band: Band, face: str) -> list[tuple[tuple[Point, Point], int]]:
    """Las barras de la franja con el mismo largo: (el eje de una de ellas, cuántas son en todas las capas), en el orden en que aparecen
    (D-222). Si todas llegan a los extremos del eje, un grupo con el eje de la franja."""
    lines, rows = band_lines(basis, cap, band, face), per_layer(band)
    groups: list[tuple[tuple[Point, Point], int]] = []
    for index, line in enumerate(lines):
        own = sum(1 for bar in range(band.count) if bar % rows == index)
        same = next((k for k, (other, _) in enumerate(groups) if abs(math.dist(*other) - math.dist(*line)) < _SAME_LENGTH), None)
        if same is None:
            groups.append((line, own))
        else:
            groups[same] = groups[same][0], groups[same][1] + own
    if len(groups) == 1 and abs(math.dist(*groups[0][0]) - band.length) < _SAME_LENGTH:
        return [((band.start, band.end), band.count)]
    return groups
