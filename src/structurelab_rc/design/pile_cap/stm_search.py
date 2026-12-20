"""Diseño de cabezales con el modelo de bielas y tirantes (fase F8b, D-209).

Cada candidata es un cabezal con method = "stm": el STM propone su armado (las franjas, la malla de fondo, los pasadores y
el anclaje del pilote, D-201 y D-203) y la verificación de D-138 lo aprueba. Los arreglos, los espesores y los f'c son
los del diseño por secciones (D-141, design/pile_cap/search.py); cambian el orden y la poda:

- las candidatas de un cabezal y un f'c (arreglo y espesor) se toman de menor a mayor cota inferior del costo (pilotes,
  concreto y retracción mínima, `search.lower_bound`), y la búsqueda para en la primera cuya cota no baja del mejor costo
  hallado: ninguna de las siguientes puede ganar, así que la poda no pierde el óptimo;
- un FAIL del STM con un espesor no cierra el arreglo: los FAIL del STM no bajan de forma monótona con h (D-204);
- lo geotécnico y lo declarado se revisan antes, con el cabezal provisional y sin el STM (`search.screened`);
- con varios procesos, las candidatas se evalúan en paralelo pero se toman en el orden de su cota: el resultado es el
  mismo que con uno solo mientras no se alcance el tope de tiempo;
- el tope de tiempo (stm.search_time_limit) es de toda la búsqueda y se reparte: cada cabezal y f'c recibe el tiempo que
  queda entre los que faltan (lo que no usa uno pasa a los siguientes), para que el primero no deje sin evaluar a los demás
  (medición de F8b). Al alcanzar el suyo queda la mejor solución hallada, con el aviso y las candidatas sin evaluar cuya
  cota está bajo su costo; sin solución, ese cabezal no tiene solución con ese f'c. Las evaluaciones en curso no se
  interrumpen: el tope puede excederse en lo que tardan (hasta una por proceso; en la medición, hasta 640 s).

Cada candidata que corre el STM y no cumple se clasifica (D-204): solo la cabida por cruces entre bielas (todas sus
fallas son «Biela: cabida» por superposición con otra biela) u otras fallas, con la verificación que manda.
"""

import math
import time
from collections import deque
from collections.abc import Callable, Sequence
from concurrent.futures import Executor, ProcessPoolExecutor
from dataclasses import dataclass
from typing import Any, Protocol

from structurelab_rc.codes.registry import PROFILES
from structurelab_rc.design.pile_cap import search
from structurelab_rc.design.pile_cap.search import (
    CROSSINGS,
    SOLUTION,
    STM_FAILURE,
    CapDesign,
    CapSolution,
    Context,
    DesignResult,
    StmPending,
    StmRecord,
    StmSearch,
    Trial,
    _Candidate,
)
from structurelab_rc.domain.check import Check
from structurelab_rc.domain.pile_cap.checks import cap_analysis, pile_cap_checks
from structurelab_rc.domain.status import Status
from structurelab_rc.domain.strut_and_tie.checks import STRUT_FIT
from structurelab_rc.model.catalog import RebarSpec
from structurelab_rc.model.pile_cap import PileCap
from structurelab_rc.model.pile_cap_design import DesignCap, PileCapDesignProject

_SEVERITY = {Status.FAIL: 3, Status.INCOMPLETE: 2, Status.BLOCKED: 1, Status.PASS: 0}
_OVERLAP, _OUTSIDE = "se superpone con la biela", "sale del prisma"  # las notas de solid_checks._fits
_REASONS = {"soil": search._REASONS["soil"], "declared": search._REASONS["declared"], "geometry": search._REASONS["geometry"],
            CROSSINGS: "solo la cabida por cruces entre bielas (D-204)"}
_WORKER: Context | None = None  # el contexto de cada proceso del pool, armado una vez por _start_worker


