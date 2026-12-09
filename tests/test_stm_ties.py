"""Selección de las barras de los tirantes del STM (fase F6a, D-194): designación común por volumen, menor área por
tirante, cabida en una capa, anulación por posición y avisos. Oráculo: tests/oracles/derive_stm_ties.py."""

import json
from pathlib import Path
from typing import Any

import pytest
from stm_cases import deep_beam

from structurelab_rc.codes.registry import PROFILES
from structurelab_rc.design.strut_and_tie.ties import choose_bars, select_ties
from structurelab_rc.domain.basis import Basis
from structurelab_rc.domain.status import Status
from structurelab_rc.domain.strut_and_tie.region import RegionAnalysis, region_analysis, region_checks
from structurelab_rc.model.catalog import RebarSpec
from structurelab_rc.model.loader import validate_input
from structurelab_rc.model.project import Project
from structurelab_rc.model.strut_and_tie import StmReinforcement
from structurelab_rc.setup import load_engine

ORACLE = json.loads((Path(__file__).parent / "oracles" / "mechanics" / "stm_ties.json").read_text(encoding="utf-8"))
CATALOG = tuple(RebarSpec(designation=d, diameter_mm=v["diameter_mm"], area_mm2=v["area_mm2"], mass_kg_m=1.0)
                for d, v in ORACLE["catalog"].items())
BARS = load_engine().bars


@pytest.mark.parametrize("case", ORACLE["cases"], ids=[case["id"] for case in ORACLE["cases"]])
def test_choice_matches_the_oracle(case: dict) -> None:
    reinforcement = StmReinforcement(bars=tuple(case["bars"]), min_count=case["min_count"], side_cover=case["side_cover"],
                                     clear_spacing=case["clear_spacing"])
    common, choices = choose_bars(case["required"], case["lengths"], case["thickness"], reinforcement, CATALOG)
    assert common == case["common"]
    assert [list(choice) for choice in choices] == case["choices"]


def _deep_beam(**changes: Any) -> tuple[Basis, RegionAnalysis]:
    project = validate_input(deep_beam("aci-318-25", **changes), Project)
    basis = Basis(PROFILES[project.profile], project.materials, BARS, project.seismic.level)
    return basis, region_analysis(basis, project.stm_regions[0])


def test_an_override_replaces_the_automatic_choice_and_a_lost_one_warns() -> None:
    reinforcement = {"bars": ["#5", "#6", "#8"], "overrides": [{"point": [1500.0, 75.0], "designation": "#8", "count": 4},
                                                                {"point": [1500.0, 800.0], "designation": "#5", "count": 2}]}
    _, analysis = _deep_beam(reinforcement=reinforcement)
    selection = select_ties(analysis, BARS)
    bottom = [choice for choice in selection.choices if choice.override]
    assert len(bottom) == 1 and (bottom[0].designation, bottom[0].count) == ("#8", 4)
    assert any("1500" in warning and "800" in warning for warning in selection.warnings)


def test_ties_that_do_not_fit_in_one_layer_fail_with_the_way_out() -> None:
    """Ajuste del usuario: sin designación que quepa en una capa, «Tirante: area» da FAIL con la salida en la nota."""
    basis, analysis = _deep_beam(thickness=120.0, reinforcement={"bars": ["#5"], "min_count": 2, "side_cover": 40.0,
                                                                  "clear_spacing": 40.0})
    selection = select_ties(analysis, BARS)
    assert selection.unfit
    checks = region_checks(basis, analysis, selection.tie_bars, selection.unfit, selection.warnings)
    area = [check for check in checks if check.name == "Tirante: area" and check.member.endswith(f"barra {next(iter(selection.unfit))}")]
    assert area and area[0].status is Status.FAIL
    assert "aumentar el espesor" in area[0].note
