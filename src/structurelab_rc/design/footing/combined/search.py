"""Diseño de la zapata combinada (D-069, D-107, D-169): el precio, los espesores, la planta (T, L e I), el largo, cada f'c
y las tareas en paralelo, y el proyecto diseñado."""

import math
from collections.abc import Sequence
from concurrent.futures import ProcessPoolExecutor
from dataclasses import replace

from structurelab_rc.codes.registry import PROFILES
from structurelab_rc.design.footing.combined.geometry import (
    _EXTRA_LENGTHS,
    _MM3_PER_M3,
    _SPACING_TOLERANCE,
    _TOUCH,
    CombinedDesignResult,
    CombinedSolution,
    Context,
    FcOption,
    Geometry,
    _column_line,
    _coordinate,
    _faces,
    _fit,
    _footing,
    _placeholder,
    _soil_ok,
    _widening_helps,
    cost_basis,
    geometry_for,
    placement,
    placement_loads,
    widened,
    width_for,
)
from structurelab_rc.design.footing.combined.reinforcement import CRACK_BASES, priced, reinforce
from structurelab_rc.model.catalog import RebarSpec
from structurelab_rc.model.design import (
    PLAN_OF,
    WEB_SHAPES,
    CombinedDesignColumn,
    CombinedDesignProject,
    side_limits,
)


def ordered(ctx: Context) -> list[CombinedDesignColumn]:
    """Las columnas en orden a lo largo de la dirección principal (y luego de la transversal)."""
    principal, transverse = ctx.axes()
    return sorted(ctx.project.columns, key=lambda column: (getattr(column, principal), getattr(column, transverse)))

def transplanted(ctx: Context, solution: CombinedSolution, source: Context) -> CombinedSolution:
    """La solución de un tipo (diseñada con las columnas de source) puesta bajo las columnas de ctx, de la misma familia
    (D-157): la base con la misma posición respecto a las columnas y el refuerzo de cada columna con su par en orden."""
    targets, origins = ordered(ctx), ordered(source)
    names = {origin.id: target.id for origin, target in zip(origins, targets, strict=True)}
    dx, dy = targets[0].x - origins[0].x, targets[0].y - origins[0].y
    _, transverse = ctx.axes()
    shift = dx if transverse == "x" else dy
    geometry = replace(solution.geometry, center=(solution.geometry.center[0] + dx, solution.geometry.center[1] + dy),
                       cross=None if solution.geometry.cross is None else solution.geometry.cross + shift)
    reinforcement = dict(solution.reinforcement)
    for key in ("dowels", "bands", "band_tops"):
        if isinstance(reinforcement.get(key), dict):
            reinforcement[key] = {names[column]: value for column, value in reinforcement[key].items()}
    return priced(ctx, solution.fc, geometry, reinforcement)

def _concrete_floor(ctx: Context, fc: float, geometry: Geometry) -> float:
    """Cota inferior del costo con esta geometría: solo el concreto (en la T, con el alma)."""
    columns = sum(column.cx * column.cy for column in ctx.project.columns)
    stem = 0.0 if geometry.beam is None else geometry.beam[0] * geometry.length * (geometry.beam[1] - geometry.h)
    volume = (geometry.area * geometry.h + stem + columns * ctx.design.pedestal_height) / _MM3_PER_M3
    return volume * ctx.design.prices.concrete(fc)

def _with_height(geometry: Geometry, value: float) -> Geometry:
    """La geometría con otro valor de la variable que recorre la búsqueda: el espesor o, en la T, el alto de la viga."""
    return replace(geometry, h=value) if geometry.beam is None else replace(geometry, beam=(geometry.beam[0], value))

def web_minimum(ctx: Context, height: float) -> float:
    """Ancho mínimo del alma de la T (D-109): cubre las columnas respecto a su eje, más web_margin a cada lado, al paso
    web_step. El eje es la resultante transversal en la T rectangular (el alma va centrada en la base) y la línea de las
    columnas en la no rectangular (D-170)."""
    design = ctx.design
    assert design.web_margin is not None and design.web_step is not None
    _, transverse = ctx.axes()
    if design.shape in PLAN_OF:
        cross = _column_line(ctx)
    else:
        cross = dict(zip(("x", "y"), placement(ctx, design.h_min, (0.0, height)), strict=True))[transverse]
    sides = [_coordinate(column, transverse) for column in ctx.project.columns]
    needed = max(2 * abs(t - cross) + c for t, c in sides) + 2 * design.web_margin
    return math.ceil(round(needed / design.web_step, 9)) * design.web_step

