"""Resultado de la verificación en unidades de presentación (kN, kN·m, mm, MPa), redondeado a 6 cifras (D-050, D-068).

Trae todo lo que la memoria imprime: propiedades de los materiales que usa el perfil, solicitaciones y armado de cada
estación, casos de carga de cada zapata y las verificaciones; la memoria no calcula nada.
"""

import csv
import io
import math
from collections.abc import Sequence
from dataclasses import replace
from typing import Any

from structurelab_rc.codes.registry import PROFILES
from structurelab_rc.design.strut_and_tie.ties import TieSelection
from structurelab_rc.detailing.schedule import round_up, totals
from structurelab_rc.detailing.units import Unit, scaled
from structurelab_rc.domain.check import Check
from structurelab_rc.domain.envelope import Envelope
from structurelab_rc.domain.footing.combined_beam import two_way_warning
from structurelab_rc.domain.footing.combined_columns import BEAM_SHEAR
from structurelab_rc.domain.pile_cap.column_entry import ColumnEntry
from structurelab_rc.domain.pile_cap.loads import CapAnalysis
from structurelab_rc.domain.pile_cap.stm import CapStm
from structurelab_rc.domain.retaining_wall.pressures import CasePressures
from structurelab_rc.domain.retaining_wall.section import wall_section
from structurelab_rc.domain.retaining_wall.thrust import Thrust
from structurelab_rc.domain.status import Status, aggregate
from structurelab_rc.domain.strut_and_tie.details import AreaPlate
from structurelab_rc.domain.strut_and_tie.region import RegionAnalysis
from structurelab_rc.mechanics.stm.layout import LayoutResult
from structurelab_rc.model.combined import COLUMNS, CombinedColumn, CombinedFooting, beam_to_global
from structurelab_rc.model.footing import MPA_PER_KPA, N_MM3_PER_KN_M3, Footing, FootingBody, FootingLoad, RectangularBase, Soil
from structurelab_rc.model.pile_cap import PileCap, PileCapSoil
from structurelab_rc.model.prices import Prices
from structurelab_rc.model.project import Demands, Project
from structurelab_rc.model.retaining_wall import RetainingSoil, RetainingWall
from structurelab_rc.model.strut_and_tie import StmRegion
from structurelab_rc.reporting.units import kN, kNm, kPa

_DIGITS = 6
_WALL_STRIP = 1000.0  # mm: la franja de 1 m en que se reportan los muros (D-173)
# Unidad interna → (unidad de presentación, conversión).
_UNITS = {"N*mm": ("kN-m", kNm), "N": ("kN", kN), "N/mm2": ("kPa", kPa), "area": ("m2", lambda area: area / 1e6),
          "N*mm/mm": ("kN-m/m", kN)}  # momento por unidad de ancho: 1 N·mm/mm = 1e-3 kN·m/m
# Valores de una verificación con unidad: nombre → unidad interna.
_VALUE_UNITS = {"s": "mm", "db": "mm", "dagg": "mm", "bslab sin recortar": "mm",
                "Mn3": "N*mm", "Mn2": "N*mm", "Mn": "N*mm", "Tu": "N*mm", "phi Tth": "N*mm", "Vc": "N", "Vs": "N",
                "c": "mm", "d": "mm", "theta": "deg", "Aoh": "mm2", "ph": "mm", "across": "mm", "across_max": "mm",
                "N": "N", "Mx base": "N*mm", "My base": "N*mm", "ex": "mm", "ey": "mm", "As": "mm2", "Vu": "N",
                "b0": "mm", "vuv": "MPa", "bslab": "mm", "A1": "mm2", "A2": "mm2", "Av/s": "mm2/mm", "At/s": "mm2/mm",
                "At/s rama exterior": "mm2/mm", "mu N": "N", "ca Ac": "N", "Pp x": "N", "Pp y": "N", "V": "N", "R": "N",
                "Mo": "N*mm", "Mr": "N*mm", "qa": "N/mm2", "p esquina -x-y": "N/mm2", "p esquina +x-y": "N/mm2",
                "p esquina +x+y": "N/mm2", "p esquina -x+y": "N/mm2", "h calculo": "mm", "Sm": "mm3", "Msc x": "N*mm",
                "Msc y": "N*mm", "Jc x": "mm4", "Jc y": "mm4", "xc": "mm", "yc": "mm", "cc": "mm", "As,min": "mm2",
                "As analisis": "mm2", "x": "mm", "Msc": "N*mm", "gamma f Msc": "N*mm", "As bslab": "mm2",
                "para la viga": "N*mm", "excedente para la viga": "N", "A contacto": "area", "A minima": "area",
                "b": "mm", "h": "mm", "bw": "mm", "a": "mm", "fc": "MPa", "fy": "MPa",
                # Cabezales (D-138): reacción de un pilote, su aumento por la mala ubicación y los límites de la guía CRSI.
                "R pilote": "N", "delta R": "N", "Qa": "N", "vc": "MPa", "w": "mm", "bs": "mm", "c columna": "mm", "Mu": "N*mm",
                "L": "mm", "dp": "mm", "Ex": "mm", "Ey": "mm",
                # Torsión de placa (Wood-Armer, D-118, D-119): composición de Mu y Vu y los momentos por unidad de ancho.
                "M flexion": "N*mm", "M torsion": "N*mm", "V flexion": "N", "V torsion": "N",
                "mx": "N*mm/mm", "my": "N*mm/mm", "mxy": "N*mm/mm", "mx* inf": "N*mm/mm", "mx* sup": "N*mm/mm",
                "my* inf": "N*mm/mm", "my* sup": "N*mm/mm",
                # Muro de contención (D-173), por franja de 1 m: pesos, empuje, resultante y presiones; fisuración (D-174).
                "W pantalla": "N", "W base": "N", "W suelo": "N", "Pv": "N", "H": "N", "Pp": "N", "e": "mm",
                "x resultante": "mm", "q puntera": "N/mm2", "q talon": "N/mm2", "Ms": "N*mm", "fs calculado": "MPa",
                # D-176: la sobrecarga y el deslizamiento con llave de cortante.
                "W sobrecarga": "N", "Pv sobrecarga": "N", "mu' P delante de la llave": "N", "mu P detras de la llave": "N",
                "H hasta el fondo de la llave": "N",
                # D-177: el incremento sísmico del empuje y las inercias.
                "dPae H": "N", "dPae V": "N", "inercia H": "N", "inercia V": "N"}
# Valores con número: "esquina 3 v" (esfuerzo de punzonamiento en la esquina 3) y sus coordenadas (D-083).
_CORNER_UNITS = {"x": "mm", "y": "mm", "v": "MPa"}


# Las vigas todavía no usan el extremo de sus barras ni el gancho de sus estribos (D-134: llegan con su despiece).
_BEAM_UNUSED: dict[str, Any] = {"layers": {"__all__": {"end"}}, "stirrups": {"end"}}


def significant(value: float) -> float:
    """Redondeo de presentación a 6 cifras significativas; el cálculo interno no se redondea."""
    if value == 0 or not math.isfinite(value):
        return value
    return float(f"{value:.{_DIGITS}g}")


def _present(value: float | None, unit: str) -> float | None:
    if value is None:
        return None
    convert = _UNITS.get(unit, (unit, lambda number: number))[1]
    return significant(convert(value))


def _unit(unit: str) -> str:
    return _UNITS.get(unit, (unit, None))[0] or "-"


