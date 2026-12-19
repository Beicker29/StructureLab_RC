"""Sismo pseudoestático del muro en voladizo (D-177) contra el oráculo independiente tests/oracles/mechanics/wall_seismic.json:
los coeficientes (tabla 12.8 de Das, escenario 2, η_s), la matriz de los 24 casos (plano, Kae, Pae y ΔPae), la estabilidad
de los casos con sismo y de construcción, la pantalla (con la inversión de la cara exterior) y la base; y las validaciones
de la entrada."""

import json
import math
from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError
from wall_inputs import bars, basis, internal_soil, project, wall

from structurelab_rc.codes.registry import PROFILES
from structurelab_rc.domain.footing.service import BEARING, CONTACT
from structurelab_rc.domain.footing.stability import OVERTURNING, SLIDING
from structurelab_rc.domain.retaining_wall.base import (
    HEEL_BOTTOM,
    HEEL_BOTTOM_DEVELOPMENT,
    base_checks,
    case_pressure,
    heel_section,
    toe_section,
)
from structurelab_rc.domain.retaining_wall.checks import THRUST, retaining_wall_checks
from structurelab_rc.domain.retaining_wall.slab import Slab, steel
from structurelab_rc.domain.retaining_wall.stability import HEEL_PIVOT, TOE_PIVOT, stability_checks
from structurelab_rc.domain.retaining_wall.stem import FRONT_FLEXURE, stem_checks, stem_section
from structurelab_rc.domain.retaining_wall.thrust import case_thrust, stability_thrust, stem_thrust
from structurelab_rc.domain.status import Status
from structurelab_rc.mechanics.earth_pressure import mononobe_okabe_coefficient, seismic_inclination
from structurelab_rc.model.project import Project
from structurelab_rc.model.retaining_wall import RetainingSoil, RetainingWall

ORACLE: dict[str, Any] = json.loads((Path(__file__).parent / "oracles" / "mechanics" / "wall_seismic.json").read_text(encoding="utf-8"))
TOLERANCE = ORACLE["tolerance_rel"]
HEEL_CLASS = {"sin talon": "sin talón", "corto": "corto", "largo": "largo"}
KN, KNM, KPA = 1e3, 1e6, 1e-3  # kN/m → N por franja de 1 m; kN·m/m → N·mm por franja; kPa → MPa


def _wall(cases: list[dict[str, Any]], method: str = "rankine", **change: Any) -> RetainingWall:
    pressure = {"state": "active", "method": method, **({"wall_friction_angle": ORACLE["coulomb_wall_friction"]}
                                                         if method == "coulomb" else {})}
    return RetainingWall.model_validate(wall(**{**ORACLE["wall"], **change}, earth_pressure=pressure,
                                             seismic=ORACLE["seismic"], cases=cases))


def _soil(method: str = "rankine") -> RetainingSoil:
    given = {**ORACLE["soil"], **({"cohesion": 0.0} if method == "coulomb" else {})}
    return RetainingSoil.model_validate({"unit_weight_concrete_kNm3": ORACLE["unit_weight_concrete"], **given})


def _case(seismic: dict[str, str], **change: Any) -> dict[str, Any]:
    return {"case": "sismo", "kind": "factored", "dead_factor": 1.0, "fill_factor": 1.0, "earth_factor": 1.0,
            "seismic": seismic, "seismic_factor": 1.0, **change}


def test_the_coefficients_reproduce_das() -> None:
    """Tabla 12.8 de Das 2016 (φ' = 30°, δ' = 0, β = 90°, α = 0, kv = 0) y el escenario 2 (kh = −0.2)."""
    checks = ORACLE["checks"]
    for kh, expected in checks["table_12_8"].items():
        theta = seismic_inclination(float(kh), 0.0)
        assert mononobe_okabe_coefficient(math.pi / 2, math.radians(30), 0.0, 0.0, theta) == pytest.approx(expected, rel=1e-12)
    theta = seismic_inclination(-0.2, 0.0)
    assert mononobe_okabe_coefficient(math.pi / 2, math.radians(30), 0.0, 0.0, theta) == pytest.approx(checks["scenario_2"],
                                                                                                       rel=1e-12)


