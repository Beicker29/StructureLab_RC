"""V3B: modelo de zapata, propiedades derivadas e importación de reacciones de ETABS (D-052, D-054, D-055)."""

import json
from pathlib import Path
from typing import Any

import pytest
from frozen_examples import frozen
from pydantic import ValidationError

from structurelab_rc.cli import main
from structurelab_rc.domain.status import Status
from structurelab_rc.domain.validation import validate_project
from structurelab_rc.engine import import_etabs_footings, run_project
from structurelab_rc.io.etabs.combinations import Combination
from structurelab_rc.io.etabs.footings import build_footing_project
from structurelab_rc.io.etabs.importer import EtabsImportError
from structurelab_rc.io.etabs.xlsx import Table
from structurelab_rc.model.footing import Footing, Soil
from structurelab_rc.model.layout import public
from structurelab_rc.model.project import Project
from structurelab_rc.model.template import EtabsFootingTemplate, LoadFactors
from structurelab_rc.setup import load_engine

EXAMPLES = Path(__file__).parent.parent / "examples"
SERVICE = frozen("etabs", "zapatas", "Joint Reactions - Servicio.xlsx")
FACTORED = frozen("etabs", "zapatas", "Joint Reactions - Ultimas.xlsx")
TEMPLATE = frozen("nsr_10", "zapatas", "zapata_centrica_etabs.json")
HEADERS = ("Story", "Label", "Unique Name", "Output Case", "Case Type", "Step Type", "FX", "FY", "FZ", "MX", "MY", "MZ")
UNITS = {"FX": "kN", "FY": "kN", "FZ": "kN", "MX": "kN-m", "MY": "kN-m", "MZ": "kN-m"}
CONCRETE = {"fc": 28.0, "type": "normalweight", "unit_weight_kNm3": 24.0}
STEEL = {"fy": 420.0, "fyt": 420.0, "coating": "uncoated"}
SOIL = {"allowable_pressure_kPa": 200.0, "min_contact_fraction": 0.6,
        "unit_weight_fill_kNm3": 18.0,
        "friction_coefficient": 0.45, "adhesion_kPa": 0.0, "passive_coefficient": 3.0,
        "cohesion_kPa": 0.0, "passive_factor": 0.5, "sliding_safety_factor": 1.5,
        "sliding_safety_factor_seismic": 1.1, "overturning_safety_factor": 2.0,
        "overturning_safety_factor_seismic": 1.5}
MAT = {"first": "x", "x": {"designation": "#5", "spacing": 150.0, "end": "straight"}, "y": {"designation": "#5",
    "spacing": 200.0, "end": "straight"}}


def _footing(**changes: Any) -> dict[str, Any]:
    data: dict[str, Any] = {
        "id": "Z1", "quantity": 1, "lx": 3000.0, "ly": 2000.0, "h": 600.0, "cover": 75.0, "fill_height": 1000.0, "pedestal_height": 500.0,
        "surcharge_dead_kNm2": 2.0, "surcharge_live_kNm2": 5.0,
        "column": {"cx": 400.0, "cy": 500.0, "offset_x": 0.0, "offset_y": 0.0}, "bottom": MAT, "top": None,
        "loads": [{"case": "D+L", "kind": "service", "dead_factor": 1.0, "live_factor": 1.0, "P_kN": 1000.0, "Vx_kN": 0.0,
                   "Vy_kN": 0.0, "Mx_kNm": 0.0, "My_kNm": 0.0},
                  {"case": "1.2D+1.6L", "kind": "factored", "dead_factor": 1.2, "live_factor": 1.6, "P_kN": 1400.0,
                   "Vx_kN": 10.0, "Vy_kN": -5.0, "Mx_kNm": 20.0, "My_kNm": -30.0}],
    }
    data.update(changes)
    return data


def _project(**footing_changes: Any) -> dict[str, Any]:
    return {"description": "zapata", "profile": "nsr-10", "seismic": {"level": "DES", "justification": "ejemplo"},
            "concrete": CONCRETE, "reinforcement_steel": STEEL, "soil": SOIL,
            "footings": [_footing(**footing_changes)]}


