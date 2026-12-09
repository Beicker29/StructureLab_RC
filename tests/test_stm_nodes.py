"""Nudos interiores sin placa y cabida del modelo de bielas y tirantes (fase F5b-2, D-193), en los dos perfiles.

Validación (criterio de terminado del usuario): los nudos interiores de Wight 9.ª ed., Ej. 17-1 (el nudo B bajo la
columna como grupo de subnudos B1–B2 sin placa) y de ACI MNL-17(21), Ej. E2 (nudos N2, CCT, y N3, CTT), dentro del
1 %; y propiedades geométricas en casos derivados (tests/oracles/mechanics/stm_nodes.json, sin el paquete): nudos
hidrostáticos, subdivisión de Wight, tramo de eje y botella; solapes y salidas del dominio.
"""

import json
import math
from pathlib import Path

import pytest
from test_stm_checks import BARS, IN, KIP, LEVEL, _by, _materials, _values, _wight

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
    stm_checks,
)
from structurelab_rc.mechanics.polygon import area_centroid
from structurelab_rc.mechanics.stm import nodal
from structurelab_rc.mechanics.stm.domain import Domain
from structurelab_rc.mechanics.stm.ground import GroundStructure
from structurelab_rc.mechanics.stm.layout import LayoutOptions, optimize_layout
from structurelab_rc.mechanics.stm.loads import nodal_forces

ORACLE = json.loads((Path(__file__).parent / "oracles" / "mechanics" / "stm_nodes.json").read_text(encoding="utf-8"))
REL = 1e-9
PSI = 0.0068947572931684


# --- Geometría neutra contra el oráculo ---


@pytest.mark.parametrize("case", ORACLE["hydrostatic"])
def test_hydrostatic_nodes(case: dict) -> None:
    directions = [tuple(d) for d in case["directions"]]
    distances = nodal.face_distances(directions, case["widths"])
    assert distances == pytest.approx(case["distances"], rel=REL, abs=1e-9)
    point = tuple(case["point"])
    faces = [nodal.face_segment(point, d, w, s) for d, w, s in zip(directions, case["widths"], distances, strict=True)]
    assert area_centroid(nodal.nodal_polygon(point, faces))[0] == pytest.approx(case["area"], rel=1e-9)


def test_face_distances_and_segments_without_redundancy() -> None:
    """Casos sin vecinas redundantes (verificación por mutación, D-193): cada distancia sale de un solo par y cada cara
    se compara por sus dos extremos."""
    for case in ORACLE["pairs"]:
        distances = nodal.face_distances([tuple(d) for d in case["directions"]], case["widths"])
        assert distances == pytest.approx(case["distances"], rel=REL)
    for case in ORACLE["segments"]:
        a, b = nodal.face_segment(tuple(case["point"]), tuple(case["direction"]), case["width"], case["distance"])
        assert [*a, *b] == pytest.approx([v for p in case["segment"] for v in p], rel=REL, abs=1e-12)


def test_wight_subdivision() -> None:
    for case in ORACLE["resultants"]:
        internal = nodal.resultants([tuple(f) for f in case["forces"]])
        assert [v for r in internal for v in r] == pytest.approx([v for r in case["internal"] for v in r], rel=REL)


def test_axis_extent_and_bottle() -> None:
    for case in ORACLE["extent"]:
        polygons = [[tuple(p) for p in polygon] for polygon in case["polygons"]]
        assert nodal.axis_extent(tuple(case["point"]), tuple(case["direction"]), polygons) == pytest.approx(case["extent"], abs=1e-9)
    for case in ORACLE["bottle"]:
        start, end = (tuple(tuple(p) for p in case["start"]), tuple(tuple(p) for p in case["end"]))
        bottle = nodal.bottle_band(start, end)  # type: ignore[arg-type]
        ys = [p[1] for p in bottle]
        assert max(ys) - min(ys) == pytest.approx(case["mid_width"], rel=REL)


# --- Wight 17-1: el nudo B como grupo de subnudos sin placa ---


def _wight_group(name: str = "aci-318-25") -> tuple[dict, tuple[Check, ...]]:
    case = _wight(name)
    plates = tuple(plate for plate in case["details"].plates if plate.nodes != (1, 2))
    details = StmDetails(**{**case["details"].__dict__, "plates": plates, "node_groups": ((1, 2),)})
    return case, stm_checks(case["basis"], case["layout"], case["domain"], case["loads"], details)


