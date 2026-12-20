"""Geometría clave de las vistas del muro en voladizo (D-175, D-176) contra la entrada de los ejemplos congelados, no
contra la salida: las cotas miden las dimensiones declaradas, el corte y el relleno sombreado tienen sus vértices, las
barras quedan a su recubrimiento de la cara (distancia perpendicular, también con caras inclinadas) y dentro del
concreto, y el alzado reparte las barras a su separación, centradas. Complementa la huella, que solo dice que algo
cambió (auditoría del 2026-12-02, problema 4)."""

import csv
import json
import math
from collections import Counter
from pathlib import Path
from typing import Any

import pytest
from frozen_examples import frozen

from structurelab_rc.drawing.model import metres
from structurelab_rc.engine import report_file

CATALOG = Path(__file__).parent.parent / "src" / "structurelab_rc" / "data" / "rebar.csv"
with CATALOG.open(encoding="utf-8") as handle:
    DIAMETER = {row["designation"]: float(row["diameter_mm"]) for row in csv.DictReader(handle)}

CASES = [("aci_318_25", "muro_voladizo.json"), ("nsr_10", "muro_voladizo.json"), ("aci_318_25", "muro_llave.json"),
         ("aci_318_25", "muro_pantalla_variable.json"), ("aci_318_25", "muro_talud.json"),
         ("aci_318_25", "muro_lindero.json"), ("aci_318_25", "muro_sobrecarga.json")]
ROUNDING = 10.0  # mm: la cartilla redondea cada tramo hacia arriba a 10 mm (D-166), y la barra entra en el recubrimiento
PRINTED = 0.1  # mm: el modelo de dibujo escribe las coordenadas con un decimal


class _Wall:
    """La geometría declarada en el marco de las vistas: x desde el centro de la base (la puntera a la izquierda), z desde
    la cara inferior de la base."""

    def __init__(self, data: dict[str, Any], result: dict[str, Any]) -> None:
        self.data, self.result = data, result
        self.width = data["toe"] + data["stem_thickness"] + data["heel"]
        self.left, self.right = -self.width / 2, self.width / 2
        self.hb, self.top = data["base_thickness"], data["base_thickness"] + data["stem_height"]
        self.crown = data.get("stem_thickness_top", data["stem_thickness"])
        front0 = self.left + data["toe"]
        front1 = front0 + data.get("stem_front_batter", 0.0)
        self.front = ((front0, self.hb), (front1, self.top))  # la cara exterior, del pie a la corona
        self.back = ((front0 + data["stem_thickness"], self.hb), (front1 + self.crown, self.top))

    def bar(self, part: str, group: str) -> float:
        return DIAMETER[self.data[part][group]["designation"]]


def _distance(point: tuple[float, float], line: tuple[tuple[float, float], tuple[float, float]]) -> float:
    """Distancia perpendicular de un punto a la recta de una cara."""
    (x0, z0), (x1, z1) = line
    return abs((point[0] - x0) * (z1 - z0) - (point[1] - z0) * (x1 - x0)) / math.hypot(x1 - x0, z1 - z0)


def _inside(point: tuple[float, float], polygon: list[list[float]]) -> bool:
    """Dentro del polígono o sobre su borde (al décimo de mm del modelo)."""
    x, z = point
    for (xa, za), (xb, zb) in zip(polygon, polygon[1:] + polygon[:1], strict=True):
        if math.hypot(xb - xa, zb - za) > 0 and _distance(point, ((xa, za), (xb, zb))) <= PRINTED and \
                min(xa, xb) - PRINTED <= x <= max(xa, xb) + PRINTED and min(za, zb) - PRINTED <= z <= max(za, zb) + PRINTED:
            return True
    crossings = 0
    for (xa, za), (xb, zb) in zip(polygon, polygon[1:] + polygon[:1], strict=True):
        if (za > z) != (zb > z) and x < xa + (z - za) * (xb - xa) / (zb - za):
            crossings += 1
    return crossings % 2 == 1


