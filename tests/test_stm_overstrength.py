"""El sismo amplificado por Ωo en las bielas y tirantes (D-226; ACI 23.11.1(b)): con el nivel special, sin Ωo declarado el STM queda
BLOCKED; con Ωo ≥ 2.5, o menor con la justificación del análisis detallado, se verifica como los demás y la memoria lo dice."""

import copy
from typing import Any

import pytest
from stm_cases import deep_beam
from test_pile_cap_stm import _data

from structurelab_rc.codes.registry import PROFILES
from structurelab_rc.domain.basis import Basis
from structurelab_rc.domain.pile_cap.checks import cap_analysis
from structurelab_rc.domain.pile_cap.stm import CAP_STM
from structurelab_rc.domain.status import Status
from structurelab_rc.domain.strut_and_tie.checks import MODEL, seismic_note, seismic_stop
from structurelab_rc.domain.strut_and_tie.region import region_analysis, region_checks
from structurelab_rc.domain.validation import seismic_errors
from structurelab_rc.model.loader import ProjectLoadError, validate_input
from structurelab_rc.model.project import Overstrength, Project, SeismicFacts
from structurelab_rc.reporting.document.common import _overstrength
from structurelab_rc.setup import load_engine

BARS = load_engine().bars
DETAILED = "Análisis no lineal dinámico del edificio"


def _special(data: dict[str, Any], overstrength: dict[str, Any] | None = None) -> Project:
    data = copy.deepcopy(data)
    data["seismic"] = {"level": "special", "justification": "Prueba", **({} if overstrength is None else {"overstrength": overstrength})}
    return validate_input(data, Project)


def _basis(project: Project) -> Basis:
    return Basis(PROFILES[project.profile], project.materials, BARS, project.seismic.level, project.seismic.overstrength)


def test_the_minimum_belongs_to_the_profile() -> None:
    assert PROFILES["aci-318-25"].strut_and_tie.min_overstrength() == 2.5
    assert PROFILES["nsr-10"].strut_and_tie.min_overstrength() is None


@pytest.mark.parametrize(("given", "status"), [
    (None, Status.BLOCKED),
    ({"factor": 2.5}, None),
    ({"factor": 3.0}, None),
    ({"factor": 2.0}, Status.INCOMPLETE),
    ({"factor": 2.0, "justification": DETAILED}, None),
])
def test_what_lets_the_special_level_be_verified(given: dict[str, Any] | None, status: Status | None) -> None:
    basis = _basis(_special(deep_beam(), given))
    stopped = seismic_stop(basis)
    assert (None if stopped is None else stopped.status) is status
    if status is None:
        assert given is not None and f"Ωo = {given['factor']:g}" in seismic_note(basis) and "Capítulo 18" in seismic_note(basis)
        assert given.get("justification", "") in seismic_note(basis)
    else:
        assert stopped is not None and "23.11.1(b)" in stopped.errors[0].message


def test_other_levels_do_not_need_it() -> None:
    project = validate_input(deep_beam(), Project)
    assert seismic_stop(_basis(project)) is None and seismic_note(_basis(project)) == ""


def test_the_factor_is_never_below_one() -> None:
    with pytest.raises(ProjectLoadError):
        _special(deep_beam(), {"factor": 0.9})


def test_nsr_rejects_the_factor() -> None:
    """C-A no tiene requisitos sísmicos: un Ωo ahí no tendría efecto."""
    facts = SeismicFacts(level="DES", justification="Prueba", overstrength=Overstrength(factor=2.5))
    messages = [error.message for error in seismic_errors(facts, PROFILES["nsr-10"])]
    assert len(messages) == 1 and "C-A" in messages[0]
    assert not list(seismic_errors(facts.model_copy(update={"level": "special"}), PROFILES["aci-318-25"]))


def test_the_factor_is_written_only_when_declared() -> None:
    assert SeismicFacts(level="special", justification="x").model_dump() == {"level": "special", "justification": "x"}
    given = SeismicFacts(level="special", justification="x", overstrength=Overstrength(factor=2.5)).model_dump()
    assert given["overstrength"] == {"factor": 2.5}
    assert _overstrength(given) == [("Ωo que ya multiplica al sismo (bielas y tirantes)", "2.5")]
    assert _overstrength({"level": "special"}) == []


def test_a_region_is_verified_like_the_ordinary_level() -> None:
    """Con Ωo no cambia ningún número: el programa no amplifica las cargas."""
    ordinary, special = validate_input(deep_beam(), Project), _special(deep_beam(), {"factor": 2.5})
    found = []
    for project in (ordinary, special):
        basis = _basis(project)
        found.append(region_checks(basis, region_analysis(basis, project.stm_regions[0]), {}, {}, ()))
    note, *rest = found[1]
    assert note.name == MODEL and note.status is Status.PASS and note.clause == "23.11.1(b)" and "Ωo = 2.5" in note.note
    assert tuple(rest) == found[0]


def test_a_region_without_the_factor_is_blocked() -> None:
    project = _special(deep_beam())
    basis = _basis(project)
    checks = region_checks(basis, region_analysis(basis, project.stm_regions[0]), {}, {}, ())
    assert [check for check in checks if check.status is Status.BLOCKED and check.name == MODEL]


def test_a_cap_without_the_factor_stops_before_the_model() -> None:
    project = _special(_data())
    assert project.pile_soil is not None
    model = cap_analysis(_basis(project), project.pile_caps[0], project.pile_soil).stm
    assert model is not None and model.status is Status.BLOCKED and not model.has_model
    assert "seismic.overstrength" in model.checks[0].errors[0].message


def test_a_cap_with_the_factor_is_verified_like_the_ordinary_level() -> None:
    ordinary, special = validate_input(_data(), Project), _special(_data(), {"factor": 2.5})
    models = []
    for project in (ordinary, special):
        assert project.pile_soil is not None
        models.append(cap_analysis(_basis(project), project.pile_caps[0], project.pile_soil).stm)
    plain, amplified = models
    assert plain is not None and amplified is not None
    head = amplified.checks[0]
    assert head.name == CAP_STM and "Ωo = 2.5" in head.note and "Ωo" not in plain.checks[0].note
    assert amplified.status is plain.status and amplified.checks[1:] == plain.checks[1:]
