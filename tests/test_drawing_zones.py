"""Las mallas en los planos de un cabezal con el STM (D-227): un solo rótulo por zona, con el largo menor y el mayor y el tramo de
marcas; en planta, dibujadas la más corta y la más larga, con los rótulos afuera. Los demás planos no cambian."""

import re
from dataclasses import asdict, replace
from pathlib import Path

import pytest
from frozen_examples import frozen
from test_drawing import _cap_model, _project, _texts, _views

from structurelab_rc.detailing.schedule import BarRun, Placement, schedule
from structurelab_rc.drawing.model import metres
from structurelab_rc.drawing.views import Marked, Zone, _mark_range, families, numbered, zoned
from structurelab_rc.engine import report_file


def _marked(rows: list[tuple[str, float, tuple[float, ...]]]) -> list[Marked]:
    """Barras rectas a lo largo de x: (grupo, largo, posiciones), centradas en x = 0."""
    runs = [BarRun(group, "#6", 19.1, 2.235, len(positions), length,
                   placement=Placement("x", positions, 100.0, (-length / 2, length / 2))) for group, length, positions in rows]
    table = schedule("CP", runs, 12000.0)
    marked = numbered(runs, [(table[index].mark,) for index in range(len(runs))], 12000.0, table)
    return [replace(item, family=item.run.group.split(" (")[0]) for item in marked]


def _zones(marked: list[Marked]) -> list[Zone]:
    return [zone for family in families(marked) for zone in zoned(family)]


def test_the_bars_along_a_sloping_edge_are_one_zone() -> None:
    """Cuatro barras iguales y tres cada vez más cortas, todas cada 100 mm: la zona recta y la del borde inclinado."""
    marked = _marked([("malla inferior x (1)", 2000.0, (0.0, 100.0, 200.0, 300.0)), ("malla inferior x (2)", 1800.0, (400.0,)),
                      ("malla inferior x (3)", 1600.0, (500.0,)), ("malla inferior x (4)", 1400.0, (600.0,))])
    straight, sloping = _zones(marked)
    assert straight.positions == (0.0, 100.0, 200.0, 300.0) and not straight.varies
    assert straight.label() == "4#6 C/.10 L=2.00 (CP-01)" and straight.marks() == ("CP-01",)
    assert sloping.positions == (400.0, 500.0, 600.0) and sloping.varies
    assert sloping.label() == "3#6 C/.10 L=1.40 a 1.80 (CP-02 a 04)" and sloping.marks() == ("CP-04", "CP-02")


def test_both_sides_of_a_symmetric_shape_are_two_zones() -> None:
    """Cada largo tiene una barra a cada lado: no son una sola zona de barras muy separadas."""
    marked = _marked([("malla inferior y (1)", 1000.0, (-600.0, 600.0)), ("malla inferior y (2)", 1200.0, (-500.0, 500.0)),
                      ("malla inferior y (3)", 1400.0, (-400.0, 400.0))])
    left, right = _zones(marked)
    assert left.positions == (-600.0, -500.0, -400.0) and right.positions == (400.0, 500.0, 600.0)
    assert left.label() == right.label() == "3#6 C/.10 L=1.00 a 1.40 (CP-01 a 03)"


def test_other_meshes_and_bars_on_the_same_line_stay_apart() -> None:
    other = _marked([("malla inferior x", 2000.0, (0.0, 100.0)), ("band columna C1", 1000.0, (200.0, 300.0))])
    assert [len(family) for family in families(other)] == [1, 1]
    same_line = _marked([("malla inferior x (1)", 2000.0, (0.0, 100.0)), ("malla inferior x (2)", 1000.0, (0.0, 100.0))])
    assert [len(family) for family in families(same_line)] == [1, 1]


def test_only_three_or_more_marks_in_a_row_become_a_range() -> None:
    assert _mark_range(["CP3-22", "CP3-25", "CP3-26", "CP3-27", "CP3-28"]) == "CP3-22, 25 a 28"
    assert _mark_range(["ZC_m-02", "ZC_m-01"]) == "ZC_m-01, 02"


def test_without_a_mesh_every_run_keeps_its_own_label() -> None:
    marked = [replace(item, family="") for item in _marked([("malla inferior x (1)", 2000.0, (0.0,)),
                                                            ("malla inferior x (2)", 1800.0, (100.0,))])]
    assert [len(family) for family in families(marked)] == [1, 1]


