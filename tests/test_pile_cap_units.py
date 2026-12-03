"""Pruebas unitarias de domain/pile_cap/loads.py, outline.py, service.py, flexure.py y strips.py.

Cada módulo se llama directamente (sin pasar por pile_cap_checks). Los valores esperados salen de los oráculos
independientes de tests/oracles/<perfil>/derived_pile_cap*.json o de identidades de equilibrio y de geometría escritas
aquí con los datos de entrada. Las pruebas de caracterización van al final, aparte.
"""

import json
import math
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest

from structurelab_rc.codes.registry import PROFILES
from structurelab_rc.domain.basis import Basis
from structurelab_rc.domain.check import Check
from structurelab_rc.domain.footing.mesh import mat_rows
from structurelab_rc.domain.pile_cap.flexure import flexure_checks, shrinkage_checks
from structurelab_rc.domain.pile_cap.loads import (
    CapAnalysis,
    _pinv,
    analyze,
    cap_cases,
    column_faces_along,
    free_sides,
    group_centre,
    section_planes,
)
from structurelab_rc.domain.pile_cap.outline import bar_span, beyond, centroid, chord, edge_distance, inside, parallel_chord, section_row
from structurelab_rc.domain.pile_cap.service import (
    ECCENTRICITY,
    GROUP,
    PILE_COMPRESSION,
    PILE_LATERAL,
    PILE_TENSION,
    UNRESISTED,
    service_checks,
)
from structurelab_rc.domain.pile_cap.strips import STRIP_SHEAR, strip_checks, strip_directions, strips
from structurelab_rc.domain.status import Status
from structurelab_rc.model.pile_cap import PileCap, PileCapSoil
from structurelab_rc.model.project import Materials
from structurelab_rc.setup import load_engine

ORACLES = Path(__file__).parent / "oracles"
FOLDERS = {"aci-318-25": "aci_318_25", "nsr-10": "nsr_10"}
BARS = load_engine().bars
KN, KNM, KN_M3, KN_M2 = 1e3, 1e6, 1e-6, 1e-3  # kN → N, kN·m → N·mm, kN/m³ → N/mm³, kN/m² → N/mm²
STRIP_STRENGTH = "Franja de la columna: resistencia"


def _json(folder: str, name: str) -> dict[str, Any]:
    data: dict[str, Any] = json.loads((ORACLES / folder / name).read_text(encoding="utf-8"))
    return data


def _single(profile: str, case_id: str) -> tuple[dict[str, Any], dict[str, Any], Basis, PileCap, PileCapSoil]:
    """Un caso de derived_pile_cap.json: el oráculo, el caso, la base de cálculo, el cabezal y su suelo."""
    oracle = _json(FOLDERS[profile], "derived_pile_cap.json")
    case = next(item for item in oracle["cases"] if item["id"] == case_id)
    basis = Basis(PROFILES[profile], Materials.model_validate(oracle["materials"]), BARS, "")
    return oracle, case, basis, PileCap.model_validate(case["cap"]), PileCapSoil.model_validate(case["soil"])


def _multi(profile: str, name: str) -> tuple[dict[str, Any], Basis, PileCap, PileCapSoil]:
    """El cabezal de varias columnas de derived_pile_cap_columns.json o derived_pile_cap_grid.json."""
    oracle = _json(FOLDERS[profile], name)
    basis = Basis(PROFILES[profile], Materials.model_validate(oracle["materials"]), BARS, oracle["seismic_level"])
    return oracle, basis, PileCap.model_validate(oracle["cap"]), PileCapSoil.model_validate(oracle["soil"])


def _analysis(basis: Basis, cap: PileCap, soil: PileCapSoil) -> CapAnalysis:
    return analyze(cap, soil, basis.profile.pile_cap.reaction_share)


def _load(loads: list[dict[str, Any]], name: str) -> dict[str, Any]:
    found: dict[str, Any] = next(load for load in loads if load["case"] == name)
    return found


def _per_area(data: dict[str, Any], soil: dict[str, Any]) -> tuple[float, float]:
    """Carga muerta (relleno y sobrecarga) y viva por unidad de área sobre el cabezal, sin factores, en N/mm²."""
    dead = soil["unit_weight_fill_kNm3"] * KN_M3 * data["fill_height"] + data["surcharge_dead_kNm2"] * KN_M2
    return dead, data["surcharge_live_kNm2"] * KN_M2