@pytest.mark.parametrize("row", ORACLE["matrix"], ids=[row["id"] for row in ORACLE["matrix"]])
def test_the_seismic_thrust_matches_the_oracle(row: dict[str, Any]) -> None:
    """Los 24 casos: el talón con η_s, el plano, θ', Kae, Pae y ΔPae (vectorial, a 0.6 de la altura del plano)."""
    own = _wall([_case(row["seismic"])], row["method"], heel=row["heel"])
    soil = _soil(row["method"])
    thrust = case_thrust(own, soil, own.cases[0], stability_thrust(own, soil))
    seismic, expected = thrust.seismic, row["expected"]
    assert seismic is not None and not thrust.blocked
    assert (thrust.plane.heel, thrust.plane.name) == (HEEL_CLASS[expected["heel_class"]], expected["plane"])

    def close(actual: float, value: float) -> None:
        assert actual == pytest.approx(value, rel=TOLERANCE, abs=1e-9)

    close(math.degrees(seismic.theta), expected["theta"])
    close(math.degrees(seismic.eta), expected["eta_s"])
    close(seismic.coefficient, expected["kae"])
    close(seismic.force, expected["pae_kN"])  # kN/m = N/mm
    h, v, (x, z) = seismic.increment
    close(h, expected["dpae_h_kN"])
    close(v, expected["dpae_v_kN"])
    close(x, expected["dpae_x_m"] * 1e3)
    close(z, expected["dpae_z_m"] * 1e3)


@pytest.mark.parametrize("item", ORACLE["stability"], ids=[item["case"]["case"] for item in ORACLE["stability"]])
def test_the_seismic_stability_matches_the_oracle(item: dict[str, Any]) -> None:
    """N, H, Mr y Mo alrededor del borde hacia el que van las inercias, FS sísmicos, e y presiones."""
    own, soil = _wall([item["case"]]), _soil()
    checks = {check.name: check for check in stability_checks(PROFILES["aci-318-25"], own, soil, stability_thrust(own, soil))}
    bearing, sliding, overturning = checks[BEARING], checks[SLIDING], checks[OVERTURNING]
    expected = item["expected"]
    values = dict(bearing.values)

    def close(actual: float | None, value: float, scale: float) -> None:
        assert actual == pytest.approx(value * scale, rel=TOLERANCE, abs=1e-9)

    close(values["N"], expected["N_kN"], KN)
    close(values["H"], expected["H_kN"], KN)
    close(values["Mr"], expected["Mr_kNm"], KNM)
    close(values["Mo"], expected["Mo_kNm"], KNM)
    close(values["e"], expected["e_m"], 1e3)
    close(bearing.demand, expected["q_max_kPa"], KPA)
    close(values["q puntera"], expected["q_toe_kPa"], KPA)
    close(values["q talon"], expected["q_heel_kPa"], KPA)
    close(dict(sliding.values)["FS"], expected["FS_sliding"], 1.0)
    close(dict(overturning.values)["FS"], expected["FS_overturning"], 1.0)
    assert bearing.capacity == pytest.approx(ORACLE["soil"]["allowable_pressure_kPa"] * ORACLE["soil"]["seismic_bearing_factor"] * KPA)
    assert overturning.note == (HEEL_PIVOT if expected["pivot"] == "talon" else TOE_PIVOT)
    statuses = tuple(str(checks[name].status) for name in (BEARING, CONTACT, SLIDING, OVERTURNING))
    assert statuses == (expected["bearing"], expected["contact_status"], expected["sliding"], expected["overturning"])


