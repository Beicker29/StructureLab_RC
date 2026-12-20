"""Diseño de la zapata combinada (D-107, D-163): el contexto, las soluciones y la geometría (ubicación por la resultante,
largo, ancho y linderos)."""

import math
import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field, replace
from typing import Any

from pydantic import ValidationError

from structurelab_rc.codes.registry import Profile
from structurelab_rc.design.footing.typologies import COST_BASIS, load_input
from structurelab_rc.domain.basis import Basis
from structurelab_rc.domain.beam.deep import LONGITUDINAL as DEEP_LONGITUDINAL
from structurelab_rc.domain.beam.deep import SPACING as DEEP_SPACING
from structurelab_rc.domain.beam.deep import TRANSVERSE as DEEP_TRANSVERSE
from structurelab_rc.domain.beam.shear import MIN_REINFORCEMENT as SHEAR_MINIMUM
from structurelab_rc.domain.beam.shear import SPACING as SHEAR_SPACING
from structurelab_rc.domain.beam.shear import STRENGTH as SHEAR_STRENGTH
from structurelab_rc.domain.beam.torsion import LONGITUDINAL as TORSION_LONGITUDINAL
from structurelab_rc.domain.beam.torsion import MIN_TRANSVERSE as TORSION_MIN_TRANSVERSE
from structurelab_rc.domain.beam.torsion import TRANSVERSE as TORSION_TRANSVERSE
from structurelab_rc.domain.footing.base import column_vertical
from structurelab_rc.domain.footing.loads import FactoredCase, combined_factored_cases
from structurelab_rc.domain.footing.mesh import uniform_positions
from structurelab_rc.domain.footing.service import combined_service_checks
from structurelab_rc.domain.status import Status
from structurelab_rc.model.catalog import RebarSpec
from structurelab_rc.model.combined import CombinedFooting
from structurelab_rc.model.design import (
    WEB_SHAPES,
    CombinedDesign,
    CombinedDesignColumn,
    CombinedDesignProject,
    side_limits,
)
from structurelab_rc.model.footing import FootingLoad
from structurelab_rc.model.project import Materials

FOOTING_ID = "ZC1"


_EXTRA_LENGTHS = 2  # largos mayores que se exploran después del primero con solución


_ROUNDS = 60  # ajustes del refuerzo por espesor


_DOWELS_MIN = 4


_DOWEL_COUNTS = 6  # cantidades por designación de pasadores, desde la mínima


_SKIN_MIN_SPACING = 100.0  # mm


_TOUCH = 1.0  # mm: una barra de piel a menos de esto de la capa superior se omite (como combined_beam)


_MM3_PER_M3 = 1e9


_SOIL = ("Presion admisible del suelo", "Contacto con el suelo", "Deslizamiento", "Volcamiento")


_THICKNESS = ("Cortante", "Punzonamiento", "Torsion", "Flexion: deformacion neta")


# demanda = área requerida y capacidad = área provista: la proporción que falta
_SCALED = (TORSION_LONGITUDINAL, DEEP_TRANSVERSE, DEEP_LONGITUDINAL, DEEP_SPACING)


_RATIO_KINDS = ("area", "max_spacing")  # tipos de falla cuya razón descarta de una vez (D-136)


_SPACING_TOLERANCE = 1e-6  # mm


_STIRRUP_CHECKS = (SHEAR_STRENGTH, SHEAR_MINIMUM, SHEAR_SPACING, TORSION_TRANSVERSE, TORSION_MIN_TRANSVERSE)


Cases = list[tuple[FactoredCase, tuple[FootingLoad, ...]]]


_COLUMN = re.compile(r"columna (\S+?)(?=[\s,):]|$)", re.IGNORECASE)