def _rounded(points: list[list[float]] | list[tuple[float, float]]) -> set[tuple[float, float]]:
    return {(round(x, 1), round(z, 1)) for x, z in points}


@pytest.fixture(scope="module", params=CASES, ids=[f"{profile}-{name}" for profile, name in CASES])
def drawn(request: pytest.FixtureRequest, tmp_path_factory: pytest.TempPathFactory) -> tuple[_Wall, dict[str, list[dict[str, Any]]]]:
    profile, name = request.param
    path = frozen(profile, "muros", name)
    output = tmp_path_factory.mktemp("muro")
    report_file(path, output)
    model = json.loads(next(output.glob("*_drawing.json")).read_text(encoding="utf-8"))
    data = json.loads(path.read_text(encoding="utf-8"))["retaining_walls"][0]
    views = {view["name"]: view["entities"] for view in model["elements"][data["id"]]}
    (result,) = json.loads((output / "resultado.json").read_text(encoding="utf-8"))["retaining_walls"]
    return _Wall(data, result), views


def _of(entities: list[dict[str, Any]], kind: str, layer: str | None = None) -> list[dict[str, Any]]:
    return [entity for entity in entities if entity["type"] == kind and (layer is None or entity["layer"] == layer)]


def _lengths(entities: list[dict[str, Any]]) -> Counter[float]:
    """Lo que mide cada cota, con su texto igual a esa medida en metros."""
    found: Counter[float] = Counter()
    for dimension in _of(entities, "dimension", "DIM"):
        length = math.dist(dimension["start"], dimension["end"])
        assert dimension["text"] == metres(length), dimension
        found[round(length, 1)] += 1
    return found


def test_the_geometry_dimensions_measure_the_declared_wall(drawn: tuple[_Wall, dict[str, list[dict[str, Any]]]]) -> None:
    wall, views = drawn
    data = wall.data
    chains = [data["toe"], data["stem_thickness"], data["heel"], wall.width,  # abajo, en cadena y el total
              data["base_thickness"], data["stem_height"], wall.top,  # a la izquierda
              data["backfill_height"], wall.crown]  # el relleno a la derecha y el espesor de la corona
    assert _lengths(views["geometria"]) == Counter(round(value, 1) for value in chains if value > 0)
    plan = [data["length"], data["toe"], data["stem_thickness"], data["heel"], wall.width]
    assert _lengths(views["planta"]) == Counter(round(value, 1) for value in plan if value > 0)


def test_the_cut_outline_and_the_shaded_backfill(drawn: tuple[_Wall, dict[str, list[dict[str, Any]]]]) -> None:
    wall, views = drawn
    data = wall.data
    (outline,) = _of(views["geometria"], "polyline", "MURO")
    expected = [(wall.left, 0.0), (wall.right, 0.0), (wall.right, wall.hb), wall.back[0], wall.back[1], wall.front[1],
                wall.front[0], (wall.left, wall.hb)]
    if "shear_key" in data:  # la llave bajo la base, desde el borde de la puntera
        key = data["shear_key"]
        start, width, depth = wall.left + key["position"], key["width"], key["depth"]
        expected += [(start, 0.0), (start, -depth), (start + width, -depth), (start + width, 0.0)]
    assert outline["closed"] and _rounded(outline["points"]) == _rounded(expected)
    (soil,) = _of(views["geometria"], "polyline", "RELLENO")
    assert soil["closed"] and soil["pattern"] == "EARTH"
    # El relleno llega a la cara del relleno a la altura declarada y sube con el talud hasta el extremo del talón.
    fraction = data["backfill_height"] / data["stem_height"]
    (b0x, _), (b1x, _) = wall.back
    contact = (b0x + fraction * (b1x - b0x), wall.hb + data["backfill_height"])
    rise = (wall.right - contact[0]) * math.tan(math.radians(data.get("backfill_slope", 0.0)))
    assert _rounded(soil["points"]) == _rounded([wall.back[0], (wall.right, wall.hb), (wall.right, contact[1] + rise), contact])
    (plan_soil,) = _of(views["planta"], "polyline", "RELLENO")
    half = data["length"] / 2
    assert plan_soil["pattern"] == "EARTH"
    assert _rounded(plan_soil["points"]) == _rounded([(-half, b0x), (half, b0x), (half, wall.right), (-half, wall.right)])


