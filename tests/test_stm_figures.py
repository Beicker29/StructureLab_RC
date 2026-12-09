"""Figuras SVG del modelo de bielas y tirantes (fase F6b, D-195): una por combinación y, con más de una, la envolvente;
contorno real, placas, bielas en azul y tirantes en rojo con grosor proporcional a |F|, nudos y barras numerados
(«B3 · 242»), marcas de FAIL, escala y leyenda. El SVG no entra en la huella (es función pura de resultado.json): su
determinismo se prueba aquí."""

import json
import re
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any

import pytest
from stm_cases import deep_beam

from structurelab_rc.engine import report_file
from structurelab_rc.reporting.figures import STM_MAX_WIDTH, STM_MIN_WIDTH, STRUT_COLOR, TIE_COLOR, stm_aspect, stm_figures, stm_svg

TWO = [{"id": "U1", "factors": {"D": 1.2, "L": 1.6}}, {"id": "U2", "factors": {"D": 1.4}}]
NS = "{http://www.w3.org/2000/svg}"


def _report(folder: Path, **changes: Any) -> tuple[dict[str, Any], Path]:
    folder.mkdir(parents=True, exist_ok=True)
    source = folder / "viga.json"
    source.write_text(json.dumps(deep_beam("aci-318-25", **changes)), encoding="utf-8")
    out = folder / "salida"
    report_file(source, out)
    return json.loads((out / "resultado.json").read_text(encoding="utf-8")), out


@pytest.fixture(scope="module")
def one(tmp_path_factory: pytest.TempPathFactory) -> tuple[dict[str, Any], Path]:
    return _report(tmp_path_factory.mktemp("una"))


@pytest.fixture(scope="module")
def two(tmp_path_factory: pytest.TempPathFactory) -> tuple[dict[str, Any], Path]:
    return _report(tmp_path_factory.mktemp("dos"), combinations=TWO)


def _by_class(root: ET.Element, name: str) -> list[ET.Element]:
    return [element for element in root.iter() if name in (element.get("class") or "").split()]


def test_one_figure_per_combination_and_the_envelope_only_with_several(one: tuple, two: tuple, tmp_path: Path) -> None:
    single = stm_figures(one[0], tmp_path / "a")["VGA1"]
    assert [path.name for path in single] == ["stm_VGA1_01_U1.svg"]
    several = stm_figures(two[0], tmp_path / "b")["VGA1"]
    assert [path.name for path in several] == ["stm_VGA1_envolvente.svg", "stm_VGA1_01_U1.svg", "stm_VGA1_02_U2.svg"]
    assert all(path.is_file() for path in several)


def test_the_figure_draws_the_model(one: tuple) -> None:
    region = one[0]["stm_regions"][0]
    root = ET.fromstring(stm_svg(region, "U1"))
    assert _by_class(root, "outline")
    lines = {kind: _by_class(root, kind) for kind in ("strut", "tie")}
    assert len(lines["strut"]) == sum(member["kind"] == "strut" for member in region["members"])
    assert len(lines["tie"]) == sum(member["kind"] == "tie" for member in region["members"])
    assert all(line.get("stroke") == STRUT_COLOR for line in lines["strut"])
    assert all(line.get("stroke") == TIE_COLOR for line in lines["tie"])
    assert len(_by_class(root, "node")) == len(region["nodes"])
    assert len(_by_class(root, "plate")) == len(region["plates"])
    texts = " ".join("".join(element.itertext()) for element in root.iter(f"{NS}text"))
    for node in region["nodes"]:
        assert re.search(rf"(^|\s){node['node']}(\s|$)", texts)
    for member in region["members"]:  # rótulo de cada barra: número y fuerza (ajuste del usuario)
        force = abs(member["forces [kN]"][0])
        shown = f"{force:.0f}" if force >= 10 else f"{force:.1f}"  # noqa: PLR2004
        assert f"B{member['bar']} · {shown}" in texts, member["bar"]
    assert "mm" in texts and "Grosor" in texts  # escala y leyenda


def test_line_width_is_proportional_to_the_force(two: tuple) -> None:
    region = two[0]["stm_regions"][0]
    largest = max(abs(force) for member in region["members"] for force in member["forces [kN]"])
    root = ET.fromstring(stm_svg(region, "U2"))
    widths = {int(line.get("data-bar", "-1")): float(line.get("stroke-width", "0")) for kind in ("strut", "tie")
              for line in _by_class(root, kind)}
    for member in region["members"]:
        force = abs(member["forces [kN]"][1])
        expected = STM_MIN_WIDTH + (STM_MAX_WIDTH - STM_MIN_WIDTH) * force / largest
        assert widths[member["bar"]] == pytest.approx(expected, abs=0.01)
    envelope = ET.fromstring(stm_svg(region, None))
    assert max(float(line.get("stroke-width", "0")) for kind in ("strut", "tie") for line in _by_class(envelope, kind)) == \
        pytest.approx(STM_MAX_WIDTH)


def test_failures_are_marked(one: tuple, tmp_path: Path) -> None:
    assert not _by_class(ET.fromstring(stm_svg(one[0]["stm_regions"][0], "U1")), "fail")
    results, _ = _report(tmp_path, thickness=120.0, reinforcement={"bars": ["#5"], "min_count": 2, "side_cover": 40.0,
                                                                    "clear_spacing": 40.0})
    region = results["stm_regions"][0]
    failing = [check for check in region["checks"] if check["status"] == "FAIL" and check["name"] == "Tirante: area"]
    assert failing
    marks = _by_class(ET.fromstring(stm_svg(region, "U1")), "fail")
    assert any(mark.get("data-ref") == failing[0]["member"] for mark in marks)


def test_the_figure_is_deterministic(two: tuple) -> None:
    region = two[0]["stm_regions"][0]
    assert stm_svg(region, "U1") == stm_svg(region, "U1")
    assert stm_svg(region, None) == stm_svg(region, None)
    assert 0.2 < stm_aspect(region) < 1.5


def test_the_memoir_lists_the_figures_and_the_pdf_has_them(two: tuple) -> None:
    _, out = two
    memoir = (out / "memoria.txt").read_text(encoding="utf-8")
    assert "Figura 3.1. Modelo de bielas y tirantes, envolvente" in memoir
    assert "Figura 3.2. Modelo de bielas y tirantes, combinación U1" in memoir
    assert "stm_VGA1_02_U2.svg" in memoir
    assert (out / "stm_VGA1_envolvente.svg").is_file()
    assert (out / "memoria.pdf").is_file()