def _value_key(name: str) -> tuple[str, str]:
    unit = _VALUE_UNITS.get(name, "")
    if name.startswith("esquina "):
        unit = _CORNER_UNITS.get(name.rsplit(" ", 1)[-1], "")
    if name.startswith("p vertice "):  # presión en cada vértice de una planta trapezoidal o en T/L (D-164)
        unit = "N/mm2"
    shown = _unit(unit) if unit else ""
    return (f"{name} [{shown}]" if shown else name), unit


def check_ratio(check: Check) -> float | None:
    """Razón demanda/capacidad; las verificaciones se cumplen con razón ≤ 1 (en εt, εt mínima sobre εt)."""
    if check.demand is None or not check.capacity:
        return None
    return check.demand / check.capacity


def check_data(check: Check) -> dict[str, Any]:
    values = {}
    for name, value in check.values:
        key, unit = _value_key(name)
        values[key] = _present(value, unit)
    ratio = check_ratio(check)
    return {
        "name": check.name,
        "status": str(check.status),
        "clause": check.clause,
        "unit": _unit(check.unit),
        "demand": _present(check.demand, check.unit),
        "capacity": _present(check.capacity, check.unit),
        "ratio": None if ratio is None else significant(ratio),
        "values": values,
        "note": check.note,
        "errors": [{"code": str(error.code), "message": error.message, "details": dict(error.details)} for error in check.errors],
    }


_MM2_PER_M2 = 1e6
_MM3_PER_M3 = 1e9
_MM4_PER_M4 = 1e12


def _base_properties(footing: RectangularBase, soil: Soil) -> dict[str, float]:
    """Propiedades derivadas de las dimensiones de la base (nunca declaradas), comunes a la zapata aislada y la combinada."""
    footing_weight, pedestal_weight, fill_weight = footing.weights(soil)
    dead_surcharge, live_surcharge = footing.surcharges()
    kern_x, kern_y = footing.kern
    properties = {
        "A [m2]": footing.area / _MM2_PER_M2,
        "Ix [m4]": footing.inertia_x / _MM4_PER_M4,
        "Iy [m4]": footing.inertia_y / _MM4_PER_M4,
        "Sx [m3]": footing.modulus_x / _MM3_PER_M3,
        "Sy [m3]": footing.modulus_y / _MM3_PER_M3,
        "nucleo lx/6 [mm]": kern_x,
        "nucleo ly/6 [mm]": kern_y,
        "W zapata [kN]": kN(footing_weight),
        "W pedestal [kN]": kN(pedestal_weight),
        "W relleno [kN]": kN(fill_weight),
        "Sobrecarga muerta [kN]": kN(dead_surcharge),
        "Sobrecarga viva [kN]": kN(live_surcharge),
    }
    return {key: significant(value) for key, value in properties.items()}


def _geometry(footing: FootingBody | CombinedFooting, include: set[str]) -> dict[str, Any]:
    geometry = footing.model_dump(mode="json", include={"lx", "ly", "h", "cover", "fill_height", "pedestal_height", *include})
    geometry["surcharge_dead [kN/m2]"] = significant(footing.surcharge_dead / MPA_PER_KPA)
    geometry["surcharge_live [kN/m2]"] = significant(footing.surcharge_live / MPA_PER_KPA)
    return geometry


def footing_data(footing: Footing, soil: Soil, checks: list[Check]) -> dict[str, Any]:
    """Zapata con sus propiedades derivadas de las dimensiones (nunca declaradas) y sus verificaciones."""
    return {
        "id": footing.id,
        "geometry [mm]": _geometry(footing, {"column"}),
        "properties": _base_properties(footing, soil),
        "reinforcement": {"bottom": footing.bottom.model_dump(mode="json"),
                          "top": None if footing.top is None else footing.top.model_dump(mode="json")},
        "loads": [_load_data(load) for load in footing.loads],
        "status": _status(checks),
        # En las zapatas cada verificación lleva su caso de carga (None si vale para toda la zapata).
        "checks": [{**check_data(check), "case": check.case} for check in checks],
        "foundation_beam_moments": beam_moments(checks),
    }


def _optional_kn(value: float | None) -> float | None:
    return None if value is None else significant(kN(value))


def pile_cap_data(cap: PileCap, soil: PileCapSoil, checks: list[Check], analysis: CapAnalysis) -> dict[str, Any]:
    """Cabezal (D-138, D-143): geometría con sus columnas, pilote y pilotes, pesos, armado, cargas (de cada columna o de
    cada pilote, y las de las columnas que las declaran con las de los pilotes), la reacción de cada pilote en cada caso y
    las verificaciones con su caso. Con el STM, el armado es el que propone (D-201)."""
    if analysis.stm is not None and analysis.stm.cap is not None:
        cap = analysis.stm.cap
    cap_weight, pedestal, fill = cap.weights(soil)
    dead, live = cap.surcharges()
    pile = cap.pile
    loads = [{"pile": item.id, **_load_data(load)} for item in cap.piles for load in item.loads]
    loads += [{"column": column.id, **_load_data(load)} for column in cap.columns for load in column.loads]
    geometry = _geometry(cap, {"bottom_cover", "mislocation", *(["clipped_corners"] if cap.clipped_corners else [])})
    geometry["columns"] = [column.model_dump(mode="json", exclude={"loads"}) for column in cap.columns]
    reactions = [{"case": case.case, "kind": case.load.kind, "N [kN]": significant(kN(case.total)),
                  "R [kN]": {item.id: significant(kN(value)) for item, value in zip(cap.piles, case.forces.reactions, strict=True)},
                  "delta R [kN]": {item.id: significant(kN(value)) for item, value in zip(cap.piles, case.forces.spread, strict=True)}}
                 for case in analysis.cases]
    return {
        "id": cap.id,
        "geometry [mm]": geometry,
        "pile": {"shape": pile.shape, "size [mm]": pile.size, "embedment [mm]": pile.embedment,
                 **({} if pile.cover is None else {"cover [mm]": pile.cover})},
        "piles": [{"id": item.id, "x [mm]": item.x, "y [mm]": item.y} for item in cap.piles],
        "options": {"loads_from": "piles" if cap.from_piles else "column", "reactions_include_weight": cap.reactions_include_weight},
        "properties": {key: significant(value) for key, value in (
            ("A [m2]", cap.area / _MM2_PER_M2), ("W cabezal [kN]", kN(cap_weight)), ("W pedestal [kN]", kN(pedestal)),
            ("W relleno [kN]", kN(fill)), ("Sobrecarga muerta [kN]", kN(dead)), ("Sobrecarga viva [kN]", kN(live)))},
        "reinforcement": {"bottom": cap.bottom.model_dump(mode="json"),
                          "top": None if cap.top is None else cap.top.model_dump(mode="json")},
        "loads": loads,
        "reactions": reactions,
        "status": _status(checks),
        "checks": [{**check_data(check), "case": check.case} for check in checks],
        **({"stm": {**cap_stm_data(analysis.stm), "outline [mm]": [list(point) for point in cap.outline]}}
           if analysis.stm is not None else {}),
    }