@pytest.mark.parametrize("item", ORACLE["stem"], ids=[item["case"]["case"] for item in ORACLE["stem"]])
def test_the_seismic_stem_matches_the_oracle(item: dict[str, Any]) -> None:
    """V y M de la pantalla: Pa con su factor, ΔPae lineal con la resultante a 0.6·H, la presión neta recortada en cero y
    la inercia de la pantalla."""
    method = item["case"].get("method", "rankine")
    case = {key: value for key, value in item["case"].items() if key != "method"}
    own, soil = _wall([case], method), _soil(method)
    thrust = case_thrust(own, soil, own.cases[0], stem_thrust(own, soil))
    for row in item["expected"]:
        shear, moment = stem_section(own, soil, (own.cases[0], thrust), row["z_m"] * 1e3)
        assert shear == pytest.approx(row["V_kN"], rel=TOLERANCE, abs=1e-9), row["z_m"]
        assert moment == pytest.approx(row["M_kNm"] * 1e3, rel=TOLERANCE, abs=1e-6), row["z_m"]


def _configured(cfg: dict[str, Any], case: dict[str, Any]) -> tuple[RetainingWall, RetainingSoil]:
    """El muro y el suelo de una configuración del oráculo (talón, teoría, talud, sobrecarga, llave, pasiva y pantalla
    variable), con el caso."""
    change: dict[str, Any] = {}
    for key, name in (("heel", "heel"), ("toe", "toe"), ("slope", "backfill_slope"), ("surcharge", "surcharge"),
                      ("stem_top", "stem_thickness_top"), ("front_batter", "stem_front_batter")):
        if key in cfg:
            change[name] = cfg[key]
    if "key" in cfg:
        position, width, depth, mu = cfg["key"]
        change["shear_key"] = {"position": position, "width": width, "depth": depth, "soil_friction_coefficient": mu,
                               "bars": bars("#5", 300.0), "cover": 75.0}
    method = cfg.get("method", "rankine")
    own = _wall([case], method, **change)
    soil = {**ORACLE["soil"], **({"cohesion": 0.0} if method == "coulomb" else {}),
            **({"passive_coefficient": cfg["kp"], "unit_weight_front": cfg["gamma_front"]} if "kp" in cfg else {})}
    return own, RetainingSoil.model_validate({"unit_weight_concrete_kNm3": ORACLE["unit_weight_concrete"], **soil})


@pytest.mark.parametrize("item", ORACLE["stability_extra"], ids=[item["id"] for item in ORACLE["stability_extra"]])
def test_the_seismic_stability_of_each_configuration_matches_the_oracle(item: dict[str, Any]) -> None:
    """Problema 3 de la auditoría: sobrecarga (empuje con Kae y 1 − kv, e inercia de su peso), talud, Coulomb con talón
    corto (AC con δ = φ' y la cuña), llave de cortante con sismo, y la pasiva solo hacia afuera."""
    own, soil = _configured(item["config"], item["case"])
    checks = {check.name: check for check in stability_checks(PROFILES["aci-318-25"], own, soil, stability_thrust(own, soil))}
    bearing, sliding, overturning = checks[BEARING], checks[SLIDING], checks[OVERTURNING]
    expected, values = item["expected"], dict(checks[BEARING].values)

    def close(actual: float | None, value: float, scale: float) -> None:
        assert actual == pytest.approx(value * scale, rel=TOLERANCE, abs=1e-9)

    close(values["N"], expected["N_kN"], KN)
    close(values["H"], expected["H_kN"], KN)
    close(values["Mr"], expected["Mr_kNm"], KNM)
    close(values["Mo"], expected["Mo_kNm"], KNM)
    close(values["e"], expected["e_m"], 1e3)
    close(bearing.demand, expected["q_max_kPa"], KPA)
    close(dict(sliding.values)["FS"], expected["FS_sliding"], 1.0)
    close(dict(overturning.values)["FS"], expected["FS_overturning"], 1.0)
    statuses = tuple(str(checks[name].status) for name in (BEARING, CONTACT, SLIDING, OVERTURNING))
    assert statuses == (expected["bearing"], expected["contact_status"], expected["sliding"], expected["overturning"])
    if expected["plane"]:
        thrust = case_thrust(own, soil, own.cases[0], stability_thrust(own, soil))
        assert thrust.plane.name == expected["plane"]


