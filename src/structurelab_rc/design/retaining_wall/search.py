"""Diseño del muro de contención en voladizo, etapa B1 (D-180).

El diseño no tiene fórmulas propias: propone muros y los aprueba con la verificación de D-173 a D-177
(`domain/retaining_wall/checks.retaining_wall_checks`). Para proponer el refuerzo usa los momentos del análisis (la
pantalla en la unión con la base, el talón y la puntera en la cara de la pantalla), el As requerido del perfil
(`domain/flexure_strength.required_area`) y los mínimos y separaciones máximas de cada pieza del perfil (los mismos
que revisa la verificación).

Orden de la búsqueda, por muro y f'c:
- las geometrías (puntera, talón, espesor de la base y de la pantalla, en los pasos declarados) de menor a mayor costo
  de concreto; se para cuando el concreto solo ya no puede ganar, y se salta una cuyo concreto más el acero mínimo
  (la retracción de la base y las horizontales de la pantalla) tampoco;
- la estabilidad y las presiones primero (no dependen del refuerzo ni de f'c);
- para las estables, el refuerzo de cada pieza por metro de muro, de menor a mayor peso, empezando por el que da el As
  requerido: se verifica todo y, mientras lo que falla sea de una pieza (flexión, mínimos, separaciones, agrietamiento,
  desarrollo, gancho de la corona), se pasa a la siguiente opción de esa pieza. Lo que no se arregla con barras
  (cortante, deformación neta, altura mínima, cargas) descarta la geometría. La corona prueba primero el gancho de 90° y
  luego el de 180° (D-175).
El costo es el del concreto y el acero (la cartilla si el proyecto declara detailing, D-127; si no, el estimado) en el
largo del muro (sin él, en 1 m), sin multiplicar por la cantidad (D-180).
"""

import math
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from functools import cached_property
from itertools import product
from typing import Any

from structurelab_rc.codes.registry import Profile
from structurelab_rc.design.footing.typologies import COST_BASIS, design_outputs
from structurelab_rc.detailing.schedule import schedule
from structurelab_rc.domain.basis import Basis
from structurelab_rc.domain.check import Check
from structurelab_rc.domain.flexure_strength import RectangularSection, required_area
from structurelab_rc.domain.retaining_wall import base as base_part
from structurelab_rc.domain.retaining_wall import stem as stem_part
from structurelab_rc.domain.retaining_wall.checks import retaining_wall_checks
from structurelab_rc.domain.retaining_wall.detailing import wall_concrete, wall_runs
from structurelab_rc.domain.retaining_wall.slab import STRIP
from structurelab_rc.domain.retaining_wall.stability import stability_checks
from structurelab_rc.domain.retaining_wall.stem import stem_demands
from structurelab_rc.domain.retaining_wall.thrust import stability_thrust, stem_thrust
from structurelab_rc.domain.status import Status
from structurelab_rc.model.catalog import RebarSpec
from structurelab_rc.model.layout import public
from structurelab_rc.model.project import Materials
from structurelab_rc.model.retaining_wall import RetainingSoil, RetainingWall
from structurelab_rc.model.retaining_wall_design import RetainingWallDesign, RetainingWallDesignProject, probe

PIECES = ("back", "front", "horizontal", "top", "bottom", "longitudinal")
_TRIES = 4  # separaciones que se prueban por designación en cada pieza (como D-178)
_MM2_PER_M2, _MM_PER_M = 1e6, 1000.0
Geometry = tuple[float, float, float, float]  # toe, heel, stem_thickness, base_thickness (mm)


