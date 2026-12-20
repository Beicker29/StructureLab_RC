"""Memoria de la zapata aislada (D-068, D-080)."""

from collections.abc import Callable
from pathlib import Path
from typing import Any

from structurelab_rc.reporting.document.common import (
    _CHAPTER_TITLES,
    Block,
    DrawingFigure,
    Located,
    _assemble,
    _chapter,
    _dcr,
    _detailing_chapter,
    _dowel_text,
    _loads_table,
    _mat_text,
    _materials,
    _notes,
    _properties_rows,
    _punching_corners,
    _requirements,
    _soil_pressures,
    _soil_rows,
    _summary,
    _title,
)
from structurelab_rc.reporting.glossary import number

_FOOTING_CONVENTIONS = (
    "Las fuerzas de la columna llegan como casos de servicio y mayorados, cada uno con los factores de carga muerta y "
    "viva de su combinación; la aplicación no genera combinaciones (D-052, D-057).",
    "Ejes globales de ETABS con origen en el centroide de la base: X a lo largo de lx, Y a lo largo de ly, Z hacia "
    "arriba. Las fuerzas son las de la columna sobre la zapata, en la base de la columna (D-052, D-055).",
    "Presión del suelo lineal y sin tracción bajo zapata rígida según Bellos y Bakas (2017) (D-053). qa es la presión "
    "admisible bruta: incluye los pesos propios y las sobrecargas (D-056, D-057).",
    "El contacto con el suelo se verifica con los casos de servicio; un caso sin equilibrio es NO CUMPLE (D-052, D-054).",
    "Verificación estructural con la carga neta de cada caso mayorado: flexión en las caras de la columna, cortante a d "
    "de la cara y punzonamiento a d/2 con transferencia de momento en los dos ejes (D-061, D-063).",
    "Transferencia de momento por flexión (ACI 8.4.2.2, NSR-10 C.11.11.7.1 y C.13.5.3): γf·Msc frente a la malla inferior "
    "dentro de bslab; no se suma al momento de la zapata y su parte negativa la debe tomar la viga de cimentación (D-087).",
    "Desarrollo con ψe según el recubrimiento declarado, ψcc en ganchos y el factor As requerido/As suministrado solo "
    "donde el perfil lo permite con el nivel sísmico declarado; ψr = 1.0 (D-071).",
    "Deslizamiento (fricción, adherencia sobre el área en contacto y pasiva afectada por su factor) y volcamiento con los "
    "casos de servicio y los factores de seguridad declarados por el usuario, sísmicos en los casos marcados (D-070).",
)


_FOOTING_LIMITATIONS = (
    "El pedestal no aporta empuje pasivo: el pasivo solo actúa sobre el espesor de la zapata (decisión del usuario, "
    "D-092).",
    "Nivel freático: falta implementación; la presión, el contacto, el deslizamiento y el volcamiento se calculan sin agua "
    "(sin subpresión ni pesos sumergidos) (D-092).",
    "Momento negativo sin malla superior como concreto simple solo donde el perfil lo permite con el nivel sísmico; la "
    "excepción de viviendas de una o dos familias de hasta tres pisos no se aplica en este repositorio (D-072, D-092).",
    "Aplastamiento del lado de la columna, empalme de los pasadores y tracción en la interfaz: se verificarán con las "
    "columnas (D-059).",
    "Medianeras con viga de amarre, rotadas, escalonadas, losas de cimentación y pilotes: no cubiertas.",
)


def _footing_geometry(results: dict[str, Any], footing: dict[str, Any]) -> list[Block]:
    g = footing["geometry [mm]"]
    column = g["column"]
    rows = [["Largo a lo largo de X (lx)", number(g["lx"], "mm"), "mm"], ["Ancho a lo largo de Y (ly)", number(g["ly"], "mm"), "mm"],
            ["Espesor (h)", number(g["h"], "mm"), "mm"], ["Recubrimiento libre de las mallas", number(g["cover"], "mm"), "mm"],
            ["Columna a lo largo de X (cx)", number(column["cx"], "mm"), "mm"],
            ["Columna a lo largo de Y (cy)", number(column["cy"], "mm"), "mm"],
            ["Desplazamiento de la columna en X", number(column["offset_x"], "mm"), "mm"],
            ["Desplazamiento de la columna en Y", number(column["offset_y"], "mm"), "mm"],
            ["Altura del pedestal", number(g["pedestal_height"], "mm"), "mm"], ["Altura del relleno", number(g["fill_height"], "mm"), "mm"],
            ["Sobrecarga muerta (qD)", number(g["surcharge_dead [kN/m2]"], "kN/m²"), "kN/m²"],
            ["Sobrecarga viva (qL)", number(g["surcharge_live [kN/m2]"], "kN/m²"), "kN/m²"]]
    soil_rows = _soil_rows(results)
    properties = _properties_rows(footing)
    dowels = column.get("dowels")
    reinforcement = [["Malla inferior", _mat_text(footing["reinforcement"]["bottom"])],
                     ["Malla superior", _mat_text(footing["reinforcement"]["top"])],
                     ["Pasadores", _dowel_text(dowels)]]
    return [{"kind": "table", "headers": ["Dimensión (dato del usuario)", "Valor", "Unidad"], "rows": rows},
            {"kind": "table", "headers": ["Suelo y pesos (dato del usuario)", "Valor", "Unidad"], "rows": soil_rows},
            {"kind": "p", "text": "Propiedades calculadas a partir de las dimensiones (nunca declaradas):"},
            {"kind": "table", "headers": ["Propiedad", "Valor", "Unidad"], "rows": properties},
            {"kind": "table", "headers": ["Refuerzo", "Descripción"], "rows": reinforcement}]