def _vertical(data: dict[str, Any], soil: dict[str, Any], name: str) -> float:
    """Equilibrio vertical escrito con los datos de entrada: las cargas P de las columnas (o de los pilotes) más el peso
    del cabezal (área del contorno × h), del relleno y de las sobrecargas sobre el área sin columnas, con los factores del
    caso; sin el peso si las reacciones de los pilotes ya lo incluyen."""
    assert data["pedestal_height"] == 0.0
    gamma_c = soil["unit_weight_concrete_kNm3"] * KN_M3
    dead, live = _per_area(data, soil)
    area = data["lx"] * data["ly"] - sum(clip["along_x"] * clip["along_y"] / 2 for clip in data.get("clipped_corners", []))
    free = area - sum(column["cx"] * column["cy"] for column in data["columns"])
    owners = data["piles"] if data["loads_from"] == "piles" else data["columns"]
    loads = [_load(owner["loads"], name) for owner in owners]
    weight = loads[0]["dead_factor"] * (gamma_c * area * data["h"] + dead * free) + loads[0]["live_factor"] * live * free
    if data.get("reactions_include_weight"):
        weight = 0.0
    return sum(load["P_kN"] for load in loads) * KN + weight


def _moments(data: dict[str, Any], soil: dict[str, Any], name: str) -> tuple[float, float]:
    """Equilibrio de momentos en el plano de la cabeza de los pilotes, respecto al centroide del grupo (en el origen),
    escrito con los datos de entrada: (Σ R·x, Σ R·y) = (Σ My + V·x + (h − e)·Vx, −Σ (Mx − V·y − (h − e)·Vy)), con V la
    fuerza vertical de cada columna (P menos el relleno y las sobrecargas que desplaza) y h − e el brazo del cortante
    entre la cara superior y la cabeza de los pilotes. El peso uniforme del contorno rectangular actúa en el origen."""
    lever = data["h"] - data["pile"]["embedment"]
    dead, live = _per_area(data, soil)
    about_y = about_x = 0.0
    for column in data["columns"]:
        load = _load(column["loads"], name)
        area = column["cx"] * column["cy"]
        vertical = load["P_kN"] * KN - load["dead_factor"] * dead * area - load["live_factor"] * live * area
        about_y += load["My_kNm"] * KNM + vertical * column["offset_x"] + lever * load["Vx_kN"] * KN
        about_x -= load["Mx_kNm"] * KNM - vertical * column["offset_y"] - lever * load["Vy_kN"] * KN
    return about_y, about_x


def _compare(checks: list[Check], expected: list[dict[str, Any]], names: tuple[str, ...], tolerance: float) -> int:
    """Demanda y capacidad de cada (nombre, caso) del oráculo cuyo nombre está en names; devuelve cuántos comparó."""
    compared = 0
    for name, case in {(item["name"], item["case"]) for item in expected if item["name"] in names}:
        wanted = sorted((item["demand"], item["capacity"]) for item in expected if (item["name"], item["case"]) == (name, case))
        own = [item for item in checks if (item.name, item.case) == (name, case)]
        assert all(item.demand is not None and item.capacity is not None for item in own), (name, case)
        found = sorted((item.demand or 0.0, item.capacity or 0.0) for item in own)
        assert len(found) == len(wanted), (name, case)
        assert [value for pair in found for value in pair] == pytest.approx([value for pair in wanted for value in pair], rel=tolerance), (
            name, case)
        compared += len(found)
    return compared


SINGLE = [pytest.param(profile, case["id"], id=f"{profile}-{case['id']}")
          for profile, folder in FOLDERS.items() for case in _json(folder, "derived_pile_cap.json")["cases"]]
MULTI = [pytest.param(profile, name, id=f"{profile}-{name.split('_')[-1][:-5]}")
         for profile in FOLDERS for name in ("derived_pile_cap_columns.json", "derived_pile_cap_grid.json")]
COLUMN_LOADED = [pytest.param(profile, case["id"], id=f"{profile}-{case['id']}")
                 for profile, folder in FOLDERS.items() for case in _json(folder, "derived_pile_cap.json")["cases"]
                 if case["cap"]["loads_from"] == "column" and not case["cap"].get("clipped_corners")]


# --- Validadas contra el oráculo independiente --------------------------------------------------------------------


@pytest.mark.parametrize(("profile", "case_id"), SINGLE)
def test_cap_cases_reactions_match_the_oracle(profile: str, case_id: str) -> None:
    """loads.cap_cases: reacción y ΔR de mala ubicación de cada pilote en cada caso. Fuente:
    tests/oracles/<perfil>/derived_pile_cap.json (derive_pile_cap.py), campos reactions[].R y reactions[].dR del caso."""
    oracle, case, _, cap, soil = _single(profile, case_id)
    got = {item.case: item for item in cap_cases(cap, soil)}
    assert set(got) == {expected["case"] for expected in case["reactions"]}
    for expected in case["reactions"]:
        forces = got[expected["case"]].forces
        assert forces.reactions == pytest.approx(expected["R"], rel=oracle["tolerance_rel"]), expected["case"]
        assert forces.spread == pytest.approx(expected["dR"], rel=oracle["tolerance_rel"], abs=1e-9), expected["case"]