def _at_beam_height(ctx: Context, fc: float, extra: int, height: float) -> CombinedSolution | str:
    """T invertida (D-113): con este alto de viga, la zarpa desde h_min y el alma desde la mínima; la zarpa crece si fallan
    las aletas y el alma si fallan las dimensiones de la sección. Con planta trapezoidal o escalonada (D-170), cada
    zarpa y alma se dimensionan con la búsqueda de la planta (D-169), con el alma sobre la línea de las columnas."""
    design = ctx.design
    assert design.web_step is not None
    zarpa, web = design.h_min, web_minimum(ctx, height)
    if design.web_max is not None and web > design.web_max:
        return "h"  # las columnas no caben en el alma máxima declarada (D-136)
    plan = design.shape in PLAN_OF
    reached = 0.0  # el ancho de la base que ya pidieron el suelo y el desarrollo transversal: no baja (D-136)
    while True:
        if plan:
            result = _plan_sized(ctx, fc, zarpa, extra, (web, height))
        else:
            result, reached = _sized_from(ctx, fc, geometry_for(ctx, zarpa, extra, (web, height)), reached)
        if result == "zarpa" and zarpa + design.h_step <= min(design.h_max, height - design.h_step):
            zarpa += design.h_step
        elif result == "web" and isinstance(result, str):
            fits = plan or geometry_for(ctx, zarpa, extra, (web + design.web_step, height)) is not None
            too_wide = web + design.web_step > (design.web_max or design.plan_max)  # el ancho máximo declarado (D-136)
            if not fits or too_wide or web + design.web_step + 2 * design.cover > design.plan_max:
                return "h"
            web += design.web_step
        else:
            return "h" if result in ("zarpa", "web") else result

def _at_height(ctx: Context, fc: float, extra: int, h: float) -> CombinedSolution | str:
    """Solución de menor peso de refuerzo con este espesor (en la T, este alto de viga) y este largo, con el ancho mínimo
    del suelo o, si las barras transversales no se desarrollan, el siguiente que lo permita; "plan" si el largo no cabe,
    "soil" si el ancho no alcanza para el suelo, "h" si falta espesor."""
    if ctx.design.shape in WEB_SHAPES:
        return _at_beam_height(ctx, fc, extra, h)
    if ctx.design.shape in PLAN_OF:
        return _plan_sized(ctx, fc, h, extra)
    return _sized(ctx, fc, geometry_for(ctx, h, extra))

_SPLITS = (0.25, 0.5, 0.75)  # posiciones del límite de la T/L en la luz libre entre las columnas extremas (D-169)


_I_SPLITS = (0.2, 0.35)  # en la I, cada límite a esa fracción de la luz libre desde su columna extrema (D-169)