def _footing_demands(footing: dict[str, Any], figure: Path | None = None) -> list[Block]:
    blocks: list[Block] = [{"kind": "p", "text": "Fuerzas de la columna sobre la zapata, en la base de la columna; P > 0 en compresión."}]
    for kind, title in (("service", "Casos de servicio"), ("factored", "Casos mayorados")):
        loads = [load for load in footing["loads"] if load["kind"] == kind]
        blocks.append({"kind": "h2", "text": title})
        if not loads:
            blocks.append({"kind": "p", "text": "No aplica: ningún caso de este tipo."})
            continue
        blocks.append(_loads_table(loads))
    return blocks + _soil_pressures(footing, figure)

def _beam_moments(footing: dict[str, Any]) -> list[Block]:
    """Momentos γf·Msc negativos que la zapata no resiste con malla superior ni concreto simple: los debe tomar la viga de
    cimentación (D-087); se listan para que el analista los lleve al diseño de la viga."""
    moments = footing.get("foundation_beam_moments", [])
    if not moments:
        return [{"kind": "p", "text": "La parte negativa de γf·Msc la resiste la zapata en todos los casos (malla superior o "
                                      "concreto simple)."}]
    rows = [[item["case"], item["column"] or "–", item["beam_direction"], number(item["M [kN-m]"], "kN·m")] for item in moments]
    return [{"kind": "h2", "text": "Momentos para la viga de cimentación"},
            {"kind": "table", "headers": ["Caso", "Columna", "Dirección de la viga", "M para la viga (kN·m)"], "rows": rows},
            {"kind": "note", "text": "Parte negativa del momento transferido por flexión que la zapata no resiste con la malla superior "
                                     "ni con el concreto simple: la debe tomar la viga de cimentación; no se suma al momento de la "
                                     "zapata ni se verifica aquí (ACI 8.4.2.2, NSR-10 C.13.5.3; D-087)."}]

def _beam_alert(footing: dict[str, Any]) -> list[Block]:
    """Aviso al comienzo de la memoria si hay momentos que debe tomar la viga de cimentación (D-087)."""
    moments = footing.get("foundation_beam_moments", [])
    if not moments:
        return []
    largest = max(item["M [kN-m]"] for item in moments)
    return [{"kind": "alert", "tone": "danger",
             "text": f"La viga de cimentación debe tomar momentos transferidos por la columna (hasta "
                     f"{number(largest, 'kN·m')} kN·m): ver la tabla \"Momentos para la viga de cimentación\" "
                     "en el capítulo de punzonamiento (D-087)."}]

def footing_document(results: dict[str, Any], footing: dict[str, Any], full: bool, figure: Path | None = None,
                     drawings: list[DrawingFigure] | None = None) -> list[Block]:
    items: list[Located] = [(f"caso {check['case']}" if check.get("case") else "toda la zapata", check) for check in footing["checks"]]
    counts = {kind: sum(1 for load in footing["loads"] if load["kind"] == kind) for kind in ("service", "factored")}
    meta = [("Casos de carga", f"{counts['service']} de servicio y {counts['factored']} mayorados")]
    head = [_title(f"Zapata {footing['id']}", results, meta, items, footing["status"]), _summary(items), *_beam_alert(footing)]
    chapters: list[tuple[str, Callable[[str], list[Block]]]] = [
        ("Propiedades mecánicas de los materiales", lambda _: _materials(results)),
        ("Propiedades geométricas, suelo y armado", lambda _: _footing_geometry(results, footing)),
        ("Solicitaciones", lambda _: _footing_demands(footing, figure)),
        (_CHAPTER_TITLES["geotechnical"], lambda n: _chapter("geotechnical", n, items, full)),
        (_CHAPTER_TITLES["requirements"], lambda n: _requirements(items, n)),
        (_CHAPTER_TITLES["flexure"], lambda n: _chapter("flexure", n, items, full)),
        (_CHAPTER_TITLES["one_way"], lambda n: _chapter("one_way", n, items, full)),
        (_CHAPTER_TITLES["punching"], lambda n: [*_chapter("punching", n, items, full), *_punching_corners(items),
                                                 *_beam_moments(footing)]),
        (_CHAPTER_TITLES["development"], lambda n: _chapter("development", n, items, full)),
        (_CHAPTER_TITLES["bearing"], lambda n: _chapter("bearing", n, items, full)),
        ("Índices DCR", lambda _: _dcr(items)),
        *_detailing_chapter(footing, drawings),
        ("Notas y limitaciones", lambda _: _notes(results, _FOOTING_CONVENTIONS, _FOOTING_LIMITATIONS)),
    ]
    return _assemble(head, chapters)