@dataclass(frozen=True)
class Discard:
    """Por qué una candidata no cumple (D-209): su categoría (soil, declared, CROSSINGS o STM_FAILURE), la verificación que
    manda y los nombres de las que fallan (sin los cruces)."""

    category: str
    check: str
    names: tuple[str, ...]


Outcome = CapSolution | Discard
Evaluate = Callable[[Context, _Candidate], Outcome]


class _Handle(Protocol):
    def result(self) -> Outcome: ...

    def cancel(self) -> bool: ...


@dataclass(frozen=True)
class _Lazy:
    """Una evaluación sin paralelo: corre cuando se pide su resultado."""

    evaluate: Evaluate
    ctx: Context
    candidate: _Candidate

    def result(self) -> Outcome:
        return self.evaluate(self.ctx, self.candidate)

    def cancel(self) -> bool:
        return True


@dataclass(frozen=True)
class _Screened:
    """Una candidata descartada por el filtro previo, sin el STM."""

    outcome: Discard

    def result(self) -> Outcome:
        return self.outcome

    def cancel(self) -> bool:
        return True


def stm_data(ctx: Context, candidate: _Candidate) -> dict[str, Any]:
    """La candidata en el formato de entrada del cabezal con method = "stm" (D-200): sin mallas, que propone el STM (D-201);
    con los pasadores mínimos del diseño por secciones (0.005·Ag y el aplastamiento, con dowel_bars y ends.dowels), que el
    STM aumenta si un tirante vertical lo pide (D-203): sin tirante vertical bajo la columna el STM no los propone; y con
    las opciones del STM del diseño sin su tope de tiempo; sin declarar reinforcement.bars, las barras de bars (D-209)."""
    data = search.cap_data(ctx, candidate, (search._provisional(ctx), None), search.least_dowels(ctx, candidate))
    del data["bottom"], data["top"]
    options = ctx.design.stm.model_dump(mode="json", exclude={"search_time_limit"})
    if "bars" not in ctx.design.stm.reinforcement.model_fields_set:
        options["reinforcement"]["bars"] = list(ctx.design.bars)
    return {**data, "method": "stm", "stm": options}


def screen(ctx: Context, candidate: _Candidate) -> str:
    """El filtro previo, sin el STM: "declared", "soil", "geometry" (el cabezal no se puede armar, p. ej. la columna no cabe)
    o "" si pasa."""
    try:
        return search.screened(ctx, candidate)[0]
    except ValueError:
        return "geometry"


def _crossing(check: Check) -> bool:
    """Una «Biela: cabida» que falla solo por superposición con otras bielas (D-204)."""
    return check.name == STRUT_FIT and _OVERLAP in check.note and _OUTSIDE not in check.note


def _ratio(check: Check) -> float:
    if check.demand is None or check.capacity is None or check.capacity <= 0:
        return math.inf
    return check.demand / check.capacity


def discard(failures: Sequence[Check]) -> Discard:
    """La categoría de una candidata que no cumple (D-209): un dato declarado o lo geotécnico primero; si todas sus fallas
    son cruces entre bielas, CROSSINGS (D-204); si no, STM_FAILURE con la verificación que manda: la de estado más severo y,
    entre ellas, la de mayor demanda/capacidad (sin razón, la primera)."""
    for category, prefixes in (("declared", search._DECLARED), ("soil", search._GEOTECHNICAL)):
        found = [check for check in failures if search._starts(check, prefixes)]
        if found:
            return Discard(category, found[0].name, tuple(sorted({check.name for check in found})))
    others = [check for check in failures if not _crossing(check)]
    if not others:
        return Discard(CROSSINGS, STRUT_FIT, ())
    governing = max(others, key=lambda check: (_SEVERITY[check.status], _ratio(check)))
    return Discard(STM_FAILURE, governing.name, tuple(sorted({check.name for check in others})))