def test_units_and_derived_properties() -> None:
    project = Project.model_validate(_project())
    footing, soil = project.footings[0], project.soil
    assert soil is not None
    assert soil.allowable_pressure == pytest.approx(0.2)  # MPa
    assert soil.unit_weight_concrete == pytest.approx(24e-6)  # N/mm³
    factored = footing.loads[1]
    assert (factored.p, factored.vx, factored.mx) == (1.4e6, 1e4, 2e7)
    assert footing.area == 6e6
    assert footing.inertia_x == pytest.approx(3000 * 2000**3 / 12)
    assert footing.inertia_y == pytest.approx(2000 * 3000**3 / 12)
    assert footing.modulus_x == pytest.approx(3000 * 2000**2 / 6)
    assert footing.kern == (500.0, pytest.approx(2000 / 6))
    weight, pedestal, fill = footing.weights(soil)
    assert weight == pytest.approx(24e-6 * 6e6 * 600)  # 86.4 kN
    assert pedestal == pytest.approx(24e-6 * 400 * 500 * 500)  # 2.4 kN
    assert fill == pytest.approx(18e-6 * (6e6 - 2e5) * 1000)  # 104.4 kN
    assert footing.surcharge_dead == pytest.approx(2e-3)  # kN/m² → N/mm²
    assert footing.surcharges() == (pytest.approx(2e-3 * 5.8e6), pytest.approx(5e-3 * 5.8e6))  # 11.6 y 29 kN


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"column": {"cx": 400.0, "cy": 500.0, "offset_x": 1400.0, "offset_y": 0.0}}, "se sale de la base"),
        ({"cover": 300.0}, "recubrimiento"),
        ({"loads": [{"case": "C", "kind": "factored", "dead_factor": 1.2, "P_kN": 1.0, "Vx_kN": 0, "Vy_kN": 0, "Mx_kNm": 0,
                     "My_kNm": 0}]}, "live_factor"),
        ({"loads": [{"case": "C", "kind": "service", "live_factor": 1.0, "P_kN": 1.0, "Vx_kN": 0, "Vy_kN": 0, "Mx_kNm": 0,
                     "My_kNm": 0}]}, "dead_factor"),
        ({"surcharge_live_kNm2": -1.0}, "surcharge_live"),
    ],
    ids=["columna-fuera", "recubrimiento", "sin-factor-vivo", "sin-factor-muerto", "sobrecarga-negativa"],
)
def test_invalid_footings(changes: dict[str, Any], message: str) -> None:
    with pytest.raises(ValidationError, match=message):
        Footing.model_validate(_footing(**changes))


def test_footings_require_soil() -> None:
    data = _project()
    del data["soil"]
    with pytest.raises(ValidationError, match="soil"):
        Project.model_validate(data)


def test_soil_has_no_defaults() -> None:
    with pytest.raises(ValidationError):
        Soil.model_validate({key: value for key, value in SOIL.items() if key != "min_contact_fraction"})


@pytest.mark.parametrize(
    ("changes", "message"),
    [({"bottom": {**MAT, "x": {"designation": "#99", "spacing": 150.0, "end": "straight"}}}, "no esta en el catalogo"),
     ({"bottom": {**MAT, "y": {"designation": "#5", "spacing": 10.0, "end": "straight"}}}, "espacio libre"),
     ({"h": 200.0, "cover": 75.0, "top": MAT}, "no caben")],
    ids=["catalogo", "separacion", "espesor"],
)
def test_domain_validation(changes: dict[str, Any], message: str) -> None:
    check = validate_project(Project.model_validate(_project(**changes)), load_engine().bars)
    assert check.status is Status.FAIL
    assert any(message in error.message for error in check.errors)


def test_missing_dowels_are_incomplete(tmp_path: Path) -> None:
    """Sin pasadores declarados, su verificación es INCOMPLETE: no se suponen (D-059)."""
    path = tmp_path / "zapata.json"
    path.write_text(json.dumps(_project()), encoding="utf-8")
    _, checks = run_project(path)
    assert checks[0].status is Status.PASS
    dowels = [check for check in checks if check.name == "Pasadores: area minima"]
    assert [(check.member, check.status) for check in dowels] == [("Z1", Status.INCOMPLETE)]


def _row(case: str, step: str, forces: tuple[float, float, float, float, float]) -> dict[str, str]:
    """Fila de reacciones con FX, FY, FZ, MX y MY (MZ = 0) para el nudo 10."""
    values = (*forces, 0.0)
    return {"Story": "Base", "Label": "7", "Unique Name": "10", "Output Case": case, "Case Type": "Combination",
            "Step Type": step, **{name: str(value) for name, value in zip(HEADERS[6:], values, strict=True)}}


