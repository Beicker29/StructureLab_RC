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
                                     clear_spacing=case["clear_spacing"], max_layers=case["max_layers"])
    common, choices = choose_bars(case["required"], case["lengths"], case["thickness"], reinforcement, CATALOG,
                                  cover=case["cover"], layer_spacing=case["layer_spacing"])
    assert common == case["common"]
    assert [list(choice) for choice in choices] == case["choices"]


def _deep_beam(**changes: Any) -> tuple[Basis, RegionAnalysis]:
    project = validate_input(deep_beam("aci-318-25", **changes), Project)
    basis = Basis(PROFILES[project.profile], project.materials, BARS, project.seismic.level)
    return basis, region_analysis(basis, project.stm_regions[0])


def test_an_override_replaces_the_automatic_choice_and_a_lost_one_warns() -> None:
    reinforcement = {"bars": ["#5", "#6", "#8"], "overrides": [{"point": [1500.0, 75.0], "designation": "#8", "count": 4},
                                                                {"point": [1500.0, 800.0], "designation": "#5", "count": 2}]}
    basis, analysis = _deep_beam(reinforcement=reinforcement)
    selection = select_ties(analysis, basis)
    bottom = [choice for choice in selection.choices if choice.override]
    assert len(bottom) == 1 and (bottom[0].designation, bottom[0].count) == ("#8", 4)
    assert any("1500" in warning and "800" in warning for warning in selection.warnings)


def test_ties_that_do_not_fit_fail_with_the_way_out() -> None:
    """Ajuste del usuario: sin designación que quepa ni con max_layers capas, «Tirante: area» da FAIL con la salida en la
    nota (D-194, D-197)."""
    basis, analysis = _deep_beam(thickness=120.0, reinforcement={"bars": ["#5"], "min_count": 2, "side_cover": 40.0,
                                                                  "clear_spacing": 40.0})
    selection = select_ties(analysis, basis)
    assert selection.unfit
    checks = region_checks(basis, analysis, selection.tie_bars, selection.unfit, selection.warnings)
    area = [check for check in checks if check.name == "Tirante: area" and check.member.endswith(f"barra {next(iter(selection.unfit))}")]
    assert area and area[0].status is Status.FAIL
    assert "aumentar el espesor" in area[0].note and "max_layers" in area[0].note


def _two_layers(**changes: Any) -> tuple[Basis, RegionAnalysis]:
    """Viga de 230 mm con barras #5 a 25 mm libres y la malla #4 en las dos caras (dos barras por cara, D-221): el tirante inferior
    (812 mm², 5 #5) no cabe en una capa (179.5 > 230 − 2·40 − 4·12.7 = 99.2 mm) y sí en dos de 3 (97.7 mm; capa exterior a
    81.6 ≥ 40 mm de la cara con el centroide a 110 mm)."""
    reinforcement = {"bars": ["#5"], "min_count": 2, "side_cover": 40.0, "clear_spacing": 25.0, **changes}
    return _deep_beam(thickness=230.0, cover=110.0, reinforcement=reinforcement)


def test_a_tie_that_does_not_fit_in_one_layer_takes_two() -> None:
    """D-197: con max_layers = 2 (por omisión), el tirante que no cabe en una capa va en dos capas iguales y alineadas,
    con el centroide en `cover`; con max_layers = 1 no cabe."""
    basis, analysis = _two_layers()
    selection = select_ties(analysis, basis)
    two = [choice for choice in selection.choices if choice.layers == 2]
    assert two and all(choice.fits and choice.count % 2 == 0 for choice in two)
    assert all(selection.tie_bars[choice.bar].layers == 2 for choice in two)
    assert not selection.unfit
    basis, analysis = _two_layers(max_layers=1)
    assert select_ties(analysis, basis).unfit


def test_the_number_of_layers_is_one_per_chain() -> None:
    """Ajuste del usuario: el número de capas es único por cadena (barra continua, D-196): si un tramo necesita dos capas,
    toda la cadena lleva dos."""
    basis, analysis = _two_layers()
    selection = select_ties(analysis, basis)
    for index in range(len(selection.chains)):
        layers = {choice.layers for choice in selection.choices if choice.chain == index}
        assert len(layers) == 1, (index, layers)
    assert any(choice.layers == 2 for choice in selection.choices)


def test_min_layer_spacing_in_both_profiles() -> None:
    """ACI 25.2.2 y NSR C.7.6.2: separación libre mínima de 25 mm entre capas paralelas."""
    for name in ("aci-318-25", "nsr-10"):
        development = PROFILES[name].development
        assert development.min_layer_spacing() == 25.0
        assert development.clauses()["layer_spacing"]
