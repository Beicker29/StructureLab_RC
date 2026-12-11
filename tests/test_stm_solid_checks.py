"""Verificaciones 3D del modelo de bielas y tirantes (fase F7b, D-199), en los dos perfiles.

Validación: ACI MNL-17(21), cap. 14, Ejemplo 5 (cabezal de cinco pilotes, ACI 318-19, in.-lb) convertido a SI, con 1 % de
tolerancia (los valores del libro están redondeados). E5 usa βs = 0.6 para las bielas del cabezal (la regla de ACI 318-19,
que ya no está en 318-25): sus números coinciden con el perfil NSR-10 (C-A.3.2.2(b), 0.60λ). En ACI 318-25 manda la norma
(decisión del usuario): la misma biela sin malla va con la fila (f), βs = 0.4. E5 supone βc = 1 por conservadurismo
(confinement=False); βc > 1 se prueba en un caso derivado. Además: bielas de borde solo por declaración, restricción
automática de 23.5.3(b), cabida 3D y que el módulo no tenga literales de norma.
"""

import ast
import math
from pathlib import Path
from typing import Any

import pytest

from structurelab_rc.codes.registry import PROFILES
from structurelab_rc.domain.basis import Basis
from structurelab_rc.domain.check import Check
from structurelab_rc.domain.status import Status
from structurelab_rc.domain.strut_and_tie import AreaPlate, SolidDetails, TieBars, lp_stresses, solid_checks
from structurelab_rc.mechanics.stm import solid
from structurelab_rc.mechanics.stm.ground import GroundStructure
from structurelab_rc.mechanics.stm.layout import LayoutOptions, optimize_layout
from structurelab_rc.mechanics.stm.loads import nodal_forces
from structurelab_rc.model.project import Materials
from structurelab_rc.setup import load_engine

IN, KIP, PSI = 25.4, 4448.2216152605, 0.006894757293168361
BARS = load_engine().bars
LEVEL = {"aci-318-25": "ordinary", "nsr-10": "DMO"}
BOOK = 0.01  # los valores de E5 están redondeados a tres cifras
CORNERS = ((-1.0, -1.0), (1.0, -1.0), (1.0, 1.0), (-1.0, 1.0))
S3, S1, S2, T1 = (0,), (1, 2, 3, 4), (5, 6, 7, 8), (9, 10, 11, 12)


def _materials(fc: float, fy: float) -> Materials:
    return Materials(fc=fc, fy=fy, fyt=fy, concrete="normalweight", coating="uncoated")


def _e5(name: str, corner: float, center: float, centroid: float, *, boundary: bool = True) -> dict[str, Any]:
    """La cercha de E5 (Fig. E5.2): el nudo superior central 0 sobre el pilote 5 (biela S3), los superiores de esquina 1–4
    a ±7 in (las cargas de la columna) sobre los pilotes de esquina 6–9 a ±42 in (bielas S1), las bielas S2 entre los
    nudos superiores de esquina y los tirantes T1 entre los pilotes de esquina. El prisma arranca en la cabeza de los
    pilotes (z = 0, sin los 6 in de empotramiento) y mide 46 in (h = 52 in); los nudos inferiores van en el centroide del
    tirante y los superiores 29.5 in más arriba (profundidad de la cercha del libro).
    corner y center: cargas (N) en los nudos superiores de esquina y central; centroid: altura del centroide del tirante."""
    zb, zt = centroid, centroid + 29.5 * IN
    nodes = ((0.0, 0.0, zt), *((7 * IN * sx, 7 * IN * sy, zt) for sx, sy in CORNERS), (0.0, 0.0, zb),
             *((42 * IN * sx, 42 * IN * sy, zb) for sx, sy in CORNERS))
    bars = ((0, 5), (1, 6), (2, 7), (3, 8), (4, 9), (1, 2), (2, 3), (3, 4), (4, 1), (6, 7), (7, 8), (8, 9), (9, 6))
    gs = GroundStructure(3, nodes, bars, tuple(math.dist(nodes[a], nodes[b]) for a, b in bars))
    restraints: dict[int, tuple[bool, ...]] = {5: (False, False, True), 6: (True, True, True), 7: (False, True, True),
                                               8: (False, False, True), 9: (False, False, True)}
    loads = [nodal_forces(10, 3, {0: (0.0, 0.0, -center), **{n: (0.0, 0.0, -corner) for n in range(1, 5)}})]
    profile = PROFILES[name]
    fc, fy = 4000 * PSI, 60000 * PSI
    stresses = lp_stresses(profile, fc, fy)
    layout = optimize_layout(gs, restraints, loads, LayoutOptions(stresses.sigma_t, stresses.sigma_c))
    domain = solid.prism(((-60 * IN, -60 * IN), (60 * IN, -60 * IN), (60 * IN, 60 * IN), (-60 * IN, 60 * IN)), (), 0.0, 46 * IN)
    pile = (14 * IN, 14 * IN)
    side = math.sqrt(108.0) * IN  # E5, Step 7: A2 = (576 − 144)/4 = 108 in² para cada biela diagonal
    plates = (AreaPlate((0,), (12 * IN, 12 * IN)), *(AreaPlate((n,), (side, side)) for n in range(1, 5)),
              *(AreaPlate((n,), pile) for n in range(5, 10)))
    ties = {bar: TieBars("#9", 6, centroid, end="hook90", cover=3 * IN, clear_spacing=2 * IN, layers=2) for bar in T1}
    roles = {bar: "boundary" for bar in S2} if boundary else {}
    details = SolidDetails(cover=3 * IN, plates=plates, ties=ties, roles=roles, confinement=False)
    basis = Basis(profile, _materials(fc, fy), BARS, LEVEL[name])
    checks = solid_checks(basis, layout, domain, loads, details)
    return {"layout": layout, "checks": checks, "domain": domain}