def outcome_of(ctx: Context, candidate: _Candidate) -> Outcome:
    """La candidata con el STM: el STM propone el armado, la verificación lo aprueba y, si cumple, su costo con la cartilla
    del armado propuesto (D-209)."""
    basis = ctx.basis(candidate.fc)
    data = stm_data(ctx, candidate)
    cap = PileCap.model_validate(data)
    analysis = cap_analysis(basis, cap, ctx.project.soil)
    failures = search._failures(pile_cap_checks(basis, cap, ctx.project.soil, analysis))
    if failures:
        return discard(failures)
    proposed = analysis.stm.cap if analysis.stm is not None and analysis.stm.cap is not None else cap
    return search.priced(ctx, candidate, data, (proposed, analysis))


def _start_worker(project: PileCapDesignProject, bars: Sequence[RebarSpec]) -> None:
    global _WORKER  # noqa: PLW0603 - el contexto de cada proceso, como en design/footing/typologies
    _WORKER = Context(project, PROFILES[project.profile], bars)  # el perfil (módulos) no se copia entre procesos


def _in_worker(candidate: _Candidate) -> Outcome:
    assert _WORKER is not None
    return outcome_of(_WORKER, candidate)


def _ordered(ctx: Context, cap: DesignCap, fc: float) -> list[tuple[float, _Candidate]]:
    """Las candidatas (arreglo y espesor) de menor a mayor cota inferior del costo; a igual cota, en el orden de D-141."""
    found = [(search.lower_bound(ctx, arrangement, fc, h), index, _Candidate(cap, arrangement, fc, h))
             for index, (arrangement, h) in enumerate((arrangement, h) for group in search.arrangement_groups(ctx, cap)
                                                       for arrangement in group for h in search.heights(ctx.design))]
    return [(bound, candidate) for bound, _, candidate in sorted(found, key=lambda item: item[:2])]


@dataclass
class _Search:
    """El estado de la búsqueda de un cabezal y un f'c."""

    ordered: list[tuple[float, _Candidate]]
    records: list[StmRecord]
    solutions: dict[str, CapSolution]  # la mejor de cada arreglo
    best: CapSolution | None = None
    position: int = 0
    expired: bool = False

    @property
    def limit(self) -> float:
        return math.inf if self.best is None else self.best.cost


def _design_cap(ctx: Context, cap: DesignCap, fc: float, given: tuple[Callable[[_Candidate], _Handle], int],
                timing: tuple[Callable[[], float], float]) -> CapDesign:
    """El cabezal de menor costo con este f'c (D-209): las candidatas en orden de cota, hasta la poda o el tope de tiempo."""
    run, window = given
    clock, deadline = timing
    state = _Search(_ordered(ctx, cap, fc), [], {})
    queue: deque[tuple[float, _Candidate, _Handle]] = deque()
    while True:
        _fill(ctx, state, queue, (run, window), timing)
        if not queue or queue[0][0] >= state.limit:
            break
        if clock() > deadline:
            state.expired = True
            break
        bound, candidate, handle = queue.popleft()
        _take(state, bound, candidate, handle.result())
    for _, _, handle in queue:
        handle.cancel()
    pending = [(bound, candidate) for bound, candidate, _ in queue] + state.ordered[state.position:]
    timed_out = state.expired and any(bound < state.limit for bound, _ in pending)
    unevaluated = tuple(StmPending(candidate.arrangement, candidate.h, bound) for bound, candidate in pending
                        if timed_out and bound < state.limit)
    report = StmSearch(tuple(state.records), timed_out, unevaluated)
    failure = ""
    if state.best is None:
        failure = (f"Sin solucion para el cabezal '{cap.id}' con f'c = {fc:g} MPa y el STM dentro de los limites (hasta "
                   f"{ctx.design.max_piles} pilotes)" + (" antes del tope de tiempo de la busqueda" if timed_out else ""))
    return CapDesign(cap, state.best, _trials(state), failure, report)