def _steel_names() -> dict[str, str]:
    """La pieza cuyas barras arreglan cada verificación (por su nombre en domain/retaining_wall)."""
    names = {name: "back" for name in (stem_part.FLEXURE, stem_part.MINIMUM, stem_part.SPACING, stem_part.CRACK, base_part.DOWEL)}
    names |= {stem_part.FRONT_FLEXURE: "front", stem_part.FRONT: "front", stem_part.FRONT_SPACING: "front",
              stem_part.HORIZONTAL: "horizontal", stem_part.HORIZONTAL_SPACING: "horizontal",
              base_part.LONGITUDINAL: "longitudinal", base_part.LONGITUDINAL_SPACING: "longitudinal",
              base_part.HEEL_DEVELOPMENT: "top", base_part.TOE_DEVELOPMENT: "bottom",
              base_part.HEEL_BOTTOM_DEVELOPMENT: "bottom", base_part.TOE_TOP_DEVELOPMENT: "top",  # D-181
              base_part.TOP_HOOK: "top", base_part.BOTTOM_HOOK: "bottom",  # D-207
              stem_part.CROWN_BACK: "crown back", stem_part.CROWN_FRONT: "crown front"}
    for part, piece in ((base_part.HEEL, "top"), (base_part.TOE, "bottom")):
        names |= {f"{prefix} {part}": piece for prefix in ("Flexion", "Acero minimo", "Separacion maxima", "Separacion por agrietamiento")}
    for part, piece in ((base_part.HEEL_BOTTOM, "bottom"), (base_part.TOE_TOP, "top")):  # el momento invertido (D-181)
        names |= {f"{prefix} {part}": piece for prefix in ("Flexion", "Separacion por agrietamiento")}
    return names


_STEEL = _steel_names()


@dataclass(frozen=True)
class Context:
    """Lo que no cambia durante el diseño."""

    project: RetainingWallDesignProject
    profile: Profile
    bars: Sequence[RebarSpec]

    @property
    def design(self) -> RetainingWallDesign:
        return self.project.retaining_wall_design

    @cached_property
    def soil(self) -> RetainingSoil:
        return self.project.soil

    def basis(self, fc: float) -> Basis:
        m = self.project.materials
        materials = Materials(fc=fc, fy=m.fy, fyt=m.fyt, concrete=m.concrete, coating=m.coating, max_aggregate=m.max_aggregate)
        return Basis(self.profile, materials, self.bars, self.project.seismic.level)

    def spec(self, designation: str) -> RebarSpec:
        return next(bar for bar in self.bars if bar.designation == designation)


@dataclass(frozen=True)
class WallSolution:
    """Un muro aprobado: f'c, geometría y el muro en el formato de entrada (data, el del proyecto de verificación), con su
    costo, el volumen de concreto (m³) y el peso de acero (kg) en su largo."""

    fc: float
    geometry: Geometry
    data: dict[str, Any]
    cost: float
    concrete: float
    steel: float


@dataclass(frozen=True)
class Trial:
    """Una geometría estable probada con un f'c: su solución o por qué no tiene."""

    geometry: Geometry
    solution: WallSolution | None
    failure: str


@dataclass(frozen=True)
class WallDesign:
    """El diseño de un muro con un f'c: la solución de menor costo (None si ninguna cumple), las geometrías estables
    probadas, cuántas se descartaron por estabilidad y el motivo si no hay solución."""

    id: str
    best: WallSolution | None
    trials: tuple[Trial, ...]
    unstable: int
    failure: str = ""


def _length(raw: dict[str, Any]) -> float:
    """El largo del costo (mm): el del muro o, sin él, 1 m (D-180)."""
    length = raw.get("length")
    return float(length) if length is not None else _MM_PER_M


def geometries(design: RetainingWallDesign, raw: dict[str, Any]) -> list[Geometry]:
    """Las geometrías de los pasos declarados, de menor a mayor área de concreto de la sección, con puntera o talón y con
    los espesores que dejan espacio a los recubrimientos."""
    stem_height = float(raw["stem_height"])
    found = [(toe, heel, t, hb) for toe, heel, t, hb in product(design.toe.values(), design.heel.values(),
                                                                 design.stem_thickness.values(), design.base_thickness.values())
             if toe + heel > 0 and t > 2 * raw["stem_cover"] and hb > 2 * raw["base_cover"]]
    return sorted(found, key=lambda g: (g[2] * stem_height + (g[0] + g[2] + g[1]) * g[3], g))


def _section_area(geometry: Geometry, stem_height: float) -> float:
    toe, heel, t, hb = geometry
    return t * stem_height + (toe + t + heel) * hb


