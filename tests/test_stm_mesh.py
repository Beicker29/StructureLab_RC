"""La malla distribuida que propone una región de bielas y tirantes en 2D (D-219): en el STM el usuario no tiene que declarar
refuerzo. Oráculo: tests/oracles/derive_stm_mesh.py."""

import json
from pathlib import Path
from typing import Any

import pytest
from stm_cases import deep_beam

from structurelab_rc.codes.registry import PROFILES
from structurelab_rc.design.strut_and_tie.mesh import propose_mesh
from structurelab_rc.domain.basis import Basis
from structurelab_rc.domain.status import Status
from structurelab_rc.engine import report_file
from structurelab_rc.model.loader import validate_input
from structurelab_rc.model.project import Project
from structurelab_rc.setup import load_engine

CASES = json.loads((Path(__file__).parent / "oracles" / "mechanics" / "stm_mesh.json").read_text(encoding="utf-8"))
BARS = load_engine().bars


def _region(data: dict[str, Any]) -> tuple[Basis, Any]:
    project = validate_input(data, Project)
    return Basis(PROFILES[project.profile], project.materials, BARS, project.seismic.level), project.stm_regions[0]


def _without_mesh(profile: str = "aci-318-25", **changes: Any) -> dict[str, Any]:
    data = deep_beam(profile, **changes)
    del data["stm_regions"][0]["mesh"]
    return data


@pytest.mark.parametrize("case", CASES, ids=[f"{case['profile']}-{case['thickness']:.0f}" for case in CASES])
def test_the_proposed_mesh_matches_the_oracle(case: dict[str, Any]) -> None:
    data = _without_mesh(case["profile"], thickness=case["thickness"])
    data["stm_regions"][0]["reinforcement"] |= {"side_cover": case["side_cover"], "mesh_bars": case["bars"]}
    basis, region = _region(data)
    mesh = propose_mesh(basis, region)
    assert mesh is not None
    expected = case["expected"]
    assert [(layer.designation, layer.spacing, layer.angle) for layer in mesh.layers] == [
        (expected["designation"], expected["spacing"], angle) for angle in (0.0, 90.0)]
    assert mesh.planes == expected["planes"]
    assert mesh.plane_spacing == pytest.approx(expected["plane_spacing"])


def test_what_the_user_declares_prevails() -> None:
    """La malla declarada se respeta y, con las bielas restringidas (ACI 23.5.3), no se propone ninguna."""
    assert propose_mesh(*_region(deep_beam())) is None
    assert propose_mesh(*_region(_without_mesh(restraint="a"))) is None


def test_nsr_without_a_mesh_that_applies() -> None:
    """Con f'c > 40 MPa C-A.3.3.1 no aplica: no se propone y las bielas interiores siguen con 0.60λ."""
    data = _without_mesh("nsr-10")
    data["concrete"]["fc"] = 45.0
    assert propose_mesh(*_region(data)) is None


@pytest.mark.parametrize("profile", ["aci-318-25", "nsr-10"])
def test_a_region_without_a_declared_mesh_is_designed(profile: str, tmp_path: Path) -> None:
    """El flujo completo: el refuerzo distribuido cumple, la malla sale en el resultado, la memoria y la cartilla."""
    path = tmp_path / "viga.json"
    data = _without_mesh(profile)
    data["detailing"] = {"stock_length_mm": 12000}
    path.write_text(json.dumps(data), encoding="utf-8")
    report_file(path, tmp_path / "salida")
    results = json.loads((tmp_path / "salida" / "resultado.json").read_text(encoding="utf-8"))
    region = results["stm_regions"][0]
    mesh = region["proposed_mesh"]
    assert mesh["planes"] == 2 and [layer["angle [deg]"] for layer in mesh["layers"]] == [0.0, 90.0]
    distributed = [check for check in region["checks"] if check["name"] == "Refuerzo distribuido"]
    assert distributed and all(check["status"] == Status.PASS.value for check in distributed)
    assert "Malla distribuida propuesta (D-219)" in (tmp_path / "salida" / "memoria.txt").read_text(encoding="utf-8")
    assert any(row["group"].startswith("malla") for row in region["detailing"]["rows"])