def _combos(**given: tuple[str, float, float]) -> dict[str, Combination]:
    """Combinaciones del Excel de combinaciones (D-137): nombre -> (tipo, factor D, factor L)."""
    return {name: Combination(name, kind, LoadFactors(dead=dead, live=live)) for name, (kind, dead, live) in given.items()}


COMBOS = _combos(S1=("service", 1.0, 1.0), U1=("factored", 1.2, 1.6), U2=("factored", 0.9, 0.0))
COMBINED = _combos(S1=("service", 1.0, 1.0), U1=("factored", 1.2, 1.6))  # las de las zapatas combinadas de prueba


def _template(**changes: Any) -> EtabsFootingTemplate:
    footing = {key: value for key, value in _footing().items() if key not in {"id", "loads"}}
    data = {"description": "t", "profile": "nsr-10", "seismic": {"level": "DES", "justification": "ejemplo"},
            "concrete": CONCRETE, "reinforcement_steel": STEEL, "soil": SOIL,
            "footings": [{"id": "Z1", **footing, "column": {**footing["column"], "etabs_unique_names": ["10"]}}]}
    data.update(changes)
    return EtabsFootingTemplate.model_validate(data)


def test_reactions_become_actions_on_the_footing() -> None:
    """La reacción del apoyo actúa sobre la estructura; sobre la zapata va la opuesta, salvo P = FZ (compresión)."""
    service = Table(HEADERS, UNITS, (_row("S1", "", (10.0, -20.0, 500.0, 30.0, -40.0)),))
    factored = Table(HEADERS, UNITS, (_row("U1", "Max", (1.0, 2.0, 700.0, 3.0, 4.0)), _row("U1", "Min", (-1.0, -2.0, 600.0, -3.0, -4.0)),
                                      _row("U2", "", (0.0, 0.0, -50.0, 0.0, 0.0))))

    project, summary = build_footing_project(_template(), (service, factored), COMBOS)

    footing = project["footings"][0]
    assert footing["id"] == "Z1-10"  # D-182: el tipo y el Unique Name del nudo (su Label es 7)
    loads = {load["case"]: load for load in footing["loads"]}
    assert loads["S1"] == {"case": "S1", "kind": "service", "dead_factor": 1.0, "live_factor": 1.0, "seismic": False, "P_kN": 500.0,
                           "Vx_kN": -10.0, "Vy_kN": 20.0, "Mx_kNm": -30.0, "My_kNm": 40.0}
    assert (loads["U1 (Max)"]["dead_factor"], loads["U1 (Max)"]["live_factor"]) == (1.2, 1.6)
    assert footing["surcharge_live_kNm2"] == 5.0
    assert loads["U1 (Min)"]["P_kN"] == 600.0
    assert (loads["U2"]["dead_factor"], loads["U2"]["live_factor"]) == (0.9, 0.0)
    assert loads["U2"]["P_kN"] == -50.0  # tracción en el apoyo: se resolverá como FAIL en V3D (D-054)
    assert summary.service_cases == ("S1",)
    assert summary.factored_cases == ("U1 (Max)", "U1 (Min)", "U2")
    Project.model_validate(project)


def test_listed_combination_missing_and_joint_are_reported() -> None:
    """D-137: una combinación del Excel de combinaciones que no está en la tabla de su tipo es un error, como un nudo sin
    combinaciones."""
    service = Table(HEADERS, UNITS, (_row("S1", "", (0.0, 0.0, 500.0, 0.0, 0.0)),))
    factored = Table(HEADERS, UNITS, (_row("U1", "", (0.0, 0.0, 700.0, 0.0, 0.0)),))
    base = _template().footings[0].model_dump(mode="json")
    template = _template(footings=[{**base, "column": {**base["column"], "etabs_unique_names": ["10", "99"]}}])

    with pytest.raises(EtabsImportError) as raised:
        build_footing_project(template, (service, factored), COMBOS)

    messages = " | ".join(error.message for error in raised.value.errors)
    assert "'U2' del Excel de combinaciones (cargas mayoradas) no aparece en la tabla de cargas mayoradas" in messages
    assert "'99' no tiene combinaciones en la tabla de servicio" in messages


