"""Lo que comparten las memorias de todos los elementos (D-068): la verificación gobernante, el título y el resumen, los
materiales, el detalle de cada revisión, la tabla de requisitos, los índices DCR, las notas, el armado de los capítulos y
las piezas que usan varios elementos."""

from collections.abc import Callable, Iterable
from pathlib import Path
from typing import Any

from structurelab_rc.domain.development import END_TEXT
from structurelab_rc.domain.footing.loads import EQUILIBRIUM
from structurelab_rc.domain.footing.service import CONTACT
from structurelab_rc.domain.status import Status
from structurelab_rc.reporting.figures import (
    CORNERS,
    DIAGRAM_ASPECT,
    PRESSURE,
    QUANTITIES,
    corner_key,
    governing_pressure,
    pressure_aspect,
)
from structurelab_rc.reporting.glossary import PROFILE_NAMES, STATUS_TEXT, classify, describe, display, number, unit_of
from structurelab_rc.reporting.units import money

Block = dict[str, Any]


# Una verificación ubicada: (ubicación en palabras, verificación del resultado).
Located = tuple[str, dict[str, Any]]


DrawingFigure = tuple[Path, float, str]  # vista del refuerzo (D-126): archivo SVG, alto/ancho y rótulo


_PRECEDENCE = {str(Status.FAIL): 3, str(Status.INCOMPLETE): 2, str(Status.BLOCKED): 1, str(Status.PASS): 0}


_CONCRETE = {"normalweight": "concreto de peso normal", "lightweight": "concreto liviano"}


_COATING = {"uncoated": "sin recubrimiento", "galvanized": "galvanizado (zinc)", "epoxy": "epóxico",
            "zinc_epoxy": "recubrimiento dual de zinc y epóxico"}


_STIRRUP_ENDS = {"hook90": "gancho de 90°", "hook135": "gancho de 135°", "hook180": "gancho de 180°"}  # D-134


_CHAPTER_TITLES = {
    "requirements": "Revisión de requerimientos técnicos",
    "flexure": "Revisión de capacidad a momento flector",
    "shear": "Revisión de capacidad a fuerza cortante",
    "torsion": "Revisión de capacidad a torsión",
    "geotechnical": "Revisión geotécnica: presión, contacto y estabilidad",
    "one_way": "Revisión de cortante en una dirección",
    "punching": "Revisión de cortante en dos direcciones (punzonamiento)",
    "development": "Revisión de desarrollo y anclaje del refuerzo",
    "bearing": "Revisión de aplastamiento y pasadores",
    "strut_and_tie": "Revisión de bielas, nudos y tirantes",
    "other": "Otras revisiones",
}


_SOURCES = "Los factores φ, las capacidades y los numerales provienen del resultado de cada verificación."


def _severity(check: dict[str, Any]) -> tuple[int, float, float, float]:
    """Estado, razón y, entre las que no tienen razón (por ejemplo un concreto simple no permitido), la mayor demanda; a
    igual razón, el mayor cortante excedente para la viga de cimentación (todas se reportan con DCR = 0.99, D-114, D-148)."""
    excess = next((value for key, value in check.get("values", {}).items() if key.startswith("excedente para la viga")), 0.0)
    return (_PRECEDENCE[check["status"]], check["ratio"] if check["ratio"] is not None else -1.0,
            abs(check["demand"]) if check["ratio"] is None and check.get("demand") is not None else 0.0, excess)

def governing(items: Iterable[Located]) -> dict[str, Located]:
    """Por verificación, la ubicación más exigida: primero el estado más severo, luego la mayor razón."""
    return _governing_by(items, lambda item: item[1]["name"])

def _governing_by(items: Iterable[Located], key: Callable[[Located], str]) -> dict[str, Located]:
    """Por clave, la ubicación más exigida: primero el estado más severo, luego la mayor razón."""
    result: dict[str, Located] = {}
    for item in items:
        name = key(item)
        current = result.get(name)
        if current is None or _severity(item[1]) > _severity(current[1]):
            result[name] = item
    return result

def _status_text(status: str) -> str:
    return STATUS_TEXT.get(status, status)

def _quantity(value: float | None, unit: str) -> str:
    shown = unit_of(f"x [{unit}]")[1]
    return f"{number(value, shown)} {shown}".rstrip(" –") if value is not None else "–"

def _overstrength(seismic: dict[str, Any]) -> list[tuple[str, str]]:
    """El Ωo declarado de las cargas, si lo llevan (D-226)."""
    given = seismic.get("overstrength")
    if given is None:
        return []
    why = f"; {given['justification']}" if "justification" in given else ""
    return [("Ωo que ya multiplica al sismo (bielas y tirantes)", f"{given['factor']:g}{why}")]

def _title(element: str, results: dict[str, Any], meta: list[tuple[str, str]], items: list[Located], status: str) -> Block:
    project = results["project"]
    ratios = [check["ratio"] for _, check in items if check["ratio"] is not None]
    meta = [("Proyecto", project["description"]), ("Norma", PROFILE_NAMES.get(project["profile"], project["profile"])),
            ("Nivel sísmico declarado", project["seismic"]["level"]), *_overstrength(project["seismic"]), *meta,
            ("Programa", f"{results['software']['name']} {results['software']['version']}")]
    return {"kind": "title", "element": element, "meta": meta, "status": status, "status_text": _status_text(status),
            "ratio": max(ratios) if ratios else None}

