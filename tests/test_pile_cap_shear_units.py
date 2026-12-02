"""Pruebas unitarias de domain/pile_cap/shear.py: shear_checks llamado directamente frente a los oráculos independientes
(tests/oracles/<perfil>/derived_pile_cap.json y derived_pile_cap_columns.json) y sus piezas geométricas frente a
identidades de geometría. Las pruebas de caracterización van al final, aparte."""

import json
import math
from pathlib import Path
from typing import Any

import pytest

from structurelab_rc.codes.registry import PROFILES
from structurelab_rc.domain.basis import Basis
from structurelab_rc.domain.check import Check
from structurelab_rc.domain.pile_cap.loads import CapAnalysis, analyze
from structurelab_rc.domain.pile_cap.shear import (
    CapStrength,
    _clear_distance,
    _corner_key,
    _corner_piles,
    _hull,
    _inside,
    _loaded_areas,
    _outside,
    _perimeter_length,
    _round_size,
    _segment_box_distance,
    cap_strength,
    check_ratio,
    closely_spaced,
    shear_checks,
)
from structurelab_rc.domain.status import Status
from structurelab_rc.model.pile_cap import PileCap, PileCapSoil
from structurelab_rc.model.project import Materials
from structurelab_rc.setup import load_engine

ORACLES = Path(__file__).parent / "oracles"
FOLDERS = {"aci-318-25": "aci_318_25", "nsr-10": "nsr_10"}
BARS = load_engine().bars
SHEAR_NAMES = ("Cortante en una direccion", "Cortante en la cara de la columna", "Punzonamiento", "Cortante de esquina del pilote")


def _json(folder: str, name: str) -> dict[str, Any]:
    data: dict[str, Any] = json.loads((ORACLES / folder / name).read_text(encoding="utf-8"))
    return data


def _single(profile: str, case_id: str) -> tuple[dict[str, Any], dict[str, Any], Basis, PileCap, PileCapSoil]:
    oracle = _json(FOLDERS[profile], "derived_pile_cap.json")
    case = next(item for item in oracle["cases"] if item["id"] == case_id)
    basis = Basis(PROFILES[profile], Materials.model_validate(oracle["materials"]), BARS, "")
    return oracle, case, basis, PileCap.model_validate(case["cap"]), PileCapSoil.model_validate(case["soil"])


def _analysis(basis: Basis, cap: PileCap, soil: PileCapSoil) -> CapAnalysis:
    return analyze(cap, soil, basis.profile.pile_cap.reaction_share)


SINGLE = [pytest.param(profile, case["id"], id=f"{profile}-{case['id']}")
          for profile, folder in FOLDERS.items() for case in _json(folder, "derived_pile_cap.json")["cases"]]


# --- Validadas contra el oráculo independiente --------------------------------------------------------------------


@pytest.mark.parametrize(("profile", "case_id"), SINGLE)
def test_shear_checks_match_the_oracle(profile: str, case_id: str) -> None:
    """shear.shear_checks: cortante en una dirección, límites CRSI en la cara de la columna (una y dos direcciones),
    punzonamiento de la columna, de cada pilote, de dos pilotes y de grupos, y cortante de esquina, por caso mayorado.
    Fuente: tests/oracles/<perfil>/derived_pile_cap.json (derive_pile_cap.py), checks[] con esos nombres: el mismo número
    de revisiones por (nombre, caso) y sus demandas y capacidades."""
    oracle, case, basis, cap, soil = _single(profile, case_id)
    checks = shear_checks(basis, cap, _analysis(basis, cap, soil))
    expected = [item for item in case["checks"] if item["name"].startswith(SHEAR_NAMES)]
    assert expected
    for name, load_case in {(item["name"], item["case"]) for item in expected}:
        wanted = sorted((item["demand"], item["capacity"]) for item in expected if (item["name"], item["case"]) == (name, load_case))
        own = [item for item in checks if (item.name, item.case) == (name, load_case)]
        assert all(item.demand is not None and item.capacity is not None for item in own), (name, load_case)
        found = sorted((item.demand or 0.0, item.capacity or 0.0) for item in own)
        assert len(found) == len(wanted), (name, load_case)
        flat = [value for pair in found for value in pair]
        assert flat == pytest.approx([value for pair in wanted for value in pair], rel=oracle["tolerance_rel"]), (name, load_case)
    # Todo lo que shear_checks produce con un nombre del oráculo está en el oráculo para ese caso (salvo el punzonamiento
    # de cada pilote, como en tests/test_pile_cap.py).
    names = {item["name"] for item in expected} - {"Punzonamiento del pilote"}
    pairs = {(item["name"], item["case"]) for item in expected}
    assert all((check.name, check.case) in pairs for check in checks if check.name in names)