def test_the_seismic_heel_on_the_ac_plane_matches_the_oracle() -> None:
    """Problema 3: el talón y la puntera con el plano AC (escenario 2, el talón pasa a corto): el suelo como la cuña menos
    la cuña de concreto, Pv triangular y ΔPv lineal a lo largo de AC, con los pesos por (factor − kv·E)."""
    item = ORACLE["base_ac"]
    own, soil = _wall([item["case"]]), _soil()
    case, thrust = own.cases[0], stability_thrust(own, soil)
    assert case_thrust(own, soil, case, thrust).plane.name == item["expected"]["plane"] == "AC"
    pressure = case_pressure(own, soil, case, thrust)
    heel = heel_section(own, soil, (case, thrust, pressure), own.toe + own.stem_thickness)
    toe = toe_section(own, soil, case, pressure, own.toe)
    expected = item["expected"]
    assert heel[0] == pytest.approx(expected["heel_V_kN"], rel=TOLERANCE)
    assert heel[1] == pytest.approx(expected["heel_M_kNm"] * 1e3, rel=TOLERANCE)
    assert toe[0] == pytest.approx(expected["toe_V_kN"], rel=TOLERANCE)
    assert toe[1] == pytest.approx(expected["toe_M_kNm"] * 1e3, rel=TOLERANCE)


def test_the_seismic_tapered_stem_matches_the_oracle() -> None:
    """Problema 3: la pantalla de espesor variable (400 a 250 mm, la cara exterior inclinada) con la inercia de la pantalla
    por encima de cada sección, con su espesor."""
    item = ORACLE["stem_tapered"]
    own, soil = _configured(item["config"], item["case"])
    thrust = case_thrust(own, soil, own.cases[0], stem_thrust(own, soil))
    for row in item["expected"]:
        shear, moment = stem_section(own, soil, (own.cases[0], thrust), row["z_m"] * 1e3)
        assert shear == pytest.approx(row["V_kN"], rel=TOLERANCE, abs=1e-9), row["z_m"]
        assert moment == pytest.approx(row["M_kNm"] * 1e3, rel=TOLERANCE, abs=1e-6), row["z_m"]


def test_the_inverted_stem_is_checked_on_the_front_face() -> None:
    """Con Coulomb en el escenario 2 el momento se invierte en la parte alta: la flexión de la cara exterior aparece."""
    item = ORACLE["stem"][2]
    case = {key: value for key, value in item["case"].items() if key != "method"}
    own, soil = _wall([case], "coulomb"), _soil("coulomb")
    names = {check.name for check in stem_checks(basis(), own, soil, stem_thrust(own, soil))}
    assert FRONT_FLEXURE in names
    rankine = _wall([{**case, "seismic": {"horizontal": "out", "vertical": "up"}}])
    assert FRONT_FLEXURE not in {check.name for check in stem_checks(basis(), rankine, _soil(), stem_thrust(rankine, _soil()))}


def test_the_seismic_base_matches_the_oracle() -> None:
    """Talón y puntera en las caras de la pantalla, con los pesos por (factor − kv·E) y ΔPv en A."""
    item = ORACLE["base"]
    own, soil = _wall([item["case"]]), _soil()
    case, thrust = own.cases[0], stability_thrust(own, soil)
    pressure = case_pressure(own, soil, case, thrust)
    heel = heel_section(own, soil, (case, thrust, pressure), own.toe + own.stem_thickness)
    toe = toe_section(own, soil, case, pressure, own.toe)
    expected = item["expected"]
    assert heel[0] == pytest.approx(expected["heel_V_kN"], rel=TOLERANCE)
    assert heel[1] == pytest.approx(expected["heel_M_kNm"] * 1e3, rel=TOLERANCE)
    assert toe[0] == pytest.approx(expected["toe_V_kN"], rel=TOLERANCE)
    assert toe[1] == pytest.approx(expected["toe_M_kNm"] * 1e3, rel=TOLERANCE)