def _summary(items: list[Located]) -> Block:
    """La verificación de mayor DCR de cada capítulo de resistencia."""
    lines = []
    by_chapter: dict[str, Located] = {}
    for where, check in items:
        chapter = classify(check["name"])[0]
        if chapter == "requirements" or check["ratio"] is None:
            continue
        current = by_chapter.get(chapter)
        if current is None or _severity(check) > _severity(current[1]):
            by_chapter[chapter] = (where, check)
    for chapter, (where, check) in by_chapter.items():
        lines.append(f"{_CHAPTER_TITLES[chapter].split(': ')[0].replace('Revisión de ', '').capitalize()}: "
                     f"DCR = {check['ratio']:.3f} ({display(check['name'])}, {where})")
    return {"kind": "summary", "items": lines}

_CONCRETE_KEYS = ("beta1", "ecu", "alpha1", "lambda")  # valores del perfil propios del concreto; el resto, del acero


def _material_rows(results: dict[str, Any]) -> tuple[list[list[str]], list[list[str]]]:
    """Filas del concreto y del acero de refuerzo: los datos del usuario y los valores del perfil que usa el cálculo."""
    project = results["project"]
    materials, used = project["materials"], project.get("materials_used", {})
    profile = PROFILE_NAMES.get(project["profile"], project["profile"])
    concrete = [["Resistencia especificada del concreto (f'c)", number(materials["fc [MPa]"], "MPa"), "MPa", "Dato del usuario"],
                ["Tipo de concreto", _CONCRETE.get(materials["concrete"], materials["concrete"]), "–", "Dato del usuario"]]
    if "max_aggregate [mm]" in materials:
        concrete.append(["Tamaño máximo nominal del agregado grueso (dagg)", number(materials["max_aggregate [mm]"], "mm"), "mm",
                         "Dato del usuario"])
    steel = [["Esfuerzo de fluencia del refuerzo longitudinal (fy)", number(materials["fy [MPa]"], "MPa"), "MPa", "Dato del usuario"],
             ["Esfuerzo de fluencia del refuerzo transversal (fyt)", number(materials["fyt [MPa]"], "MPa"), "MPa", "Dato del usuario"],
             ["Recubrimiento de las barras", _COATING.get(materials["coating"], materials["coating"]), "–", "Dato del usuario"]]
    for key, value in used.items():
        name, unit = unit_of(key)
        description, symbol = describe(name)
        row = [f"{description} ({symbol})", "–" if value is None else number(value, unit if unit != "–" else "–"), unit,
               f"Perfil {profile}"]
        (concrete if name in _CONCRETE_KEYS else steel).append(row)
    return concrete, steel

_MATERIAL_HEADERS = ["Propiedad", "Valor", "Unidad", "Referencia literal"]


def _materials(results: dict[str, Any]) -> list[Block]:
    concrete, steel = _material_rows(results)
    return [{"kind": "table", "headers": _MATERIAL_HEADERS, "rows": [*concrete, *steel]}]

def _values_table(check: dict[str, Any]) -> Block | None:
    if not check["values"]:
        return None
    rows = []
    for key, value in check["values"].items():
        name, unit = unit_of(key)
        description, symbol = describe(name)
        rows.append([description, symbol, number(value, unit), unit])
    return {"kind": "table", "headers": ["Parámetro", "Símbolo", "Valor", "Unidad"], "rows": rows}

def _composition_lines(check: dict[str, Any]) -> list[tuple[str, str]]:
    """La demanda como suma de la flexión y la torsión de placa (D-118, D-119), con los valores que trae la verificación:
    Mu = |M flexión + M torsión| o Vu = |V flexión + V torsión|, cada término con su signo (D-151)."""
    values = check["values"]
    lines = []
    for kind, unit, symbol in (("M", "kN-m", "Mu"), ("V", "kN", "Vu")):
        bending, torsion = values.get(f"{kind} flexion [{unit}]"), values.get(f"{kind} torsion [{unit}]")
        if bending is None or torsion is None:
            continue
        shown = unit_of(f"x [{unit}]")[1]
        total = _quantity(check["demand"], check["unit"])
        lines.append((f"Composición de {symbol}", f"|{kind} flexión + {kind} torsión| = |{number(bending, shown)} + "
                      f"({number(torsion, shown)})| → {symbol} = {total}"))
    return lines

def _check_detail(number_text: str, where: str, check: dict[str, Any], locations: list[Located] | None) -> list[Block]:
    """Detalle de una verificación en su ubicación gobernante; con locations, la tabla de todas las ubicaciones."""
    _, demand_symbol, capacity_symbol = classify(check["name"])
    blocks: list[Block] = [{"kind": "h2", "text": f"{number_text} {display(check['name'])}; ubicación gobernante: {where}"}]
    table = _values_table(check)
    if table is not None:
        blocks.append(table)
    lines: list[tuple[str, str]] = [("Referencia literal", check["clause"] or "–")]
    unit = check["unit"]
    if check["demand"] is not None or check["capacity"] is not None:
        lines.append((f"Demanda{f' ({demand_symbol})' if demand_symbol else ''}", _quantity(check["demand"], unit)))
        lines.append((f"Capacidad{f' ({capacity_symbol})' if capacity_symbol else ''}", _quantity(check["capacity"], unit)))
    if check["ratio"] is not None:
        shown = unit_of(f"x [{unit}]")[1]
        lines.append(("Verificación", f"{demand_symbol or 'Demanda'} / {capacity_symbol or 'capacidad'} = "
                      f"{number(check['demand'], shown)} / {number(check['capacity'], shown)} = {check['ratio']:.3f}"))
    lines += _contact_lines(check)
    lines += _composition_lines(check)
    lines.append(("Resultado", _status_text(check["status"])))
    blocks.append({"kind": "kv", "items": lines})
    if check["note"]:
        blocks.append({"kind": "note", "text": check["note"]})
    excess = next((value for key, value in check["values"].items() if key.startswith("excedente para la viga")), None)
    if excess is not None:
        # Cortante de la franja que excede φVc (D-103, D-114): en rojo y negrilla, en la propia revisión.
        blocks.append({"kind": "alert", "tone": "danger",
                       "text": f"Vu > φVc: el cortante excedente ({number(excess, 'kN')} kN) debe ser asumido por el refuerzo "
                               "transversal de la viga de cimentación; esta revisión se reporta con DCR = 0.99 (D-103, D-114)."})
    blocks.extend({"kind": "alert", "text": f"[{error['code']}] {error['message']}"} for error in check["errors"])
    if locations:
        rows = [[place, _status_text(item["status"]), _quantity(item["demand"], item["unit"]),
                 _quantity(item["capacity"], item["unit"]), "–" if item["ratio"] is None else f"{item['ratio']:.3f}"]
                for place, item in locations]
        blocks.append({"kind": "table", "headers": ["Ubicación", "Resultado", "Demanda", "Capacidad", "DCR"], "rows": rows})
    return blocks

