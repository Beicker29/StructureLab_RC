"""Entrada del STM (fase F6a, D-194): la región de bielas y tirantes como elemento del proyecto (stm_regions), con las
cargas en kN pasadas a N al cargar y sus validaciones."""

import pytest
from stm_cases import deep_beam

from structurelab_rc.domain.status import Status
from structurelab_rc.domain.validation import validate_project
from structurelab_rc.model.loader import ProjectLoadError, validate_input
from structurelab_rc.model.project import Project
from structurelab_rc.setup import load_engine

BARS = load_engine().bars


def test_a_project_with_only_an_stm_region_is_valid_and_forces_are_in_newtons() -> None:
    project = validate_input(deep_beam(), Project)
    region = project.stm_regions[0]
    assert region.id == "VGA1"
    assert region.loads[0].forces[0].force == pytest.approx((0.0, -300e3))
    assert region.supports[0].plate is not None and region.supports[0].plate.length == pytest.approx(300.0)
    assert region.options.geometry is True and region.options.joint_fraction == pytest.approx(0.06)
    assert region.options.time_limit == pytest.approx(1800.0)  # el de D-191 por omisión
    assert validate_project(project, BARS).status is Status.PASS


@pytest.mark.parametrize(("changes", "text"), [
    ({"combinations": [{"id": "U1", "factors": {"W": 1.0}}]}, "W"),
    ({"combinations": []}, "combinaci"),
    ({"supports": [{"id": "A", "point": [250.0, 0.0], "fixed": [True, True]},
                   {"id": "A", "point": [2750.0, 0.0], "fixed": [False, True]}]}, "A"),
    ({"supports": [{"id": "A", "point": [250.0, 0.0], "start": [100.0, 0.0], "end": [400.0, 0.0], "fixed": [True, True]}]}, "point"),
    ({"supports": [{"id": "A", "start": [100.0, 0.0], "fixed": [True, True]}]}, "end"),
    ({"outline": [[0.0, 0.0], [3000.0, 0.0]]}, "outline"),
])
def test_invalid_regions_give_structured_errors(changes: dict, text: str) -> None:
    with pytest.raises(ProjectLoadError) as error:
        validate_input(deep_beam(**changes), Project)
    assert text in str(error.value)


def test_bars_outside_the_catalog_fail_the_validation() -> None:
    reinforcement = {"bars": ["#5", "#99"], "overrides": [{"point": [1500.0, 75.0], "designation": "#77", "count": 3}]}
    project = validate_input(deep_beam(reinforcement=reinforcement), Project)
    check = validate_project(project, BARS)
    assert check.status is Status.FAIL
    messages = " ".join(error.message for error in check.errors)
    assert "#99" in messages and "#77" in messages


def test_region_ids_are_unique_across_the_project() -> None:
    data = deep_beam()
    data["stm_regions"].append(dict(data["stm_regions"][0]))
    with pytest.raises(ProjectLoadError, match="únicos"):
        validate_input(data, Project)