def cap_stm_data(model: CapStm) -> dict[str, Any]:
    """El STM del cabezal (D-200, D-201): la fila de las bielas interiores, los niveles de los nudos, si el perfil lo
    permite, los casos, el modelo (nudos, barras con sus fuerzas por caso, placas), el armado que propone (franjas,
    verticales y malla de fondo), ACI 23.4.4 por cara y los avisos."""
    data: dict[str, Any] = {"status": model.status.value, "permitted": model.permitted, "row": model.row, "method": "scenarios",
                            "levels [mm]": [significant(value) for value in model.levels], "cases": list(model.cases),
                            "nodes": [], "members": [], "plates": [], "reinforcement": _proposal_data(model),
                            "diagonal_tension": [{"case": item.case, "direction": "xy"[item.axis], "face": item.face,
                                                  "Vu [kN]": significant(kN(item.vu)), "phi Vlim [kN]": significant(kN(item.capacity)),
                                                  "tan theta": significant(item.tan_theta), "lambda s": significant(item.lam_s),
                                                  "bw [mm]": significant(item.bw), "d [mm]": significant(item.d)}
                                                 for item in model.diagonal],
                            "warnings": list(model.warnings)}
    if model.lift:  # D-216: el recubrimiento inferior del cabezal ya lo incluye
        data["bottom_lift [mm]"] = significant(model.lift)
    if model.entries:  # D-215
        data["column_entry"] = [_column_entry(case, column, entry) for case, column, entry in model.entries]
    if model.tension:  # D-210
        middle = model.reinforcement.middle
        data["column_tension"] = {"cases": list(model.tension), "middle_layer [mm]": None if middle is None else significant(middle.level)}
    if (hung := model.reinforcement.pile_layer) is not None:  # D-225
        data["pile_tension"] = {"layer [mm]": significant(hung.level), "piles": list(model.pulling)}
    if model.scenarios:  # D-202: el modelo de cada escenario
        data["scenarios"] = [{"scenario": item.label, "cases": list(item.cases), **_cap_model_data(item.layout, item.plates)}
                             for item in model.scenarios]
        return data
    if model.layout is None:
        return data
    return data | _cap_model_data(model.layout, model.plates)


def _column_entry(case: str, column: str, entry: ColumnEntry) -> dict[str, Any]:
    """Cómo entra una columna al modelo en un caso (D-215): las fuerzas de su sección al nivel de los nudos superiores (Mx = N·ey y
    My = N·ex), el bloque de compresión, la tracción de sus barras y la carga del cabezal que baja por ella (Nc)."""
    total, first_x, first_y, vx, vy = entry.load
    return {"case": case, "column": column, "N [kN]": significant(kN(total)), "Mx [kN.m]": significant(kNm(first_y)),
            "My [kN.m]": significant(kNm(first_x)), "Vx [kN]": significant(kN(vx)), "Vy [kN]": significant(kN(vy)),
            "resists": entry.resists, "p [MPa]": significant(entry.stress), "C [kN]": significant(kN(entry.block)),
            "T [kN]": significant(kN(sum(entry.tension))), "Nc [kN]": significant(kN(entry.extra[0]))}


def _cap_model_data(layout: LayoutResult, plates: Sequence[tuple[str, AreaPlate]]) -> dict[str, Any]:
    """El modelo 3D de un cabezal (o de un escenario): nudos, barras con sus fuerzas por caso (kN) y placas."""
    used = sorted({node for member in layout.members for node in member.nodes})
    return {"nodes": [{"node": node, "xyz [mm]": [significant(value) for value in layout.nodes[node][:3]]} for node in used],
            "members": [{"bar": member.bar, "nodes": list(member.nodes), "kind": member.kind,
                         "forces [kN]": [significant(kN(force)) for force in member.forces]} for member in layout.members],
            "plates": [{"label": label, "nodes": list(plate.nodes), "size [mm]": list(plate.size), "shape": plate.shape}
                       for label, plate in plates]}


def _proposal_data(model: CapStm) -> dict[str, Any]:
    """El armado que propone el STM (D-201): cada franja (sus tirantes, eje, ancho, ángulo, cara, nivel, barras, capas,
    Ats,req, As, si cabe y la distancia de su cara a su centroide), los tirantes verticales, la malla de fondo de cada
    cara, los tirantes que toma, si los hay (D-224), y la malla de las caras laterales, si la lleva (D-229)."""
    proposal = model.reinforcement
    bands = [{"bars": list(band.bars), "start [mm]": [significant(v) for v in band.start], "end [mm]": [significant(v) for v in band.end],
              "width [mm]": significant(band.width), "angle [deg]": significant(math.degrees(band.angle)), "face": band.face,
              "level": band.level, "designation": band.designation, "count": band.count, "layers": band.layers,
              "Ats,req [mm2]": significant(band.required), "As [mm2]": significant(band.area), "fits": band.fits,
              "override": band.override, "centroid [mm]": significant(band.depth), "end": band.bar_end,
              **({"scenarios": [{"scenario": f"E{scenario + 1}", "bars": list(bars), "Ats,req [mm2]": significant(required)}
                                for scenario, bars, required in band.covers]} if model.scenarios else {})}
             for band in proposal.bands]
    verticals = [{"bar": item.bar, **({"scenario": f"E{item.scenario + 1}"} if model.scenarios else {}), "source": item.source,
                  "owner": item.owner, "designation": item.designation, "count": item.count,
                  **({"extra": [{"designation": name, "count": count} for name, count in item.extra]} if item.extra else {}),
                  "Ats,req [mm2]": significant(item.required)}
                 for item in proposal.verticals]
    meshes = {face: None if mat is None else {"x": mat.x.model_dump(mode="json"), "y": mat.y.model_dump(mode="json")}
              for face, mat in (("bottom", proposal.bottom), ("top", proposal.top))}
    dowels = [{"column": column, **dowel.model_dump(mode="json")} for column, dowel in proposal.dowels]
    pile = None if proposal.pile_anchorage is None else proposal.pile_anchorage.model_dump(mode="json")
    starters = [{"column": column, **item.model_dump(mode="json")} for column, own in proposal.starters for item in own]  # D-213
    taken = [{**({"scenario": f"E{tie.scenario + 1}"} if model.scenarios else {}), "bars": list(tie.bars), "face": tie.face,
              "direction": tie.direction, "at [mm]": significant(tie.at), "width [mm]": significant(tie.width),
              "Ats,req [mm2]": significant(tie.required), "designation": own.designation, "count": own.count}
             for tie in proposal.mesh_ties if (own := proposal.scenario_ties[tie.scenario].get(tie.bars[0])) is not None]  # D-224
    side = None if model.cap is None or model.cap.side_mesh is None else model.cap.side_mesh.model_dump(mode="json")  # D-229
    return {"bands": bands, "verticals": verticals, "mesh": meshes, "dowels": dowels, "starters": starters, "pile_anchorage": pile,
            **({"mesh_ties": taken} if taken else {}), **({"side_mesh": side} if side is not None else {})}


