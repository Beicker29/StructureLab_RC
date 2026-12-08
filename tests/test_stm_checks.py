"""Verificaciones de bielas, nudos y tirantes con la geometría real (fase F5b-1, D-192), en los dos perfiles.

Validación: el oráculo propio de cada perfil (tests/oracles/<perfil>/derived_stm_checks.json, tablas transcritas de
ACI CODE-318-25 y NSR-10), Wight 9.ª ed., Ej. 17-1 (viga de gran altura, ACI 318-25) convertido a SI con tolerancia de
1 % (decisión del usuario), y propiedades: clase de los nudos por combinación, clasificación de las bielas, refuerzo
distribuido y el βs que resulta, estados BLOCKED/INCOMPLETE, apoyo en tramo, ángulo de 25° y anclaje.
"""

import json
import math
from pathlib import Path
from typing import Any

import pytest

from structurelab_rc.codes.registry import PROFILES
from structurelab_rc.domain.basis import Basis
from structurelab_rc.domain.check import Check
from structurelab_rc.domain.status import Status
from structurelab_rc.domain.strut_and_tie import (
    DistributedMesh,
    MeshLayer,
    Plate,
    StmDetails,
    TieBars,
    lp_stresses,
    node_kinds,
    stm_checks,
    strut_roles,
    tie_requirements,
)
from structurelab_rc.mechanics import polygon
from structurelab_rc.mechanics.stm import nodal
from structurelab_rc.mechanics.stm.domain import Domain, effective_domain
from structurelab_rc.mechanics.stm.ground import GroundStructure
from structurelab_rc.mechanics.stm.layout import LayoutOptions, LayoutResult, optimize_layout
from structurelab_rc.mechanics.stm.loads import nodal_forces
from structurelab_rc.model.project import Materials
from structurelab_rc.setup import load_engine

ORACLES = Path(__file__).parent / "oracles"
CASES = {"aci-318-25": json.loads((ORACLES / "aci_318_25" / "derived_stm_checks.json").read_text(encoding="utf-8")),
         "nsr-10": json.loads((ORACLES / "nsr_10" / "derived_stm_checks.json").read_text(encoding="utf-8"))}
REL = 1e-9
BARS = load_engine().bars
IN, KIP = 25.4, 4448.2216152605
LEVEL = {"aci-318-25": "ordinary", "nsr-10": "DMO"}


# --- Funciones del perfil y geometría neutra contra el oráculo ---


@pytest.mark.parametrize("name", CASES)
def test_code_functions_match_the_oracle(name: str) -> None:
    code, oracle = PROFILES[name].strut_and_tie, CASES[name]
    assert code.min_strut_tie_angle() == pytest.approx(oracle["angle_min"], rel=REL)
    for row in oracle["nodes"]:
        beta_n = code.node_coefficient(row["kind"])
        assert beta_n == pytest.approx(row["beta_n"], rel=REL)
        fce = code.node_effective_strength(row["fc"], row["beta_n"], row["beta_c"])
        assert fce == pytest.approx(row["fce"], rel=REL)
        assert code.node_nominal_strength(fce, 1000.0) == pytest.approx(row["fnn_1000"], rel=REL)
        assert code.strut_nominal_strength(fce, 1000.0) == pytest.approx(row["fnn_1000"], rel=REL)
    assert code.node_coefficient("TTT?") is None
    for row in oracle["distributed"]:
        layers = tuple(tuple(layer) for layer in row["layers"])
        result = code.distributed_reinforcement(layers, row["thickness"], row.get("fc", 28.0), math.radians(row["strut_angle"]),
                                                row["planes"], row["plane_spacing"])
        assert result.satisfied is row["ok"], row
        assert result.clause


def test_seismic_scope() -> None:
    assert PROFILES["aci-318-25"].strut_and_tie.seismic_scope("special")
    assert not PROFILES["aci-318-25"].strut_and_tie.seismic_scope("intermediate")
    assert not PROFILES["nsr-10"].strut_and_tie.seismic_scope("DES")


