"""Verificaciones de un cabezal sobre pilotes (D-138), como domain/footing/checks.py: arma el análisis una vez
(domain/pile_cap/loads.py) y reúne las revisiones de cada tema.

- Geometría: empotramiento, borde y tolerancia de mala ubicación mínimos del perfil (ACI 13.4.6.3 y 13.4.1.4; NSR-10 no
  los fija).
- Geotécnicas con los casos de servicio (service.py).
- Flexión de las mallas (flexure.py), con la separación mínima de la zapata; con varias columnas, en las secciones entre
  ellas y en la franja de cada columna (strips.py, D-143).
- Cortante y punzonamiento (shear.py).
- Desarrollo, pasadores y aplastamiento: los de la zapata (domain/footing/connection.py).
"""

from dataclasses import replace

from structurelab_rc.domain.basis import Basis
from structurelab_rc.domain.check import Check
from structurelab_rc.domain.footing.connection import BEARING, Support, column_connection_checks
from structurelab_rc.domain.footing.spacing import footing_min_spacing_checks
from structurelab_rc.domain.pile_cap.flexure import cap_rules, flexure_checks
from structurelab_rc.domain.pile_cap.layouts import Run
from structurelab_rc.domain.pile_cap.loads import CapAnalysis, analyze
from structurelab_rc.domain.pile_cap.outline import edge_distance
from structurelab_rc.domain.pile_cap.service import service_checks
from structurelab_rc.domain.pile_cap.shear import shear_checks
from structurelab_rc.domain.pile_cap.stm import cap_stm
from structurelab_rc.domain.pile_cap.strips import strip_checks, unresolved_checks
from structurelab_rc.domain.status import Status
from structurelab_rc.errors import incomplete
from structurelab_rc.model.pile_cap import PileCap, PileCapSoil

EMBEDMENT = "Cabezal: empotramiento del pilote"
EDGE = "Cabezal: borde del pilote"
MISLOCATION = "Cabezal: tolerancia de mala ubicacion"
STRUCTURAL = "Cabezal: verificacion estructural"


def _requirement(name: str, given: tuple[float, float, str], cap: PileCap, note: str = "") -> Check:
    """Un mínimo del perfil: (mínimo, valor declarado o medido, numeral)."""
    minimum, value, clause = given
    return Check(name, Status.PASS if value >= minimum else Status.FAIL, clause=clause, member=cap.id, demand=minimum, capacity=value,
                 unit="mm", note=note)


def _geometry_checks(basis: Basis, cap: PileCap) -> list[Check]:
    """Empotramiento, borde y tolerancia mínimos del perfil; NSR-10 no los fija (D-138)."""
    rules = basis.profile.pile_cap
    clauses = rules.clauses()
    checks = []
    embedment = rules.min_embedment()
    if embedment is not None:
        checks.append(_requirement(EMBEDMENT, (embedment, cap.pile.embedment, clauses["embedment"]), cap))
    edge = rules.min_edge_distance()
    if edge is not None:
        distance, pile = min((edge_distance(cap, (item.x, item.y)) - cap.pile.size / 2, item.id) for item in cap.piles)
        checks.append(_requirement(EDGE, (edge, distance, clauses["edge"]), cap, f"Pilote {pile}"))
    tolerance = rules.min_mislocation()
    if tolerance is not None:
        checks.append(_requirement(MISLOCATION, (tolerance, cap.mislocation, clauses["mislocation"]), cap))
    return checks


def cap_analysis(basis: Basis, cap: PileCap, soil: PileCapSoil, run: Run | None = None) -> CapAnalysis:
    """El análisis del cabezal con la interpolación de las reacciones del perfil y, con method = "stm", su modelo de bielas
    y tirantes (D-200), calculado una vez para las verificaciones, el resultado y la memoria; run resuelve sus escenarios
    (stm.cap_stm, D-214)."""
    analysis = analyze(cap, soil, basis.profile.pile_cap.reaction_share)
    if cap.method == "stm" and analysis.factored:
        return replace(analysis, stm=cap_stm(basis, cap, analysis, run))
    return analysis


def pile_cap_checks(basis: Basis, cap: PileCap, soil: PileCapSoil, analysis: CapAnalysis | None = None) -> list[Check]:
    """Todas las verificaciones del cabezal; analysis, si ya se calculó (el motor lo reutiliza en el resultado y el
    despiece)."""
    analysis = analysis or cap_analysis(basis, cap, soil)
    if analysis.stm is not None and analysis.stm.cap is not None:  # con el STM, el armado que propone (D-201)
        cap = analysis.stm.cap
    checks = [*_geometry_checks(basis, cap), *service_checks(basis, cap, analysis.cases, soil)]
    if not analysis.factored:
        error = incomplete("El cabezal no tiene casos mayorados", member=cap.id)
        return [*checks, Check(STRUCTURAL, Status.INCOMPLETE, (error,), member=cap.id)]
    if analysis.stm is not None and analysis.stm.status is Status.FAIL and not analysis.stm.has_model:
        return [*checks, *analysis.stm.checks]  # el concreto bajo la columna no resiste: no hay armado propuesto que revisar (D-215)
    return [*checks, *flexure_checks(basis, cap, analysis), *unresolved_checks(basis, cap, analysis), *strip_checks(basis, cap, analysis),
            *footing_min_spacing_checks(basis, cap), *_shear(basis, cap, analysis), *_connection_checks(basis, cap, analysis)]


def _shear(basis: Basis, cap: PileCap, analysis: CapAnalysis) -> list[Check]:
    """El cortante del cabezal: por secciones (guía CRSI) o, con method = "stm", el modelo de bielas y tirantes, que lo
    reemplaza (ACI 13.2.6.5 y 13.4.6.5; NSR-10 C.15.5.3, D-200). Si el perfil no permite el STM en el cabezal (NSR-10
    C.15.5.3), su verificación queda BLOCKED y el cortante se revisa por secciones."""
    model = analysis.stm
    if cap.method != "stm" or model is None:
        return shear_checks(basis, cap, analysis)
    if not model.permitted:
        return [*model.checks, *shear_checks(basis, cap, analysis)]
    return list(model.checks)


def _connection_checks(basis: Basis, cap: PileCap, analysis: CapAnalysis) -> list[Check]:
    """Desarrollo desde las caras de las columnas, y pasadores y aplastamiento de cada columna con su carga en cada caso;
    con las cargas de los pilotes y varias columnas, el aplastamiento de una columna sin cargas queda INCOMPLETE (D-143)."""
    single = len(cap.columns) == 1
    supports, checks = [], []
    for index, column in enumerate(cap.columns):
        note = "" if single else f"Columna {column.id}"
        supports.append((Support(column.cx, column.cy, column.offset_x, column.offset_y, column.dowels, note, starters=column.starters),
                         [(item.case.case, pu) for item in analysis.factored if (pu := item.case.bearing[index]) is not None]))
        missing = [item.case.case for item in analysis.factored if item.case.bearing[index] is None]
        if missing:
            error = incomplete(f"La columna {column.id} no declara sus cargas mayoradas ({', '.join(missing)}): el aplastamiento y "
                               "la compresion sobre los pasadores no se revisan en esos casos (D-143)", member=cap.id)
            checks.append(Check(BEARING, Status.INCOMPLETE, (error,), basis.profile.bearing.clauses()["bearing"], member=cap.id,
                                note=note))
    return [*column_connection_checks(basis, cap, (list(analysis.moments), cap_rules(basis, cap)), supports), *checks]