def combined_footing_data(footing: CombinedFooting, soil: Soil, checks: list[Check],
                          diagrams: tuple[Envelope, list[Envelope]] | None = None) -> dict[str, Any]:
    """Zapata combinada (D-080): geometría, columnas con sus cargas, propiedades derivadas, armado, verificaciones con su
    caso, su posición z (viga larga o franja) y su nota (la sección o la columna) y, si se calcularon, los diagramas
    envolventes de momento y cortante (D-095)."""
    rotated = footing.principal_direction == "y"
    columns = [_declared_column(column, rotated) for column in footing.columns]
    reinforcement = footing.model_dump(mode="json", include={"bottom", "top", "stirrups", "skin"})
    geometry = _geometry(footing, {"beam", "principal_direction", "plan"})
    if isinstance(geometry.get("beam"), dict) and geometry["beam"].get("axis") is None:
        geometry["beam"].pop("axis", None)  # solo con plan (D-167)
    if footing.plan is None:
        geometry.pop("plan", None)
    else:
        # El contorno en los ejes declarados, desde el centroide, y el centroide en el sistema de la planta (D-164).
        _, along, across = footing.plan.area_centroid()
        geometry["centroid"] = {"a": significant(along), "t": significant(across)}
        geometry["outline"] = [[significant(value) for value in (beam_to_global(x, y) if rotated else (x, y))]
                               for x, y in footing.outline]
    properties = _base_properties(footing, soil)
    if rotated:
        # El cálculo va en ejes de la viga; la salida, en los ejes declarados (D-101).
        geometry["lx"], geometry["ly"] = geometry["ly"], geometry["lx"]
        reinforcement.update({name: _swapped_mat(reinforcement[name]) for name in ("bottom", "top") if reinforcement.get(name)})
        properties = _swapped_properties(properties)
    return {
        "id": footing.id,
        "geometry [mm]": geometry,
        "columns": columns,
        "properties": properties,
        "reinforcement": reinforcement,
        "deep_beam": footing.deep_beam,
        "two_way_warning": _two_way(footing),
        "status": _status(checks),
        "checks": [{**check_data(check), "case": check.case, "z [mm]": None if check.z is None else significant(check.z)}
                   for check in checks],
        # Sin momentos para la viga: la parte negativa de γf·Msc la revisan las barras superiores (D-120).
        "foundation_beam_shears": beam_shears(checks),
        **({"diagrams": {"principal": envelope_data(diagrams[0]), "secondary": [envelope_data(item) for item in diagrams[1]]}}
           if diagrams is not None else {}),
    }


def _declared_column(column: CombinedColumn, rotated: bool) -> dict[str, Any]:
    """Una columna de la zapata combinada con sus cargas, en los ejes declarados (D-101): con la dirección principal en
    la Y global, x = −y', y = x', cx = cy', cy = cx' y las fuerzas y momentos con el mismo giro."""
    # La ubicación (D-130) sale solo si la columna la tiene.
    data = column.model_dump(mode="json", exclude={"loads"} if column.location is not None else {"loads", "location"})
    loads = [_load_data(load) for load in column.loads]
    if not rotated:
        return {**data, "loads": loads}
    x, y = beam_to_global(column.x, column.y)
    data.update({"x": significant(x), "y": significant(y), "cx": column.cy, "cy": column.cx})
    for load, source in zip(loads, column.loads, strict=True):
        vx, vy = beam_to_global(source.vx, source.vy)
        mx, my = beam_to_global(source.mx, source.my)
        load.update({"Vx [kN]": significant(kN(vx)), "Vy [kN]": significant(kN(vy)), "Mx [kN-m]": significant(kNm(mx)),
                     "My [kN-m]": significant(kNm(my))})
    return {**data, "loads": loads}


def _swapped_mat(mat: dict[str, Any]) -> dict[str, Any]:
    """Una malla (bottom o top) de ejes de la viga a los declarados: x e y, y first, se intercambian (D-101)."""
    swapped = {**mat, "x": mat.get("y"), "y": mat.get("x")}
    if mat.get("first") is not None:
        swapped["first"] = "y" if mat["first"] == "x" else "x"
    return swapped


def _swapped_properties(properties: dict[str, float]) -> dict[str, float]:
    """Las propiedades con eje (inercias, módulos y núcleo) de ejes de la viga a los declarados (D-101)."""
    pairs = (("Ix [m4]", "Iy [m4]"), ("Sx [m3]", "Sy [m3]"), ("nucleo lx/6 [mm]", "nucleo ly/6 [mm]"))
    out = dict(properties)
    for first, second in pairs:
        out[first], out[second] = properties[second], properties[first]
    return out


def _two_way(footing: CombinedFooting) -> dict[str, float | str] | None:
    """B, ℓn y B/ℓn si la zapata es ancha para revisarla en una dirección (D-091); None si no."""
    warning = two_way_warning(footing)
    if warning is None:
        return None
    found: dict[str, float | str] = {"B [mm]": significant(warning.width), "ln [mm]": significant(warning.clear_span),
                                     "B/ln": significant(warning.ratio)}
    if len(footing.columns) > COLUMNS:  # D-163: con más de dos columnas, el tramo que rige
        found["tramo"] = warning.span
    return found


NEGATIVE_TRANSFER = "Transferencia de momento: parte negativa"


def beam_moments(checks: list[Check]) -> list[dict[str, Any]]:
    """Momentos γf·Msc que debe tomar la viga de cimentación (D-087): la parte negativa del momento transferido que la
    zapata no resiste. Por caso, columna (o grupo) y dirección de la viga (la de las barras que lo transmitirían)."""
    out = []
    for check in checks:
        if not check.name.startswith(NEGATIVE_TRANSFER):
            continue
        moment = dict(check.values).get("para la viga", 0.0)
        if moment > 0:
            column = check.note.split(":")[0] if check.note.startswith("Columna") else ""
            # "(barras x)" en la zapata aislada; "(direccion principal)" o "(direccion secundaria)" en la combinada (D-101).
            label = check.name.rsplit("(", 1)[-1].rstrip(")")
            direction = label.removeprefix("barras ").upper() if label.startswith("barras ") else label.removeprefix("direccion ")
            out.append({"case": check.case, "column": column, "beam_direction": direction,
                        "M [kN-m]": significant(kNm(moment))})
    return out


def beam_shears(checks: list[Check]) -> list[dict[str, Any]]:
    """Cortantes de las franjas que exceden φVc y debe tomar el refuerzo transversal de la viga de cimentación (D-103):
    por caso, columna y sección de la franja."""
    out = []
    for check in checks:
        excess = dict(check.values).get(BEAM_SHEAR, 0.0)
        if excess > 0:
            parts = check.note.split(":")[0].split(", ")
            column = parts[0].removeprefix("Franja transversal de la columna ")
            out.append({"case": check.case, "column": column, "section": parts[1] if len(parts) > 1 else "",
                        "V [kN]": significant(kN(excess))})
    return out


def _load_data(load: FootingLoad) -> dict[str, Any]:
    return {"case": load.case, "kind": load.kind, "dead_factor": load.dead_factor, "live_factor": load.live_factor,
            "seismic": load.seismic, "P [kN]": significant(kN(load.p)), "Vx [kN]": significant(kN(load.vx)),
            "Vy [kN]": significant(kN(load.vy)), "Mx [kN-m]": significant(kNm(load.mx)), "My [kN-m]": significant(kNm(load.my))}


def _demands_data(demands: Demands) -> dict[str, float | None]:
    pairs = (("Pu [kN]", demands.pu, kN), ("Mu [kN-m]", demands.mu, kNm), ("M2 [kN-m]", demands.m2, kNm),
             ("Vu [kN]", demands.vu, kN), ("V3 [kN]", demands.v3, kN), ("Tu [kN-m]", demands.tu, kNm))
    return {key: None if value is None else significant(convert(value)) for key, value, convert in pairs}


def _materials_used(project: Project) -> dict[str, Any]:
    """Valores del perfil que usa el cálculo (los mismos que domain toma de codes); la memoria solo los imprime."""
    profile = PROFILES.get(project.profile)
    if profile is None:
        return {}
    assumptions, materials = profile.strength_assumptions, project.materials
    es = assumptions.steel_modulus()
    return {"beta1": assumptions.beta1(materials.fc), "ecu": assumptions.max_concrete_strain(),
            "alpha1": assumptions.stress_block_factor(), "Es [MPa]": es,
            "ety": significant(profile.flexure.yield_strain(materials.fy, es)),
            "lambda": assumptions.concrete_lambda(materials.concrete)}


def _status(checks: list[Check]) -> str:
    return str(aggregate(check.status for check in checks)) if checks else str(Status.PASS)