@pytest.mark.parametrize(("profile", "name"), MULTI)
def test_cap_cases_of_several_columns_match_the_oracle(profile: str, name: str) -> None:
    """loads.cap_cases con dos y cuatro columnas (D-143, D-145). Fuente: tests/oracles/<perfil>/derived_pile_cap_columns.json
    (derive_pile_cap_columns.py) y derived_pile_cap_grid.json (derive_pile_cap_grid.py), campos cases[].R y cases[].dR."""
    oracle, _, cap, soil = _multi(profile, name)
    got = {item.case: item for item in cap_cases(cap, soil)}
    for expected in oracle["cases"]:
        forces = got[expected["case"]].forces
        assert forces.reactions == pytest.approx(expected["R"], rel=oracle["tolerance_rel"])
        assert forces.spread == pytest.approx(expected["dR"], rel=oracle["tolerance_rel"], abs=1e-9)


@pytest.mark.parametrize("profile", FOLDERS)
def test_analyze_section_moments_match_the_oracle(profile: str) -> None:
    """loads.analyze / FactoredCap.face_moments: momentos de las secciones entre columnas con +ΔR y −ΔR. Fuente:
    tests/oracles/<perfil>/derived_pile_cap_columns.json, campo cases[].sections (el de cuatro columnas,
    derived_pile_cap_grid.json, no trae secciones, así que no entra)."""
    oracle, basis, cap, soil = _multi(profile, "derived_pile_cap_columns.json")
    moments = {item.case: item for item in _analysis(basis, cap, soil).moments}
    compared = 0
    for expected in oracle["cases"]:
        for section in expected.get("sections", []):
            found = moments[section["case"]]
            assert found.sections is not None
            values = sorted(moment for moment, item in zip(found.moments["x"], found.sections["x"], strict=True)
                            if abs(item.plane - section["plane"]) < 1e-6)
            assert values == pytest.approx(section["moments"], rel=oracle["tolerance_rel"], abs=1.0), section
            compared += 1
    assert compared == 20


@pytest.mark.parametrize(("profile", "case_id"), SINGLE)
def test_analyze_face_moments_match_the_oracle(profile: str, case_id: str) -> None:
    """loads.analyze: momento en cada cara de la columna, por dirección, de cada caso mayorado (+ΔR y −ΔR con las cargas de
    las columnas). Fuente: tests/oracles/<perfil>/derived_pile_cap.json, campo moments[] (plus, minus) del caso."""
    oracle, case, basis, cap, soil = _single(profile, case_id)
    moments = {(item.case, direction): pair for item in _analysis(basis, cap, soil).moments for direction, pair in item.moments.items()}
    for expected in case["moments"]:
        pair = moments[(expected["case"], expected["direction"])]
        assert pair == pytest.approx((expected["plus"], expected["minus"]), rel=oracle["tolerance_rel"], abs=1.0), expected


@pytest.mark.parametrize(("profile", "case_id"), SINGLE)
def test_service_checks_match_the_oracle(profile: str, case_id: str) -> None:
    """service.service_checks: presión admisible a compresión, deslizamiento, capacidad del grupo y excentricidad de los
    casos de servicio. Fuente: tests/oracles/<perfil>/derived_pile_cap.json, checks[] con esos nombres (demand, capacity)."""
    oracle, case, basis, cap, soil = _single(profile, case_id)
    checks = service_checks(basis, cap, tuple(cap_cases(cap, soil)), soil)
    names = (PILE_COMPRESSION, PILE_LATERAL, GROUP, ECCENTRICITY)
    compared = _compare(checks, case["checks"], names, oracle["tolerance_rel"])
    expected = {(item["name"], item["case"]) for item in case["checks"] if item["name"] in names}
    assert compared == sum(1 for item in case["checks"] if item["name"] in names)
    # Lo que service_checks produce con esos nombres está en el oráculo para ese caso (sin revisiones de más).
    assert all((check.name, check.case) in expected for check in checks if check.name in names)


@pytest.mark.parametrize(("profile", "case_id"), SINGLE)
def test_flexure_minimum_and_shrinkage_match_the_oracle(profile: str, case_id: str) -> None:
    """flexure.flexure_checks (As mínimo de la malla inferior, D-140) y flexure.shrinkage_checks (retracción con las dos
    mallas). Fuente: tests/oracles/<perfil>/derived_pile_cap.json, campo minimum[] y checks[] «Retraccion y temperatura»."""
    oracle, case, basis, cap, soil = _single(profile, case_id)
    tolerance = oracle["tolerance_rel"]
    checks = flexure_checks(basis, cap, _analysis(basis, cap, soil))
    for expected in case["minimum"]:
        check = next(item for item in checks if item.name == f"Acero minimo malla inferior (barras {expected['direction']})")
        assert (check.demand, check.capacity) == pytest.approx((expected["required"], expected["provided"]), rel=tolerance)
    names = tuple(f"Retraccion y temperatura: cuantia (barras {direction})" for direction in ("x", "y"))
    assert _compare(shrinkage_checks(basis, cap), case["checks"], names, tolerance) == 2