def _steel_floor(ctx: Context, geometry: Geometry, raw: dict[str, Any]) -> float:
    """Cota inferior del acero estimado (kg) en el largo, con los mínimos que revisa la verificación y la menor masa por
    área de las barras permitidas: las verticales de las dos caras de la pantalla (As mínimo y el de la cara exterior),
    las horizontales (la cuantía de cada cara), las transversales de la base (el As mínimo, en el talón y en la puntera
    si los hay) y la longitudinal (la retracción sobre su sección). Cada término es menor o igual que el de
    estimated_steel de toda solución aprobada."""
    toe, heel, t, hb = geometry
    fy, height, cover = ctx.project.materials.fy, float(raw["stem_height"]), float(raw["base_cover"])
    rules, footing = ctx.profile.retaining_wall, ctx.profile.footing
    specs = [ctx.spec(designation) for designation in ctx.design.bars]
    unit = min(spec.mass_kg_m / spec.area_mm2 for spec in specs) / _MM_PER_M  # kg/mm por mm²
    across = toe + t + heel - 2 * cover
    vertical = (rules.stem_min_reinforcement_ratio(fy) + rules.stem_front_ratio(fy)) * t * (height + hb - cover)
    horizontal = min(rules.stem_horizontal_ratio(fy, spec.diameter_mm) for spec in specs) * t * height
    transverse = footing.min_reinforcement_ratio(fy) * hb * across * ((heel > 0) + (toe > 0))
    longitudinal = footing.shrinkage_temperature_ratio(fy) * hb * across
    return (vertical + horizontal + transverse + longitudinal) * unit * _length(raw)


def _lower_bound(ctx: Context, geometry: Geometry, raw: dict[str, Any], fc: float) -> tuple[float, float]:
    """(costo del concreto, cota inferior del costo) de la geometría en el largo del costo."""
    concrete = _section_area(geometry, float(raw["stem_height"])) * _length(raw) / _MM2_PER_M2 / _MM_PER_M
    concrete_cost = concrete * ctx.design.prices.concrete(fc)
    return concrete_cost, concrete_cost + _steel_floor(ctx, geometry, raw) * ctx.design.prices.steel_per_kg


def wall_data(raw: dict[str, Any], geometry: Geometry, bars: dict[str, dict[str, Any]], crown: str) -> dict[str, Any]:
    """El muro en el formato de entrada del proyecto de verificación (D-173) con la geometría y el refuerzo."""
    toe, heel, t, hb = geometry
    return {**raw, "toe": toe, "heel": heel, "stem_thickness": t, "base_thickness": hb,
            "stem": {"back": bars["back"], "front": bars["front"], "horizontal": bars["horizontal"], "crown_end": crown},
            "base": {"top": bars["top"], "bottom": bars["bottom"], "longitudinal": bars["longitudinal"]}}


def _provisional(ctx: Context, raw: dict[str, Any], geometry: Geometry) -> RetainingWall:
    """El muro con barras provisionales: para la estabilidad y las demandas, que no dependen del refuerzo."""
    template = probe(raw, ctx.design)
    bars = {"back": template["stem"]["back"], **{piece: template["base"]["top"] for piece in PIECES if piece != "back"}}
    return RetainingWall.model_validate(wall_data(raw, geometry, bars, "hook180"))


def stable(ctx: Context, wall: RetainingWall) -> bool:
    """La estabilidad y las presiones de todos los casos de servicio cumplen (no dependen del refuerzo ni de f'c)."""
    return all(check.status is Status.PASS for check in stability_checks(ctx.profile, wall, ctx.soil, stability_thrust(wall, ctx.soil)))


def bar_choices(ctx: Context, basis: Basis, section: tuple[float, float, float],
                minimum: Callable[[float], float]) -> list[dict[str, Any]]:
    """Barras por metro de muro de una pieza, de menor a mayor peso: para cada designación, la separación (múltiplo del
    paso) que da max(As requerido, As mínimo) y hasta tres menores. section es (espesor, recubrimiento, Mu por franja de
    1 m); minimum, el As mínimo por franja con el diámetro de la barra. La separación máxima la aplica quien llama
    (_capped). Una designación cuya altura no alcanza el momento se omite."""
    thickness, cover, moment = section
    step = ctx.design.spacing_step
    options: list[tuple[float, dict[str, Any]]] = []
    for spec in (ctx.spec(designation) for designation in ctx.design.bars):
        depth = thickness - cover - spec.diameter_mm / 2
        needed = required_area(basis.profile, basis.materials, RectangularSection(STRIP, thickness), depth, max(moment, 0.0))
        if needed is None:
            continue
        area = max(needed, minimum(spec.diameter_mm))
        spacing = math.floor(spec.area_mm2 * STRIP / area / step) * step if area > 0 else math.inf
        options += [(spec.mass_kg_m / s, {"designation": spec.designation, "spacing": s})
                    for s in (spacing - index * step for index in range(_TRIES)) if s > spec.diameter_mm + step / 2]
    return [option for _, option in sorted(options, key=lambda option: (option[0], option[1]["designation"]))]


