"""Memoria del cabezal de pilotes (D-138), con el STM del cabezal (D-200)."""

from collections.abc import Callable
from pathlib import Path
from typing import Any

from structurelab_rc.reporting.document.common import (
    _CHAPTER_TITLES,
    _END_NAMES,
    _STM_SCENARIOS,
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
    _requirements,
    _summary,
    _title,
)
from structurelab_rc.reporting.glossary import number

_CAP_CONVENTIONS = (
    "Las cargas llegan mayoradas y de servicio, de las columnas o de cada pilote, con los factores de carga muerta y viva "
    "de su combinación; la aplicación no genera combinaciones (D-052, D-138).",
    "Ejes globales con origen en el centroide del cabezal: X a lo largo de lx, Y a lo largo de ly, Z hacia arriba. La "
    "reacción de un pilote es positiva en compresión.",
    "Con las cargas de las columnas, el cabezal es rígido y los pilotes, articulados: R = N/n ± momentos del grupo, con el "
    "momento en el plano de la cabeza de los pilotes y el cortante repartido por igual (guía CRSI, cap. 3).",
    "Mala ubicación: el brazo de cada pilote crece con la tolerancia del lado desfavorable en la flexión y en el cortante; "
    "con las cargas de las columnas, la excentricidad accidental aumenta además las reacciones (ΔR, D-138).",
    "El cortante de cada sección toma la reacción de los pilotes interpolada entre dpile/2 afuera y dpile/2 adentro.",
    "Con varias columnas (D-143, D-145), la flexión se revisa en las caras de cada columna y en secciones cada 50 mm entre "
    "ellas, con el cuerpo libre del lado con menos columnas (los dos si empatan), y en la franja de cada columna con el "
    "mismo criterio dentro de su ancho; el punzonamiento, por columna y en el perímetro común de las que se traslapan.",
)


_CAP_LIMITATIONS = (
    "Requisitos sísmicos de los pilotes: falta implementación. Bielas y tirantes 3D: method = \"stm\" (D-200); el armado "
    "que propone el STM (franjas sobre las líneas de pilotes) llega en F7d.",
    "Grupos de pilotes que punzonan en conjunto: se enumeran todos (el alcance es de hasta 16 pilotes por cabezal, D-152).",
)


_CAP_STM_LIMITATIONS = (
    "Requisitos sísmicos de los pilotes: falta implementación. Bielas y tirantes en el sistema sismorresistente (ACI 23.11): solo "
    "con el sismo ya multiplicado por Ωo; 23.11.2 a 23.11.5 no están implementados (D-226).",
    "STM del cabezal (D-229): la malla distribuida de las caras laterales se propone solo con los pilotes en una fila. En los demás, si "
    "el borde queda muy cerca de una biela, se resuelve ampliando el cabezal.",
    "Armado propuesto por el STM (D-213): la pila de barras de cada cara y las patas de los ganchos caben y ninguna barra "
    "ocupa en planta el sitio de otra (D-221), con los pilotes en su sitio teórico. No se revisan las patas de los ganchos contra las "
    "barras de un pilote que quede bajo la columna ni, en obra, los pilotes mal ubicados. De las barras de la columna se "
    "despieza el arranque: el resto es del diseño de la columna.",
)


_CAP_STM_CONVENTIONS = (
    "Bielas y tirantes 3D (D-198, D-199, D-200, D-215): el modelo se genera por optimización de layout en el prisma del cabezal, con "
    "las reacciones de los pilotes del cabezal rígido (sin la mala ubicación) y las columnas cerrando el equilibrio (el "
    "peso baja por las columnas); cada columna entra por el bloque de compresión de su sección y la tracción de sus barras, "
    "criterio del módulo que la norma no fija; reemplaza el cortante en una y dos direcciones (ACI 13.2.6.5 y 13.4.6.5; NSR-10 C.15.5.3).",
)


