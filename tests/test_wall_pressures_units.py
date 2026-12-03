"""Pruebas unitarias de domain/retaining_wall/pressures.py (D-175, D-176): las presiones de cada caso del muro en
voladizo frente al oráculo independiente tests/oracles/<perfil>/derived_wall_stability.json (el ejemplo 2 del manual
ACI MNL-17(21) y sus variantes) y frente a identidades de equilibrio. Las pruebas de caracterización van al final."""

import json
import math
from pathlib import Path
from typing import Any

import pytest
from wall_inputs import CONCRETE_WEIGHT, internal_soil, wall

from structurelab_rc.domain.retaining_wall.pressures import CasePressures, Profile, _profile, case_pressures
from structurelab_rc.model.retaining_wall import RetainingSoil, RetainingWall

ORACLES = Path(__file__).parent / "oracles"
FOLDERS = ("aci_318_25", "nsr_10")
KPA = 1e-3  # kPa → N/mm²
KN_M3 = 1e-6  # kN/m³ → N/mm³


def _oracle(folder: str) -> dict[str, Any]:
    data: dict[str, Any] = json.loads((ORACLES / folder / "derived_wall_stability.json").read_text(encoding="utf-8"))
    return data


def _setup(folder: str, case_id: str) -> tuple[dict[str, Any], dict[str, Any], RetainingWall, CasePressures]:
    oracle = _oracle(folder)
    item = next(case for case in oracle["cases"] if case["id"] == case_id)
    own = RetainingWall.model_validate(wall(**item["wall"], cases=[item["case"]]))
    soil = RetainingSoil.model_validate(internal_soil(**item["soil"]))
    (found,) = case_pressures(own, soil)
    return oracle, item, own, found


def _integral(profile: Profile) -> float:
    """∫ q dx de una carga lineal por tramos dada en sus quiebres (los saltos no tienen ancho)."""
    return sum((b[0] - a[0]) * (a[1] + b[1]) / 2 for a, b in zip(profile, profile[1:], strict=False))


CASES = [pytest.param(folder, item["id"], id=f"{folder}-{item['id']}") for folder in FOLDERS for item in _oracle(folder)["cases"]]
BALANCED = [pytest.param(folder, item["id"], id=f"{folder}-{item['id']}") for folder in FOLDERS for item in _oracle(folder)["cases"]
            if item["expected"]["equilibrium"]]


# --- Validadas contra el oráculo independiente --------------------------------------------------------------------


@pytest.mark.parametrize(("folder", "case_id"), CASES)
def test_reaction_and_resultant_match_the_oracle(folder: str, case_id: str) -> None:
    """pressures.case_pressures: presión del suelo en el borde de la puntera y en el extremo del talón, fracción de la base
    en contacto, N (N/mm = kN/m) y excentricidad de la resultante (x − B/2), o sin reacción si no hay equilibrio. Fuente:
    tests/oracles/<perfil>/derived_wall_stability.json (derive_wall_stability.py), expected.q_toe_kPa, q_heel_kPa,
    contact, N_kN, e_m y equilibrium del caso; el caso manual-ejemplo-2 es el ejemplo 2 del manual ACI MNL-17(21), cap. 12."""
    oracle, item, own, found = _setup(folder, case_id)
    expected, tolerance = item["expected"], oracle["tolerance_rel"]
    assert (found.case, found.kind) == (item["case"]["case"], item["case"]["kind"])
    if not expected["equilibrium"]:
        assert found.reaction is None and found.resultant is None
        assert all(force[0] != "reaccion del suelo" for force in found.forces)
        return
    assert found.reaction is not None and found.resultant is not None
    q_toe, q_heel, (low, high) = found.reaction
    assert q_toe == pytest.approx(expected["q_toe_kPa"] * KPA, rel=tolerance, abs=1e-12)
    assert q_heel == pytest.approx(expected["q_heel_kPa"] * KPA, rel=tolerance, abs=1e-12)
    assert (high - low) / own.base_width == pytest.approx(expected["contact"], rel=tolerance)
    x, n = found.resultant
    assert n == pytest.approx(expected["N_kN"], rel=tolerance)
    assert x - own.base_width / 2 == pytest.approx(expected["e_m"] * 1e3, rel=tolerance, abs=1e-6)


# --- Invariantes de equilibrio ------------------------------------------------------------------------------------


@pytest.mark.parametrize(("folder", "case_id"), BALANCED)
def test_vertical_forces_balance(folder: str, case_id: str) -> None:
    """Invariante de equilibrio vertical (case_pressures, «las verticales suman N»): los pesos, las componentes verticales
    de los empujes y la reacción del suelo N, aplicada en la abscisa de la resultante, suman cero."""
    _, _, _, found = _setup(folder, case_id)
    assert found.resultant is not None
    x, n = found.resultant
    reactions = [force for force in found.forces if force[0] == "reaccion del suelo"]
    assert reactions == [("reaccion del suelo", 0.0, pytest.approx(n), pytest.approx(x), 0.0)]
    assert sum(force[2] for force in found.forces) == pytest.approx(0.0, abs=1e-9 * n)


