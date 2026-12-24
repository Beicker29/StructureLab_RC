"""Barras de las mallas de una zapata: posiciones, franja central y altura efectiva de cada dirección (D-061).

Las barras x (paralelas a X) se reparten a lo largo de Y en el ancho ly; las barras y, a lo largo de X en lx. El
rango útil deja el recubrimiento libre y medio diámetro a cada lado. Sin franja, las barras van a la separación
declarada, centradas en el rango. Con franja (dirección corta de una zapata rectangular, D-059), las de la franja van
a band_spacing, centradas en ella, y fuera de ella a spacing contada desde la última barra de la franja. En la zapata
combinada con estribos, el recubrimiento es al estribo: las mallas y las barras superiores quedan por dentro de él (un
diámetro de estribo más hacia adentro desde las caras inferior y superior y, las barras x, desde las caras laterales
±Y; D-088).
"""

import math
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, replace

from structurelab_rc.domain.footing.verticals import vertical_points
from structurelab_rc.mechanics.bar_placing import shifted_row
from structurelab_rc.model.catalog import RebarSpec
from structurelab_rc.model.combined import CombinedFooting
from structurelab_rc.model.footing import Band, BarSet, FootingBody, Mat
from structurelab_rc.model.pile_cap import PileCap

_TOLERANCE = 1e-6


@dataclass(frozen=True)
class BarRow:
    """Barras de una dirección de una malla. depth es la altura efectiva d, medida desde la cara opuesta a la malla."""

    direction: str
    designation: str
    diameter: float
    bar_area: float
    depth: float
    width: float
    positions: tuple[float, ...]
    band: tuple[float, float] | None
    band_positions: tuple[float, ...]
    extra_area: float = 0.0  # las franjas del cabezal en esta dirección, Σ As·cos²θ (Wood–Armer, D-201)
    mesh_depth: float | None = None  # con franjas, la d de las barras de la malla; depth es la del conjunto (D-213)
    band_extra: float = 0.0  # la parte de extra_area de las franjas que caen enteras en la franja central (D-217)
    split_extra: float = 0.0  # y la de las que cruzan su borde, que no cuenta ni dentro ni fuera de ella (D-217)

    @property
    def area(self) -> float:
        return len(self.positions) * self.bar_area + self.extra_area

    @property
    def band_area(self) -> float:
        return len(self.band_positions) * self.bar_area + self.band_extra

    @property
    def outside_area(self) -> float:
        """El acero que cuenta fuera de la franja central (D-217)."""
        return self.area - self.band_area - self.split_extra

    @property
    def bar_depth(self) -> float:
        """La distancia de la cara opuesta al centro de las barras de la malla: depth, salvo con franjas (D-213)."""
        return self.depth if self.mesh_depth is None else self.mesh_depth


@dataclass(frozen=True)
class MatStack:
    """La pila de barras de una cara (D-213), en distancias a esa cara (mm): el centroide de cada franja (en el orden de
    mat.bands), el centro de las barras de la malla de cada dirección y el extremo libre de la pila."""

    bands: tuple[float, ...]
    rows: dict[str, float]
    top: float


def uniform_positions(low: float, high: float, spacing: float) -> list[float]:
    """Barras a la separación dada, centradas en el rango útil [low, high]."""
    count = math.floor((high - low) / spacing + _TOLERANCE) + 1
    offset = (high - low - (count - 1) * spacing) / 2
    return [low + offset + index * spacing for index in range(count)]


def _positions(low: float, high: float, bar_set: BarSet, band: tuple[float, float] | None) -> tuple[list[float], list[float]]:
    """Posiciones de todas las barras y de las que caen en la franja (si la hay)."""
    if bar_set.band_spacing is None:
        positions = uniform_positions(low, high, bar_set.spacing)
        if band is None:
            return positions, []
        return positions, [p for p in positions if band[0] - _TOLERANCE <= p <= band[1] + _TOLERANCE]
    assert band is not None
    start, end = max(band[0], low), min(band[1], high)
    inner = uniform_positions(start, end, bar_set.band_spacing)
    left, right = [], []
    position = inner[0] - bar_set.spacing
    while position >= low - _TOLERANCE:
        left.append(position)
        position -= bar_set.spacing
    position = inner[-1] + bar_set.spacing
    while position <= high + _TOLERANCE:
        right.append(position)
        position += bar_set.spacing
    return [*reversed(left), *inner, *right], inner