@pytest.mark.parametrize("profile", FOLDERS)
def test_strip_checks_match_the_two_column_oracle(profile: str) -> None:
    """strips.strip_checks: momentos (con +ΔR y −ΔR) y cortante de la franja de cada columna. Fuente:
    tests/oracles/<perfil>/derived_pile_cap_columns.json, cases[].strips[] (moments, shear)."""
    oracle, basis, cap, soil = _multi(profile, "derived_pile_cap_columns.json")
    tolerance = oracle["tolerance_rel"]
    checks = strip_checks(basis, cap, _analysis(basis, cap, soil))
    for expected in (case for case in oracle["cases"] if case["kind"] == "factored"):
        for strip in expected["strips"]:
            title = f"Franja de la columna {strip['column']} (barras y)"
            own = [check for check in checks if check.case == expected["case"] and check.note.startswith(title)]
            strength = sorted(abs(check.demand or 0.0) for check in own if check.name == STRIP_STRENGTH)
            assert strength == pytest.approx(strip["moments"], rel=tolerance), strip
            assert [check.demand for check in own if check.name == STRIP_SHEAR] == pytest.approx([strip["shear"]], rel=tolerance), strip


@pytest.mark.parametrize("profile", FOLDERS)
def test_strip_checks_match_the_grid_oracle(profile: str) -> None:
    """strips.strip_checks con cuatro columnas en cuadrícula: franjas en las dos direcciones (D-145). Fuente:
    tests/oracles/<perfil>/derived_pile_cap_grid.json, cases[].strips[] (along, column, moments, shear)."""
    oracle, basis, cap, soil = _multi(profile, "derived_pile_cap_grid.json")
    tolerance = oracle["tolerance_rel"]
    checks = strip_checks(basis, cap, _analysis(basis, cap, soil))
    assert not [check for check in checks if check.status is Status.BLOCKED]
    for expected in oracle["cases"]:
        for strip in expected.get("strips", []):
            title = f"Franja de la columna {strip['column']} (barras {strip['along']})"
            own = [check for check in checks if check.case == expected["case"] and check.note.startswith(title)]
            strength = sorted(abs(check.demand or 0.0) for check in own if check.name == STRIP_STRENGTH)
            assert strength == pytest.approx(strip["moments"], rel=tolerance), strip
            shears = [check.demand for check in own if check.name == STRIP_SHEAR]
            assert shears == ([] if strip["shear"] is None else pytest.approx([strip["shear"]], rel=tolerance)), strip


@pytest.mark.parametrize("profile", FOLDERS)
def test_strip_members_match_the_grid_oracle(profile: str) -> None:
    """strips.strips: las columnas que tocan la franja de cada columna en cada dirección (D-145). Fuente:
    tests/oracles/<perfil>/derived_pile_cap_grid.json, cases[].strips[].members."""
    oracle, basis, cap, _ = _multi(profile, "derived_pile_cap_grid.json")
    found = {(strip.along, cap.columns[strip.column].id): sorted(cap.columns[index].id for index in strip.members)
             for strip in strips(cap, basis)}
    expected = {(strip["along"], strip["column"]): sorted(strip["members"]) for case in oracle["cases"] for strip in case.get("strips", [])}
    assert expected
    assert found == expected


# --- Invariantes de equilibrio y de geometría ---------------------------------------------------------------------


@pytest.mark.parametrize(("profile", "case_id"), SINGLE)
def test_reactions_add_up_to_the_vertical_load(profile: str, case_id: str) -> None:
    """Invariante de equilibrio vertical (loads.cap_cases): Σ R de los pilotes = P de las columnas (o de los pilotes) más
    el peso del cabezal, el relleno y las sobrecargas con los factores del caso, escrito aquí con los datos de entrada
    (incluye el contorno recortado del caso E). CapCase.total es esa misma suma."""
    _, case, _, cap, soil = _single(profile, case_id)
    for item in cap_cases(cap, soil):
        expected = _vertical(case["cap"], case["soil"], item.case)
        assert sum(item.forces.reactions) == pytest.approx(expected, rel=1e-12), item.case
        assert item.total == pytest.approx(expected, rel=1e-12), item.case


@pytest.mark.parametrize(("profile", "name"), MULTI)
def test_reactions_of_several_columns_add_up_to_the_vertical_load(profile: str, name: str) -> None:
    """Invariante de equilibrio vertical con dos y cuatro columnas: Σ R = Σ P + pesos (ver _vertical)."""
    oracle, _, cap, soil = _multi(profile, name)
    for item in cap_cases(cap, soil):
        assert sum(item.forces.reactions) == pytest.approx(_vertical(oracle["cap"], oracle["soil"], item.case), rel=1e-12), item.case