@dataclass(frozen=True)
class Context:
    """Lo que no cambia durante la búsqueda. anchor fija el punto en que se centra la base (ejes globales, mm) en lugar de
    la resultante: el de un tipo de combinadas (D-157). crack_basis, con qué fs topa la separación de las opciones el
    control de fisuración: "service" (el calculado con el momento de servicio) o "two_thirds" (2/3·fy); el diseño corre
    las dos y se queda con la de menor costo (D-174)."""

    project: CombinedDesignProject
    profile: Profile
    bars: Sequence[RebarSpec]
    anchor: tuple[float, float] | None = None
    crack_basis: str = "service"

    @property
    def design(self) -> CombinedDesign:
        return self.project.combined_design

    def materials(self, fc: float) -> Materials:
        m = self.project.materials
        return Materials(fc=fc, fy=m.fy, fyt=m.fyt, concrete=m.concrete, coating=m.coating, max_aggregate=m.max_aggregate)

    def basis(self, fc: float) -> Basis:
        return Basis(self.profile, self.materials(fc), self.bars, self.project.seismic.level)

    def spec(self, designation: str) -> RebarSpec:
        return next(bar for bar in self.bars if bar.designation == designation)

    def axes(self) -> tuple[str, str]:
        """(eje global de la dirección principal, eje global transversal)."""
        return ("x", "y") if self.project.principal_direction == "x" else ("y", "x")

@dataclass(frozen=True)
class Geometry:
    """Largo (dirección principal) y ancho de la base, espesor (mm; el de la zarpa en la T) y centroide de la base en ejes
    globales (mm); beam, en la T invertida (D-113), el ancho del alma y el alto total de la viga (mm)."""

    length: float
    width: float
    h: float
    center: tuple[float, float]
    beam: tuple[float, float] | None = None
    cross: float | None = None  # la resultante transversal: el ancho se centra en ella dentro de los linderos (D-154)
    # Planta trapezoidal o en T/L (D-169): plan en el sistema de la planta (a desde el borde negativo a lo largo de la
    # dirección principal, t desde cross) y start, la coordenada global del borde negativo. length y width son su caja.
    plan: dict[str, Any] | None = None
    start: float | None = None

    @property
    def total_height(self) -> float:
        return self.h if self.beam is None else self.beam[1]

    @property
    def shape(self) -> str:
        """La forma: rectangular, inverted_t, trapezoid, stepped, inverted_t_trapezoid o inverted_t_stepped (D-169, D-170)."""
        if self.plan is None:
            return "rectangular" if self.beam is None else "inverted_t"
        return str(self.plan["shape"]) if self.beam is None else f"inverted_t_{self.plan['shape']}"

    @property
    def shape_text(self) -> str:
        """La forma en palabras, para el resumen y la descripción del proyecto diseñado (D-169, D-170)."""
        if self.plan is None:
            return "en T invertida" if self.beam is not None else "rectangular"
        if self.plan["shape"] == "trapezoid":
            text = "trapezoidal"
        else:
            text = "en planta I" if len(self.plan["parts"]) > _TWO_PARTS else "en planta T o L"
        return text if self.beam is None else f"en T invertida {text}"

    @property
    def area(self) -> float:
        """Área de la base: el rectángulo o la planta (D-169), en mm²."""
        plan = self.plan
        if plan is None:
            return self.length * self.width
        if plan["shape"] == "trapezoid":
            ends = (plan["start"], plan["end"])
            return plan["length"] * sum(end["high"] - end["low"] for end in ends) / 2
        return sum(part["length"] * (part["high"] - part["low"]) for part in plan["parts"])

@dataclass
class Group:
    """Opciones de un grupo de refuerzo de menor a mayor peso y las fallas que ya se vieron: la opción vigente es la más
    liviana que ninguna falla descarta (None mientras optional y sin fallas)."""

    options: list[dict[str, Any]]
    optional: bool = False
    failures: list[tuple[str, dict[str, Any], float]] = field(default_factory=list)

    def current(self) -> dict[str, Any] | None:
        if self.optional:
            return None
        return next((option for option in self.options if not any(_ruled_out(option, *seen) for seen in self.failures)), None)

    def tighten(self, kinds: set[str], ratios: dict[str, float] | None = None) -> None:
        """Las fallas de la opción vigente (todas las de una ronda) descartan las opciones que las repetirían; la razón > 1
        de un tipo de falla (área requerida sobre provista; separación provista sobre la máxima, D-136) descarta además
        las que no llegan a esa proporción."""
        now = self.current()
        if now is None:
            self.optional = False
            return
        given = ratios or {}
        self.failures += [(kind, now, given.get(kind, 1.0) if kind in _RATIO_KINDS else 1.0) for kind in sorted(kinds)]