def test_nodal_geometry_matches_the_oracle() -> None:
    oracle = CASES["aci-318-25"]
    for row in oracle["widths"]:
        assert nodal.strut_end_width(row["height"], row["length"], math.radians(row["angle"])) == pytest.approx(row["ws"], rel=REL)
    for row in oracle["anchorage"]:
        available = nodal.anchorage_length(row["end"], row["plate"], row["tie"], math.radians(row["angle"]))
        assert available == pytest.approx(row["available"], rel=REL)


def test_frustum_base_is_the_footing_rule() -> None:
    """A2 del tronco 1:2 (22.8.3.2): el mismo retiro en los cuatro lados, el menor entre 2·profundidad y las holguras."""
    assert polygon.frustum_base(300.0, 400.0, 500.0, (1000.0, 1000.0, 1000.0, 1000.0)) == pytest.approx(2300.0 * 2400.0)
    assert polygon.frustum_base(300.0, 400.0, 500.0, (100.0, 1000.0, 1000.0, 1000.0)) == pytest.approx(500.0 * 600.0)
    assert polygon.frustum_base(300.0, 400.0, 500.0, (0.0, 1000.0, 1000.0, 1000.0)) == pytest.approx(300.0 * 400.0)


# --- Wight 9.ª ed., Ej. 17-1 (viga de gran altura), en SI ---


def _materials(fc: float, fy: float) -> Materials:
    return Materials(fc=fc, fy=fy, fyt=fy, concrete="normalweight", coating="uncoated")


def _wight(name: str = "aci-318-25") -> dict[str, Any]:
    """La cercha del libro: A, B1, B2 y C (nudos B1 y B2 bajo la placa de la columna), bielas A-B1, B1-B2 y B2-C y
    tirante A-C; apoyo fijo en A y rodillo vertical en C; cargas de las reacciones del libro en B1 y B2."""
    w = CASES["aci-318-25"]["wight"]["inputs"]
    y0, y1 = 5.4 * IN, 102.6 * IN
    nodes = ((0.0, y0), (67.9 * IN, y1), (73.3 * IN, y1), (182.0 * IN, y0))
    bars = ((0, 1), (1, 2), (2, 3), (0, 3))
    gs = GroundStructure(2, nodes, bars, tuple(math.dist(nodes[a], nodes[b]) for a, b in bars))
    restraints = {0: (True, True), 3: (False, True)}
    # cargas que cierran el equilibrio con la geometría del libro (sus 611 y 382 kips están redondeados): cada biela lleva
    # a su apoyo la carga de su subnudo, RA·67.9 = RC·(182 − 73.3)
    ra = w["pu"] * 108.7 / (67.9 + 108.7)
    loads = [nodal_forces(4, 2, {1: (0.0, -ra), 2: (0.0, -(w["pu"] - ra))})]
    profile = PROFILES[name]
    stresses = lp_stresses(profile, w["fc"], w["fy"])
    layout = optimize_layout(gs, restraints, loads, LayoutOptions(stresses.sigma_t, stresses.sigma_c))
    domain = Domain(((-18 * IN, 0.0), (200 * IN, 0.0), (200 * IN, 108 * IN), (-18 * IN, 108 * IN)))
    plates = (Plate((0,), 18 * IN), Plate((3,), 18 * IN), Plate((1, 2), 24 * IN))
    ties = {3: TieBars("#8", 13, 4.5 * IN, end="hook90", cover=2 * IN, clear_spacing=2 * IN)}
    mesh = DistributedMesh((MeshLayer("#4", 8 * IN, 0.0), MeshLayer("#4", 8 * IN, 90.0)), planes=4, plane_spacing=10 * IN)
    details = StmDetails(thickness=w["thickness"], cover=2 * IN, plates=plates, ties=ties, mesh=mesh)
    basis = Basis(profile, _materials(w["fc"], w["fy"]), BARS, LEVEL[name])
    return {"layout": layout, "domain": domain, "loads": loads, "details": details, "basis": basis, "stresses": stresses}


def _by(checks: tuple[Check, ...], name: str, member: str = "") -> Check:
    found = [check for check in checks if check.name == name and (not member or check.member == member)]
    assert len(found) == 1, (name, member, [(c.name, c.member) for c in checks])
    return found[0]


def _values(check: Check) -> dict[str, float]:
    return dict(check.values)


