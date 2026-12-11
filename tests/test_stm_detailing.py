"""Despiece, cartilla y dibujo de una región de bielas y tirantes (fase F6c, D-196): cadenas de tirantes colineales con
la tolerancia `reinforcement.chain_angle` (5° por omisión), selección por cadena, anclaje solo en los extremos de la
cadena, barras de los tirantes de cara a cara menos el recubrimiento, empalmes, malla a 0° y 90° recortada con las
aberturas y la cartilla, el dibujo y la memoria por el engine. Oráculo: tests/oracles/derive_stm_detailing.py."""

import csv
import json
import math
from pathlib import Path
from typing import Any

import pytest
from stm_cases import deep_beam

from structurelab_rc.codes.registry import PROFILES
from structurelab_rc.design.strut_and_tie.ties import select_ties
from structurelab_rc.detailing.schedule import pieces, schedule
from structurelab_rc.domain.basis import Basis
from structurelab_rc.domain.strut_and_tie import Plate, StmDetails, TieBars, lp_stresses, stm_checks
from structurelab_rc.domain.strut_and_tie.chains import tie_chains
from structurelab_rc.domain.strut_and_tie.detailing import region_bars
from structurelab_rc.domain.strut_and_tie.region import RegionAnalysis, region_analysis
from structurelab_rc.engine import report_file
from structurelab_rc.mechanics.stm.domain import Domain
from structurelab_rc.mechanics.stm.ground import GroundStructure
from structurelab_rc.mechanics.stm.layout import LayoutOptions, LayoutResult, optimize_layout
from structurelab_rc.mechanics.stm.loads import nodal_forces
from structurelab_rc.model.loader import validate_input
from structurelab_rc.model.project import Materials, Project
from structurelab_rc.setup import load_engine

ORACLE = json.loads((Path(__file__).parent / "oracles" / "mechanics" / "stm_detailing.json").read_text(encoding="utf-8"))
BARS = load_engine().bars
PROFILE = "aci-318-25"
# El caso denso de la revisión de F6b: apoyos a 250 mm del borde y sin longitud de nudo (14 barras; el tirante inferior
# queda partido en tres tramos colineales).
DENSE = {"supports": [{"id": "A", "point": [250.0, 0.0], "fixed": [True, True], "plate": {"length": 300.0}},
                      {"id": "B", "point": [2750.0, 0.0], "fixed": [False, True], "plate": {"length": 300.0}}],
         "options": {"joint_fraction": 0.0}}


def _region(**changes: Any) -> tuple[Basis, RegionAnalysis]:
    project = validate_input(deep_beam(PROFILE, **changes), Project)
    basis = Basis(PROFILES[project.profile], project.materials, BARS, project.seismic.level)
    return basis, region_analysis(basis, project.stm_regions[0])


@pytest.fixture(scope="module")
def dense() -> tuple[Basis, RegionAnalysis]:
    return _region(**DENSE)


@pytest.fixture(scope="module")
def beam() -> tuple[Basis, RegionAnalysis]:
    return _region()


# --- Cadenas con desvío (cercha sintética) ---


def _kinked_truss() -> tuple[LayoutResult, list[tuple[float, ...]]]:
    """Cercha con el cordón inferior quebrado unos 2° en dos nudos (como los que deja la GO): A, M1, M2 y C abajo (los del
    oráculo), T1 y T2 arriba con las cargas; apoyo fijo en A y rodillo vertical en C."""
    bottom = [tuple(node) for node in ORACLE["chain"]["nodes"]]
    nodes = (*bottom, (1000.0, 1300.0), (2000.0, 1300.0))
    bars = ((0, 1), (1, 2), (2, 3), (0, 4), (4, 5), (5, 3), (1, 4), (2, 5), (1, 5))
    gs = GroundStructure(2, nodes, bars, tuple(math.dist(nodes[a], nodes[b]) for a, b in bars))
    stresses = lp_stresses(PROFILES[PROFILE], 28.0, 420.0)
    loads = [nodal_forces(len(nodes), 2, {4: (0.0, -400e3), 5: (0.0, -400e3)})]
    layout = optimize_layout(gs, {0: (True, True), 3: (False, True)}, loads, LayoutOptions(stresses.sigma_t, stresses.sigma_c))
    return layout, loads