def _by(checks: tuple[Check, ...], name: str, member: str = "") -> Check:
    found = [check for check in checks if check.name == name and (not member or check.member == member)]
    assert len(found) == 1, (name, member, [(c.name, c.member) for c in checks])
    return found[0]


def _values(check: Check) -> dict[str, float]:
    return dict(check.values)


# --- MNL-17 E5, caso I (perfil NSR-10: βs = 0.6 como el libro) ---


def test_e5_case_one_forces() -> None:
    """Step 5: S1 = −430, S2 = −261, S3 = −220 y T1 = 261 kip."""
    case = _e5("nsr-10", 220 * KIP, 220 * KIP, 7.5 * IN)
    forces = {m.bar: m.forces[0] for m in case["layout"].members}
    assert all(forces[bar] == pytest.approx(-430 * KIP, rel=BOOK) for bar in S1)
    assert all(forces[bar] == pytest.approx(-261 * KIP, rel=BOOK) for bar in S2)
    assert forces[0] == pytest.approx(-220 * KIP, rel=BOOK)
    assert all(forces[bar] == pytest.approx(261 * KIP, rel=BOOK) for bar in T1)


def test_e5_case_one_bottom_node_and_strut() -> None:
    """Step 7, nudo N1 sobre el pilote: ws = 14·sin30.8° + 15·cos30.8° = 20.1 in (R23.2.6b, wt = 2 × 7.5 in) y φFns =
    1530 psi × 14 in × 20.1 in = 430.5 kip. El aplastamiento difiere del libro por la norma (decisión del usuario: si E5
    contradice la norma, manda la norma): N1 ancla dos tirantes T1 (en x y en y), así que es CTT (Tabla 23.9.2 / C-A.5.2.3,
    βn = 0.6) y φFnn = 0.75·0.85·0.6·4000 psi × 196 in² = 299.88 kip ≥ 220 kip; E5 lo trata como CCT (2040 psi, 399.84
    kip) porque mira el nudo en el plano de un solo tirante."""
    case = _e5("nsr-10", 220 * KIP, 220 * KIP, 7.5 * IN)
    node = _values(_by(case["checks"], "Nudo", "nudo 6"))
    assert node["R placa"] == pytest.approx(220 * KIP, rel=BOOK)
    assert node["A1"] == pytest.approx(196 * IN**2, rel=1e-9)
    assert node["fce"] == pytest.approx(0.85 * 0.6 * 4000 * PSI, rel=1e-9)
    assert 0.75 * node["fce"] * node["A1"] == pytest.approx(299.88 * KIP, rel=BOOK)
    strut = _values(_by(case["checks"], "Biela", "barra 1"))
    assert strut["beta s"] == pytest.approx(0.6, rel=1e-9)
    assert strut["Acs nudo 6"] == pytest.approx(14 * 20.1 * IN**2, rel=BOOK)
    assert strut["phi Fns nudo 6"] == pytest.approx(430.5 * KIP, rel=BOOK)