def test_wight_forces_and_strengths() -> None:
    book = CASES["aci-318-25"]["wight"]["book"]
    case = _wight()
    forces = {member.bar: member.forces[0] for member in case["layout"].members}
    assert -forces[0] == pytest.approx(book["force_a_b1"], rel=0.01)
    assert -forces[2] == pytest.approx(book["force_b2_c"], rel=0.01)
    assert forces[3] == pytest.approx(book["tie_force"], rel=0.01)
    ties = tie_requirements(case["layout"], case["stresses"]).ties
    assert ties[0].area == pytest.approx(book["ats"], rel=0.01)


def test_wight_struts_nodes_and_ties() -> None:
    book = CASES["aci-318-25"]["wight"]["book"]
    case = _wight()
    checks = stm_checks(case["basis"], case["layout"], case["domain"], case["loads"], case["details"])
    strut = _values(_by(checks, "Biela", "barra 0"))
    assert strut["fce"] == pytest.approx(book["fce_strut"], rel=0.01)
    assert strut["w req"] == pytest.approx(book["width_a_b1"], rel=0.01)
    assert strut["ws nudo 0"] == pytest.approx(book["ws_a_final"], rel=0.01)
    assert _values(_by(checks, "Biela", "barra 2"))["w req"] == pytest.approx(book["width_b2_c"], rel=0.01)
    node_a = _by(checks, "Nudo", "nudo 0")
    assert _values(node_a)["fce"] == pytest.approx(book["fce_cct"], rel=0.01)
    node_b = _by(checks, "Nudo", "nudos 1, 2")
    assert _values(node_b)["fce"] == pytest.approx(book["fce_ccc"], rel=0.01)
    assert _values(node_b)["l req"] == pytest.approx(book["plate_b1"] + book["plate_b2"], rel=0.01)
    assert _values(node_b)["R placa"] == pytest.approx(993 * KIP, rel=0.01)
    assert _by(checks, "Tirante: area", "barra 3").status == Status.PASS
    assert _by(checks, "Tirante: anclaje", "barra 3 nudo 0").status == Status.PASS
    mesh = _by(checks, "Refuerzo distribuido")
    assert mesh.status == Status.PASS
    assert min(_values(mesh)[key] for key in _values(mesh) if key.startswith("rho capa")) == pytest.approx(book["ratio_mesh"], rel=0.01)
    for check in checks:
        assert check.status == Status.PASS, check


def test_commentary_clauses_are_cited() -> None:
    """Las fórmulas del comentario (D-192) se citan en el Check: ws (R23.2.6 / C-RA.1), wt (R23.8.1 / C-RA.4.2) y ℓanc
    (R23.8.4 / C-RA.4.3)."""
    cited = {"aci-318-25": ("R23.2.6", "R23.8.1", "R23.8.4"), "nsr-10": ("C-RA.1", "C-RA.4.2", "C-RA.4.3")}
    for name, (ws, wt, anchorage) in cited.items():
        case = _wight(name)
        checks = stm_checks(case["basis"], case["layout"], case["domain"], case["loads"], case["details"])
        assert ws in _by(checks, "Biela", "barra 0").clause
        assert wt in _by(checks, "Nudo", "nudo 0").clause
        assert anchorage in _by(checks, "Tirante: anclaje", "barra 3 nudo 0").clause


# --- Clasificación ---


def test_node_kinds_change_with_the_combination() -> None:
    """Un triángulo con la carga en un sentido y en el otro: la barra inclinada pasa de biela a tirante y la clase del
    nudo cargado cambia (D-192, decisión 5)."""
    nodes = ((0.0, 0.0), (2000.0, 0.0), (1000.0, 1000.0))
    bars = ((0, 1), (0, 2), (1, 2))
    gs = GroundStructure(2, nodes, bars, tuple(math.dist(nodes[a], nodes[b]) for a, b in bars))
    loads = [nodal_forces(3, 2, {2: (0.0, -1000.0)}), nodal_forces(3, 2, {2: (0.0, 1000.0)})]
    layout = optimize_layout(gs, {0: (True, True), 1: (False, True)}, loads, LayoutOptions(100.0, 10.0))
    kinds = node_kinds(layout, loads)
    assert kinds[0][2] == "CCC" and kinds[1][2] == "CTT"
    assert kinds[0][0] == "CCT" and kinds[1][0] == "CCT"