def positions_within(row: BarRow, limits: tuple[float, float]) -> tuple[float, ...]:
    """Las posiciones de las barras de una fila que caen en un rango (con su tolerancia)."""
    return tuple(position for position in row.positions if limits[0] - _TOLERANCE <= position <= limits[1] + _TOLERANCE)


def band_limits(footing: FootingBody, direction: str) -> tuple[float, float] | None:
    """Franja central de la dirección corta: ancho igual al lado corto, centrada en el eje de la columna; None si no la
    hay (base cuadrada o cabezal de varias columnas, D-143)."""
    centre = footing.band_centre
    if direction != footing.short_direction or centre is None:
        return None
    short = min(footing.lx, footing.ly)
    middle = centre[0] if direction == "y" else centre[1]
    return middle - short / 2, middle + short / 2


def stirrup_diameter(footing: FootingBody | CombinedFooting, bars: Sequence[RebarSpec]) -> float:
    """Diámetro de los estribos de la zapata combinada (0 si no los tiene o es una zapata aislada)."""
    if not isinstance(footing, CombinedFooting) or footing.stirrups is None:
        return 0.0
    return next(bar.diameter_mm for bar in bars if bar.designation == footing.stirrups.designation)


def _row(footing: FootingBody | CombinedFooting, direction: str, bar: tuple[BarSet, RebarSpec],
         faces: tuple[float, float], section: tuple[float, float] | None = None) -> BarRow:
    """bar = (barras declaradas, su especificación); faces = (distancia del centro de la barra a su cara, diámetro del
    estribo que la encierra lateralmente); section = (ancho, altura) donde van las barras, si no son la base y su espesor
    h (las barras superiores de la T invertida van en la viga, D-093)."""
    bar_set, spec = bar
    from_face, stirrup = faces
    width, thickness = section or ((footing.ly if direction == "x" else footing.lx), footing.h)
    # Los estribos de la combinada encierran las barras x por los lados ±Y; a lo largo de X no hay estribo en los extremos.
    half = width / 2 - footing.cover - (stirrup if direction == "x" else 0.0) - spec.diameter_mm / 2
    band = band_limits(footing, direction) if isinstance(footing, FootingBody) else None
    # En una planta trapezoidal o en T/L el origen es su centroide, no el centro de su caja (D-164).
    centre = 0.0
    if isinstance(footing, CombinedFooting) and footing.plan is not None and section is None:
        extent = footing.y_range if direction == "x" else footing.x_range
        centre = (extent[0] + extent[1]) / 2
    positions, inner = _positions(centre - half, centre + half, bar_set, band)
    return BarRow(direction, bar_set.designation, spec.diameter_mm, spec.area_mm2, thickness - from_face, width,
                  tuple(positions), band, tuple(inner))


def stacked_levels(heights: Iterable[tuple[int, float]], start: float) -> dict[int, tuple[float, float]]:
    """Los niveles de las franjas de una cara, apilados desde start (D-201): por nivel, su base y su altura, la de su franja
    más alta. heights son los pares (nivel, altura) de las franjas."""
    tallest: dict[int, float] = {}
    for level, height in heights:
        tallest[level] = max(tallest.get(level, 0.0), height)
    out, base = {}, start
    for level in sorted(tallest):
        out[level] = (base, tallest[level])
        base += tallest[level]
    return out


def layered_height(layers: int, diameter: float, layer_spacing: float) -> float:
    """La altura de una franja de n capas con separación libre s entre ellas: n·db + (n − 1)·s (D-201)."""
    return layers * diameter + (layers - 1) * layer_spacing