@pytest.mark.parametrize(("profile", "case_id"), COLUMN_LOADED)
def test_reactions_balance_the_moments_of_one_column(profile: str, case_id: str) -> None:
    """Invariante de equilibrio de momentos (loads.cap_cases, guía CRSI cap. 3): Σ R·x y Σ R·y de los pilotes igualan el
    momento de la columna, de su cortante con el brazo h − e y de su excentricidad, respecto al centroide del grupo
    (ver _moments). Casos con cargas de las columnas, contorno rectangular y grupo centrado en el origen."""
    _, case, _, cap, soil = _single(profile, case_id)
    assert group_centre(cap) == pytest.approx((0.0, 0.0), abs=1e-9)
    for item in cap_cases(cap, soil):
        about_y, about_x = _moments(case["cap"], case["soil"], item.case)
        reactions = item.forces.reactions
        assert sum(r * pile.x for r, pile in zip(reactions, cap.piles, strict=True)) == pytest.approx(about_y, rel=1e-9, abs=1.0)
        assert sum(r * pile.y for r, pile in zip(reactions, cap.piles, strict=True)) == pytest.approx(about_x, rel=1e-9, abs=1.0)
        assert item.unresisted == 0.0


@pytest.mark.parametrize(("profile", "name"), MULTI)
def test_reactions_balance_the_moments_of_several_columns(profile: str, name: str) -> None:
    """Invariante de equilibrio de momentos con dos y cuatro columnas: cada columna aporta su momento, el de su cortante
    con el brazo h − e y el de su fuerza vertical con su excentricidad (ver _moments)."""
    oracle, _, cap, soil = _multi(profile, name)
    assert group_centre(cap) == pytest.approx((0.0, 0.0), abs=1e-9)
    for item in cap_cases(cap, soil):
        about_y, about_x = _moments(oracle["cap"], oracle["soil"], item.case)
        reactions = item.forces.reactions
        assert sum(r * pile.x for r, pile in zip(reactions, cap.piles, strict=True)) == pytest.approx(about_y, rel=1e-9, abs=1.0)
        assert sum(r * pile.y for r, pile in zip(reactions, cap.piles, strict=True)) == pytest.approx(about_x, rel=1e-9, abs=1.0)


@pytest.mark.parametrize("profile", FOLDERS)
def test_pile_loads_give_the_column_force_by_equilibrium(profile: str) -> None:
    """Invariante de equilibrio con las cargas de los pilotes (caso B, una columna sin cargas, D-138): la fuerza de la
    columna para el aplastamiento es Σ R − peso = Σ P de los pilotes, y las reacciones son P más el peso repartido por igual."""
    _, case, _, cap, soil = _single(profile, "B")
    data = case["cap"]
    for item in cap_cases(cap, soil):
        loads = [_load(pile["loads"], item.case) for pile in data["piles"]]
        weight = _vertical(data, case["soil"], item.case) - sum(load["P_kN"] for load in loads) * KN
        assert item.bearing == pytest.approx((sum(load["P_kN"] for load in loads) * KN,), rel=1e-12)
        assert item.forces.reactions == pytest.approx([load["P_kN"] * KN + weight / len(loads) for load in loads], rel=1e-12)
        assert item.forces.spread == (0.0, 0.0)


def test_aligned_piles_do_not_resist_the_normal_moment() -> None:
    """Invariante de equilibrio (loads._pinv rango 1 y service._unresisted): dos pilotes en x = 0 no tienen brazo para un
    My; las reacciones solo equilibran N (iguales, suman N) y el momento que el grupo no resiste es el My completo, que
    queda INCOMPLETE (D-138)."""
    _, case, basis, _, soil = _single("aci-318-25", "B")
    load = {"case": "U1", "kind": "factored", "dead_factor": 1.2, "live_factor": 1.6, "seismic": False, "P_kN": 2000.0,
            "Vx_kN": 0.0, "Vy_kN": 0.0, "Mx_kNm": 0.0, "My_kNm": 100.0}
    data = {key: value for key, value in case["cap"].items() if key != "reactions_include_weight"}
    data = {**data, "loads_from": "column", "piles": [{"id": pile["id"], "x": pile["x"], "y": pile["y"]} for pile in data["piles"]],
            "columns": [{**data["columns"][0], "loads": [load]}]}
    cap = PileCap.model_validate(data)
    (item,) = cap_cases(cap, soil)
    n = _vertical(data, case["soil"], "U1")
    assert item.forces.reactions == pytest.approx((n / 2, n / 2), rel=1e-12)
    assert item.unresisted == pytest.approx(100.0 * KNM, rel=1e-12)
    checks = service_checks(basis, cap, (item,), soil)
    assert [(check.name, check.status) for check in checks] == [(UNRESISTED, Status.INCOMPLETE)]
    assert checks[0].demand == pytest.approx(100.0 * KNM, rel=1e-12)