def _bottom(layout: LayoutResult) -> list[int]:
    return sorted(member.bar for member in layout.members if member.nodes in {(0, 1), (1, 2), (2, 3)})


def test_collinear_ties_within_the_chain_angle_form_one_chain_with_its_deviation() -> None:
    """Ajuste del usuario: la GO deja cordones con desvíos de 1–2°; con 5° son una sola barra y se reporta el desvío."""
    layout, _ = _kinked_truss()
    bottom = _bottom(layout)
    assert len(bottom) == 3
    chains = tie_chains(layout, bottom, 5.0)
    assert len(chains) == 1
    chain = chains[0]
    assert sorted(chain.bars) == bottom and chain.nodes in {(0, 1, 2, 3), (3, 2, 1, 0)}
    assert chain.deviation == pytest.approx(ORACLE["chain"]["deviation_deg"], rel=1e-9)
    assert len(tie_chains(layout, bottom, 1.0)) == 3  # con 1°, cada tramo es una barra


def test_anchorage_is_checked_only_at_the_ends_of_the_chain() -> None:
    """Ajuste del usuario: en los nudos intermedios de la cadena la barra es continua y no se revisa anclaje."""
    layout, loads = _kinked_truss()
    bottom = _bottom(layout)
    domain = Domain(((-200.0, 0.0), (3200.0, 0.0), (3200.0, 1450.0), (-200.0, 1450.0)))
    plates = (Plate((0,), 300.0), Plate((3,), 300.0), Plate((4,), 250.0), Plate((5,), 250.0))
    ties = {bar: TieBars("#6", 3, 100.0) for bar in bottom}
    basis = Basis(PROFILES[PROFILE], Materials(fc=28.0, fy=420.0, fyt=420.0, concrete="normalweight", coating="uncoated"), BARS,
                  "ordinary")

    def anchored(details: StmDetails) -> set[int]:
        checks = stm_checks(basis, layout, domain, loads, details)
        return {int(check.member.split("nudo ")[1]) for check in checks if check.name == "Tirante: anclaje"}

    plain = StmDetails(thickness=300.0, cover=100.0, plates=plates, ties=ties)
    assert anchored(plain) & {1, 2}  # sin cadenas, el quiebre de 2° cuenta como extremo (prueba colineal de 10⁻³ rad)
    chained = StmDetails(thickness=300.0, cover=100.0, plates=plates, ties=ties, chains=tie_chains(layout, bottom, 5.0))
    assert anchored(chained) == {0, 3}


# --- Selección por cadena (caso denso) ---


def test_the_bottom_tie_is_one_chain_and_its_bars_come_from_the_largest_demand(dense: tuple[Basis, RegionAnalysis]) -> None:
    basis, analysis = dense
    selection = select_ties(analysis, basis)
    long = [chain for chain in selection.chains if len(chain.bars) == 3]
    assert len(long) == 1
    chain = long[0]
    choices = {choice.bar: choice for choice in selection.choices}
    picked = {(choices[bar].designation, choices[bar].count) for bar in chain.bars}
    assert len(picked) == 1  # todos los tramos llevan las mismas barras
    required = max(choices[bar].required for bar in chain.bars)
    assert all(choices[bar].area >= required for bar in chain.bars)
    index = selection.chains.index(chain)
    assert {choices[bar].chain for bar in chain.bars} == {index}


def test_an_override_on_one_segment_applies_to_the_whole_chain() -> None:
    reinforcement = {"bars": ["#5", "#6", "#8"], "overrides": [{"point": [1000.0, 75.0], "designation": "#8", "count": 3}]}
    basis, analysis = _region(**DENSE, reinforcement=reinforcement)
    selection = select_ties(analysis, basis)
    chain = next(chain for chain in selection.chains if len(chain.bars) == 3)
    choices = {choice.bar: choice for choice in selection.choices}
    assert all((choices[bar].designation, choices[bar].count, choices[bar].override) == ("#8", 3, True) for bar in chain.bars)