def _capped(options: list[dict[str, Any]], largest: float, step: float) -> list[dict[str, Any]]:
    """Las opciones con la separación llevada a la máxima (múltiplo del paso), sin repetir."""
    top = math.floor(largest / step) * step
    seen: list[dict[str, Any]] = []
    for option in options:
        item = {**option, "spacing": min(option["spacing"], top)}
        if item not in seen:
            seen.append(item)
    return seen


def piece_options(ctx: Context, basis: Basis, wall: RetainingWall) -> dict[str, list[dict[str, Any]]]:
    """Las opciones de barras de cada pieza con las demandas del muro (las mayores de los casos mayorados) y las reglas del
    perfil: la pantalla con el Mu de la unión, el talón y la puntera con el de su cara (D-180)."""
    fy, step = basis.materials.fy, ctx.design.spacing_step
    rules, footing = ctx.profile.retaining_wall, ctx.profile.footing
    t, hb = wall.stem_thickness, wall.base_thickness
    stem_mu = max((mu for _, _, mu in stem_demands(wall, ctx.soil, stem_thrust(wall, ctx.soil))), default=0.0)
    moments = base_part.base_moments(wall, ctx.soil, stability_thrust(wall, ctx.soil), "factored")
    base_min = footing.min_reinforcement_ratio(fy) * STRIP * hb
    given: dict[str, tuple[tuple[float, float, float], Callable[[float], float], float]] = {
        "back": ((t, wall.stem_cover, stem_mu), lambda _: rules.stem_min_reinforcement_ratio(fy) * STRIP * t, rules.stem_max_spacing(t)),
        "front": ((t, wall.stem_cover, 0.0), lambda _: rules.stem_front_ratio(fy) * STRIP * t, rules.stem_front_max_spacing(t)),
        "horizontal": ((t, wall.stem_cover, 0.0), lambda db: rules.stem_horizontal_ratio(fy, db) * STRIP * t / 2,
                       rules.stem_horizontal_max_spacing(t)),
        "top": ((hb, wall.base_cover, moments[base_part.HEEL] or 0.0), lambda _: base_min, footing.combined_max_bar_spacing(hb)),
        "bottom": ((hb, wall.base_cover, moments[base_part.TOE] or 0.0), lambda _: base_min, footing.combined_max_bar_spacing(hb)),
        "longitudinal": ((hb, wall.base_cover, 0.0), lambda _: footing.shrinkage_temperature_ratio(fy) * STRIP * hb / 2,
                         footing.shrinkage_temperature_max_spacing(hb)),
    }
    ends = {"back": ctx.design.ends.stem_foot, "top": ctx.design.ends.base, "bottom": ctx.design.ends.base,
            "longitudinal": ctx.design.ends.base}
    return {piece: [{**option, "end": ends.get(piece, "straight")}
                    for option in _capped(bar_choices(ctx, basis, section, minimum), largest, step)]
            for piece, (section, minimum, largest) in given.items()}


def _failures(checks: list[Check]) -> list[Check]:
    return [check for check in checks if check.status is not Status.PASS]


def reinforce(ctx: Context, fc: float, raw: dict[str, Any], geometry: Geometry) -> dict[str, Any] | str:
    """El muro (formato de entrada) con el refuerzo más liviano que aprueba toda la verificación con esta geometría, o el
    motivo por el que no hay: la verificación que no se arregla con barras, o la pieza que se quedó sin opciones."""
    basis = ctx.basis(fc)
    options = piece_options(ctx, basis, _provisional(ctx, raw, geometry))
    empty = [piece for piece, items in options.items() if not items]
    if empty:
        return f"ninguna barra alcanza el momento de {', '.join(empty)}"
    chosen = dict.fromkeys(PIECES, 0)
    crown = "hook90"
    while True:
        data = wall_data(raw, geometry, {piece: options[piece][chosen[piece]] for piece in PIECES}, crown)
        failures = _failures(retaining_wall_checks(basis, RetainingWall.model_validate(data), ctx.soil))
        if not failures:
            return data
        advance: set[str] = set()
        for failure in failures:
            piece = _STEEL.get(failure.name)
            if piece is None or failure.status is not Status.FAIL:
                return f"{failure.name}: {failure.status.value}"
            if piece.startswith("crown"):
                if crown == "hook90":
                    continue
                piece = piece.split()[1]
            advance.add(piece)
        if crown == "hook90" and any(_STEEL.get(failure.name, "").startswith("crown") for failure in failures):
            crown = "hook180"
        for piece in advance:
            chosen[piece] += 1
            if chosen[piece] >= len(options[piece]):
                return f"sin barras que cumplan en {piece}"