def _point(point: tuple[float, ...]) -> list[float]:
    return [significant(value) for value in point[:2]]


def _stm_flow(analysis: RegionAnalysis) -> dict[str, Any]:
    """El resumen del flujo (D-194): tensiones del LP, volúmenes y tamaño del modelo; sin tiempos (entra en la huella)."""
    region, layout, stresses = analysis.region, analysis.layout, analysis.stresses
    flow: dict[str, Any] = {"status": str(analysis.status), "geometry_optimization": region.options.geometry,
                            "joint_fraction": region.options.joint_fraction}
    if stresses is not None and stresses.status is Status.PASS:
        flow |= {"sigma_t [MPa]": significant(stresses.sigma_t), "sigma_c [MPa]": significant(stresses.sigma_c),
                 "phi": stresses.phi, "beta_s": stresses.beta_s, "beta_c": stresses.beta_c, "fce [MPa]": significant(stresses.fce),
                 "fy [MPa]": significant(stresses.fy), "strut_category": stresses.category}
    if layout is not None:
        flow |= {"stop_reason": analysis.stop_reason, "volume [mm3]": significant(layout.volume),
                 "steel_volume [mm3]": significant(layout.steel_volume or 0.0), "nodes": layout.active_nodes,
                 "members": layout.active_bars, "ties": layout.ties, "strut_crossings_without_node": analysis.crossings_remaining}
    return flow


def _stm_check(region: StmRegion, check: Check) -> dict[str, Any]:
    """Una verificación de la región con su miembro (sin el id de la región) y su combinación por id."""
    names = [combination.id for combination in region.combinations]
    case = check.case
    combination = names[int(case)] if case is not None and case.isdigit() and int(case) < len(names) else case
    return {"member": check.member.removeprefix(f"{region.id}/").removeprefix(region.id), "case": combination, **check_data(check)}


def _stm_model_data(analysis: RegionAnalysis, selection: TieSelection) -> dict[str, Any]:
    """El modelo de un análisis (la región o un escenario): nudos, miembros con sus fuerzas por combinación (kN, tracción
    positiva), placas, reacciones de los apoyos, barras de los tirantes con la selección y su cadena y las cadenas."""
    region, layout = analysis.region, analysis.layout
    data: dict[str, Any] = {"nodes": [], "members": [], "plates": [], "reactions": [], "ties": [], "chains": []}
    if layout is None:
        return data
    used = sorted({node for member in layout.members for node in member.nodes})
    data["nodes"] = [{"node": node, "x [mm]": significant(layout.nodes[node][0]), "y [mm]": significant(layout.nodes[node][1])}
                     for node in used]
    data["members"] = [{"bar": member.bar, "nodes": list(member.nodes), "kind": member.kind,
                        "forces [kN]": [significant(kN(force)) for force in member.forces],
                        "steel_area [mm2]": significant(member.steel_area or 0.0),
                        "concrete_area [mm2]": significant(member.concrete_area or 0.0)} for member in layout.members]
    data["plates"] = [{"label": label, "nodes": list(plate.nodes), "length [mm]": plate.length, "depth [mm]": plate.depth,
                       "direction": [significant(value) for value in plate.direction]}
                      for label, plate in zip(analysis.plate_labels, analysis.plates, strict=True)]
    data["reactions"] = [{"support": support, "combination": combination.id, "R [kN]": [significant(kN(value)) for value in force]}
                         for k, combination in enumerate(region.combinations)
                         for support, force in analysis.support_reactions(k).items()]
    data["ties"] = [{"bar": choice.bar, "nodes": list(choice.nodes), "Ats,req [mm2]": significant(choice.required),
                     "designation": choice.designation, "count": choice.count, "layers": choice.layers,
                     "As [mm2]": significant(choice.area),
                     "length [mm]": significant(choice.length), "fits": choice.fits, "override": choice.override,
                     "chain": choice.chain + 1, "end": choice.end}
                    for choice in selection.choices]
    data["chains"] = [{"chain": index + 1, "bars": list(chain.bars), "nodes": list(chain.nodes),
                       "deviation [deg]": round(chain.deviation, 3)} for index, chain in enumerate(selection.chains)]
    return data


def stm_method(region: StmRegion) -> str:
    """El método de las combinaciones (D-202): el declarado o, sin declarar (un solo escenario), joint."""
    return region.options.combinations or "joint"


def stm_region_data(checks: list[Check], analysis: RegionAnalysis, selection: TieSelection) -> dict[str, Any]:
    """Una región de bielas y tirantes (D-194): geometría, puntos proyectados (D-185), combinaciones, método de las
    combinaciones (D-202), flujo, el modelo (_stm_model_data) o, con escenarios, el de cada escenario (con sus
    verificaciones, sin el id de la región ni el del escenario en el miembro) y los tirantes envolventes, la designación
    común, avisos y verificaciones."""
    region = analysis.region
    geometry = {"thickness [mm]": region.thickness, "cover [mm]": region.cover, "grid_spacing [mm]": region.grid_spacing,
                "outline [mm]": [list(point) for point in region.outline],
                "openings [mm]": [[list(point) for point in opening] for opening in region.openings]}
    data: dict[str, Any] = {
        "id": region.id, "status": _status(checks), "geometry": geometry,
        "points": [{"label": point.label, "original [mm]": _point(point.original), "projected [mm]": _point(point.projected),
                    "offset [mm]": _point(point.offset)} for point in analysis.points],
        "combinations": [{"id": combination.id, "factors": dict(combination.factors)} for combination in region.combinations],
        "method": stm_method(region),
        "flow": _stm_flow(analysis),
        **_stm_model_data(analysis, selection), "common_designation": selection.common,
        "warnings": [*analysis.warnings, *selection.warnings],
        "checks": [_stm_check(region, check) for check in checks],
    }
    if analysis.proposed_mesh and region.mesh is not None:  # D-219
        data["proposed_mesh"] = {"layers": [{"designation": layer.designation, "spacing [mm]": significant(layer.spacing),
                                             "angle [deg]": layer.angle} for layer in region.mesh.layers],
                                 "planes": region.mesh.planes, "plane_spacing [mm]": significant(region.mesh.plane_spacing)}
    if not analysis.scenarios:
        return data
    scenarios = []
    for index, (part, own) in enumerate(zip(analysis.scenarios, selection.scenarios, strict=True)):
        label = f"E{index + 1}"
        prefix = f"{region.id}/{label}"
        mine = [replace(check, member=check.member.removeprefix(prefix).removeprefix("/"))
                for check in checks if check.member == prefix or check.member.startswith(f"{prefix}/")]
        scenarios.append({"id": f"{region.id} {label}", "scenario": label, "status": _status(mine), "geometry": geometry,
                          "combinations": [{"id": c.id, "factors": dict(c.factors)} for c in part.region.combinations],
                          "flow": _stm_flow(part), **_stm_model_data(part, own), "common_designation": own.common,
                          "warnings": list(part.warnings),
                          "checks": [{"member": check.member, "case": check.case, **check_data(check)} for check in mine]})
    data["scenarios"] = scenarios
    data["envelope"] = [{"tie": index + 1, "start [mm]": _point(item.tie.start), "end [mm]": _point(item.tie.end),
                         "Ats,req [mm2]": significant(item.tie.required),
                         "governing": f"E{item.tie.runs_data[item.tie.runs.index(item.tie.governing)].scenario + 1}",
                         "scenarios": sorted({f"E{run.scenario + 1}" for run in item.tie.runs_data}),
                         "designation": item.designation, "count": item.count, "layers": item.layers,
                         "As [mm2]": significant(item.area), "length [mm]": significant(item.tie.length), "fits": item.fits,
                         "override": item.override, "end": item.end} for index, item in enumerate(selection.envelope)]
    return data


