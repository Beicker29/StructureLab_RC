"""Modelo neutro de la memoria de cálculo (D-068): bloques por elemento, construidos solo a partir del resultado.

Cada elemento (viga o zapata) tiene capítulos fijos; lo que no corresponde dice "No aplica" y lo que el programa no
calcula dice "Falta implementación". El texto (text.py) y el PDF (pdf.py) dibujan los mismos bloques. Vigas y zapatas
comparten la verificación gobernante, el detalle de cada verificación, la tabla de requisitos y los índices DCR; solo
cambia cómo se ubica una verificación (estación de la viga o caso de carga de la zapata).

Bloques: title, summary, h1, h2, table, kv, p, note y alert (diccionarios con "kind").

El paquete tiene un módulo por elemento y common.py con lo compartido; aquí, las figuras y la memoria de cada elemento
de un resultado (report_documents).
"""

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from structurelab_rc.reporting.document.beam import beam_document
from structurelab_rc.reporting.document.combined import combined_document
from structurelab_rc.reporting.document.common import Block, DrawingFigure, _status_text
from structurelab_rc.reporting.document.footing import footing_document
from structurelab_rc.reporting.document.pile_cap import pile_cap_document
from structurelab_rc.reporting.document.retaining_wall import retaining_wall_document
from structurelab_rc.reporting.document.stm import stm_document


@dataclass(frozen=True)
class Figures:
    """Las figuras de la memoria por id de elemento: la presión en planta de las zapatas, los diagramas de las combinadas
    y de los muros y las presiones de cada caso de los muros (D-175)."""

    pressure: dict[str, Path] = field(default_factory=dict)
    diagrams: dict[str, list[Path]] = field(default_factory=dict)
    loads: dict[str, list[Path]] = field(default_factory=dict)
    stm: dict[str, list[Path]] = field(default_factory=dict)  # D-195: el modelo de cada región de bielas y tirantes
    caps: dict[str, list[tuple[Path, float]]] = field(default_factory=dict)  # D-200: el STM de cada cabezal, planta y alzado

def report_documents(results: dict[str, Any], *, full: bool = False, figures: Figures | None = None,
                     drawings: dict[str, list[DrawingFigure]] | None = None) -> list[list[Block]]:
    """Una memoria por elemento (vigas y luego zapatas); con la entrada inválida, una memoria corta de validación."""
    if "project" not in results:
        validation = results["validation"]
        return [[{"kind": "title", "element": "Validación de entrada", "meta": [], "status": results["status"],
                  "status_text": _status_text(results["status"]), "ratio": None},
                 {"kind": "p", "text": "La entrada no es válida:"},
                 *({"kind": "alert", "text": f"[{error['code']}] {error['message']}"} for error in validation["errors"])]]
    own = figures or Figures()
    documents = [beam_document(results, member, full) for member in results["members"]]
    documents += [footing_document(results, footing, full, own.pressure.get(footing["id"]), _drawn(drawings, footing))
                  for footing in results.get("footings", [])]
    documents += [combined_document(results, footing, full, (own.pressure.get(footing["id"]), own.diagrams.get(footing["id"])),
                                    _drawn(drawings, footing))
                  for footing in results.get("combined_footings", [])]
    documents += [pile_cap_document(results, cap, full, _drawn(drawings, cap), own.caps.get(cap["id"]))
                  for cap in results.get("pile_caps", [])]
    documents += [retaining_wall_document(results, wall, full, (own.loads.get(wall["id"]), own.diagrams.get(wall["id"])),
                                          _drawn(drawings, wall))
                  for wall in results.get("retaining_walls", [])]
    documents += [stm_document(results, region, full, own.stm.get(region["id"]), _drawn(drawings, region),  # D-194 a D-196
                               scenario_figures={item["id"]: own.stm.get(item["id"], []) for item in region.get("scenarios", [])})
                  for region in results.get("stm_regions", [])]
    return documents

def _drawn(drawings: dict[str, list[DrawingFigure]] | None, entry: dict[str, Any]) -> list[DrawingFigure] | None:
    """Las vistas del refuerzo de un elemento: las de su tipo, que se dibuja una vez (D-159)."""
    return (drawings or {}).get((entry.get("detailing") or {}).get("element", entry["id"]))
