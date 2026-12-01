"""Diagramas del muro en voladizo (D-175): V y M de la pantalla, la puntera y el talón contra el oráculo independiente
tests/oracles/mechanics/wall_diagrams.json; las secciones críticas de las envolventes iguales a las demandas de las
verificaciones; los extremos libres sin solicitaciones; y las figuras y la memoria del ejemplo."""

import json
from pathlib import Path
from typing import Any

import pytest
from frozen_examples import frozen
from wall_inputs import bars

from structurelab_rc.codes.registry import PROFILES
from structurelab_rc.domain.basis import Basis
from structurelab_rc.domain.retaining_wall.base import case_pressure, heel_section, toe_section
from structurelab_rc.domain.retaining_wall.diagrams import HEEL, STEM, TOE, wall_diagrams
from structurelab_rc.domain.retaining_wall.slab import STRIP
from structurelab_rc.domain.retaining_wall.stem import stem_section
from structurelab_rc.domain.retaining_wall.thrust import stability_thrust, stem_thrust
from structurelab_rc.engine import report_file
from structurelab_rc.model.project import Materials
from structurelab_rc.model.retaining_wall import RetainingSoil, RetainingWall
from structurelab_rc.setup import load_engine

ORACLE: dict[str, Any] = json.loads((Path(__file__).parent / "oracles" / "mechanics" / "wall_diagrams.json").read_text(encoding="utf-8"))
BARS = load_engine().bars


def _wall(item: dict[str, Any]) -> tuple[RetainingWall, RetainingSoil]:
    given = item["wall"]
    reinforcement = {group: {key: bars(value["designation"], value["spacing"], value["end"]) for key, value in given[group].items()}
                     for group in ("stem", "base")}
    wall = RetainingWall.model_validate({**given, **reinforcement, "id": "M1", "quantity": 1, "cases": [item["factored"]]})
    soil = RetainingSoil.model_validate({"unit_weight_concrete_kNm3": ORACLE["unit_weight_concrete_kNm3"], **item["soil"]})
    return wall, soil


@pytest.mark.parametrize("item", ORACLE["cases"], ids=[item["id"] for item in ORACLE["cases"]])
def test_sections_match_the_oracle(item: dict[str, Any]) -> None:
    wall, soil = _wall(item)
    case = wall.cases[0]
    thrust = stability_thrust(wall, soil)
    pressure = case_pressure(wall, soil, case, thrust)
    functions = {"stem": lambda at: stem_section(stem_thrust(wall, soil), (case.earth_factor, 0.0), at),
                 "toe": lambda at: toe_section(wall, soil, case, pressure, at),
                 "heel": lambda at: heel_section(wall, soil, (case, thrust, pressure), at)}
    tolerance = ORACLE["tolerance_rel"]
    for part, rows in item["expected"].items():
        scale = max(abs(row["M"]) for row in rows) or 1.0
        for row in rows:
            shear, moment = (value * STRIP for value in functions[part](row["position"]))
            assert shear == pytest.approx(row["V"], rel=tolerance, abs=tolerance * scale / 1000), (part, row["position"])
            assert moment == pytest.approx(row["M"], rel=tolerance, abs=tolerance * scale), (part, row["position"])


def test_critical_sections_are_the_checked_demands(tmp_path: Path) -> None:
    """En el ejemplo, la tabla de cada diagrama da en su sección crítica la demanda de la verificación (D-104)."""
    report_file(frozen("aci_318_25", "muros", "muro_voladizo.json"), tmp_path)
    wall = json.loads((tmp_path / "resultado.json").read_text(encoding="utf-8"))["retaining_walls"][0]
    demands = {(check["name"], check["case"]): check["demand"] for check in wall["checks"]}
    sections = {(envelope["title"], section["label"]): section for envelope in wall["diagrams"] for section in envelope["sections"]}
    case = "1.2D+1.6H"
    pairs = [((STEM, "union con la base"), "M", "Flexion pantalla"), ((STEM, "union con la base"), "V", "Cortante pantalla"),
             ((TOE, "cara exterior de la pantalla"), "M", "Flexion puntera"), ((TOE, "a d de la cara exterior"), "V", "Cortante puntera"),
             ((HEEL, "cara del relleno de la pantalla"), "M", "Flexion talon"),
             ((HEEL, "cara del relleno de la pantalla"), "V", "Cortante talon")]
    for key, quantity, name in pairs:
        unit = "kN-m" if quantity == "M" else "kN"
        assert sections[key][f"{quantity} max [{unit}]"] == pytest.approx(demands[(name, case)], rel=1e-5), name
    assert [envelope["title"] for envelope in wall["diagrams"]] == [STEM, TOE, HEEL]
    files = [f"diagrama_M1_{part}_{word}.svg" for part in ("pantalla", "puntera", "talon") for word in ("cortante", "momento")]
    loads = ["cargas_M1_01_D_H.svg", "cargas_M1_02_1_2D_1_6H.svg"]  # una figura por caso, de servicio y mayorado
    assert all((tmp_path / name).exists() for name in [*files, *loads, "geometria_M1.svg"])
    assert not (tmp_path / "presion_M1.svg").exists()
    text = (tmp_path / "memoria.txt").read_text(encoding="utf-8")
    assert "Solicitaciones internas" in text and "Fuerza cortante en el talón" in text
    assert "Presiones y resultantes sobre el muro por caso" in text and all(name in text for name in [*loads, "geometria_M1.svg"])