def _contact_lines(check: dict[str, Any]) -> list[tuple[str, str]]:
    """Contacto con el suelo (D-103): la ubicación gobernante es la combinación con la menor área en contacto, que se
    compara con el área mínima (la fracción mínima declarada por el área de la base)."""
    values = check["values"]
    if check["name"] != CONTACT or "A contacto [m2]" not in values:
        return []
    area, minimum = values["A contacto [m2]"], values["A minima [m2]"]
    sign = "≥" if area >= minimum else "<"
    return [("Combinación con la menor área en contacto", check.get("case") or "–"),
            ("Área en contacto frente al área mínima", f"Ac = {number(area, 'm²')} m² {sign} Ac,mín = {number(minimum, 'm²')} m²")]

# Subcapítulos de los requisitos técnicos (D-100, D-102): por palabras del nombre de la verificación (sin tilde), en
# orden; la separación mínima va antes que las demás separaciones. El resto va en "Otros requisitos".
_MINIMUM_WORDS = ("acero minimo", "refuerzo minimo", "refuerzo transversal minimo", "area minima", "cuantia",
                  "refuerzo distribuido", "refuerzo horizontal pantalla", "refuerzo vertical cara exterior",
                  "refuerzo longitudinal base")  # las tres últimas, del muro (D-173); no las de torsión


_SPACING_WORDS = ("separacion", "cortinas", "refuerzo superficial")


_REQUIREMENT_SECTIONS = (
    ("Refuerzo mínimo", ()),
    ("Separación del refuerzo", ("Separación máxima del refuerzo", "Separación mínima del refuerzo")),
    ("Deformación neta de tracción", ()),
    ("Otros requisitos", ()),
)


_NBSP = " "


_REQUIREMENT_HEADERS = ["Requisito", "Exigido", "Suministrado", "Referencia normativa", "Resultado"]


# La cara en tracción de una revisión de flexión, de su nota: nombra el refuerzo que se revisa (D-102).
_TENSION_FACES = (("Cara inferior en traccion", "barras inferiores"), ("Cara superior en traccion", "barras superiores"))


def _requirement_group(name: str) -> tuple[str, str]:
    """(subcapítulo, apartado) de un requisito: el apartado solo en la separación (máxima o mínima)."""
    lowered = name.lower()
    if "separacion minima" in lowered:
        return "Separación del refuerzo", "Separación mínima del refuerzo"
    if any(word in lowered for word in _SPACING_WORDS):
        return "Separación del refuerzo", "Separación máxima del refuerzo"
    if any(word in lowered for word in _MINIMUM_WORDS):
        return "Refuerzo mínimo", ""
    if "deformacion neta" in lowered:
        return "Deformación neta de tracción", ""
    return "Otros requisitos", ""

def _requirement_label(check: dict[str, Any], axes: tuple[str, str] | None) -> str:
    """El requisito y el refuerzo que revisa (D-102): en las revisiones de flexión, la cara en tracción y, en la zapata
    combinada, la dirección; en la combinada, cada dirección con su eje global (D-101)."""
    name, note = check["name"], check["note"] or ""
    parts = []
    if name.startswith("Flexion:"):
        faces = [text for key, text in _TENSION_FACES if key in note]
        if not faces:  # sin la cara en la nota, el signo del momento de la sección (D-095) dice cuál tracciona
            faces = [text for key, text in (("momento positivo", "barras inferiores"), ("momento negativo", "barras superiores"))
                     if key in note]
        parts += faces
        if axes is not None:
            parts.append("direccion secundaria" if note.startswith(("Franja", "Aleta")) else "direccion principal")
    label = display(name if not parts else f"{name} ({', '.join(parts)})")
    if axes is not None:
        for word in ("dirección", "Dirección"):
            label = label.replace(f"{word} principal", f"{word} principal ({axes[0]})")
            label = label.replace(f"{word} secundaria", f"{word} secundaria ({axes[1]})")
    return label

def _limits(name: str, check: dict[str, Any]) -> tuple[str, str]:
    """(Exigido, Suministrado). En las separaciones máximas la demanda es la separación dispuesta y la capacidad el
    máximo: lo exigido es "≤ máximo"; en los demás requisitos lo exigido es la demanda ("≥ mínimo") y lo suministrado la
    capacidad."""
    unit = check["unit"]

    def text(value: float | None, sign: str = "") -> str:
        # Espacios de no separación: el signo, el número y la unidad no se parten en dos renglones.
        return "–" if value is None else f"{sign}{_quantity(value, unit)}".replace(" ", _NBSP)

    if classify(name)[2].endswith("máx"):
        return text(check["capacity"], "≤ "), text(check["demand"])
    return text(check["demand"], "≥ "), text(check["capacity"])

