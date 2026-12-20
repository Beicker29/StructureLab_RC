"""Diseño de la zapata combinada (D-107, D-136): las opciones de barras de cada grupo, la clasificación de cada falla por
grupo y el refuerzo más liviano que aprueba la verificación con una geometría."""

import math
from collections.abc import Callable
from dataclasses import replace
from typing import Any

from structurelab_rc.design.bars import Spread, bar_count, bar_options
from structurelab_rc.design.footing.combined.geometry import (
    _COLUMN,
    _DOWEL_COUNTS,
    _DOWELS_MIN,
    _MM3_PER_M3,
    _ROUNDS,
    _SCALED,
    _SKIN_MIN_SPACING,
    _SOIL,
    _STIRRUP_CHECKS,
    _THICKNESS,
    FOOTING_ID,
    Cases,
    CombinedSolution,
    Context,
    Geometry,
    Group,
    _beam_data,
    _footing,
    _footing_data,
    _placeholder,
    _stirrup_diameter,
    bottom_layer,
    cost_basis,
    covered,
    placement_loads,
    property_gaps,
)
from structurelab_rc.design.footing.typologies import design_outputs, soil_input
from structurelab_rc.design.stirrups import StirrupFrame, stirrup_options
from structurelab_rc.detailing.schedule import schedule
from structurelab_rc.domain.beam.deep import CURTAINS as DEEP_CURTAINS
from structurelab_rc.domain.beam.deep import LONGITUDINAL as DEEP_LONGITUDINAL
from structurelab_rc.domain.beam.deep import SECTION as DEEP_SECTION
from structurelab_rc.domain.beam.deep import SPACING as DEEP_SPACING
from structurelab_rc.domain.beam.deep import TRANSVERSE as DEEP_TRANSVERSE
from structurelab_rc.domain.beam.flexure import SKIN
from structurelab_rc.domain.beam.shear import SECTION as SHEAR_SECTION
from structurelab_rc.domain.beam.shear import SPACING as SHEAR_SPACING
from structurelab_rc.domain.beam.torsion import DETAILING as TORSION_DETAILING
from structurelab_rc.domain.beam.torsion import LONGITUDINAL as TORSION_LONGITUDINAL
from structurelab_rc.domain.beam.torsion import SECTION as TORSION_SECTION
from structurelab_rc.domain.beam.torsion import TRANSVERSE as TORSION_TRANSVERSE
from structurelab_rc.domain.check import Check
from structurelab_rc.domain.flexure_strength import RectangularSection, required_area, service_steel_stress
from structurelab_rc.domain.footing.base import column_vertical
from structurelab_rc.domain.footing.checks import combined_footing_checks
from structurelab_rc.domain.footing.combined_beam import SPACING as LONG_SPACING
from structurelab_rc.domain.footing.combined_beam import beam_member, extreme_moments
from structurelab_rc.domain.footing.combined_columns import (
    PLATE_PLAIN,
    PLATE_SHEAR,
    band_row,
    band_top_row,
    outside_twist,
    strip_demands,
    strip_limits,
    strip_moments,
    strip_twist,
    transverse_bottom,
    transverse_top,
)
from structurelab_rc.domain.footing.detailing import combined_runs
from structurelab_rc.domain.footing.inverted_t import DEPTH as T_DEPTH
from structurelab_rc.domain.footing.inverted_t import DEVELOPMENT as T_DEVELOPMENT
from structurelab_rc.domain.footing.inverted_t import DEVELOPMENT_TOP as T_DEVELOPMENT_TOP
from structurelab_rc.domain.footing.inverted_t import FLEXURE as T_FLEXURE
from structurelab_rc.domain.footing.inverted_t import FLEXURE_TOP as T_FLEXURE_TOP
from structurelab_rc.domain.footing.inverted_t import MINIMUM as T_MINIMUM
from structurelab_rc.domain.footing.inverted_t import PLAIN as T_PLAIN
from structurelab_rc.domain.footing.inverted_t import SHEAR as T_SHEAR
from structurelab_rc.domain.footing.inverted_t import SPACING as T_SPACING
from structurelab_rc.domain.footing.inverted_t import STRAIN as T_STRAIN
from structurelab_rc.domain.footing.inverted_t import TENSION_FLANGE as T_TENSION_FLANGE
from structurelab_rc.domain.footing.inverted_t import Flanges
from structurelab_rc.domain.footing.loads import combined_factored_cases, combined_service_cases
from structurelab_rc.domain.footing.mesh import mat_rows, top_rows
from structurelab_rc.domain.status import Status
from structurelab_rc.domain.validation import validate_project
from structurelab_rc.mechanics.flexure import CompressionStrip, SteelLayer
from structurelab_rc.model.combined import CombinedFooting
from structurelab_rc.model.footing import Soil
from structurelab_rc.model.layout import public
from structurelab_rc.model.project import Materials, Project


def _options(raw: list[tuple[float, dict[str, Any]]], ctx: Context, spread: Spread) -> list[dict[str, Any]]:
    """Las opciones de bar_options con lo que las restricciones comparan: área total, diámetro, luz libre, separación y
    la distancia de la barra extrema a la esquina (con el recubrimiento de spread; _cornered la corrige)."""
    options = []
    for _, bar_set in raw:
        spec = ctx.spec(bar_set["designation"])
        count = bar_count(spread, spec.diameter_mm, bar_set["spacing"])
        options.append({**bar_set, "_area": count * spec.area_mm2, "_diameter": spec.diameter_mm,
                        "_clear": bar_set["spacing"] - spec.diameter_mm, "_spacing": bar_set["spacing"],
                        "_per_m": spec.area_mm2 / bar_set["spacing"]})
    return _cornered(options, spread.width, spread.cover)

