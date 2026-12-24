"""Lo que propone la envolvente del STM (fase F8a-2, D-203), decisiones del usuario:

- Anclaje por grupo (franja del cabezal o cadena 2D, una sola regla): recto → gancho de 90° → gancho de 180° → diámetro
  menor con más barras (capas de D-197 si hace falta); si nada alcanza, «Tirante: anclaje» FAIL con las salidas. Sin
  `end` declarado, automático; declarado, fijo. El largo disponible es el que mide la verificación.
- Tirantes verticales del cabezal: bajo la columna, sus barras (columns[].bars, obligatorias) y los pasadores que falten para 2 ×
  el mayor Ats,req de sus tirantes verticales, además del mínimo de siempre (D-213), vueltos a verificar.
  Sobre un pilote a tensión, el anclaje del pilote propuesto.

Validación: tests/oracles/mechanics/stm_anchorage.json y propiedades del flujo en los ejemplos congelados.
"""

import json
from pathlib import Path
from typing import Any

import pytest
from frozen_examples import frozen

from structurelab_rc.codes.registry import PROFILES
from structurelab_rc.design.pile_cap.stm import propose_dowels, propose_pile_anchorage
from structurelab_rc.design.strut_and_tie.anchorage import ENDS, anchor
from structurelab_rc.design.strut_and_tie.ties import select_ties
from structurelab_rc.domain.basis import Basis
from structurelab_rc.domain.pile_cap.checks import cap_analysis
from structurelab_rc.domain.status import Status
from structurelab_rc.domain.strut_and_tie.region import region_analysis, region_checks
from structurelab_rc.model.loader import validate_input
from structurelab_rc.model.project import Project
from structurelab_rc.setup import load_engine

ORACLE = json.loads((Path(__file__).parent / "oracles" / "mechanics" / "stm_anchorage.json").read_text(encoding="utf-8"))
BARS = load_engine().bars


@pytest.mark.parametrize("case", ORACLE["anchorage"], ids=[case["name"] for case in ORACLE["anchorage"]])
def test_the_anchorage_order_matches_the_oracle(case: dict[str, Any]) -> None:
    options = [tuple(option) for option in case["options"]]
    found = anchor(options, lambda name, end: case["required"][name][end], case["available"], case["fixed"])
    expected = case["expected"]
    assert (found.designation, found.count, found.layers, found.end, found.anchored) == (
        expected["designation"], expected["count"], expected["layers"], expected["end"], expected["anchored"])


def _cap_data(**column: Any) -> dict[str, Any]:
    data = json.loads(frozen("aci_318_25", "cabezales", "cabezal_stm_escenarios.json").read_text(encoding="utf-8"))
    data["pile_caps"][0]["columns"][0].update(column)
    return data


def _cap(data: dict[str, Any]) -> tuple[Basis, Any]:
    project = validate_input(data, Project)
    return Basis(PROFILES[project.profile], project.materials, BARS, project.seismic.level), project.pile_caps[0]


@pytest.mark.parametrize("case", ORACLE["dowels"], ids=[case["name"] for case in ORACLE["dowels"]])
def test_the_proposed_dowels_match_the_oracle(case: dict[str, Any]) -> None:
    declared = case["declared"]
    dowels = {"designation": declared[0], "count": declared[1], "end": "hook90"} if declared else None
    data = _cap_data(dowels=dowels, cx=500.0, cy=500.0)  # la columna del oráculo; el ejemplo lleva 600 (D-215)
    if dowels is None:
        data["pile_caps"][0]["columns"][0].pop("dowels")
    basis, cap = _cap(data)
    found, changed = propose_dowels(basis, cap, cap.columns[0], case["tie"], case["bars"])
    expected = case["expected"]
    assert found is not None
    assert (found.designation, found.count, changed) == (expected["designation"], expected["count"], expected["changed"])


@pytest.mark.parametrize("case", ORACLE["piles"], ids=[case["name"] for case in ORACLE["piles"]])
def test_the_proposed_pile_anchorage_matches_the_oracle(case: dict[str, Any]) -> None:
    declared = case["declared"]
    data = _cap_data()
    pile = data["pile_caps"][0]["pile"]
    if declared:
        pile["anchorage"] = {"designation": declared[0], "count": declared[1]}
    else:
        pile.pop("anchorage", None)
    basis, cap = _cap(data)
    found, changed = propose_pile_anchorage(basis, cap, case["tie"], case["bars"], case["min_count"])
    expected = case["expected"]
    assert (found.designation, found.count, changed) == (expected["designation"], expected["count"], expected["changed"])