Matrix = tuple[tuple[float, float], tuple[float, float]]


def _product(a: Matrix, b: Matrix) -> Matrix:
    def cell(i: int, j: int) -> float:
        return a[i][0] * b[0][j] + a[i][1] * b[1][j]

    return (cell(0, 0), cell(0, 1)), (cell(1, 0), cell(1, 1))


@pytest.mark.parametrize(("sxx", "sxy", "syy"), [(2.0, 0.0, 4.0), (3.0, 1.0, 2.0), (1.0, 1.0, 1.0), (4.0, 0.0, 0.0), (0.0, 0.0, 0.0)])
def test_pinv_is_the_moore_penrose_inverse(sxx: float, sxy: float, syy: float) -> None:
    """Identidad algebraica (loads._pinv): K·K⁺·K = K y K⁺·K·K⁺ = K⁺ (condiciones de Moore-Penrose para una matriz
    simétrica); la dirección débil existe solo si K es singular y K la anula."""
    first, second, weak = _pinv(sxx, sxy, syy)
    k: Matrix = ((sxx, sxy), (sxy, syy))
    plus: Matrix = (first, second)
    for found, expected in ((_product(_product(k, plus), k), k), (_product(_product(plus, k), plus), plus)):
        assert [value for row in found for value in row] == pytest.approx([value for row in expected for value in row], abs=1e-12)
    singular = abs(sxx * syy - sxy**2) < 1e-12
    assert (weak is not None) == singular
    if weak is not None:
        assert math.hypot(*weak) == pytest.approx(1.0)
        assert (sxx * weak[0] + sxy * weak[1], sxy * weak[0] + syy * weak[1]) == pytest.approx((0.0, 0.0), abs=1e-12)


def test_group_centre_is_the_mean_of_the_piles() -> None:
    """Identidad geométrica (loads.group_centre): el centroide de los tres pilotes del caso E es la media de sus
    coordenadas, (0, (439.2 − 600 − 600)/3) = (0, −253.6) mm."""
    _, _, _, cap, _ = _single("aci-318-25", "E")
    assert group_centre(cap) == pytest.approx((0.0, -253.6))


def test_column_faces_along_each_axis() -> None:
    """Identidad geométrica (loads.column_faces_along): las caras de una columna de 500 mm centrada en y = −253.6 están
    a ±250 mm de su eje, con el sentido hacia afuera."""
    _, _, _, cap, _ = _single("aci-318-25", "E")
    column = cap.columns[0]
    assert column_faces_along(column, 1) == ((pytest.approx(-3.6), 1.0, "+Y"), (pytest.approx(-503.6), -1.0, "-Y"))
    assert column_faces_along(column, 0) == ((250.0, 1.0, "+X"), (-250.0, -1.0, "-X"))


@pytest.mark.parametrize("axis", [0, 1])
def test_free_body_beyond_the_far_edge_is_in_equilibrium(axis: int) -> None:
    """Invariante de equilibrio (loads.FactoredCap.beyond): con tolerancia nula, sin ΔR y cargas solo verticales (caso C
    sin mala ubicación), el cuerpo libre más allá del borde opuesto es todo el cabezal: la reacción completa menos la
    columna y el peso da cero, y su momento respecto al plano también. Más allá del borde propio no queda nada."""
    _, case, basis, _, soil = _single("aci-318-25", "C")
    cap = PileCap.model_validate({**case["cap"], "mislocation_mm": 0.0})
    item = replace(_analysis(basis, cap, soil).factored[0], sense=0.0)
    half = (cap.lx, cap.ly)[axis] / 2
    total = sum(item.case.forces.reactions)
    for outward in (1.0, -1.0):
        _, full, moment = item.beyond(axis, -outward * half, outward)
        assert full == pytest.approx(0.0, abs=1e-9 * total)
        assert moment == pytest.approx(0.0, abs=1e-9 * total * half)
        assert item.beyond(axis, outward * half, outward) == pytest.approx((0.0, 0.0, 0.0), abs=1e-9)


def test_symmetric_cap_has_mirror_free_bodies() -> None:
    """Invariante de simetría (loads.FactoredCap.beyond): en el caso C (pilotes, columna y carga simétricos), el cuerpo
    libre a la derecha de x = a y el de la izquierda de x = −a tienen el mismo cortante y el mismo momento."""
    _, _, basis, cap, soil = _single("aci-318-25", "C")
    item = _analysis(basis, cap, soil).factored[0]
    for plane in (250.0, 400.0, 700.0):
        right, left = item.beyond(0, plane, 1.0), item.beyond(0, -plane, -1.0)
        assert right == pytest.approx(left, rel=1e-12)
        assert item.beyond(1, plane, 1.0) == pytest.approx(right, rel=1e-12)