def _numbers(label: str) -> set[int]:
    """Las marcas de un rótulo: «(CP3-22, 25 a 28)» → 22, 25, 26, 27, 28."""
    out: set[int] = set()
    for part in label.split("(")[1].rstrip(")").split("-", 1)[1].split(", "):
        first, _, last = part.partition(" a ")
        out |= set(range(int(first), int(last or first) + 1))
    return out


def test_the_plan_shows_the_shortest_and_longest_bar_of_each_zone(tmp_path: Path) -> None:
    """Los rótulos de las dos plantas y las franjas que comparten marca con la malla (cuadro de franjas) cuentan todas las barras de
    esas marcas en la cartilla, y ningún rótulo queda sobre el dibujo."""
    _, views = _cap_model("cabezal_stm_tres_pilotes.json", tmp_path)
    cells = _texts(views["cartilla"])
    counts = {int(text.split("-")[1]): int(cells[index + 2]) for index, text in enumerate(cells) if re.fullmatch(r"CP3-\d+", text)}
    marks: set[int] = set()
    total = 0
    for name in ("planta_inferior", "planta_superior"):
        assert not [text for text in _texts(views[name]) if "L=" in text]
        drawn = {entity["mark"] for entity in views[name]["entities"] if entity["type"] == "polyline" and "mark" in entity}
        for label in (entity for entity in views[name]["entities"] if entity["type"] == "leader"):
            marks |= _numbers(label["text"])
            total += int(label["text"].split("#")[0])
            assert label["at"][0] > 1100.0 or label["at"][1] < -1100.0  # noqa: PLR2004 - afuera del cabezal, de 2.20 x 2.20
            if " a " in label["text"].split("(")[0]:
                assert len(label["marks"]) == 2 and set(label["marks"]) <= drawn  # noqa: PLR2004 - la más corta y la más larga
    table = _texts(views["cuadro_franjas"])
    rows = [table[index:index + 7] for index in range(7, len(table) - 1, 7)]  # al final, el título
    shared = sum(int(row[1].split("#")[0]) for row in rows if int(row[6].split("-")[1]) in marks)
    assert total + shared == sum(counts[mark] for mark in marks)


def test_only_the_caps_with_the_stm_are_drawn_this_way(tmp_path: Path) -> None:
    """Un cabezal por secciones y una zapata trapezoidal, con un rótulo por largo sobre su barra, como antes (pedido del usuario)."""
    _, views = _cap_model("cabezal_tres_pilotes.json", tmp_path)
    trapezoid = _views(_project("zapata_combinada_trapecio.json", tmp_path)).view("planta_inferior")
    for plan in (views["planta_inferior"], {"entities": [asdict(entity) | {"type": type(entity).__name__.lower()}
                                                         for entity in trapezoid.entities]}):
        labels = [text for text in _texts(plan) if "L=" in text]
        assert labels and not any(re.search(r"L=\S+ a ", text) for text in labels)
        assert not _texts(plan, "leader")


def test_the_dxf_links_the_two_lengths_of_a_range(tmp_path: Path) -> None:
    ezdxf = pytest.importorskip("ezdxf")
    report_file(frozen("nsr_10", "cabezales", "cabezal_stm_tres_pilotes.json"), tmp_path / "salida")
    document = ezdxf.readfile(tmp_path / "salida" / "salida.dxf")
    assert not document.audit().has_errors
    ranged = 0
    for label in document.modelspace().query("MULTILEADER"):
        text = label.context.mtext.default_content
        if " a " not in text.split("(")[0]:
            continue
        field = label.get_extension_dict().dictionary["ACAD_FIELD"]["TEXT"]
        tags = list(field.xtags.get_subclass("AcDbField"))
        assert "L=%<\\_FldIdx 0>% a %<\\_FldIdx 1>% (" in next(tag.value for tag in tags if tag.code == 2)
        lengths = []
        for child in (document.entitydb[tag.value] for tag in tags if tag.code == 360):
            bar = document.entitydb[next(tag.value for tag in child.xtags.get_subclass("AcDbField") if tag.code == 331)]
            points = list(bar.get_points("xy"))
            lengths.append(sum(((b[0] - a[0]) ** 2 + (b[1] - a[1]) ** 2) ** 0.5 for a, b in zip(points, points[1:], strict=False)))
        assert f"L={metres(lengths[0] * 1000)} a {metres(lengths[1] * 1000)} (" in text
        ranged += 1
    assert ranged
