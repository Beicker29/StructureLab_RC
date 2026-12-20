"""Diseño del muro en voladizo, etapa B1 (D-180): el costo contra su oráculo independiente, la solución diseñada aprobada
por la verificación, que en una rejilla chica ninguna geometría más barata pase (consistencia con la verificación del
propio paquete) y la validación del proyecto de diseño."""

import copy
import json
from pathlib import Path
from typing import Any

import pytest
from frozen_examples import frozen
from pydantic import ValidationError

from structurelab_rc.cli import main
from structurelab_rc.codes.registry import PROFILES
from structurelab_rc.design.retaining_wall import search
from structurelab_rc.domain.status import Status
from structurelab_rc.engine import design_retaining_walls_file, run_plan, run_project
from structurelab_rc.model.retaining_wall_design import RetainingWallDesignProject
from structurelab_rc.setup import load_engine

ORACLE = Path(__file__).parent / "oracles" / "mechanics" / "wall_cost.json"
BARS = load_engine().bars


def _raw(profile: str = "aci_318_25") -> dict[str, Any]:
    return json.loads(frozen(profile, "muros", "diseno_muro_voladizo.json").read_text(encoding="utf-8"))


def _context(raw: dict[str, Any]) -> search.Context:
    project = RetainingWallDesignProject.model_validate(raw)
    return search.Context(project, PROFILES[project.profile], BARS)


def _close(actual: float, expected: float, tolerance: float) -> bool:
    return abs(actual - expected) <= tolerance * max(abs(expected), 1.0)


def test_the_estimated_cost_matches_the_oracle() -> None:
    """Concreto (m³), acero estimado (kg) y costo de 1 m de muro, contra derive_wall_cost.py."""
    oracle = json.loads(ORACLE.read_text(encoding="utf-8"))
    raw = _raw() | {"detailing": None, "drawing": None}
    raw["retaining_wall_design"] = raw["retaining_wall_design"] | {"prices": {
        "concrete_per_m3": {"21": oracle["prices"]["concrete_per_m3"], "28": 1.0}, "steel_per_kg": oracle["prices"]["steel_per_kg"]}}
    ctx = _context(raw)
    for case in oracle["cases"]:
        wall = {**raw["retaining_walls"][0], "length": 1000.0, "stem_height": case["stem_height_mm"],
                "backfill_height": case["stem_height_mm"], "base_cover": case["base_cover_mm"]}
        bars = {piece: {"designation": name, "spacing": spacing, "end": "straight"} for piece, (name, spacing) in case["bars"].items()}
        geometry = (case["toe_mm"], case["heel_mm"], case["stem_thickness_mm"], case["base_thickness_mm"])
        solution = search.priced(ctx, 21.0, geometry, search.wall_data(wall, geometry, bars, "hook180"))
        expected = case["expected"]
        assert _close(solution.concrete, expected["concrete_m3_per_m"], oracle["tolerance_rel"]), case["id"]
        assert _close(solution.steel, expected["steel_kg_per_m"], oracle["tolerance_rel"]), case["id"]
        assert _close(solution.cost, expected["cost_per_m"], oracle["tolerance_rel"]), case["id"]


def test_the_designed_wall_passes_the_verification(tmp_path: Path) -> None:
    """design-retaining-walls deja proyecto.json y resumen.json; el muro diseñado está dentro de los límites, usa un f'c de
    los evaluados y su verificación da PASS en todo."""
    path = frozen("aci_318_25", "muros", "diseno_muro_voladizo.json")
    assert run_plan(path).kind == "retaining_wall_design"
    assert main(["design-retaining-walls", str(path), "--output", str(tmp_path)]) == 0
    summary = json.loads((tmp_path / "resumen.json").read_text(encoding="utf-8"))
    designed = json.loads((tmp_path / "proyecto.json").read_text(encoding="utf-8"))
    block = _raw()["retaining_wall_design"]
    assert designed["concrete"]["fc"] == summary["fc [MPa]"] in block["fc_options"]
    wall = designed["retaining_walls"][0]
    for name in ("toe", "heel", "stem_thickness", "base_thickness"):
        assert block[name]["min"] <= wall[name] <= block[name]["max"]
    assert wall["stem"]["crown_end"] in ("hook90", "hook180")
    assert all(item["walls"][0]["trials"] for item in summary["options"])
    project, checks = run_project(tmp_path / "proyecto.json")
    assert project is not None and checks
    assert all(check.status is Status.PASS for check in checks), [check.name for check in checks if check.status is not Status.PASS]