def _cornered(options: list[dict[str, Any]], width: float, inset: float) -> list[dict[str, Any]]:
    """_corner de cada opción: lo que queda entre la barra extrema y la posición de esquina con las barras centradas a su
    separación en width − 2·inset − db, como las coloca domain/footing/mesh (inset: recubrimiento y estribo lateral)."""
    for option in options:
        span = width - 2 * inset - option["_diameter"]
        count = math.floor(span / option["_spacing"] + 1e-6) if span > 0 else 0
        option["_corner"] = max(span - count * option["_spacing"], 0.0) / 2
    return options

def _bar_group(given: tuple[Context, Materials], spread: Spread, depth_of: Callable[[float], float],
               moments: tuple[float, float], compression: float | None = None) -> list[dict[str, Any]]:
    """Opciones de un grupo de barras que ya cumplen los límites del perfil que la verificación revisa en él: el acero
    mínimo de losa en todo el grupo y, si hay momento (viga larga y franjas, revisadas como vigas, D-081 y D-082), el
    As,min de vigas (con la excepción de 4/3 solo si se declara, D-123; con el ancho del alma) y la separación de
    control de fisuración con el recubrimiento, que topa la separación. moments = (Mu, Ms): el mayor mayorado y el mayor
    de servicio del grupo; con Ms el tope usa el fs del As requerido del grupo (D-174), el mayor que puede tener una
    opción, que lleva al menos ese acero; sin él, 2/3·fy. compression es el ancho a compresión de la T, si difiere del de
    reparto (D-113)."""
    ctx, materials = given
    profile = ctx.profile
    moment, service = moments
    specs = [ctx.spec(designation) for designation in ctx.design.bars]
    minimum = profile.footing.min_reinforcement_ratio(materials.fy) * spread.width * spread.h
    if moment > 0:
        depth = depth_of(specs[0].diameter_mm)
        web = min(spread.width, compression or spread.width)
        section = RectangularSection(compression or spread.width, spread.h)
        needed = required_area(profile, materials, section, depth, moment) or 0.0
        beam = profile.flexure.min_flexural_reinforcement(materials.fc, materials.fy, web, depth)
        if ctx.design.min_steel_exception:  # D-123: la excepción de 4/3 del As requerido, si se declara
            beam = profile.flexure.effective_min_reinforcement(beam, needed)
        minimum = max(minimum, beam)
        own = service if ctx.crack_basis == "service" else 0.0
        crack = _crack_spacing(given, (section.width, spread.h), (depth, max(needed, minimum)), own)
        spread = replace(spread, max_spacing=min(spread.max_spacing, math.floor(crack / spread.step) * spread.step))
    if compression is not None:  # el As requerido se calcula con el ancho de compresión, no con el de reparto
        return _options(_compressed_options(given, spread, depth_of, (moment, minimum, compression)), ctx, spread)
    return _options(bar_options((profile, materials, specs), spread, depth_of, (moment, minimum)), ctx, spread)

def _crack_spacing(given: tuple[Context, Materials], section: tuple[float, float], layer: tuple[float, float], service: float) -> float:
    """La separación de control de fisuración de un grupo (D-174): con su momento de servicio, el fs de la sección
    rectangular fisurada (ancho a compresión × h) con layer = (d, As); sin él, 2/3·fy. Con el recubrimiento del diseño."""
    ctx, materials = given
    fs = None
    if service > 0:
        width, h = section
        fs = service_steel_stress(ctx.profile, materials.fc, service, ((CompressionStrip(width, 0.0, h),), (SteelLayer(*layer),)))
    return ctx.profile.flexure.crack_control_spacing(materials.fy, ctx.design.cover, fs)

def _compressed_options(given: tuple[Context, Materials], spread: Spread, depth_of: Callable[[float], float],
                        demand: tuple[float, float, float]) -> list[tuple[float, dict[str, Any]]]:
    """bar_options con el As requerido de la sección de ancho compression y las barras repartidas en spread.width;
    demand es (Mu, As mínimo, ancho a compresión)."""
    ctx, materials = given
    profile = ctx.profile
    specs = [ctx.spec(designation) for designation in ctx.design.bars]
    moment, minimum, compression = demand
    options: list[tuple[float, dict[str, Any]]] = []
    for spec in specs:
        needed = required_area(profile, materials, RectangularSection(compression, spread.h), depth_of(spec.diameter_mm), moment)
        if needed is None:
            continue
        options += bar_options((profile, materials, [spec]), spread, depth_of, (0.0, max(needed, minimum)))
    return sorted(options, key=lambda option: option[0])

def _strip_moments(ctx: Context, footing: CombinedFooting, cases: Cases, depth: float) -> list[list[float]]:
    """Los momentos de diseño de la franja de cada columna en todos los casos (D-082, D-095), con la altura efectiva dada:
    los de Wood-Armer con la torsión de placa (D-118)."""
    soil = ctx.project.soil
    result = []
    for index, column in enumerate(footing.columns):
        moments = []
        limits = strip_limits(footing, column, depth)
        for pressure, loads in cases:
            force = column_vertical(footing, soil, column, loads[index])
            twist = strip_twist(footing, soil, (pressure, loads), limits)
            for _, moment, _, _ in strip_demands(footing, pressure, column, (force, depth))[0]:
                moments += strip_moments(moment, limits[1] - limits[0], twist)
        result.append(moments)
    return result