_Option = dict[str, Any]


# Tipos de falla que una opción repite si no mejora el mismo dato de la que falló.
_SAME_OR_WORSE: dict[str, Callable[[_Option, _Option], bool]] = {
    "legs": lambda option, failed: option["_legs"] <= failed["_legs"],
    # At/s lo toma la rama exterior del estribo cerrado: no crece con más ramas. El At/s requerido baja con un estribo
    # más delgado (Ao crece): solo se descartan las de igual o mayor diámetro.
    "outer_leg": lambda option, failed: option["_leg"] <= failed["_leg"] and option["_diameter"] >= failed["_diameter"],
    "development": lambda option, failed: option["_diameter"] >= failed["_diameter"] and option["_spacing"] <= failed["_spacing"],
    "min_spacing": lambda option, failed: option["_clear"] <= failed["_clear"],
    "max_spacing": lambda option, failed: option["_spacing"] >= failed["_spacing"],
    "diameter": lambda option, failed: option["_diameter"] <= failed["_diameter"],
    # Torsión: barra en cada esquina (a no más de un diámetro); la fallida también, por si el estribo real difiere.
    "corners": lambda option, failed: option["_corner"] > option["_diameter"] or option is failed,
}


def _ruled_out(option: dict[str, Any], kind: str, failed: dict[str, Any], ratio: float = 1.0) -> bool:
    """Si la opción repetiría la falla de failed: con menos o igual área (resistencia, mínimos), con diámetro mayor o
    igual y separación menor o igual (desarrollo: ld crece con db y decrece con cb), con menos o igual luz libre
    (separación mínima) o con mayor o igual separación (separaciones máximas y fisuración). El área se compara total
    (resistencia, en el ancho del grupo) y por metro (cuantías de retracción): se descarta la que no mejora ninguna. Con
    la razón de una separación máxima cuyo límite no depende de la opción (la del refuerzo distribuido de la viga alta,
    d/5 y 300 mm, D-136), se descartan de una vez las que la exceden."""
    if kind == "max_spacing" and ratio > 1.0 and option["_spacing"] > failed["_spacing"] / ratio + _SPACING_TOLERANCE:
        return True
    if kind in _SAME_OR_WORSE:
        return _SAME_OR_WORSE[kind](option, failed)
    if ratio > 1.0:
        return option["_area"] < failed["_area"] * ratio and option["_per_m"] < failed["_per_m"] * ratio
    return option["_area"] <= failed["_area"] and option["_per_m"] <= failed["_per_m"]

@dataclass(frozen=True)
class CombinedSolution:
    """Zapata aprobada: geometría, refuerzo en el formato de entrada (ejes de la viga) y su costo."""

    fc: float
    geometry: Geometry
    reinforcement: dict[str, Any]
    cost: float
    concrete: float
    steel: float
    data: dict[str, Any] = field(repr=False)
    property_gaps: dict[str, float] = field(default_factory=dict)  # distancia del borde a cada lindero (D-154)
    crack_basis: str = "service"  # el fs con que el diseño topó la fisuración (D-174)

@dataclass(frozen=True)
class FcOption:
    fc: float
    solution: CombinedSolution | None
    failure: str | None

@dataclass(frozen=True)
class CombinedDesignResult:
    best: CombinedSolution | None
    options: tuple[FcOption, ...]
    placement: str  # el caso que ubica la base (D-108)
    cost_basis: str = ""  # de dónde sale el acero del costo (COST_BASIS, D-127)