Diagrams = dict[str, tuple[Envelope, list[Envelope]]]  # id de la zapata combinada → dirección principal y secundarias


def envelope_data(envelope: Envelope) -> dict[str, Any]:
    """Un diagrama envolvente en unidades de presentación (D-095): posiciones en mm, M en kN·m y V en kN (por metro en
    las aletas de la T invertida)."""
    return {"title": envelope.title, "per_metre": envelope.per_metre,
            "positions [mm]": [significant(value) for value in envelope.positions],
            "M max [kN-m]": [significant(kNm(value)) for value in envelope.moment_max],
            "M min [kN-m]": [significant(kNm(value)) for value in envelope.moment_min],
            "V max [kN]": [significant(kN(value)) for value in envelope.shear_max],
            "V min [kN]": [significant(kN(value)) for value in envelope.shear_min],
            "segments": [list(segment) for segment in envelope.segments],
            "marks": [{"position [mm]": significant(position), "label": label} for position, label in envelope.marks],
            "extremes": [{"quantity": quantity, "value": significant(kNm(value) if quantity.startswith("M") else kN(value)),
                          "position [mm]": significant(position), "case": case}
                         for quantity, value, position, case in envelope.extremes],
            "sections": [{"label": section.label, "position [mm]": significant(section.position),
                          "M max [kN-m]": significant(kNm(section.moment_max[0])), "M max case": section.moment_max[1],
                          "M min [kN-m]": significant(kNm(section.moment_min[0])), "M min case": section.moment_min[1],
                          "V max [kN]": significant(kN(section.shear_max[0])), "V max case": section.shear_max[1],
                          "V min [kN]": significant(kN(section.shear_min[0])), "V min case": section.shear_min[1]}
                         for section in envelope.sections]}


# id del muro → empuje de la estabilidad, empuje sobre la cara de la pantalla, diagramas de la pantalla, la puntera y el
# talón y presiones de cada caso (D-175)
# El empuje de la estabilidad y el de la pantalla, los diagramas, las presiones por caso y, con sismo (D-177), el empuje
# de cada caso sísmico con relleno: (caso, el de la estabilidad, el de la pantalla).
WallAnalysis = tuple[Thrust, Thrust, list[Envelope], list[CasePressures], list[tuple[str, Thrust, Thrust]]]
WallAnalyses = dict[str, WallAnalysis]


def _case_pressures_data(own: CasePressures) -> dict[str, Any]:
    """Las presiones de un caso sobre el muro (D-175, D-176) en kPa y, las fuerzas, en kN por metro; x desde el borde de
    la puntera y z desde la cara inferior de la base, en mm."""
    name, heel, foot, top = own.plane

    def point(value: tuple[float, float]) -> list[float]:
        return [significant(value[0]), significant(value[1])]

    data: dict[str, Any] = {
        "case": own.case, "kind": own.kind,
        "plane": {"name": name, "heel": heel, "foot [mm]": point(foot), "top [mm]": point(top),
                  "p soil [kPa]": significant(own.push[0] * 1e3), "p surcharge [kPa]": significant(own.push[1] * 1e3),
                  "angle [deg]": significant(math.degrees(own.push[2]))},
        "soil_polygon [mm]": [point(vertex) for vertex in own.soil],
        "sliver_polygon [mm]": [point(vertex) for vertex in own.sliver],
        "weights": [{"x [mm]": significant(x), "w [kPa]": significant(value * 1e3)} for x, value in own.weights],
        "concrete": {"stem [kPa]": significant(own.concrete[0] * 1e3), "base [kPa]": significant(own.concrete[1] * 1e3)},
        "forces": [{"name": force, "Fx [kN]": significant(fx), "Fz [kN]": significant(fz), "x [mm]": significant(x),
                    "z [mm]": significant(z)} for force, fx, fz, x, z in own.forces],
        "soil": None, "resultant": None}
    if own.reaction is not None:
        q_toe, q_heel, (low, high) = own.reaction
        data["soil"] = {"q puntera [kPa]": significant(q_toe * 1e3), "q talon [kPa]": significant(q_heel * 1e3),
                        "contact [mm]": [significant(low), significant(high)]}
    if own.resultant is not None:
        data["resultant"] = {"x [mm]": significant(own.resultant[0]), "N [kN]": significant(own.resultant[1])}
    return data


def _thrust_data(thrust: Thrust) -> dict[str, Any]:
    """El empuje sin factores por franja de 1 m (D-173): el plano, el coeficiente, P_a y sus componentes, su punto
    (desde el borde de la puntera y la cara inferior de la base) y el suelo que cuenta como peso."""
    plane = thrust.plane
    per_m = _WALL_STRIP
    return {"plano": plane.name, "talon": plane.heel, "K [-]": significant(thrust.coefficient),
            "Pa [kN]": significant(kN(thrust.force * per_m)), "Ph [kN]": significant(kN(thrust.horizontal * per_m)),
            "Pv [kN]": significant(kN(thrust.vertical * per_m)), "x [mm]": significant(thrust.point[0]),
            "y [mm]": significant(thrust.point[1]), "altura del plano [mm]": significant(plane.height),
            "delta [deg]": significant(math.degrees(plane.delta)), "eta [deg]": significant(math.degrees(plane.eta)),
            "theta_v [deg]": significant(math.degrees(plane.theta_v)),
            "W suelo [kN]": significant(kN(thrust.soil_weight * per_m)), "invalida": thrust.blocked}


def _seismic_thrust_data(case: str, stability: Thrust, stem: Thrust) -> dict[str, Any]:
    """El empuje sísmico de un caso sin factores por franja de 1 m (D-177): kh y kv con su signo, θ', η_s, el plano de la
    estabilidad, Kae, Pae y el incremento ΔPae con su punto; en la pantalla, Kae y el incremento horizontal."""
    own, face = stability.seismic, stem.seismic
    assert own is not None and face is not None
    per_m = _WALL_STRIP
    h, v, (x, z) = own.increment
    return {"case": case, "kh [-]": own.kh, "kv [-]": own.kv, "theta [deg]": significant(math.degrees(own.theta)),
            "eta_s [deg]": significant(math.degrees(own.eta)), "plano": stability.plane.name, "talon": stability.plane.heel,
            "Kae [-]": significant(own.coefficient), "Pae [kN]": significant(kN(own.force * per_m)),
            "dPae H [kN]": significant(kN(h * per_m)), "dPae V [kN]": significant(kN(v * per_m)), "x [mm]": significant(x),
            "y [mm]": significant(z), "Kae pantalla [-]": significant(face.coefficient),
            "dPae H pantalla [kN]": significant(kN(face.increment[0] * per_m)), "invalida": stability.blocked or stem.blocked}


def _outline_data(wall: RetainingWall) -> dict[str, Any]:
    """El corte del muro para las figuras (D-176): el contorno del concreto (la base con la llave, la pantalla), C (la
    corona de la cara en contacto con el relleno), B (la superficie sobre el extremo del talón) y la llave."""
    section = wall_section(wall)
    (f0, f1), (b0, b1) = section.front, section.back
    bottom: list[tuple[float, float]] = [(0.0, 0.0)]
    if section.key is not None:
        x, width, depth = section.key
        bottom += [(x, 0.0), (x, -depth), (x + width, -depth), (x + width, 0.0)]
    outline = [*bottom, (section.width, 0.0), (section.width, section.hb), (b0, section.hb), (b1, section.top),
               (f1, section.top), (f0, section.hb), (0.0, section.hb)]
    return {"outline": [[significant(x), significant(z)] for x, z in dict.fromkeys(outline)],
            "contact": [significant(value) for value in section.contact],
            "above_heel_end": [significant(value) for value in section.above_heel_end],
            **({"shear_key": {"position": wall.shear_key.position, "width": wall.shear_key.width, "depth": wall.shear_key.depth}}
               if wall.shear_key is not None else {})}