def _long_leg(points: list[list[float]]) -> tuple[tuple[float, float], tuple[float, float]]:
    """El tramo A de una barra: su segmento más largo."""
    pairs = list(zip(points, points[1:], strict=False))
    start, end = max(pairs, key=lambda pair: math.dist(*pair))
    return (start[0], start[1]), (end[0], end[1])


def test_the_stem_bars_sit_at_their_cover(drawn: tuple[_Wall, dict[str, list[dict[str, Any]]]]) -> None:
    """Las verticales a recubrimiento + db/2 de su cara, desde la malla inferior de la base hasta la corona; las
    horizontales por dentro de las verticales."""
    wall, views = drawn
    data = wall.data
    cover, bottom = data["stem_cover"], data["base_cover"] + wall.bar("base", "bottom")
    for group, face in (("back", wall.back), ("front", wall.front)):
        layer = f"Borde_{data['stem'][group]['designation']}"
        bars = [bar for bar in _of(views["refuerzo"], "polyline", layer) if bar["mark"]]
        legs = [_long_leg(bar["points"]) for bar in bars]
        legs = [leg for leg in legs if abs(leg[1][1] - leg[0][1]) > abs(leg[1][0] - leg[0][0])  # las verticales,
                and min(leg[0][1], leg[1][1]) >= 0.0]  # sin las de la llave
        assert legs, group
        db = wall.bar("stem", group)
        for low, high in (sorted(leg, key=lambda point: point[1]) for leg in legs):
            for point in (low, high):
                assert _distance(point, face) == pytest.approx(cover + db / 2, abs=PRINTED), (group, point)
            assert low[1] == pytest.approx(bottom, abs=PRINTED), group
            assert wall.top - cover - PRINTED <= high[1] <= wall.top - cover + ROUNDING, (group, high)
        horizontal = wall.bar("stem", "horizontal")
        dots = [dot["center"] for dot in _of(views["refuerzo"], "circle", f"Borde_{data['stem']['horizontal']['designation']}")
                if wall.hb < dot["center"][1] < wall.top]
        near = [dot for dot in dots if _distance(dot, face) < data["stem_thickness"] / 2]
        assert near, group
        for dot in near:
            assert _distance(dot, face) == pytest.approx(cover + db + horizontal / 2, abs=PRINTED), (group, dot)


def test_the_base_bars_sit_at_their_cover(drawn: tuple[_Wall, dict[str, list[dict[str, Any]]]]) -> None:
    """Las transversales arriba y abajo a recubrimiento + db/2, de borde a borde; las longitudinales por dentro."""
    wall, views = drawn
    data = wall.data
    cover = data["base_cover"]
    levels = {"top": wall.hb - cover - wall.bar("base", "top") / 2, "bottom": cover + wall.bar("base", "bottom") / 2}
    for group, level in levels.items():
        layer = f"Borde_{data['base'][group]['designation']}"
        legs = [_long_leg(bar["points"]) for bar in _of(views["refuerzo"], "polyline", layer) if bar["mark"]]
        flat = [sorted(leg) for leg in legs if abs(leg[0][1] - level) <= PRINTED and abs(leg[1][1] - level) <= PRINTED]
        assert len(flat) == 1, (group, legs)
        (start, end), = flat
        assert start[0] == pytest.approx(wall.left + cover, abs=PRINTED), group
        assert wall.right - cover - PRINTED <= end[0] <= wall.right - cover + ROUNDING, group
    longitudinal = wall.bar("base", "longitudinal")
    inner = {wall.hb - cover - wall.bar("base", "top") - longitudinal / 2, cover + wall.bar("base", "bottom") + longitudinal / 2}
    layer = f"Borde_{data['base']['longitudinal']['designation']}"
    dots = [dot["center"] for dot in _of(views["refuerzo"], "circle", layer) if dot["center"][1] < wall.hb]
    assert {round(z, 1) for _, z in dots} == {round(z, 1) for z in inner}
    assert all(wall.left + cover <= x <= wall.right - cover for x, _ in dots)