def test_unlisted_and_other_kind_combinations_are_ignored() -> None:
    """D-137: las combinaciones de las tablas que no están en el Excel de combinaciones (o que están con otro tipo) no
    entran y el resumen las nombra; ya no son un error."""
    service = Table(HEADERS, UNITS, (_row("S1", "", (0.0, 0.0, 500.0, 0.0, 0.0)), _row("U1", "", (0.0, 0.0, 9.0, 0.0, 0.0))))
    factored = Table(HEADERS, UNITS, (_row("U1", "", (0.0, 0.0, 700.0, 0.0, 0.0)), _row("U3", "", (0.0, 0.0, 800.0, 0.0, 0.0)),
                                      _row("ENV", "", (0.0, 0.0, 900.0, 0.0, 0.0))))

    project, summary = build_footing_project(_template(), (service, factored), _combos(S1=("service", 1.0, 1.0),
                                                                                         U1=("factored", 1.2, 1.6)))

    assert {(load["kind"], load["case"]) for load in project["footings"][0]["loads"]} == {("service", "S1"), ("factored", "U1")}
    assert summary.ignored_combinations == ("ENV", "U3")  # U1 de la tabla de servicio no se lee, pero U1 sí se usa


def test_wrong_units_are_rejected() -> None:
    table = Table(HEADERS, {**UNITS, "FZ": "kip"}, ())
    with pytest.raises(EtabsImportError, match="FZ"):
        build_footing_project(_template(), (table, table), COMBOS)


def test_example_workbooks_import(tmp_path: Path) -> None:
    project, summary, check = import_etabs_footings(SERVICE, FACTORED, TEMPLATE)

    assert check.status is Status.PASS
    assert project is not None and summary is not None
    assert summary.footings == 57  # nudos de la plantilla presentes en los Excel (73 nudos; 16 sin tipo de zapata)
    assert len(summary.service_cases) == 9  # 1 sin envolvente + 4 con Max y Min
    assert len(summary.factored_cases) == 10  # 2 sin envolvente + 4 con Max y Min
    assert all(len(footing["loads"]) == 19 for footing in project["footings"])

    output = tmp_path / "zapatas.json"
    code = main(["import-etabs-footings", str(SERVICE), str(FACTORED), str(TEMPLATE), "--output", str(output)])
    assert code == 0
    assert json.loads(output.read_text(encoding="utf-8")) == project


# --- V3K: zapatas combinadas desde los Excel de ETABS (D-084) ---------------------------------------------------------

def _joint_row(unique: str, case: str, forces: tuple[float, float, float, float, float]) -> dict[str, str]:
    values = (*forces, 0.0)
    return {"Story": "Base", "Label": f"L{unique}", "Unique Name": unique, "Output Case": case, "Case Type": "Combination",
            "Step Type": "", **{name: str(value) for name, value in zip(HEADERS[6:], values, strict=True)}}


def _json_load(case: str, kind: str, p: float) -> dict[str, Any]:
    dead, live = (1.0, 1.0) if kind == "service" else (1.2, 1.6)
    return {"case": case, "kind": kind, "dead_factor": dead, "live_factor": live, "P_kN": p, "Vx_kN": 0.0, "Vy_kN": 0.0,
            "Mx_kNm": 0.0, "My_kNm": 0.0}


def _combined_template(source: dict[str, str], loads: dict[str, list[dict[str, Any]]] | None = None,
                       principal: str = "x") -> EtabsFootingTemplate:
    """Plantilla con una zapata combinada; con principal "y", la misma zapata con la viga en la Y global, escrita en ejes
    globales (ly a lo largo de la viga y columnas a distintas y, D-094)."""
    loads = loads or {}
    mat = {"first": "x", "x": {"designation": "#6", "spacing": 150.0, "end": "straight"}, "y": {"designation": "#5",
        "spacing": 150.0, "end": "straight"}}
    along = "x" if principal == "x" else "y"
    columns = [{"id": name, "etabs_unique_name": unique, "cx": 450.0, "cy": 450.0, "x": 0.0, "y": 0.0, along: position,
                "loads": loads.get(name, [])} for name, unique, position in (("C1", "10", -2000.0), ("C2", "11", 2000.0))]
    lx, ly = (6000.0, 2000.0) if principal == "x" else (2000.0, 6000.0)
    combined = {"id": "ZC", "quantity": 1, "min_steel_exception": False,
                "lx": lx, "ly": ly, "h": 700.0, "cover": 75.0, "fill_height": 1000.0, "pedestal_height": 0.0,
                "surcharge_dead_kNm2": 2.0, "surcharge_live_kNm2": 5.0, "loads_source": source, "columns": columns, "bottom": mat,
                "principal_direction": principal}
    data = {"description": "t", "profile": "nsr-10", "seismic": {"level": "DES", "justification": "ejemplo"},
            "concrete": CONCRETE, "reinforcement_steel": STEEL, "soil": SOIL,
            "combined_footings": [combined]}
    return EtabsFootingTemplate.model_validate(data)


