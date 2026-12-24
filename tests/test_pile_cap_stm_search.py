"""Diseño de cabezales con el STM (fase F8b, D-209): entrada, clasificación de los descartes (D-204), la poda por la cota
inferior frente a la búsqueda exhaustiva, el orden determinista con varios procesos, el tope de tiempo, el aviso de los
descartes por cruces y el costo de una candidata contra el oráculo independiente
(tests/oracles/derive_pile_cap_stm_cost.py).

Las pruebas de la búsqueda reemplazan la evaluación del STM (de 4 s a 6 min por candidata, D-204) por una de costo
conocido; la del costo corre el STM real en un cabezal de dos pilotes (unos 5 s)."""

import copy
import json
import random
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

import pytest
from frozen_examples import frozen
from pydantic import ValidationError

from structurelab_rc.codes.registry import PROFILES
from structurelab_rc.design.pile_cap import search, stm_search
from structurelab_rc.domain.check import Check
from structurelab_rc.domain.pile_cap.checks import EMBEDMENT, cap_analysis
from structurelab_rc.domain.pile_cap.service import PILE_COMPRESSION
from structurelab_rc.domain.status import Status
from structurelab_rc.domain.strut_and_tie.checks import STRUT_FIT
from structurelab_rc.model.pile_cap import PileCap
from structurelab_rc.model.pile_cap_design import PileCapDesignProject
from structurelab_rc.setup import load_engine

ORACLE = Path(__file__).parent / "oracles" / "aci_318_25" / "derived_pile_cap_stm_cost.json"
_HYPOTHESIS = "Hipotesis del modulo: ..."


def _data(**design: Any) -> dict[str, Any]:
    """El diseño de cabezal_columna (ACI) con el STM: solo CP1, f'c = 28 MPa, de 2 a 6 pilotes y h de 800 a 1100."""
    data: dict[str, Any] = json.loads(frozen("aci_318_25", "cabezales", "diseno_cabezal_columna.json").read_text(encoding="utf-8"))
    data["seismic"] = {"level": "ordinary", "justification": "Prueba: el STM en el sistema sismorresistente no esta implementado."}
    data["caps"] = data["caps"][:1]
    # D-213: con el STM se declaran las barras; D-215: con 500 el concreto bajo la columna no resiste
    data["caps"][0]["column"].update(cx=600.0, cy=600.0, bars={"designation": "#8", "count": 8})
    data["pile_cap_design"] |= {"method": "stm", "stm": {}, "fc_options": [28.0], "max_piles": 6,
                                "h_min": 800.0, "h_max": 1100.0, "h_step": 100.0, **design}
    return data


def _context(data: dict[str, Any]) -> search.Context:
    project = PileCapDesignProject.model_validate(data)
    return search.Context(project, PROFILES[project.profile], load_engine().bars)


# --- Entrada ---


def test_sections_is_the_default_method() -> None:
    data = _data()
    del data["pile_cap_design"]["method"], data["pile_cap_design"]["stm"]
    assert _context(data).design.method == "sections"


def test_stm_design_requires_detailing() -> None:
    data = _data()
    del data["detailing"], data["drawing"]
    with pytest.raises(ValidationError, match="detailing"):
        PileCapDesignProject.model_validate(data)


def test_stm_design_uses_one_model_per_scenario() -> None:
    """D-218: no hace falta declararlo y el modelo único no se admite."""
    assert PileCapDesignProject.model_validate(_data(stm={})).pile_cap_design.stm.combinations == "scenarios"
    with pytest.raises(ValidationError, match="D-218"):
        PileCapDesignProject.model_validate(_data(stm={"combinations": "joint"}))


def test_stm_design_requires_the_column_bars() -> None:
    data = _data()
    del data["caps"][0]["column"]["bars"]
    with pytest.raises(ValidationError, match="column.bars"):
        PileCapDesignProject.model_validate(data)


def test_stm_data_lets_the_stm_propose_the_reinforcement() -> None:
    ctx = _context(_data())
    arrangement = search.candidates(ctx, 4)[0]
    data = stm_search.stm_data(ctx, search._Candidate(ctx.project.caps[0], arrangement, 28.0, 900.0))
    assert data["method"] == "stm" and "bottom" not in data and "top" not in data
    column = data["columns"][0]  # D-213: las barras de la columna, declaradas; los pasadores los agrega el STM si faltan
    assert column["bars"] == {"designation": "#8", "count": 8} and column.get("dowels") is None
    assert "search_time_limit" not in data["stm"]
    assert data["stm"]["reinforcement"]["bars"] == list(ctx.design.bars)  # sin declararlas, las barras del diseño
    cap = PileCap.model_validate(data)
    assert cap.method == "stm" and cap.stm.combinations == "scenarios"


# --- Clasificación de los descartes ---


def _fail(name: str, note: str = "", ratio: float | None = None, status: Status = Status.FAIL) -> Check:
    if ratio is None:
        return Check(name, status, member="CP1", note=note)
    return Check(name, status, member="CP1", demand=ratio, capacity=1.0, note=note)


