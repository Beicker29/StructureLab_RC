"""El STM diseña el refuerzo del cabezal (fase F7d, D-201): con method = "stm" el usuario no declara la malla; el modelo
sin restricción horizontal de los tirantes (desempate hacia x e y), los tirantes verticales solo en las áreas de columna
y pilote, una franja por cadena de tirantes en su dirección (ancho del pilote o wt), la malla mínima de fondo fuera de
las franjas, la flexión por secciones con As·cos²θ de las franjas, y el despiece con barras oblicuas. Oráculo:
tests/oracles/derive_pile_cap_stm_design.py."""

import copy
import json
import math
from pathlib import Path
from typing import Any

import pytest
from frozen_examples import frozen

from structurelab_rc.codes.registry import PROFILES
from structurelab_rc.design.pile_cap.stm import _mesh
from structurelab_rc.domain.basis import Basis
from structurelab_rc.domain.footing.mesh import mat_rows
from structurelab_rc.domain.pile_cap.checks import cap_analysis, pile_cap_checks
from structurelab_rc.domain.status import Status
from structurelab_rc.engine import report_file
from structurelab_rc.mechanics.stm.ground import GroundStructure
from structurelab_rc.mechanics.stm.layout import LayoutOptions, optimize_layout
from structurelab_rc.mechanics.stm.loads import nodal_forces
from structurelab_rc.model.loader import ProjectLoadError, validate_input
from structurelab_rc.model.project import Project
from structurelab_rc.setup import load_engine

ORACLE = json.loads((Path(__file__).parent / "oracles" / "mechanics" / "pile_cap_stm_design.json").read_text(encoding="utf-8"))
BARS = load_engine().bars
SECTION_SHEAR = {"Cortante en una direccion", "Punzonamiento", "Cortante en la cara de la columna", "Punzonamiento del pilote"}


def _cap(piles: list[dict[str, float]], size: tuple[float, float, float], column: float, load: tuple[float, float],
         **changes: Any) -> dict[str, Any]:
    """Un cabezal de prueba con method = "stm" (sin malla), una combinación de gravedad y nivel ordinario: size = (lx, ly,
    h), column = lado de la columna, load = (D, L) en kN."""
    data = json.loads(frozen("aci_318_25", "cabezales", "cabezal_stm_escenarios.json").read_text(encoding="utf-8"))
    cap = data["pile_caps"][0]
    for key in ("bottom", "top"):
        cap.pop(key, None)
    lx, ly, h = size
    dead, live = load
    cap.update(lx=lx, ly=ly, h=h, piles=[{"id": f"P{i + 1}", **p} for i, p in enumerate(piles)], method="stm",
               stm={"grid_spacing": 300.0, "joint_fraction": 0.06}, fill_height=0.0, surcharge_dead_kNm2=0.0, surcharge_live_kNm2=0.0)
    cap["pile"]["anchorage"] = {"designation": "#6", "count": 6}
    column_data = cap["columns"][0]
    column_data.update(cx=column, cy=column)
    column_data["loads"] = [
        {"case": "D+L", "kind": "service", "dead_factor": 1.0, "live_factor": 1.0, "P_kN": dead + live, "Vx_kN": 0.0, "Vy_kN": 0.0,
         "Mx_kNm": 0.0, "My_kNm": 0.0},
        {"case": "1.2D+1.6L", "kind": "factored", "dead_factor": 1.2, "live_factor": 1.6, "P_kN": 1.2 * dead + 1.6 * live,
         "Vx_kN": 0.0, "Vy_kN": 0.0, "Mx_kNm": 0.0, "My_kNm": 0.0}]
    data["soil"]["pile_capacity_compression_kN"] = 5000.0
    cap.update(copy.deepcopy(changes))
    return data


def _grid(xs: tuple[float, ...], ys: tuple[float, ...]) -> list[dict[str, float]]:
    return [{"x": x, "y": y} for y in ys for x in xs]