# --- Barras de los tirantes ---


def test_the_tie_bar_runs_face_to_face_less_the_side_cover_with_standard_hooks(beam: tuple[Basis, RegionAnalysis]) -> None:
    basis, analysis = beam
    selection = select_ties(analysis, basis)
    detailing = region_bars(basis, analysis, selection)
    ties = [bar for bar in detailing.bars if bar.run.group.startswith("tirante")]
    assert len(ties) == len(selection.chains) == 1
    run = ties[0].run
    choice = selection.choices[0]
    assert (run.designation, run.count) == (choice.designation, choice.count)
    expected = ORACLE["tie"]["bars"][run.designation]
    assert run.length == pytest.approx(expected["A"], abs=1e-6)
    assert [hook.angle for hook in run.hooks if hook is not None] == [90, 90]
    piece = pieces(run, 12000.0)[0]
    assert piece.cut_length == pytest.approx(expected["cut_length"])
    assert dict(piece.dimensions) == {"A": expected["A"], "B": expected["hook"], "C": expected["hook"]}
    start, end = ties[0].path[0], ties[0].path[-1]
    assert {round(start[0]), round(end[0])} == {50, 2950}


def test_a_bar_longer_than_the_stock_length_is_spliced(beam: tuple[Basis, RegionAnalysis]) -> None:
    basis, analysis = beam
    detailing = region_bars(basis, analysis, select_ties(analysis, basis))
    run = next(bar.run for bar in detailing.bars if bar.run.group.startswith("tirante"))
    assert run.lap is not None and run.lap > 0
    cut = pieces(run, 2000.0)
    assert len(cut) > 1 and all("traslapo" in piece.note for piece in cut)


# --- Malla ---


def _mesh_lines(detailing: Any, group: str) -> list[list[float]]:
    out = []
    for bar in detailing.bars:
        if bar.run.group != group:
            continue
        (x0, y0), (x1, y1) = bar.path[0], bar.path[-1]
        if group.endswith("horizontal"):
            out.append([y0, min(x0, x1), max(x0, x1)])
        else:
            out.append([x0, min(y0, y1), max(y0, y1)])
    return sorted(out)


def _check_mesh(detailing: Any, expected: dict[str, list[list[float]]]) -> None:
    for group, key in (("malla horizontal", "0"), ("malla vertical", "90")):
        lines = _mesh_lines(detailing, group)
        assert len(lines) == len(expected[key])
        for got, want in zip(lines, sorted(expected[key]), strict=True):
            assert got == pytest.approx(want, abs=1e-6)
    mesh = [bar.run for bar in detailing.bars if bar.run.group.startswith("malla")]
    assert all(run.count == 2 for run in mesh)  # un bar por plano (planes = 2)
    assert all(run.designation == "#4" for run in mesh)
    hooked = pieces(mesh[0], 12000.0)[0]
    assert dict(hooked.dimensions)["B"] == ORACLE["mesh"]["hook"]


def test_the_mesh_at_0_and_90_degrees_matches_the_oracle(beam: tuple[Basis, RegionAnalysis]) -> None:
    basis, analysis = beam
    _check_mesh(region_bars(basis, analysis, select_ties(analysis, basis)), ORACLE["mesh"]["plain"])


def test_the_mesh_is_split_by_an_opening() -> None:
    x0, y0, x1, y1 = ORACLE["mesh"]["opening"]
    basis, analysis = _region(openings=[[[x0, y0], [x1, y0], [x1, y1], [x0, y1]]])
    _check_mesh(region_bars(basis, analysis, select_ties(analysis, basis)), ORACLE["mesh"]["with_opening"])


def test_a_layer_at_another_angle_is_not_detailed_and_warns() -> None:
    mesh = {"layers": [{"designation": "#4", "spacing": 200.0, "angle": 45.0}], "planes": 2, "plane_spacing": 150.0}
    basis, analysis = _region(mesh=mesh)
    detailing = region_bars(basis, analysis, select_ties(analysis, basis))
    assert not [bar for bar in detailing.bars if bar.run.group.startswith("malla")]
    assert any("45" in warning for warning in detailing.warnings)