def placement_loads(ctx: Context) -> tuple[FootingLoad, ...]:
    """Las cargas de las columnas (en el orden declarado) en el caso que ubica la base (D-108): placement_case si se
    declara; si no, el caso de servicio sin sismo de mayor carga total (D-107)."""
    first, *others = ctx.project.columns
    cases = [(load, *(next(own for own in other.loads if own.case == load.case and own.kind == load.kind) for other in others))
             for load in first.loads if load.kind == "service" and not load.seismic]
    chosen = ctx.design.placement_case
    if chosen is not None:
        return next(case for case in cases if case[0].case == chosen)
    return max(cases, key=lambda case: sum(load.p for load in case))

def _footing_data(ctx: Context, geometry: Geometry, reinforcement: dict[str, Any]) -> dict[str, Any]:
    """La zapata en el formato de entrada, en ejes globales con la dirección principal declarada; reinforcement va en
    ejes de la viga (x a lo largo de ella) y se escribe en los globales (D-094)."""
    design, ends = ctx.design, ctx.design.ends
    principal, _ = ctx.axes()
    swap = principal == "y"
    lx, ly = (geometry.width, geometry.length) if swap else (geometry.length, geometry.width)
    transverse = "x" if swap else "y"

    def ended(item: dict[str, Any], end: str | None) -> dict[str, Any]:  # cada grupo con su extremo declarado (D-134)
        return {**item, "end": end}

    columns = []
    for column in ctx.project.columns:
        item: dict[str, Any] = {"id": column.id, "cx": column.cx, "cy": column.cy,
                                "x": round(column.x - geometry.center[0], 6), "y": round(column.y - geometry.center[1], 6)}
        if geometry.plan is not None:  # en el sistema de la planta (D-164, D-169), en ejes globales
            assert geometry.start is not None and geometry.cross is not None
            along_t = (round(getattr(column, principal) - geometry.start, 6), round(getattr(column, transverse) - geometry.cross, 6))
            item["x"], item["y"] = along_t if not swap else (along_t[1], along_t[0])
        if column.id in reinforcement["dowels"]:
            item["dowels"] = ended(reinforcement["dowels"][column.id], ends.dowels)
        if column.id in reinforcement["bands"]:
            item["band"] = ended(reinforcement["bands"][column.id], ends.bottom)
        if reinforcement.get("band_tops", {}).get(column.id) is not None:  # band superior (D-119)
            item["band_top"] = ended(reinforcement["band_tops"][column.id], ends.top)
        item["loads"] = [load_input(load) for load in column.loads]
        columns.append(item)
    data: dict[str, Any] = {
        "id": FOOTING_ID, "quantity": ctx.project.quantity, "principal_direction": principal,
        "lx": lx, "ly": ly, "h": geometry.h, "cover": design.cover,
        "min_steel_exception": design.min_steel_exception,
        "fill_height": design.fill_height, "pedestal_height": design.pedestal_height,
        "surcharge_dead_kNm2": design.surcharge_dead, "surcharge_live_kNm2": design.surcharge_live, "columns": columns,
        "bottom": _declared({"first": "x", "x": ended(reinforcement["bottom_x"], ends.bottom),
                             "y": ended(reinforcement["bottom_y"], ends.bottom)}, swap),
    }
    if geometry.plan is not None:  # la planta declarada; lx y ly se calculan (D-164)
        data.pop("lx")
        data.pop("ly")
        data["plan"] = geometry.plan
    if geometry.beam is not None:  # T invertida (D-106, D-113): el refuerzo de la viga va en beam
        data["bottom"] = _declared({"first": "y", "x": ended(reinforcement["mat_x"], ends.bottom),
                                    "y": ended(reinforcement["bottom_y"], ends.bottom)}, swap)
        if reinforcement.get("top_y") is not None:  # malla superior de la zarpa (D-114)
            data["top"] = _declared({"y": ended(reinforcement["top_y"], ends.top)}, swap)
        data["beam"] = _beam_data(ctx, geometry, reinforcement)
        if geometry.plan is not None:  # el alma sobre la línea de las columnas, en el sistema de la planta (D-170)
            data["beam"]["axis"] = round(_column_line(ctx) - (geometry.cross or 0.0), 6)
        data["deep_beam"] = _is_deep(ctx, geometry)
        return data
    top = {key: ended(reinforcement[f"top_{key}"], ends.top) for key in ("x", "y") if reinforcement.get(f"top_{key}") is not None}
    if top:
        data["top"] = _declared({**({"first": "x"} if len(top) == len(("x", "y")) else {}), **top}, swap)
    if reinforcement.get("skin") is not None:
        data["skin"] = ended(reinforcement["skin"], ends.skin)
    if reinforcement.get("stirrups") is not None:
        data["stirrups"] = ended(reinforcement["stirrups"], ends.stirrups)
    return data

