"""Pruebas unitarias de domain/shear_strength.py (cortante en dos direcciones y λ) y domain/plain_strength.py (flexión
del concreto simple), en los dos perfiles, frente al ejemplo 15-3 de Wight y MacGregor (tests/oracles/<perfil>/
wight_footing.json) y a las expresiones que documentan los oráculos independientes (tests/oracles/derive_footing_shear.py
y derive_footing_flexure.py)."""

import json
import math
from pathlib import Path
from typing import Any

import pytest

from structurelab_rc.codes.registry import PROFILES
from structurelab_rc.domain.plain_strength import PlainMoment, plain_rectangular_moment
from structurelab_rc.domain.shear_strength import TransferredLoad, TwoWayShear, concrete_lambda, two_way_shear
from structurelab_rc.errors import ErrorCode, StructuredError
from structurelab_rc.mechanics.perimeter import critical_perimeter
from structurelab_rc.model.project import Materials

ORACLES = Path(__file__).parent / "oracles"
FOLDERS = {"aci-318-25": "aci_318_25", "nsr-10": "nsr_10"}
MM_PER_IN, KN_PER_KIP, MPA_PER_PSI = 25.4, 4.448222, 6.894757e-3
FAR = ((-1.0e5, -1.0e5), (1.0e5, 1.0e5))  # un contorno lejano: perímetro interior


def _materials(fc: float, concrete: str = "normalweight") -> Materials:
    return Materials.model_validate({"fc": fc, "fy": 420.0, "fyt": 420.0, "concrete": concrete, "coating": "uncoated"})


def _wight(folder: str) -> dict[str, Any]:
    data: dict[str, Any] = json.loads((ORACLES / folder / "wight_footing.json").read_text(encoding="utf-8"))
    return data


def _interior_jc(depth: float, b1: float, b2: float) -> float:
    """Jc de un perímetro interior para el esfuerzo que varía a lo largo de b1 (ACI R8.4.4.2.3, la expresión que cita
    mechanics/perimeter.py y que integra el oráculo derive_footing_shear.py): d·b1³/6 + b1·d³/6 + d·b2·b1²/2."""
    return depth * b1**3 / 6 + b1 * depth**3 / 6 + depth * b2 * b1**2 / 2


def _gamma_v(b1: float, b2: float) -> float:
    """γv = 1 − 1/(1 + (2/3)·√(b1/b2)), como lo escribe tests/oracles/derive_footing_shear.py (punto 2 de su docstring)."""
    return 1 - 1 / (1 + 2 / 3 * math.sqrt(b1 / b2))


# --- Validadas contra referencias independientes ------------------------------------------------------------------


@pytest.mark.parametrize("profile", FOLDERS)
def test_two_way_shear_matches_wight_example_15_3(profile: str) -> None:
    """shear_strength.two_way_shear: columna interior de 18 in con d = 32 in (b0 = 200 in) y Vu = 712 kips: vu = 111 psi y
    φvc = 177 psi. Fuente: Wight y MacGregor, 9.a ed., ejemplo 15-3, en tests/oracles/<perfil>/wight_footing.json
    (expected.punching_*; tolerancia de ±1 %, D-064), con el λs de zapatas del perfil, como domain/footing/shear.py."""
    oracle = _wight(FOLDERS[profile])
    data, expected, tolerance = oracle["data"], oracle["expected"], oracle["tolerance_rel"]
    column, depth = data["column_in"] * MM_PER_IN, 32.0 * MM_PER_IN
    perimeter = critical_perimeter((0.0, 0.0), column, column, depth, FAR)
    load = TransferredLoad(expected["punching_Vu_kips"] * KN_PER_KIP * 1e3, 0.0, 0.0)
    result = two_way_shear(PROFILES[profile], _materials(data["fc_psi"] * MPA_PER_PSI), perimeter,
                           (column, column, PROFILES[profile].footing.punching_size_factor()), load)
    assert isinstance(result, TwoWayShear)
    assert result.perimeter.length / MM_PER_IN == pytest.approx(expected["punching_b0_in"], rel=tolerance)
    assert result.vu / MPA_PER_PSI == pytest.approx(expected["punching_vu_psi"], rel=tolerance)
    assert result.phi_vc / MPA_PER_PSI == pytest.approx(expected["punching_phi_vc_psi"], rel=tolerance)
    assert result.alpha_s == 40.0  # columna interior (derive_footing_shear.py: αs = 40 sin lados afuera)