FOUR = _cap(_grid((-600.0, 600.0), (-600.0, 600.0)), (2000.0, 2000.0, 900.0), 500.0, (1800.0, 700.0))
TRIANGLE = _cap([{"x": -600.0, "y": -346.4}, {"x": 600.0, "y": -346.4}, {"x": 0.0, "y": 692.8}], (2200.0, 2100.0, 900.0), 450.0,
                (1400.0, 500.0))
SIX = _cap(_grid((-1200.0, 0.0, 1200.0), (-600.0, 600.0)), (3200.0, 2000.0, 1000.0), 600.0, (2600.0, 1100.0))
NINE = _cap(_grid((-1200.0, 0.0, 1200.0), (-1200.0, 0.0, 1200.0)), (3200.0, 3200.0, 1200.0), 700.0, (3800.0, 1600.0))


def _run(data: dict[str, Any]) -> tuple[Basis, Any, Any, Any]:
    project = validate_input(data, Project)
    basis = Basis(PROFILES[project.profile], project.materials, BARS, project.seismic.level)
    cap, soil = project.pile_caps[0], project.pile_soil
    assert soil is not None
    return basis, cap, soil, cap_analysis(basis, cap, soil)


@pytest.fixture(scope="module")
def four() -> tuple[Basis, Any, Any, Any]:
    return _run(FOUR)


@pytest.fixture(scope="module")
def triangle() -> tuple[Basis, Any, Any, Any]:
    return _run(TRIANGLE)


def _ties(model: Any) -> list[Any]:
    return [member for member in model.layout.members if member.kind in ("tie", "mixed")]


def _plan_direction(model: Any, member: Any) -> tuple[float, float, float]:
    a, b = (model.layout.nodes[n] for n in member.nodes)
    length = math.dist(a, b)
    return tuple((b[i] - a[i]) / length for i in range(3))  # type: ignore[return-value]


# --- Mecánica ---


def _mechanics(loads_key: str = "loads") -> tuple[GroundStructure, dict[int, tuple[bool, ...]], list[Any]]:
    case = ORACLE["mechanics"]
    nodes = tuple(tuple(node) for node in case["nodes"])
    bars = tuple(tuple(bar) for bar in case["bars"])
    gs = GroundStructure(3, nodes, bars, tuple(math.dist(nodes[a], nodes[b]) for a, b in bars))
    given = case["loads"] if loads_key == "loads" else case["hanging"]["loads"]
    loads = [nodal_forces(len(nodes), 3, {int(k): tuple(v) for k, v in given.items()})]
    restraints = {int(k): tuple(v) for k, v in case["restraints"].items()}
    return gs, restraints, loads


def test_the_preference_breaks_ties_between_equal_volumes() -> None:
    """preferred_axes: la pirámide de 4 apoyos tiene el mismo volumen con tirantes de borde o diagonales; con la
    preferencia por x e y, los de borde, sin cambiar el volumen más que ε."""
    gs, restraints, loads = _mechanics()
    plain = optimize_layout(gs, restraints, loads, LayoutOptions(1.0, 1.0))
    preferred = optimize_layout(gs, restraints, loads, LayoutOptions(1.0, 1.0, preferred_axes=((1.0, 0.0, 0.0), (0.0, 1.0, 0.0)),
                                                                     preference=1e-6))
    assert preferred.volume == pytest.approx(plain.volume, rel=1e-5)
    assert {m.bar for m in preferred.members if m.kind == "tie"} == set(ORACLE["mechanics"]["preferred_ties"])


def test_vertical_steel_only_inside_its_zones() -> None:
    """vertical_steel_zones (rectángulos en planta: centro y semilados): una barra casi vertical solo lleva acero si sus
    extremos caen en una misma zona; el nudo colgado no tiene otro camino."""
    gs, restraints, loads = _mechanics("hanging")
    options = LayoutOptions(1.0, 1.0, vertical_steel_zones=(), vertical_angle=math.radians(5.0))
    assert optimize_layout(gs, restraints, loads, options).status != "optimal"
    zoned = optimize_layout(gs, restraints, loads, LayoutOptions(1.0, 1.0, vertical_steel_zones=((0.0, 0.0, 100.0, 100.0),),
                                                                 vertical_angle=math.radians(5.0)))
    assert zoned.status == "optimal"
    vertical = ORACLE["mechanics"]["hanging"]["vertical_bar"]
    assert any(m.bar == vertical and m.kind == "tie" for m in zoned.members)