def _cap_geometry(results: dict[str, Any], cap: dict[str, Any]) -> list[Block]:
    g, pile = cap["geometry [mm]"], cap["pile"]
    columns = g["columns"]
    single = len(columns) == 1
    column_rows = []
    for column in columns:
        name = "la columna" if single else f"la columna {column['id']}"
        column_rows += [[f"{'Columna' if single else 'Columna ' + column['id']} cx × cy",
                         f"{number(column['cx'], 'mm')} × {number(column['cy'], 'mm')}", "mm"],
                        [f"Desplazamiento de {name} (X, Y)",
                         f"{number(column['offset_x'], 'mm')}, {number(column['offset_y'], 'mm')}", "mm"]]
    rows = [["Largo a lo largo de X (lx)", number(g["lx"], "mm"), "mm"], ["Ancho a lo largo de Y (ly)", number(g["ly"], "mm"), "mm"],
            ["Espesor (h)", number(g["h"], "mm"), "mm"], ["Recubrimiento libre lateral y superior", number(g["cover"], "mm"), "mm"],
            ["Recubrimiento libre inferior (sobre la cabeza de los pilotes)", number(g["bottom_cover"], "mm"), "mm"],
            *column_rows,
            ["Altura del pedestal", number(g["pedestal_height"], "mm"), "mm"], ["Altura del relleno", number(g["fill_height"], "mm"), "mm"],
            ["Sobrecarga muerta (qD)", number(g["surcharge_dead [kN/m2]"], "kN/m²"), "kN/m²"],
            ["Sobrecarga viva (qL)", number(g["surcharge_live [kN/m2]"], "kN/m²"), "kN/m²"],
            ["Tolerancia de mala ubicación de los pilotes", number(g["mislocation"], "mm"), "mm"],
            *([f"Esquina recortada {clip['corner']} (en X × en Y)",
               f"{number(clip['along_x'], 'mm')} × {number(clip['along_y'], 'mm')}", "mm"] for clip in g.get("clipped_corners") or [])]
    shape = "circular, diámetro" if pile["shape"] == "circular" else "cuadrado, lado"
    soil = results["soil"]
    capacity = [["Sección del pilote", f"{shape} {number(pile['size [mm]'], 'mm')} mm"],
                ["Empotramiento en el cabezal", f"{number(pile['embedment [mm]'], 'mm')} mm"],
                *([["Recubrimiento de las barras del pilote", f"{number(pile['cover [mm]'], 'mm')} mm"]] if "cover [mm]" in pile else [])]
    geotechnical = [*([name, "no declarada" if soil[key] is None else f"{number(soil[key], 'kN')} kN"]
                      for name, key in (("Capacidad admisible del pilote a compresión (Qa)", "Qa compresion [kN]"),
                                        ("Capacidad admisible del pilote a tracción (Qt)", "Qa traccion [kN]"),
                                        ("Capacidad admisible lateral del pilote (Qh)", "Qa lateral [kN]"))),
                    ["Factor de aumento de las capacidades con sismo", number(soil["factor sismo [-]"], "–")],
                    ["Eficiencia del grupo de pilotes (η)", number(soil["eficiencia grupo [-]"], "–")],
                    ["Excentricidad máxima en servicio sin sismo", f"{number(soil['excentricidad maxima [mm]'], 'mm')} mm"],
                    ["Peso unitario del concreto (γc)", f"{number(soil['gamma concreto [kN/m3]'], 'kN/m³')} kN/m³"],
                    ["Peso unitario del relleno (γf)", f"{number(soil['gamma relleno [kN/m3]'], 'kN/m³')} kN/m³"]]
    options = cap["options"]
    source = "de cada pilote" if options["loads_from"] == "piles" else ("de la columna" if single else "de cada columna")
    extra = ([["Las reacciones incluyen el peso del cabezal", "sí" if options["reactions_include_weight"] else "no (se suma repartido)"]]
             if options["loads_from"] == "piles" else [])
    return [{"kind": "table", "headers": ["Dimensión (dato del usuario)", "Valor", "Unidad"], "rows": rows},
            {"kind": "table", "headers": ["Pilote (dato del usuario)", "Valor"], "rows": capacity},
            {"kind": "table", "headers": ["Pilote", "x (mm)", "y (mm)"],
             "rows": [[item["id"], number(item["x [mm]"], "mm"), number(item["y [mm]"], "mm")] for item in cap["piles"]]},
            {"kind": "table", "headers": ["Suelo y pilotes (dato del usuario)", "Valor"], "rows": geotechnical},
            {"kind": "table", "headers": ["Cargas", "Valor"], "rows": [["Origen de las cargas", source], *extra]},
            {"kind": "p", "text": "Propiedades calculadas a partir de las dimensiones (nunca declaradas):"},
            {"kind": "table", "headers": ["Propiedad", "Valor", "Unidad"], "rows": _properties_rows(cap)},
            {"kind": "table", "headers": ["Refuerzo", "Descripción"],
             "rows": [["Malla inferior", _mat_text(cap["reinforcement"]["bottom"])],
                      ["Malla superior", _mat_text(cap["reinforcement"]["top"])],
                      *(row for column in columns for row in _column_steel(column, single))]}]

