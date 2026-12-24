"""La malla distribuida de las caras laterales de un cabezal con los pilotes en una fila (D-229; ACI 23.5) y la restricción lateral de
23.5.3(b) medida horizontal. Oráculo: tests/oracles/derive_pile_cap_side_mesh.py."""

import copy
import json
import math
from itertools import pairwise
from pathlib import Path
from typing import Any

import pytest
from frozen_examples import frozen
from test_pile_cap_stm import _model

from structurelab_rc.codes.registry import PROFILES
from structurelab_rc.design.strut_and_tie.mesh import meshes
from structurelab_rc.domain.check import Check
from structurelab_rc.domain.footing.verticals import vertical_points
from structurelab_rc.domain.pile_cap.checks import pile_cap_checks
from structurelab_rc.domain.pile_cap.side_mesh import SIDE_MESH, SidePlacement, row_axis, side_placement
from structurelab_rc.domain.pile_cap.stm import DIAGONAL_TENSION, CapStm
from structurelab_rc.domain.status import Status
from structurelab_rc.domain.strut_and_tie.checks import DISTRIBUTED
from structurelab_rc.engine import report_file
from structurelab_rc.model.loader import ProjectLoadError, validate_input
from structurelab_rc.model.project import Project

ORACLE = json.loads((Path(__file__).parent / "oracles" / "mechanics" / "pile_cap_side_mesh.json").read_text(encoding="utf-8"))
FOLDER = {"aci-318-25": "aci_318_25", "nsr-10": "nsr_10"}


def _row(h: float, load: float, profile: str = "aci-318-25", **changes: Any) -> dict[str, Any]:
    """El cabezal del ejemplo de tres pilotes con dos de 400 a 1200 mm, a 300 mm de los bordes, y una carga centrada (kN) en una columna
    de 600 × 600; changes: along ("y", la fila girada) y edge (mm, del eje de los pilotes a los bordes)."""
    data = json.loads(frozen(FOLDER[profile], "cabezales", "cabezal_stm_tres_pilotes.json").read_text(encoding="utf-8"))
    cap, edge = data["pile_caps"][0], changes.get("edge", 300.0)
    cap.pop("clipped_corners")
    points = [(-600.0, 0.0), (600.0, 0.0)]
    sides = {"lx": 1200.0 + 2 * edge, "ly": 2 * edge, "h": h}
    if changes.get("along") == "y":
        points, sides = [(y, x) for x, y in points], {"lx": sides["ly"], "ly": sides["lx"], "h": h}
    cap.update(sides, piles=[{"id": f"P{index}", "x": x, "y": y} for index, (x, y) in enumerate(points, start=1)])
    cap["pile"]["size"] = 400.0
    column = cap["columns"][0]
    column.update(cx=600.0, cy=600.0, offset_x=0.0, offset_y=0.0)
    kept = [item for item in column["loads"] if item["case"] in {"D+L", "1.2D+1.6L"}]
    for item in kept:
        item.update(P_kN=load / (1.0 if item["case"] == "1.2D+1.6L" else 1.5), Vx_kN=0.0, Vy_kN=0.0, Mx_kNm=0.0, My_kNm=0.0)
    column["loads"] = kept
    data["soil"]["pile_capacity_compression_kN"] = 5000.0
    return data


def _of(checks: tuple[Check, ...] | list[Check], name: str) -> list[Check]:
    return [check for check in checks if check.name == name]


@pytest.fixture(scope="module")
def shallow() -> tuple[Any, Any, Any, Any]:
    return _model(_row(1300.0, 2000.0))


@pytest.mark.parametrize("case", ORACLE["meshes"], ids=lambda case: f"b{case['width']:.0f}")
def test_the_mesh_of_a_width_is_the_least_steel_of_the_oracle(shallow: tuple[Any, Any, Any, Any], case: dict[str, Any]) -> None:
    found = meshes(shallow[0], case["width"], ORACLE["cover"] + ORACLE["cross_diameter"], ("#3", "#4", "#5"))[0]
    assert (found.layers[0].designation, found.layers[0].spacing, found.planes) == (case["designation"], case["spacing"], case["planes"])
    assert found.plane_spacing == pytest.approx(case["plane_spacing"], abs=0.2)