def _requirements(items: list[Located], number_text: str, axes: tuple[str, str] | None = None) -> list[Block]:
    """Requisitos técnicos en subcapítulos (D-100, D-102): refuerzo mínimo; separación del refuerzo, con la máxima y la
    mínima por separado; deformación neta de tracción y otros. Cada fila es un requisito para un tipo de refuerzo (las
    revisiones de flexión, por cara en tracción y, en la zapata combinada, por dirección), en su ubicación más exigida;
    columnas: requisito, exigido, suministrado, referencia normativa y resultado. axes: los ejes globales de la
    dirección principal y la secundaria de la zapata combinada."""
    rows: dict[str, Located] = {}
    for where, check in items:
        if classify(check["name"])[0] != "requirements":
            continue
        label = _requirement_label(check, axes)
        current = rows.get(label)
        if current is None or _severity(check) > _severity(current[1]):
            rows[label] = (where, check)
    if not rows:
        return [{"kind": "p", "text": "No aplica: ningún requisito para este elemento."}]
    blocks: list[Block] = []
    index = 0
    for title, parts in _REQUIREMENT_SECTIONS:
        own = {label: located for label, located in rows.items() if _requirement_group(located[1]["name"])[0] == title}
        if not own:
            continue
        index += 1
        blocks.append({"kind": "h2", "text": f"{number_text}.{index} {title}"})
        for position, part in enumerate(parts or ("",), start=1):
            selected = {label: located for label, located in own.items() if _requirement_group(located[1]["name"])[1] == part}
            if part:
                blocks.append({"kind": "h3", "text": f"{number_text}.{index}.{position} Revisión de {part[0].lower()}{part[1:]}"})
            if not selected:
                blocks.append({"kind": "p", "text": "No aplica: ninguna revisión de este tipo en el elemento."})
                continue
            table = []
            for label, (_, check) in sorted(selected.items()):
                required, provided = _limits(check["name"], check)
                table.append([label, required, provided, check["clause"] or "–", _status_text(check["status"])])
            blocks.append({"kind": "table", "headers": _REQUIREMENT_HEADERS, "rows": table})
    for label, (_, check) in rows.items():
        blocks.extend({"kind": "alert", "text": f"{label}: [{error['code']}] {error['message']}"} for error in check["errors"])
    return blocks

def _chapter(chapter: str, number_text: str, items: list[Located], full: bool) -> list[Block]:
    selected = {name: located for name, located in governing(items).items() if classify(name)[0] == chapter}
    if not selected:
        return [{"kind": "p", "text": "No aplica: ninguna verificación de este tipo en el elemento."}]
    blocks: list[Block] = []
    for index, (name, (where, check)) in enumerate(selected.items(), start=1):
        locations = [item for item in items if item[1]["name"] == name] if full else None
        blocks.extend(_check_detail(f"{number_text}.{index}", where, check, locations))
    return blocks

def _dcr(items: list[Located], label: Callable[[Located], str] | None = None) -> list[Block]:
    """Índices demanda/capacidad de las revisiones de resistencia (D-102): los requisitos técnicos (cuantías,
    separaciones, deformación neta…) se revisan en su capítulo y no van aquí. label da el nombre de cada fila: por
    omisión, el de la verificación; en la zapata combinada, además la dirección y el signo del momento (D-119)."""
    named = label or (lambda item: display(item[1]["name"]))
    rows = [[title, _CHAPTER_TITLES[classify(check["name"])[0]].replace("Revisión de ", "").capitalize(), where,
             _quantity(check["demand"], check["unit"]), _quantity(check["capacity"], check["unit"]),
             "–" if check["ratio"] is None else f"{check['ratio']:.3f}", _status_text(check["status"])]
            for title, (where, check) in _governing_by(items, named).items() if classify(check["name"])[0] != "requirements"]
    if not rows:
        return [{"kind": "p", "text": "No aplica: ninguna revisión de resistencia en el elemento."}]
    return [{"kind": "table", "headers": ["Revisión", "Capítulo", "Ubicación gobernante", "Demanda", "Capacidad", "DCR",
                                          "Resultado"], "rows": rows}]

def _notes(results: dict[str, Any], conventions: tuple[str, ...], limitations: tuple[str, ...]) -> list[Block]:
    project = results["project"]
    return [{"kind": "p", "text": f"Justificación del nivel sísmico: {project['seismic']['justification']}"},
            *({"kind": "note", "text": text} for text in (*conventions, _SOURCES)),
            {"kind": "p", "text": "Limitaciones:"},
            *({"kind": "note", "text": text} for text in limitations)]

def _assemble(head: list[Block], chapters: list[tuple[str, Callable[[str], list[Block]]]]) -> list[Block]:
    """Encabezado y capítulos numerados; las figuras se numeran por capítulo ("Figura 3.2", D-105)."""
    blocks = list(head)
    for index, (title, build) in enumerate(chapters, start=1):
        blocks.append({"kind": "h1", "text": f"{index}. {title}"})
        figures = 0
        for block in build(str(index)):
            if block["kind"] == "image":
                figures += 1
                block = {**block, "number": f"{index}.{figures}"}
            blocks.append(block)
    return blocks