_GROUPS = {"column": "Barras de la columna", "dowels": "Pasadores"}
_LEGS = {"inward": "pata hacia adentro", "outward": "pata hacia afuera", None: ""}


def _starter_text(item: dict[str, Any]) -> str:
    """Un grupo de barras que entra al cabezal con el STM, con su única ubicación (D-213)."""
    parts = [f"{item['count']} {item['designation']}", _END_NAMES.get(item["end"], item["end"]), _LEGS[item["leg"]],
             f"extremo inferior a {number(item['foot'], 'mm')} mm de la cara inferior"
             + (f" (las barras con la pata a lo largo de Y, {number(item['rise'], 'mm')} mm más arriba)" if item.get("rise") else ""),
             f"línea a {number(item['line'][0], 'mm')} mm (X) y {number(item['line'][1], 'mm')} mm (Y) del eje de la columna"]
    return ", ".join(filter(None, parts))


def _column_steel(column: dict[str, Any], single: bool) -> list[list[str]]:
    """Las barras verticales bajo una columna: los pasadores o, con el STM, los grupos que entran al cabezal (D-213)."""
    where = "" if single or not column.get("id") else f" {column['id']}"
    if not column.get("starters"):
        return [[f"Pasadores de la columna{where}" if where else "Pasadores", _dowel_text(column.get("dowels"))]]
    names = {"column": f"Barras de la columna{where}", "dowels": f"Pasadores de la columna{where}" if where else "Pasadores"}
    return [[names[item["group"]], _starter_text(item)] for item in column["starters"]]