def test_rectangular_outline_geometry() -> None:
    """Identidades geométricas (outline.*) en el cabezal rectangular de 2000 × 2000 mm del caso A, recubrimiento 75 mm:
    área y centroide, la parte más allá de un plano, cuerdas, tramo de una barra, distancia a los bordes, la parte dentro
    de un rectángulo y la cuerda paralela a un borde."""
    _, _, _, cap, _ = _single("aci-318-25", "A")
    assert centroid(cap) == pytest.approx((4.0e6, 0.0, 0.0), abs=1e-6)
    assert beyond(cap, 0, 500.0, 1.0) == pytest.approx((1.0e6, 750.0, 0.0), abs=1e-6)
    assert beyond(cap, 1, 500.0, -1.0) == pytest.approx((3.0e6, 0.0, -250.0), abs=1e-6)
    assert beyond(cap, 0, 1200.0, 1.0) == (0.0, 0.0, 0.0)
    assert chord(cap, 0, 300.0) == pytest.approx((-1000.0, 1000.0))
    assert chord(cap, 1, 1500.0) is None
    assert bar_span(cap, "x", 0.0) == pytest.approx((-925.0, 925.0))
    assert edge_distance(cap, (600.0, 600.0)) == pytest.approx(400.0)
    assert edge_distance(cap, (-600.0, 100.0)) == pytest.approx(400.0)
    assert inside(cap, ((-500.0, -500.0), (500.0, 500.0))) == pytest.approx((1.0e6, 0.0, 0.0), abs=1e-6)
    assert inside(cap, ((500.0, 500.0), (1500.0, 1500.0))) == pytest.approx((2.5e5, 750.0, 750.0), abs=1e-6)
    assert inside(cap, ((1500.0, 1500.0), (2000.0, 2000.0))) == (0.0, 0.0, 0.0)
    assert parallel_chord(cap, ((-1000.0, -1000.0), (1000.0, -1000.0)), 300.0) == pytest.approx(2000.0)
    assert parallel_chord(cap, ((-1000.0, -1000.0), (1000.0, -1000.0)), 2500.0) == 0.0


def test_clipped_outline_geometry() -> None:
    """Identidades geométricas (outline.*) en el cabezal del caso E (2200 × 2200 mm con las dos esquinas +y recortadas
    700 × 1100 mm, D-141): área y centroide del rectángulo menos los dos triángulos, cuerda en y = 550 (mitad del recorte),
    la parte sobre y = 0 (trapecio de bases 2200 y 800 mm y altura 1100 mm) y la distancia del origen al recorte."""
    _, case, _, cap, _ = _single("aci-318-25", "E")
    data = case["cap"]
    hx, hy = data["lx"] / 2, data["ly"] / 2
    pieces = [(data["lx"] * data["ly"], 0.0, 0.0)]
    for clip in data["clipped_corners"]:
        sx, sy = (1.0 if clip["corner"][0] == "+" else -1.0), (1.0 if clip["corner"][2] == "+" else -1.0)
        corners = ((sx * hx, sy * hy), (sx * hx, sy * (hy - clip["along_y"])), (sx * (hx - clip["along_x"]), sy * hy))
        pieces.append((-clip["along_x"] * clip["along_y"] / 2, sum(p[0] for p in corners) / 3, sum(p[1] for p in corners) / 3))
    area = sum(piece[0] for piece in pieces)
    expected = (area, sum(a * x for a, x, _ in pieces) / area, sum(a * y for a, _, y in pieces) / area)
    assert area == pytest.approx(cap.area)
    assert centroid(cap) == pytest.approx(expected, rel=1e-12, abs=1e-9)
    assert chord(cap, 1, 550.0) == pytest.approx((-750.0, 750.0))
    trapezoid = (2200.0 + 800.0) / 2 * 1100.0
    assert beyond(cap, 1, 0.0, 1.0) == pytest.approx((trapezoid, 0.0, 1100.0 * (2200.0 + 2 * 800.0) / (3 * (2200.0 + 800.0))),
                                                     rel=1e-12, abs=1e-9)
    assert edge_distance(cap, (0.0, 0.0)) == pytest.approx(1100.0**2 / math.hypot(700.0, 1100.0))


def test_section_row_on_a_rectangle_keeps_every_bar() -> None:
    """Identidad geométrica (outline.section_row): en un cabezal rectangular, una sección dentro del tramo de las barras
    las corta todas, con el ancho completo; más allá del recubrimiento del borde (x > 925 mm) no corta ninguna."""
    _, _, _, cap, _ = _single("aci-318-25", "A")
    row = mat_rows(cap, cap.bottom, BARS)["x"]
    middle = section_row(cap, row, 0.0)
    assert (middle.width, middle.positions) == (pytest.approx(cap.ly), row.positions)
    edge = section_row(cap, row, 950.0)
    assert (edge.width, edge.positions) == (pytest.approx(cap.ly), ())


