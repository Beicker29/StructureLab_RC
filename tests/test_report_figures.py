"""Geometría clave de las figuras SVG de la memoria (D-080, D-095, D-175, D-176) contra el resultado que dibujan: en las
presiones de cada caso del muro, una flecha por resultante en su sentido y con su punta en el punto de aplicación, cotas
proporcionales a la distancia que rotulan, la lista de valores y los rótulos de las presiones; en los diagramas, los
extremos rotulados y dibujados iguales a los de la envolvente; en la planta de presiones de la zapata, la presión de
cada esquina en su esquina. Complementa la huella, que solo dice que algo cambió (auditoría del 2026-12-02, problema 4)."""

import json
import math
import re
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any

import pytest
from frozen_examples import frozen

from structurelab_rc.engine import report_file

SVG = "{http://www.w3.org/2000/svg}"
PIXEL = 0.15  # px: las coordenadas del SVG van con un decimal
WALLS = [("aci_318_25", "muro_voladizo.json"), ("aci_318_25", "muro_sobrecarga.json"), ("aci_318_25", "muro_talud.json"),
         ("nsr_10", "muro_sismo.json")]


def _report(profile: str, element: str, name: str, folder: Path) -> dict[str, Any]:
    report_file(frozen(profile, element, name), folder)
    return json.loads((folder / "resultado.json").read_text(encoding="utf-8"))


def _tree(path: Path) -> ET.Element:
    return ET.fromstring(path.read_text(encoding="utf-8"))


def _xy(element: ET.Element, x: str, y: str) -> tuple[float, float]:
    return float(element.get(x, "nan")), float(element.get(y, "nan"))


def _points(element: ET.Element) -> list[tuple[float, float]]:
    return [(float(x), float(y)) for x, y in (pair.split(",") for pair in element.get("points", "").split())]


def _texts(root: ET.Element) -> list[str]:
    return [element.text or "" for element in root.iter(f"{SVG}text")]


@pytest.fixture(scope="module", params=WALLS, ids=[f"{profile}-{name}" for profile, name in WALLS])
def wall(request: pytest.FixtureRequest, tmp_path_factory: pytest.TempPathFactory) -> tuple[dict[str, Any], Path]:
    profile, name = request.param
    folder = tmp_path_factory.mktemp("figuras")
    (result,) = _report(profile, "muros", name, folder)["retaining_walls"]
    return result, folder


def _case_figures(result: dict[str, Any], folder: Path) -> list[tuple[dict[str, Any], ET.Element]]:
    """Cada caso con su figura; del caso, solo las resultantes no nulas, las que se dibujan (el empuje de un caso de
    construcción sin relleno es nulo y no se dibuja, decisión del usuario del 2026-12-19)."""
    paths = sorted(folder.glob(f"cargas_{result['id']}_*.svg"))
    assert len(paths) == len(result["case_pressures"])
    cases = [{**own, "forces": [force for force in own["forces"] if force["Fx [kN]"] or force["Fz [kN]"]]}
             for own in result["case_pressures"]]
    return list(zip(cases, (_tree(path) for path in paths), strict=True))


def test_each_resultant_is_an_arrow_in_its_sense_at_its_point(wall: tuple[dict[str, Any], Path]) -> None:
    """En el esquema de las resultantes, cada fuerza (en el orden del resultado) es un punto en su punto de aplicación con
    una flecha cuya punta está en ese punto y cuyo sentido es el de (Fx, Fz), con z hacia arriba."""
    result, folder = wall
    for own, root in _case_figures(result, folder):
        heads = [_xy(circle, "cx", "cy") for circle in root.findall(f"{SVG}circle") if circle.get("r") == "2.5"]
        assert len(heads) == len(own["forces"]), own["case"]
        tips = [_points(polygon) for polygon in root.findall(f"{SVG}polygon")]
        lines = [(_xy(line, "x1", "y1"), _xy(line, "x2", "y2")) for line in root.findall(f"{SVG}line")]
        for force, head in zip(own["forces"], heads, strict=True):
            size = math.hypot(force["Fx [kN]"], force["Fz [kN]"])
            expected = (force["Fx [kN]"] / size, -force["Fz [kN]"] / size)  # el papel tiene y hacia abajo
            tip = next(points for points in tips if len(points) == 3 and math.dist(points[0], head) <= PIXEL)
            base = ((tip[1][0] + tip[2][0]) / 2, (tip[1][1] + tip[2][1]) / 2)
            shaft = next((a, b) for a, b in lines if math.dist(b, base) <= 2 * PIXEL)
            length = math.dist(*shaft)
            direction = ((shaft[1][0] - shaft[0][0]) / length, (shaft[1][1] - shaft[0][1]) / length)
            assert direction == pytest.approx(expected, abs=0.01), (own["case"], force["name"])