def _cap_demands(cap: dict[str, Any]) -> list[Block]:
    piles = cap["options"]["loads_from"] == "piles"
    owner = "la columna" if len(cap["geometry [mm]"]["columns"]) == 1 else "cada columna"
    text = ("Acción de cada pilote sobre el cabezal en su cabeza; P > 0 en compresión del pilote." if piles else
            f"Fuerzas de {owner} sobre el cabezal, en la base de la columna; P > 0 en compresión.")
    blocks: list[Block] = [{"kind": "p", "text": text}]
    for kind, title in (("service", "Casos de servicio"), ("factored", "Casos mayorados")):
        loads = [load for load in cap["loads"] if load["kind"] == kind]
        blocks.append({"kind": "h2", "text": title})
        if not loads:
            blocks.append({"kind": "p", "text": "No aplica: ningún caso de este tipo."})
            continue
        for pile in dict.fromkeys(load["pile"] for load in loads if "pile" in load):
            blocks.append(_loads_table([load for load in loads if load.get("pile") == pile], f"Pilote {pile}"))
        owners = list(dict.fromkeys(load["column"] for load in loads if "column" in load))
        for column in owners:
            own = [load for load in loads if load.get("column") == column]
            if piles:  # D-143: las de las columnas, solo para el aplastamiento, los pasadores y las secciones que las necesitan
                blocks.append(_loads_table(own, f"Columna {column} (aplastamiento, pasadores y secciones)"))
            else:
                blocks.append(_loads_table(own) if len(owners) == 1 else _loads_table(own, f"Columna {column}"))
    ids = [item["id"] for item in cap["piles"]]
    rows = [[reaction["case"], "servicio" if reaction["kind"] == "service" else "mayorado", number(reaction["N [kN]"], "kN"),
             *(number(reaction["R [kN]"][pile], "kN") + (f" (±{number(reaction['delta R [kN]'][pile], 'kN')})"
                                                         if reaction["delta R [kN]"][pile] else "") for pile in ids)]
            for reaction in cap["reactions"]]
    blocks += [{"kind": "h2", "text": "Reacciones de los pilotes"},
               {"kind": "p", "text": "Reacción de cada pilote en kN (compresión positiva); entre paréntesis, ΔR por la mala ubicación."},
               {"kind": "table", "headers": ["Caso", "Tipo", "N (kN)", *ids], "rows": rows}]
    return blocks

def pile_cap_document(results: dict[str, Any], cap: dict[str, Any], full: bool, drawings: list[DrawingFigure] | None = None,
                      stm_figures: list[tuple[Path, float]] | None = None) -> list[Block]:
    """Memoria de un cabezal sobre pilotes (D-138); con el STM, su modelo, sus figuras en planta y alzado y sus
    verificaciones (D-200)."""
    items: list[Located] = [(f"caso {check['case']}" if check.get("case") else "todo el cabezal", check) for check in cap["checks"]]
    kinds = [reaction["kind"] for reaction in cap["reactions"]]
    counts = {kind: kinds.count(kind) for kind in ("service", "factored")}
    meta = [("Casos de carga", f"{counts['service']} de servicio y {counts['factored']} mayorados"),
            ("Pilotes", str(len(cap["piles"])))]
    head = [_title(f"Cabezal {cap['id']}", results, meta, items, cap["status"]), _summary(items)]
    chapters: list[tuple[str, Callable[[str], list[Block]]]] = [
        ("Propiedades mecánicas de los materiales", lambda _: _materials(results)),
        ("Propiedades geométricas, pilotes y armado", lambda _: _cap_geometry(results, cap)),
        ("Solicitaciones y reacciones de los pilotes", lambda _: _cap_demands(cap)),
        ("Revisión geotécnica: pilotes, grupo y excentricidad", lambda n: _chapter("geotechnical", n, items, full)),
        (_CHAPTER_TITLES["requirements"], lambda n: _requirements(items, n)),
        (_CHAPTER_TITLES["flexure"], lambda n: _chapter("flexure", n, items, full)),
        (_CHAPTER_TITLES["one_way"], lambda n: _chapter("one_way", n, items, full)),
        (_CHAPTER_TITLES["punching"], lambda n: _chapter("punching", n, items, full)),
        (_CHAPTER_TITLES["development"], lambda n: _chapter("development", n, items, full)),
        (_CHAPTER_TITLES["bearing"], lambda n: _chapter("bearing", n, items, full)),
        *_cap_stm_chapters(cap, items, full, stm_figures),
        ("Índices DCR", lambda _: _dcr(items)),
        *_detailing_chapter(cap, drawings),
        ("Notas y limitaciones", lambda _: _notes(results, *_cap_notes(cap))),
    ]
    return _assemble(head, chapters)

def _cap_notes(cap: dict[str, Any]) -> tuple[tuple[str, ...], tuple[str, ...]]:
    """Las convenciones y limitaciones del cabezal; con el STM (D-200), las suyas."""
    if "stm" not in cap:
        return _CAP_CONVENTIONS, _CAP_LIMITATIONS
    return (*_CAP_CONVENTIONS, *_CAP_STM_CONVENTIONS), _CAP_STM_LIMITATIONS