def test_e5_case_one_center_strut_and_ties() -> None:
    """Step 7: S3 con Acs = 144 in² da φFns = 1530 psi × 144 in² = 220.3 kip ≥ 220 kip; Ats de T1 = 261 kip/(0.75 × 60
    ksi) = 5.8 in²; S2 declarada de borde va con βs = 1.0."""
    case = _e5("nsr-10", 220 * KIP, 220 * KIP, 7.5 * IN)
    center = _by(case["checks"], "Biela", "barra 0")
    assert _values(center)["phi Fns nudo 0"] == pytest.approx(220.3 * KIP, rel=BOOK)
    assert center.status == Status.PASS
    tie = _by(case["checks"], "Tirante: area", "barra 9")
    assert tie.demand == pytest.approx(5.8 * IN**2, rel=BOOK)
    assert tie.status == Status.PASS
    boundary = _by(case["checks"], "Biela", "barra 5")
    assert _values(boundary)["beta s"] == pytest.approx(1.0, rel=1e-9)
    assert "declarada de borde" in boundary.note


def test_e5_case_two_bottom_node() -> None:
    """Step 12, nudo N1 del caso II (la reacción mayor, 228 kip; el mismo nudo con 228 kip en la esquina): wt = 2 × 8 in,
    ws = 20.9 in, φFns = 447.7 kip ≥ S1 = 445 kip; Ats de T1 = 271 kip/45 ksi = 6.0 in²."""
    case = _e5("nsr-10", 228 * KIP, 188 * KIP, 8 * IN)
    strut = _by(case["checks"], "Biela", "barra 1")
    assert -min(m.forces[0] for m in case["layout"].members if m.bar == 1) == pytest.approx(445 * KIP, rel=BOOK)
    assert _values(strut)["Acs nudo 6"] == pytest.approx(14 * 20.9 * IN**2, rel=BOOK)
    assert _values(strut)["phi Fns nudo 6"] == pytest.approx(447.7 * KIP, rel=BOOK)
    assert _by(case["checks"], "Tirante: area", "barra 9").demand == pytest.approx(6.0 * IN**2, rel=BOOK)


def test_e5_in_aci_318_25_uses_the_code_not_the_book() -> None:
    """Con ACI 318-25 la biela diagonal sin malla va con la fila (f), βs = 0.4 (no el 0.6 de ACI 318-19 que usa E5); la
    declarada de borde, 1.0."""
    case = _e5("aci-318-25", 220 * KIP, 220 * KIP, 7.5 * IN)
    assert _values(_by(case["checks"], "Biela", "barra 1"))["beta s"] == pytest.approx(0.4, rel=1e-9)
    assert _values(_by(case["checks"], "Biela", "barra 5"))["beta s"] == pytest.approx(1.0, rel=1e-9)


def test_boundary_is_never_automatic_in_3d() -> None:
    """Sin declaración, S2 (horizontal, junto a la cara superior) es interior: βs = 0.6 en NSR, sin nota de borde."""
    case = _e5("nsr-10", 220 * KIP, 220 * KIP, 7.5 * IN, boundary=False)
    strut = _by(case["checks"], "Biela", "barra 5")
    assert _values(strut)["beta s"] == pytest.approx(0.6, rel=1e-9)
    assert "borde" not in strut.note


def test_square_struts_are_a_module_hypothesis() -> None:
    """La forma cuadrada de la biela sale en la memoria como hipótesis del módulo (la norma no fija la forma; 23.2.2), y
    las fórmulas del comentario y el reparto de la placa citan su fuente."""
    case = _e5("aci-318-25", 220 * KIP, 220 * KIP, 7.5 * IN)
    strut = _by(case["checks"], "Biela", "barra 1")
    assert "Hipotesis del modulo" in strut.note and "23.2.2" in strut.note
    assert "R23.2.6" in strut.clause and "Wight" in strut.clause
    assert "Hipotesis del modulo" in _by(case["checks"], "Biela: cabida", "barra 1").note