def priced(ctx: Context, fc: float, geometry: Geometry, data: dict[str, Any]) -> WallSolution:
    """La solución aprobada con su costo en el largo del muro: el acero de la cartilla si el proyecto declara detailing;
    si no, el estimado (barras rectas, D-127)."""
    wall = RetainingWall.model_validate(data)
    length = _length(data)
    detailing = ctx.project.detailing
    if detailing is not None:
        steel = sum(row.mass for row in schedule(wall.id, wall_runs(ctx.basis(fc), wall, ctx.soil), detailing.stock_length))
        concrete = wall_concrete(wall)
    else:
        steel = estimated_steel(ctx, wall) * length / _MM_PER_M
        concrete = _section_area(geometry, wall.stem_height) * length / _MM2_PER_M2 / _MM_PER_M
    cost = concrete * ctx.design.prices.concrete(fc) + steel * ctx.design.prices.steel_per_kg
    return WallSolution(fc, geometry, data, cost, concrete, steel)


def estimated_steel(ctx: Context, wall: RetainingWall) -> float:
    """Peso estimado del acero por metro de muro (kg), con barras rectas sin ganchos ni traslapos: las verticales de las
    dos caras de la pantalla desde la malla inferior de la base hasta la corona, las horizontales de cada cara en la
    altura de la pantalla, las transversales de la base de la puntera al talón menos los recubrimientos y las
    longitudinales de cada cara a lo ancho de la base."""
    stem, base = wall.stem, wall.base
    vertical = wall.stem_height + wall.base_thickness - wall.base_cover
    across = wall.base_width - 2 * wall.base_cover

    def unit(designation: str) -> float:  # kg/mm
        return ctx.spec(designation).mass_kg_m / _MM_PER_M

    mass = sum(_MM_PER_M / bars.spacing * vertical * unit(bars.designation) for bars in (stem.back, stem.front))
    mass += 2 * wall.stem_height / stem.horizontal.spacing * _MM_PER_M * unit(stem.horizontal.designation)
    mass += sum(_MM_PER_M / bars.spacing * across * unit(bars.designation) for bars in (base.top, base.bottom))
    mass += 2 * (math.floor(across / base.longitudinal.spacing + 1e-6) + 1) * _MM_PER_M * unit(base.longitudinal.designation)
    return mass


def design_wall(ctx: Context, raw: dict[str, Any], fc: float, stability: dict[Geometry, bool]) -> WallDesign:
    """El muro de menor costo con este f'c dentro de los límites; stability guarda la estabilidad de cada geometría entre
    los f'c (no depende de f'c)."""
    best: WallSolution | None = None
    trials: list[Trial] = []
    unstable = 0
    for geometry in geometries(ctx.design, raw):
        concrete_cost, bound = _lower_bound(ctx, geometry, raw, fc)
        if best is not None and concrete_cost >= best.cost:
            break  # las siguientes tienen más concreto
        if best is not None and bound >= best.cost:
            continue
        if geometry not in stability:
            stability[geometry] = stable(ctx, _provisional(ctx, raw, geometry))
        if not stability[geometry]:
            unstable += 1
            continue
        result = reinforce(ctx, fc, raw, geometry)
        if isinstance(result, str):
            trials.append(Trial(geometry, None, result))
            continue
        solution = priced(ctx, fc, geometry, result)
        trials.append(Trial(geometry, solution, ""))
        if best is None or solution.cost < best.cost:
            best = solution
    name = str(raw["id"])
    return WallDesign(name, best, tuple(trials), unstable, "" if best is not None else _no_solution(name, fc, trials, unstable))