def _plate_moments(ctx: Context, footing: CombinedFooting, cases: Cases, given: tuple[float, float]) -> dict[str, float]:
    """Los mayores momentos de los grupos de la combinada rectangular en los casos dados (mayorados o de servicio): los de
    la viga larga (Wood-Armer), los de las franjas de cada columna y los de la torsión de placa fuera de ellas por el
    largo; given = (d de las barras y, largo). Sin casos, ceros."""
    depth, length = given
    positive, negative = extreme_moments(footing, ctx.project.soil, cases)
    twist = _outside_twist(ctx, footing, cases, depth) * length  # torsión de placa fuera de las franjas (D-118)
    strips = _strip_moments(ctx, footing, cases, depth)
    result = {"bottom_x": positive[0], "top_x": negative[0], "bottom_y": twist}
    for column, moments in zip(footing.columns, strips, strict=True):
        result[f"band:{column.id}"] = max(max(moments, default=0.0), 0.0)
        result[f"band_top:{column.id}"] = max(-min(moments, default=0.0), 0.0)
    negative_strip = max((-min(moments, default=0.0) for moments in strips), default=0.0)
    result["top_y"] = max(negative_strip, twist, 0.0)
    return result

def _outside_twist(ctx: Context, footing: CombinedFooting, cases: Cases, depth: float) -> float:
    """El mayor |mxy| fuera de las franjas en todos los casos (N·mm/mm, D-118): el momento por unidad de largo de las
    barras y inferiores y superiores allí."""
    zones = [strip_limits(footing, column, depth) for column in footing.columns]
    return max((outside_twist(footing, ctx.project.soil, given, zones)[1] for given in cases), default=0.0)

def _t_groups(ctx: Context, fc: float, geometry: Geometry) -> dict[str, Group] | None:
    """Los grupos de la T invertida (D-113): capas inferior (en el ancho cubierto, con el alma a compresión) y superior
    (en el alma, con el ala a compresión) de la viga, barras x de la zarpa fuera del ancho cubierto, barras y de las
    aletas (con su mayor momento por unidad de largo), piel, estribos y pasadores."""
    assert geometry.beam is not None
    footing = _footing(ctx, geometry, _placeholder(ctx))
    if footing is None:
        return None
    design, profile = ctx.design, ctx.profile
    materials = ctx.materials(fc)
    soil = ctx.project.soil
    cases, failures = combined_factored_cases(footing, soil)
    if failures:
        return None
    web, height = geometry.beam
    h, cover, step = geometry.h, design.cover, design.spacing_step
    long_spacing = math.floor(profile.footing.combined_max_bar_spacing(h) / step) * step
    slab_spacing = math.floor(profile.footing.max_bar_spacing(h) / step) * step
    first = ctx.spec(design.bars[0]).diameter_mm
    stirrup = _stirrup_diameter(ctx)
    width = covered(ctx, geometry)
    factored = _t_moments(footing, soil, cases, (h - cover - first / 2, geometry.length))
    service = _t_moments(footing, soil, combined_service_cases(footing, soil), (h - cover - first / 2, geometry.length))

    def moments(name: str) -> tuple[float, float]:
        return factored[name], service[name]

    top = Spread(web, height, cover + stirrup, step, long_spacing)
    bottom = Spread(width, height, cover if width >= geometry.width else 0.0, step, long_spacing)
    groups = {
        "top_x": Group(_bar_group((ctx, materials), top, lambda db: height - cover - stirrup - db / 2, moments("top_x"), width)),
        "bottom_x": Group(_placed(ctx, geometry, _bar_group((ctx, materials), bottom, lambda db: height - cover - first - db / 2,
                                                            moments("bottom_x"), web), first)),
        "mat_x": Group(_bar_group((ctx, materials), Spread(geometry.width, h, cover, step, long_spacing),
                                  lambda db: h - cover - first - db / 2, (0.0, 0.0))),
        "bottom_y": Group(_bar_group((ctx, materials), Spread(geometry.length, h, cover, step, slab_spacing),
                                     lambda db: h - cover - db / 2, moments("bottom_y"))),
        # Malla superior de la zarpa (D-114): las barras y que toman el momento negativo de las aletas, solo si el concreto
        # simple no alcanza o no se permite (D-072); d desde la cara inferior.
        "top_y": Group(_bar_group((ctx, materials), Spread(geometry.length, h, cover, step, slab_spacing),
                                  lambda db: h - cover - db / 2, moments("top_y")), optional=True),
        "skin": Group(_skin_options(ctx, height), optional=height <= profile.flexure.skin_reinforcement_depth()),
    }
    for column in footing.columns:
        groups[f"dowels:{column.id}"] = Group(_dowel_options(ctx, column.cx * column.cy))
    if design.stirrup_bars:
        along_max = profile.shear.max_spacing(0.0, materials.fc, web, height - cover - first)
        frame = StirrupFrame(web, height, cover, step, along_max)
        groups["stirrups"] = Group(stirrup_options([ctx.spec(name) for name in design.stirrup_bars], frame), optional=True)
    return groups

def _t_moments(footing: CombinedFooting, soil: Soil, cases: Cases, given: tuple[float, float]) -> dict[str, float]:
    """Los mayores momentos de los grupos de la T invertida en los casos dados (mayorados o de servicio): los de la viga
    (inferiores y superiores) y los de las aletas por su largo; given = (d de las aletas, largo). Sin casos, ceros."""
    depth, length = given
    positive, negative = extreme_moments(footing, soil, cases)
    flange = max((Flanges(footing, pressure, depth).governing("moment")[1] for pressure, _ in cases), default=0.0)
    hogging = max((Flanges(footing, pressure, depth).governing("negative")[1] for pressure, _ in cases), default=0.0)
    return {"top_x": negative[0], "bottom_x": positive[0], "bottom_y": max(flange, 0.0) * length,
            "top_y": max(hogging, 0.0) * length}

def _placed(ctx: Context, geometry: Geometry, options: list[dict[str, Any]], aleta_db: float) -> list[dict[str, Any]]:
    """Las opciones de la capa inferior de la T con el área y el peso de las barras que de verdad coloca bottom_layer
    (en el alma por dentro del estribo y en el ala), para que las fallas descarten con el área real."""
    placed = []
    for option in options:
        spec = ctx.spec(option["designation"])
        count = len(bottom_layer(ctx, geometry, option, aleta_db)[1])
        placed.append({**option, "_area": count * spec.area_mm2, "_mass": count * spec.mass_kg_m})
    assert geometry.beam is not None  # las esquinas de torsión son las del alma, por dentro del estribo
    _cornered(placed, geometry.beam[0], ctx.design.cover + _stirrup_diameter(ctx))
    return sorted(placed, key=lambda option: option["_mass"])