def _layers(layout: dict[str, Any]) -> str:
    parts = []
    for layer in layout["layers"]:
        bars = layer["bars"]
        if isinstance(bars, dict):
            text = f"{bars['designation']} c/{bars['spacing']:.0f} mm"
        else:
            names = [bar if isinstance(bar, str) else bar["designation"] for bar in bars]
            # Cantidad y designación de cada tipo de barra, en el orden de la capa ("9 #8", "2 #6 + 2 #5").
            text = " + ".join(f"{names.count(name)} {name}" for name in dict.fromkeys(names))
        role = {"torsion": "torsión", "skin": "piel"}.get(layer["role"], "flexión")
        end = f", {END_TEXT[layer['end']]}" if layer.get("end") else ""  # D-134: las capas de la T declaran su extremo
        parts.append(f"{layer['depth']:.0f} mm: {text} ({role}{end})")
    return "; ".join(parts)

def _stirrups(layout: dict[str, Any]) -> str:
    stirrups = layout["stirrups"]
    if stirrups is None:
        return "sin estribos"
    closed = "cerrados" if stirrups["closed"] else "abiertos"
    hook = f", {_STIRRUP_ENDS[stirrups['end']]}" if stirrups.get("end") else ""
    return f"{stirrups['designation']} de {stirrups['legs']} ramas c/{stirrups['spacing']:.0f} mm, {closed}{hook}"

def _dowel_text(dowels: dict[str, Any] | None) -> str:
    """Los pasadores: cantidad, barra y cómo termina su pie (D-134)."""
    if not dowels:
        return "no declarados"
    return f"{dowels['count']} {dowels['designation']}, pie {END_TEXT[dowels['end']]}"

def _mat_text(mat: dict[str, Any] | None) -> str:
    if mat is None:
        return "no hay"
    sets = "; ".join(
        f"barras {direction} {mat[direction]['designation']} c/{mat[direction]['spacing']:.0f} mm"
        + (f" (franja central c/{mat[direction]['band_spacing']:.0f} mm)" if mat[direction].get("band_spacing") else "")
        + f", {END_TEXT[mat[direction]['end']]}"
        for direction in ("x", "y"))
    return f"{sets}; primero {mat['first']}"

def _soil_rows(results: dict[str, Any]) -> list[list[str]]:
    soil = results["soil"]
    return [["Presión admisible bruta (qa)", number(soil["qa [kPa]"], "kPa"), "kPa"],
            ["Factor de aumento de qa en combinaciones con sismo", number(soil["factor sismo qa [-]"], "–"), "–"],
            ["Fracción mínima de contacto", number(soil["contacto minimo [-]"], "–"), "–"],
            ["Peso unitario del concreto (γc)", number(soil["gamma concreto [kN/m3]"], "kN/m³"), "kN/m³"],
            ["Peso unitario del relleno (γf)", number(soil["gamma relleno [kN/m3]"], "kN/m³"), "kN/m³"],
            ["Coeficiente de fricción suelo–zapata (μ)", number(soil["mu [-]"], "–"), "–"],
            ["Adherencia suelo–zapata (ca)", number(soil["ca [kPa]"], "kPa"), "kPa"],
            ["Coeficiente de empuje pasivo (Kp)", number(soil["Kp [-]"], "–"), "–"],
            ["Cohesión del suelo (c)", number(soil["c [kPa]"], "kPa"), "kPa"],
            ["Factor del empuje pasivo (fp)", number(soil["fp [-]"], "–"), "–"],
            ["FS mínimo al deslizamiento: sin sismo / con sismo",
             f"{number(soil['FS deslizamiento [-]'], '–')} / {number(soil['FS deslizamiento sismo [-]'], '–')}", "–"],
            ["FS mínimo al volcamiento: sin sismo / con sismo",
             f"{number(soil['FS volcamiento [-]'], '–')} / {number(soil['FS volcamiento sismo [-]'], '–')}", "–"]]

def _properties_rows(footing: dict[str, Any]) -> list[list[str]]:
    rows = []
    for key, value in footing["properties"].items():
        name, unit = unit_of(key)
        description, symbol = describe(name)
        rows.append([f"{description} ({symbol})", number(value, unit), unit])
    return rows

def _soil_pressures(footing: dict[str, Any], figure: Path | None,
                    heading: str = "Presión del suelo en las esquinas") -> list[Block]:
    """Presión del suelo en las esquinas (D-080): la planta del caso de servicio que gobierna la presión admisible, la
    tabla de las combinaciones de servicio (ASD) y la de las mayoradas (LRFD), estas de la verificación de equilibrio
    (D-054); una combinación mayorada sin equilibrio aparece sin presiones."""
    if footing["geometry [mm]"].get("outline"):
        return _plan_pressures(footing, figure, heading)
    service = [check for check in footing["checks"] if check["name"] == PRESSURE and corner_key("-x-y") in check["values"]]
    factored = [check for check in footing["checks"] if check["name"] == EQUILIBRIUM]
    if not service and not factored:
        return []
    blocks: list[Block] = [{"kind": "h2", "text": heading}]
    geometry = footing["geometry [mm]"]
    governing = governing_pressure(footing["checks"])
    if figure is not None and governing is not None:
        blocks.append({"kind": "image", "path": str(figure), "aspect": pressure_aspect(geometry["lx"], geometry["ly"]),
                       "caption": f"Presión del suelo en planta, caso que gobierna {governing['case']}"})
    headers = ["Caso", "p (−x, −y) kPa", "p (+x, −y) kPa", "p (+x, +y) kPa", "p (−x, +y) kPa", "ex/lx", "ey/ly", "Región"]
    for checks, title in ((service, "Combinaciones de esfuerzos admisibles (ASD), para la presión admisible, el contacto y la "
                                    "estabilidad:"),
                          (factored, "Combinaciones de resistencia última (LRFD), para el diseño estructural y el equilibrio "
                                     "(D-054):")):
        if checks:
            blocks += [{"kind": "p", "text": title},
                       {"kind": "table", "headers": headers, "rows": [_pressure_row(check, geometry) for check in checks]}]
    blocks.append({"kind": "note", "text": "Presión bruta de Bellos y Bakas (2017) con los factores del caso; 0 indica una esquina "
                                           "sin contacto con el suelo. ex/lx y ey/ly son las excentricidades de la resultante "
                                           "respecto al centroide de la base, como fracción de su dimensión; la región es la "
                                           "de Bellos y Bakas (A: contacto total; B a E: contacto parcial). Una combinación "
                                           "cuya resultante sale de la base (|e|/l ≥ 0.5) o no es de compresión no tiene "
                                           "equilibrio con el suelo y no tiene presiones."})
    return blocks