def test_no_cheaper_geometry_passes_in_a_small_grid() -> None:
    """Con todas las geometrías de una rejilla chica reforzadas y verificadas, sin poda, la más barata es la del diseño. La
    pantalla va de 300 a 350 mm: desde D-207, con la U de la cartilla, el gancho de 180° de un N.° 4 (200 mm) no cabe en
    300 − 2 × 50.8 y la de 300 mm no tiene solución."""
    raw = _raw() | {"detailing": None, "drawing": None}
    raw["retaining_wall_design"] = raw["retaining_wall_design"] | {
        "fc_options": [21.0], "toe": {"min": 400, "max": 800, "step": 200}, "heel": {"min": 1600, "max": 2000, "step": 200},
        "stem_thickness": {"min": 300, "max": 350, "step": 50}, "base_thickness": {"min": 400, "max": 500, "step": 100}}
    ctx = _context(raw)
    wall = ctx.project.retaining_walls[0]
    result = search.design_walls(ctx)
    best = result.walls[0].best
    assert result.fc == 21.0 and best is not None
    costs = []
    for geometry in search.geometries(ctx.design, wall):
        if not search.stable(ctx, search._provisional(ctx, wall, geometry)):
            continue
        data = search.reinforce(ctx, 21.0, wall, geometry)
        if isinstance(data, dict):
            costs.append(search.priced(ctx, 21.0, geometry, data).cost)
    assert costs and min(costs) == pytest.approx(best.cost, rel=1e-12)


def test_without_a_solution_the_reason_is_reported(tmp_path: Path) -> None:
    raw = _raw()
    raw["retaining_wall_design"] = raw["retaining_wall_design"] | {"toe": {"min": 0, "max": 0, "step": 100},
                                                                   "heel": {"min": 800, "max": 1000, "step": 200}}
    path = tmp_path / "diseno.json"
    path.write_text(json.dumps(raw), encoding="utf-8")
    project, result, check = design_retaining_walls_file(path)
    assert project is None and result is not None and result.fc is None
    assert check.status is Status.FAIL and "geometrias inestables" in check.errors[0].message


@pytest.mark.parametrize(("change", "message"), [
    (lambda wall: wall | {"toe": 600.0}, "declara toe"),
    (lambda wall: wall | {"stem_thickness_top": 250.0, "stem_front_batter": 50.0}, "B2"),
    (lambda wall: wall | {"shear_key": {}}, "shear_key"),
    (lambda wall: {key: value for key, value in wall.items() if key != "length"}, "length"),
])
def test_the_design_project_rejects_what_b1_does_not_design(change: Any, message: str) -> None:
    raw = _raw()
    raw["retaining_walls"] = [change(copy.deepcopy(raw["retaining_walls"][0]))]
    with pytest.raises(ValidationError, match=message):
        RetainingWallDesignProject.model_validate(raw)


def test_a_bar_outside_the_catalog_is_an_input_error(tmp_path: Path) -> None:
    raw = _raw()
    raw["retaining_wall_design"] = raw["retaining_wall_design"] | {"bars": ["#5", "#99"]}
    path = tmp_path / "diseno.json"
    path.write_text(json.dumps(raw), encoding="utf-8")
    project, result, check = design_retaining_walls_file(path)
    assert project is None and result is None and check.status is Status.FAIL
    assert "#99" in check.errors[0].message


def test_the_range_values_include_both_ends() -> None:
    ctx = _context(_raw())
    assert ctx.design.toe.values() == [0.0, 200.0, 400.0, 600.0, 800.0, 1000.0, 1200.0, 1400.0]
    assert ctx.design.base_thickness.values() == [400.0, 500.0, 600.0, 700.0]