# --- Casos derivados ---


def _pyramid(name: str, plan: float, *, near_edge: bool = False, confinement: bool = True,
             restraint: str | None = None) -> tuple[dict[int, Check], tuple[Check, ...]]:
    """El cabezal de 4 pilotes de F7a (a = 600, h = 800 mm) con P = 2000 kN en un prisma de planta ±plan y alto 1000 mm:
    placas de 300 × 300 en los pilotes (cara inferior) y de 400 × 400 bajo la carga (cara superior), tirantes por el
    perímetro. near_edge: el prisma corta a 100 mm del borde de las placas de los pilotes."""
    a, h, z = 600.0, 800.0, 100.0
    nodes = ((0.0, 0.0, z + h), *((a * sx, a * sy, z) for sx, sy in CORNERS))
    bars = ((0, 1), (0, 2), (0, 3), (0, 4), (1, 2), (2, 3), (3, 4), (4, 1))
    gs = GroundStructure(3, nodes, bars, tuple(math.dist(nodes[i], nodes[j]) for i, j in bars))
    restraints: dict[int, tuple[bool, ...]] = {1: (True, True, True), 2: (False, True, True), 3: (False, False, True),
                                               4: (False, False, True)}
    loads = [nodal_forces(5, 3, {0: (0.0, 0.0, -2.0e6)})]
    profile = PROFILES[name]
    stresses = lp_stresses(profile, 28.0, 420.0)
    layout = optimize_layout(gs, restraints, loads, LayoutOptions(stresses.sigma_t, stresses.sigma_c))
    edge = a + 150.0 + 100.0 if near_edge else plan
    domain = solid.prism(((-edge, -edge), (edge, -edge), (edge, edge), (-edge, edge)), (), 0.0, 1000.0)
    plates = (AreaPlate((0,), (400.0, 400.0)), *(AreaPlate((n,), (300.0, 300.0)) for n in range(1, 5)))
    ties = {bar: TieBars("#6", 6, z) for bar in range(4, 8)}
    details = SolidDetails(cover=50.0, plates=plates, ties=ties, confinement=confinement, restraint=restraint)
    basis = Basis(profile, _materials(28.0, 420.0), BARS, LEVEL[name])
    checks = solid_checks(basis, layout, domain, loads, details)
    return {i: _by(checks, "Nudo", f"nudo {i}") for i in range(5)}, checks


def test_confinement_factor_on_a_pile_near_the_edge() -> None:
    """ACI Tabla 23.4.3(b) con A2 de 22.8.3.2 (D-192, decisión 8): el pilote de 300 × 300 a 100 mm del borde en las dos
    direcciones da un retiro de 100 mm (la holgura menor), A2 = 500², βc = √(A2/A1) = 5/3. En NSR βc = 1; con
    confinement=False, 1."""
    nodes, _ = _pyramid("aci-318-25", 0.0, near_edge=True)
    pile = _values(nodes[1])
    assert pile["A1"] == pytest.approx(300.0**2, rel=1e-9)
    assert pile["A2"] == pytest.approx(500.0**2, rel=1e-9)
    assert pile["beta c"] == pytest.approx(5 / 3, rel=1e-9)
    nodes, _ = _pyramid("aci-318-25", 0.0, near_edge=True, confinement=False)
    assert _values(nodes[1])["beta c"] == pytest.approx(1.0, rel=1e-9)
    nodes, _ = _pyramid("nsr-10", 0.0, near_edge=True)
    assert _values(nodes[1])["beta c"] == pytest.approx(1.0, rel=1e-9)


