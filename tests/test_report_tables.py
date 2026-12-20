"""Las tablas clave de la memoria en texto contra el resultado y la entrada (D-080, D-102, D-104): el índice DCR de cada
elemento da, por verificación, la ubicación que gobierna (el estado más severo y luego la mayor razón) con su DCR y su
resultado; los materiales son los declarados; y las tablas propias de cada elemento (reacciones de los pilotes,
resultante y presiones del muro por caso de servicio, nudos, barras y apoyos del modelo de bielas y tirantes) tienen los
valores del resultado. Complementa la huella, que solo dice que algo cambió (auditoría del 2026-12-02, problema 4)."""

import json
import re
import unicodedata
from pathlib import Path
from typing import Any

import pytest
from frozen_examples import frozen

from structurelab_rc.engine import report_file

ELEMENTS = {"zapatas": "footings", "cabezales": "pile_caps", "muros": "retaining_walls", "vigas": "members", "stm": "stm_regions"}
EXAMPLES = [("nsr_10", "zapatas", "zapata_centrica.json"), ("aci_318_25", "zapatas", "zapata_centrica.json"),
            ("aci_318_25", "cabezales", "cabezal_pilotes.json"), ("nsr_10", "cabezales", "cabezal_tres_pilotes.json"),
            ("aci_318_25", "muros", "muro_voladizo.json"), ("nsr_10", "muros", "muro_sobrecarga.json"),
            ("aci_318_25", "vigas", "viga_rectangular.json"), ("nsr_10", "stm", "viga_gran_altura.json")]
STATUS = {"PASS": "CUMPLE", "FAIL": "NO CUMPLE", "INCOMPLETE": "INCOMPLETO", "BLOCKED": "BLOQUEADO"}
SEVERITY = {"PASS": 0, "BLOCKED": 1, "INCOMPLETE": 2, "FAIL": 3}  # domain/status.py: FAIL > INCOMPLETE > BLOCKED > PASS


def _plain(text: str) -> str:
    """Sin tildes ni mayúsculas: la memoria glosa los nombres de las verificaciones con tildes (reporting/glossary.py)."""
    return "".join(c for c in unicodedata.normalize("NFD", text) if unicodedata.category(c) != "Mn").lower()


def tables(text: str, first: str) -> list[list[dict[str, str]]]:
    """Las tablas de ancho fijo de la memoria cuyo encabezado empieza por first: el encabezado, la línea de guiones que
    marca las columnas y las filas hasta una línea en blanco o que no es fila."""
    lines = text.splitlines()
    found = []
    for index, line in enumerate(lines[:-1]):
        rule = lines[index + 1]
        if not line.startswith(first) or not rule.startswith("-") or set(rule) - {"-", " "}:
            continue
        starts = [match.start() for match in re.finditer(r"-+", rule)]
        bounds = [*zip(starts, [*starts[1:], None], strict=True)]

        def cells(row: str, bounds: list[tuple[int, int | None]] = bounds) -> list[str]:
            return [row[start:end].strip() for start, end in bounds]

        header = cells(line)
        rows = []
        for position in range(index + 2, len(lines)):
            row, after = lines[position], lines[position + 1] if position + 1 < len(lines) else ""
            if not row.strip() or row.startswith(("-", "#", "[")) or after.startswith("--"):  # o el encabezado de otra tabla
                break
            rows.append(dict(zip(header, cells(row), strict=True)))
        found.append(rows)
    return found


def _report(profile: str, element: str, name: str, folder: Path) -> tuple[dict[str, Any], dict[str, Any], str]:
    path = frozen(profile, element, name)
    report_file(path, folder)
    result = json.loads((folder / "resultado.json").read_text(encoding="utf-8"))
    (own,) = result[ELEMENTS[element]]
    return json.loads(path.read_text(encoding="utf-8")), own, (folder / "memoria.txt").read_text(encoding="utf-8")


@pytest.fixture(scope="module", params=EXAMPLES, ids=[f"{profile}-{name}" for profile, _, name in EXAMPLES])
def reported(request: pytest.FixtureRequest, tmp_path_factory: pytest.TempPathFactory) -> tuple[dict[str, Any], dict[str, Any], str]:
    profile, element, name = request.param
    return _report(profile, element, name, tmp_path_factory.mktemp("memoria"))


def _checks(own: dict[str, Any]) -> list[dict[str, Any]]:
    """Las verificaciones de un elemento; las de una viga van por estación, con el caso de la estación."""
    if "stations" in own:
        return [{**check, "case": station["case"]} for station in own["stations"] for check in station["checks"]]
    return list(own["checks"])


def test_the_dcr_index_gives_the_governing_location_of_each_check(reported: tuple[dict[str, Any], dict[str, Any], str]) -> None:
    """La zapata combinada y la T invertida nombran sus filas con la dirección y el signo (D-119): las cubre
    test_reporting."""
    _, own, text = reported
    checks = _checks(own)
    (rows,) = tables(text.split("Índices DCR")[1], "Revisión")
    assert rows
    for row in rows:
        named = [check for check in checks if _plain(check["name"]) == _plain(row["Revisión"])]
        assert named, row["Revisión"]
        top = max(named, key=lambda check: (SEVERITY[check["status"]], check["ratio"] if check["ratio"] is not None else -1.0))
        assert row["DCR"] == ("–" if top["ratio"] is None else f"{top['ratio']:.3f}"), row["Revisión"]
        assert row["Resultado"] == STATUS[top["status"]], row["Revisión"]
        if top.get("case"):
            assert top["case"] in row["Ubicación gobernante"], row["Revisión"]
    shown = {_plain(row["Revisión"]) for row in rows}
    requirements = _plain(text.split("Revisión de requerimientos técnicos")[-1].split("\n## ")[0])
    for check in checks:  # una verificación que no cumple está en el índice o en el capítulo de requisitos
        if check["status"] == "FAIL":
            assert _plain(check["name"]) in shown or _plain(check["name"]).split(" (")[0] in requirements, check["name"]