def _groups(ctx: Context, fc: float, geometry: Geometry) -> dict[str, Group] | None:
    """Los grupos de refuerzo con sus opciones para la geometría, a partir de los momentos de la viga larga y de las
    franjas con un refuerzo provisional (no dependen de él, salvo la altura efectiva de las franjas)."""
    if geometry.beam is not None:
        return _t_groups(ctx, fc, geometry)
    footing = _footing(ctx, geometry, _placeholder(ctx))
    if footing is None:
        return None
    design, profile = ctx.design, ctx.profile
    materials = ctx.materials(fc)
    cases, failures = combined_factored_cases(footing, ctx.project.soil)
    if failures:
        return None
    h, cover, step = geometry.h, design.cover, design.spacing_step
    long_spacing = math.floor(profile.footing.combined_max_bar_spacing(h) / step) * step
    slab_spacing = math.floor(profile.footing.max_bar_spacing(h) / step) * step
    along = Spread(geometry.width, h, cover, step, long_spacing)  # barras x: repartidas en el ancho
    across = Spread(geometry.length, h, cover, step, slab_spacing)  # barras y: repartidas en el largo
    first = ctx.spec(design.bars[0]).diameter_mm

    def outer(db: float) -> float:  # barras x, las más cercanas a su cara
        return h - cover - db / 2

    def inner(db: float) -> float:  # barras y, sobre las x
        return h - cover - first - db / 2

    plain = profile.plain.permitted_in_foundations(ctx.project.seismic.level)
    lateral = cover + _stirrup_diameter(ctx)  # los estribos encierran las barras x por los lados (mesh)
    factored = _plate_moments(ctx, footing, cases, (inner(first), geometry.length))
    service = _plate_moments(ctx, footing, combined_service_cases(footing, ctx.project.soil), (inner(first), geometry.length))

    def moments(name: str) -> tuple[float, float]:
        return factored[name], service[name]

    groups = {"bottom_x": Group(_cornered(_bar_group((ctx, materials), along, outer, moments("bottom_x")), geometry.width, lateral)),
              "bottom_y": Group(_bar_group((ctx, materials), across, inner, moments("bottom_y"))),
              "top_x": Group(_cornered(_bar_group((ctx, materials), along, outer, moments("top_x")), geometry.width, lateral),
                             optional=plain or factored["top_x"] <= 0)}
    for column in footing.columns:
        low, high = strip_limits(footing, column, inner(first))
        strip = Spread(high - low, h, 0.0, step, slab_spacing)
        groups[f"band:{column.id}"] = Group(_bar_group((ctx, materials), strip, inner, moments(f"band:{column.id}")))
        # Band superior (D-119): las barras superiores de la franja, para su momento negativo de Wood-Armer; solo si una
        # falla de la franja lo pide (mientras tanto, top.y o concreto simple).
        groups[f"band_top:{column.id}"] = Group(_bar_group((ctx, materials), strip, lambda db: h - cover - db / 2,
                                                           moments(f"band_top:{column.id}")), optional=True)
        groups[f"dowels:{column.id}"] = Group(_dowel_options(ctx, column.cx * column.cy))
    groups["top_y"] = Group(_bar_group((ctx, materials), across, inner, moments("top_y")), optional=plain or factored["top_y"] <= 0)
    groups["skin"] = Group(_skin_options(ctx, h), optional=h <= profile.flexure.skin_reinforcement_depth())
    if design.stirrup_bars:
        depth = outer(first)
        along_max = profile.shear.max_spacing(0.0, materials.fc, geometry.width, depth)
        frame = StirrupFrame(geometry.width, h, cover, step, along_max)
        groups["stirrups"] = Group(stirrup_options([ctx.spec(name) for name in design.stirrup_bars], frame), optional=True)
    return groups

def _dowel_options(ctx: Context, area: float) -> list[dict[str, Any]]:
    """Pasadores de menor a mayor peso: para cada designación, desde el número par (al menos 4) que cubre 0.005Ag, y
    _DOWEL_COUNTS más; el anclaje y el exceso de aplastamiento los decide la verificación."""
    required = ctx.profile.footing.dowel_min_ratio() * area
    options = []
    for designation in ctx.design.dowel_bars:
        spec = ctx.spec(designation)
        count = max(_DOWELS_MIN, math.ceil(required / spec.area_mm2))
        count += count % 2
        for extra in range(_DOWEL_COUNTS):
            bars = count + 2 * extra
            options.append({"designation": designation, "count": bars, "_area": bars * spec.area_mm2, "_diameter": spec.diameter_mm,
                            "_clear": 0.0, "_spacing": 0.0, "_per_m": bars * spec.area_mm2, "_mass": bars * spec.mass_kg_m})
    return sorted(options, key=lambda option: option["_mass"])

def _skin_options(ctx: Context, h: float) -> list[dict[str, Any]]:
    """Refuerzo superficial de menor a mayor peso por unidad de altura: cada designación a separaciones desde h/2. El
    control de fisuración lo decide la verificación (D-083) con el fs de servicio de las barras de flexión, que aquí aún
    no se conocen (D-174); si no cumple, la corrección de separación reduce la separación."""
    step = ctx.design.spacing_step
    options = []
    for designation in ctx.design.bars:
        spec = ctx.spec(designation)
        spacing = math.floor(h / 2 / step) * step
        while spacing >= _SKIN_MIN_SPACING:
            options.append({"designation": designation, "spacing": spacing, "_area": spec.area_mm2 / spacing,
                            "_diameter": spec.diameter_mm, "_clear": spacing, "_spacing": spacing, "_per_m": spec.area_mm2 / spacing,
                            "_mass": spec.mass_kg_m / spacing})
            spacing -= step
    return sorted(options, key=lambda option: option["_mass"])