def test_wight_interior_node_b() -> None:
    """Caras de la carga de la columna 6.66 y 4.16 in (fce del nudo CCC, 3400 psi) y anchos de biela 10.8 y 8.3 in en B
    (fce de la biela, 2550 psi), dentro del 1 % (Wight pp. 2344–2346); la zona cabe y no se superpone."""
    oracle = Path(__file__).parent / "oracles" / "aci_318_25" / "derived_stm_checks.json"
    book = json.loads(oracle.read_text(encoding="utf-8"))["wight"]["book"]
    _, checks = _wight_group()
    node = _by(checks, "Nudo", "nudos 1, 2")
    values = _values(node)
    assert values["w carga nudo 1"] == pytest.approx(book["plate_b1"], rel=0.01)
    assert values["w carga nudo 2"] == pytest.approx(book["plate_b2"], rel=0.01)
    assert node.status == Status.PASS
    assert _values(_by(checks, "Biela", "barra 0"))["ws nudo 1"] == pytest.approx(book["width_a_b1"], rel=0.01)
    assert _values(_by(checks, "Biela", "barra 2"))["ws nudo 2"] == pytest.approx(book["width_b2_c"], rel=0.01)
    assert not [c for c in checks if c.status == Status.INCOMPLETE]
    assert all(c.status == Status.PASS for c in checks), [(c.name, c.member, c.status, c.note) for c in checks if c.status != Status.PASS]


@pytest.mark.parametrize("name", ["aci-318-25", "nsr-10"])
def test_no_interior_node_is_left_incomplete(name: str) -> None:
    _, checks = _wight_group(name)
    assert not [c for c in checks if c.status == Status.INCOMPLETE]


# --- ACI MNL-17(21), Ej. E2: nudos interiores N2 (CCT) y N3 (CTT) ---


def _mnl_e2(thickness: float = 20 * IN) -> dict:
    """La viga de gran altura de E2 entera (simétrica): nudos N1 (0, 6.5), N2 (45, 84.5), N3 (45, 6.5), N4 (90, 84.5) in
    y sus simétricos respecto de x = 135 in; cargas de 456 kips en N4 y N4′; apoyo fijo en N1 y rodillo en N1′."""
    xs = (0.0, 45.0, 45.0, 90.0, 180.0, 225.0, 225.0, 270.0)
    ys = (6.5, 84.5, 6.5, 84.5, 84.5, 6.5, 84.5, 6.5)
    nodes = tuple((x * IN, y * IN) for x, y in zip(xs, ys, strict=True))
    # S3, S1, T3, T2, S4, T1, S2, S4', T3', S1', S3', T2'
    bars = ((0, 1), (1, 3), (1, 2), (0, 2), (2, 3), (2, 5), (3, 4), (5, 4), (6, 5), (6, 4), (7, 6), (7, 5))
    gs = GroundStructure(2, nodes, bars, tuple(math.dist(nodes[a], nodes[b]) for a, b in bars))
    loads = [nodal_forces(8, 2, {3: (0.0, -456 * KIP), 4: (0.0, -456 * KIP)})]
    profile = PROFILES["aci-318-25"]
    fc, fy = 4000 * PSI, 60000 * PSI
    stresses = lp_stresses(profile, fc, fy)
    layout = optimize_layout(gs, {0: (True, True), 7: (False, True)}, loads, LayoutOptions(stresses.sigma_t, stresses.sigma_c))
    domain = Domain(((-16 * IN, 0.0), (286 * IN, 0.0), (286 * IN, 90 * IN), (-16 * IN, 90 * IN)))
    plates = tuple(Plate((n,), 18 * IN) for n in (0, 7, 3, 4))
    ties = {5: TieBars("#9", 12, 6.5 * IN, cover=2 * IN), 3: TieBars("#9", 6, 3 * IN, cover=2 * IN),
            11: TieBars("#9", 6, 3 * IN, cover=2 * IN), 2: TieBars("#5", 36, 10 * IN, cover=2 * IN),
            8: TieBars("#5", 36, 10 * IN, cover=2 * IN)}  # T3: tres estribos No. 5 apilados, 6 ramas, en 6 filas (11.1 in²)
    # malla #4 a 8 in como el manual, con el área exacta de la #4 (0.20 in² = 129.032 mm²; el catálogo redondea a 129 y daría
    # 0.0024996 < 0.0025)
    mesh = DistributedMesh((MeshLayer("#4", 8 * IN, 0.0), MeshLayer("#4", 8 * IN, 90.0)), planes=2, plane_spacing=14 * IN)
    details = StmDetails(thickness=thickness, cover=2 * IN, plates=plates, ties=ties, mesh=mesh,
                         roles={1: "boundary", 6: "boundary", 9: "boundary"})
    catalog = tuple(spec.model_copy(update={"area_mm2": 0.20 * IN**2}) if spec.designation == "#4" else spec for spec in BARS)
    basis = Basis(profile, _materials(fc, fy), catalog, LEVEL["aci-318-25"])
    return {"layout": layout, "domain": domain, "loads": loads, "details": details, "basis": basis}


