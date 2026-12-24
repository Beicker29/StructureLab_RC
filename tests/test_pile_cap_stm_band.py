"""La franja central de la dirección corta en un cabezal rectangular con STM (D-217): la revisión cuenta las franjas del STM que
caen dentro o fuera de ella y la malla inferior propuesta la cumple. Oráculo: tests/oracles/derive_pile_cap_band.py."""

import json
import math
from pathlib import Path
from typing import Any

import pytest
from frozen_examples import frozen

from structurelab_rc.codes.registry import PROFILES
from structurelab_rc.design.pile_cap.stm import bottom_mesh
from structurelab_rc.domain.basis import Basis
from structurelab_rc.domain.check import Check
from structurelab_rc.domain.footing.mesh import mat_rows
from structurelab_rc.domain.pile_cap.checks import cap_analysis
from structurelab_rc.domain.pile_cap.flexure import flexure_checks
from structurelab_rc.domain.status import Status
from structurelab_rc.model.footing import Band, BarSet, Mat
from structurelab_rc.model.loader import validate_input
from structurelab_rc.model.project import Project
from structurelab_rc.setup import load_engine

ORACLE = json.loads((Path(__file__).parent / "oracles" / "mechanics" / "pile_cap_band.json").read_text(encoding="utf-8"))
BARS = load_engine().bars
SPECS = {spec.designation: spec for spec in BARS}
PROFILE_FOLDERS = ("aci_318_25", "nsr_10")
CENTRAL, OUTSIDE = "Franja central malla inferior", "Fuera de la franja central malla inferior"


def _parts(folder: str, lx: float, ly: float, h: float = 900.0) -> tuple[Basis, Any, Any]:
    """El cabezal de cabezal_stm_escenarios con otra planta y los momentos de cara de sus cargas."""
    data = json.loads(frozen(folder, "cabezales", "cabezal_stm_escenarios.json").read_text(encoding="utf-8"))
    project = validate_input(data, Project)
    basis = Basis(PROFILES[project.profile], project.materials, BARS, project.seismic.level)
    cap = project.pile_caps[0]
    assert project.pile_soil is not None
    analysis = cap_analysis(basis, cap.model_copy(update={"method": "sections"}), project.pile_soil)
    return basis, cap.model_copy(update={"lx": lx, "ly": ly, "h": h, "cover": ORACLE["cover"]}), analysis


def _strips(items: list[list[Any]], turned: bool = False) -> tuple[Band, ...]:
    """Las franjas del oráculo; turned cambia x por y (la dirección corta pasa a ser la de las barras x)."""
    def point(x: float, y: float) -> tuple[float, float]:
        return (y, x) if turned else (x, y)
    return tuple(Band(start=point(x0, y0), end=point(x1, y1), width=ORACLE["width"], designation=name, count=count, layers=1,
                      level=level, layer_spacing=25.0) for level, (x0, y0, x1, y1, name, count) in enumerate(items))


def _mat(case: dict[str, Any], turned: bool = False) -> Mat:
    uniform = BarSet(designation=case["mesh"], spacing=case["spacing"], end="hook90")
    short = uniform.model_copy(update={"band_spacing": case["band_spacing"]})
    return Mat(first="x", x=short if turned else uniform, y=uniform if turned else short, bands=_strips(case["strips"], turned))


def _named(checks: list[Check], name: str) -> list[Check]:
    return [check for check in checks if check.name.startswith(name)]


# --- La revisión ---


@pytest.mark.parametrize("turned", [False, True])
@pytest.mark.parametrize("name", list(ORACLE["cases"]))
def test_the_strips_count_inside_or_outside_the_central_band(name: str, turned: bool) -> None:
    case = ORACLE["cases"][name]
    sides = (ORACLE["ly"], case["lx"]) if turned else (case["lx"], ORACLE["ly"])
    basis, cap, analysis = _parts("aci_318_25", *sides)
    mat = _mat(case, turned)
    cap = cap.model_copy(update={"bottom": mat})
    row = mat_rows(cap, mat, BARS)["x" if turned else "y"]
    assert row.area == pytest.approx(case["total"])
    checks = flexure_checks(basis, cap, analysis)
    (central,), outside = _named(checks, CENTRAL), _named(checks, OUTSIDE)
    assert central.capacity == pytest.approx(case["inside"])
    if case["outside"] is None:  # D-142: entre la franja y el borde no cabe ninguna barra
        assert not outside
        return
    values = dict(central.values)
    assert values["gamma s"] == pytest.approx(case["gamma"])
    assert central.demand == pytest.approx(case["gamma"] * values["As"])
    assert outside[0].capacity == pytest.approx(case["outside"])
    assert outside[0].demand == pytest.approx((1.0 - case["gamma"]) * values["As"])


# --- La malla propuesta ---


def _failing(basis: Basis, cap: Any, analysis: Any, mat: Mat) -> tuple[str, ...]:
    return tuple(check.name for check in flexure_checks(basis, cap.model_copy(update={"bottom": mat}), analysis)
                 if "malla inferior" in check.name and check.status is Status.FAIL)


@pytest.mark.parametrize("folder", PROFILE_FOLDERS)
@pytest.mark.parametrize(("lx", "ly", "turned"), [(2700.0, 2000.0, False), (2000.0, 2700.0, True), (2100.0, 2000.0, False),
                                                  (4000.0, 2000.0, False)])
def test_the_proposed_mesh_meets_the_central_band(folder: str, lx: float, ly: float, turned: bool) -> None:
    """Con las franjas del STM en los bordes, la malla propuesta lleva a la franja central γs·As y al resto (1 − γs)·As."""
    basis, cap, analysis = _parts(folder, lx, ly, 1200.0)
    strips = _strips([[-1000.0, -900.0, -1000.0, 900.0, "#7", 2], [1000.0, -900.0, 1000.0, 900.0, "#7", 2]], turned)
    seen: list[Mat] = []

    def failing(mat: Mat) -> tuple[str, ...]:
        seen.append(mat)
        return _failing(basis, cap, analysis, mat)

    found = bottom_mesh(basis, cap, strips, failing)
    assert not _failing(basis, cap, analysis, found)
    assert found.bands == strips
    assert len(seen) < 60  # baja de 25 en 25 mm, sin recorrer todas las parejas de separaciones
    for bar_set in (found.x, found.y):
        for spacing in (bar_set.spacing, bar_set.band_spacing or bar_set.spacing):
            assert spacing >= 100.0
            assert math.isclose(spacing % 25.0, 0.0, abs_tol=1e-9)


def test_a_mesh_that_already_complies_does_not_change() -> None:
    """Un cabezal cuadrado no tiene franja central: la malla de fondo de siempre (D-140)."""
    basis, cap, analysis = _parts("aci_318_25", 2000.0, 2000.0)
    found = bottom_mesh(basis, cap, (), lambda mat: _failing(basis, cap, analysis, mat))
    assert found == bottom_mesh(basis, cap, ())
    assert found.x == found.y
    assert found.x.band_spacing is None


def test_without_a_mesh_that_complies_it_keeps_the_densest() -> None:
    """Si ninguna malla alcanza, la mayor barra a la separación mínima en la dirección que no cumple; la verificación da el FAIL."""
    basis, cap, _ = _parts("aci_318_25", 2700.0, 2000.0)
    found = bottom_mesh(basis, cap, (), lambda _: ("Fuera de la franja central malla inferior (barras y)",))
    largest = max(cap.stm.reinforcement.bars, key=lambda name: SPECS[name].diameter_mm)
    assert (found.y.designation, found.y.spacing) == (largest, 100.0)