def classify(check: Check) -> tuple[str, str]:
    """(grupo, tipo de corrección) de una verificación que no cumple. Los grupos son los de _groups, "soil" (la planta)
    y "h" (el espesor); el tipo dice qué corrige la falla: "area", "development" (menor diámetro), "min_spacing" (más
    luz libre) o "max_spacing" (menor separación)."""
    name, note = check.name, check.note
    found = _COLUMN.search(name) or _COLUMN.search(note)
    column = found.group(1) if found else ""
    principal = "principal" in name
    fields = {"column": column, "axis": "x" if principal else "y",
              "transfer": "bottom_x" if principal else f"band:{column}",
              "bottom": "bottom_x" if principal else (f"band:{column}" if column and "band" in name else "bottom_y")}
    if name == TORSION_DETAILING:
        return _torsion_detailing(note)
    group = next((template for test, template in _RULES if test(name, note)), "h").format(**fields)
    return group, _stirrup_kind(check) or _kind(name)

def _torsion_detailing(note: str) -> tuple[str, str]:
    """La distribución del refuerzo longitudinal de torsión (domain/beam/torsion): capas separadas en altura, más niveles
    de piel; barras delgadas, piel de mayor diámetro; una fila superior o inferior con barras muy separadas o sin
    esquinas, menor separación en esa capa. Se corrige el primer problema de la nota; los demás, en las rondas siguientes."""
    if "en altura" in note:
        return "skin", "max_spacing"
    if "diametro menor" in note:
        return "skin", "diameter"
    row = "top_x" if note.find("capa superior") >= 0 else "bottom_x"
    first = note.find("capa superior" if row == "top_x" else "capa inferior")
    return row, "corners" if note[first:].split(";")[0].endswith("esquinas") else "max_spacing"

def _stirrup_kind(check: Check) -> str | None:
    """Fallas de estribos que no corrige más Av/s: la separación de las ramas a lo ancho (faltan ramas) y la rama
    exterior a torsión (At/s > Ab/s: barra mayor o separación menor)."""
    values = dict(check.values)
    if check.name == TORSION_TRANSVERSE:
        at, outer = values.get("At/s"), values.get("At/s rama exterior")
        return "outer_leg" if at is not None and outer is not None and at > outer else None
    if check.name != SHEAR_SPACING:
        return None
    across, limit = values.get("across"), values.get("across_max")
    if across is not None and limit is not None and across > limit and (check.capacity is None or (check.demand or 0.0) <= check.capacity):
        return "legs"
    return None

def _kind(name: str) -> str:
    lowered = name.lower()
    if name.startswith("Desarrollo") or "anclaje" in lowered:
        return "development"
    if name.startswith("Separacion minima"):
        return "min_spacing"
    if "separacion" in lowered or name == SKIN:
        return "max_spacing"
    return "area"

_BARS = ("Retraccion", "Separacion minima", "Desarrollo", "Direccion")


# (prueba sobre el nombre y la nota, grupo): la primera que se cumple; sin ninguna, el espesor.
_RULES: tuple[tuple[Callable[[str, str], bool], str], ...] = (
    (lambda name, note: name in _SOIL, "soil"),
    # Torsión de placa fuera de las franjas sin barras superiores y (D-118): las pide; su cortante, espesor (D-119).
    (lambda name, note: name == PLATE_PLAIN, "top_y"),
    (lambda name, note: name == PLATE_SHEAR, "h"),
    # El band superior de cada columna (D-119): su desarrollo, separación y retracción.
    (lambda name, note: "band superior" in name, "band_top:{column}"),
    # D-110: el cortante y la torsión transversal de la viga larga los toman los estribos; Aℓ, la piel (D-090).
    (lambda name, note: name in _STIRRUP_CHECKS and not note.startswith("Franja transversal"), "stirrups"),
    (lambda name, note: name in (TORSION_LONGITUDINAL, TORSION_DETAILING), "skin"),
    (lambda name, note: name.startswith(("Pasadores", "Aplastamiento")), "dowels:{column}"),
    (lambda name, note: name == SKIN, "skin"),
    (lambda name, note: name.startswith(_THICKNESS), "h"),
    # D-120: la parte negativa de γf·Msc la toman las barras superiores en bslab: en Y, el band superior de la columna.
    (lambda name, note: name.startswith("Transferencia de momento") and "parte negativa" in name and "principal" in name, "top_x"),
    (lambda name, note: name.startswith("Transferencia de momento") and "parte negativa" in name, "band_top:{column}"),
    (lambda name, note: name.startswith("Transferencia de momento"), "{transfer}"),
    # El momento negativo de la franja lo toma su band superior (D-119), no top.y en todo el largo.
    (lambda name, note: note.startswith("Franja transversal") and "momento negativo" in note, "band_top:{column}"),
    (lambda name, note: note.startswith("Franja transversal"), "band:{column}"),
    (lambda name, note: name.startswith("Flexion") and "momento negativo" in note, "top_x"),
    (lambda name, note: name.startswith("Flexion"), "bottom_x"),
    (lambda name, note: name.startswith(_BARS) and "superiores" in name, "top_{axis}"),
    (lambda name, note: name.startswith(_BARS), "{bottom}"),
)