def test_the_materials_are_the_declared_ones(reported: tuple[dict[str, Any], dict[str, Any], str]) -> None:
    data, _, text = reported
    (rows,) = tables(text, "Propiedad  ")[:1]
    values = {row["Propiedad"]: row["Valor"] for row in rows}
    concrete = data.get("concrete") or data["materials"]
    steel = data.get("reinforcement_steel") or data["materials"]
    assert values["Resistencia especificada del concreto (f'c)"] == f"{concrete['fc']:.2f}"
    assert values["Esfuerzo de fluencia del refuerzo longitudinal (fy)"] == f"{steel['fy']:.2f}"


@pytest.mark.parametrize(("profile", "name"), [("aci_318_25", "cabezal_pilotes.json"), ("nsr_10", "cabezal_dos_columnas.json")])
def test_the_pile_reactions_table(profile: str, name: str, tmp_path: Path) -> None:
    """Una fila por caso, de servicio y mayorado, con N y la reacción de cada pilote (y ±ΔR entre paréntesis si la hay)."""
    _, cap, text = _report(profile, "cabezales", name, tmp_path)
    (rows,) = tables(text.split("### Reacciones de los pilotes")[1], "Caso")
    assert [row["Caso"] for row in rows] == [reaction["case"] for reaction in cap["reactions"]]
    for row, reaction in zip(rows, cap["reactions"], strict=True):
        assert row["Tipo"] == {"service": "servicio", "factored": "mayorado"}[reaction["kind"]]
        assert row["N (kN)"] == f"{reaction['N [kN]']:.1f}"
        for pile, value in reaction["R [kN]"].items():
            delta = reaction["delta R [kN]"][pile]
            assert row[pile].split(" ")[0] == f"{value:.1f}", (reaction["case"], pile)
            assert row[pile].removeprefix(f"{value:.1f}").strip() == (f"(±{delta:.1f})" if delta else ""), (reaction["case"], pile)


@pytest.mark.parametrize(("profile", "name"), [("aci_318_25", "muro_voladizo.json"), ("nsr_10", "muro_llave.json")])
def test_the_wall_service_table(profile: str, name: str, tmp_path: Path) -> None:
    """Por caso de servicio, la resultante y las presiones de la verificación de la presión admisible."""
    _, wall, text = _report(profile, "muros", name, tmp_path)
    (rows,) = tables(text.split("Resultante, presiones y factores de seguridad por caso de servicio")[1], "Caso")
    bearing = {check["case"]: check["values"] for check in wall["checks"] if check["name"] == "Presion admisible del suelo"}
    assert [row["Caso"] for row in rows] == list(bearing)
    for row in rows:
        values = bearing[row["Caso"]]
        assert row["N (kN)"] == f"{values['N [kN]']:.1f}"
        assert row["e (mm)"] == f"{values['e [mm]']:.0f}"
        assert row["q puntera (kPa)"] == f"{values['q puntera [kPa]']:.1f}"
        assert row["q talón (kPa)"] == f"{values['q talon [kPa]']:.1f}"


@pytest.mark.parametrize(("profile", "name"), [("aci_318_25", "viga_gran_altura.json"), ("nsr_10", "viga_combinaciones.json")])
def test_the_strut_and_tie_model_tables(profile: str, name: str, tmp_path: Path) -> None:
    """Los nudos con sus coordenadas, las barras con sus nudos, su tipo y su fuerza en cada combinación, y las reacciones
    de los apoyos, como el resultado."""
    _, region, text = _report(profile, "stm", name, tmp_path)
    model = re.split(r"^## \d+\. Modelo de bielas y tirantes$", text, flags=re.M)[1].split("\n## ")[0]
    (nodes,) = tables(model, "Nudo  ")
    assert [(row["x (mm)"], row["y (mm)"]) for row in nodes] == [(f"{node['x [mm]']:.0f}", f"{node['y [mm]']:.0f}")
                                                                 for node in region["nodes"]]
    (bars,) = tables(model, "Barra  ")
    combinations = [column for column in bars[0] if column.endswith("(kN)")]
    assert len(bars) == len(region["members"])
    for row, member in zip(bars, region["members"], strict=True):
        assert row["Nudos"] == "–".join(str(node) for node in member["nodes"])
        assert row["Tipo"] in {"tie": ("tirante",), "strut": ("biela",)}.get(member["kind"], (row["Tipo"],))
        assert [row[column] for column in combinations] == [f"{force:.1f}" for force in member["forces [kN]"]]
    (supports,) = tables(model, "Apoyo  ")
    assert [(row["Apoyo"], row["Combinación"], row["Rx (kN)"], row["Ry (kN)"]) for row in supports] == [
        (reaction["support"], reaction["combination"], f"{reaction['R [kN]'][0]:.1f}", f"{reaction['R [kN]'][1]:.1f}")
        for reaction in region["reactions"]]