def _column_line(ctx: Context) -> float:
    """La coordenada global transversal de la línea de las columnas (alineadas, D-163): el promedio de sus ejes."""
    _, transverse = ctx.axes()
    return sum(_coordinate(column, transverse)[0] for column in ctx.project.columns) / len(ctx.project.columns)

def _stirrup_diameter(ctx: Context) -> float:
    """Diámetro con que se colocan las capas de la viga de la T: el mayor de stirrup_bars (las posiciones no cambian con
    el estribo elegido y quedan por dentro de cualquiera de ellos); 0 sin estribos."""
    return max((ctx.spec(name).diameter_mm for name in ctx.design.stirrup_bars), default=0.0)

def bottom_layer(ctx: Context, geometry: Geometry, bar_set: dict[str, Any], aleta_db: float) -> tuple[float, list[float]]:
    """(profundidad, posiciones x desde la cara −Y del alma) de la capa inferior de la viga de la T (D-106): en el alma
    por dentro del estribo y, si el ala cuenta, a cada lado sobre la zarpa hasta el ancho cubierto (al recubrimiento si
    llega al borde), a la misma separación, sobre las barras y de las aletas."""
    assert geometry.beam is not None
    web, height = geometry.beam
    cover, db, spacing = ctx.design.cover, ctx.spec(bar_set["designation"]).diameter_mm, bar_set["spacing"]
    half = covered(ctx, geometry) / 2
    inner = cover + _stirrup_diameter(ctx) + db / 2
    xs = list(uniform_positions(inner, web - inner, spacing))
    reach = half - (cover if half >= geometry.width / 2 else 0.0) - db / 2
    if reach > web / 2 + db / 2:
        outside = uniform_positions(web / 2 + db / 2, reach, spacing)
        xs += [web / 2 + y for y in outside] + [web / 2 - y for y in outside]
    return height - cover - aleta_db - db / 2, sorted(xs)

def covered(ctx: Context, geometry: Geometry) -> float:
    """Ancho que cubre la capa inferior de la viga de la T (mm): el ala efectiva de viga aislada del perfil (≤ 4bw, si la
    zarpa tiene al menos 0.5bw; si no, el alma), sin pasar de la base (D-093, D-106)."""
    assert geometry.beam is not None
    web = geometry.beam[0]
    flange = ctx.profile.flexure.isolated_flange_width(web, geometry.h)
    return min(flange if flange is not None else web, geometry.width)