# T invertida (D-113): las aletas y la zarpa, el alma, la viga alta y las barras x de la zarpa.
_T_GROUPS = {
    T_FLEXURE: "bottom_y", T_MINIMUM: "bottom_y", T_SPACING: "bottom_y", T_DEVELOPMENT: "bottom_y",
    T_STRAIN: "zarpa", T_SHEAR: "zarpa", T_DEPTH: "zarpa", T_TENSION_FLANGE: "bottom_x",
    # El momento negativo de las aletas: barras superiores en la zarpa antes que más espesor (D-114, D-117).
    T_PLAIN: "top_y", T_FLEXURE_TOP: "top_y", T_DEVELOPMENT_TOP: "top_y",
    f"{LONG_SPACING} (barras inferiores)": "mat_x",
    SHEAR_SECTION: "web", TORSION_SECTION: "web", DEEP_SECTION: "web",
    DEEP_TRANSVERSE: "stirrups", DEEP_LONGITUDINAL: "skin", DEEP_CURTAINS: "skin", DEEP_SPACING: "skin",
}


def classify_t(check: Check) -> tuple[str, str]:
    """(grupo, tipo) de una falla de la T invertida: lo propio de la T y, si no, lo mismo que la rectangular (la viga larga
    con bottom_x y top_x como sus capas inferior y superior)."""
    group = _T_GROUPS.get(check.name)
    if check.name.startswith("Separacion minima (capa") and check.name.endswith("de la viga)"):  # domain/footing/spacing
        return ("top_x" if "capa superior" in check.name else "bottom_x"), "min_spacing"
    if check.name == TORSION_DETAILING:  # la viga de la T se revisa volteada: su capa "superior" es la inferior (D-093)
        found, kind = _torsion_detailing(check.note)
        return {"top_x": "bottom_x", "bottom_x": "top_x"}.get(found, found), kind
    if group is None:
        return classify(check)
    if check.name == DEEP_SPACING:  # la separación de los estribos o la vertical de la piel, la que exceda (D-089)
        values = dict(check.values)
        limit = check.capacity or 0.0
        group = "stirrups" if values.get("s estribos", 0.0) > limit >= values.get("sd vertical", 0.0) else "skin"
    kind = "max_spacing" if check.name in (T_SPACING, DEEP_SPACING, f"{LONG_SPACING} (barras inferiores)") else _kind(check.name)
    return group, kind

def _reinforcement(ctx: Context, groups: dict[str, Group]) -> dict[str, Any] | None:
    chosen = {name: group.current() for name, group in groups.items()}
    required = [name for name, group in groups.items() if not group.optional]
    if any(chosen[name] is None for name in required):
        return None  # un grupo agotó sus opciones

    def clean(option: dict[str, Any] | None) -> dict[str, Any] | None:
        return None if option is None else {key: value for key, value in option.items() if not key.startswith("_")}

    ids = [column.id for column in ctx.project.columns]
    if "mat_x" in groups:  # T invertida
        return {"top_x": clean(chosen["top_x"]), "bottom_x": clean(chosen["bottom_x"]), "mat_x": clean(chosen["mat_x"]),
                "bottom_y": clean(chosen["bottom_y"]), "top_y": clean(chosen.get("top_y")), "skin": clean(chosen["skin"]),
                "stirrups": clean(chosen.get("stirrups")), "bands": {},
                "dowels": {column: clean(chosen[f"dowels:{column}"]) for column in ids}}
    return {"bottom_x": clean(chosen["bottom_x"]), "bottom_y": clean(chosen["bottom_y"]), "top_x": clean(chosen["top_x"]),
            "top_y": clean(chosen["top_y"]), "skin": clean(chosen["skin"]), "stirrups": clean(chosen.get("stirrups")),
            "bands": {column: clean(chosen[f"band:{column}"]) for column in ids},
            "band_tops": {column: clean(chosen[f"band_top:{column}"]) for column in ids},
            "dowels": {column: clean(chosen[f"dowels:{column}"]) for column in ids}}

def reinforce(ctx: Context, fc: float, geometry: Geometry) -> CombinedSolution | str:
    """El refuerzo de menor peso que aprueba la verificación con esta geometría; "soil" si la planta no cumple el suelo,
    "width" si un grupo transversal agotó sus opciones por desarrollo (lo arregla un ancho mayor, D-110), en la T "zarpa"
    o "web" si fallan las aletas o las dimensiones del alma (D-113) o si las capas de la viga no caben en ella (D-117), y
    "h" si falta espesor o alto de viga (o otro grupo agotó sus opciones)."""
    groups = _groups(ctx, fc, geometry)
    if groups is None:
        return "soil"
    basis = ctx.basis(fc)
    for _ in range(_ROUNDS):
        reinforcement = _reinforcement(ctx, groups)
        footing = None if reinforcement is None else _footing(ctx, geometry, reinforcement)
        if reinforcement is None or footing is None:
            if geometry.beam is not None and _exhausted(groups, ("top_x", "bottom_x")):
                return "web"  # las capas de la viga no caben en el alma: un alma más ancha (D-117)
            return "width" if _needs_width(groups) else "h"
        failures = [check for check in combined_footing_checks(basis, footing, ctx.project.soil) if check.status is not Status.PASS]
        if not failures:
            solution = priced(ctx, fc, geometry, reinforcement)
            return solution if _valid(ctx, solution) else "h"
        sort = classify_t if geometry.beam is not None else classify
        wanted = {sort(check) for check in failures}
        targets = {group for group, _ in wanted}
        signal = next((name for name in ("soil", "zarpa", "web", "h") if name in targets), None)
        if signal is not None or not targets <= groups.keys():
            return signal or "h"
        # Una razón por grupo y tipo de falla (el área y la separación de los estribos de la viga alta van aparte, D-136);
        # en cada tipo, la de la última verificación que falla, como antes: el área de la piel no es lineal en su
        # separación (cuenta capas), así que la mayor de varias estaciones podría descartar una opción que cumple.
        ratios: dict[tuple[str, str], float] = {}
        for check in failures:
            if check.name in _SCALED and check.capacity:
                key = sort(check)
                ratios[key] = _scaled_ratio(check, key[0])
        for target in sorted(targets):
            groups[target].tighten({kind for group, kind in wanted if group == target},
                                   {kind: ratio for (group, kind), ratio in ratios.items() if group == target})
    return "h"

