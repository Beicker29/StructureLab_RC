"""Costo de las regiones de bielas y tirantes en 2D (D-228): concreto y acero de la cartilla por los precios declarados en
`stm_prices`. Oráculo: tests/oracles/derive_stm_cost.py."""

import json
from pathlib import Path
from typing import Any

import pytest
from frozen_examples import frozen
from stm_cases import deep_beam

from structurelab_rc.engine import report_file
from structurelab_rc.model.loader import ProjectLoadError, validate_input
from structurelab_rc.model.project import Project

ORACLE = json.loads((Path(__file__).parent / "oracles" / "mechanics" / "stm_cost.json").read_text(encoding="utf-8"))
PRICES = ORACLE["prices"]


def _project(profile: str = "aci-318-25", **extra: Any) -> dict[str, Any]:
    return deep_beam(profile, quantity=ORACLE["units"]) | {"detailing": {"stock_length_mm": 6000.0}} | extra


def _run(folder: Path, data: dict[str, Any]) -> tuple[dict[str, Any], str]:
    path = folder / "viga.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    report_file(path, folder / "salida")
    results = json.loads((folder / "salida" / "resultado.json").read_text(encoding="utf-8"))
    return results["stm_regions"][0]["detailing"], (folder / "salida" / "memoria.txt").read_text(encoding="utf-8")


def test_the_cost_of_the_region_matches_the_oracle(tmp_path: Path) -> None:
    detailing, memoir = _run(tmp_path, _project(stm_prices=PRICES))
    assert [(row["designation"], row["count"], row["cut_length [mm]"]) for row in detailing["rows"]] == [
        (group["designation"], group["count"], group["cut_length"]) for group in ORACLE["groups"]]
    assert detailing["cost"] == pytest.approx(ORACLE["cost"], abs=0.01)
    assert detailing["total"]["cost"] == pytest.approx(ORACLE["total_cost"], abs=0.01)
    assert "Costo" in memoir
    for value in (ORACLE["cost"]["total"], ORACLE["total_cost"]["total"]):
        assert f"{value:,.0f}".replace(",", " ") in memoir


def test_without_prices_there_is_no_cost(tmp_path: Path) -> None:
    detailing, memoir = _run(tmp_path, _project("nsr-10"))
    assert "cost" not in detailing and "cost" not in detailing["total"]
    assert "Costo" not in memoir


def test_the_same_prices_apply_to_both_profiles(tmp_path: Path) -> None:
    detailing, _ = _run(tmp_path, _project("nsr-10", stm_prices=PRICES))
    cost = detailing["cost"]
    assert cost["concrete"] == pytest.approx(ORACLE["cost"]["concrete"], abs=0.01)
    assert cost["total"] == pytest.approx(cost["concrete"] + cost["steel"], abs=0.02)
    assert cost["steel"] == pytest.approx(detailing["steel [kg]"] * PRICES["steel_per_kg"], rel=1e-3)


def _error(data: dict[str, Any]) -> str:
    with pytest.raises(ProjectLoadError) as caught:
        validate_input(data, Project)
    return " ".join(error.message for error in caught.value.errors)


def test_the_prices_need_the_regions_the_schedule_and_the_price_of_the_concrete() -> None:
    without_detailing = {key: value for key, value in _project(stm_prices=PRICES).items() if key != "detailing"}
    assert "detailing" in _error(without_detailing)
    other_fc = PRICES | {"concrete_per_m3": {"35": 700000.0}}
    assert "28" in _error(_project(stm_prices=other_fc))
    beam = frozen("aci_318_25", "vigas", "viga_rectangular.json").read_text(encoding="utf-8")
    only_beams = json.loads(beam) | {"stm_prices": PRICES, "detailing": {"stock_length_mm": 6000.0}}
    assert "stm_regions" in _error(only_beams)