def _beam_data(ctx: Context, geometry: Geometry, reinforcement: dict[str, Any]) -> dict[str, Any]:
    """La viga de la T en el formato de entrada (D-106): capa superior por dentro de los estribos, capa inferior repartida
    en el ancho cubierto (sobre las barras y de las aletas) y piel en las dos caras, con x desde la cara −Y del alma."""
    assert geometry.beam is not None
    design = ctx.design
    web, height = geometry.beam
    cover, stirrup = design.cover, _stirrup_diameter(ctx)
    top, bottom = reinforcement["top_x"], reinforcement["bottom_x"]
    top_db = ctx.spec(top["designation"]).diameter_mm
    aleta_db = ctx.spec(reinforcement["bottom_y"]["designation"]).diameter_mm
    inset = cover + stirrup + top_db / 2
    top_depth = inset
    bottom_depth, xs = bottom_layer(ctx, geometry, bottom, aleta_db)
    top_bars = [{"designation": top["designation"], "x": round(x, 3)} for x in uniform_positions(inset, web - inset, top["spacing"])]
    bottom_bars = [{"designation": bottom["designation"], "x": round(x, 3)} for x in xs]
    ends = design.ends  # cada capa con el extremo de su clase (D-134)
    layers: list[dict[str, Any]] = [{"depth": round(top_depth, 3), "role": "flexure", "bars": top_bars, "end": ends.top},
                                    {"depth": round(bottom_depth, 3), "role": "flexure", "bars": bottom_bars, "end": ends.bottom}]
    skin = reinforcement.get("skin")
    if skin is not None:
        skin_db = ctx.spec(skin["designation"]).diameter_mm
        side = cover + stirrup + skin_db / 2
        depth = bottom_depth - skin["spacing"]
        while depth > top_depth + _TOUCH:
            layers.append({"depth": round(depth, 3), "role": "skin", "end": ends.skin,
                           "bars": [{"designation": skin["designation"], "x": round(side, 3)},
                                    {"designation": skin["designation"], "x": round(web - side, 3)}]})
            depth -= skin["spacing"]
    layers.sort(key=lambda layer: layer["depth"])
    beam: dict[str, Any] = {"width": web, "height": height, "layers": layers}
    if reinforcement.get("stirrups") is not None:
        beam["stirrups"] = {**reinforcement["stirrups"], "end": ends.stirrups}
    return beam

def _is_deep(ctx: Context, geometry: Geometry) -> bool:
    """Viga de gran altura si la luz libre entre las caras de las columnas sobre el alto es ≤ 4 (ACI 9.9.1.1, NSR-10
    C.10.7.1): el diseño la declara deep_beam y se revisa con D-089 (D-109). Con más de dos columnas basta un tramo
    interior que lo sea, el más corto (D-163)."""
    principal, _ = ctx.axes()
    spans = sorted((_coordinate(column, principal) for column in ctx.project.columns), key=lambda item: item[0])
    clear = min((second[0] - second[1] / 2) - (first[0] + first[1] / 2) for first, second in zip(spans, spans[1:], strict=False))
    return clear / geometry.total_height <= ctx.profile.deep_beam.max_span_to_depth()

def _declared(mat: dict[str, Any], swap: bool) -> dict[str, Any]:
    """Una malla en ejes de la viga escrita en los ejes globales: con la dirección principal en Y, x e y se intercambian."""
    if not swap:
        return mat
    turned = {key: value for key, value in mat.items() if key not in ("x", "y", "first")}
    turned.update({{"x": "y", "y": "x"}[key]: mat[key] for key in ("x", "y") if key in mat})
    if "first" in mat:
        turned["first"] = {"x": "y", "y": "x"}[mat["first"]]
    return turned

def _footing(ctx: Context, geometry: Geometry, reinforcement: dict[str, Any]) -> CombinedFooting | None:
    try:
        return CombinedFooting.model_validate(_footing_data(ctx, geometry, reinforcement))
    except ValidationError:
        return None

def _placeholder(ctx: Context) -> dict[str, Any]:
    """Refuerzo provisional para las revisiones que no dependen de él (suelo y demandas)."""
    bars = {"designation": ctx.design.bars[0], "spacing": ctx.design.spacing_step * 4}
    return {"bottom_x": bars, "bottom_y": bars, "top_x": bars if ctx.design.shape in WEB_SHAPES else None, "top_y": None,
            "mat_x": bars, "bands": {}, "dowels": {}, "skin": None, "stirrups": None}