def _fill(ctx: Context, state: _Search, queue: deque[tuple[float, _Candidate, _Handle]],
          given: tuple[Callable[[_Candidate], _Handle], int], timing: tuple[Callable[[], float], float]) -> None:
    """Entrega las siguientes candidatas en orden mientras haya procesos libres, su cota esté bajo el mejor costo y quede
    tiempo; las que no pasan el filtro previo entran a la cola ya resueltas."""
    run, window = given
    clock, deadline = timing
    while state.position < len(state.ordered) and sum(not isinstance(item[2], _Screened) for item in queue) < window:
        bound, candidate = state.ordered[state.position]
        if bound >= state.limit:
            return
        if clock() > deadline:
            state.expired = True
            return
        state.position += 1
        failure = screen(ctx, candidate)
        queue.append((bound, candidate, _Screened(Discard(failure, "", ())) if failure else run(candidate)))


def _take(state: _Search, bound: float, candidate: _Candidate, outcome: Outcome) -> None:
    if isinstance(outcome, CapSolution):
        state.records.append(StmRecord(candidate.arrangement, candidate.fc, candidate.h, bound, SOLUTION, cost=outcome.cost))
        name = candidate.arrangement.name
        if name not in state.solutions or outcome.cost < state.solutions[name].cost:
            state.solutions[name] = outcome
        if state.best is None or outcome.cost < state.best.cost:
            state.best = outcome
        return
    state.records.append(StmRecord(candidate.arrangement, candidate.fc, candidate.h, bound, outcome.category, outcome.check))


def _trials(state: _Search) -> tuple[Trial, ...]:
    """Por arreglo, en el orden en que se tomó por primera vez: su mejor solución o, por espesor, por qué no cumple."""
    out = []
    for name in dict.fromkeys(record.arrangement.name for record in state.records):
        own = [record for record in state.records if record.arrangement.name == name]
        if name in state.solutions:
            out.append(Trial(own[0].arrangement, own[0].fc, state.solutions[name], ""))
            continue
        reasons = "; ".join(f"h = {record.h:g}: {_REASONS.get(record.outcome, f'falla {record.check}')}" for record in own)
        out.append(Trial(own[0].arrangement, own[0].fc, None, reasons))
    return tuple(out)


def design_caps(ctx: Context, workers: int = 1, evaluate: Evaluate | None = None, clock: Callable[[], float] = time.monotonic,
                executor: Executor | None = None) -> DesignResult:
    """Todos los cabezales con cada f'c y el STM (D-209); gana el f'c de menor costo total. workers: candidatas evaluadas a
    la vez (con más de uno y sin executor, en procesos); evaluate, clock y executor reemplazan la evaluación, el reloj y el
    pool (pruebas)."""
    deadline = clock() + ctx.design.stm.search_time_limit
    own = evaluate or outcome_of
    if executor is not None:
        return _design(ctx, (lambda candidate: executor.submit(own, ctx, candidate), max(workers, 1)), (clock, deadline))
    if workers > 1 and evaluate is None:
        with ProcessPoolExecutor(workers, initializer=_start_worker, initargs=(ctx.project, tuple(ctx.bars))) as pool:
            return _design(ctx, (lambda candidate: pool.submit(_in_worker, candidate), workers), (clock, deadline))
    return _design(ctx, (lambda candidate: _Lazy(own, ctx, candidate), 1), (clock, deadline))


def _design(ctx: Context, given: tuple[Callable[[_Candidate], Any], int], timing: tuple[Callable[[], float], float]) -> DesignResult:
    """Los cabezales con cada f'c, en el orden de search.design_caps; cada par, con su parte del tiempo que queda."""
    clock, deadline = timing
    left = [len(ctx.project.caps) * len(ctx.design.fc_options)]

    def designer(ctx: Context, cap: DesignCap, fc: float) -> CapDesign:
        now = clock()
        own = now + max(deadline - now, 0.0) / left[0]
        left[0] -= 1
        return _design_cap(ctx, cap, fc, given, (clock, own))

    return search.design_caps(ctx, designer)