@pytest.mark.parametrize(("folder", "case_id"), BALANCED)
def test_soil_pressure_diagram_carries_the_resultant(folder: str, case_id: str) -> None:
    """Invariante de equilibrio de la presión lineal: el trapecio (contacto total) o el triángulo desde la puntera
    (contacto parcial) de la reacción tiene área N y centroide en la abscisa de la resultante, medida desde la puntera."""
    _, _, own, found = _setup(folder, case_id)
    assert found.reaction is not None and found.resultant is not None
    q_toe, q_heel, (low, high) = found.reaction
    x, n = found.resultant
    width = own.base_width
    if high - low >= width * (1 - 1e-12):
        force, centre = (q_toe + q_heel) / 2 * width, width * (q_toe + 2 * q_heel) / (3 * (q_toe + q_heel))
    else:
        assert low == pytest.approx(0.0, abs=1e-9)
        assert q_heel == 0.0
        force, centre = q_toe * high / 2, high / 3
    assert force == pytest.approx(n, rel=1e-9)
    assert centre == pytest.approx(x, rel=1e-9)


@pytest.mark.parametrize(("folder", "case_id"), CASES)
def test_weight_loads_add_up_to_their_resultants(folder: str, case_id: str) -> None:
    """Invariante de equilibrio (pressures._weights y _profile): la carga del suelo y de la sobrecarga repartida sobre la
    base integra a la suma de las resultantes «peso del suelo» y «peso de la sobrecarga» del mismo caso; la presión del
    peso propio es el peso unitario del concreto por la altura de la pantalla y por el espesor de la base, con el factor
    de carga muerta."""
    _, item, own, found = _setup(folder, case_id)
    resultants = -sum(force[2] for force in found.forces if force[0] in ("peso del suelo", "peso de la sobrecarga"))
    assert _integral(found.weights) == pytest.approx(resultants, rel=1e-6, abs=1e-9)
    dead = CONCRETE_WEIGHT * KN_M3 * item["case"]["dead_factor"]
    assert found.concrete == pytest.approx((dead * own.stem_height, dead * own.base_thickness), rel=1e-12)


@pytest.mark.parametrize(("folder", "case_id"), CASES)
def test_thrust_is_the_resultant_of_its_pressure(folder: str, case_id: str) -> None:
    """Invariante de equilibrio del diagrama de empuje: el empuje del relleno, triangular sobre el plano (intensidad
    push[0] al pie), tiene resultante push[0]·H/2 aplicada a H/3 del pie; el de la sobrecarga, uniforme, push[1]·H.
    H es la altura vertical del plano; en todos los casos del oráculo su pie está en la cara inferior de la base."""
    _, _, own, found = _setup(folder, case_id)
    _, _, foot, head = found.plane
    assert foot[1] == 0.0  # el plano de la estabilidad arranca en la cara inferior de la base (AB, AC o la cara)
    height = head[1] - foot[1]
    thrust = next(force for force in found.forces if force[0] == "empuje del relleno")
    assert thrust[4] == pytest.approx(foot[1] + height / 3, rel=1e-9, abs=1e-6)
    assert found.push[0] * height / 2 == pytest.approx(math.hypot(thrust[1], thrust[2]), rel=1e-9)
    if own.surcharge:
        surcharge = next(force for force in found.forces if force[0] == "empuje de la sobrecarga")
        assert found.push[1] * height == pytest.approx(math.hypot(surcharge[1], surcharge[2]), rel=1e-9)


def test_profile_integrates_to_the_sum_of_its_loads() -> None:
    """Invariante (pressures._profile): la suma de cargas lineales por tramos, dibujada en sus quiebres con sus saltos,
    integra a la suma de las resultantes de cada carga (10·1 + 10·2 + 4·8/2 = 46)."""
    loads = [(0.0, 10.0, 1.0, 1.0), (5.0, 15.0, 2.0, 2.0), (20.0, 24.0, 0.0, 8.0)]
    assert _integral(_profile(loads)) == pytest.approx(46.0)


# --- Caracterización (sin referencia independiente) ---------------------------------------------------------------


def test_caracterizacion_profile_breakpoints() -> None:
    """Fija el comportamiento actual, no valida contra norma. pressures._profile: los quiebres de una carga uniforme, de
    dos que se traslapan y de una triangular, con el salto en cada borde (valor a la izquierda y a la derecha)."""
    assert _profile([(0.0, 10.0, 1.0, 1.0)]) == ((0.0, 0.0), (0.0, 1.0), (10.0, 1.0), (10.0, 0.0))
    assert _profile([(0.0, 10.0, 1.0, 1.0), (5.0, 15.0, 2.0, 2.0)]) == (
        (0.0, 0.0), (0.0, 1.0), (5.0, 1.0), (5.0, 3.0), (10.0, 3.0), (10.0, 2.0), (15.0, 2.0), (15.0, 0.0))
    assert _profile([(0.0, 4.0, 0.0, 8.0)]) == ((0.0, 0.0), (4.0, 8.0), (4.0, 0.0))
    assert _profile([]) == ()