def placement(ctx: Context, h: float, beam: tuple[float, float] | None = None) -> tuple[float, float]:
    """La resultante del caso que ubica la base (`placement_loads`), en ejes globales (mm): con el centroide en ella el
    momento de ese caso en la base se anula, como en `combined_resultant` (xr·Σv = Σ(v·x + My + H·Vx) y
    yr·Σv = Σ(v·y − Mx + H·Vy), con v la fuerza vertical de la columna y H = h + pedestal)."""
    if ctx.anchor is not None:  # la posición del tipo de combinadas (D-157)
        return ctx.anchor
    loads = placement_loads(ctx)
    span = sum(abs(column.x) + abs(column.y) + column.cx + column.cy for column in ctx.project.columns)
    big = 4 * span + 4 * ctx.design.plan_step
    provisional = _footing(ctx, Geometry(big, big, h, (0.0, 0.0), None if beam is None else (big / 2, beam[1])), _placeholder(ctx))
    assert provisional is not None
    height = (h if beam is None else beam[1]) + ctx.design.pedestal_height
    total = sx = sy = 0.0
    for column, load in zip(ctx.project.columns, loads, strict=True):
        model = next(item for item in provisional.columns if item.id == column.id)
        vertical = column_vertical(provisional, ctx.project.soil, model, load)
        total += vertical
        sx += vertical * column.x + load.my + height * load.vx
        sy += vertical * column.y - load.mx + height * load.vy
    return sx / total, sy / total

def _coordinate(column: CombinedDesignColumn, axis: str) -> tuple[float, float]:
    """(posición, dimensión) de la columna a lo largo del eje global."""
    return (column.x, column.cx) if axis == "x" else (column.y, column.cy)

def _faces(ctx: Context, axis: str) -> tuple[float, float]:
    """Las caras extremas de las columnas a lo largo del eje global (lo que la base debe cubrir)."""
    spans = [_coordinate(column, axis) for column in ctx.project.columns]
    return min(s - c / 2 for s, c in spans), max(s + c / 2 for s, c in spans)

def _fit(ctx: Context, axis: str, size: float, center: float, shrink: bool) -> tuple[float, float] | None:
    """El tramo [bajo, alto] de la base a lo largo del eje global: de largo size centrado en center, corrido hacia dentro
    de los linderos de ese eje (D-154). Con linderos en los dos lados y sin lugar, shrink lo recorta a lo que cabe; si no
    (o si no cubre las caras de las columnas), None."""
    limits = side_limits(ctx.project.columns)
    low_edge, high_edge = limits.get(f"-{axis}"), limits.get(f"+{axis}")  # type: ignore[call-overload]
    if shrink and low_edge is not None and high_edge is not None:
        size = min(size, high_edge - low_edge)
    low, high = center - size / 2, center + size / 2
    if low_edge is not None and low < low_edge:
        low, high = low_edge, low_edge + size
    if high_edge is not None and high > high_edge:
        low, high = high_edge - size, high_edge
    first, last = _faces(ctx, axis)
    if (low_edge is not None and low < low_edge - _TOUCH) or low > first + _TOUCH or high < last - _TOUCH:
        return None
    return low, high

def geometry_for(ctx: Context, h: float, extra: int, beam: tuple[float, float] | None = None) -> Geometry | None:
    """La base de largo mínimo (más extra pasos) centrada en la resultante a lo largo de la dirección principal y con el
    ancho mínimo que cubre las columnas centrado en la resultante transversal, las dos corridas hacia dentro de los
    linderos de las columnas (D-154); None si el largo pasa de plan_max o la base no cabe entre los linderos."""
    design = ctx.design
    step = design.plan_step
    principal, transverse = ctx.axes()
    resultant = dict(zip(("x", "y"), placement(ctx, h, beam), strict=True))
    start_face, end_face = _faces(ctx, principal)
    center = resultant[principal]
    length = math.ceil(round(2 * max(center - start_face, end_face - center) / step, 9)) * step + extra * step
    along = _fit(ctx, principal, length, center, shrink=True)
    if along is None or along[1] - along[0] > design.plan_max:
        return None
    low, high = along
    sides = [_coordinate(column, transverse) for column in ctx.project.columns]
    cross = resultant[transverse]
    width = math.ceil(round(2 * max(abs(t - cross) + c / 2 for t, c in sides) / step, 9)) * step
    if beam is not None:  # el alma cubre las columnas y la base, el alma
        width = max(width, math.ceil(round((beam[0] + 2 * design.cover) / step, 9)) * step)
    across = _fit(ctx, transverse, width, cross, shrink=True)
    if across is None:
        return None
    middle, side = (low + high) / 2, (across[0] + across[1]) / 2
    center_xy = (middle, side) if principal == "x" else (side, middle)
    return Geometry(high - low, across[1] - across[0], h, center_xy, beam, cross)