def _scaled_ratio(check: Check, group: str) -> float:
    """La razón de una falla escalable: demanda sobre capacidad. En la separación del refuerzo distribuido de la viga alta,
    solo la de los estribos (su separación es exactamente la del estribo, D-136); la vertical de la piel es el mayor hueco
    real entre capas, que puede exceder su separación nominal, y no escala: se corrige paso a paso."""
    assert check.capacity
    if check.name == DEEP_SPACING:
        if group != "stirrups":
            return 1.0
        return max(dict(check.values).get("s estribos", 0.0) / check.capacity, 1.0)
    return max((check.demand or 0.0) / check.capacity, 1.0)

def _valid(ctx: Context, solution: CombinedSolution) -> bool:
    """La solución pasa además la validación de entrada del proyecto que verifica run (barras dentro del estribo o del
    ala, catálogo, separaciones declaradas): el diseño no entrega un proyecto que la memoria rechace."""
    project = Project.model_validate(designed_project(ctx, solution))
    return validate_project(project, ctx.bars).status is Status.PASS

def _exhausted(groups: dict[str, Group], names: tuple[str, ...]) -> bool:
    """Si alguno de esos grupos obligatorios se quedó sin opciones (o no tuvo ninguna)."""
    return any(name in groups and not groups[name].optional and groups[name].current() is None for name in names)

def _needs_width(groups: dict[str, Group]) -> bool:
    """Si un grupo de barras transversales (band o barras y) se agotó con fallas de desarrollo: su largo disponible
    crece con el ancho de la base, no con el espesor."""
    return any(group.current() is None and not group.optional and any(kind == "development" for kind, _, _ in group.failures)
               for name, group in groups.items() if name.startswith(("band:", "band_top:", "bottom_y", "top_y")))

def priced(ctx: Context, fc: float, geometry: Geometry, reinforcement: dict[str, Any]) -> CombinedSolution:
    """Costo, concreto (m³) y acero (kg) de la zapata (en la T, con el alma). Con detailing, el acero es el de la cartilla
    (las barras del despiece, con ganchos y empalmes por la longitud comercial, D-127); sin él, el estimado de barras
    rectas (_estimated_steel). Es el costo con que la búsqueda compara las candidatas."""
    footing = _footing(ctx, geometry, reinforcement)
    assert footing is not None
    design = ctx.design
    stem = 0.0 if geometry.beam is None else geometry.beam[0] * footing.lx * (geometry.beam[1] - footing.h)
    concrete = (footing.lx * footing.ly * footing.h + stem + footing.column_area * footing.pedestal_height) / _MM3_PER_M3
    detailing = ctx.project.detailing
    if detailing is not None:
        rows = schedule(FOOTING_ID, combined_runs(ctx.basis(fc), footing, ctx.project.soil), detailing.stock_length)
        steel = sum(row.mass for row in rows)
    else:
        steel = _estimated_steel(ctx, fc, geometry, reinforcement, footing)
    cost = concrete * design.prices.concrete(fc) + steel * design.prices.steel_per_kg
    return CombinedSolution(fc, geometry, reinforcement, cost, concrete, steel, _footing_data(ctx, geometry, reinforcement),
                            property_gaps(ctx, geometry))

def _estimated_steel(ctx: Context, fc: float, geometry: Geometry, reinforcement: dict[str, Any], footing: CombinedFooting) -> float:
    """Acero estimado (kg), sin despiece: barras rectas de borde a borde menos el recubrimiento, con las posiciones de la
    verificación (domain/footing/mesh), y pasadores hasta la malla inferior, como en D-069; en la T (D-113), las x de la
    zarpa solo fuera del ancho cubierto, las capas de la viga y sus estribos."""
    if geometry.beam is not None:
        return _estimated_t_steel(ctx, geometry, reinforcement, footing)
    design = ctx.design
    basis = ctx.basis(fc)
    long_bar, cross_bar = (footing.lx - 2 * design.cover) / 1000, (footing.ly - 2 * design.cover) / 1000  # m, ejes de la viga
    rows = mat_rows(footing, footing.bottom, ctx.bars)
    tops = top_rows(footing, ctx.bars)

    def mass(designation: str, count: int, length: float) -> float:
        return count * ctx.spec(designation).mass_kg_m * length

    steel = mass(rows["x"].designation, len(rows["x"].positions), long_bar)
    steel += mass(rows["y"].designation, len(transverse_bottom(footing, rows["y"]).positions), cross_bar)
    for column in footing.columns:
        band = band_row(footing, column, rows["y"], basis)
        if band is not None:
            steel += mass(band.designation, len(band.positions), cross_bar)
        band_top = band_top_row(footing, column, rows["y"].depth, ctx.bars)  # band superior (D-119)
        if band_top is not None:
            steel += mass(band_top.designation, len(band_top.positions), cross_bar)
        if column.dowels is not None:
            steel += mass(column.dowels.designation, column.dowels.count, (footing.h - design.cover) / 1000)
    if "x" in tops:
        steel += mass(tops["x"].designation, len(tops["x"].positions), long_bar)
    across = transverse_top(footing, tops.get("y"), rows["y"].depth)  # top.y fuera de las zonas de band superior
    if across is not None:
        steel += mass(across.designation, len(across.positions), cross_bar)
    if footing.skin is not None:  # una barra en cada cara lateral por nivel (domain/footing/combined_beam)
        _, layout = beam_member(footing, (rows["x"], tops.get("x")), ctx.bars)
        levels = sum(1 for layer in layout.layers if layer.role == "skin")
        steel += mass(footing.skin.designation, 2 * levels, long_bar)
    if footing.stirrups is not None:
        stirrups = footing.stirrups
        count = math.floor((footing.lx - 2 * design.cover) / stirrups.spacing + 1e-6) + 1
        perimeter = (stirrups.legs * (footing.h - 2 * design.cover) + 2 * (footing.ly - 2 * design.cover)) / 1000
        steel += mass(stirrups.designation, count, perimeter)
    return steel