HOOK_CHECKS = {"pantalla vertical cara del relleno": "Gancho de la corona pantalla, cara del relleno",
               "pantalla vertical cara exterior": "Gancho de la corona pantalla, cara exterior",
               "base transversal superior": "Gancho de la base, barras superiores",
               "base transversal inferior": "Gancho de la base, barras inferiores"}


def test_a_bar_leaves_the_concrete_only_if_its_hook_check_fails(drawn: tuple[_Wall, dict[str, list[dict[str, Any]]]]) -> None:
    """Lo dibujado es lo de la cartilla (D-207): cada punto de cada barra del corte y cada barra en corte quedan dentro del
    concreto, salvo la pata de un gancho que no cabe, y entonces su revisión da FAIL; y al revés, un gancho con FAIL por
    no caber se sale del concreto en el dibujo."""
    wall, views = drawn
    (outline,) = _of(views["refuerzo"], "polyline", "MURO")
    polygon = outline["points"]
    outside = {bar["mark"] for bar in _of(views["refuerzo"], "polyline") if bar["layer"].startswith("Borde_")
               for point in bar["points"] if not _inside((point[0], point[1]), polygon)}
    assert all(_inside(dot["center"], polygon) for dot in _of(views["refuerzo"], "circle"))
    groups = {row["mark"]: row["group"] for row in wall.result["detailing"]["rows"]}
    checks = {check["name"]: check for check in wall.result["checks"]}
    assert {HOOK_CHECKS.get(groups[mark]) for mark in outside} <= {name for name in HOOK_CHECKS.values()}, outside
    failing = {name for name in HOOK_CHECKS.values() if name in checks and checks[name]["demand"] > checks[name]["capacity"]}
    assert {HOOK_CHECKS[groups[mark]] for mark in outside} == failing
    assert all(checks[name]["status"] == "FAIL" for name in failing)


def _centred(count_span: float, spacing: float) -> tuple[int, float]:
    """Barras a una separación en un tramo, centradas: cantidad y holgura a cada lado."""
    count = math.floor(count_span / spacing + 1e-9) + 1
    return count, (count_span - (count - 1) * spacing) / 2


def test_the_elevation_spaces_the_bars_centred(drawn: tuple[_Wall, dict[str, list[dict[str, Any]]]]) -> None:
    """En el alzado de la cara del relleno, las verticales a su separación desde el extremo del muro (centradas en el
    largo menos los recubrimientos) y las horizontales a la suya, centradas en la altura de la pantalla."""
    wall, views = drawn
    data = wall.data
    cover, back = data["stem_cover"], data["stem"]["back"]
    db = DIAMETER[back["designation"]]
    verticals = sorted(line["start"][0] for line in _of(views["alzado"], "line", f"Borde_{back['designation']}")
                       if line["start"][0] == line["end"][0] and min(line["start"][1], line["end"][1]) >= 0.0)  # sin la llave
    assert verticals
    _, slack = _centred(data["length"] - 2 * cover - db, back["spacing"])
    assert verticals[0] == pytest.approx(-data["length"] / 2 + cover + db / 2 + slack, abs=PRINTED)
    assert [b - a for a, b in zip(verticals, verticals[1:], strict=False)] == pytest.approx([back["spacing"]] * (len(verticals) - 1),
                                                                                           abs=PRINTED)
    horizontal = data["stem"]["horizontal"]
    dh = DIAMETER[horizontal["designation"]]
    levels = sorted(line["start"][1] for line in _of(views["alzado"], "line", f"Borde_{horizontal['designation']}")
                    if line["start"][1] == line["end"][1] and line["start"][1] > wall.hb)
    low, high = wall.hb + cover + dh / 2, wall.top - cover - dh / 2
    count, slack = _centred(high - low, horizontal["spacing"])
    assert levels == pytest.approx([low + slack + index * horizontal["spacing"] for index in range(count)], abs=PRINTED)