def _no_solution(name: str, fc: float, trials: list[Trial], unstable: int) -> str:
    """Por qué no hay solución: las geometrías inestables y el motivo más frecuente de las estables."""
    reasons = [trial.failure for trial in trials]
    common = max(set(reasons), key=reasons.count) if reasons else ""
    detail = f"; el motivo mas frecuente de las estables: {common} ({reasons.count(common)} de {len(reasons)})" if common else ""
    return f"Sin solucion para el muro '{name}' con f'c = {fc:g} MPa dentro de los limites: {unstable} geometrias inestables{detail}"


@dataclass(frozen=True)
class DesignResult:
    """Los muros de cada f'c y el f'c elegido: el de menor costo total con solución para todos (un proyecto declara un
    solo concreto, D-180); None si ningún f'c resuelve todos."""

    options: tuple[tuple[float, tuple[WallDesign, ...]], ...]
    fc: float | None

    @property
    def walls(self) -> tuple[WallDesign, ...]:
        return next(designs for fc, designs in self.options if fc == self.fc)

    @property
    def cost(self) -> float:
        return sum(design.best.cost for design in self.walls if design.best is not None)


def design_walls(ctx: Context) -> DesignResult:
    """Todos los muros con cada f'c; gana el de menor costo total."""
    stability: list[dict[Geometry, bool]] = [{} for _ in ctx.project.retaining_walls]
    options = tuple((fc, tuple(design_wall(ctx, raw, fc, cache) for raw, cache in zip(ctx.project.retaining_walls, stability, strict=True)))
                    for fc in ctx.design.fc_options)
    feasible = [(sum(design.best.cost for design in designs if design.best is not None), fc) for fc, designs in options
                if all(design.best is not None for design in designs)]
    return DesignResult(options, min(feasible)[1] if feasible else None)


def designed_project(ctx: Context, result: DesignResult) -> dict[str, Any]:
    """Proyecto de verificación (formato de entrada) con los muros diseñados con el f'c elegido."""
    project = ctx.project
    materials = project.materials
    assert result.fc is not None
    fc, cost = result.fc, result.cost
    solutions = [design.best for design in result.walls if design.best is not None]
    return public({
        "description": f"{project.description} Diseño de muros en voladizo (D-180): {len(solutions)} muros, f'c = {fc:g} MPa, costo "
                       f"total {cost:.2f} (concreto y acero; acero: {COST_BASIS[project.detailing is not None]}, D-127).",
        "profile": project.profile,
        "seismic": project.seismic.model_dump(),
        "materials": {"fc": fc, "fy": materials.fy, "fyt": materials.fyt, "concrete": materials.concrete, "coating": materials.coating,
                      **({} if materials.max_aggregate is None else {"max_aggregate": materials.max_aggregate})},
        "retaining_soil": project.retaining_soil,
        "retaining_walls": [solution.data for solution in solutions],
        **design_outputs(project.detailing, project.drawing),
    })


def summary(result: DesignResult) -> dict[str, Any]:
    """El f'c elegido y, por f'c, las geometrías estables probadas de cada muro (resumen.json): su solución o por qué no
    tiene, y cuántas se descartaron por estabilidad."""
    return {"fc [MPa]": result.fc, "cost": None if result.fc is None else round(result.cost, 2),
            "options": [{"fc [MPa]": fc, "walls": [_wall_summary(design) for design in designs]} for fc, designs in result.options]}


def _geometry(geometry: Geometry) -> dict[str, float]:
    toe, heel, t, hb = geometry
    return {"toe [mm]": toe, "heel [mm]": heel, "stem_thickness [mm]": t, "base_thickness [mm]": hb}


def _wall_summary(design: WallDesign) -> dict[str, Any]:
    trials = []
    for trial in design.trials:
        entry: dict[str, Any] = _geometry(trial.geometry)
        solution = trial.solution
        if solution is None:
            entry["failure"] = trial.failure
        else:
            entry |= {"concrete [m3]": round(solution.concrete, 3), "steel [kg]": round(solution.steel, 1), "cost": round(solution.cost, 2)}
        trials.append(entry)
    best = design.best
    chosen = None if best is None else {**_geometry(best.geometry), "cost": round(best.cost, 2)}
    return {"id": design.id, "best": chosen, "failure": design.failure or None, "unstable": design.unstable, "trials": trials}
