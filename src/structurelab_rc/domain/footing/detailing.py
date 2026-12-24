"""Barras de cada zapata para el despiece (v3 Fase 4A, D-125): las mismas filas de barras que revisa la verificación, con
los límites del perfil (ganchos estándar y de estribo, empalme por traslapo con su clase y empalme a compresión de los
pasadores). El despiece en sí (cortes, empalmes por longitud comercial, marcas y cartilla) es neutro, en detailing/.

Reglas propias del despiece:
- Las barras de las mallas van de borde a borde menos el recubrimiento; con `end: hook`, gancho estándar de 90° en los
  dos extremos.
- La clase del empalme sale del As provisto sobre el requerido por análisis, sin el mínimo (D-129), con el mayor momento
  del grupo de barras en todos los casos (la envolvente: el empalme puede caer en cualquier parte), el mismo que usa la
  verificación: caras de la columna en la aislada; viga larga, franjas (Wood-Armer) y |mxy| fuera de ellas en la
  combinada; viga y aletas en la T. Las barras sin demanda por análisis (la malla x de la zarpa fuera del ala de la T)
  y las zapatas sin casos mayorados en equilibrio quedan en clase B. La fracción empalmada es la mitad (empalmes
  escalonados en detailing/) si hay más de una barra.
- Pasadores: rectos hasta la malla inferior con gancho de 90° al pie, el pedestal y, encima, el empalme a compresión del
  propio pasador (las barras de la columna no están en el modelo).
- Estribos cerrados con ganchos de 135°: con más de dos ramas, estribos cerrados anidados de dos ramas cada uno.

Cada corrida lleva su ubicación (Placement) para el dibujo (D-126): las mismas posiciones que revisa la verificación.
Los pasadores se dibujan en dos esquinas de la columna, a un recubrimiento de sus caras (esquemático: la disposición de
los pasadores no está en el modelo). En el cabezal con el STM, las barras de la columna y los pasadores van en la línea, a la cota
y con la pata que usa el cálculo (D-213).
"""

import math
from collections.abc import Callable, Sequence
from dataclasses import replace

from structurelab_rc.detailing.schedule import BarRun, Hook, Placement, bend_width, hook_length
from structurelab_rc.domain.basis import Basis
from structurelab_rc.domain.beam.geometry import placed_bars
from structurelab_rc.domain.development import BarAnchorage, lap_splice
from structurelab_rc.domain.flexure_strength import RectangularSection, required_area
from structurelab_rc.domain.footing.bands import band_groups, cap_layers, layer_levels
from structurelab_rc.domain.footing.combined_beam import (
    beam_member,
    covered_width,
    extreme_moments,
    skin_layers,
    spread_bottom_layer,
)
from structurelab_rc.domain.footing.combined_columns import (
    band_row,
    band_top_row,
    outside_twist_envelope,
    strip_envelope,
    strip_limits,
    transverse_bottom,
    transverse_top,
)
from structurelab_rc.domain.footing.connection import bar_anchorage
from structurelab_rc.domain.footing.flexure import FaceMoments, face_moments
from structurelab_rc.domain.footing.inverted_t import flange_envelope
from structurelab_rc.domain.footing.loads import combined_factored_cases, factored_cases
from structurelab_rc.domain.footing.mesh import BarRow, mat_rows, mat_stack, positions_within, stirrup_diameter, top_rows
from structurelab_rc.errors import StructuredError
from structurelab_rc.model.catalog import RebarSpec
from structurelab_rc.model.combined import CombinedColumn, CombinedFooting
from structurelab_rc.model.footing import Band, Column, Dowels, Footing, FootingBody, Soil
from structurelab_rc.model.pile_cap import CapColumn, PileCap, Starter
from structurelab_rc.model.project import Section
from structurelab_rc.model.reinforcement import BarEnd, ReinforcementLayout, Stirrups

_BAR_135 = 135  # gancho de 135° en una barra (D-134)
_CLASS_B_NOTE = "sin As requerido por analisis en la zona del empalme"
_PER_METRE = 1000.0  # mm: las franjas por unidad de ancho se evalúan por metro
_NEGLIGIBLE_MOMENT = 1.0  # N·mm
SKIN = "piel"  # el grupo del refuerzo superficial (y "piel de la viga" en la T): en las caras laterales, no en planta (D-158)


def splice_ratio(basis: Basis, section: tuple[float, float, float], provided: float, moment: float) -> float:
    """As provisto / As requerido por análisis (sin el mínimo, decisión del usuario, D-129) de un grupo de barras con el
    mayor momento que lo tracciona; section = (ancho, h, d). Infinito sin momento; 1 (clase B) si la sección no alcanza
    ese momento con ninguna cuantía."""
    if moment <= _NEGLIGIBLE_MOMENT:
        return math.inf
    width, h, depth = section
    required = required_area(basis.profile, basis.materials, RectangularSection(width, h), depth, moment)
    if required is None:
        return 1.0
    return provided / required if required > 0 else math.inf


def _spec(bars: Sequence[RebarSpec], designation: str) -> RebarSpec:
    return next(bar for bar in bars if bar.designation == designation)


def end_angle(end: str) -> int:
    """El ángulo de un extremo con gancho declarado (hook90 -> 90)."""
    return int(end.removeprefix("hook"))