def test_the_dimensions_are_proportional_to_what_they_label(wall: tuple[dict[str, Any], Path]) -> None:
    """La cota horizontal de cada resultante rotula su x (mm, desde el borde de la puntera) y mide x a la escala del
    esquema; la misma escala para todas las cotas del caso."""
    result, folder = wall
    for own, root in _case_figures(result, folder):
        labels = {f"{force['x [mm]']:.0f}" for force in own["forces"]}
        found = [(float(text.get("x", "nan")), text.text) for text in root.iter(f"{SVG}text") if text.text in labels
                 and text.get("transform") is None]
        assert {label for _, label in found} == labels, own["case"]
        heads = [_xy(circle, "cx", "cy") for circle in root.findall(f"{SVG}circle") if circle.get("r") == "2.5"]
        first, x0 = heads[0][0], own["forces"][0]["x [mm]"]
        scales = [(head[0] - first) / (force["x [mm]"] - x0) for head, force in zip(heads[1:], own["forces"][1:], strict=True)
                  if abs(force["x [mm]"] - x0) > 100.0]
        assert scales and max(scales) - min(scales) <= 2 * PIXEL / 100.0, (own["case"], scales)
        scale = scales[0]
        origin = first - x0 * scale  # el borde de la puntera en el papel
        for force, head in zip(own["forces"], heads, strict=True):
            assert head[0] == pytest.approx(origin + force["x [mm]"] * scale, abs=2 * PIXEL), (own["case"], force["name"])
            middle = origin + force["x [mm]"] * scale / 2  # el texto va en el centro de la cota
            assert any(abs(x - middle) <= 2 * PIXEL and label == f"{force['x [mm]']:.0f}" for x, label in found), \
                (own["case"], force["name"])


_LIST = re.compile(r"^(\w+) = ([\d.]+) kN/m, (.+): (horizontal|vertical|[\d.]+° con la horizontal), (hacia \w+( \w+)?); "
                   r"en x = (-?\d+) mm, z = (-?\d+) mm$")


def test_the_list_gives_each_resultant_with_its_sense(wall: tuple[dict[str, Any], Path]) -> None:
    result, folder = wall
    for own, root in _case_figures(result, folder):
        rows = [found for found in (_LIST.match(text) for text in _texts(root)) if found]
        assert len(rows) == len(own["forces"]), own["case"]
        for row, force in zip(rows, own["forces"], strict=True):
            fx, fz = force["Fx [kN]"], force["Fz [kN]"]
            assert row.group(3) == force["name"]
            assert float(row.group(2)) == pytest.approx(math.hypot(fx, fz), abs=0.05)
            sense = ("hacia abajo" if fz < 0 else "hacia arriba") if fx == 0 else ("hacia la puntera" if fx < 0 else "hacia el talón")
            assert row.group(5) == sense, force["name"]
            if fx and fz:
                assert float(row.group(4).split("°")[0]) == pytest.approx(math.degrees(math.atan2(abs(fz), abs(fx))), abs=0.05)
            assert (int(row.group(7)), int(row.group(8))) == (round(force["x [mm]"]), round(force["z [mm]"]))


def test_the_pressures_are_labelled(wall: tuple[dict[str, Any], Path]) -> None:
    """Los rótulos del esquema de presiones: el empuje al pie del plano (suelo más sobrecarga), el peso propio de la
    pantalla y de la base y la presión del suelo en los extremos de la base en contacto."""
    result, folder = wall
    for own, root in _case_figures(result, folder):
        texts = set(_texts(root))
        plane = own["plane"]
        expected = {f"{plane['p soil [kPa]'] + plane['p surcharge [kPa]']:.1f}", f"{own['concrete']['stem [kPa]']:.1f}",
                    f"{own['concrete']['base [kPa]']:.1f}"}
        soil = own["soil"]
        if soil is not None:
            low, high = soil["contact [mm]"]
            expected |= {f"{soil['q puntera [kPa]'] if low <= 0 else 0.0:.1f}",
                         f"{soil['q talon [kPa]'] if high >= result['geometry [mm]']['base_width'] else 0.0:.1f}"}
        assert expected <= texts, (own["case"], expected - texts)