def test_restraint_23_5_3_b_is_evaluated_in_3d() -> None:
    """ACI 23.5.3(b): en una planta amplia, las diagonales del cabezal quedan restringidas (el concreto a cada lado ≥ la
    mitad de su ancho, medido perpendicular al eje en su tramo libre): no exigen malla (Tabla 23.5.1, fila (c)) y el Check
    lo dice. Una biela a 400 mm de una cara lateral (ancho ≈ 530 mm) no lo está y, sin la malla 3D (no implementada), el
    Check da BLOCKED. Declarada, la restricción manda; en NSR no se exige malla."""
    _, wide = _pyramid("aci-318-25", 3000.0)
    mesh = _by(wide, "Refuerzo distribuido")
    assert mesh.status == Status.PASS
    assert "23.5.3(b)" in mesh.note and "automatica" in mesh.note
    assert _by(_single(400.0), "Refuerzo distribuido").status == Status.BLOCKED
    assert _by(_single(400.0, restraint="a"), "Refuerzo distribuido").status == Status.PASS
    assert _by(_single(400.0, profile="nsr-10"), "Refuerzo distribuido").status == Status.PASS


def test_fit_in_3d() -> None:
    """Cabida 3D (hipótesis del módulo, D-199): en la planta amplia las bielas y los tirantes caben; una biela de 2000 kN
    a 60 mm de la cara lateral, con su ancho √(F/(φ·fce)) ≈ 530 mm, sale del prisma."""
    _, wide = _pyramid("aci-318-25", 3000.0)
    assert all(c.status == Status.PASS for c in wide if c.name in {"Biela: cabida", "Tirante: cabida"})
    tight = _by(_single(60.0, restraint="a"), "Biela: cabida", "barra 0")
    assert tight.status == Status.FAIL
    assert "sale del prisma" in tight.note


def _single(x: float, *, restraint: str | None = None, profile: str = "aci-318-25") -> tuple[Check, ...]:
    """Una biela de 2000 kN que corre paralela a la cara lateral x = 0, a la distancia x, entre dos placas de 300 × 300."""
    nodes = ((x, 0.0, 900.0), (x, 1500.0, 100.0))
    gs = GroundStructure(3, nodes, ((0, 1),), (math.dist(*nodes),))
    restraints: dict[int, tuple[bool, ...]] = {1: (True, True, True)}
    axis = (0.0, 1500.0, -800.0)
    scale = 2.0e6 / math.hypot(*axis)
    loads = [nodal_forces(2, 3, {0: tuple(c * scale for c in axis)})]
    code = PROFILES[profile]
    stresses = lp_stresses(code, 28.0, 420.0)
    layout = optimize_layout(gs, restraints, loads, LayoutOptions(stresses.sigma_t, stresses.sigma_c))
    domain = solid.prism(((0.0, -500.0), (2000.0, -500.0), (2000.0, 2000.0), (0.0, 2000.0)), (), 0.0, 1000.0)
    plates = (AreaPlate((0,), (300.0, 300.0)), AreaPlate((1,), (300.0, 300.0)))
    basis = Basis(code, _materials(28.0, 420.0), BARS, LEVEL[profile])
    return solid_checks(basis, layout, domain, loads, SolidDetails(cover=50.0, plates=plates, restraint=restraint))


def test_struts_that_overlap_in_3d() -> None:
    """Dos bielas que no comparten nudo y pasan a menos de (w1 + w2)/2 una de otra se superponen (23.2.6; D-199)."""
    nodes = ((0.0, 0.0, 800.0), (1000.0, 1000.0, 200.0), (1000.0, 0.0, 800.0), (0.0, 1000.0, 200.0))
    bars = ((0, 1), (2, 3))
    gs = GroundStructure(3, nodes, bars, tuple(math.dist(nodes[a], nodes[b]) for a, b in bars))
    restraints: dict[int, tuple[bool, ...]] = {1: (True, True, True), 3: (True, True, True)}
    d0 = [b - a for a, b in zip(nodes[0], nodes[1], strict=True)]
    d1 = [b - a for a, b in zip(nodes[2], nodes[3], strict=True)]
    loads = [nodal_forces(4, 3, {0: tuple(c * 1.0e6 / math.hypot(*d0) for c in d0),
                                 2: tuple(c * 1.0e6 / math.hypot(*d1) for c in d1)})]
    profile = PROFILES["nsr-10"]
    stresses = lp_stresses(profile, 28.0, 420.0)
    layout = optimize_layout(gs, restraints, loads, LayoutOptions(stresses.sigma_t, stresses.sigma_c))
    domain = solid.prism(((-1000.0, -1000.0), (2000.0, -1000.0), (2000.0, 2000.0), (-1000.0, 2000.0)), (), 0.0, 1000.0)
    plates = tuple(AreaPlate((n,), (300.0, 300.0)) for n in range(4))
    basis = Basis(profile, _materials(28.0, 420.0), BARS, LEVEL["nsr-10"])
    checks = solid_checks(basis, layout, domain, loads, SolidDetails(cover=50.0, plates=plates))
    fit = _by(checks, "Biela: cabida", "barra 0")
    assert fit.status == Status.FAIL and "se superpone con la biela 1" in fit.note