def test_mesh_end_is_declared_and_hook90_by_default() -> None:
    project = validate_input(deep_beam(PROFILE), Project)
    region = project.stm_regions[0]
    assert region.mesh is not None and region.mesh.end == "hook90"
    assert region.quantity == 1 and region.typology is None
    assert region.reinforcement.chain_angle == 5.0


# --- Engine: cartilla, dibujo y memoria ---


@pytest.fixture(scope="module")
def run(tmp_path_factory: pytest.TempPathFactory) -> Path:
    folder = tmp_path_factory.mktemp("stm_detailing")
    data = deep_beam(PROFILE, quantity=2)
    data["detailing"] = {"stock_length_mm": 6000.0}
    data["drawing"] = {"scale": 50.0}
    path = folder / "viga.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    output = folder / "salida"
    report_file(path, output)
    return output


def test_the_result_carries_the_schedule_of_the_region(run: Path) -> None:
    results = json.loads((run / "resultado.json").read_text(encoding="utf-8"))
    region = results["stm_regions"][0]
    detailing = region["detailing"]
    assert detailing["element"] == "VGA1" and detailing["units"] == 2
    groups = {row["group"] for row in detailing["rows"]}
    assert any(group.startswith("tirante") for group in groups) and any(group.startswith("malla") for group in groups)
    assert detailing["total"]["steel [kg]"] == pytest.approx(2 * detailing["steel [kg]"], abs=0.2)
    assert detailing["concrete [m3]"] == pytest.approx(3.0 * 1.5 * 0.3, abs=1e-3)
    assert all("chain" in tie for tie in region["ties"])
    assert region["chains"] and "deviation [deg]" in region["chains"][0]


def test_the_schedule_csv_the_drawing_and_the_memoir_are_written(run: Path) -> None:
    with (run / "cartilla.csv").open(encoding="utf-8") as handle:
        rows = list(csv.reader(handle))
    assert any("VGA1" in cell for row in rows for cell in row)
    assert list(run.glob("VGA1_*.svg"))
    assert (run / "salida_drawing.json").exists()
    memoir = (run / "memoria.txt").read_text(encoding="utf-8")
    assert "Cartilla" in memoir or "cartilla" in memoir
    assert "despiece de los tirantes (F6c)" not in memoir


def test_the_schedule_marks_match_the_detailing(beam: tuple[Basis, RegionAnalysis]) -> None:
    basis, analysis = beam
    detailing = region_bars(basis, analysis, select_ties(analysis, basis))
    rows = schedule("VGA1", [bar.run for bar in detailing.bars], 6000.0)
    assert rows and all(row.mark.startswith("VGA1-") for row in rows)


def test_two_layers_give_two_parallel_bars_per_chain() -> None:
    """D-197: una cadena en dos capas da dos barras paralelas, cada una a ±(db + s_v)/2 del eje del tirante (el centroide
    en `cover`), con su propia fila de la cartilla."""
    basis, analysis = _region(thickness=200.0, cover=110.0,
                              reinforcement={"bars": ["#5"], "min_count": 2, "side_cover": 40.0, "clear_spacing": 25.0})
    selection = select_ties(analysis, basis)
    detailing = region_bars(basis, analysis, selection)
    index = next(choice.chain for choice in selection.choices if choice.layers == 2)
    layers = [bar for bar in detailing.bars if bar.run.group.startswith(f"tirante C{index + 1} ")]
    assert len(layers) == 2 and all("capa" in bar.run.group for bar in layers)
    choice = next(choice for choice in selection.choices if choice.chain == index)
    assert sum(bar.run.count for bar in layers) == choice.count
    db = next(spec.diameter_mm for spec in basis.bars if spec.designation == choice.designation)
    (ax, ay), (bx, by) = layers[0].path[0], layers[0].path[-1]
    px, py = layers[1].path[len(layers[1].path) // 2]
    length = math.hypot(bx - ax, by - ay)
    offset = abs((px - ax) * (by - ay) - (py - ay) * (bx - ax)) / length
    assert offset == pytest.approx(db + basis.profile.development.min_layer_spacing(), rel=1e-6)