def _plan_sized(ctx: Context, fc: float, h: float, extra: int, beam: tuple[float, float] | None = None) -> CombinedSolution | str:
    """Planta trapezoidal o en T/L (D-169): con el largo mínimo que cubre las columnas (más extra pasos), dentro de los
    linderos, los anchos que llevan el centroide a la resultante con el área que pide el suelo, subiendo el área de a un
    paso hasta que cumpla la revisión geotécnica y el refuerzo; en la T/L, con cada posición del límite entre tramos, y se
    queda con la de menor costo. beam = (ancho del alma, alto de la viga) en la T invertida no rectangular (D-170); h es
    entonces el espesor de la zarpa."""
    design = ctx.design
    step = design.plan_step
    principal, transverse = ctx.axes()
    first, last = _faces(ctx, principal)
    length = math.ceil(round((last - first) / step, 9)) * step + extra * step
    along = _fit(ctx, principal, length, (first + last) / 2, shrink=True)
    if along is None or along[1] - along[0] > design.plan_max:
        return "plan"
    resultant = dict(zip(("x", "y"), placement(ctx, h, beam), strict=True))
    splits: tuple[tuple[float, ...] | None, ...] = (None,)
    if PLAN_OF[design.shape] == "stepped":  # la T/L (un límite) y la I (dos, con el tramo central más angosto)
        ordered = sorted(_coordinate(column, principal) for column in ctx.project.columns)
        inner = (ordered[0][0] + ordered[0][1] / 2 - along[0], ordered[-1][0] - ordered[-1][1] / 2 - along[0])
        clear = inner[1] - inner[0]
        def on_step(value: float) -> float:  # los límites entre tramos, al paso de la planta
            return round(value / step) * step

        splits = tuple(dict.fromkeys(
            (*((on_step(inner[0] + fraction * clear),) for fraction in _SPLITS),
             *((on_step(inner[0] + fraction * clear), on_step(inner[1] - fraction * clear)) for fraction in _I_SPLITS))))
    loads = placement_loads(ctx)
    best: CombinedSolution | str = "soil"
    for split in splits:
        frame = (along, resultant[principal], resultant[transverse], split)
        mean = max(_cover_width(ctx, resultant[transverse]), sum(load.p for load in loads) / ctx.project.soil.allowable_pressure
                   / (along[1] - along[0]))
        mean = math.ceil(round(mean / step, 9)) * step
        while mean <= design.plan_max:
            geometry = _plan_geometry(ctx, h, frame, mean, beam)
            if (geometry is not None and isinstance(best, CombinedSolution)
                    and _concrete_floor(ctx, fc, geometry) >= best.cost):
                break  # ni el concreto de esta planta (ni el de las más anchas) alcanza el mejor costo (D-136)
            if geometry is not None and _soil_ok(ctx, geometry):
                result = reinforce(ctx, fc, geometry)
                if result != "width":
                    best = _better(best, result)
                    break
            mean += step
    return best

def _better(best: CombinedSolution | str, result: CombinedSolution | str) -> CombinedSolution | str:
    """La solución de menor costo; sin solución todavía, la falla más informativa (la de la estructura antes que la del
    suelo)."""
    if isinstance(result, CombinedSolution):
        return result if not isinstance(best, CombinedSolution) or result.cost < best.cost else best
    return best if isinstance(best, CombinedSolution) or result == "soil" else result

def plan_widths(length: float, xbar: float, area: float, split: tuple[float, ...] | None,
                need: float) -> list[float] | None:
    """Los anchos que dan el área y ponen el centroide en x̄ (desde el borde negativo), sin redondear (D-169): el
    trapecio (split None: A = L·(B1 + B2)/2 y x̄ = L·(B1 + 2B2)/(3·(B1 + B2))), dos tramos con el límite en s
    (A = b1·s + b2·(L − s) y A·x̄ = b1·s²/2 + b2·(L − s)·(L + s)/2) o la I con límites s1 y s2 y el tramo central del
    ancho need (los dos extremos salen de las mismas dos condiciones). None si la I no queda más ancha en los extremos
    que en el centro."""
    if split is None:
        total = 2 * area / length
        second = total * (3 * xbar / length - 1)
        return [total - second, second]
    if len(split) == 1:
        (s,) = split
        second = 2 * area * (xbar - s / 2) / (length * (length - s))
        return [(area - second * (length - s)) / s, second]
    s1, s2 = split
    lengths = (s1, s2 - s1, length - s2)
    centres = (s1 / 2, (s1 + s2) / 2, (s2 + length) / 2)
    rest = area - need * lengths[1]  # lo que aportan los extremos al área y al momento
    moment = area * xbar - need * lengths[1] * centres[1]
    # b1·l1 + b2·l2 = rest y b1·l1·c1 + b2·l2·c2 = moment
    second = (moment - rest * centres[0]) / (lengths[2] * (centres[2] - centres[0]))
    first = (rest - second * lengths[2]) / lengths[0]
    if min(first, second) <= need:
        return None
    return [first, need, second]

def _cover_width(ctx: Context, cross: float) -> float:
    """El ancho que cubre las columnas centrado en cross (como la rectangular)."""
    _, transverse = ctx.axes()
    return max(2 * abs(t - cross) + c for t, c in (_coordinate(column, transverse) for column in ctx.project.columns))