_ONE_SCENARIO = ("Todos los casos mayorados son proporcionales entre sí: forman un solo escenario y comparten el modelo de bielas y "
                 "tirantes (D-202).")
_ROWS = {"distributed_reinforcement": "fila (d) de la Tabla 23.4.3(a), βs = 0.75 (con la malla de las caras laterales, D-229)",
         "diagonal_tension_checked": "fila (e) de la Tabla 23.4.3(a), βs = 0.75 (cumple 23.4.4 en las dos direcciones)",
         "other": "fila (f) de la Tabla 23.4.3(a), βs = 0.4 (sin malla ni 23.4.4)",
         "bottle_unreinforced": "C-A.3.2.2(b), βs = 0.60λ (C.15.5.3)"}


def _cap_stm_chapters(cap: dict[str, Any], items: list[Located], full: bool,
                      figures: list[tuple[Path, float]] | None) -> list[tuple[str, Callable[[str], list[Block]]]]:
    """El modelo de bielas y tirantes del cabezal, con sus figuras, y sus verificaciones (D-200), si el cabezal lo usa."""
    stm = cap.get("stm")
    if stm is None:
        return []
    labels = [item["scenario"] for item in stm.get("scenarios", [])] or [""]
    captions = [f"Modelo de bielas y tirantes{f' del escenario {label}' if label else ''} en {view}, envolvente"
                for label in labels for view in ("planta", "alzado (x–z)")]
    images: list[Block] = [{"kind": "image", "path": str(path), "aspect": aspect, "caption": caption}
                           for (path, aspect), caption in zip(figures or [], captions, strict=False)]
    return [("Modelo de bielas y tirantes", lambda _: [*_cap_stm_model(stm), *images]),
            (_CHAPTER_TITLES["strut_and_tie"], lambda n: _chapter("strut_and_tie", n, items, full))]

def _cap_stm_model(stm: dict[str, Any]) -> list[Block]:
    """Texto del método con sus hipótesis, 23.4.4 por cara, las barras con sus fuerzas y las franjas de los tirantes."""
    if not stm["permitted"]:
        return [{"kind": "p", "text": "El perfil no permite el STM en este cabezal (NSR-10 C.15.5.3): se verifica por secciones."}]
    bottom, top = stm["levels [mm]"]
    text = (f"Modelo 3D por optimización de layout (D-198) en el prisma del cabezal, con las verificaciones de D-199. "
            f"Hipótesis del módulo: brazo 2d − h = {number(top - bottom, 'mm')} mm, con los nudos inferiores a "
            f"{number(bottom, 'mm')} mm de la cara inferior (centroide de la malla inferior) y los superiores a la misma "
            "distancia de la cara superior; es conservador frente a MNL-17 E5 (29 in con este criterio, 29.5 in en el libro). "
            f"Bielas interiores: {_ROWS.get(stm['row'], stm['row'] or '–')}.")
    blocks: list[Block] = [{"kind": "p", "text": text},
                           {"kind": "p", "text": _STM_SCENARIOS if stm.get("scenarios") else _ONE_SCENARIO}]
    blocks += [{"kind": "alert", "text": warning} for warning in stm["warnings"]]
    if "column_entry" in stm:
        blocks += _column_entry(stm["column_entry"], len({item["column"] for item in stm["column_entry"]}) > 1)
    if "column_tension" in stm:
        blocks.append({"kind": "p", "text": _column_tension(stm["column_tension"])})
    if "pile_tension" in stm:
        blocks.append({"kind": "p", "text": _pile_tension(stm["pile_tension"])})
    if stm["diagonal_tension"]:
        rows = [[item["case"], item["direction"], item["face"], number(item["Vu [kN]"], "kN"), number(item["phi Vlim [kN]"], "kN"),
                 f"{item['tan theta']:.3f}", f"{item['lambda s']:.3f}"] for item in stm["diagonal_tension"]]
        blocks += [{"kind": "p", "text": "ACI 23.4.4 por dirección (R13.2.6.5): Vu del cuerpo libre en la cara de la columna con "
                                         "la reacción interpolada de 13.4.6.7; θ de la diagonal proyectada en el plano."},
                   {"kind": "table", "headers": ["Caso", "Dirección", "Cara", "Vu (kN)", "φVlím (kN)", "tanθ", "λs"], "rows": rows}]
    for model in stm.get("scenarios") or [stm]:
        if "scenario" in model:
            blocks.append({"kind": "p", "text": f"Escenario {model['scenario']} (casos {', '.join(model['cases'])}):"})
        members = [[str(m["bar"]), f"{m['nodes'][0]}–{m['nodes'][1]}", {"strut": "biela", "tie": "tirante"}.get(m["kind"], "mixta"),
                    *(number(force, "kN") for force in m["forces [kN]"])] for m in model["members"]]
        if members:
            blocks.append({"kind": "table", "headers": ["Barra", "Nudos", "Tipo", *(f"{case} (kN)" for case in model["cases"])],
                           "rows": members})
    return [*blocks, *_cap_stm_reinforcement(stm["reinforcement"], "column_tension" in stm)]

