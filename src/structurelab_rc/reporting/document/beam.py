"""Memoria de la viga (D-068)."""

from collections.abc import Callable
from typing import Any

from structurelab_rc.reporting.document.common import (
    _CHAPTER_TITLES,
    Block,
    Located,
    _assemble,
    _chapter,
    _dcr,
    _deep_alert,
    _layers,
    _materials,
    _notes,
    _requirements,
    _stirrups,
    _summary,
    _title,
)
from structurelab_rc.reporting.glossary import number, unit_of

_BEAM_CONVENTIONS = (
    "Las fuerzas llegan mayoradas; la aplicación no genera combinaciones (D-003).",
    "Ejes de ETABS: X = eje 3, Y = eje 2 (hacia arriba), Z = eje 1. Mu (M3) positivo comprime la cara superior y M2 "
    "positivo comprime la cara +3 (D-044).",
    "Flexión con Pn = Pu y momentos respecto al centroide bruto (D-024); resistencia biaxial con la sección completa y "
    "deformación neta de tracción en los estados M3, M2 y biaxial (D-046).",
    "d no menor que 0.8h en As,min, cortante y torsión (D-043); en el cortante V3, no menor que 0.8bw (D-047).",
    "La torsión se desprecia si Tu < φTth; si no, se verifica combinada con el cortante (D-037). Las barras de piel "
    "cuentan como Aℓ y las de torsión en las caras laterales como piel (D-090).",
    "Viga de gran altura: la declara el usuario (deep_beam); se verifican el límite de sección, el refuerzo distribuido "
    "transversal y longitudinal, su separación y las cortinas donde el perfil las pide (D-089).",
)


_BEAM_LIMITATIONS = (
    "Servicio: la separación por fisuración se verifica (D-081); espesor mínimo y deflexiones, falta implementación "
    "(subfase 2D, D-017, D-039).",
    "Vigas de gran altura: la resistencia por análisis no lineal o puntal-tensor (ACI 9.9.1.2 y capítulo 23, NSR-10 "
    "C.11.7.2 y Apéndice C-A), el desarrollo en los apoyos simples (ACI 9.9.4.5 y 9.9.4.6, NSR-10 C.12.10.6) y el pandeo "
    "lateral (NSR-10 C.10.7.2) no se verifican (D-089).",
    "Torsión de compatibilidad (Tu reducido a φTcr) y reducción de Aℓ en la zona comprimida: falta implementación.",
    "Torsión: la prolongación (bt + d) del refuerzo, el desarrollo de Aℓ en los extremos y el gancho de 135° de los "
    "estribos cerrados no se verifican (D-088).",
    "Secciones huecas a torsión: no cubiertas.",
    "Requisitos sísmicos de vigas (Fase 3): falta implementación.",
)


def _beam_geometry(member: dict[str, Any]) -> list[Block]:
    section = member["section"]
    names = {"bw": "Ancho del alma (bw)", "h": "Altura total (h)", "cover": "Recubrimiento libre a los estribos",
             "hf": "Espesor del ala (hf)", "overhang_x_neg": "Saliente del ala hacia −3", "overhang_x_pos": "Saliente del ala hacia +3"}
    rows = [["Longitud del miembro (L)", number(member["length [mm]"], "mm"), "mm", "Dato del usuario"]]
    rows += [[label, number(section[key], "mm"), "mm", "Dato del usuario"] for key, label in names.items() if key in section]
    reinforcement = [[f"{station['z [mm]']:.0f}", station["case"] or "–", _layers(station["layout"]), _stirrups(station["layout"])]
                     for station in member["stations"]]
    return [{"kind": "table", "headers": ["Propiedad", "Valor", "Unidad", "Fuente"], "rows": rows},
            {"kind": "p", "text": "Armado por estación (profundidad de cada capa desde la fibra superior):"},
            {"kind": "table", "headers": ["z (mm)", "Caso", "Capas longitudinales", "Estribos"], "rows": reinforcement}]

def _beam_demands(member: dict[str, Any]) -> list[Block]:
    keys = ("Pu [kN]", "Mu [kN-m]", "M2 [kN-m]", "Vu [kN]", "V3 [kN]", "Tu [kN-m]")
    rows = [[f"{station['z [mm]']:.0f}", station["case"] or "–",
             *(number(station["demands"].get(key), unit_of(key)[1]) for key in keys)] for station in member["stations"]]
    headers = ["z (mm)", "Caso", *(f"{unit_of(key)[0]} ({unit_of(key)[1]})" for key in keys)]
    return [{"kind": "p", "text": "Fuerzas mayoradas; Pu > 0 en compresión."}, {"kind": "table", "headers": headers, "rows": rows}]

def beam_document(results: dict[str, Any], member: dict[str, Any], full: bool) -> list[Block]:
    items: list[Located] = [(f"z = {station['z [mm]']:.0f} mm, caso {station['case'] or '–'}", check)
                            for station in member["stations"] for check in station["checks"]]
    head = [_title(f"Viga {member['id']}", results, [("Estaciones", str(len(member["stations"])))], items, member["status"]),
            _summary(items), *_deep_alert(member.get("deep_beam", False), "La viga")]
    chapters: list[tuple[str, Callable[[str], list[Block]]]] = [
        ("Propiedades mecánicas de los materiales", lambda _: _materials(results)),
        ("Propiedades geométricas y armado", lambda _: _beam_geometry(member)),
        ("Solicitaciones", lambda _: _beam_demands(member)),
        (_CHAPTER_TITLES["requirements"], lambda n: _requirements(items, n)),
        ("Revisión de condiciones de servicio",
         lambda _: [{"kind": "p", "text": "Falta implementación: fisuración, espesor mínimo y deflexiones (subfase 2D)."}]),
        (_CHAPTER_TITLES["flexure"], lambda n: _chapter("flexure", n, items, full)),
        (_CHAPTER_TITLES["shear"], lambda n: _chapter("shear", n, items, full)),
        (_CHAPTER_TITLES["torsion"], lambda n: _chapter("torsion", n, items, full)),
        ("Índices DCR", lambda _: _dcr(items)),
        ("Notas y limitaciones", lambda _: _notes(results, _BEAM_CONVENTIONS, _BEAM_LIMITATIONS)),
    ]
    return _assemble(head, chapters)