def test_only_crossings_is_its_own_category() -> None:
    crossings = [_fail(STRUT_FIT, f"barra 3: se superpone con la biela 7; {_HYPOTHESIS}"),
                 _fail(STRUT_FIT, f"E2: barra 5: se superpone con la biela 2; se superpone con la biela 9; {_HYPOTHESIS}")]
    found = stm_search.discard(crossings)
    assert (found.category, found.check) == (stm_search.CROSSINGS, STRUT_FIT)


def test_a_strut_outside_the_prism_is_not_a_crossing() -> None:
    found = stm_search.discard([_fail(STRUT_FIT, f"barra 3: la biela sale del prisma; se superpone con la biela 7; {_HYPOTHESIS}")])
    assert (found.category, found.check) == (stm_search.STM_FAILURE, STRUT_FIT)


def test_other_failures_report_the_governing_check() -> None:
    checks = [_fail(STRUT_FIT, f"barra 3: se superpone con la biela 7; {_HYPOTHESIS}"), _fail("Nudo", ratio=1.4),
              _fail("Biela", ratio=2.1), _fail("Tirante: franja", status=Status.INCOMPLETE)]
    found = stm_search.discard(checks)
    assert (found.category, found.check) == (stm_search.STM_FAILURE, "Biela")  # FAIL antes que INCOMPLETE; la mayor razón
    assert found.names == ("Biela", "Nudo", "Tirante: franja")  # sin los cruces, que se cuentan aparte


def test_soil_and_declared_failures_come_first() -> None:
    assert stm_search.discard([_fail("Nudo", ratio=3.0), _fail(PILE_COMPRESSION, ratio=1.1)]).category == "soil"
    assert stm_search.discard([_fail("Nudo", ratio=3.0), _fail(EMBEDMENT)]).category == "declared"


# --- La búsqueda, con una evaluación de costo conocido ---


def _fake(ctx: search.Context, candidate: search._Candidate) -> search.CapSolution | stm_search.Discard:
    """Descarta por cruces los espesores 900 y por otra falla los 1000; el resto cumple con un costo mayor que su cota."""
    step = round(candidate.h / 100) % 3
    if step == 0:
        return stm_search.Discard(stm_search.CROSSINGS, STRUT_FIT, ())
    if step == 1:
        return stm_search.Discard(stm_search.STM_FAILURE, "Nudo", ("Nudo",))
    bound = search.lower_bound(ctx, candidate.arrangement, candidate.fc, candidate.h)
    cost = 1.1 * bound + candidate.h + 10 * len(candidate.arrangement.name)
    return search.CapSolution(candidate.fc, candidate.arrangement, candidate.h, {"id": candidate.cap.id}, cost, 0.0, 0.0, 0.0)


def _exhaustive(ctx: search.Context) -> tuple[str, float, float]:
    cap = ctx.project.caps[0]
    found = []
    for group in search.arrangement_groups(ctx, cap):
        for arrangement in group:
            for h in search.heights(ctx.design):
                candidate = search._Candidate(cap, arrangement, 28.0, h)
                if stm_search.screen(ctx, candidate):
                    continue
                result = _fake(ctx, candidate)
                if isinstance(result, search.CapSolution):
                    found.append((result.cost, arrangement.name, h))
    cost, name, h = min(found)
    return name, h, cost


def test_pruned_search_finds_the_exhaustive_optimum() -> None:
    ctx = _context(_data())
    result = stm_search.design_caps(ctx, evaluate=_fake)
    best = result.caps[0].best
    assert best is not None
    assert (best.arrangement.name, best.h, best.cost) == pytest.approx(_exhaustive(ctx))
    report = result.caps[0].stm
    assert report is not None and not report.timed_out
    total = sum(len(group) for group in search.arrangement_groups(ctx, ctx.project.caps[0])) * len(search.heights(ctx.design))
    assert len(report.records) < total  # la poda corta antes del final
    assert all(record.bound < best.cost for record in report.records)  # nada con la cota sobre el óptimo se evaluó


def test_parallel_evaluation_gives_the_same_result() -> None:
    ctx = _context(_data())
    sequential = stm_search.design_caps(ctx, evaluate=_fake)
    rng = random.Random(7)

    def slow(ctx: search.Context, candidate: search._Candidate) -> search.CapSolution | stm_search.Discard:
        time.sleep(rng.random() * 0.02)  # terminan en otro orden que el de entrega
        return _fake(ctx, candidate)

    with ThreadPoolExecutor(4) as pool:
        parallel = stm_search.design_caps(ctx, workers=4, evaluate=slow, executor=pool)
    assert parallel.caps[0].best == sequential.caps[0].best
    assert parallel.caps[0].stm == sequential.caps[0].stm
    assert search.summary(parallel) == search.summary(sequential)