def test_strut_roles() -> None:
    """De borde solo si es paralela (≤ 10°) a un borde y cerca de él; las anulaciones mandan; las inclinadas, interiores."""
    case = _wight()
    near = strut_roles(case["layout"], case["domain"], StmDetails(thickness=36 * IN, cover=80.0))
    assert near[1] == ("boundary", True) and near[0] == ("interior", False)
    far = strut_roles(case["layout"], case["domain"], StmDetails(thickness=36 * IN, cover=20.0))
    assert far[1] == ("interior", False)
    declared = strut_roles(case["layout"], case["domain"],
                           StmDetails(thickness=36 * IN, cover=80.0, roles={1: "tension", 0: "tension"}))
    assert declared[1] == ("tension", False) and declared[0] == ("tension", False)


def test_an_automatic_boundary_strut_asks_to_verify() -> None:
    """Sin la placa de la columna, la biela B1-B2 deja de ser interna a un nudo con placa y se verifica: de borde
    automática, con la nota de verificar (ajuste del usuario)."""
    case = _wight()
    plates = tuple(plate for plate in case["details"].plates if plate.nodes != (1, 2))
    details = StmDetails(**{**case["details"].__dict__, "cover": 80.0, "plates": plates})
    checks = stm_checks(case["basis"], case["layout"], case["domain"], case["loads"], details)
    assert "borde automaticamente; verificar" in _by(checks, "Biela", "barra 1").note


# --- Refuerzo distribuido y βs ---


@pytest.mark.parametrize("name", CASES)
def test_without_distributed_reinforcement_beta_s_drops(name: str) -> None:
    """Sin malla: ACI 23.5.1 la exige (FAIL salvo restringida, 23.5.3) y las bielas interiores van con βs = 0.4; NSR no la
    exige y van con 0.60λ. Si la biela no alcanza, la nota da las dos salidas (D-192, decisión 4)."""
    case = _wight(name)
    details = StmDetails(**{**case["details"].__dict__, "mesh": None})
    checks = stm_checks(case["basis"], case["layout"], case["domain"], case["loads"], details)
    expected = 0.4 if name == "aci-318-25" else 0.60
    strut = _by(checks, "Biela", "barra 0")
    assert _values(strut)["beta s"] == pytest.approx(expected, rel=REL)
    assert _by(checks, "Refuerzo distribuido").status == (Status.FAIL if name == "aci-318-25" else Status.PASS)
    if strut.status == Status.FAIL:
        assert "refuerzo distribuido" in strut.note and "lp_stresses" in strut.note
    if name == "aci-318-25":
        restrained = StmDetails(**{**details.__dict__, "restraint": "a"})
        again = stm_checks(case["basis"], case["layout"], case["domain"], case["loads"], restrained)
        assert _by(again, "Refuerzo distribuido").status == Status.PASS
        assert _values(_by(again, "Biela", "barra 0"))["beta s"] == pytest.approx(0.4, rel=REL)


def test_nsr_above_40_mpa_blocks_the_distributed_check() -> None:
    case = _wight("nsr-10")
    basis = Basis(case["basis"].profile, _materials(42.0, 420.0), BARS, "DMO")
    checks = stm_checks(basis, case["layout"], case["domain"], case["loads"], case["details"])
    assert _by(checks, "Refuerzo distribuido").status == Status.BLOCKED
    assert _values(_by(checks, "Biela", "barra 0"))["beta s"] == pytest.approx(0.60, rel=REL)


# --- Estados ---


def test_aci_special_seismic_level_is_blocked() -> None:
    case = _wight()
    basis = Basis(case["basis"].profile, case["basis"].materials, BARS, "special")
    checks = stm_checks(basis, case["layout"], case["domain"], case["loads"], case["details"])
    assert len(checks) == 1 and checks[0].status == Status.BLOCKED and "23.11" in checks[0].errors[0].message


def test_single_area_is_blocked() -> None:
    case = _wight()
    layout: LayoutResult = case["layout"]
    single = LayoutResult(**{**layout.__dict__, "formulation": "single_area"})
    checks = stm_checks(case["basis"], single, case["domain"], case["loads"], case["details"])
    assert len(checks) == 1 and checks[0].status == Status.BLOCKED