def _plan_geometry(ctx: Context, h: float, frame: tuple[tuple[float, float], float, float, tuple[float, ...] | None],
                   mean: float, beam: tuple[float, float] | None = None) -> Geometry | None:
    """La planta con el ancho medio mean (área = mean × largo): los anchos que ponen el centroide en la resultante a lo
    largo (las fórmulas del trapecio o de los dos tramos), no menores que el que cubre las columnas y al paso de la
    planta; centrada en la resultante transversal o, si cruza un lindero transversal, con ese lado recto en él (D-169).
    Con alma (D-170), ningún ancho menor que el alma más el recubrimiento a cada lado; el alma va sobre la línea de las
    columnas y la planta que no la contiene se descarta. None si no cabe entre los linderos."""
    (low, high), along_resultant, cross, split = frame
    step = ctx.design.plan_step
    length = high - low
    xbar = along_resultant - low
    need = _cover_width(ctx, cross)
    if beam is not None:
        need = max(need, beam[0] + 2 * ctx.design.cover)
    area = mean * length
    widths = plan_widths(length, xbar, area, split, need)
    if widths is None:
        return None
    widths = [math.ceil(round(max(width, need) / step, 9)) * step for width in widths]
    if max(widths) > ctx.design.plan_max:
        return None
    _, transverse = ctx.axes()
    limits = side_limits(ctx.project.columns)
    low_limit, high_limit = limits.get(f"-{transverse}"), limits.get(f"+{transverse}")  # type: ignore[call-overload]
    # Simétrica respecto a su eje, que se corre lo mínimo para quedar dentro de los linderos transversales, como la
    # rectangular (D-154); si aun así no cabe, el lado que cruza queda recto en el lindero (trapecio de lado recto o L).
    shift = 0.0
    if low_limit is not None:
        shift = max(shift, max(low_limit - (cross - width / 2) for width in widths))
    if high_limit is not None:
        shift = min(shift, min(high_limit - (cross + width / 2) for width in widths)) if shift == 0.0 else shift
    edges = []
    for width in widths:
        bottom, top = shift - width / 2, shift + width / 2
        if high_limit is not None and cross + top > high_limit + _TOUCH:
            bottom, top = high_limit - cross - width, high_limit - cross
        if low_limit is not None and cross + bottom < low_limit - _TOUCH:
            return None  # no cabe entre los linderos
        edges.append({"low": round(bottom, 6), "high": round(top, 6)})
    if split is None:
        plan = {"shape": "trapezoid", "length": length, "start": edges[0], "end": edges[1]}
    else:
        bounds = (0.0, *split, length)
        plan = {"shape": "stepped", "parts": [{"length": round(b - a, 6), **edge}
                                              for a, b, edge in zip(bounds[:-1], bounds[1:], edges, strict=True)]}
    bottom, top = min(edge["low"] for edge in edges), max(edge["high"] for edge in edges)
    principal, _ = ctx.axes()
    middle, side = (low + high) / 2, cross + (bottom + top) / 2
    center = (middle, side) if principal == "x" else (side, middle)
    geometry = Geometry(length, top - bottom, h, center, beam, cross, plan, low)
    return geometry if _footing(ctx, geometry, _placeholder(ctx)) is not None else None

def _sized(ctx: Context, fc: float, geometry: Geometry | None) -> CombinedSolution | str:
    return _sized_from(ctx, fc, geometry, 0.0)[0]

def _sized_from(ctx: Context, fc: float, geometry: Geometry | None, reached: float) -> tuple[CombinedSolution | str, float]:
    """El refuerzo con el ancho mínimo del suelo, o el siguiente que desarrolle las barras transversales, desde reached
    (el ancho al que ya llegó la búsqueda con un alma o una zarpa menores: el que piden el suelo y el desarrollo de las
    aletas, (B − bw)/2, no baja al crecer el alma ni la zarpa, D-136); (resultado, ancho al que llegó)."""
    if geometry is None:
        return "plan", reached
    sized = width_for(ctx, geometry)
    if sized is None:
        return "soil", reached
    step, top = ctx.design.plan_step, ctx.design.plan_max
    while sized.width + step <= reached + _SPACING_TOLERANCE and sized.width + step <= top:
        wider = widened(ctx, sized, sized.width + step)  # sobre la malla de anchos del suelo, hasta el ya alcanzado
        if wider is None:  # los linderos no dejan crecer (D-154)
            break
        sized = wider
    result = reinforce(ctx, fc, sized)
    while result == "width" and sized.width + step <= top and _widening_helps(ctx, sized):
        wider = widened(ctx, sized, sized.width + step)  # más largo de desarrollo transversal
        if wider is None:
            break
        sized = wider
        result = reinforce(ctx, fc, sized)
    return ("h" if result == "width" else result), sized.width