@pytest.mark.parametrize("item", ORACLE["base_construction"], ids=[item["case"]["case"] for item in ORACLE["base_construction"]])
def test_the_construction_base_matches_the_oracle(item: dict[str, Any]) -> None:
    """Construcción sin relleno (D-177): solo el concreto, con el kv de construcción; el talón con el momento invertido."""
    own, soil = _wall([item["case"]]), _soil()
    case, thrust = own.cases[0], stability_thrust(own, soil)
    pressure = case_pressure(own, soil, case, thrust)
    heel = heel_section(own, soil, (case, thrust, pressure), own.toe + own.stem_thickness)
    toe = toe_section(own, soil, case, pressure, own.toe)
    expected = item["expected"]
    assert expected["heel_M_kNm"] < 0
    assert heel[0] == pytest.approx(expected["heel_V_kN"], rel=TOLERANCE)
    assert heel[1] == pytest.approx(expected["heel_M_kNm"] * 1e3, rel=TOLERANCE)
    assert toe[0] == pytest.approx(expected["toe_V_kN"], rel=TOLERANCE)
    assert toe[1] == pytest.approx(expected["toe_M_kNm"] * 1e3, rel=TOLERANCE)


def test_the_inverted_heel_is_checked_with_the_bottom_bars() -> None:
    """D-181: el talón con el momento invertido se revisa con las barras inferiores (base.bottom): flexión con su φMn,
    deformación neta, cortante, agrietamiento con el momento invertido de servicio y desarrollo; sin BLOCKED. Las de la
    cara superior del talón no se revisan con esos casos."""
    item = ORACLE["base_construction"][1]
    service = {**item["case"], "case": "D+E construccion, servicio", "kind": "service", "dead_factor": 1.0,
               "fill_factor": 1.0, "earth_factor": 1.0}
    own, soil = _wall([item["case"], service]), _soil()
    checks = base_checks(basis(), own, soil, stability_thrust(own, soil))
    names = {check.name for check in checks}
    assert not [check for check in checks if check.status is Status.BLOCKED]
    expected = {f"Flexion {HEEL_BOTTOM}", f"Deformacion neta de traccion {HEEL_BOTTOM}", f"Cortante {HEEL_BOTTOM}",
                f"Separacion por agrietamiento {HEEL_BOTTOM}", HEEL_BOTTOM_DEVELOPMENT}
    assert expected <= names and "Flexion talon" not in names
    flexure = next(check for check in checks if check.name == f"Flexion {HEEL_BOTTOM}")
    assert flexure.demand == pytest.approx(-item["expected"]["heel_M_kNm"] * KNM, rel=TOLERANCE)
    bottom = Slab(HEEL_BOTTOM, own.base_thickness, own.base_cover, own.base.bottom, own.id, "")
    assert dict(flexure.values)["As"] == pytest.approx(steel(basis(), bottom).area)


def test_without_toe_the_inverted_heel_bars_develop_in_the_stem() -> None:
    """D-181, muro sin puntera: las barras inferiores se desarrollan del lado de la pantalla en su espesor menos el
    recubrimiento."""
    own, soil = _wall([ORACLE["base_construction"][1]["case"]], toe=0.0), _soil()
    checks = base_checks(basis(), own, soil, stability_thrust(own, soil))
    development = next(check for check in checks if check.name == HEEL_BOTTOM_DEVELOPMENT)
    assert development.capacity == pytest.approx(own.stem_thickness - own.base_cover)


def test_without_seismic_the_case_thrust_is_the_static_one() -> None:
    own = RetainingWall.model_validate(wall())
    soil = RetainingSoil.model_validate(internal_soil())
    static = stability_thrust(own, soil)
    assert all(case_thrust(own, soil, case, static) is static for case in own.cases)