@pytest.mark.parametrize("profile", FOLDERS)
def test_strip_width_is_the_column_plus_d(profile: str) -> None:
    """Identidad geométrica (strips.strips, D-145): la franja de cada columna del cabezal de dos columnas (barras y)
    mide el lado de la columna más d/2 a cada lado (sin recorte), centrada en la columna, con d el de las barras y."""
    _, basis, cap, _ = _multi(profile, "derived_pile_cap_columns.json")
    found = strips(cap, basis)
    assert [strip.along for strip in found] == ["y", "y"]
    for strip in found:
        column, depth = cap.columns[strip.column], strip.rows[0].depth
        assert strip.width == pytest.approx(column.cx + depth)
        assert sum(strip.limits) / 2 == pytest.approx(column.offset_x)
        assert strip.members == (strip.column,)


# --- Caracterización (sin referencia independiente) ---------------------------------------------------------------


def test_caracterizacion_tension_check_of_the_three_pile_cap() -> None:
    """Fija el comportamiento actual, no valida contra norma. service._case_checks: en el caso E, la única tracción de
    servicio es la del pilote P2 en 0.6D+0.7EX, con −ΔR (R = −34 724.48 N y ΔR = 55 061.26 N del oráculo) frente a la
    capacidad a tracción aumentada por el sismo (1.33 × 250 kN)."""
    _, _, basis, cap, soil = _single("aci-318-25", "E")
    found = [check for check in service_checks(basis, cap, tuple(cap_cases(cap, soil)), soil) if check.name == PILE_TENSION]
    assert [(check.case, check.status, check.note) for check in found] == [("0.6D+0.7EX", Status.PASS, "Pilote P2")]
    assert found[0].demand == pytest.approx(34724.482525019266 + 55061.25974394941, rel=1e-9)
    assert found[0].capacity == pytest.approx(1.33 * 250.0 * KN)


def test_caracterizacion_single_column_section_planes() -> None:
    """Fija el comportamiento actual, no valida contra norma. loads.section_planes y free_sides con una columna (D-138):
    solo las dos caras por dirección, cada una con el lado que no tiene la columna."""
    _, _, _, cap, _ = _single("aci-318-25", "A")
    for direction, labels in (("x", ("+X", "-X")), ("y", ("+Y", "-Y"))):
        found = [(section.plane, section.label, sides) for section, sides in section_planes(cap, direction)]
        assert found == [(250.0, labels[0], (1.0,)), (-250.0, labels[1], (-1.0,))]
    assert free_sides(cap, 0, 300.0) == (1.0,)
    assert free_sides(cap, 0, -300.0) == (-1.0,)


def test_caracterizacion_two_column_section_planes() -> None:
    """Fija el comportamiento actual, no valida contra norma. loads.section_planes con dos columnas (D-143): en x, las
    cuatro caras y las secciones cada 50 mm de −1650 a 1650 mm fuera de las columnas (45); en y, las cuatro caras (las de
    las dos columnas coinciden en ±250 mm) y 32 secciones. Entre las columnas empatan y se revisan los dos lados."""
    _, _, cap, _ = _multi("aci-318-25", "derived_pile_cap_columns.json")
    along_x, along_y = section_planes(cap, "x"), section_planes(cap, "y")
    assert (len(along_x), len(along_y)) == (49, 36)
    sides = {section.plane: value for section, value in along_x}
    assert sides[-950.0] == (-1.0,)
    assert sides[0.0] == (1.0, -1.0)
    assert sides[1650.0] == (1.0,)


def test_caracterizacion_strip_rules() -> None:
    """Fija el comportamiento actual, no valida contra norma. strips.strip_directions y strip_checks (D-138, D-145):
    columnas alineadas en X dan franjas en y, alineadas en Y en x y en cuadrícula las dos; con una columna no hay franjas."""
    oracle, _, cap, _ = _multi("aci-318-25", "derived_pile_cap_columns.json")
    assert strip_directions(cap) == ["y"]
    turned = PileCap.model_validate({**oracle["cap"], "columns": [{**column, "offset_x": 0.0, "offset_y": sign * 550.0}
                                                                  for column, sign in zip(oracle["cap"]["columns"], (-1.0, 1.0),
                                                                                          strict=True)]})
    assert strip_directions(turned) == ["x"]
    _, _, grid, _ = _multi("aci-318-25", "derived_pile_cap_grid.json")
    assert strip_directions(grid) == ["x", "y"]
    _, _, single_basis, single, single_soil = _single("aci-318-25", "A")
    assert strip_checks(single_basis, single, _analysis(single_basis, single, single_soil)) == []