def _heights(ctx: Context) -> list[float]:
    """Los valores que recorre la búsqueda: los espesores o, en la T invertida, los altos de la viga."""
    design = ctx.design
    low, step, high = design.h_min, design.h_step, design.h_max
    if design.shape in WEB_SHAPES:
        assert design.beam_h_min is not None and design.beam_h_step is not None and design.beam_h_max is not None
        low, step, high = design.beam_h_min, design.beam_h_step, design.beam_h_max
    count = int(round((high - low) / step)) + 1
    return [low + index * step for index in range(max(count, 1))]

def _for_length(ctx: Context, fc: float, extra: int) -> CombinedSolution | str:
    """La solución de menor costo con este largo: el menor espesor con solución, por bisección, y los mayores mientras el
    concreto solo no alcance el mejor costo (el ancho mínimo no decrece con el espesor). "plan" si el largo no cabe y
    "h" si no hay solución hasta h_max."""
    heights = _heights(ctx)
    first = _at_height(ctx, fc, extra, heights[0])
    if first == "plan":
        return "plan"
    best: CombinedSolution | None = first if isinstance(first, CombinedSolution) else None
    lowest = 0
    if best is None:
        low, high = 1, len(heights) - 1
        while low <= high:
            middle = (low + high) // 2
            result = _at_height(ctx, fc, extra, heights[middle])
            if isinstance(result, CombinedSolution):
                best, lowest, high = result, middle, middle - 1
            elif result == "soil":
                high = middle - 1
            else:
                low = middle + 1
    if best is None:
        return "h"
    for h in heights[lowest + 1 :]:
        if _concrete_floor(ctx, fc, _with_height(best.geometry, h)) >= best.cost:
            break
        result = _at_height(ctx, fc, extra, h)
        if isinstance(result, CombinedSolution) and result.cost < best.cost:
            best = result
    return best

_FAILURES = {"plan": "el largo necesario pasa de plan_max o la base no cabe entre los linderos (property_lines, D-154)",
             "soil": "ningun ancho hasta plan_max, dentro de los linderos, cumple la revision geotecnica",
             "h": "ningun espesor hasta h_max aprueba la verificacion estructural"}


def design_for_fc(ctx: Context, fc: float) -> FcOption:
    """La zapata de menor costo con este f'c entre las formas permitidas (shapes, D-169): cada una con su búsqueda; si
    ninguna tiene solución, los motivos de cada forma."""
    if len(ctx.design.shapes) == 1:
        return _design_shape(ctx, fc)
    return _cheapest(fc, ctx.design.shapes,
                     [_design_shape(replace(ctx, project=_shape_project(ctx.project, shape)), fc) for shape in ctx.design.shapes])

def _shape_project(project: CombinedDesignProject, shape: str) -> CombinedDesignProject:
    """El proyecto que diseña una sola de las formas permitidas (D-169)."""
    return project.model_copy(update={"combined_design": project.combined_design.model_copy(update={"shapes": (shape,)})})

def _cheapest(fc: float, shapes: Sequence[str], options: Sequence[FcOption]) -> FcOption:
    """La de menor costo entre las búsquedas de cada forma; si ninguna tiene solución, los motivos de cada una (D-169)."""
    if len(options) == 1:
        return options[0]
    solved = [option for option in options if option.solution is not None]
    if solved:
        return min(solved, key=lambda option: option.solution.cost if option.solution is not None else math.inf)
    return FcOption(fc, None, "; ".join(f"{shape}: {option.failure}" for shape, option in zip(shapes, options, strict=True)))

def _design_shape(ctx: Context, fc: float) -> FcOption:
    """La zapata de una forma, de menor costo con este f'c, entre el largo mínimo con solución y los _EXTRA_LENGTHS
    siguientes."""
    best: CombinedSolution | None = None
    failure = "h"
    extra, remaining = 0, None
    while remaining is None or remaining > 0:
        if best is not None and _length_floor(ctx, fc, extra) >= best.cost:
            break  # ni el concreto mínimo de este largo (ni de los mayores) alcanza el mejor costo (D-136)
        result = _for_length(ctx, fc, extra)
        if result == "plan":
            failure = "plan" if best is None and extra == 0 else failure
            break
        if isinstance(result, CombinedSolution):
            best = result if best is None or result.cost < best.cost else best
        else:
            failure = result
        if best is not None:
            remaining = _EXTRA_LENGTHS if remaining is None else remaining - 1
        extra += 1
    return FcOption(fc, best, None if best is not None else _FAILURES[failure])