def test_at_rest_with_seismic_is_blocked() -> None:
    own = RetainingWall.model_validate(wall(earth_pressure={"state": "at_rest", "method": "jaky"}, seismic={"kh": 0.2, "kv": 0.0},
                                            cases=[_case({"horizontal": "out", "vertical": "up"})]))
    soil = RetainingSoil.model_validate(internal_soil(sliding_safety_factor_seismic=1.1, overturning_safety_factor_seismic=1.5,
                                                      min_contact_fraction_seismic=0.75))
    checks = retaining_wall_checks(basis(), own, soil)
    assert [(check.name, str(check.status)) for check in checks] == [(THRUST, "BLOCKED")]
    assert "Ko o con K declarado" in checks[0].errors[0].message


def test_each_situation_uses_its_declared_minimums() -> None:
    """Los mínimos de cada situación son datos (D-177, decisión del usuario; la NSR-10 los da en la tabla H.6.9-1):
    estático, construcción sin sismo (con el contacto estático) y con sismo (también la construcción con sismo)."""
    soil = RetainingSoil.model_validate(internal_soil(sliding_safety_factor_seismic=1.05, overturning_safety_factor_seismic=2.0,
                                                      min_contact_fraction_seismic=0.75, sliding_safety_factor_construction=1.6,
                                                      overturning_safety_factor_construction=3.0))
    building = {"case": "D construccion", "kind": "service", "dead_factor": 1.0, "fill_factor": 1.0, "earth_factor": 1.0,
                "backfill": False}
    own = RetainingWall.model_validate(wall(seismic={"kh": 0.2, "kv": 0.1, "kh_construction": 0.1, "kv_construction": 0.05},
                                            cases=[wall()["cases"][0], building,
                                                   {**building, "case": "D+E construccion", "seismic": {"horizontal": "out",
                                                    "vertical": "up"}, "seismic_factor": 1.0}]))
    assert [soil.case_minimums(case) for case in own.cases] == [(1.5, 2.0, 1.0), (1.6, 3.0, 1.0), (1.05, 2.0, 0.75)]
    checks = stability_checks(PROFILES["aci-318-25"], own, soil, stability_thrust(own, soil))
    required = {(check.name, check.case): dict(check.values).get("FS requerido", check.demand) for check in checks
                if check.name in (SLIDING, OVERTURNING, CONTACT)}
    assert required[(SLIDING, "D construccion")] == 1.6 and required[(OVERTURNING, "D construccion")] == 3.0
    assert required[(CONTACT, "D+E construccion")] == 0.75


@pytest.mark.parametrize("profile", ["aci-318-25", "nsr-10"])
def test_each_situation_cites_its_clauses(profile: str) -> None:
    """D-177: los casos estáticos citan la estabilidad y el contacto de las zapatas (el contacto, el del perfil, D-206);
    los de construcción y con sismo, los del muro (en la NSR-10, la tabla H.6.9-1). La presión admisible cita siempre la
    de las zapatas."""
    soil = RetainingSoil.model_validate(internal_soil(sliding_safety_factor_seismic=1.05, overturning_safety_factor_seismic=2.0,
                                                      min_contact_fraction_seismic=0.75, sliding_safety_factor_construction=1.6,
                                                      overturning_safety_factor_construction=3.0))
    building = {"case": "D construccion", "kind": "service", "dead_factor": 1.0, "fill_factor": 1.0, "earth_factor": 1.0,
                "backfill": False}
    seismic = {"seismic": {"horizontal": "out", "vertical": "up"}, "seismic_factor": 1.0}
    own = RetainingWall.model_validate(wall(seismic={"kh": 0.2, "kv": 0.1, "kh_construction": 0.1, "kv_construction": 0.05}, cases=[
        wall()["cases"][0], building, {**wall()["cases"][0], "case": "D+H+E", **seismic},
        {**building, "case": "D+E construccion", **seismic}]))
    rules = PROFILES[profile]
    footing, situations = rules.footing.clauses(), rules.retaining_wall.clauses()
    clauses = {(check.name, check.case): check.clause for check in stability_checks(rules, own, soil, stability_thrust(own, soil))}
    expected = {"D+H": (footing["stability"], footing["contact"]),
                "D construccion": (situations["construction_stability"], situations["construction_contact"]),
                "D+H+E": (situations["seismic_stability"], situations["seismic_contact"]),
                # construcción con sismo: el sismo prevalece (como en case_minimums)
                "D+E construccion": (situations["seismic_stability"], situations["seismic_contact"])}
    for case, (stability, contact) in expected.items():
        assert clauses[(SLIDING, case)] == clauses[(OVERTURNING, case)] == stability
        assert clauses[(BEARING, case)] == footing["bearing"]
        assert clauses[(CONTACT, case)] == contact
    if profile == "nsr-10":
        assert "H.6.9-1" in situations["seismic_stability"] and "H.6.9-1" in situations["construction_contact"]
    else:  # D-179: 13.2.6.1 cubre «bearing effects», así que el contacto también lo cita
        assert all(situations[key].startswith("13.2.6.1") for key in
                   ("seismic_stability", "seismic_contact", "construction_stability", "construction_contact"))