def bar_hook(basis: Basis, db: float, end: str) -> Hook | None:
    """El gancho de un extremo declarado de una barra (D-134): ninguno si es recta; el estándar del perfil con 90° o 180°
    (diámetro de doblado y extensión, ACI Tabla 25.3.1, NSR-10 C.7.1 y C.7.2). Las barras no llevan gancho de 135°
    (D-161)."""
    if end == "straight":
        return None
    detailing, angle = basis.profile.detailing, end_angle(end)
    return Hook(angle, detailing.hook_bend_diameter(db), detailing.hook_extension(db, angle))


def leg_length(basis: Basis, designation: str, end: BarEnd) -> float:
    """La pata de la cartilla del gancho de una barra (hook_length, D-147), con 180° no menor que el ancho del doblez
    (bend_width, D-207); 0 si es recta. En mm."""
    db = _spec(basis.bars, designation).diameter_mm
    hook = bar_hook(basis, db, end)
    if hook is None:
        return 0.0
    leg = hook_length(hook, db)
    return max(leg, bend_width(hook, db)) if end == "hook180" else leg


def bar_hooks(basis: Basis, db: float, end: str) -> tuple[Hook | None, Hook | None]:
    hook = bar_hook(basis, db, end)
    return hook, hook


def _row_run(basis: Basis, row: BarRow, given: tuple[str, float, tuple[Hook | None, Hook | None]],
             anchorage: tuple[float, bool, tuple[float, float], float | None], span: tuple[float, float] | None = None) -> BarRun | None:
    """Las barras de una fila: given = (grupo, largo exterior, ganchos); anchorage = (separación, malla inferior, (h,
    recubrimiento), As provisto/As requerido o None si no se calcula); span, el tramo de las barras a lo largo de su eje
    si no es el centrado de largo length (contorno recortado, D-141)."""
    group, length, hooks = given
    spacing, bottom, footing, ratio = anchorage
    count = len(row.positions)
    if count == 0:
        return None
    # depth se mide desde la cara opuesta a la fila: abajo, z = h − d; arriba, z = d.
    level = footing[0] - row.bar_depth if bottom else row.bar_depth
    place = Placement(row.direction, row.positions, level, span or (-length / 2, length / 2))
    bar = bar_anchorage(row, ("straight", spacing, bottom), footing, 1.0)
    lap = lap_splice(basis.profile, basis.materials, bar, (1.0 if ratio is None else ratio, 0.5 if count > 1 else 1.0))
    spec = _spec(basis.bars, row.designation)
    if isinstance(lap, StructuredError):
        return BarRun(group, row.designation, spec.diameter_mm, spec.mass_kg_m, count, length, hooks, note=lap.message,
                      placement=place)
    return BarRun(group, row.designation, spec.diameter_mm, spec.mass_kg_m, count, length, hooks, lap[0],
                  note=class_note(lap[1], ratio), placement=place)


_BAND_STEEP = 1e6  # pendiente en planta por encima de la cual la franja va como barras paralelas a Y


def _band_runs(basis: Basis, cap: PileCap, bands: Sequence[Band], name: str, levels: Sequence[float]) -> list[BarRun]:
    """Las franjas que propone el STM del cabezal (D-201): una corrida por franja, recta u oblicua en planta (el Placement
    inclinado de D-167: barras x con pendiente; casi paralela a Y, barras y) o, si sus barras terminan antes por el contorno, una por
    cada largo, en el sitio de una de sus barras (D-222, bands.py), con el extremo y las capas de la franja, a la cota de su nivel en
    la pila (mat_stack, D-213), y el empalme por traslapo con la clase B (sin demanda por análisis en la corrida).
    levels, la cota de cada una."""
    runs = []
    for number, (band, z) in enumerate(zip(bands, levels, strict=True), start=1):
        spec = _spec(basis.bars, band.designation)
        clear = basis.profile.development.min_layer_spacing()
        bar = BarAnchorage(spec.diameter_mm, "straight", cb=cap.bottom_face_cover + spec.diameter_mm / 2, clear_cover=cap.cover,
                           clear_spacing=clear)
        lap = lap_splice(basis.profile, basis.materials, bar, (1.0, 0.5 if band.count > 1 else 1.0))
        hooks = bar_hooks(basis, spec.diameter_mm, band.bar_end)
        groups = band_groups(basis, cap, band, name)
        for part, (line, count) in enumerate(groups, start=1):
            group = f"franja {name} {number}" + (f" ({part})" if len(groups) > 1 else "")
            run = BarRun(group, band.designation, spec.diameter_mm, spec.mass_kg_m, count, math.dist(*line), hooks,
                         placement=_band_place(line, z))
            runs.append(replace(run, note=lap.message) if isinstance(lap, StructuredError)
                        else replace(run, lap=lap[0], note=class_note(lap[1], None)))
    return runs


def _band_place(line: tuple[tuple[float, float], tuple[float, float]], z: float) -> Placement:
    (x0, y0), (x1, y1) = line
    if abs(x1 - x0) * _BAND_STEEP > abs(y1 - y0):
        return Placement("x", ((y0 + y1) / 2,), z, (min(x0, x1), max(x0, x1)), slope=(y1 - y0) / (x1 - x0))
    return Placement("y", ((x0 + x1) / 2,), z, (min(y0, y1), max(y0, y1)))