def test_case_pressures_are_those_of_the_checks(tmp_path: Path) -> None:
    """Las presiones de cada caso (D-175, D-176): el empuje sobre el plano de la estabilidad (2·factor·Pa/H al pie), las
    resultantes de los pesos, del empuje y de la reacción en equilibrio vertical, el suelo que cuenta como peso y la
    presión del suelo del caso de servicio, iguales a los de la estabilidad."""
    report_file(frozen("aci_318_25", "muros", "muro_voladizo.json"), tmp_path)
    wall = json.loads((tmp_path / "resultado.json").read_text(encoding="utf-8"))["retaining_walls"][0]
    stability = wall["thrust"]["estabilidad"]
    bearing = {check["case"]: check["values"] for check in wall["checks"] if check["name"] == "Presion admisible del suelo"}
    factors = {case["case"]: case for case in wall["cases"]}
    for own in wall["case_pressures"]:
        case = factors[own["case"]]
        plane = own["plane"]
        assert (plane["name"], plane["heel"]) == (stability["plano"], stability["talon"])
        height = stability["altura del plano [mm]"] / 1e3
        assert plane["p soil [kPa]"] == pytest.approx(2 * case["earth_factor"] * stability["Pa [kN]"] / height, rel=1e-5)
        forces = {force["name"]: force for force in own["forces"]}
        assert sum(force["Fz [kN]"] for force in forces.values()) == pytest.approx(0.0, abs=0.05)
        assert forces["empuje del relleno"]["Fx [kN]"] == pytest.approx(-case["earth_factor"] * stability["Ph [kN]"], rel=1e-5)
        assert forces["empuje del relleno"]["Fz [kN]"] == pytest.approx(-case["earth_factor"] * stability["Pv [kN]"], rel=1e-5)
        assert forces["peso del suelo"]["Fz [kN]"] == pytest.approx(-stability["W suelo [kN]"] * case["fill_factor"], rel=1e-5)
        if own["case"] in bearing:
            values = bearing[own["case"]]
            assert own["soil"]["q puntera [kPa]"] == pytest.approx(values["q puntera [kPa]"], rel=1e-5)
            assert own["soil"]["q talon [kPa]"] == pytest.approx(values["q talon [kPa]"], rel=1e-5)
            assert own["resultant"]["x [mm]"] == pytest.approx(values["x resultante [mm]"], rel=1e-5)
            assert forces["reaccion del suelo"]["Fz [kN]"] == pytest.approx(values["N [kN]"], rel=1e-5)


def test_free_ends_carry_nothing() -> None:
    """La corona de la pantalla, el borde de la puntera y el extremo del talón no tienen V ni M."""
    item = ORACLE["cases"][0]
    wall, soil = _wall(item)
    materials = Materials(fc=31.03, fy=413.7, fyt=413.7, concrete="normalweight", coating="uncoated")
    envelopes = wall_diagrams(Basis(PROFILES["aci-318-25"], materials, BARS, "none"), wall, soil)
    stem, toe, heel = envelopes
    for envelope, index in ((stem, -1), (toe, 0), (heel, -1)):
        for values in (envelope.moment_max, envelope.shear_max):
            assert values[index] == pytest.approx(0.0, abs=1e-6)
