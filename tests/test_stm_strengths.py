"""Tensiones normativas del LP de bielas y tirantes y área de los tirantes (fase F5a, D-191), en los dos perfiles.

Validación: el oráculo propio de cada perfil (tests/oracles/<perfil>/derived_stm_strengths.json, tablas transcritas
del PDF de ACI CODE-318-25 y de NSR-10) y propiedades: las áreas de los tirantes de un LP resuelto con las tensiones del
perfil coinciden con su área de acero; las categorías inexistentes, el concreto liviano y single_area dan el estado que
corresponde.
"""

import json
import math
from pathlib import Path
from typing import Any

import pytest

from structurelab_rc.codes.registry import PROFILES
from structurelab_rc.domain.status import Status
from structurelab_rc.domain.strut_and_tie import lp_stresses, tie_requirements
from structurelab_rc.mechanics.stm.domain import effective_domain
from structurelab_rc.mechanics.stm.ground import ground_structure
from structurelab_rc.mechanics.stm.layout import LayoutOptions, optimize_layout
from structurelab_rc.mechanics.stm.loads import combine, nodal_forces

ORACLES = Path(__file__).parent / "oracles"
CASES = {"aci-318-25": json.loads((ORACLES / "aci_318_25" / "derived_stm_strengths.json").read_text(encoding="utf-8")),
         "nsr-10": json.loads((ORACLES / "nsr_10" / "derived_stm_strengths.json").read_text(encoding="utf-8"))}
REL = 1e-12


@pytest.mark.parametrize("name", CASES)
def test_code_functions_match_the_oracle(name: str) -> None:
    code, oracle = PROFILES[name].strut_and_tie, CASES[name]
    assert code.strength_reduction() == pytest.approx(oracle["phi"], rel=REL)
    assert code.tie_yield_limit() == pytest.approx(oracle["fy_max"], rel=REL)
    for row in oracle["beta_s"]:
        assert code.strut_coefficient(row["category"], row["lam"]) == pytest.approx(row["beta_s"], rel=REL)
    assert code.strut_coefficient("inexistente", 1.0) is None
    for row in oracle["beta_c"]:
        assert code.confinement_factor(row["a1"], row["a2"]) == pytest.approx(row["beta_c"], rel=REL)
    for row in oracle["stresses"]:
        beta_s = code.strut_coefficient(row["category"], 1.0)
        assert beta_s is not None
        assert code.strut_effective_strength(row["fc"], beta_s, row["beta_c"]) == pytest.approx(row["fce"], rel=REL)
    for row in oracle["ties"]:
        assert code.tie_nominal_strength(1000.0, row["fy"]) == pytest.approx(row["nominal_1000"], rel=REL)


@pytest.mark.parametrize("name", CASES)
def test_lp_stresses_match_the_oracle(name: str) -> None:
    oracle = CASES[name]
    for row in oracle["stresses"]:
        stresses = lp_stresses(PROFILES[name], row["fc"], row["fy"], row["category"], beta_c=row["beta_c"])
        assert stresses.status == Status.PASS
        assert stresses.sigma_c == pytest.approx(row["sigma_c"], rel=REL)
        assert stresses.sigma_t == pytest.approx(row["sigma_t"], rel=REL)
        assert stresses.phi == pytest.approx(oracle["phi"], rel=REL)
        assert stresses.fce == pytest.approx(row["fce"], rel=REL)
        assert stresses.fy == pytest.approx(min(row["fy"], oracle["fy_max"]), rel=REL)
        assert stresses.clauses


@pytest.mark.parametrize("name", CASES)
def test_the_default_category_assumes_distributed_reinforcement(name: str) -> None:
    """[M-3] y D-191: por omisión, la biela interior con el refuerzo distribuido de ACI 23.5 o NSR C-A.3.3 (βs = 0.75); F5b
    lo verifica (ajuste del usuario)."""
    stresses = lp_stresses(PROFILES[name], 28.0, 420.0)
    assert stresses.category == CASES[name]["default_category"]
    assert stresses.beta_s == pytest.approx(0.75)