SERVICE_ROWS = Table(HEADERS, UNITS, (_joint_row("10", "S1", (10.0, -20.0, 500.0, 30.0, -40.0)),
                                      _joint_row("11", "S1", (0.0, 0.0, 800.0, 0.0, 0.0))))
FACTORED_ROWS = Table(HEADERS, UNITS, (_joint_row("10", "U1", (1.0, 2.0, 700.0, 3.0, 4.0)),
                                       _joint_row("11", "U1", (0.0, 0.0, 1100.0, 0.0, 0.0))))


def test_combined_footing_takes_both_kinds_from_etabs() -> None:
    """Cada columna recibe las reacciones de su nudo, con el signo de la acción sobre la zapata (P = FZ, el resto opuesto)."""
    project, summary = build_footing_project(_combined_template({"service": "etabs", "factored": "etabs"}), (SERVICE_ROWS, FACTORED_ROWS),
                                             COMBINED)
    footing = project["combined_footings"][0]
    assert "footings" not in project and "loads_source" not in footing
    c1, c2 = footing["columns"]
    assert "etabs_unique_name" not in c1
    assert {load["case"]: load["P_kN"] for load in c1["loads"]} == {"S1": 500.0, "U1": 700.0}
    assert {load["case"]: load["P_kN"] for load in c2["loads"]} == {"S1": 800.0, "U1": 1100.0}
    service = next(load for load in c1["loads"] if load["case"] == "S1")
    assert (service["Vx_kN"], service["Vy_kN"], service["Mx_kNm"], service["My_kNm"]) == (-10.0, 20.0, -30.0, 40.0)
    assert (summary.footings, summary.service_cases, summary.factored_cases) == (1, ("S1",), ("U1",))
    assert validate_project(Project.model_validate(project), load_engine().bars).status is Status.PASS


def test_principal_direction_y_keeps_the_etabs_forces_and_rotates_them_on_load() -> None:
    """D-094: con la viga en la Y global, la plantilla se escribe en ejes globales y el proyecto conserva la geometría y
    las fuerzas de ETABS tal cual; el modelo las rota a los ejes de la viga al cargar: lx' = ly, columnas x' = y,
    y' = −x, y cargas Vx' = Vy, Vy' = −Vx, Mx' = My, My' = −Mx."""
    template = _combined_template({"service": "etabs", "factored": "etabs"}, principal="y")
    project, _ = build_footing_project(template, (SERVICE_ROWS, FACTORED_ROWS), COMBINED)
    data = project["combined_footings"][0]
    assert (data["principal_direction"], data["lx"], data["ly"], data["columns"][0]["y"]) == ("y", 2000.0, 6000.0, -2000.0)
    service = next(load for load in data["columns"][0]["loads"] if load["case"] == "S1")
    assert (service["Vx_kN"], service["Vy_kN"], service["Mx_kNm"], service["My_kNm"]) == (-10.0, 20.0, -30.0, 40.0)
    footing = Project.model_validate(project).combined_footings[0]
    assert (footing.lx, footing.ly, footing.columns[0].x, footing.columns[0].y) == (6000.0, 2000.0, -2000.0, 0.0)
    loaded = next(load for load in footing.columns[0].loads if load.case == "S1")
    assert (loaded.p, loaded.vx, loaded.vy, loaded.mx, loaded.my) == (500e3, 20e3, 10e3, 40e6, 30e6)