def _plan_pressures(footing: dict[str, Any], figure: Path | None, heading: str) -> list[Block]:
    """Presión del suelo en los vértices de una planta trapezoidal o en T/L (D-164): la planta del caso de servicio que
    gobierna y las tablas ASD y LRFD con la presión en cada vértice, las excentricidades y si el contacto es total o
    parcial."""
    outline = footing["geometry [mm]"]["outline"]
    service = [check for check in footing["checks"] if check["name"] == PRESSURE and "p vertice 1 [kPa]" in check["values"]]
    factored = [check for check in footing["checks"] if check["name"] == EQUILIBRIUM]
    if not service and not factored:
        return []
    blocks: list[Block] = [{"kind": "h2", "text": heading}]
    governing = governing_pressure(footing["checks"])
    if figure is not None and governing is not None:
        xs, ys = [point[0] for point in outline], [point[1] for point in outline]
        blocks.append({"kind": "image", "path": str(figure), "aspect": pressure_aspect(max(xs) - min(xs), max(ys) - min(ys)),
                       "caption": f"Presión del suelo en planta, caso que gobierna {governing['case']}"})
    vertices = [f"({x:.0f}, {y:.0f})" for x, y in outline]
    blocks.append({"kind": "p", "text": "Vértices de la planta desde su centroide, en mm: "
                                        + "; ".join(f"{index} {text}" for index, text in enumerate(vertices, start=1)) + "."})
    headers = ["Caso", *(f"p{index} kPa" for index in range(1, len(outline) + 1)), "ex (mm)", "ey (mm)", "Contacto"]

    def row(check: dict[str, Any]) -> list[str]:
        values = check["values"]
        pressures = [number(values.get(f"p vertice {index} [kPa]"), "kPa") for index in range(1, len(outline) + 1)]
        if "ex [mm]" not in values:
            return [check["case"], *pressures, "–", "–", "sin compresión"]
        note = check.get("note") or ""
        contact = note.split(":")[0].replace("Contacto ", "") if note.startswith("Contacto ") else "sale de la base"
        return [check["case"], *pressures, number(values["ex [mm]"], "mm"), number(values["ey [mm]"], "mm"), contact]

    for checks, title in ((service, "Combinaciones de esfuerzos admisibles (ASD):"),
                          (factored, "Combinaciones de resistencia última (LRFD), para el diseño estructural y el equilibrio "
                                     "(D-054):")):
        if checks:
            blocks += [{"kind": "p", "text": title}, {"kind": "table", "headers": headers, "rows": [row(check) for check in checks]}]
    blocks.append({"kind": "note", "text": "Presión bruta con las ecuaciones de equilibrio de Bellos y Bakas (2017) resueltas sobre la "
                                           "planta (D-164); 0 indica un vértice sin contacto. ex y ey son las excentricidades de "
                                           "la resultante respecto al centroide. Sin equilibrio, la resultante cae fuera de la "
                                           "envolvente convexa de la planta o no es de compresión."})
    return blocks

def _pressure_row(check: dict[str, Any], geometry: dict[str, Any]) -> list[str]:
    """Fila de la tabla de presiones: las esquinas, las excentricidades relativas y la región, o por qué no las hay."""
    values = check["values"]
    corners = [number(values[corner_key(name)], "kPa") if corner_key(name) in values else "–" for name, _, _ in CORNERS]
    if "ex [mm]" not in values:
        return [check["case"], *corners, "–", "–", "sin compresión"]
    region = _region(check) if corner_key("-x-y") in values else "sale de la base"
    return [check["case"], *corners, f"{values['ex [mm]'] / geometry['lx']:.3f}", f"{values['ey [mm]'] / geometry['ly']:.3f}",
            region]

def _region(check: dict[str, Any]) -> str:
    """Letra de la región de Bellos y Bakas (2017) de un caso, que la nota de la verificación trae."""
    note = check.get("note") or ""
    return note[len("Region "):].split(" ", 1)[0] if note.startswith("Region ") else "–"

_LOAD_KEYS = ("P [kN]", "Vx [kN]", "Vy [kN]", "Mx [kN-m]", "My [kN-m]")


def _loads_table(loads: list[dict[str, Any]], column: str | None = None) -> Block:
    rows = [[*([column] if column else []), load["case"], f"{load['dead_factor']:.2f}", f"{load['live_factor']:.2f}",
             "sí" if load["seismic"] else "no", *(number(load[key], unit_of(key)[1]) for key in _LOAD_KEYS)] for load in loads]
    headers = [*(["Columna"] if column else []), "Caso", "Factor D", "Factor L", "Sismo",
               *(f"{unit_of(key)[0]} ({unit_of(key)[1]})" for key in _LOAD_KEYS)]
    return {"kind": "table", "headers": headers, "rows": rows}