def _diagram_checks(envelope: dict[str, Any], root: ET.Element, key: str) -> None:
    """Los extremos rotulados del eje de valores son el máximo de la curva del máximo y el mínimo de la del mínimo (con el
    cero), y las curvas tocan esas alturas: la escala vertical es la del rótulo."""
    unit = "kN-m" if key == "M" else "kN"
    upper, lower = envelope[f"{key} max [{unit}]"], envelope[f"{key} min [{unit}]"]
    high, low = max(0.0, *upper), min(0.0, *lower)
    labels = {element.text: float(element.get("y", "nan")) - 4 for element in root.iter(f"{SVG}text")
              if element.get("text-anchor") == "end"}
    assert f"{high:.1f}" in labels and f"{low:.1f}" in labels
    curves: dict[str | None, list[tuple[float, float]]] = {line.get("stroke"): [] for line in root.iter(f"{SVG}polyline")}
    for line in root.iter(f"{SVG}polyline"):
        curves[line.get("stroke")] += _points(line)
    maximum, minimum = curves["#1f4e9c"], curves["#c62828"]
    assert len(maximum) == len(minimum) == sum(last - first + 1 for first, last in envelope["segments"])
    if high > 0:
        assert min(y for _, y in maximum) == pytest.approx(labels[f"{high:.1f}"], abs=PIXEL)
    if low < 0:
        assert max(y for _, y in minimum) == pytest.approx(labels[f"{low:.1f}"], abs=PIXEL)
    xs = [x for x, _ in maximum]
    assert xs == sorted(xs)


def test_the_wall_diagrams_reach_their_extremes(wall: tuple[dict[str, Any], Path]) -> None:
    result, folder = wall
    slugs = {"Pantalla (por metro)": "pantalla", "Puntera (por metro)": "puntera", "Talon (por metro)": "talon"}
    for envelope in result["diagrams"]:
        for key, word in (("V", "cortante"), ("M", "momento")):
            _diagram_checks(envelope, _tree(folder / f"diagrama_{result['id']}_{slugs[envelope['title']]}_{word}.svg"), key)


@pytest.mark.parametrize(("profile", "name"), [("nsr_10", "zapata_combinada.json"), ("aci_318_25", "zapata_combinada_trapecio.json")])
def test_the_combined_diagrams_reach_their_extremes(profile: str, name: str, tmp_path: Path) -> None:
    (footing,) = _report(profile, "zapatas", name, tmp_path)["combined_footings"]
    diagrams = footing["diagrams"]
    envelopes = [("principal", diagrams["principal"])]
    envelopes += [(f"franja_{envelope['title'].removeprefix('Franja transversal de la columna ')}"
                   if envelope["title"].startswith("Franja") else "aletas", envelope) for envelope in diagrams["secondary"]]
    for slug, envelope in envelopes:
        for key, word in (("V", "cortante"), ("M", "momento")):
            _diagram_checks(envelope, _tree(tmp_path / f"diagrama_{footing['id']}_{slug}_{word}.svg"), key)


@pytest.mark.parametrize(("profile", "name"), [("nsr_10", "zapata_centrica.json"), ("aci_318_25", "zapata_combinada.json")])
def test_each_corner_shows_its_pressure(profile: str, name: str, tmp_path: Path) -> None:
    """La planta rectangular de presiones: el valor de cada esquina del caso que gobierna, junto al punto de esa esquina
    (a la derecha las de +x, arriba las de +y en el papel), con el caso en el título."""
    result = _report(profile, "zapatas", name, tmp_path)
    (footing,) = result["footings"] or result["combined_footings"]
    governing = max((check for check in footing["checks"] if check["name"] == "Presion admisible del suelo"
                     and "p esquina -x-y [kPa]" in check["values"]), key=lambda check: check["ratio"])
    root = _tree(tmp_path / f"presion_{footing['id']}.svg")
    assert f"caso {governing['case']}" in " ".join(_texts(root))
    corners = {_xy(circle, "cx", "cy"): circle for circle in root.findall(f"{SVG}circle") if circle.get("r") == "4"}
    assert len(corners) == 4
    xs, ys = sorted({x for x, _ in corners}), sorted({y for _, y in corners})
    texts = [(float(text.get("x", "nan")), float(text.get("y", "nan")), text.text) for text in root.iter(f"{SVG}text")]
    for name_, sx, sy in (("-x-y", -1, -1), ("+x-y", 1, -1), ("+x+y", 1, 1), ("-x+y", -1, 1)):
        value = governing["values"][f"p esquina {name_} [kPa]"]
        x, y = xs[0 if sx < 0 else -1], ys[-1 if sy < 0 else 0]  # y del papel hacia abajo
        label = "0 (sin contacto)" if value == 0 else f"{value:.1f}"
        assert any(text == label and abs(tx - (x + 10 * sx)) <= PIXEL and abs(ty - (y + (-10 if sy > 0 else 20))) <= PIXEL
                   for tx, ty, text in texts), (name_, label)