def test_mnl17_e2_interior_nodes() -> None:
    """N2 (CCT): cara de S1 = 264 000/(2040·20) = 6.5 in; N3 (CTT): altura por la transferencia T1 − T2 =
    263 000/(0.75·2040·20) = 8.6 in (MNL-17 E2, Steps 10 y 12), dentro del 1 %."""
    case = _mnl_e2()
    checks = stm_checks(case["basis"], case["layout"], case["domain"], case["loads"], case["details"])
    assert _values(_by(checks, "Nudo", "nudo 1"))["w barra 1"] == pytest.approx(6.5 * IN, rel=0.01)
    assert _values(_by(checks, "Nudo", "nudo 2"))["w barra 5"] == pytest.approx(8.6 * IN, rel=0.01)
    assert not [c for c in checks if c.status == Status.INCOMPLETE]
    anchorage = _by(checks, "Tirante: anclaje", "barra 2 nudo 1")
    assert anchorage.capacity is not None and anchorage.capacity > 0


def test_a_bottle_that_does_not_fit_is_a_note() -> None:
    """S2 de E2 (cordón superior entre N4 y N4′, a 5.5 in del borde): el trapecio cabe; la botella (bef = a + ℓ/6) se sale:
    nota, no FAIL (decisión del usuario)."""
    case = _mnl_e2()
    checks = stm_checks(case["basis"], case["layout"], case["domain"], case["loads"], case["details"])
    fit = _by(checks, "Biela: cabida", "barra 6")
    assert fit.status == Status.PASS and "botella" in fit.note


# --- Solapes y salidas del dominio ---


def test_a_thin_member_does_not_fit() -> None:
    """E2 con 50 mm de espesor: las caras crecen ~10 veces y las zonas nodales se salen o se superponen (FAIL)."""
    case = _mnl_e2(thickness=50.0)
    checks = stm_checks(case["basis"], case["layout"], case["domain"], case["loads"], case["details"])
    failed = [c for c in checks if c.name in {"Nudo", "Biela: cabida"} and c.status == Status.FAIL]
    assert failed and any("dominio" in c.note or "superpone" in c.note for c in failed)


def test_crossing_struts_do_not_fit() -> None:
    """Dos diagonales a compresión que se cruzan fuera de un nudo: sus bandas se superponen (23.2.6)."""
    nodes = ((0.0, 0.0), (1000.0, 0.0), (1000.0, 1000.0), (0.0, 1000.0))
    bars = ((0, 2), (1, 3))
    gs = GroundStructure(2, nodes, bars, tuple(math.dist(nodes[a], nodes[b]) for a, b in bars))
    p = 100e3
    loads = [nodal_forces(4, 2, {3: (p, -p), 2: (-p, -p)})]
    layout = optimize_layout(gs, {0: (True, True), 1: (True, True)}, loads, LayoutOptions(300.0, 15.0))
    domain = Domain(((-300.0, -300.0), (1300.0, -300.0), (1300.0, 1300.0), (-300.0, 1300.0)))
    basis = Basis(PROFILES["aci-318-25"], _materials(28.0, 420.0), BARS, "ordinary")
    checks = stm_checks(basis, layout, domain, loads, StmDetails(thickness=200.0, cover=40.0, restraint="a"))
    fit = _by(checks, "Biela: cabida", "barra 0")
    assert fit.status == Status.FAIL and "superpone" in fit.note