def _column_entry(entries: list[dict[str, Any]], several: bool) -> list[Block]:
    """Cómo entran las columnas al modelo en cada caso (D-215)."""
    rows = [[item["case"], *([item["column"]] if several else []),
             *(number(item[key], "kN") for key in ("N [kN]", "Mx [kN.m]", "My [kN.m]")),
             *((f"{item['p [MPa]']:.2f}", number(item["C [kN]"], "kN"), number(item["T [kN]"], "kN")) if item["resists"]
               else ("no resiste", "–", "–")), number(item["Nc [kN]"], "kN")] for item in entries]
    return [{"kind": "p", "text": "Entrada de la columna (D-215): las fuerzas de su sección, llevadas al nivel de los nudos superiores, "
                                  "se equilibran con un bloque de compresión de esfuerzo uniforme p, no mayor que φ·0.85·f'c (φ del "
                                  "aplastamiento, sin el aumento por √(A2/A1)), y con la tracción T de sus barras, que no toman "
                                  "compresión. A la compresión C del bloque se suma Nc, la carga del cabezal que baja por la columna (su "
                                  "peso, el relleno, las sobrecargas y la mala ubicación de los pilotes), que no se cuenta al revisar "
                                  "la sección. Toda la compresión entra por los centroides de las cuatro partes de un bloque, con el "
                                  "cortante, y la tracción por la línea de las barras."},
            {"kind": "table", "headers": ["Caso", *(["Columna"] if several else []), "N (kN)", "Mx (kN·m)", "My (kN·m)", "p (MPa)",
                                          "C (kN)", "T (kN)", "Nc (kN)"], "rows": rows}]



def _column_tension(data: dict[str, Any]) -> str:
    """La columna en tracción (D-210, D-215): por dónde tira y, si la hay, la capa intermedia."""
    text = (f"Columna en tracción (D-210) en {', '.join(data['cases'])}: el bloque no equilibra solo el momento y sus barras tiran; esa "
            "fuerza entra en su línea (el centroide por áreas de las barras de la columna y de los pasadores que la toman, D-213).")
    level = data["middle_layer [mm]"]
    if level is None:
        return text
    return (f"{text} El nudo inferior de esas barras va a z = {number(level, 'mm')} mm de la cara inferior, no menos que la cota de su "
            "gancho más ℓdh (lo de abajo es longitud de desarrollo). A esa cota va una capa intermedia de barras en x y en y, porque el "
            "modelo no cumple solo con las capas inferior y superior.")