def mat_stack(mat: Mat, bars: Sequence[RebarSpec], start: float) -> MatStack:
    """La pila de barras de una cara desde start, el recubrimiento libre (D-213, decisión del usuario): las franjas en sus
    niveles (D-201), que la malla no mueve; las barras de la malla de cada dirección, en el nivel más bajo cuyas franjas son
    todas paralelas a ellas y donde caben; si no lo hay, en un nivel propio encima, primero la dirección de `first`. Así dos
    barras que se cruzan nunca quedan en el mismo nivel. Sin franjas, la malla de siempre."""
    specs = {bar.designation: bar.diameter_mm for bar in bars}
    heights = [layered_height(band.layers, specs[band.designation], band.layer_spacing) for band in mat.bands]
    levels = stacked_levels(zip((band.level for band in mat.bands), heights, strict=True), start)
    centres = tuple(levels[band.level][0] + height / 2 for band, height in zip(mat.bands, heights, strict=True))
    top = start if not levels else sum(levels[max(levels)])
    rows: dict[str, float] = {}
    for direction in (mat.first, "y" if mat.first == "x" else "x"):
        diameter = specs[getattr(mat, direction).designation]
        shared = next((base for level, (base, height) in levels.items() if diameter <= height + _TOLERANCE
                       and all(_parallel(band, direction) for band in mat.bands if band.level == level)), None)
        rows[direction] = (top if shared is None else shared) + diameter / 2
        if shared is None:
            top += diameter
    return MatStack(centres, rows, top)


def mat_rows(footing: FootingBody | CombinedFooting, mat: Mat, bars: Sequence[RebarSpec]) -> dict[str, BarRow]:
    """Las dos direcciones de una malla; la de `first` va más cerca de la cara. Las barras deben estar en el catálogo.
    La zapata combinada no tiene franja central (su refuerzo bajo cada columna va aparte, D-080). Con franjas (D-201), depth es
    la d real de la dirección: el centroide de las barras de la malla y de las franjas, ponderado con As·cos²θ (D-213)."""
    specs = {bar.designation: bar for bar in bars}
    stirrup = stirrup_diameter(footing, bars)
    # La malla inferior del cabezal va sobre la cabeza de los pilotes (D-138); en la zapata, bottom_face_cover es cover.
    face = footing.bottom_face_cover if isinstance(footing, FootingBody) and mat is footing.bottom else footing.cover
    cover = face + stirrup
    # En la T invertida los estribos van en el alma: no encierran por los lados las barras de la zarpa (D-093).
    lateral = 0.0 if isinstance(footing, CombinedFooting) and footing.beam is not None else stirrup
    stack = mat_stack(mat, bars, cover)
    rows = {}
    for direction, from_face in stack.rows.items():
        bar_set: BarSet = getattr(mat, direction)
        rows[direction] = _row(footing, direction, (bar_set, specs[bar_set.designation]), (from_face, lateral))
    if isinstance(footing, PileCap) and mat is footing.top:
        rows = {direction: _clear_row(footing, mat, row, bars) for direction, row in rows.items()}
    if mat.bands:  # las franjas del cabezal (D-201): cada una aporta As·cos²θ en la dirección de las barras de la fila
        for direction, row in rows.items():
            areas = [band_area(band.count * specs[band.designation].area_mm2,
                               band.angle if direction == "x" else math.pi / 2 - band.angle) for band in mat.bands]
            inside, split = _band_shares(row, mat.bands, areas)
            own = replace(row, extra_area=sum(areas), positions=_outside_bands(row, row.positions, mat.bands), mesh_depth=row.depth,
                          band_positions=_outside_bands(row, row.band_positions, mat.bands), band_extra=inside, split_extra=split)
            moment = own.bar_area * len(own.positions) * row.depth + sum(
                area * (footing.h - z) for area, z in zip(areas, stack.bands, strict=True))
            rows[direction] = replace(own, depth=moment / own.area) if own.area > 0 else own
    return rows


def _clear_row(cap: PileCap, mat: Mat, row: BarRow, bars: Sequence[RebarSpec]) -> BarRow:
    """La fila de la malla superior corrida entera, a la misma separación, para que sus barras pasen entre las verticales que entran
    bajo las columnas (D-221); igual si no se cruzan o si no hay corrimiento que sirva (lo dice domain/pile_cap/placing.py)."""
    axis = 1 if row.direction == "x" else 0
    diameters = {bar.designation: bar.diameter_mm for bar in bars}
    obstacles = [(point[axis], diameter) for column in cap.columns for point, diameter in vertical_points(column, diameters)]
    if not obstacles:
        return row
    edge = row.width / 2 - cap.cover - row.diameter / 2
    moved = shifted_row(row.positions, row.diameter, (-edge, edge), obstacles, lambda own: _outside_bands(row, own, mat.bands))
    if moved is None or moved == row.positions:
        return row
    clear = replace(row, positions=moved)
    return clear if row.band is None else replace(clear, band_positions=positions_within(clear, row.band))