@pytest.mark.parametrize(("source", "tables", "json_kind"), [
    ({"service": "etabs", "factored": "json"}, (SERVICE_ROWS, None), "factored"),
    ({"service": "json", "factored": "etabs"}, (None, FACTORED_ROWS), "service"),
])
def test_combined_footing_mixes_etabs_and_template_loads(source: dict[str, str], tables: tuple[Table | None, Table | None],
                                                         json_kind: str) -> None:
    """Un tipo de carga sale del Excel y el otro de la plantilla; el Excel que no se usa puede omitirse."""
    loads = {name: [_json_load("J1", json_kind, p)] for name, p in (("C1", 600.0), ("C2", 900.0))}
    project, _ = build_footing_project(_combined_template(source, loads), tables, COMBINED)
    c1, c2 = project["combined_footings"][0]["columns"]
    assert {load["kind"] for load in c1["loads"]} == {"service", "factored"}
    assert next(load["P_kN"] for load in c2["loads"] if load["case"] == "J1") == 900.0
    Project.model_validate(project)


def test_combined_footing_needs_the_excel_it_uses_and_its_joints() -> None:
    with pytest.raises(EtabsImportError, match="Falta el Excel de cargas mayoradas"):
        build_footing_project(_combined_template({"service": "etabs", "factored": "etabs"}), (SERVICE_ROWS, None), COMBINED)
    lonely = Table(HEADERS, UNITS, (_joint_row("10", "S1", (0.0, 0.0, 500.0, 0.0, 0.0)),))
    loads = {name: [_json_load("J1", "factored", 600.0)] for name in ("C1", "C2")}
    with pytest.raises(EtabsImportError, match="'11' no tiene combinaciones en la tabla de servicio"):
        build_footing_project(_combined_template({"service": "etabs", "factored": "json"}, loads), (lonely, None), COMBINED)


@pytest.mark.parametrize(("source", "loads", "message"), [
    ({"service": "etabs", "factored": "json"}, {}, "no trae casos 'factored'"),
    ({"service": "etabs", "factored": "etabs"}, {"C1": [_json_load("S9", "service", 1.0)]}, "trae casos 'service'"),
])
def test_combined_template_sources_are_validated(source: dict[str, str], loads: dict[str, list[dict[str, Any]]], message: str) -> None:
    with pytest.raises(ValidationError, match=message):
        _combined_template(source, loads)


def test_cli_omits_an_excel_with_a_dash(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    template = tmp_path / "plantilla.json"
    loads = {name: [_json_load("J1", "factored", 600.0)] for name in ("C1", "C2")}
    template.write_text(json.dumps(public(_combined_template({"service": "etabs", "factored": "json"}, loads).model_dump(mode="json"))),
                        encoding="utf-8")
    output = tmp_path / "proyecto.json"
    combinations = frozen("etabs", "zapatas", "Combinaciones.xlsx")  # sin etabs_files, el explícito (D-137)
    assert main(["import-etabs-footings", str(SERVICE), "-", str(template), "--output", str(output),
                 "--combinations", str(combinations)]) == 1  # nudos 10 y 11 no existen
    assert "no tiene combinaciones" in capsys.readouterr().out


def test_example_combined_template_imports() -> None:
    """La plantilla de ejemplo de zapatas combinadas (D-084): ZC-A con todo desde ETABS y ZC-B con las mayoradas escritas."""
    template = frozen("nsr_10", "zapatas", "zapata_combinada_etabs.json")
    project, summary, check = import_etabs_footings(SERVICE, FACTORED, template)
    assert check.status is Status.PASS
    assert project is not None and summary is not None
    first, second = project["combined_footings"]
    assert summary.footings == 2 and "footings" not in project
    assert all(len(column["loads"]) == 19 for column in first["columns"])  # 9 de servicio y 10 mayorados de ETABS
    assert all(len(column["loads"]) == 11 for column in second["columns"])  # 9 de servicio de ETABS y 2 escritos


def test_isolated_unique_names_go_in_the_column() -> None:
    """D-168: en la plantilla de zapatas aisladas los Unique Name van en column.etabs_unique_names, como en la combinada;
    la lista al nivel de la zapata se rechaza diciendo dónde va."""
    assert _template().footings[0].column.etabs_unique_names == ("10",)
    footing = {key: value for key, value in _footing().items() if key not in {"id", "loads"}}
    with pytest.raises(ValidationError, match="column.etabs_unique_names"):
        _template(footings=[{"id": "Z1", "etabs_unique_names": ["10"], **footing}])