def class_note(splice_class: str, ratio: float | None) -> str:
    """La nota de la cartilla: la clase y la razón As provisto / As requerido que la decide (D-129)."""
    if ratio is None:
        return f"empalme clase {splice_class}: {_CLASS_B_NOTE}"
    if math.isinf(ratio):
        return f"empalme clase {splice_class} (sin momento que traccione las barras)"
    return f"empalme clase {splice_class} (As/As req = {ratio:.2f})"


def column_labels(element: FootingBody | CombinedFooting) -> dict[str, str]:
    """El rótulo de cada columna en los grupos y las notas de la cartilla (D-162), por su id. Sin typology, el id de la
    columna (con una sola columna, el del elemento). En un elemento tipo, su posición ("1", "2", …): la cartilla del tipo
    vale para todos sus elementos, que tienen otras columnas; en la combinada, en orden a lo largo de la viga (x), el
    mismo con que el tipo se traslada a cada par (D-157), y en un cabezal, en el orden declarado."""
    if isinstance(element, CombinedFooting):
        ids = [column.id for column in sorted(element.columns, key=lambda column: column.x)]
    else:
        ids = [str(getattr(column, "id", element.id)) for column in element.all_columns]
    if element.typology is not None:
        return {column: str(position) for position, column in enumerate(ids, start=1)}
    return {ids[0]: element.id} if len(ids) == 1 and not isinstance(element, CombinedFooting) else {column: column for column in ids}


def _starter_run(basis: Basis, footing: FootingBody, column: CapColumn, item: Starter, name: str) -> BarRun:
    """Un grupo de barras que entra al cabezal con el STM (D-213), en su única ubicación. De las barras de la columna se
    despieza el arranque: el tramo en el cabezal, el pedestal y el empalme, como en los pasadores."""
    run = _dowel_run(basis, item, footing.h - item.foot, footing.pedestal_height, name)
    assert run is not None
    return replace(run, group=item.title, placement=Placement("z", (column.offset_x, column.offset_y), item.foot,
                                                              (item.foot, item.foot + run.length), item.line,
                                                              outward=item.leg == "outward", rise=item.rise))


def _dowel_run(basis: Basis, dowels: Dowels | Starter | None, embed: float, pedestal: float, column: str) -> BarRun | None:
    """Pasadores de una columna: tramo vertical (empotramiento hasta la malla inferior, pedestal y empalme a compresión)
    con el pie que declaran (D-134). Sin ubicación: la agrega _placed_dowels."""
    if dowels is None:
        return None
    spec = _spec(basis.bars, dowels.designation)
    materials = basis.materials
    lap = basis.profile.detailing.compression_lap_length(materials.fy, materials.fc, spec.diameter_mm)
    note = f"columna {column}: empotramiento {embed:.0f} mm + pedestal {pedestal:.0f} mm + empalme a compresión"
    if lap is None:
        return BarRun("pasadores", dowels.designation, spec.diameter_mm, spec.mass_kg_m, dowels.count, embed + pedestal,
                      (bar_hook(basis, spec.diameter_mm, dowels.end), None),
                      note=f"columna {column}: el perfil no define el empalme a compresión con este fy; sin la parte de la columna")
    return BarRun("pasadores", dowels.designation, spec.diameter_mm, spec.mass_kg_m, dowels.count, embed + pedestal + lap,
                  (bar_hook(basis, spec.diameter_mm, dowels.end), None), note=f"{note} {lap:.0f} mm")


def _placed_dowels(run: BarRun | None, column: Column | CombinedColumn, top_embed: tuple[float, float], cover: float) -> BarRun | None:
    """Los pasadores con su ubicación: el pie a embed bajo la cara superior top de la zapata (en la T, de la viga) y dos
    esquinas de la columna a un recubrimiento de sus caras (esquemático)."""
    if run is None:
        return None
    top, embed = top_embed
    centre = (column.offset_x, column.offset_y) if isinstance(column, Column) else (column.x, column.y)
    foot = top - embed
    return replace(run, placement=Placement("z", centre, foot, (foot, foot + run.length),
                                            (column.cx / 2 - cover, column.cy / 2 - cover)))


def _stations(stirrups: Stirrups | None, span: tuple[float, float], cover: float) -> tuple[float, ...]:
    """Las abscisas de los estribos a lo largo de span, desde el recubrimiento, a su separación."""
    if stirrups is None:
        return ()
    count = math.floor((span[1] - span[0] - 2 * cover) / stirrups.spacing + 1e-6) + 1
    return tuple(span[0] + cover + index * stirrups.spacing for index in range(count))