def property_gaps(ctx: Context, geometry: Geometry) -> dict[str, float]:
    """La distancia del borde de la base a cada lindero declarado (mm, ≥ 0; 0: al ras), por lado global (D-154)."""
    principal, _ = ctx.axes()
    half = {"x": (geometry.length if principal == "x" else geometry.width) / 2,
            "y": (geometry.width if principal == "x" else geometry.length) / 2}
    center = {"x": geometry.center[0], "y": geometry.center[1]}
    gaps: dict[str, float] = {}
    for side, edge in side_limits(ctx.project.columns).items():
        axis = side[1]
        border = center[axis] + (half[axis] if side[0] == "+" else -half[axis])
        gaps[side] = round(abs(edge - border), 6) + 0.0
    return gaps

def _widening_helps(ctx: Context, geometry: Geometry) -> bool:
    """Si un ancho mayor puede dar más largo de desarrollo a las barras transversales (D-154): con la base al ras de un
    lindero transversal, crece solo hacia el lado libre, y eso sirve mientras el voladizo libre (desde la cara de las
    columnas) sea menor que el del lado del lindero; después, lo que falla es el lado del lindero y crecer no lo arregla."""
    _, transverse = ctx.axes()
    gaps = property_gaps(ctx, geometry)
    pinned = [side for side in (f"-{transverse}", f"+{transverse}") if side in gaps and gaps[side] < _TOUCH]
    if len(pinned) != 1:
        return True
    index = 0 if transverse == "x" else 1
    low, high = geometry.center[index] - geometry.width / 2, geometry.center[index] + geometry.width / 2
    first, last = _faces(ctx, transverse)
    lined, free = (first - low, high - last) if pinned[0][0] == "-" else (high - last, first - low)
    return free < lined

def widened(ctx: Context, geometry: Geometry, width: float) -> Geometry | None:
    """La base con otro ancho, centrada en la resultante transversal y corrida hacia dentro de los linderos (D-154): al
    crecer, crece hacia el lado libre; None si ese ancho no cabe entre los linderos."""
    _, transverse = ctx.axes()
    index = 0 if transverse == "x" else 1
    anchor = geometry.center[index] if geometry.cross is None else geometry.cross
    across = _fit(ctx, transverse, width, anchor, shrink=False)
    if across is None:
        return None
    middle = (across[0] + across[1]) / 2
    center = (middle, geometry.center[1]) if index == 0 else (geometry.center[0], middle)
    return replace(geometry, width=width, center=center)

def _soil_ok(ctx: Context, geometry: Geometry) -> bool:
    footing = _footing(ctx, geometry, _placeholder(ctx))
    if footing is None:
        return False
    soil = ctx.project.soil
    service = combined_service_checks(ctx.profile, footing, soil)
    return all(check.status is Status.PASS for check in service) and not combined_factored_cases(footing, soil)[1]

def width_for(ctx: Context, geometry: Geometry) -> Geometry | None:
    """El menor ancho, al paso de la planta, con el que la base cumple la revisión geotécnica (presión, contacto,
    deslizamiento y volcamiento) y el equilibrio de los casos mayorados; None hasta plan_max."""
    design = ctx.design
    soil = ctx.project.soil
    loads = placement_loads(ctx)
    needed = sum(load.p for load in loads) / soil.allowable_pressure / geometry.length
    width = max(geometry.width, math.ceil(round(needed / design.plan_step, 9)) * design.plan_step)
    while width <= design.plan_max:
        candidate = widened(ctx, geometry, width)
        if candidate is None:  # no cabe entre los linderos (D-154)
            return None
        if _soil_ok(ctx, candidate):
            return candidate
        width += design.plan_step
    return None

_TWO_PARTS = 2


def cost_basis(ctx: Context) -> str:
    """De dónde sale el acero del costo (D-127): la cartilla si el proyecto declara detailing; si no, el estimado."""
    return COST_BASIS[ctx.project.detailing is not None]
