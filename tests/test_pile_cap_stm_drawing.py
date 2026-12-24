"""Las vistas de las franjas del STM en el plano del cabezal (D-223): aparte de las de la malla, con su código y su cuadro."""

import math
from pathlib import Path
from typing import Any

import pytest
from test_pile_cap_stm_stack import _oracle_cap

from structurelab_rc.detailing.schedule import schedule
from structurelab_rc.domain.basis import Basis
from structurelab_rc.domain.footing.detailing import footing_runs
from structurelab_rc.domain.pile_cap.bands_drawing import _bar_levels, _joined
from structurelab_rc.domain.pile_cap.drawing import pile_cap_views
from structurelab_rc.drawing.dxf import write_dxf
from structurelab_rc.drawing.model import BAR_PREFIX, DIMENSIONS, LABELS, Circle, Drawing, Polyline, Text, View
from structurelab_rc.mechanics.polygon import contains
from structurelab_rc.model.footing import Band, BarSet, Mat
from structurelab_rc.setup import dxf_template

HALF = 900.0


def _band(start: tuple[float, float], end: tuple[float, float], level: int, name: str = "#8") -> Band:
    return Band(start=start, end=end, width=400.0, designation=name, count=3, layers=1, level=level, layer_spacing=25.0)


BOTTOM = (_band((-HALF, -600.0), (HALF, -600.0), 0), _band((-HALF, 600.0), (HALF, 600.0), 0),
          _band((-600.0, -HALF), (-600.0, HALF), 1), _band((600.0, -HALF), (600.0, HALF), 1),
          _band((-HALF, -HALF), (HALF, HALF), 2), _band((-HALF, HALF), (HALF, -HALF), 3))
TOP = (_band((-HALF, 0.0), (HALF, 0.0), 0, "#6"),)


def _views(bottom: tuple[Band, ...] = BOTTOM, top: tuple[Band, ...] = TOP) -> tuple[Any, dict[str, View]]:
    basis: Basis
    basis, cap = _oracle_cap()
    bars = BarSet(designation="#5", spacing=200.0, end="hook90")
    cap = cap.model_copy(update={"bottom": Mat(first="x", x=bars, y=bars, bands=bottom), "top": Mat(first="x", x=bars, y=bars, bands=top)})
    runs = footing_runs(basis, cap, None)
    drawing = Drawing("prueba", 50.0)
    views = pile_cap_views(drawing, cap, runs, (schedule(cap.id, runs, 6000.0), 6000.0), 1, basis=basis)
    return cap, {view.name: view for view in views}


def _codes(view: View) -> list[str]:
    return [entity.text for entity in view.entities if isinstance(entity, Text) and entity.layer == LABELS]


def _circles(view: View) -> list[Circle]:
    return [entity for entity in view.entities if isinstance(entity, Circle) and entity.layer == DIMENSIONS and not entity.filled]


def test_each_face_has_its_own_plans() -> None:
    """Con más de cuatro franjas, las rectas y las oblicuas por separado; con menos, una planta."""
    _, views = _views()
    assert [name for name in views if name.startswith("planta_")] == [
        "planta_inferior", "planta_superior", "planta_franjas_inferior_rectas", "planta_franjas_inferior_oblicuas",
        "planta_franjas_superior"]
    assert _codes(views["planta_franjas_inferior_rectas"]) == ["I1", "I2", "I3", "I4"]
    assert _codes(views["planta_franjas_inferior_oblicuas"]) == ["I5", "I6"]
    assert _codes(views["planta_franjas_superior"]) == ["S1"]
    _, views = _views(bottom=(BOTTOM[0], BOTTOM[4]), top=())
    assert [name for name in views if name.startswith("planta_franjas")] == ["planta_franjas_inferior"]
    _, views = _views(bottom=(), top=())
    assert not [name for name in views if "franjas" in name]


def test_the_mesh_plans_do_not_draw_the_strips() -> None:
    """Las plantas de la malla son las mismas con franjas y sin ellas."""
    _, views = _views()
    _, plain = _views(bottom=(), top=())
    for name in ("planta_inferior", "planta_superior"):
        layers = [{entity.layer for entity in own[name].entities} for own in (views, plain)]
        assert layers[0] == layers[1]
        texts = [entity.text for entity in views[name].entities if isinstance(entity, Text)]
        assert not any("#8" in text or "#6" in text for text in texts)