def _pile_tension(data: dict[str, Any]) -> str:
    """Los pilotes en tracción (D-225): dónde se anclan sus barras y la capa de franjas que recibe esa tracción."""
    names = ", ".join(data["piles"])
    several = len(data["piles"]) > 1
    return (f"Pilote{'s' if several else ''} en tracción (D-225): {names}. Sus barras terminan bajo el refuerzo superior y no se anclan en "
            f"los nudos de arriba. El modelo recibe esa tracción en z = {number(data['layer [mm]'], 'mm')} mm de la cara inferior, no más "
            "que la cota donde terminan menos ℓdh (lo de arriba es longitud de desarrollo). A esa cota va una capa de franjas de pilote a "
            "pilote, del ancho del pilote. Hacia abajo las barras siguen en el pilote: su largo ahí es diseño del pilote.")


def _band_bars(band: dict[str, Any]) -> str:
    """Los tirantes que arma una franja: sus barras o, con escenarios (D-202), las de cada escenario que cubre."""
    if "scenarios" not in band:
        return ", ".join(map(str, band["bars"]))
    return "; ".join(f"{item['scenario']}: {', '.join(map(str, item['bars']))}" for item in band["scenarios"])

def _cap_stm_reinforcement(proposal: dict[str, Any], tension: bool) -> list[Block]:
    """El armado que propone el STM (D-201): las franjas, los tirantes verticales y la malla de fondo."""
    blocks: list[Block] = [{"kind": "p", "text": "Armado propuesto por el STM (D-201): los tirantes van en franjas de pilote a "
                                                 "pilote, del ancho del pilote (D-224), y los de la capa intermedia, si la hay, en x o "
                                                 "en y, del ancho wt; cada franja, con las barras del mayor Ats,req de su cadena; "
                                                 "los tirantes verticales con las barras de la "
                                                 "columna, los pasadores o el anclaje del pilote; la malla mínima de fondo fuera de las "
                                                 "franjas. "
                                                 "Las franjas que se cruzan van en niveles distintos, apilados desde el "
                                                 "recubrimiento, y la malla comparte el nivel de las franjas paralelas o va "
                                                 "encima (D-213); los nudos inferiores del modelo, en el centroide ponderado de las "
                                                 "franjas inferiores (hipótesis del módulo)."}]
    bands = [[_band_bars(b), f"{b['angle [deg]']:.0f}", b["face"], str(b["level"]), number(b["width [mm]"], "mm"),
              f"{b['count']} {b['designation']}" + (f" en {b['layers']} capas" if b["layers"] > 1 else ""),
              _END_NAMES.get(b.get("end", ""), "–"),
              number(b["centroid [mm]"], "mm"), number(b["Ats,req [mm2]"], "mm2"), number(b["As [mm2]"], "mm2"),
              "sí" if b["fits"] else "no"] for b in proposal["bands"]]
    if bands:
        blocks.append({"kind": "table", "headers": ["Tirantes", "Ángulo (°)", "Cara", "Nivel", "Ancho (mm)", "Barras", "Extremo",
                                                    "Centroide (mm)", "Ats,req (mm²)", "As (mm²)", "Cabe"], "rows": bands})
        blocks.append({"kind": "p", "text": "Acomodo en planta (D-221): las barras de cada franja y de la malla superior pasan entre las "
                                            "verticales de la columna, en la posición de los planos. La canasta de los pilotes puede "
                                            "quedar con cualquier giro: caben con todos, y en obra se corren dentro de su franja, sin "
                                            "cortarlas, para pasar entre las barras del pilote; igual las de la malla de fondo. "
                                            "Cada barra termina en el recubrimiento: en las franjas oblicuas, las exteriores son "
                                            "más cortas y el anclaje se revisa con la más corta (D-222)."})
    def bars(v: dict[str, Any]) -> str:
        groups = [v, *v.get("extra", [])]  # las barras de la columna y los pasadores, si toman juntos el tirante (D-213)
        return " + ".join(f"{group['count']} {group['designation']}" for group in groups) if v["count"] else "faltan"

    verticals = [[f"{v['scenario']}: {v['bar']}" if "scenario" in v else str(v["bar"]), "columna" if v["source"] == "column" else "pilote",
                  v["owner"],
                  number(v.get("Ats,req [mm2]", 0.0), "mm2"), bars(v)]
                 for v in proposal["verticals"]]
    if verticals:
        blocks.append({"kind": "table", "headers": ["Tirante vertical", "Sobre", "Elemento", "Ats,req (mm²)", "Barras"], "rows": verticals})
    if proposal.get("starters"):
        blocks += [{"kind": "p", "text": "Barras que entran al cabezal bajo la columna (D-213): sus ganchos se apoyan sobre toda la pila "
                                         "inferior; el modelo, los anclajes, la cartilla y los planos usan esta ubicación."},
                   {"kind": "table", "headers": ["Columna", "Grupo", "Barras", "Toma la tracción"],
                    "rows": [[item["column"], _GROUPS[item["group"]], _starter_text(item), "sí" if item["tension"] else "no"]
                             for item in proposal["starters"]]}]
    for item in proposal.get("dowels", []):
        blocks.append({"kind": "p", "text": f"Pasadores de la columna {item['column']} propuestos por el STM (D-203, D-213): "
                                            f"{item['count']} {item['designation']}, además de las barras de la columna; se "
                                            "verifican con ellas (área mínima, anclaje y aplastamiento)."})
    if proposal.get("pile_anchorage"):
        pile = proposal["pile_anchorage"]
        blocks.append({"kind": "p", "text": f"Anclaje del pilote propuesto por el STM (D-203): {pile['count']} {pile['designation']} "
                                            "(el refuerzo del pilote es diseño del pilote)."})
    mesh = proposal["mesh"]["bottom"]
    if mesh is not None:
        blocks.append({"kind": "p", "text": f"Malla de fondo inferior: {mesh['x']['designation']} a {mesh['x']['spacing']:.0f} mm en "
                                            f"x y {mesh['y']['designation']} a {mesh['y']['spacing']:.0f} mm en y (D-140)."})
    if (side := proposal.get("side_mesh")) is not None:
        blocks.append({"kind": "p", "text": f"Malla de las caras laterales (D-229): {side['designation']} a {side['spacing']:.0f} mm, "
                                            f"horizontal y vertical, en {side['planes']} planos paralelos a la fila de pilotes (Tabla "
                                            "23.5.1(a) y 23.5.2). Las horizontales van de extremo a extremo y las verticales, de la pila "
                                            "inferior a la superior, con gancho en los dos extremos; todas pasan entre las barras de la "
                                            "columna, en la posición de los planos. En obra se corren para pasar entre las barras del "
                                            "pilote."})
    if tension and (top := proposal["mesh"]["top"]) is not None:
        blocks.append({"kind": "p", "text": f"Malla superior: {top['x']['designation']} a {top['x']['spacing']:.0f} mm en x y "
                                            f"{top['y']['designation']} a {top['y']['spacing']:.0f} mm en y, para el momento negativo por "
                                            "secciones, descontado lo que aportan las franjas superiores (D-140, D-210)."})
    if proposal.get("mesh_ties"):
        blocks += [{"kind": "p", "text": "Tirantes que toma la malla (D-224): con las franjas de pilote a pilote solas no hay equilibrio. "
                                         "Los arman las barras de la malla que caen en su ancho wt; la que comparten dos tirantes "
                                         "del mismo escenario lleva la suma."},
                   {"kind": "table", "headers": ["Tirante", "Cara", "Dirección", "Eje (mm)", "Ancho (mm)", "Ats,req (mm²)", "Barras"],
                    "rows": [[_band_bars({**tie, "scenarios": [tie]} if "scenario" in tie else tie), tie["face"], tie["direction"],
                              number(tie["at [mm]"], "mm"), number(tie["width [mm]"], "mm"), number(tie["Ats,req [mm2]"], "mm2"),
                              f"{tie['count']} {tie['designation']}"] for tie in proposal["mesh_ties"]]}]
    return blocks