def retaining_wall_data(wall: RetainingWall, checks: list[Check],
                        analysis: WallAnalysis | None) -> dict[str, Any]:
    """Un muro de contención (D-173): geometría, teoría del empuje declarada, refuerzo, casos, empujes calculados, sus
    verificaciones y los diagramas envolventes (D-175), por franja de 1 m."""
    pressure = wall.earth_pressure
    data: dict[str, Any] = {
        "id": wall.id, "quantity": wall.quantity, "status": _status(checks),
        "geometry [mm]": {"stem_height": wall.stem_height, "stem_thickness": wall.stem_thickness, "toe": wall.toe,
                          "heel": wall.heel, "base_thickness": wall.base_thickness, "backfill_height": wall.backfill_height,
                          "stem_cover": wall.stem_cover, "base_cover": wall.base_cover, "base_width": wall.base_width,
                          "retained_height": wall_section(wall).retained_height,
                          **({"stem_thickness_top": wall.stem_thickness_top, "stem_front_batter": wall.stem_front_batter}
                             if wall.stem_thickness_top is not None else {}),
                          **_outline_data(wall)},
        "earth_pressure": {"state": pressure.state, "method": pressure.method, "coefficient": pressure.coefficient,
                           "ocr": pressure.ocr,
                           "wall_friction_angle [deg]": None if pressure.wall_friction_angle is None
                           else significant(math.degrees(pressure.wall_friction_angle))},
        # D-176: el talud y la sobrecarga del relleno, solo si se declaran.
        **({"backfill": {"slope [deg]": significant(math.degrees(wall.backfill_slope)),
                         "surcharge [kPa]": None if wall.surcharge is None else significant(wall.surcharge * 1e3)}}
           if wall.backfill_slope or wall.surcharge is not None else {}),
        **({"seismic": wall.seismic.model_dump(exclude_none=True)} if wall.seismic is not None else {}),  # D-177
        "reinforcement": {"stem": wall.stem.model_dump(exclude_none=True), "base": wall.base.model_dump(exclude_none=True),
                          **({"shear_key": wall.shear_key.model_dump()} if wall.shear_key is not None else {})},
        "cases": [case.model_dump(exclude_defaults=True) for case in wall.cases],  # sin backfill = true (D-177)
        # Como en las zapatas, cada verificación lleva su caso (None si vale para todo el muro).
        "checks": [{**check_data(check), "case": check.case} for check in checks],
    }
    if analysis is not None:
        stability, stem, diagrams, pressures, seismic = analysis
        data["thrust"] = {"estabilidad": _thrust_data(stability), "pantalla": _thrust_data(stem)}
        if seismic:  # D-177
            data["seismic_thrust"] = [_seismic_thrust_data(*own) for own in seismic]
        if diagrams:
            data["diagrams"] = [envelope_data(envelope) for envelope in diagrams]
        data["case_pressures"] = [_case_pressures_data(own) for own in pressures]
    return data


def _retaining_soil_data(soil: RetainingSoil) -> dict[str, Any]:
    """El suelo del muro (D-173), en unidades de presentación."""
    return {"gamma relleno [kN/m3]": significant(soil.unit_weight_backfill / N_MM3_PER_KN_M3),
            "phi [deg]": significant(math.degrees(soil.friction_angle)),
            "c [kPa]": None if soil.cohesion is None else significant(soil.cohesion / MPA_PER_KPA),
            "Kp [-]": soil.passive_coefficient,
            "gamma frente [kN/m3]": None if soil.unit_weight_front is None else significant(soil.unit_weight_front / N_MM3_PER_KN_M3),
            "gamma concreto [kN/m3]": significant(soil.unit_weight_concrete / N_MM3_PER_KN_M3),
            "qa [kPa]": significant(soil.allowable_pressure / MPA_PER_KPA), "contacto minimo [-]": soil.min_contact_fraction,
            "mu [-]": soil.friction_coefficient, "FS deslizamiento [-]": soil.sliding_safety_factor,
            "FS volcamiento [-]": soil.overturning_safety_factor,
            # D-177: los de los casos con sismo y los de construcción, solo si se declaran.
            **({"FS deslizamiento sismo [-]": soil.sliding_safety_factor_seismic,
                "FS volcamiento sismo [-]": soil.overturning_safety_factor_seismic,
                "contacto minimo sismo [-]": soil.min_contact_fraction_seismic,
                "factor qa sismo [-]": soil.seismic_bearing_factor}
               if soil.sliding_safety_factor_seismic is not None else {}),
            **({"FS deslizamiento construccion [-]": soil.sliding_safety_factor_construction,
                "FS volcamiento construccion [-]": soil.overturning_safety_factor_construction}
               if soil.sliding_safety_factor_construction is not None else {})}


StmAnalyses = dict[str, tuple[RegionAnalysis, TieSelection]]  # id de la región → su flujo y la selección de tirantes (D-194)