def _length_floor(ctx: Context, fc: float, extra: int) -> float:
    """Cota inferior del costo de cualquier solución con este largo: el concreto con el menor espesor (en la T, el menor
    alto de viga y el alma mínima) y el ancho mínimo del suelo; infinito si el largo no cabe (D-136)."""
    design = ctx.design
    if design.shape in PLAN_OF:  # la planta se busca aparte (D-169, D-170): sin cota, se prueban los largos extra
        return 0.0
    beam = None
    if design.shape in WEB_SHAPES:
        assert design.beam_h_min is not None
        beam = (web_minimum(ctx, design.beam_h_min), design.beam_h_min)
    geometry = geometry_for(ctx, design.h_min, extra, beam)
    sized = None if geometry is None else width_for(ctx, geometry)
    return math.inf if sized is None else _concrete_floor(ctx, fc, sized)

Task = tuple[CombinedDesignProject, tuple[RebarSpec, ...], float, tuple[float, float] | None]


def _task_in_worker(task: tuple[CombinedDesignProject, tuple[RebarSpec, ...], float, tuple[float, float] | None, str]) -> FcOption:
    """Una búsqueda (proyecto, barras, f'c, posición de la base o None, base de la fisuración) en un proceso del pool: el
    perfil (módulos) no se copia entre procesos, se toma del registro. La solución lleva la base con que se buscó."""
    project, bars, fc, anchor, basis = task
    option = design_for_fc(Context(project, PROFILES[project.profile], bars, anchor, basis), fc)
    return option if option.solution is None else replace(option, solution=replace(option.solution, crack_basis=basis))

def design_tasks(tasks: Sequence[Task], workers: int = 1) -> tuple[FcOption, ...]:
    """Las búsquedas de design_for_fc, en orden; workers las reparte entre procesos (no cambia el resultado). Con varias
    formas permitidas, cada forma es una búsqueda aparte y se queda la de menor costo (D-169). Cada una corre con los dos
    fs de la fisuración y se queda la de menor costo (decisión del usuario, D-174)."""
    singles = [(_shape_project(project, shape), bars, fc, anchor, basis) for project, bars, fc, anchor in tasks
               for shape in project.combined_design.shapes for basis in CRACK_BASES]
    if workers > 1 and len(singles) > 1:
        with ProcessPoolExecutor(max_workers=min(workers, len(singles))) as pool:
            options = tuple(pool.map(_task_in_worker, singles))
    else:
        options = tuple(_task_in_worker(task) for task in singles)
    chosen, start = [], 0
    for project, _, fc, _ in tasks:
        shapes = project.combined_design.shapes
        per_shape = []
        for _ in shapes:
            own = options[start:start + len(CRACK_BASES)]
            start += len(CRACK_BASES)
            solved = [option for option in own if option.solution is not None]
            per_shape.append(min(solved, key=lambda option: option.solution.cost if option.solution is not None else math.inf)
                             if solved else own[0])
        chosen.append(_cheapest(fc, shapes, per_shape))
    return tuple(chosen)

def combined_result(ctx: Context, options: tuple[FcOption, ...]) -> CombinedDesignResult:
    """El resultado del diseño con la búsqueda de cada f'c: la solución de menor costo entre ellas (D-107)."""
    solved = [option.solution for option in options if option.solution is not None]
    return CombinedDesignResult(min(solved, key=lambda solution: solution.cost) if solved else None, options,
                                placement_loads(ctx)[0].case, cost_basis(ctx))

def design_combined(ctx: Context, workers: int = 1) -> CombinedDesignResult:
    """La zapata de menor costo entre los f'c de la lista (D-107); workers reparte los f'c entre procesos (no cambia el
    resultado)."""
    tasks = [(ctx.project, tuple(ctx.bars), fc, ctx.anchor) for fc in ctx.design.fc_options]
    return combined_result(ctx, design_tasks(tasks, workers))