def test_a_row_of_piles_passes_with_the_side_mesh(shallow: tuple[Any, Any, Any, Any]) -> None:
    """Sin la malla no cumple 23.4.4 y la biela no está restringida; con ella, λs = 1 y todo el cabezal cumple."""
    basis, cap, soil, analysis = shallow
    model = analysis.stm
    assert (model.status, model.row) == (Status.PASS, "distributed_reinforcement")
    mesh = model.cap.side_mesh
    assert (mesh.axis, mesh.designation, mesh.spacing, mesh.planes) == ("x", "#5", 250.0, 2)
    distributed = _of(model.checks, DISTRIBUTED)
    assert distributed and all(check.status is Status.PASS for check in distributed)
    assert _of(model.checks, SIDE_MESH) and _of(model.checks, DIAGONAL_TENSION)
    assert all(item.lam_s == 1.0 for item in model.diagonal)
    checks = pile_cap_checks(basis, cap, soil, analysis)
    assert not [(check.name, check.note) for check in checks if check.status is not Status.PASS]
    assert not _of(checks, "Desarrollo malla inferior (barras y)")  # sin tracción a lo ancho no hay qué desarrollar
    assert _of(checks, "Desarrollo malla inferior (barras x)")


def test_the_mesh_cancels_the_size_effect_of_the_oracle(monkeypatch: pytest.MonkeyPatch) -> None:
    """Sin la malla el cabezal no cumple; la capacidad de 23.4.4 crece con ella en 1/λs, el del oráculo."""
    import structurelab_rc.domain.pile_cap.stm as module  # noqa: PLC0415

    with monkeypatch.context() as patch:
        patch.setattr(module, "propose_side_mesh", lambda *_: None)
        bare: CapStm = _model(_row(1300.0, 2000.0))[3].stm
    assert bare.status is Status.FAIL
    assert _of(bare.checks, DISTRIBUTED)[0].status is Status.BLOCKED
    rules = PROFILES["aci-318-25"].pile_cap
    for case in ORACLE["lambda_s"]:
        bare_limit, full = (rules.diagonal_tension_limit(fc=28.0, lam=1.0, d=case["d"], bw=600.0, tan_theta=1.0, distributed=with_mesh)
                            for with_mesh in (False, True))
        assert bare_limit is not None and full is not None
        assert bare_limit / full == pytest.approx(case["without"] / case["with"], rel=1e-6)


def test_an_unrestrained_strut_that_passes_the_rest_is_no_longer_blocked() -> None:
    model = _model(_row(1600.0, 2000.0))[3].stm
    assert model.status is Status.PASS and model.cap.side_mesh is not None
    assert all(check.status is Status.PASS for check in model.checks)


def test_without_need_there_is_no_mesh() -> None:
    """Con los bordes lejos las bielas están restringidas y cumplen 23.4.4: nada cambia."""
    model = _model(_row(1500.0, 2000.0, edge=500.0))[3].stm
    assert model.cap.side_mesh is None and model.row == "diagonal_tension_checked"


def test_nsr_10_does_not_ask_for_the_mesh() -> None:
    """C-A.3.3 solo la pide para βs = 0.75: con C.15.5.3 los puntales van con C-A.3.2.2(b)."""
    model = _model(_row(1300.0, 2000.0, "nsr-10"))[3].stm
    assert model.cap.side_mesh is None and not _of(model.checks, SIDE_MESH)


def test_the_row_can_go_along_y(shallow: tuple[Any, Any, Any, Any]) -> None:
    turned = _model(_row(1300.0, 2000.0, along="y"))[3].stm
    straight = shallow[3].stm
    assert turned.status is Status.PASS and turned.cap.side_mesh.axis == "y"
    assert (turned.cap.side_mesh.designation, turned.cap.side_mesh.spacing) == (straight.cap.side_mesh.designation,
                                                                                 straight.cap.side_mesh.spacing)


def _place(basis: Any, cap: Any) -> SidePlacement:
    place = side_placement(basis, cap)
    assert place is not None
    return place