# --- Entrada ---


def test_with_stm_the_mesh_is_not_declared() -> None:
    data = copy.deepcopy(FOUR)
    data["pile_caps"][0]["bottom"] = {"first": "x", "x": {"designation": "#7", "spacing": 150.0, "end": "hook90"},
                                      "y": {"designation": "#7", "spacing": 150.0, "end": "hook90"}}
    with pytest.raises((ProjectLoadError, ValueError), match="la propone el STM"):
        validate_input(data, Project)
    cap = validate_input(FOUR, Project).pile_caps[0]
    assert cap.pile.anchorage is not None and cap.pile.anchorage.count == 6
    assert cap.stm.reinforcement.max_layers >= 1


# --- Armado propuesto ---


def test_four_piles_one_band_per_chain_with_its_largest_demand(four: tuple[Basis, Any, Any, Any]) -> None:
    basis, cap, _, analysis = four
    model = analysis.stm
    assert model is not None and model.layout is not None
    bands = model.reinforcement.bands
    assert bands
    for band in bands:
        assert band.area >= band.required - 1e-6
        assert band.width == pytest.approx(cap.pile.size)  # el tirante llega a pilotes
    # Los tirantes que resulten (decisión del usuario: de borde o diagonales; con joint_fraction, menos barras es más barato).
    horizontal = [m for m in _ties(model) if abs(_plan_direction(model, m)[2]) < 0.1]
    assert horizontal
    oracle = ORACLE["four"]
    lever = model.levels[1] - model.levels[0]
    for member in horizontal:
        direction = _plan_direction(model, member)
        diagonal = min(abs(direction[0]), abs(direction[1])) > 0.5
        arm = oracle["a"] * (math.sqrt(2) if diagonal else 1.0)  # el empuje del pilote en la dirección del tirante
        assert oracle["min_ratio"] <= member.forces[0] * lever / (oracle["R"] * arm) <= 1.0 + 1e-6


def test_triangle_ties_along_the_sides_with_oblique_bands(triangle: tuple[Basis, Any, Any, Any]) -> None:
    _, _, _, analysis = triangle
    model = analysis.stm
    assert model is not None and model.layout is not None
    angles = sorted(round(math.degrees(math.atan2(band.end[1] - band.start[1], band.end[0] - band.start[0])) % 180) for band in
                    model.reinforcement.bands)
    assert angles == ORACLE["triangle"]["angles"]


@pytest.mark.parametrize(("name", "data"), [("seis", SIX), ("nueve", NINE)])
def test_six_and_nine_piles(name: str, data: dict[str, Any]) -> None:
    _, cap, _, analysis = _run(data)
    model = analysis.stm
    assert model is not None and model.layout is not None, name
    assert model.reinforcement.bands
    interior = [pile for pile in cap.piles if abs(pile.x) < 1 and abs(pile.y) < 1]
    if name == "nueve":
        assert interior  # el pilote central recibe carga en el modelo
        loaded = {plate for plate, _ in model.plates}
        assert f"pilote {interior[0].id}" in loaded


def test_vertical_ties_only_under_the_column_or_over_a_pile() -> None:
    data = copy.deepcopy(FOUR)
    loads = data["pile_caps"][0]["columns"][0]["loads"]
    loads[1].update(P_kN=1100.0, My_kNm=400.0)
    _, cap, _, analysis = _run(data)
    model = analysis.stm
    assert model is not None and model.layout is not None
    areas = [((c.offset_x, c.offset_y), (c.cx / 2, c.cy / 2)) for c in cap.columns]
    areas += [((p.x, p.y), (cap.pile.size / 2, cap.pile.size / 2)) for p in cap.piles]
    for member in _ties(model):
        direction = _plan_direction(model, member)
        if abs(direction[2]) < math.cos(math.radians(5.0)):
            continue
        a, b = (model.layout.nodes[n] for n in member.nodes)
        assert any(all(abs(p[0] - c[0]) <= half[0] + 1 and abs(p[1] - c[1]) <= half[1] + 1 for p in (a, b)) for c, half in areas)
    assert model.reinforcement.verticals
    no_anchor = copy.deepcopy(data)
    no_anchor["pile_caps"][0]["pile"].pop("anchorage")
    checks = _run(no_anchor)[3].stm.checks
    over_piles = [v for v in _run(no_anchor)[3].stm.reinforcement.verticals if v.source == "pile"]
    if over_piles:
        assert any(check.status is Status.INCOMPLETE for check in checks)