@pytest.mark.parametrize("profile", FOLDERS)
def test_two_way_shear_moment_transfer_matches_the_oracle_expressions(profile: str) -> None:
    """shear_strength.two_way_shear con momentos en los dos ejes (columna interior de 600 × 400 mm, d = 500 mm):
    vuv = V/(b0·d), γv = 1 − 1/(1 + (2/3)√(b1/b2)) en cada eje, Jc de ACI R8.4.4.2.3 y el esfuerzo de cada esquina
    vuv ± γv·M·c/Jc; el máximo en la esquina (+, +). Fuente: las expresiones del punto 2 de tests/oracles/
    derive_footing_shear.py (el oráculo del punzonamiento de zapatas), escritas aquí sin el paquete."""
    c1, c2, depth = 600.0, 400.0, 500.0
    b1, b2 = c1 + depth, c2 + depth
    force, along_x, along_y = 1.0e6, 2.0e8, 1.0e8
    perimeter = critical_perimeter((0.0, 0.0), c1, c2, depth, FAR)
    result = two_way_shear(PROFILES[profile], _materials(28.0), perimeter, (c1, c2, 1.0), TransferredLoad(force, along_x, along_y))
    assert isinstance(result, TwoWayShear)
    vuv = force / (2 * (b1 + b2) * depth)
    gx, gy = _gamma_v(b1, b2), _gamma_v(b2, b1)
    jx, jy = _interior_jc(depth, b1, b2), _interior_jc(depth, b2, b1)
    assert result.vuv == pytest.approx(vuv, rel=1e-12)
    assert result.gamma_v == pytest.approx((gx, gy), rel=1e-12)
    assert result.jc == pytest.approx((jx, jy), rel=1e-12)
    expected = sorted(((sx * b1 / 2, sy * b2 / 2, vuv + gx * along_x * sx * b1 / 2 / jx + gy * along_y * sy * b2 / 2 / jy)
                       for sx in (-1.0, 1.0) for sy in (-1.0, 1.0)), key=lambda corner: (corner[1], corner[0]))
    assert [value for corner in result.corners for value in corner] == pytest.approx([value for corner in expected for value in corner],
                                                                                     rel=1e-12, abs=1e-9)
    assert result.vu == pytest.approx(max(corner[2] for corner in expected), rel=1e-12)


@pytest.mark.parametrize("profile", FOLDERS)
def test_two_way_shear_corner_column_uses_alpha_20(profile: str) -> None:
    """shear_strength.two_way_shear de una columna de esquina (dos lados del perímetro fuera del contorno): αs = 20.
    Fuente: tests/oracles/derive_footing_shear.py, alpha = {0: 40, 1: 30, 2: 20}[lados afuera]."""
    perimeter = critical_perimeter((900.0, 900.0), 400.0, 400.0, 400.0, ((-1000.0, -1000.0), (1000.0, 1000.0)))
    assert perimeter.outside == 2
    result = two_way_shear(PROFILES[profile], _materials(28.0), perimeter, (400.0, 400.0, 1.0), TransferredLoad(5.0e5, 0.0, 0.0))
    assert isinstance(result, TwoWayShear)
    assert result.alpha_s == 20.0
    assert result.perimeter.length == pytest.approx(1000.0)  # quedan dos lados de 500 mm (de 500 al borde en 1000)
    assert result.vuv == pytest.approx(5.0e5 / (1000.0 * 400.0))