def _stirrup_runs(basis: Basis, stirrups: Stirrups | None, frame: tuple[float, float, float],
                  layout: tuple[tuple[float, ...], float, tuple[float, float]]) -> list[BarRun]:
    """Estribos cerrados de una viga de ancho × alto × recubrimiento, con el gancho de cierre que declaran (D-134): los de
    dos ramas anidados para las ramas que haya. layout = (abscisas, ordenada del centro, largo de la viga): todo el largo
    en la rectangular; en una planta trapezoidal o en T/L, los de un mismo ancho (D-167); en la T, centrados en el alma."""
    if stirrups is None:
        return []
    width, height, cover = frame
    stations, cross, span = layout
    spec = _spec(basis.bars, stirrups.designation)
    db = spec.diameter_mm
    detailing = basis.profile.detailing
    angle = end_angle(stirrups.end or "hook135")  # la zapata exige end en sus estribos (D-134)
    extension = detailing.stirrup_hook_extension(db, angle)
    if extension is None:
        return [BarRun("estribos", stirrups.designation, db, spec.mass_kg_m, 0, 0.0,
                       note=f"el perfil no define el gancho de {angle}° para esta barra")]
    hook = Hook(angle, detailing.stirrup_bend_diameter(db), extension)
    count = len(stations)
    outer_width, outer_height = width - 2 * cover, height - 2 * cover
    gap = (outer_width - db) / max(stirrups.legs - 1, 1)
    place = Placement("estribo", stations, cover, span, (0.0, cross))
    runs = []
    for pair in range(max(stirrups.legs // 2, 1)):
        closed = (outer_width - 2 * pair * gap, outer_height)
        runs.append(BarRun("estribos", stirrups.designation, db, spec.mass_kg_m, count, 0.0, (hook, hook), stirrup=closed,
                           note=f"{stirrups.legs} ramas c/{stirrups.spacing:.0f} mm", placement=place))
    if stirrups.legs % 2:  # la rama impar: un estribo de una rama del alto exterior, con los mismos ganchos (D-161)
        runs.append(BarRun("estribos de una rama", stirrups.designation, db, spec.mass_kg_m, count, outer_height,
                           (hook, hook), note=f"rama impar de los estribos de {stirrups.legs} ramas c/{stirrups.spacing:.0f} mm",
                           single_leg=True))
    return runs


Envelope = dict[str, tuple[float, float]]


def moment_envelope(moments: list[FaceMoments]) -> Envelope | None:
    """Por dirección de las barras, (mayor momento positivo, mayor negativo con signo positivo) en las caras de la
    columna en todos los casos, el de la verificación de flexión; None sin casos (D-129)."""
    if not moments:
        return None
    return {direction: (max((moment for case in moments for moment in case.moments[direction]), default=0.0),
                        max((-moment for case in moments for moment in case.moments[direction]), default=0.0))
            for direction in ("x", "y")}


def face_envelope(footing: Footing, soil: Soil) -> Envelope | None:
    """La envolvente de la zapata aislada; None sin casos mayorados en equilibrio (D-129)."""
    cases, failures = factored_cases(footing, soil)
    if failures:
        return None
    return moment_envelope([face_moments(footing, case) for case in cases])


Spans = Callable[[str, float], tuple[float, float] | None]


def _span_groups(row: BarRow, spans: Spans | None, length: float) -> list[tuple[BarRow, tuple[float, float] | None, float]]:
    """Las barras de una fila agrupadas por su tramo: una sola con el tramo centrado si no hay contorno recortado; con él
    (D-141), un grupo por cada largo distinto, de borde a borde del contorno."""
    if spans is None:
        return [(row, None, length)]
    groups: dict[tuple[float, float], list[float]] = {}
    for position in row.positions:
        span = spans(row.direction, position)
        if span is not None:
            groups.setdefault((round(span[0], 1), round(span[1], 1)), []).append(position)
    return [(replace(row, positions=tuple(positions), band_positions=()), span, span[1] - span[0]) for span, positions in groups.items()]


def footing_runs(basis: Basis, footing: FootingBody, envelope: Envelope | None, spans: Spans | None = None) -> list[BarRun]:
    """Zapata aislada (o cabezal, D-138): malla inferior, malla superior si la hay y pasadores, con la envolvente de los
    momentos de cara para la clase de los empalmes (D-129). spans da el tramo de cada barra en un cabezal con esquinas
    recortadas (D-141): las barras de largo distinto van en grupos aparte."""
    h, cover = footing.h, footing.cover
    runs = []
    for name, mat in (("inferior", footing.bottom), ("superior", footing.top)):
        if mat is None:
            continue
        for direction, row in mat_rows(footing, mat, basis.bars).items():
            bar_set = getattr(mat, direction)
            length = (footing.lx if direction == "x" else footing.ly) - 2 * cover
            spacing = min(bar_set.spacing, bar_set.band_spacing or bar_set.spacing)
            ratio = None
            if envelope is not None:
                moment = envelope[direction][0 if name == "inferior" else 1]
                ratio = splice_ratio(basis, (row.width, h, row.depth), row.area, moment)
            groups = _span_groups(row, spans, length)
            for number, (part, span, size) in enumerate(groups, start=1):
                label = f"malla {name} {direction}" + (f" ({number})" if len(groups) > 1 else "")
                run = _row_run(basis, part, (label, size, bar_hooks(basis, row.diameter, bar_set.end)),
                               (spacing, name == "inferior", (h, cover), ratio), span)
                if run is not None:
                    runs.append(run)
        if mat.bands and isinstance(footing, PileCap):
            bottom = name == "inferior"
            stack = mat_stack(mat, basis.bars, footing.bottom_face_cover if bottom else cover)
            runs += _band_runs(basis, footing, mat.bands, name, [z if bottom else h - z for z in stack.bands])
    if isinstance(footing, PileCap):  # la capa intermedia y la de los pilotes del STM (D-210, D-225)
        diameters = {spec.designation: spec.diameter_mm for spec in basis.bars}
        for face, layer in cap_layers(footing):
            runs += _band_runs(basis, footing, layer.bands, face, layer_levels(layer, face, diameters))
    rows = mat_rows(footing, footing.bottom, basis.bars)
    embed = h - footing.bottom_face_cover - rows["x"].diameter - rows["y"].diameter
    labels = column_labels(footing)
    for column in footing.all_columns:  # los pasadores de cada columna (D-143), con su rótulo (D-162)
        name = labels[str(getattr(column, "id", footing.id))]
        if isinstance(column, CapColumn) and column.starters:
            runs += [_starter_run(basis, footing, column, item, name) for item in column.starters]
            continue
        dowels = _placed_dowels(_dowel_run(basis, column.dowels, embed, footing.pedestal_height, name), column, (h, embed), cover)
        runs += [] if dowels is None else [dowels]
    return runs


class _CombinedRatios:
    """As provisto / As requerido por análisis de cada grupo de barras de la combinada rectangular (D-129), con las
    envolventes de la verificación: viga larga (Wood-Armer) para las barras x, franja de cada columna para su band, band
    superior o las barras y que pasen por ella, y |mxy| por metro para las barras y fuera de las franjas. Todo None (clase
    B) sin casos mayorados en equilibrio."""

    def __init__(self, basis: Basis, footing: CombinedFooting, soil: Soil, depth: float) -> None:
        self.basis, self.footing, self.depth = basis, footing, depth
        cases, failures = combined_factored_cases(footing, soil)
        self.valid = bool(cases) and not failures
        if not self.valid:
            return
        positive, negative = extreme_moments(footing, soil, cases)
        self.beam = (positive[0], negative[0])
        self.strips = [strip_envelope(footing, soil, (index, depth), cases) for index in range(len(footing.columns))]
        self.outside = outside_twist_envelope(footing, soil, depth, cases) * _PER_METRE

    def x(self, row: BarRow | None, bottom: bool) -> float | None:
        if not self.valid or row is None:
            return None
        return splice_ratio(self.basis, (self.footing.ly, self.footing.h, row.depth), row.area, self.beam[0 if bottom else 1])

    def strip(self, index: int, row: BarRow, bottom: bool) -> float | None:
        """La franja de la columna index con las barras de row que caen en ella."""
        if not self.valid:
            return None
        limits = strip_limits(self.footing, self.footing.columns[index], self.depth)
        provided = len(positions_within(row, limits)) * row.bar_area
        if provided <= 0:
            return math.inf
        section = (limits[1] - limits[0], self.footing.h, row.depth)
        return splice_ratio(self.basis, section, provided, self.strips[index][0 if bottom else 1])

    def y(self, row: BarRow, spacing: float, bottom: bool, banded: list[bool]) -> float | None:
        """Las barras y de la malla (o las superiores y): fuera de las franjas, |mxy| por metro; y en las franjas de las
        columnas sin band propio de esa cara (banded), la envolvente de la franja. Gobierna la menor razón."""
        if not self.valid:
            return None
        per_metre = row.bar_area * _PER_METRE / spacing
        ratios = [splice_ratio(self.basis, (_PER_METRE, self.footing.h, row.depth), per_metre, self.outside)]
        ratios += [self.strip(index, row, bottom) or math.inf for index, own in enumerate(banded) if not own]
        return min(ratios)


def _plan_stirrup_runs(basis: Basis, footing: CombinedFooting) -> list[BarRun]:
    """Estribos de una planta trapezoidal o en T/L (D-167, decisión del usuario): cada estribo cerrado mide el ancho local
    en su abscisa, con las ramas declaradas repartidas en él; los de la misma medida van juntos y cada medida distinta es
    una marca aparte, porque se piden y se arman distinto."""
    span = footing.x_range
    groups: dict[tuple[float, float], list[float]] = {}
    for x in _stations(footing.stirrups, span, footing.cover):
        low, high = footing.across(x)
        groups.setdefault((round(high - low, 1), round((low + high) / 2, 1)), []).append(x)
    runs = []
    for (width, centre), stations in groups.items():
        runs += _stirrup_runs(basis, footing.stirrups, (width, footing.h, footing.cover), (tuple(stations), centre, span))
    return runs


def _plan_skin_runs(basis: Basis, footing: CombinedFooting, rows: tuple[BarRow, BarRow | None]) -> list[BarRun]:
    """Refuerzo superficial de una planta trapezoidal o en T/L (D-167, decisión del usuario): en cada nivel, una barra por
    cada cara larga (los lados no transversales del contorno), con su largo real menos el recubrimiento de cada extremo;
    en el trapecio va inclinada, paralela al lado oblicuo. Las caras cortas de los escalones no llevan piel."""
    assert footing.skin is not None
    spec = _spec(basis.bars, footing.skin.designation)
    depths = [layer.depth for layer in skin_layers(footing, rows, basis.bars)]
    hooks = bar_hooks(basis, spec.diameter_mm, footing.skin.end)
    outline, cover = footing.outline, footing.cover
    inset = cover + stirrup_diameter(footing, basis.bars) + spec.diameter_mm / 2  # por dentro del estribo, como en la rectangular
    runs = []
    for (x1, y1), (x2, y2) in zip(outline, (*outline[1:], outline[0]), strict=True):
        if x1 == x2:
            continue  # cara transversal (extremo o escalón): la planta las declara exactas
        edge = math.hypot(x2 - x1, y2 - y1)
        length = edge - 2 * cover
        low, high = sorted((x1, x2))
        # La barra corrida hacia adentro (contorno antihorario: la normal izquierda), con su pendiente en planta.
        middle = (y1 + y2) / 2 + inset * (x2 - x1) / edge
        slope = (y2 - y1) / (x2 - x1)
        for depth in depths:  # una corrida por nivel, para el dibujo; la cartilla las reúne por largo
            runs.append(BarRun(SKIN, spec.designation, spec.diameter_mm, spec.mass_kg_m, 1, length, hooks,
                               note=f"{len(depths)} niveles en cada cara lateral",
                               placement=Placement("x", (middle,), footing.h - depth, (low + cover, high - cover), slope=slope)))
    return runs


def plan_chords(footing: CombinedFooting, direction: str, position: float) -> list[tuple[float, float]]:
    """Los tramos de una barra x (en y = position) o y (en x = position) dentro de una planta trapezoidal o en T/L, de
    borde a borde menos el recubrimiento a lo largo de la barra, como en el cabezal con esquinas recortadas (D-141,
    D-164). En una planta con dos tramos anchos la barra que cruza el angosto queda en dos."""
    outline = footing.outline
    along, across = (0, 1) if direction == "x" else (1, 0)
    crossings = sorted(a[along] + (b[along] - a[along]) * (position - a[across]) / (b[across] - a[across])
                       for a, b in zip(outline, (*outline[1:], outline[0]), strict=True)
                       if a[across] != b[across] and min(a[across], b[across]) <= position < max(a[across], b[across]))
    cover = footing.cover
    return [(low + cover, high - cover) for low, high in zip(crossings[::2], crossings[1::2], strict=False) if high - low > 2 * cover]


def _plan_runs(basis: Basis, footing: CombinedFooting, row: BarRow, given: tuple[str, float, tuple[Hook | None, Hook | None]],
               anchorage: tuple[float, bool, tuple[float, float], float | None]) -> list[BarRun]:
    """Las barras de una fila: en el rectángulo, una corrida centrada; en una planta trapezoidal o en T/L (D-164), una por
    cada tramo distinto (cada longitud, su marca), numeradas en el grupo."""
    if footing.plan is None:
        run = _row_run(basis, row, given, anchorage)
        return [] if run is None else [run]
    groups: dict[tuple[float, float], list[float]] = {}
    for position in row.positions:
        for span in plan_chords(footing, row.direction, position):
            groups.setdefault((round(span[0], 1), round(span[1], 1)), []).append(position)
    label, _, hooks = given
    runs = []
    for number, (span, positions) in enumerate(sorted(groups.items(), key=lambda item: (item[0][1] - item[0][0], item[0])), start=1):
        part = replace(row, positions=tuple(positions), band_positions=())
        name = label + (f" ({number})" if len(groups) > 1 else "")
        run = _row_run(basis, part, (name, span[1] - span[0], hooks), anchorage, span)
        runs += [] if run is None else [run]
    return runs


def combined_runs(basis: Basis, footing: CombinedFooting, soil: Soil) -> list[BarRun]:
    """Zapata combinada rectangular o T invertida: mallas, band y band superior, barras superiores, piel o capas de la
    viga, estribos y pasadores."""
    if footing.beam is not None:
        return _t_runs(basis, footing, soil)
    h, cover, bars = footing.h, footing.cover, basis.bars
    along, across = footing.lx - 2 * cover, footing.ly - 2 * cover
    bottom, tops = mat_rows(footing, footing.bottom, bars), top_rows(footing, bars)
    ratios = _CombinedRatios(basis, footing, soil, bottom["y"].depth)
    geometry = (h, cover)
    labels = column_labels(footing)
    runs: list[BarRun | None] = [
        *_plan_runs(basis, footing, bottom["x"], ("malla inferior x", along, bar_hooks(basis, bottom["x"].diameter, footing.bottom.x.end)),
                    (footing.bottom.x.spacing, True, geometry, ratios.x(bottom["x"], True))),
    ]
    mesh_y = transverse_bottom(footing, bottom["y"])
    runs += _plan_runs(basis, footing, mesh_y, ("malla inferior y", across, bar_hooks(basis, bottom["y"].diameter, footing.bottom.y.end)),
                       (footing.bottom.y.spacing, True, geometry,
                        ratios.y(bottom["y"], footing.bottom.y.spacing, True, [c.band is not None for c in footing.columns])))
    for index, column in enumerate(footing.columns):
        band = band_row(footing, column, bottom["y"], basis)
        if band is not None and column.band is not None:
            runs += _plan_runs(basis, footing, band, (f"band columna {labels[column.id]}", across,
                                                      bar_hooks(basis, band.diameter, column.band.end)),
                               (column.band.spacing, True, geometry, ratios.strip(index, band, True)))
    if footing.top is not None:
        if "x" in tops and footing.top.x is not None:
            runs += _plan_runs(basis, footing, tops["x"], ("barras superiores x", along,
                                                           bar_hooks(basis, tops["x"].diameter, footing.top.x.end)),
                               (footing.top.x.spacing, False, geometry, ratios.x(tops["x"], False)))
        across_top = transverse_top(footing, tops.get("y"), bottom["y"].depth)
        if across_top is not None and footing.top.y is not None:
            banded = [c.band_top is not None for c in footing.columns]
            runs += _plan_runs(basis, footing, across_top, ("barras superiores y", across,
                                                            bar_hooks(basis, across_top.diameter, footing.top.y.end)),
                               (footing.top.y.spacing, False, geometry, ratios.y(tops["y"], footing.top.y.spacing, False, banded)))
    for index, column in enumerate(footing.columns):
        band_top = band_top_row(footing, column, bottom["y"].depth, bars)
        if band_top is not None and column.band_top is not None:
            runs += _plan_runs(basis, footing, band_top, (f"band superior columna {labels[column.id]}", across,
                                                          bar_hooks(basis, band_top.diameter, column.band_top.end)),
                               (column.band_top.spacing, False, geometry, ratios.strip(index, band_top, False)))
    if footing.skin is not None and footing.plan is not None:  # la piel por cada cara larga, inclinada en el trapecio (D-167)
        runs += _plan_skin_runs(basis, footing, (bottom["x"], tops.get("x")))
    elif footing.skin is not None:
        section, layout = beam_member(footing, (bottom["x"], tops.get("x")), bars)
        skin = [bar for bar in placed_bars(layout, section, bars) if bar.role == "skin"]
        depths = sorted({round(bar.depth, 1) for bar in skin})
        spec = _spec(bars, footing.skin.designation)
        for depth in depths:  # una corrida por nivel, para el dibujo; la cartilla las reúne en una marca
            ys = tuple(bar.x - footing.ly / 2 for bar in skin if round(bar.depth, 1) == depth)
            runs.append(BarRun(SKIN, spec.designation, spec.diameter_mm, spec.mass_kg_m, len(ys), along,
                               bar_hooks(basis, spec.diameter_mm, footing.skin.end), note=f"{len(depths)} niveles en cada cara lateral",
                               placement=Placement("x", ys, h - depth, (-along / 2, along / 2))))
    whole = (-footing.lx / 2, footing.lx / 2)
    runs += (_stirrup_runs(basis, footing.stirrups, (footing.ly, h, cover), (_stations(footing.stirrups, whole, cover), 0.0, whole))
             if footing.plan is None else _plan_stirrup_runs(basis, footing))
    embed = h - cover - bottom["x"].diameter - bottom["y"].diameter
    runs += [_placed_dowels(_dowel_run(basis, column.dowels, embed, footing.pedestal_height, labels[column.id]), column,
                            (h, embed), cover) for column in footing.columns]
    return [run for run in runs if run is not None]


def _layer_run(basis: Basis, bar: tuple[str, RebarSpec, int, tuple[Hook | None, Hook | None]],
               layer: tuple[list[float], float, float, float], given: tuple[float, float | None]) -> BarRun:
    """Las barras de una capa de la viga de la T con su empalme: layer = (posiciones x, profundidad desde la cara
    superior, alto de la viga, recubrimiento libre con el estribo); given = (largo, As provisto / As requerido o None)."""
    name, spec, count, hooks = bar
    xs, depth, height, clear = layer
    length, ratio = given
    db = spec.diameter_mm
    gaps = [b - a for a, b in zip(xs, xs[1:], strict=False)]
    spacing = min(gaps) if gaps else 2 * (clear + db / 2)
    anchorage = BarAnchorage(db, "straight", cb=min(clear + db / 2, spacing / 2), concrete_below=height - depth,
                             clear_cover=clear, clear_spacing=spacing - db)
    lap = lap_splice(basis.profile, basis.materials, anchorage, (1.0 if ratio is None else ratio, 0.5 if count > 1 else 1.0))
    if isinstance(lap, StructuredError):
        return BarRun(name, spec.designation, db, spec.mass_kg_m, count, length, hooks, note=lap.message)
    return BarRun(name, spec.designation, db, spec.mass_kg_m, count, length, hooks, lap[0], note=class_note(lap[1], ratio))


def _t_beam_ratios(basis: Basis, footing: CombinedFooting, flexure: list[tuple[float, float]],
                   moments: tuple[float, float] | None) -> tuple[float | None, float | None]:
    """As provisto / As requerido de las barras inferiores y superiores de la viga de la T (D-129): flexure = (profundidad
    desde la cara superior, área) de cada barra de flexión; las de la mitad inferior traccionadas por el momento positivo
    y las de la superior por el negativo, con su centroide, en la sección rectangular del alma (con el momento negativo
    el ala comprimida es más ancha: del lado conservador). moments = (positivo, negativo) de la viga, o None."""
    beam = footing.beam
    assert beam is not None
    if moments is None:
        return None, None
    ratios: list[float | None] = []
    for lower, moment in ((True, moments[0]), (False, moments[1])):
        own = [(depth, area) for depth, area in flexure if (depth > beam.height / 2) == lower]
        area = sum(item[1] for item in own)
        if area <= 0:
            ratios.append(None)
            continue
        centroid = sum(depth * part for depth, part in own) / area
        depth = centroid if lower else beam.height - centroid
        ratios.append(splice_ratio(basis, (beam.width, beam.height, depth), area, moment))
    return ratios[0], ratios[1]


def _t_runs(basis: Basis, footing: CombinedFooting, soil: Soil) -> list[BarRun]:
    """T invertida: capas de la viga (barras longitudinales), estribos, malla de la zarpa (las barras x fuera del ancho
    que cubre la capa inferior de la viga), malla superior de la zarpa si la hay y pasadores anclados en la viga."""
    beam = footing.beam
    assert beam is not None
    h, cover, bars = footing.h, footing.cover, basis.bars
    along, across = footing.lx - 2 * cover, footing.ly - 2 * cover
    section = Section(bw=beam.width, h=beam.height, cover=cover)
    # La capa inferior declarada solo con sus barras se reparte en el ancho cubierto, como en el cálculo (D-114, D-167).
    layers = tuple(spread_bottom_layer(basis.profile, footing, bars) if layer is beam.bottom_layer else layer for layer in beam.layers)
    placed = placed_bars(ReinforcementLayout(layers=layers, stirrups=beam.stirrups), section, bars)
    rows = mat_rows(footing, footing.bottom, bars)
    cases, failures = combined_factored_cases(footing, soil)
    valid = bool(cases) and not failures
    beam_moments = flanges = None
    if valid:
        positive, negative = extreme_moments(footing, soil, cases)
        beam_moments = (positive[0], negative[0])
        flanges = flange_envelope(footing, rows["y"].depth, cases)
    flexure = [(bar.depth, _spec(bars, bar.designation).area_mm2) for bar in placed if bar.role == "flexure"]
    lower_ratio, upper_ratio = _t_beam_ratios(basis, footing, flexure, beam_moments)
    groups: dict[tuple[str, float, str], list[float]] = {}
    for bar in placed:
        groups.setdefault((bar.role, round(bar.depth, 1), bar.designation), []).append(bar.x)
    stirrup = 0.0 if beam.stirrups is None else _spec(bars, beam.stirrups.designation).diameter_mm
    beam_span = footing.x_range  # el alma va de borde a borde (D-167)
    runs: list[BarRun | None] = []
    ends = {round(layer.depth, 1): layer.end or "straight" for layer in beam.layers}  # la T exige end en cada capa (D-134)
    for (role, depth, designation), xs in groups.items():
        spec = _spec(bars, designation)
        name = f"{SKIN} de la viga" if role == "skin" else f"viga, capa a {depth:.0f} mm"
        hooks = bar_hooks(basis, spec.diameter_mm, ends[min(ends, key=lambda own: abs(own - depth))])
        ratio = (lower_ratio if depth > beam.height / 2 else upper_ratio) if role == "flexure" else None
        run = _layer_run(basis, (name, spec, len(xs), hooks), (sorted(xs), depth, beam.height, cover + stirrup), (along, ratio))
        ys = tuple(x - beam.width / 2 + footing.web_axis for x in sorted(xs))  # desde el centroide (D-167)
        runs.append(replace(run, placement=Placement("x", ys, beam.height - depth, (beam_span[0] + cover, beam_span[1] - cover))))
    runs += _stirrup_runs(basis, beam.stirrups, (beam.width, beam.height, cover),
                          (_stations(beam.stirrups, beam_span, cover), footing.web_axis, beam_span))
    half = covered_width(basis.profile, footing) / 2
    outside = BarRow(**{**rows["x"].__dict__,
                        "positions": tuple(y for y in rows["x"].positions if abs(y - footing.web_axis) > half + 1e-6)})
    geometry = (h, cover)

    def flange_ratio(row: BarRow, spacing: float, bottom: bool) -> float | None:
        if flanges is None:
            return None
        per_metre = row.bar_area * _PER_METRE / spacing
        moment = flanges[0 if bottom else 1] * _PER_METRE
        return splice_ratio(basis, (_PER_METRE, h, row.depth), per_metre, moment)

    # En una planta trapezoidal o en T/L, cada barra de la zarpa de borde a borde (D-164, D-167).
    runs += _plan_runs(basis, footing, outside,
                       ("zarpa, malla inferior x", along, bar_hooks(basis, outside.diameter, footing.bottom.x.end)),
                       (footing.bottom.x.spacing, True, geometry, None))
    runs += _plan_runs(basis, footing, rows["y"], ("zarpa, malla inferior y (aletas)", across,
                                                   bar_hooks(basis, rows["y"].diameter, footing.bottom.y.end)),
                       (footing.bottom.y.spacing, True, geometry, flange_ratio(rows["y"], footing.bottom.y.spacing, True)))
    if footing.top is not None:
        for direction, row in top_rows(footing, bars).items():
            bar_set = getattr(footing.top, direction)
            length = along if direction == "x" else across
            ratio = flange_ratio(row, bar_set.spacing, False) if direction == "y" else None
            hooks = bar_hooks(basis, row.diameter, bar_set.end)
            runs += _plan_runs(basis, footing, row, (f"zarpa, malla superior {direction}", length, hooks),
                               (bar_set.spacing, False, geometry, ratio))
    embed = footing.total_height - cover - rows["y"].diameter
    labels = column_labels(footing)
    runs += [_placed_dowels(_dowel_run(basis, column.dowels, embed, footing.pedestal_height, labels[column.id]), column,
                            (footing.total_height, embed), cover) for column in footing.columns]
    return [run for run in runs if run is not None]