@pytest.mark.parametrize("profile", ["aci-318-25", "nsr-10"])
def test_a_case_without_equilibrium_cites_its_situation(profile: str) -> None:
    """D-177: sin equilibrio con el suelo (la resultante sale de la base con kh = 3 en la construcción), las cuatro
    revisiones fallan y citan los numerales de su situación: el contacto y la estabilidad del caso con sismo."""
    soil = RetainingSoil.model_validate(internal_soil(sliding_safety_factor_seismic=1.05, overturning_safety_factor_seismic=2.0,
                                                      min_contact_fraction_seismic=0.75))
    case = {"case": "D+E construccion", "kind": "service", "dead_factor": 1.0, "fill_factor": 1.0, "earth_factor": 1.0,
            "backfill": False, "seismic": {"horizontal": "out", "vertical": "up"}, "seismic_factor": 1.0}
    own = RetainingWall.model_validate(wall(seismic={"kh": 0.2, "kv": 0.1, "kh_construction": 3.0, "kv_construction": 0.0},
                                            cases=[case]))
    rules = PROFILES[profile]
    footing, situations = rules.footing.clauses(), rules.retaining_wall.clauses()
    checks = {check.name: check for check in stability_checks(rules, own, soil, stability_thrust(own, soil))}
    assert all(str(check.status) == "FAIL" and "Sin equilibrio" in check.errors[0].message for check in checks.values())
    assert (checks[CONTACT].clause, checks[SLIDING].clause, checks[OVERTURNING].clause, checks[BEARING].clause) == (
        situations["seismic_contact"], situations["seismic_stability"], situations["seismic_stability"], footing["bearing"])


def test_the_seismic_input_is_validated() -> None:
    seismic_case = _case({"horizontal": "out", "vertical": "up"})
    with pytest.raises(ValidationError, match="declare seismic"):
        RetainingWall.model_validate(wall(cases=[seismic_case]))
    with pytest.raises(ValidationError, match="kh_construction"):
        RetainingWall.model_validate(wall(seismic={"kh": 0.2, "kv": 0.1}, cases=[{**seismic_case, "backfill": False}]))
    with pytest.raises(ValidationError, match="seismic y seismic_factor"):
        RetainingWall.model_validate(wall(cases=[{**seismic_case, "seismic_factor": None}]))
    with pytest.raises(ValidationError, match="min_contact_fraction_seismic"):
        Project.model_validate(project(retaining_walls=[wall(seismic={"kh": 0.2, "kv": 0.1}, cases=[seismic_case])]))
    building = {"case": "D construccion", "kind": "service", "dead_factor": 1.0, "fill_factor": 1.0, "earth_factor": 1.0,
                "backfill": False}
    with pytest.raises(ValidationError, match="sliding_safety_factor_construction"):
        Project.model_validate(project(retaining_walls=[wall(cases=[building])]))