@pytest.mark.parametrize("profile", FOLDERS)
@pytest.mark.parametrize(("cast_against_soil", "thickness"), [(True, 450.0), (False, 500.0)])
def test_plain_rectangular_moment_matches_the_oracle_expression(profile: str, cast_against_soil: bool, thickness: float) -> None:
    """plain_strength.plain_rectangular_moment: φ = 0.60 y Mn = 0.42λ√f'c·b·t²/6, con t = h − 50 mm si se vacía contra el
    suelo (D-072). Fuente: tests/oracles/derive_footing_flexure.py, _plain (los dos perfiles), con f'c = 28 MPa, b = 1000 mm
    y h = 500 mm."""
    result = plain_rectangular_moment(PROFILES[profile], _materials(28.0), 1000.0, 500.0, cast_against_soil)
    assert isinstance(result, PlainMoment)
    modulus = 1000.0 * thickness**2 / 6
    assert (result.thickness, result.modulus) == (pytest.approx(thickness), pytest.approx(modulus))
    assert result.phi == pytest.approx(0.60)
    assert result.nominal == pytest.approx(0.42 * math.sqrt(28.0) * modulus, rel=1e-12)
    assert result.design == pytest.approx(0.60 * 0.42 * math.sqrt(28.0) * modulus, rel=1e-12)


# --- Invariantes ---------------------------------------------------------------------------------------------------


@pytest.mark.parametrize("profile", FOLDERS)
def test_concentric_load_gives_a_uniform_stress(profile: str) -> None:
    """Invariante de equilibrio (two_way_shear): sin momentos, el esfuerzo es el mismo en las cuatro esquinas, vu = vuv
    = V/(b0·d); con un momento solo a lo largo de x, las esquinas se apartan de vuv por igual hacia los dos lados."""
    perimeter = critical_perimeter((0.0, 0.0), 500.0, 500.0, 600.0, FAR)
    plain = two_way_shear(PROFILES[profile], _materials(28.0), perimeter, (500.0, 500.0, 1.0), TransferredLoad(2.0e6, 0.0, 0.0))
    assert isinstance(plain, TwoWayShear)
    assert [corner[2] for corner in plain.corners] == pytest.approx([2.0e6 / (4 * 1100.0 * 600.0)] * 4, rel=1e-12)
    assert plain.vu == pytest.approx(plain.vuv)
    turned = two_way_shear(PROFILES[profile], _materials(28.0), perimeter, (500.0, 500.0, 1.0), TransferredLoad(2.0e6, 3.0e8, 0.0))
    assert isinstance(turned, TwoWayShear)
    deviations = sorted(corner[2] - turned.vuv for corner in turned.corners)
    assert deviations[0] == pytest.approx(-deviations[-1], rel=1e-12)
    assert turned.phi_vc == pytest.approx(plain.phi_vc)  # el momento no cambia la resistencia


@pytest.mark.parametrize("profile", FOLDERS)
def test_lightweight_concrete_is_blocked_everywhere(profile: str) -> None:
    """Invariante de alcance (D-028): el concreto liviano no está implementado; λ, el cortante en dos direcciones y la
    flexión del concreto simple devuelven BLOCKED en lugar de suponer un λ. El concreto de peso normal tiene λ = 1."""
    light = _materials(28.0, "lightweight")
    lam = concrete_lambda(PROFILES[profile], light)
    assert isinstance(lam, StructuredError) and lam.code is ErrorCode.BLOCKED
    perimeter = critical_perimeter((0.0, 0.0), 500.0, 500.0, 600.0, FAR)
    shear = two_way_shear(PROFILES[profile], light, perimeter, (500.0, 500.0, 1.0), TransferredLoad(1.0, 0.0, 0.0))
    assert isinstance(shear, StructuredError) and shear.code is ErrorCode.BLOCKED
    plain = plain_rectangular_moment(PROFILES[profile], light, 1000.0, 500.0, True)
    assert isinstance(plain, StructuredError) and plain.code is ErrorCode.BLOCKED
    assert concrete_lambda(PROFILES[profile], _materials(28.0)) == 1.0


@pytest.mark.parametrize("profile", FOLDERS)
def test_perimeter_losing_three_sides_is_blocked(profile: str) -> None:
    """Invariante de alcance (two_way_shear): un perímetro que pierde más de dos lados contra el borde no forma el
    mecanismo y queda BLOCKED (sin αs)."""
    perimeter = critical_perimeter((0.0, 0.0), 400.0, 400.0, 400.0, ((-300.0, -300.0), (300.0, 1000.0)))
    assert perimeter.outside == 3
    result = two_way_shear(PROFILES[profile], _materials(28.0), perimeter, (400.0, 400.0, 1.0), TransferredLoad(1.0e5, 0.0, 0.0))
    assert isinstance(result, StructuredError) and result.code is ErrorCode.BLOCKED