def test_time_limit_keeps_the_best_found_and_lists_the_rest() -> None:
    ctx = _context(_data(stm={"search_time_limit": 2.5}))
    now = [0.0]

    def timed(ctx: search.Context, candidate: search._Candidate) -> search.CapSolution | stm_search.Discard:
        now[0] += 1.0  # cada evaluación tarda 1 s
        return _fake(ctx, candidate)

    result = stm_search.design_caps(ctx, evaluate=timed, clock=lambda: now[0])
    design = result.caps[0] if result.fc is not None else result.options[0][1][0]
    report = design.stm
    assert report is not None and report.timed_out
    ran = [record for record in report.records if record.outcome in (stm_search.CROSSINGS, stm_search.STM_FAILURE, "solution")]
    assert len(ran) == 3
    assert report.unevaluated
    limit = design.best.cost if design.best is not None else float("inf")
    assert all(item.bound < limit for item in report.unevaluated)
    assert any("tope de tiempo" in warning for warning in search.warnings(result))


def test_without_any_solution_by_the_time_limit_the_design_fails() -> None:
    ctx = _context(_data(stm={"search_time_limit": 1e-9}))
    result = stm_search.design_caps(ctx, evaluate=_fake, clock=iter(range(10**6)).__next__)
    assert result.fc is None
    design = result.options[0][1][0]
    assert design.best is None and "tope de tiempo" in design.failure


def test_crossings_majority_is_warned() -> None:
    ctx = _context(_data(h_min=900.0, h_max=900.0))  # solo h = 900: todas se descartan por cruces
    result = stm_search.design_caps(ctx, evaluate=_fake)
    design = result.options[0][1][0]
    assert design.best is None
    assert design.stm is not None
    entry = search.summary(result)["options"][0]["caps"][0]["stm"]
    assert entry["discards"][stm_search.CROSSINGS] == entry["evaluated"] > 0
    assert entry["crossings_share"] == 1.0
    assert any("cruces" in warning and "D-204" in warning for warning in search.warnings(result))


def test_summary_counts_every_discard() -> None:
    ctx = _context(_data())
    result = stm_search.design_caps(ctx, evaluate=_fake)
    entry = search.summary(result)["options"][0]["caps"][0]["stm"]
    records = result.caps[0].stm.records  # type: ignore[union-attr]
    assert sum(entry["discards"].values()) + sum(1 for record in records if record.outcome == "solution") == len(records)
    assert entry["checks"] == {"Nudo": entry["discards"][stm_search.STM_FAILURE]}
    assert len(entry["candidates"]) == len(records)


# --- El costo de una candidata, contra el oráculo ---


@pytest.fixture(scope="module")
def oracle() -> dict[str, Any]:
    data: dict[str, Any] = json.loads(ORACLE.read_text(encoding="utf-8"))
    return data


def test_candidate_cost_matches_oracle(oracle: dict[str, Any]) -> None:
    """El costo de una candidata STM es el del concreto, la cartilla del armado que propone el STM (no la malla
    provisional) y los pilotes (D-209)."""
    case = oracle["case"]
    ctx = _context(_data(**case["design"]))
    arrangement = next(item for item in search.candidates(ctx, case["piles"]) if item.name == case["arrangement"])
    candidate = search._Candidate(ctx.project.caps[0], arrangement, case["fc"], case["h"])
    data = stm_search.stm_data(ctx, candidate)
    cap = PileCap.model_validate(data)
    basis = ctx.basis(candidate.fc)
    analysis = cap_analysis(basis, cap, ctx.project.soil)
    assert analysis.stm is not None and analysis.stm.cap is not None
    solution = search.priced(ctx, candidate, copy.deepcopy(data), (analysis.stm.cap, analysis))
    rows = sorted([row.piece.designation, row.piece.count, row.piece.cut_length]
                  for row in search.cap_schedule(ctx, candidate, (analysis.stm.cap, analysis)))
    assert rows == sorted(case["rows"])
    assert solution.concrete == pytest.approx(oracle["concrete_m3"], rel=1e-12)
    assert solution.steel == pytest.approx(oracle["steel_kg"], rel=1e-12)
    assert solution.piles == pytest.approx(oracle["piles_cost"], rel=1e-12)
    assert solution.cost == pytest.approx(oracle["cost"], rel=1e-12)


def test_time_limit_is_shared_among_the_caps() -> None:
    """El tope se reparte: cada cabezal y f'c recibe el tiempo que queda entre los que faltan, así que el primero no deja
    sin evaluar a los siguientes (medición de F8b, D-209)."""
    data = _data(stm={"search_time_limit": 10.0})
    data["caps"] = [data["caps"][0], {**data["caps"][0], "id": "CP2"}]
    ctx = _context(data)
    now = [0.0]

    def failing(ctx: search.Context, candidate: search._Candidate) -> search.CapSolution | stm_search.Discard:
        now[0] += 1.0
        return stm_search.Discard(stm_search.STM_FAILURE, "Nudo", ("Nudo",))

    result = stm_search.design_caps(ctx, evaluate=failing, clock=lambda: now[0])
    first, second = (design.stm for design in result.options[0][1])
    assert first is not None and second is not None
    assert len(first.evaluated) == 6  # hasta 10/2 = 5 s: las evaluaciones que empiezan en 0, 1, …, 5
    assert len(second.evaluated) == 5  # los 4 s que quedan: de 6 a 10
    assert first.timed_out and second.timed_out