def _deep_alert(deep: bool, subject: str) -> list[Block]:
    """Aviso de viga de gran altura declarada (D-089): se verifican sus criterios, pero la resistencia es seccional."""
    if not deep:
        return []
    return [{"kind": "alert", "text": f"{subject} está declarada de gran altura (ACI 9.9.1.1, NSR-10 C.11.7.1): se verifican "
                                      "el límite de sección y el refuerzo distribuido; la flexión y el cortante son del cálculo "
                                      "seccional, que no considera la distribución no lineal de deformaciones (ACI 9.9.1.2, "
                                      "NSR-10 C.11.7.2). El análisis no lineal o el puntal-tensor quedan a cargo del analista "
                                      "(D-089)."}]

def _punching_corners(items: list[Located]) -> list[Block]:
    """Esfuerzo de punzonamiento en cada esquina del perímetro crítico (D-083), como una matriz por columna o grupo
    (D-103): una fila por combinación, una columna por esquina con sus coordenadas en el encabezado, vu,máx y la esquina
    crítica; el máximo de cada fila va resaltado."""
    groups: dict[str, list[dict[str, Any]]] = {}
    for _, check in items:
        if check["name"] == "Punzonamiento" and "esquina 1 v [MPa]" in check["values"]:
            label = check["note"].split(":")[0] if (check["note"] or "").startswith("Columna") else ""
            groups.setdefault(label, []).append(check)
    if not groups:
        return []
    blocks: list[Block] = [{"kind": "h2", "text": "Esfuerzos de punzonamiento en las esquinas del perímetro crítico"}]
    for label, checks in groups.items():
        values = checks[0]["values"]
        count = sum(1 for key in values if key.startswith("esquina ") and key.endswith(" v [MPa]"))
        headers = ["Combinación", *(f"Esquina {i} ({number(values[f'esquina {i} x [mm]'], 'mm')}, "
                                    f"{number(values[f'esquina {i} y [mm]'], 'mm')}) mm" for i in range(1, count + 1)),
                   "vu,máx (MPa)", "Esquina crítica"]
        rows, bold = [], []
        for row_index, check in enumerate(checks):
            stresses = [check["values"][f"esquina {i} v [MPa]"] for i in range(1, count + 1)]
            critical = max(range(count), key=lambda i: stresses[i])
            rows.append([check.get("case") or "–", *(f"{stress:.3f}" for stress in stresses), f"{stresses[critical]:.3f}",
                         str(critical + 1)])
            bold.append([row_index, critical + 1])
        if label:
            blocks.append({"kind": "p", "text": label})
        blocks.append({"kind": "table", "headers": headers, "rows": rows, "bold": bold})
    blocks.append({"kind": "note", "text": "Coordenadas respecto al centroide de la base. vu = Vu/(b0·d) + γv,x·Msc,x·(x − xc)/Jc,x + "
                                           "γv,y·Msc,y·(y − yc)/Jc,y, con la carga neta de Bellos dentro del área crítica; "
                                           "en negrilla, el máximo de cada combinación."})
    return blocks

def _bar_text(bars: dict[str, Any] | None, extra: str = "") -> str:
    if bars is None:
        return "no hay"
    return f"{bars['designation']} c/{bars['spacing']:.0f} mm{extra}, {END_TEXT[bars['end']]}"

_SECTION_HEADERS = {"V": ("V máx (kN)", "V mín (kN)"), "M": ("M máx (kN·m)", "M mín (kN·m)")}


def _envelope_blocks(envelopes: list[tuple[dict[str, Any], str]], files: list[Path] | None, number_text: str) -> list[Block]:
    """Por cada envolvente (con el texto de dónde está), el diagrama de cortante y el de momento (en el orden de files),
    cada uno con la tabla de sus secciones críticas (D-104)."""
    blocks: list[Block] = []
    paths = iter(files or [])
    index = 1
    for envelope, where in envelopes:
        per_metre = " por metro" if envelope["per_metre"] else ""
        for key, name, _, _ in QUANTITIES:
            heading = f"{number_text}.{index} {name} {where}"
            index += 1
            blocks.append({"kind": "h3", "text": heading})
            figure = next(paths, None)
            if figure is not None:
                blocks.append({"kind": "image", "path": str(figure), "aspect": DIAGRAM_ASPECT, "caption": f"{name} {where}"})
            unit = "kN" if key == "V" else "kN·m"
            high, low = _SECTION_HEADERS[key]
            rows = [[section["label"], number(section["position [mm]"], "mm"),
                     number(section[f"{key} max [{'kN' if key == 'V' else 'kN-m'}]"], unit), section[f"{key} max case"],
                     number(section[f"{key} min [{'kN' if key == 'V' else 'kN-m'}]"], unit), section[f"{key} min case"]]
                    for section in envelope.get("sections", [])]
            if rows:
                blocks.append({"kind": "table", "headers": ["Sección crítica", "Posición (mm)", f"{high}{per_metre}", "Caso",
                                                            f"{low}{per_metre}", "Caso"], "rows": rows})
    return blocks

