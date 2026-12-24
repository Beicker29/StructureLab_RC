"""El armado del STM del cabezal (D-224): las franjas van solo de pilote a pilote y la malla toma tirantes solo si con ellas no hay
equilibrio (los casos resueltos a mano, en test_stm_steel_lines.py)."""

import json
import math
from itertools import combinations
from typing import Any

import pytest
from frozen_examples import frozen
from test_pile_cap_stm import _model
from test_pile_cap_stm_search import ORACLE, _context, _data

from structurelab_rc.design.pile_cap import search, stm_search
from structurelab_rc.design.pile_cap.stm import ProposedBand
from structurelab_rc.domain.pile_cap.checks import cap_analysis
from structurelab_rc.domain.pile_cap.stm import CapStm
from structurelab_rc.domain.status import Status
from structurelab_rc.model.pile_cap import PileCap
from structurelab_rc.reporting.document.pile_cap import _cap_stm_reinforcement
from structurelab_rc.reporting.results import _proposal_data


def _along_piles(cap: PileCap, band: ProposedBand) -> bool:
    def aside(p: tuple[float, float], a: Any, b: Any) -> float:
        return abs((b.x - a.x) * (p[1] - a.y) - (b.y - a.y) * (p[0] - a.x)) / math.dist((a.x, a.y), (b.x, b.y))

    return any(max(aside(band.start, a, b), aside(band.end, a, b)) <= 1.0 for a, b in combinations(cap.piles, 2))


def _two_piles(height: float) -> CapStm:
    """El cabezal de dos pilotes del oráculo de costo, con sus cargas verticales."""
    case = json.loads(ORACLE.read_text(encoding="utf-8"))["case"]
    ctx = _context(_data(**case["design"]))
    arrangement = next(item for item in search.candidates(ctx, case["piles"]) if item.name == case["arrangement"])
    candidate = search._Candidate(ctx.project.caps[0], arrangement, case["fc"], height)
    data = stm_search.stm_data(ctx, candidate)
    for column in data["columns"]:
        column["loads"] = [load for load in column["loads"] if "EX" not in load["case"]]
    found = cap_analysis(ctx.basis(candidate.fc), PileCap.model_validate(data), ctx.project.soil).stm
    assert found is not None and found.cap is not None
    return found


@pytest.mark.parametrize("folder", ["aci_318_25", "nsr_10"])
def test_the_strips_of_three_piles_go_from_pile_to_pile(folder: str) -> None:
    """Con la columna y un pilote en tracción, el modelo libre (D-201) ponía franjas torcidas. Con h = 1000, el alto en que salían."""
    data = json.loads(frozen(folder, "cabezales", "cabezal_stm_tres_pilotes.json").read_text(encoding="utf-8"))
    data["pile_caps"][0]["h"] = 1000.0
    _, cap, _, analysis = _model(data)
    proposal = analysis.stm.reinforcement
    assert {band.face for band in proposal.bands} == {"inferior", "pilotes"}  # la capa de los pilotes que tiran, en vez de la cara superior
    assert len(proposal.bands) == 6 and all(_along_piles(cap, band) for band in proposal.bands)
    assert all(band.width == cap.pile.size for band in proposal.bands)
    assert proposal.mesh_ties == ()


def test_two_piles_take_the_push_across_with_the_top_mesh() -> None:
    """Con carga vertical cumple: una franja a lo largo y, a lo ancho, los tirantes de la malla superior."""
    found = _two_piles(1500.0)
    assert found.cap is not None and found.cap.top is not None
    assert found.status is Status.PASS
    assert len(found.reinforcement.bands) == 1 and _along_piles(found.cap, found.reinforcement.bands[0])
    ties = found.reinforcement.mesh_ties
    assert ties and {(tie.face, tie.direction) for tie in ties} == {("superior", "y")}
    for tie in ties:
        assert all(found.reinforcement.tie_bars[bar].designation == found.cap.top.y.designation for bar in tie.bars)


def test_the_mesh_ties_are_reported() -> None:
    found = _two_piles(1500.0)
    data = _proposal_data(found)
    assert [(tie["face"], tie["direction"]) for tie in data["mesh_ties"]] == [("superior", "y")] * 2
    assert all(tie["count"] > 0 and tie["designation"] == data["mesh"]["top"]["y"]["designation"] for tie in data["mesh_ties"])
    tables = [block for block in _cap_stm_reinforcement(data, True) if block.get("headers", [""])[0] == "Tirante"]
    assert len(tables) == 1 and len(tables[0]["rows"]) == 2