@pytest.mark.parametrize("profile", FOLDERS)
def test_two_column_shear_and_punching_match_the_oracle(profile: str) -> None:
    """shear.shear_checks con dos columnas (D-143): el cortante en una dirección que gobierna y la fuerza que atraviesa el
    perímetro de punzonamiento de cada columna (sin perímetro común: no se traslapan). Fuente:
    tests/oracles/<perfil>/derived_pile_cap_columns.json (derive_pile_cap_columns.py), cases[].one_way y cases[].punching."""
    oracle = _json(FOLDERS[profile], "derived_pile_cap_columns.json")
    basis = Basis(PROFILES[profile], Materials.model_validate(oracle["materials"]), BARS, oracle["seismic_level"])
    cap, soil = PileCap.model_validate(oracle["cap"]), PileCapSoil.model_validate(oracle["soil"])
    tolerance = oracle["tolerance_rel"]
    checks = shear_checks(basis, cap, _analysis(basis, cap, soil))
    for expected in (case for case in oracle["cases"] if case["kind"] == "factored"):
        name = expected["case"]
        one_way = [check for check in checks if check.name == expected["one_way"]["name"] and check.case == name]
        assert len(one_way) == 1
        assert (one_way[0].demand, one_way[0].capacity) == pytest.approx(
            (expected["one_way"]["demand"], expected["one_way"]["capacity"]), rel=tolerance)
        punching = [check for check in checks if check.name == "Punzonamiento" and check.case == name]
        assert len(punching) == len(expected["punching"])
        for area in expected["punching"]:
            found = [check for check in punching if f"Columna {area['area']}," in check.note]
            assert len(found) == 1, area
            force = dict(found[0].values)["Vu"]
            assert any(force == pytest.approx(value, rel=tolerance) for value in area["forces"]), (area, force)


# --- Invariantes de geometría ------------------------------------------------------------------------------------


def _signed_area(points: list[tuple[float, float]]) -> float:
    return sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(points, points[1:] + points[:1], strict=True)) / 2


def test_hull_of_a_square_with_an_interior_point() -> None:
    """Identidad geométrica (shear._hull, _perimeter_length, _inside): la envolvente convexa de las cuatro esquinas de un
    cuadrado de 2 × 2 y su centro son las cuatro esquinas en sentido antihorario (área con signo +4), de perímetro 8;
    el centro queda dentro y un punto exterior no."""
    hull = _hull([(0.0, 0.0), (2.0, 0.0), (2.0, 2.0), (0.0, 2.0), (1.0, 1.0)])
    assert set(hull) == {(0.0, 0.0), (2.0, 0.0), (2.0, 2.0), (0.0, 2.0)}
    assert _signed_area(hull) == pytest.approx(4.0)
    assert _perimeter_length(hull) == pytest.approx(8.0)
    assert _inside(hull, (1.0, 1.0))
    assert not _inside(hull, (3.0, 1.0))


def test_hull_of_collinear_points_is_a_segment() -> None:
    """Identidad geométrica (shear._hull, _perimeter_length, _inside): tres puntos alineados dan el segmento de sus
    extremos; su «perímetro» es ida y vuelta (2 × 2) y nada queda dentro de un segmento."""
    hull = _hull([(0.0, 0.0), (1.0, 0.0), (2.0, 0.0)])
    assert hull == [(0.0, 0.0), (2.0, 0.0)]
    assert _perimeter_length(hull) == pytest.approx(4.0)
    assert not _inside(hull, (1.0, 0.0))


@pytest.mark.parametrize(("a", "b", "expected"), [
    ((0.0, 5.0), (10.0, 5.0), 3.0),  # paralelo al lado superior, a 3 de él
    ((-5.0, 1.0), (15.0, 1.0), 0.0),  # cruza el rectángulo
    ((5.0, 5.0), (8.0, 8.0), math.hypot(3.0, 3.0)),  # el punto más cercano es la esquina (2, 2)
    ((12.0, -4.0), (12.0, 6.0), 2.0),  # paralelo al lado derecho
])
def test_segment_box_distance(a: tuple[float, float], b: tuple[float, float], expected: float) -> None:
    """Identidad geométrica (shear._segment_box_distance): distancia de un segmento al rectángulo (0, 0)–(10, 2) (o al
    (0, 0)–(2, 2) en el caso de la esquina), calculada a mano."""
    box = (0.0, 0.0, 2.0, 2.0) if a == (5.0, 5.0) else (0.0, 0.0, 10.0, 2.0)
    assert _segment_box_distance(a, b, box) == pytest.approx(expected, abs=1e-9)