_PARALLEL_BAND = math.radians(1.0)  # una franja a menos de esto de la dirección de la fila la reemplaza en su ancho


def _parallel(band: Band, direction: str) -> bool:
    across = band.angle if direction == "x" else abs(math.pi / 2 - band.angle)
    return min(across, math.pi - across) <= _PARALLEL_BAND


def _band_shares(row: BarRow, bands: Sequence[Band], areas: Sequence[float]) -> tuple[float, float]:
    """El área (As·cos²θ, en el orden de bands) de las franjas del STM cuya huella cae entera en la franja central de la fila y
    la de las que cruzan su borde (D-217, del lado de la seguridad). Sin franja central, cero."""
    if row.band is None:
        return 0.0, 0.0
    axis = 1 if row.direction == "x" else 0  # las barras de la fila se reparten a lo largo del otro eje
    inside = split = 0.0
    for band, area in zip(bands, areas, strict=True):
        half = band.width / 2 * abs(math.cos(band.angle) if axis == 1 else math.sin(band.angle))
        low, high = min(band.start[axis], band.end[axis]) - half, max(band.start[axis], band.end[axis]) + half
        if low >= row.band[0] - _TOLERANCE and high <= row.band[1] + _TOLERANCE:
            inside += area
        elif low < row.band[1] - _TOLERANCE and high > row.band[0] + _TOLERANCE:
            split += area
    return inside, split


def _outside_bands(row: BarRow, positions: Sequence[float], bands: Sequence[Band]) -> tuple[float, ...]:
    """Las posiciones de la malla de fondo fuera de las franjas paralelas a su dirección (D-201: la franja arma su ancho)."""
    zones = []
    for band in bands:
        if _parallel(band, row.direction):
            line = (band.start[1] + band.end[1]) / 2 if row.direction == "x" else (band.start[0] + band.end[0]) / 2
            zones.append((line - band.width / 2, line + band.width / 2))
    return tuple(p for p in positions if not any(low - _TOLERANCE <= p <= high + _TOLERANCE for low, high in zones))


def band_area(area: float, theta: float) -> float:
    """El área efectiva de una franja de barras a θ (rad) de la dirección de las barras de la sección: As·cos²θ (criterio
    de Wood–Armer para refuerzo oblicuo, hipótesis citada del módulo, D-201)."""
    return area * math.cos(theta) ** 2


def top_rows(footing: CombinedFooting, bars: Sequence[RebarSpec]) -> dict[str, BarRow]:
    """Las barras superiores de una zapata combinada (D-099), con la estructura de la malla inferior: x (paralelas a X,
    encerradas lateralmente por los estribos) e y (transversales, uniformes en todo el largo, D-097), cada una si se
    declara; la de top.first va más cerca de la cara superior, por dentro del estribo. En la T invertida es la malla
    superior de la zarpa (D-114; el refuerzo de la viga va en beam.layers). depth es la altura efectiva desde la cara
    inferior."""
    top = footing.top
    if top is None:
        return {}
    specs = {bar.designation: bar for bar in bars}
    stirrup = stirrup_diameter(footing, bars)
    nearest = top.nearest
    other = "y" if nearest == "x" else "x"
    near_set: BarSet | None = getattr(top, nearest)
    assert near_set is not None
    near_diameter = specs[near_set.designation].diameter_mm
    rows = {}
    for direction in (nearest, other):
        bar_set: BarSet | None = getattr(top, direction)
        if bar_set is None:
            continue
        spec = specs[bar_set.designation]
        above = 0.0 if direction == nearest else near_diameter
        from_face = footing.cover + stirrup + above + spec.diameter_mm / 2
        rows[direction] = _row(footing, direction, (bar_set, spec), (from_face, stirrup if direction == "x" else 0.0))
    return rows