def test_plate_shared_by_two_struts() -> None:
    """La placa se reparte entre las bielas en proporción a la componente de su fuerza normal a la placa (Wight 9.ª ed.,
    Ej. 17-1; D-192, decisión 6): con dos bielas simétricas, cada una toma la mitad y Acs = (A/2)·sinθ + A_tr·cosθ, con
    A_tr = F·cosθ/(φ·fce,n) (cara trasera requerida, sin tirante)."""
    nodes = ((0.0, 0.0, 900.0), (-800.0, 0.0, 100.0), (800.0, 0.0, 100.0))
    bars = ((0, 1), (0, 2), (1, 2))
    gs = GroundStructure(3, nodes, bars, tuple(math.dist(nodes[a], nodes[b]) for a, b in bars))
    restraints: dict[int, tuple[bool, ...]] = {1: (True, True, True), 2: (False, True, True)}
    loads = [nodal_forces(3, 3, {0: (0.0, 0.0, -1.0e6)})]
    profile = PROFILES["nsr-10"]
    stresses = lp_stresses(profile, 28.0, 420.0)
    layout = optimize_layout(gs, restraints, loads, LayoutOptions(stresses.sigma_t, stresses.sigma_c))
    domain = solid.prism(((-1500.0, -1000.0), (1500.0, -1000.0), (1500.0, 1000.0), (-1500.0, 1000.0)), (), 0.0, 1000.0)
    plates = (AreaPlate((0,), (400.0, 400.0)), AreaPlate((1,), (300.0, 300.0)), AreaPlate((2,), (300.0, 300.0)))
    basis = Basis(profile, _materials(28.0, 420.0), BARS, LEVEL["nsr-10"])
    checks = solid_checks(basis, layout, domain, loads, SolidDetails(cover=50.0, plates=plates))
    theta = math.atan2(800.0, 800.0)
    force = 0.5e6 / math.sin(theta)
    fce_node = 0.85 * 1.0 * 28.0  # nudo CCC de C-A.5.2.1 (oráculo independiente del código)
    expected = 400.0**2 / 2 * math.sin(theta) + force * math.cos(theta) / (0.75 * fce_node) * math.cos(theta)
    assert _values(_by(checks, "Biela", "barra 0"))["Acs nudo 0"] == pytest.approx(expected, rel=1e-9)


# --- Reutilización: sin literales de norma ---


def test_solid_checks_has_no_code_literals() -> None:
    """solid_checks.py no repite nada normativo (decisión del usuario): φ, 0.85, βs, βn, βc, 25° y los límites de fy
    vienen de codes/<perfil>/. Sus literales numéricos son 0, 1, 2 o ½ (geometría) o constantes de tolerancia con nombre
    a nivel de módulo."""
    source = Path(__file__).parents[1] / "src" / "structurelab_rc" / "domain" / "strut_and_tie" / "solid_checks.py"
    tree = ast.parse(source.read_text(encoding="utf-8"))
    named = {id(node.value) for node in tree.body if isinstance(node, ast.Assign) and isinstance(node.value, ast.Constant)}
    forbidden = {0.75, 0.85, 0.4, 0.6, 0.8, 25.0, 550.0, 420.0, 0.0025, 0.003, 0.65, 0.9}
    found = [(node.lineno, node.value) for node in ast.walk(tree)
             if isinstance(node, ast.Constant) and isinstance(node.value, int | float) and not isinstance(node.value, bool)]
    assert not [item for item in found if float(item[1]) in forbidden], found
    loose = [(line, value) for line, value in found if value not in {0, 1, 2, 0.5, -1}
             and not any(id(c) in named for c in ast.walk(tree) if isinstance(c, ast.Constant) and c.lineno == line)]
    assert not loose, loose