def test_an_interior_node_is_incomplete_until_f5b2() -> None:
    """Sin placa en C, el extremo de la biela B2-C queda INCOMPLETE con su ancho requerido (F5b-2)."""
    case = _wight()
    plates = tuple(plate for plate in case["details"].plates if plate.nodes != (3,))
    details = StmDetails(**{**case["details"].__dict__, "plates": plates})
    checks = stm_checks(case["basis"], case["layout"], case["domain"], case["loads"], details)
    strut = _by(checks, "Biela", "barra 2")
    assert strut.status == Status.INCOMPLETE and "F5b-2" in strut.errors[0].message
    assert _values(strut)["w req"] > 0


def test_a_shallow_strut_tie_angle_fails() -> None:
    """23.2.7 / C-A.2.5: biela y tirante a menos de 25° en un nudo."""
    nodes = ((0.0, 0.0), (1000.0, 1000.0 * math.tan(math.radians(20.0))), (2000.0, 0.0))
    bars = ((0, 1), (1, 2), (0, 2))
    gs = GroundStructure(2, nodes, bars, tuple(math.dist(nodes[a], nodes[b]) for a, b in bars))
    loads = [nodal_forces(3, 2, {1: (0.0, -100e3)})]
    layout = optimize_layout(gs, {0: (True, True), 2: (False, True)}, loads, LayoutOptions(300.0, 15.0))
    domain = effective_domain(((-200.0, -200.0), (2200.0, -200.0), (2200.0, 600.0), (-200.0, 600.0)))
    basis = Basis(PROFILES["aci-318-25"], _materials(28.0, 420.0), BARS, "ordinary")
    checks = stm_checks(basis, layout, domain, loads, StmDetails(thickness=300.0, cover=40.0))
    assert _by(checks, "Angulo biela-tirante", "nudo 0").status == Status.FAIL
    assert _values(_by(checks, "Angulo biela-tirante", "nudo 0"))["theta min"] == pytest.approx(20.0, abs=1e-6)


def test_straight_bars_without_room_fail_the_anchorage() -> None:
    case = _wight()
    ties = {3: TieBars("#11", 7, 4.5 * IN, end="straight", cover=2 * IN, clear_spacing=2 * IN)}
    details = StmDetails(**{**case["details"].__dict__, "ties": ties})
    checks = stm_checks(case["basis"], case["layout"], case["domain"], case["loads"], details)
    assert _by(checks, "Tirante: anclaje", "barra 3 nudo 0").status == Status.FAIL


def test_a_tie_without_declared_bars_is_incomplete() -> None:
    case = _wight()
    details = StmDetails(**{**case["details"].__dict__, "ties": {}})
    checks = stm_checks(case["basis"], case["layout"], case["domain"], case["loads"], details)
    assert _by(checks, "Tirante: area", "barra 3").status == Status.INCOMPLETE


def test_restrained_struts_by_strut_and_by_element() -> None:
    """ACI 23.5.3 por biela o para el elemento: las bielas restringidas no exigen malla (Tabla 23.5.1, fila (c)); basta
    una biela no restringida sin malla para el FAIL; la de la biela manda sobre la del elemento; un caso inexistente da
    BLOCKED. En NSR la restricción no cambia nada (C-A.3.3 no exige la malla)."""
    case = _wight()
    base = {**case["details"].__dict__, "mesh": None}

    def distributed(**changes: Any) -> Check:
        checks = stm_checks(case["basis"], case["layout"], case["domain"], case["loads"], StmDetails(**{**base, **changes}))
        return _by(checks, "Refuerzo distribuido")

    one = distributed(restrained_struts={0: "b"})
    assert one.status == Status.FAIL and "barra 2" in one.note
    both = distributed(restrained_struts={0: "b", 2: "b"})
    assert both.status == Status.PASS and "23.5.3(b)" in both.clause
    assert distributed(restraint="c").status == Status.PASS
    assert distributed(restraint="a", restrained_struts={2: "x"}).status == Status.BLOCKED
    nsr = _wight("nsr-10")
    checks = stm_checks(nsr["basis"], nsr["layout"], nsr["domain"], nsr["loads"], StmDetails(**{**base, "restraint": "b"}))
    assert _by(checks, "Refuerzo distribuido").status == Status.PASS