def _estimated_t_steel(ctx: Context, geometry: Geometry, reinforcement: dict[str, Any], footing: CombinedFooting) -> float:
    """El acero estimado de la T invertida (D-113): las x de la zarpa fuera del ancho cubierto, las y de las aletas, la malla
    superior de la zarpa, las capas de la viga, sus estribos y los pasadores hasta la capa inferior."""
    assert geometry.beam is not None and footing.beam is not None
    design = ctx.design
    web, height = geometry.beam
    long_bar, cross_bar = (footing.lx - 2 * design.cover) / 1000, (footing.ly - 2 * design.cover) / 1000

    def mass(designation: str, count: int, length: float) -> float:
        return count * ctx.spec(designation).mass_kg_m * length

    rows = mat_rows(footing, footing.bottom, ctx.bars)
    half = covered(ctx, geometry) / 2
    steel = mass(rows["x"].designation, sum(1 for y in rows["x"].positions if abs(y) > half + 1e-6), long_bar)
    steel += mass(rows["y"].designation, len(rows["y"].positions), cross_bar)
    top = top_rows(footing, ctx.bars).get("y")  # malla superior de la zarpa (D-114)
    if top is not None:
        steel += mass(top.designation, len(top.positions), cross_bar)
    for layer in _beam_data(ctx, geometry, reinforcement)["layers"]:
        steel += sum(mass(bar["designation"], 1, long_bar) for bar in layer["bars"])
    for column in footing.columns:
        if column.dowels is not None:
            steel += mass(column.dowels.designation, column.dowels.count, (height - design.cover) / 1000)
    if footing.beam.stirrups is not None:
        stirrups = footing.beam.stirrups
        count = math.floor((footing.lx - 2 * design.cover) / stirrups.spacing + 1e-6) + 1
        perimeter = (stirrups.legs * (height - 2 * design.cover) + 2 * (web - 2 * design.cover)) / 1000
        steel += mass(stirrups.designation, count, perimeter)
    return steel

CRACK_BASES = ("service", "two_thirds")  # los dos fs permitidos para la fisuración (D-174)


CRACK_BASIS_TEXT = {"service": "fs calculado con el momento de servicio", "two_thirds": "fs = 2/3 fy"}


def _other(basis: str) -> str:
    return next(own for own in CRACK_BASES if own != basis)

def _placement_note(ctx: Context) -> str:
    """El caso que ubica la base y cómo se eligió, para la memoria y el resumen (D-108)."""
    case = placement_loads(ctx)[0].case
    how = "declarado en placement_case" if ctx.design.placement_case is not None else "de servicio sin sismo de mayor carga"
    return f"'{case}' ({how})"

def _lines_note(solution: CombinedSolution) -> str:
    """Los linderos de la descripción (D-154): la distancia del borde de la base a cada uno; la base se corre desde la
    resultante si un lindero lo pide."""
    gaps = solution.property_gaps
    if not gaps:
        return ""
    sides = ", ".join(f"{side} a {gap:.0f} mm" for side, gap in gaps.items())
    return f" (corrida hacia dentro de los linderos si hace falta; borde a su lindero: {sides}, D-154)"

def designed_project(ctx: Context, solution: CombinedSolution) -> dict[str, Any]:
    """Proyecto de verificación (formato de entrada) con la zapata diseñada."""
    project = ctx.project
    materials = project.materials
    g = solution.geometry
    box = "" if g.plan is None else " (caja de la planta)"  # D-169
    shape = "" if g.plan is None else f" {g.shape_text}{box}"
    if g.beam is not None:  # T invertida (D-113), también con planta trapezoidal o escalonada (D-170)
        deep = ", de gran altura (deep_beam, D-089: sin puntal-tensor)" if solution.data.get("deep_beam") else ""
        line = "" if g.plan is None else " sobre la línea de las columnas"
        shape = f" {g.shape_text} con viga de {g.beam[0]:g} × {g.beam[1]:g} mm{line}{deep}{box}"
    return public({
        "description": f"{project.description} Diseño de la zapata combinada (D-107){shape}: {g.length:g} × {g.width:g} × {g.h:g} mm, "
                       f"f'c = {solution.fc:g} MPa, centroide de la base en ({g.center[0]:.1f}, {g.center[1]:.1f}) mm en las "
                       f"coordenadas de entrada de las columnas, sobre la resultante del caso {_placement_note(ctx)}"
                       f"{_lines_note(solution)}, costo {solution.cost:.2f} (acero: {cost_basis(ctx)}, D-127). Control de "
                       f"fisuración en el diseño: {CRACK_BASIS_TEXT[solution.crack_basis]}, el de menor costo entre ese y "
                       f"{CRACK_BASIS_TEXT[_other(solution.crack_basis)]} (D-174). Las columnas del proyecto quedan respecto "
                       "al centro de la base.",
        "profile": project.profile,
        "seismic": project.seismic.model_dump(),
        "materials": {"fc": solution.fc, "fy": materials.fy, "fyt": materials.fyt, "concrete": materials.concrete,
                      "coating": materials.coating,
                      **({} if materials.max_aggregate is None else {"max_aggregate": materials.max_aggregate})},
        "soil": soil_input(project.soil),
        "combined_footings": [solution.data],
        # D-127: el proyecto diseñado sale con su despiece y su dibujo, para que run genere la cartilla y los planos.
        **design_outputs(project.detailing, project.drawing),
    })