@pytest.mark.parametrize("name", CASES)
def test_unknown_category_and_lightweight_concrete_block(name: str) -> None:
    """Lo no implementado es BLOCKED (D-192): una categoría que no existe en el perfil y el concreto liviano (D-028), con
    el mismo λ compartido de domain/shear_strength."""
    blocked = lp_stresses(PROFILES[name], 28.0, 420.0, "inexistente")
    assert blocked.status == Status.BLOCKED and blocked.errors
    lightweight = lp_stresses(PROFILES[name], 28.0, 420.0, concrete="lightweight")
    assert lightweight.status == Status.BLOCKED and lightweight.errors


def test_aci_categories_are_not_nsr_categories() -> None:
    """Cada perfil con su vocabulario (sin respaldo cruzado)."""
    assert lp_stresses(PROFILES["nsr-10"], 28.0, 420.0, "distributed_reinforcement").status == Status.BLOCKED
    assert lp_stresses(PROFILES["aci-318-25"], 28.0, 420.0, "bottle_reinforced").status == Status.BLOCKED


def _x22(options: LayoutOptions) -> Any:
    """X22-1 de F3 (N y mm, malla de 400 mm, C1–C4)."""
    domain = effective_domain(((0.0, 0.0), (1600.0, 0.0), (1600.0, 1200.0), (0.0, 1200.0)))
    gs = ground_structure(domain, 400.0, extra_points=((100.0, 0.0), (1500.0, 0.0)))

    def node(x: float, y: float) -> int:
        return next(k for k, point in enumerate(gs.nodes) if math.dist(point, (x, y)) < 1e-6)

    restraints: dict[int, tuple[bool, ...]] = {node(100.0, 0.0): (True, True), node(1500.0, 0.0): (False, True)}
    count, couple = len(gs.nodes), 250e6 / 800.0
    left, right = node(400.0, 1200.0), node(1200.0, 1200.0)
    base = [nodal_forces(count, 2, {left: (0.0, -150e3), right: (0.0, -150e3)}),
            nodal_forces(count, 2, {left: (-50e3, 0.0), right: (-50e3, 0.0)}),
            nodal_forces(count, 2, {left: (0.0, -couple), right: (0.0, couple)})]
    return optimize_layout(gs, restraints, combine(base, [[1.0, 1.0, 0.0], [1.0, 0.0, 1.0], [0.0, 1.0, 1.0], [1.0, 1.0, 1.0]]),
                           options)


@pytest.mark.parametrize("name", CASES)
def test_tie_areas_are_the_lp_steel_areas(name: str) -> None:
    """Ats,req = Fut/(φ·fy) con la mayor tracción entre combinaciones; con σt = φ·fy coincide con la a_t del LP."""
    stresses = lp_stresses(PROFILES[name], 28.0, 420.0)
    layout = _x22(LayoutOptions(stresses.sigma_t, stresses.sigma_c))
    requirements = tie_requirements(layout, stresses)
    assert requirements.check.status == Status.PASS and requirements.check.name == "Tirantes"
    assert requirements.ties
    steel = layout.steel_areas or ()
    for tie in requirements.ties:
        member = next(m for m in layout.members if m.bar == tie.bar)
        assert tie.force == pytest.approx(max(member.forces), rel=REL)
        assert tie.combination == member.tension_combination
        assert tie.area == pytest.approx(tie.force / (stresses.phi * stresses.fy), rel=REL)
        assert tie.area == pytest.approx(steel[tie.bar], rel=1e-6)
    assert {tie.bar for tie in requirements.ties} == {m.bar for m in layout.members if m.kind in {"tie", "mixed"}}


def test_single_area_layouts_are_rejected() -> None:
    """single_area solo valida contra lo publicado (D-187): F5 la rechaza con BLOCKED y no calcula áreas."""
    stresses = lp_stresses(PROFILES["aci-318-25"], 28.0, 420.0)
    layout = _x22(LayoutOptions(stresses.sigma_t, stresses.sigma_t, formulation="single_area"))
    requirements = tie_requirements(layout, stresses)
    assert requirements.check.status == Status.BLOCKED and requirements.ties == ()
    assert "single_area" in requirements.check.errors[0].message