def test_background_mesh_meets_the_minimum_outside_the_bands(four: tuple[Basis, Any, Any, Any]) -> None:
    _, cap, _, analysis = four
    designed = analysis.stm.cap
    oracle = ORACLE["four"]["mesh"]
    for axis in ("x", "y"):
        bar_set = getattr(designed.bottom, axis)
        assert bar_set.spacing <= oracle["max_spacing"] + 1e-9
        area = next(spec.area_mm2 for spec in BARS if spec.designation == bar_set.designation)
        assert area * 1000.0 / bar_set.spacing >= oracle["as_min_per_m"] - 1e-6


def test_the_checks_keep_flexure_and_drop_the_sectional_shear(four: tuple[Basis, Any, Any, Any]) -> None:
    basis, cap, soil, analysis = four
    checks = pile_cap_checks(basis, cap, soil, analysis)
    names = {check.name for check in checks}
    assert not names & SECTION_SHEAR
    assert any(name.startswith("Flexion malla inferior") for name in names)
    areas = [check for check in checks if check.name == "Tirante: area"]
    assert areas and all(check.status is Status.PASS for check in areas)


def test_oblique_bands_count_as_cos2_in_flexure() -> None:
    """Wood–Armer (hipótesis citada, D-201): una franja a θ de la normal a la sección aporta As·cos²θ."""
    from structurelab_rc.domain.pile_cap.flexure import band_area

    oracle = ORACLE["cos2"]
    assert band_area(oracle["area"], math.radians(oracle["theta"])) == pytest.approx(oracle["effective"], rel=1e-12)


def test_the_schedule_and_the_drawing_carry_the_bands(tmp_path: Path) -> None:
    data = copy.deepcopy(TRIANGLE)
    data["detailing"] = {"stock_length_mm": 12000.0}
    data["drawing"] = {"scale": 50.0}
    path = tmp_path / "triangulo.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    output = tmp_path / "salida"
    report_file(path, output)
    results = json.loads((output / "resultado.json").read_text(encoding="utf-8"))
    cap = results["pile_caps"][0]
    groups = {row["group"] for row in cap["detailing"]["rows"]}
    assert any(group.startswith("franja") for group in groups)
    assert cap["stm"]["reinforcement"]["bands"]
    model = json.loads((output / "salida_drawing.json").read_text(encoding="utf-8"))
    assert "franja" in json.dumps(model, ensure_ascii=False)


@pytest.mark.parametrize("height", [1200.0, 1300.0, 1400.0, 1500.0])
def test_the_background_mesh_covers_the_minimum_with_its_real_bars(height: float) -> None:
    """D-210: la malla de fondo cumple su mínimo con las barras que caben entre los recubrimientos laterales, no con las que
    saldrían por metro (con h = 1500 daba 19 #6 = 5396 mm² para 5400 mm²)."""
    data = _cap(_grid((-600.0, 600.0), (-600.0, 600.0)), (2000.0, 2000.0, height), 500.0, (1000.0, 500.0))
    project = validate_input(data, Project)
    basis = Basis(PROFILES[project.profile], project.materials, BARS, project.seismic.level)
    cap = project.pile_caps[0]
    mesh = _mesh(basis, cap, ())
    ratio = basis.profile.footing.shrinkage_temperature_ratio(basis.materials.fy)
    for row in mat_rows(cap.model_copy(update={"bottom": mesh}), mesh, BARS).values():
        minimum = basis.profile.flexure.min_flexural_reinforcement(basis.materials.fc, basis.materials.fy, row.width, row.depth)
        assert row.area >= min(minimum, ratio * row.width * cap.h)