def test_check_ratio_and_clear_distance() -> None:
    """Identidades (shear.check_ratio y _clear_distance): la razón es demanda/capacidad; sin capacidad, infinita si no
    cumple y 0 si cumple. w sin la tolerancia es la menor distancia de los pilotes que ya están afuera (positivas), 0 si
    ninguno lo está."""
    assert check_ratio(Check("x", Status.PASS, demand=2.0, capacity=4.0)) == pytest.approx(0.5)
    assert check_ratio(Check("x", Status.FAIL)) == math.inf
    assert check_ratio(Check("x", Status.PASS)) == 0.0
    assert _clear_distance([-10.0, 30.0, 20.0]) == 20.0
    assert _clear_distance([-5.0, -1.0]) == 0.0


def test_pile_geometry_helpers() -> None:
    """Identidades geométricas en el caso A (cuatro pilotes en (±600, ±600), columna de 500 mm en el origen):
    shear._outside, la distancia del pilote al contorno de la columna, 600 − 250 = 350 mm; _corner_piles, los cuatro
    pilotes de esquina; _corner_key, el cuadrante; _round_size, el diámetro del pilote circular y, si es cuadrado de
    lado s, el del círculo de igual área, 2s/√π (π·(D/2)² = s²)."""
    _, case, _, cap, _ = _single("aci-318-25", "A")
    assert [_outside(cap, cap.columns[0], index) for index in range(4)] == pytest.approx([350.0] * 4)
    assert sorted(_corner_piles(cap)) == [0, 1, 2, 3]
    assert (_corner_key(1.0, -1.0), _corner_key(-2.0, 3.0)) == ("+x-y", "-x+y")
    assert _round_size(cap) == 400.0
    square = PileCap.model_validate({**case["cap"], "pile": {**case["cap"]["pile"], "shape": "square"}})
    size = _round_size(square)
    assert math.pi * (size / 2) ** 2 == pytest.approx(400.0**2)
    _, _, _, aligned, _ = _single("aci-318-25", "B")
    assert _corner_piles(aligned) == []  # los dos pilotes en x = 0 no quedan en ningún cuadrante


def test_loaded_areas_add_a_common_box_when_perimeters_overlap() -> None:
    """Identidad geométrica (shear._loaded_areas, D-143): con dos columnas de 500 mm, sus perímetros a d/2 se traslapan si
    la distancia entre ejes es menor que 500 + d; entonces se agrega la caja que contiene las dos: centrada entre ellas, de
    800 + 500 = 1300 × 500 mm con los ejes a ±400 mm. A ±700 mm (1400 > 1300) no hay perímetro común."""
    oracle = _json("aci_318_25", "derived_pile_cap_columns.json")
    cap = PileCap.model_validate(oracle["cap"])
    assert [area.columns for area in _loaded_areas(cap, 800.0)] == [(0,), (1,)]
    data = dict(oracle["cap"])
    data["columns"] = [{**column, "offset_x": math.copysign(400.0, column["offset_x"])} for column in data["columns"]]
    close = _loaded_areas(PileCap.model_validate(data), 800.0)
    assert [area.columns for area in close] == [(0,), (1,), (0, 1)]
    assert (close[2].centre, close[2].size) == ((0.0, 0.0), (1300.0, 500.0))


@pytest.mark.parametrize("profile", FOLDERS)
def test_cap_strength_depth_is_the_mean_of_the_bottom_rows(profile: str) -> None:
    """Identidad geométrica (shear.cap_strength): d promedio de la malla inferior del caso A (h = 900, recubrimiento
    inferior 150 mm, #7 de 22.2 mm en las dos direcciones, x más cerca de la cara): (900 − 150 − 11.1 + 900 − 150 − 22.2 −
    11.1)/2 = 727.8 mm; λ = 1 del concreto de peso normal (el que usan los oráculos)."""
    _, _, basis, cap, _ = _single(profile, "A")
    strength = cap_strength(basis, cap)
    assert isinstance(strength, CapStrength)
    assert strength.depth == pytest.approx(727.8)
    assert strength.lam == 1.0


# --- Caracterización (sin referencia independiente) ---------------------------------------------------------------


def test_caracterizacion_nsr_has_no_closely_spaced_piles() -> None:
    """Fija el comportamiento actual, no valida contra norma. shear.closely_spaced: con NSR-10 (sin el límite de ACI
    13.4.6.8) nunca hay pilotes cercanos, y con un solo pilote tampoco en ningún perfil."""
    for case_id in ("A", "B", "C", "D", "E"):
        _, _, basis, cap, _ = _single("nsr-10", case_id)
        assert closely_spaced(basis, cap) is False
    _, case, basis, _, _ = _single("aci-318-25", "A")
    one = {"id": "P1", "x": 0.0, "y": 0.0}
    single = PileCap.model_validate({**case["cap"], "piles": [one]})
    assert closely_spaced(basis, single) is False