def test_every_bar_has_its_own_place(shallow: tuple[Any, Any, Any, Any]) -> None:
    """Dentro del recubrimiento, a la separación de la malla o menos, y sin ocupar el sitio de las barras de la columna."""
    basis, cap = shallow[0], shallow[3].stm.cap
    place, mesh = _place(basis, cap), cap.side_mesh
    db = place.diameter
    assert len(place.planes) == mesh.planes and not place.unfit
    assert max(abs(plane.across) for plane in place.planes) + db / 2 <= cap.ly / 2 - cap.cover
    assert place.reach <= cap.lx / 2 - cap.cover
    for row in (place.levels, place.stations):
        assert max(b - a for a, b in pairwise(row)) <= 300.0
        assert (row[-1] - row[0]) / (len(row) - 1) <= mesh.spacing + 1e-6
    points = vertical_points(cap.columns[0], {bar.designation: bar.diameter_mm for bar in basis.bars})
    assert points
    for (x, y), own in points:
        for plane in place.planes:
            assert abs(plane.across - y) >= (db + own) / 2 - 1e-6  # las horizontales, a lo largo de toda la fila
            for station in place.stations:
                assert math.dist((station, plane.inner), (x, y)) >= (db + own) / 2 - 1e-6
    assert place.foot < place.levels[0] and place.levels[-1] < place.top


def test_the_side_clearance_is_horizontal() -> None:
    """R23.5.1: los lados de la biela son paralelos al plano vertical que la contiene con su pilote. En un cabezal de cuatro pilotes con
    el borde ancho no hay biela sin restringir aunque quede cerca de la cara de abajo."""
    data = json.loads(frozen("aci_318_25", "cabezales", "cabezal_stm_tres_pilotes.json").read_text(encoding="utf-8"))
    cap = data["pile_caps"][0]
    cap.pop("clipped_corners")
    corners = ((-600.0, -600.0), (600.0, -600.0), (-600.0, 600.0), (600.0, 600.0))
    cap.update(lx=2000.0, ly=2000.0, h=1200.0, piles=[{"id": f"P{index}", "x": x, "y": y} for index, (x, y) in enumerate(corners, start=1)])
    cap["pile"]["size"] = 400.0
    cap["columns"][0].update(offset_x=0.0, offset_y=0.0)
    cap["columns"][0]["loads"] = [item for item in cap["columns"][0]["loads"] if item["case"] in {"D+L", "1.2D+1.6L"}]
    model = _model(data)[3].stm
    assert _of(model.checks, DISTRIBUTED) and all(check.status is Status.PASS for check in _of(model.checks, DISTRIBUTED))
    assert row_axis(model.cap) is None and model.cap.side_mesh is None


def test_the_mesh_is_not_declared() -> None:
    data = _row(1300.0, 2000.0)
    data["pile_caps"][0]["side_mesh"] = {"axis": "x", "designation": "#5", "spacing": 200.0, "planes": 2}
    with pytest.raises(ProjectLoadError, match="side_mesh"):
        validate_input(data, Project)


def test_the_mesh_reaches_the_schedule_the_drawings_and_the_memoir(tmp_path: Path) -> None:
    source = tmp_path / "cabezal.json"
    source.write_text(json.dumps(copy.deepcopy(_row(1300.0, 2000.0))), encoding="utf-8")
    report_file(source, tmp_path / "salida")
    results = json.loads((tmp_path / "salida" / "resultado.json").read_text(encoding="utf-8"))
    cap = results["pile_caps"][0]
    assert results["status"] == "PASS"
    assert cap["stm"]["reinforcement"]["side_mesh"] == {"axis": "x", "designation": "#5", "spacing": 250.0, "planes": 2}
    rows = [row for row in (tmp_path / "salida" / "cartilla.csv").read_text(encoding="utf-8-sig").splitlines() if "malla lateral" in row]
    assert len(rows) == 2
    for view in ("malla_lateral", "corte_malla_lateral"):
        assert (tmp_path / "salida" / f"{cap['id']}_{view}.svg").exists()
    memoir = (tmp_path / "salida" / "memoria.txt").read_text(encoding="utf-8")
    assert "Malla de las caras laterales (D-229): #5 a 250 mm" in memoir