def _cost_blocks(data: dict[str, Any]) -> list[Block]:
    """El costo del elemento con los precios declarados (D-228), de una unidad y de las N; vacío sin precios."""
    if "cost" not in data:
        return []
    units, prices = data["units"], data["prices"]
    columns = [data["cost"], *([data["total"]["cost"]] if units > 1 else [])]
    names = {"concrete": "Concreto", "steel": "Acero", "total": "Total"}
    return [
        {"kind": "p", "text": f"Costo con los precios declarados: {money(prices['concrete_per_m3'], 2)} por m³ de concreto y "
                              f"{money(prices['steel_per_kg'], 2)} por kg de acero, en la moneda del proyecto. Solo incluye el concreto "
                              "y el acero de la cartilla; no incluye formaleta, mano de obra ni placas (D-228)."},
        {"kind": "table", "headers": ["Costo", "1 unidad", *([f"{units} unidades"] if units > 1 else [])],
         "rows": [[text, *(money(column[key]) for column in columns)] for key, text in names.items()]},
    ]


def _detailing_chapter(footing: dict[str, Any], drawings: list[DrawingFigure] | None) -> list[tuple[str, Callable[[str], list[Block]]]]:
    """Capítulo "Despiece y cantidades" (D-125) si el proyecto pidió despiece, con las vistas del refuerzo y el croquis de
    las formas de la cartilla si pidió dibujo (D-126)."""
    data = footing.get("detailing")
    if not data:
        return []

    def build(_: str) -> list[Block]:
        rows = [[row["mark"], row["group"], row["designation"], row["shape"], str(row["count"]),
                 " ".join(f"{name}={value:.0f}" for name, value in row["dimensions [mm]"].items()),
                 f"{row['cut_length [mm]']:.0f}", f"{row['mass [kg]']:.1f}"] for row in data["rows"]]
        totals = [[designation, f"{mass:.1f}"] for designation, mass in data["steel_by_designation [kg]"].items()]
        notes = sorted({row["note"] for row in data["rows"] if row["note"]})
        units, total = data["units"], data["total"]
        members = ", ".join(data["members"])
        many = [[row["mark"], row["designation"], str(item["count"]), f"{item['mass [kg]']:.1f}"]
                for row, item in zip(data["rows"], total["rows"], strict=True)]
        many_totals = [[designation, f"{mass:.1f}"] for designation, mass in total["steel_by_designation [kg]"].items()]
        return [
            {"kind": "p", "text": f"Tipo {data['element']}: se construye {units} {'vez' if units == 1 else 'veces'} "
                                  f"({members}; D-159). La cartilla es la de una unidad"
                                  + ("." if units == 1 else f"; la segunda tabla, la de las {units} unidades.")},
            {"kind": "p", "text": "Convención de DL-NET (D-147): la longitud de corte es el tramo exterior A, redondeado hacia "
                                  "arriba a 10 mm, más cada gancho (L con 90°, U con 180°), redondeado hacia arriba a 50 mm; el "
                                  "gancho de 135° de una barra, por el eje, a 10 mm; el estribo, L = 2·(b + h) + 2·g con b × h "
                                  "exteriores y g = "
                                  "extensión + arco del doblez por el eje − 0.5·(D + 0.5·db), hacia arriba a 10 mm (D-160). "
                                  "Forma por sus extremos "
                                  "(recta, L, U, 135 o E, D-150); dimensiones en mm. Longitud comercial "
                                  f"{data['stock_length [mm]']:.0f} mm (las barras más largas se empalman por traslapo, "
                                  "escalonado). Ganchos, doblados y empalmes del perfil."},
            {"kind": "table", "headers": ["Marca", "Grupo", "Barra", "Forma", "Cant.", "Dimensiones (mm)", "L corte (mm)", "Peso (kg)"],
             "rows": rows},
            {"kind": "table", "headers": ["Barra", "Peso (kg)"],
             "rows": [*totals, ["Total acero", f"{data['steel [kg]']:.1f}"], ["Concreto (m³)", f"{data['concrete [m3]']:.3f}"]]},
            *([{"kind": "table", "headers": ["Marca", "Barra", f"Cant. ({units} u.)", f"Peso {units} u. (kg)"], "rows": many},
               {"kind": "table", "headers": ["Barra", f"Peso {units} u. (kg)"],
                "rows": [*many_totals, ["Total acero", f"{total['steel [kg]']:.1f}"],
                         ["Concreto (m³)", f"{total['concrete [m3]']:.3f}"]]}] if units > 1 else []),
            *_cost_blocks(data),
            *({"kind": "p", "text": f"Nota: {note}."} for note in notes),
            *({"kind": "image", "path": str(path), "aspect": aspect, "caption": caption} for path, aspect, caption in drawings or []),
        ]

    return [("Despiece y cantidades", build)]

_END_NAMES = {"straight": "recto", "hook90": "gancho 90°", "hook180": "gancho 180°"}  # D-203: el extremo de las barras de un tirante


_STM_JOINT = ("Método de las combinaciones: un solo modelo que resiste todas las combinaciones, con las fuerzas de cada una "
              "en las mismas barras (joint, D-187).")


_STM_SCENARIOS = ("Método de las combinaciones: diseño por límite inferior por escenario (scenarios, D-202). Cada combinación "
                  "(o grupo de combinaciones proporcionales) es un escenario con su propio modelo en equilibrio con sus cargas; "
                  "como no ocurren dos escenarios a la vez, el refuerzo es la envolvente: un tirante en la misma posición en "
                  "varios escenarios se coloca una sola vez, con el mayor Ats,req, y cada escenario se verifica con su modelo "
                  "contra ese refuerzo. Es el enfoque 2 de Xia, Langelaar y Hendriks (2022, Engineering Structures 266): un "
                  "modelo por combinación con los aceros superpuestos. Riesgo: en sus ejemplos dio de 39 % a 70 % más acero que "
                  "el modelo compuesto (MOST) y una combinación con capacidad de 0.93 en el análisis no lineal, por la "
                  "ductilidad limitada del concreto.")