def build_results(project: Project | None, checks: tuple[Check, ...], version: str,
                  computed: tuple[Diagrams, dict[str, CapAnalysis], WallAnalyses, StmAnalyses] | None = None) -> dict[str, Any]:
    """Resultado completo; si la entrada no cargó, solo la validación. computed: lo que el motor ya calculó con el
    dominio, los diagramas envolventes de las zapatas combinadas (D-095), el análisis de cada cabezal (D-138), los
    empujes y los diagramas de cada muro (D-173, D-175) y el flujo de cada región de bielas y tirantes (D-194)."""
    diagrams, analyses, walls, regions = computed or ({}, {}, {}, {})
    validation, station_checks = checks[0], checks[1:]
    results: dict[str, Any] = {
        "software": {"name": "structurelab-rc", "version": version},
        "status": _status(list(checks)),
        "validation": check_data(validation),
    }
    if project is None:
        return results
    results["project"] = {
        "description": project.description,
        "profile": project.profile,
        "seismic": project.seismic.model_dump(),
        "materials": {"fc [MPa]": project.materials.fc, "fy [MPa]": project.materials.fy, "fyt [MPa]": project.materials.fyt,
                      "concrete": project.materials.concrete, "coating": project.materials.coating,
                      **({} if project.materials.max_aggregate is None else {"max_aggregate [mm]": project.materials.max_aggregate})},
        "materials_used": _materials_used(project),
    }
    members = []
    for member in project.members:
        own = [check for check in station_checks if check.member == member.id]
        stations = []
        for station in member.stations:
            here = [check for check in own if check.z == station.z and check.case == station.case]
            data = [check_data(check) for check in here]
            stations.append({"z [mm]": station.z, "case": station.case, "status": _status(here),
                             "demands": _demands_data(station.demands),
                             "layout": station.layout.model_dump(mode="json", by_alias=True, exclude=_BEAM_UNUSED),
                             "checks": data})
        members.append({
            "id": member.id,
            "type": member.type,
            "length [mm]": member.length,
            "deep_beam": member.deep_beam,
            "section": member.section.model_dump(exclude_none=True),
            "status": _status(own),
            "stations": stations,
        })
    results["members"] = members
    if (project.footings or project.combined_footings) and project.soil is not None:
        soil = project.soil
        results["soil"] = {"qa [kPa]": significant(soil.allowable_pressure / MPA_PER_KPA),
                           "contacto minimo [-]": soil.min_contact_fraction,
                           "gamma concreto [kN/m3]": significant(soil.unit_weight_concrete / N_MM3_PER_KN_M3),
                           "gamma relleno [kN/m3]": significant(soil.unit_weight_fill / N_MM3_PER_KN_M3),
                           "mu [-]": soil.friction_coefficient, "ca [kPa]": significant(soil.adhesion / MPA_PER_KPA),
                           "Kp [-]": soil.passive_coefficient, "c [kPa]": significant(soil.cohesion / MPA_PER_KPA),
                           "fp [-]": soil.passive_factor, "FS deslizamiento [-]": soil.sliding_safety_factor,
                           "FS deslizamiento sismo [-]": soil.sliding_safety_factor_seismic,
                           "FS volcamiento [-]": soil.overturning_safety_factor,
                           "FS volcamiento sismo [-]": soil.overturning_safety_factor_seismic,
                           "factor sismo qa [-]": soil.seismic_bearing_factor}
        results["footings"] = [footing_data(footing, soil, [check for check in station_checks if check.member == footing.id])
                               for footing in project.footings]
        if project.combined_footings:
            results["combined_footings"] = [
                combined_footing_data(footing, soil, [check for check in station_checks if check.member == footing.id],
                                      (diagrams or {}).get(footing.id))
                for footing in project.combined_footings]
    if project.pile_caps and project.pile_soil is not None:
        pile_soil = project.pile_soil
        results["soil"] = {"gamma concreto [kN/m3]": significant(pile_soil.unit_weight_concrete / N_MM3_PER_KN_M3),
                           "gamma relleno [kN/m3]": significant(pile_soil.unit_weight_fill / N_MM3_PER_KN_M3),
                           "Qa compresion [kN]": significant(kN(pile_soil.pile_capacity_compression)),
                           "Qa traccion [kN]": _optional_kn(pile_soil.pile_capacity_tension),
                           "Qa lateral [kN]": _optional_kn(pile_soil.pile_capacity_lateral),
                           "factor sismo [-]": pile_soil.seismic_capacity_factor, "eficiencia grupo [-]": pile_soil.group_efficiency,
                           "excentricidad maxima [mm]": pile_soil.max_eccentricity}
        results["pile_caps"] = [pile_cap_data(cap, pile_soil, [check for check in station_checks if check.member == cap.id],
                                              analyses[cap.id])
                                for cap in project.pile_caps]
    if project.retaining_walls and project.retaining_soil is not None:
        results["retaining_soil"] = _retaining_soil_data(project.retaining_soil)
        results["retaining_walls"] = [retaining_wall_data(wall, [check for check in station_checks if check.member == wall.id],
                                                          walls.get(wall.id))
                                      for wall in project.retaining_walls]
    if project.stm_regions:  # D-194
        results["stm_regions"] = [stm_region_data([check for check in station_checks if check.member == region.id
                                                   or check.member.startswith(f"{region.id}/")], *regions[region.id])
                                  for region in project.stm_regions if region.id in regions]
    return results


def _cost(pricing: tuple[Prices, float], concrete: float, steel: float) -> dict[str, float]:
    """Costo del concreto (m³) y del acero (kg) con los precios declarados y el f'c del proyecto (D-228)."""
    prices, fc = pricing
    parts = {"concrete": concrete * prices.concrete(fc), "steel": steel * prices.steel_per_kg}
    return {name: round(value, 2) for name, value in (parts | {"total": sum(parts.values())}).items()}


def detailing_data(unit: Unit, concrete: float, stock: float, pricing: tuple[Prices, float] | None = None) -> dict[str, Any]:
    """Cartilla del tipo de un elemento (D-125, D-159): el tipo, sus elementos y N; una fila por marca de una unidad con su
    forma (D-150), sus dimensiones (el tramo A y la longitud de cada gancho, D-147), la longitud de corte y el peso; el
    acero por designación, el total y el volumen de concreto (m³) de una unidad; y en total, lo mismo para las N unidades.
    Con pricing (los precios y el f'c, D-228), además el costo de una unidad y el de las N."""
    rows = list(unit.rows)
    by_designation = totals(rows)
    many = scaled(rows, unit.quantity)
    many_by_designation = totals(many)
    steel, many_steel = sum(by_designation.values()), sum(many_by_designation.values())
    costs = {} if pricing is None else {
        "prices": {"concrete_per_m3": pricing[0].concrete(pricing[1]), "steel_per_kg": pricing[0].steel_per_kg},
        "cost": _cost(pricing, concrete, steel)}
    total_costs = {} if pricing is None else {"cost": _cost(pricing, concrete * unit.quantity, many_steel)}
    return {
        "element": unit.name,
        "members": list(unit.members),
        "units": unit.quantity,
        "stock_length [mm]": stock,
        "rows": [{"mark": row.mark, "group": row.piece.group, "designation": row.piece.designation, "shape": row.piece.shape,
                  "count": row.piece.count, "dimensions [mm]": {name: round_up(value) for name, value in row.piece.dimensions},
                  "cut_length [mm]": row.piece.cut_length, "mass [kg/m]": row.piece.mass_kg_m,
                  "mass [kg]": round(row.mass, 1), "note": row.piece.note} for row in rows],
        "steel_by_designation [kg]": {designation: round(mass, 1) for designation, mass in by_designation.items()},
        "steel [kg]": round(steel, 1),
        "concrete [m3]": round(concrete, 3),
        **costs,
        "total": {
            "rows": [{"mark": row.mark, "count": row.piece.count, "mass [kg]": round(row.mass, 1)} for row in many],
            "steel_by_designation [kg]": {designation: round(mass, 1) for designation, mass in many_by_designation.items()},
            "steel [kg]": round(many_steel, 1),
            "concrete [m3]": round(concrete * unit.quantity, 3),
            **total_costs,
        },
    }


def detailing_csv(results: dict[str, Any]) -> str:
    """La cartilla de cada tipo (D-159), separada por punto y coma (entre comillas los campos que lo contienen): las filas
    de una unidad con sus unidades N, la cantidad y el peso de las N unidades."""
    buffer = io.StringIO()
    writer = csv.writer(buffer, delimiter=";", lineterminator="\n")
    writer.writerow(["elemento", "marca", "grupo", "barra", "forma", "cantidad", "dimensiones (mm)", "longitud de corte (mm)",
                     "peso (kg)", "unidades", "cantidad total", "peso total (kg)", "nota"])
    written: set[str] = set()
    kinds = ("footings", "combined_footings", "pile_caps", "retaining_walls", "stm_regions")  # muros (D-175), regiones (D-196)
    for footing in [entry for kind in kinds for entry in results.get(kind, [])]:
        data = footing.get("detailing")
        if not data or data["element"] in written:
            continue
        written.add(data["element"])
        for row, total in zip(data["rows"], data["total"]["rows"], strict=True):
            dimensions = " ".join(f"{name}={value:.0f}" for name, value in row["dimensions [mm]"].items())
            writer.writerow([data["element"], row["mark"], row["group"], row["designation"], row["shape"], row["count"], dimensions,
                             f"{row['cut_length [mm]']:.0f}", f"{row['mass [kg]']:.1f}", data["units"], total["count"],
                             f"{total['mass [kg]']:.1f}", row["note"]])
    return buffer.getvalue()