def test_every_bar_is_inside_the_concrete_and_every_code_outside() -> None:
    cap, views = _views()
    for name, bars in (("planta_franjas_inferior_rectas", 12), ("planta_franjas_inferior_oblicuas", 6), ("planta_franjas_superior", 3)):
        view = views[name]
        lines = [entity for entity in view.entities
                 if isinstance(entity, Polyline) and not entity.closed and entity.layer.startswith(BAR_PREFIX)]
        assert len(lines) == bars
        assert all(contains(point, cap.outline) for line in lines for point in line.points)
        circles = _circles(view)
        assert len(circles) == len(_codes(view))
        for index, circle in enumerate(circles):
            assert not contains(circle.center, cap.outline)
            assert all(math.dist(circle.center, other.center) > 2 * circle.radius for other in circles[:index])


def test_the_table_has_every_strip_with_its_cut_lengths() -> None:
    _, views = _views()
    texts = [entity.text for entity in views["cuadro_franjas"].entities if isinstance(entity, Text)]
    assert texts[:7] == ["Franja", "Barras", "Capas", "Ancho (m)", "z (m)", "L corte (m)", "Marca"]
    rows = [texts[index:index + 7] for index in range(7, len(texts) - 1, 7)]  # al final, el título
    assert [row[0] for row in rows] == ["I1", "I2", "I3", "I4", "I5", "I5", "I6", "I6", "S1"]  # las oblicuas, dos largos (D-222)
    assert [row[1] for row in rows] == ["3#8"] * 4 + ["2#8", "1#8"] * 2 + ["3#6"]


def test_the_strips_have_their_own_sections() -> None:
    """El corte por la columna corta las franjas en y y las oblicuas, barra por barra; las paralelas a él, lejos de la columna, no
    salen. En los cortes de las mallas no hay franjas (D-227)."""
    cap, views = _views()
    section = views["corte_franjas_x"]
    assert _codes(section) == ["I3", "I5, I6", "I4", "S1"]
    dots = [entity.center for entity in section.entities if isinstance(entity, Circle)]
    assert len(dots) == 12  # noqa: PLR2004 - cuatro franjas de tres barras
    assert sorted(x for x, _ in dots)[:3] == pytest.approx([-600.0 - 200.0 + 12.7, -600.0, -600.0 + 200.0 - 12.7], abs=1.0)
    assert all(0.0 < z < cap.h for _, z in dots)
    lines = [entity for entity in section.entities if isinstance(entity, Polyline) and entity.layer == f"{BAR_PREFIX}#6"]
    assert len(lines) == 1  # la superior, paralela al corte
    for name in ("corte_x", "corte_y"):
        assert not any(entity.layer in (f"{BAR_PREFIX}#6", f"{BAR_PREFIX}#8") for entity in views[name].entities)
    _, plain = _views(bottom=(), top=())
    assert not [name for name in plain if "franjas" in name]


def test_the_dxf_has_the_strip_views(tmp_path: Path) -> None:
    ezdxf = pytest.importorskip("ezdxf")
    cap, views = _views()
    path = tmp_path / "cabezal.dxf"
    assert write_dxf(Drawing("prueba", 50.0, {cap.id: list(views.values())}), path, dxf_template())
    document = ezdxf.readfile(path)
    assert not document.audit().errors
    texts = {entity.dxf.text for entity in document.modelspace().query("TEXT")}
    assert {"I1", "I6", "S1", "FRANJAS STM - CAPA INFERIOR RECTAS", "FRANJAS STM - CORTE X-X"} <= texts


def test_the_codes_of_a_section_do_not_overlap() -> None:
    """Los códigos que se montarían van en un solo rótulo, en el orden de su número."""
    codes = [(0.0, "I2"), (10.0, "I1"), (400.0, "I3"), (1000.0, "I4")]
    assert _joined(codes, 100.0) == [(5.0, "I1, I2"), (400.0, "I3"), (1000.0, "I4")]
    assert _joined([], 100.0) == []


def test_each_layer_of_a_strip_is_drawn_at_its_level() -> None:
    band = _band((-HALF, 0.0), (HALF, 0.0), 0)
    assert _bar_levels(band, 300.0, 25.4) == [300.0]
    assert _bar_levels(band.model_copy(update={"layers": 2}), 300.0, 25.4) == pytest.approx([300.0 - 25.2, 300.0 + 25.2])