# --- El cabezal con los pasadores propuestos ---


@pytest.fixture(scope="module")
def cap_stm() -> Any:
    basis, cap = _cap(_cap_data())
    soil = validate_input(_cap_data(), Project).pile_soil
    assert soil is not None
    analysis = cap_analysis(basis, cap, soil)
    assert analysis.stm is not None
    return analysis.stm


def test_vertical_ties_under_the_column_get_enough_dowels(cap_stm: Any) -> None:
    """Las barras de la columna y los pasadores que toman la tracción cubren 2 × el mayor Ats,req de los tirantes verticales bajo la
    columna (D-201: el tirante toma la mitad; D-213: los dos grupos), el cabezal propuesto las lleva y sus tirantes verticales no
    fallan por área."""
    proposal = cap_stm.reinforcement
    columns = [item for item in proposal.verticals if item.source == "column"]
    assert columns, "el ejemplo con sismo tiene tirantes verticales bajo la columna"
    areas = {bar.designation: bar.area_mm2 for bar in BARS}
    carrying = [item for item in cap_stm.cap.columns[0].starters if item.tension]
    assert carrying and sum(item.count * areas[item.designation] for item in carrying) >= 2 * max(item.required for item in columns) - 1e-6
    vertical = {f"barra {item.bar}" for item in columns}
    failing = [c for c in cap_stm.checks if c.name == "Tirante: area" and c.status is Status.FAIL and c.note.split(":")[0] in vertical]
    assert not failing, failing


def test_without_column_bars_the_model_is_incomplete() -> None:
    """D-213 (decisión del usuario): ya no es un aviso; sin las barras de la columna no hay modelo."""
    data = _cap_data()
    data["pile_caps"][0]["columns"][0].pop("bars")
    basis, cap = _cap(data)
    soil = validate_input(data, Project).pile_soil
    assert soil is not None
    stm = cap_analysis(basis, cap, soil).stm
    assert stm is not None and stm.status is Status.INCOMPLETE
    assert "columns[].bars" in stm.checks[0].errors[0].message


def test_column_bars_smaller_than_the_dowels_give_a_warning() -> None:
    data = _cap_data(bars={"designation": "#5", "count": 4})
    basis, cap = _cap(data)
    soil = validate_input(data, Project).pile_soil
    assert soil is not None
    stm = cap_analysis(basis, cap, soil).stm
    assert stm is not None
    assert any("diseño de la columna" in warning for warning in stm.warnings)


def test_the_bands_choose_their_end(cap_stm: Any) -> None:
    """Cada franja lleva su extremo (automático: no hay `end` declarado en el ejemplo); un anclaje que falla dice las
    salidas."""
    assert all(band.bar_end in ENDS for band in cap_stm.reinforcement.bands)
    for check in cap_stm.checks:
        if check.name == "Tirante: anclaje" and check.status is Status.FAIL:
            assert "aumentar" in check.note


# --- La región 2D: la misma regla ---


def _region(end: str | None) -> tuple[Basis, Any]:
    data = json.loads(frozen("aci_318_25", "stm", "viga_gran_altura.json").read_text(encoding="utf-8"))
    reinforcement = data["stm_regions"][0]["reinforcement"]
    reinforcement.pop("end", None)
    if end is not None:
        reinforcement["end"] = end
    project = validate_input(data, Project)
    return Basis(PROFILES[project.profile], project.materials, BARS, project.seismic.level), project.stm_regions[0]


def test_region_ties_anchor_automatically() -> None:
    basis, region = _region(None)
    analysis = region_analysis(basis, region)
    selection = select_ties(analysis, basis)
    assert selection.choices and all(choice.end in ENDS for choice in selection.choices)
    checks = region_checks(basis, analysis, selection.tie_bars, selection.unfit, selection.warnings, selection.chains)
    for check in checks:
        if check.name == "Tirante: anclaje" and check.status is Status.FAIL:
            assert "aumentar" in check.note


def test_a_declared_end_is_fixed() -> None:
    basis, region = _region("hook180")
    selection = select_ties(region_analysis(basis, region), basis)
    assert {choice.end for choice in selection.choices} == {"hook180"}
    assert {bars.end for bars in selection.tie_bars.values()} == {"hook180"}

