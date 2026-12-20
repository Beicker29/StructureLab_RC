"""Memoria de la zapata combinada y de la T invertida (D-080 a D-083, D-104, D-119)."""

from collections.abc import Callable
from pathlib import Path
from typing import Any

from structurelab_rc.domain.development import END_TEXT
from structurelab_rc.reporting.document.common import (
    _CHAPTER_TITLES,
    _MATERIAL_HEADERS,
    _STIRRUP_ENDS,
    Block,
    DrawingFigure,
    Located,
    _assemble,
    _bar_text,
    _chapter,
    _dcr,
    _deep_alert,
    _detailing_chapter,
    _dowel_text,
    _envelope_blocks,
    _governing_by,
    _layers,
    _loads_table,
    _mat_text,
    _material_rows,
    _notes,
    _properties_rows,
    _punching_corners,
    _requirements,
    _soil_pressures,
    _soil_rows,
    _stirrups,
    _summary,
    _title,
)
from structurelab_rc.reporting.glossary import classify, display, number

_COMBINED_CONVENTIONS = (
    "Zapata combinada rectangular de dos o más columnas alineadas, rígida, con la presión lineal y sin tracción de Bellos "
    "y Bakas (2017) de la resultante de las columnas (D-080, D-163). Dirección principal: la de la viga que une las columnas; secundaria: "
    "la transversal. Ejes globales declarados, con el origen en el centroide de la base (D-094, D-101).",
    "Las fuerzas de cada columna actúan en su eje a la altura h + pedestal: el cortante horizontal produce un momento en "
    "la base, que entra en la presión, en la viga de la dirección principal y en el punzonamiento.",
    "Viga de la dirección principal revisada con el código de vigas en sus secciones críticas (mayores momentos y a d de "
    "las caras), con Vc y Av,min de cimentación; en una cara de columna el cortante es el de la sección a d (D-081, D-082).",
    "Torsión T(x) por equilibrio: el momento estático de cada columna respecto al eje de la viga (F·y − Mx + H·Vy) menos "
    "el de la carga neta del suelo (D-088). En la combinada rectangular es torsión de placa (Wood-Armer, decisión del "
    "usuario, D-118): mxy = T/B uniforme en el ancho; las barras x se revisan con máx(M + |T|, 0) abajo y mín(M − |T|, 0) "
    "arriba; las franjas con su momento ± b·|mxy|, y las barras y fuera de las franjas con ±|mxy| por metro. En la T "
    "invertida, el alma se revisa con la torsión de vigas (Tu a d de la cara, combinada con el cortante).",
    "T invertida (beam): la viga es una T volteada con el ala de viga aislada (≤ 4bw y solo si h ≥ 0.5bw, ACI "
    "6.3.2.2, NSR-10 C.8.12.4), las barras inferiores de la dirección principal dentro del ala y As,min con el ala a "
    "tracción por ser isostática; "
    "las aletas son voladizos por metro desde la cara de la viga; sin punzonamiento, franjas ni transferencia γf·Msc: la "
    "carga de la columna la toma la viga (D-093).",
    "Franja transversal (dirección secundaria) bajo cada columna de ancho columna + d/2 a cada lado, con la carga neta de "
    "la columna repartida en el ancho con la forma de la presión, revisada también con el código de vigas (D-080, D-082, "
    "D-095); el par de la columna que la franja no equilibra lo lleva la zapata como torsión (de placa en la combinada "
    "rectangular, D-118) y la fuerza horizontal transversal como fuerza axial de la franja se desprecia (D-088).",
    "Punzonamiento por columna con la carga neta de Bellos dentro del perímetro crítico; el esfuerzo se evalúa en cada "
    "esquina con el cortante directo y el del momento transferido en los dos ejes, y gobierna la mayor (D-083).",
    "Acero mínimo por punzonamiento (ACI 8.6.1.2) aplicado a la zapata combinada por criterio del usuario, aunque 13.3.2.1 "
    "la remite a los capítulos 7 y 9 (D-087).",
    "Transferencia de momento por flexión (ACI 8.4.2.2, NSR-10 C.11.11.7.1 y C.13.5.3): γf·Msc frente a la malla inferior "
    "dentro de bslab; no se suma al momento de la zapata. Su parte negativa la resisten las barras superiores dentro de "
    "bslab (top y band superior) o, sin ellas, el concreto simple si se permite; si no alcanzan, no cumple: no se pasa a la "
    "viga de cimentación (decisión del usuario, D-120).",
)


_COMBINED_LIMITATIONS = (
    "El pedestal no aporta empuje pasivo: el pasivo solo actúa sobre el espesor de la zapata (decisión del usuario, "
    "D-092).",
    "Nivel freático: falta implementación; la presión, el contacto, el deslizamiento y el volcamiento se calculan sin agua "
    "(sin subpresión ni pesos sumergidos) (D-092).",
    "Torsión de placa con mxy = T/B uniforme en el ancho (conservador: no cuenta con el cortante de borde de Kirchhoff) "
    "y Wood-Armer desacoplado (my = 0 para las barras x, mx = 0 para las y), que cumple su criterio (D-118).",
    "T invertida, torsión del alma: la de compatibilidad (Tu reducido a φTcr), la reducción de Aℓ en la zona comprimida, "
    "la prolongación (bt + d) del refuerzo, el desarrollo de Aℓ en los extremos y el gancho de 135° de los estribos "
    "cerrados no se verifican (D-088).",
    "Si los perímetros de punzonamiento de columnas vecinas se traslapan, se revisa además el perímetro común de cada "
    "grupo encadenado (D-086, D-163); si dos franjas se montan, cada una llega al punto medio entre las caras. Si "
    "la presión es nula en la línea de una columna, su franja usa la presión integrada en su ancho o, sin ella, la carga "
    "uniforme (D-085).",
    "Revisión en una dirección (ACI 13.3.2); el comportamiento en dos direcciones (13.3.4) no está implementado y se avisa "
    "cuando B ≥ ℓn, la luz libre entre las caras de dos columnas vecinas (D-091).",
    "Viga de la dirección principal de gran altura (deep_beam): la resistencia por análisis no lineal o puntal-tensor no "
    "se verifica (D-089). Otras formas de zapata combinada y columnas no alineadas: no cubiertas.",
)


def _combined_label(item: Located) -> str:
    """Fila del índice DCR de la zapata combinada (D-119): la verificación, su dirección (principal; secundaria en las
    franjas, fuera de ellas o en las aletas) y el signo del momento de su sección, si lo tiene."""
    check = item[1]
    note = check["note"] or ""
    named = display(check["name"])
    if classify(check["name"])[0] in ("development", "bearing", "punching", "geotechnical"):
        return named  # su nombre ya dice la barra, la columna o el caso
    if note.startswith("Franja"):
        where = " dirección secundaria (franjas)"
    elif note.startswith("Fuera de las franjas"):
        where = " dirección secundaria (fuera de las franjas)"
    elif note.startswith("Aleta"):
        where = " dirección secundaria (aletas)"
    elif check.get("z [mm]") is not None:
        where = " dirección principal"
    else:
        where = ""
    sign = next((f" {text}" for text in ("momento positivo", "momento negativo") if text in note), "")
    if not sign and "concreto simple" in check["name"]:
        sign = " momento negativo"
    # Si el nombre ya trae la dirección (p. ej. "Dirección secundaria: …"), no se repite.
    repeated = bool(where) and where.strip().split(" (")[0].lower() in named.lower()
    return named + ("" if repeated else where) + sign

def _two_way_alert(footing: dict[str, Any]) -> list[Block]:
    """Aviso de zapata ancha (D-091): B ≥ ℓn; se revisa en una dirección, pero puede trabajar en dos."""
    warning = footing.get("two_way_warning")
    if not warning:
        return []
    span = warning.get("tramo", "entre columnas")  # D-163: con más de dos columnas, el tramo interior más corto
    return [{"kind": "alert", "text": f"El ancho B = {number(warning['B [mm]'], 'mm')} mm alcanza la luz libre {span} "
                                      f"ℓn = {number(warning['ln [mm]'], 'mm')} mm (B/ℓn = {warning['B/ln']:.2f}): la zapata "
                                      "puede trabajar en dos direcciones (ACI 13.3.4). Se revisa en una dirección (ACI "
                                      "13.3.2); la revisión en dos direcciones no está implementada (D-091)."}]

def _beam_shear_alert(footing: dict[str, Any]) -> list[Block]:
    """Aviso al comienzo de la memoria si el refuerzo transversal de la viga de cimentación debe tomar cortante de las
    franjas que excede φVc (D-103): el mayor excedente de cada columna, con su caso y su sección (D-148)."""
    shears = footing.get("foundation_beam_shears", [])
    if not shears:
        return []
    largest: dict[str, dict[str, Any]] = {}
    for item in shears:
        if item["column"] not in largest or item["V [kN]"] > largest[item["column"]]["V [kN]"]:
            largest[item["column"]] = item
    parts = "; ".join(f"columna {column}: {number(item['V [kN]'], 'kN')} kN ({item['case']}, {item['section']})"
                      for column, item in largest.items())
    return [{"kind": "alert", "tone": "danger",
             "text": f"El cortante de las franjas de la dirección secundaria excede φVc. Mayor excedente que debe suministrar "
                     f"el refuerzo transversal de la viga de cimentación: {parts}. Esas verificaciones se reportan con "
                     "DCR = 0.99. Ver la tabla \"Cortante para el refuerzo transversal de la viga de cimentación\" (D-103)."}]

def _beam_shears(footing: dict[str, Any]) -> list[Block]:
    """Tabla de los cortantes de franja que debe tomar la viga de cimentación (D-103)."""
    shears = footing.get("foundation_beam_shears", [])
    if not shears:
        return []
    rows = [[item["case"], item["column"], item["section"], number(item["V [kN]"], "kN")] for item in shears]
    return [{"kind": "h2", "text": "Cortante para el refuerzo transversal de la viga de cimentación"},
            {"kind": "alert", "tone": "danger",
             "text": "Vu > φVc en estas secciones de las franjas: el cortante excedente debe ser asumido por el refuerzo "
                     "transversal de la viga de cimentación (no se verifica aquí; DCR = 0.99 en la revisión de la franja, D-114)."},
            {"kind": "table", "headers": ["Caso", "Columna", "Sección de la franja", "Vu − φVc (kN)"], "rows": rows}]

def _combined_axes(footing: dict[str, Any]) -> tuple[str, str]:
    """Ejes globales de la dirección principal y de la secundaria de la zapata combinada (D-094, D-101)."""
    principal = (footing["geometry [mm]"].get("principal_direction") or "x").upper()
    return principal, "Y" if principal == "X" else "X"

def _combined_where(check: dict[str, Any], axes: tuple[str, str]) -> str:
    """Ubicación de una verificación de la zapata combinada, en los ejes declarados (D-101): el caso y la dirección
    principal (z a lo largo de la viga y sección), la franja (z desde el borde −secundario) o la columna."""
    principal, secondary = axes
    case = f"caso {check['case']}" if check.get("case") else "toda la zapata"
    note = check["note"].split(":")[0].split(";")[0]
    z = check.get("z [mm]")
    if note.startswith("Franja"):
        return f"{case}, {note}" + (f" (z = {z:.0f} mm desde −{secondary})" if z is not None else "")
    if note.startswith("Aleta"):
        return f"{case}, {note}"
    if note.startswith("Columna"):
        return f"{case}, {note}"
    if z is not None:
        return f"{case}, dirección principal en z = {z:.0f} mm desde −{principal} ({note[:1].lower() + note[1:]})"
    return case

def _top_text(top: dict[str, Any] | None) -> str:
    """Las barras superiores de la zapata combinada (D-099): cada dirección declarada (y en todo el largo), la primera
    y cómo terminan."""
    if top is None:
        return "no hay"
    sets = [f"barras {direction} {top[direction]['designation']} c/{top[direction]['spacing']:.0f} mm"
            + (" (todo el largo)" if direction == "y" else "") + f", {END_TEXT[top[direction]['end']]}"
            for direction in ("x", "y") if top.get(direction)]
    first = f"; primero {top['first']}" if top.get("first") else ""
    return f"{'; '.join(sets)}{first}"

def _combined_materials(results: dict[str, Any], number_text: str) -> list[Block]:
    """1.1 Concreto estructural, 1.2 Acero de refuerzo y 1.3 Suelo (D-104)."""
    concrete, steel = _material_rows(results)
    soil = _soil_rows(results)
    weight = [row for row in soil if row[0].startswith("Peso unitario del concreto")]
    concrete += [[*row, "Dato del usuario"] for row in weight]
    ground = [row for row in soil if not row[0].startswith("Peso unitario del concreto")]
    return [{"kind": "h2", "text": f"{number_text}.1 Concreto estructural"},
            {"kind": "table", "headers": _MATERIAL_HEADERS, "rows": concrete},
            {"kind": "h2", "text": f"{number_text}.2 Acero de refuerzo"},
            {"kind": "table", "headers": _MATERIAL_HEADERS, "rows": steel},
            {"kind": "h2", "text": f"{number_text}.3 Suelo"},
            {"kind": "table", "headers": ["Propiedad (dato del usuario)", "Valor", "Unidad"], "rows": ground}]

def _plan_rows(g: dict[str, Any]) -> list[list[str]]:
    """La planta trapezoidal o en T/L (D-164): su forma declarada, la caja que la contiene y su centroide en el sistema de
    la planta (a desde el borde negativo de la dirección principal, t desde la línea de referencia)."""
    plan = g["plan"]
    if plan["shape"] == "trapezoid":
        shape = (f"trapecio de largo {plan['length']:.0f} mm; extremo negativo de {plan['start']['low']:.0f} a "
                 f"{plan['start']['high']:.0f} mm, extremo positivo de {plan['end']['low']:.0f} a {plan['end']['high']:.0f} mm")
    else:
        shape = "en tramos: " + "; ".join(f"{part['length']:.0f} mm de {part['low']:.0f} a {part['high']:.0f}"
                                          for part in plan["parts"])
    return [["Planta (D-164)", shape, "–"],
            ["Caja de la planta a lo largo de X (lx)", number(g["lx"], "mm"), "mm"],
            ["Caja de la planta a lo largo de Y (ly)", number(g["ly"], "mm"), "mm"],
            ["Centroide en el sistema de la planta (a, t)", f"({g['centroid']['a']:.0f}, {g['centroid']['t']:.0f})", "mm"]]

def _combined_geometry(results: dict[str, Any], footing: dict[str, Any], number_text: str) -> list[Block]:
    """2.1 Zapata combinada, 2.2 Acero de refuerzo, 2.3 Suelo y 2.4 Columnas (D-104)."""
    g = footing["geometry [mm]"]
    principal, secondary = _combined_axes(footing)
    rows = [["Dirección principal (la de la viga que une las columnas)", f"{principal} global", "–"],
            *(_plan_rows(g) if g.get("plan") else
              [["Dimensión a lo largo de X (lx)", number(g["lx"], "mm"), "mm"],
               ["Dimensión a lo largo de Y (ly)", number(g["ly"], "mm"), "mm"]]),
            ["Espesor (h)" if not g.get("beam") else "Espesor de la zarpa (h)", number(g["h"], "mm"), "mm"],
            *([["Ancho de la viga (bw, T invertida)", number(g["beam"]["width"], "mm"), "mm"],
               ["Altura total de la viga (H)", number(g["beam"]["height"], "mm"), "mm"]] if g.get("beam") else []),
            ["Recubrimiento libre", number(g["cover"], "mm"), "mm"]]
    columns = [[column["id"], number(column["cx"], "mm"), number(column["cy"], "mm"), number(column["x"], "mm"), number(column["y"], "mm"),
                _dowel_text(column.get("dowels")),
                _bar_text(column.get("band")), _bar_text(column.get("band_top"))] for column in footing["columns"]]
    reinforcement = footing["reinforcement"]
    stirrups = reinforcement.get("stirrups")
    skin = reinforcement.get("skin")
    bars = [["Malla inferior", _mat_text(reinforcement["bottom"])],
            ["Barras superiores", _top_text(reinforcement.get("top"))],
            ["Estribos de la viga (dirección principal)", "no hay" if stirrups is None else
             f"{stirrups['legs']} ramas {stirrups['designation']} c/{stirrups['spacing']:.0f} mm, {_STIRRUP_ENDS[stirrups['end']]}"],
            ["Refuerzo superficial (caras largas)", _bar_text(skin, " en vertical" if skin else "")]]
    if g.get("beam"):
        # T invertida (D-106): el refuerzo de la viga va en sus capas; la malla es la de la zarpa.
        beam = g["beam"]
        covered = "el ala efectiva" if beam.get("bottom_width") is None else f"{beam['bottom_width']:.0f} mm"
        bars = [["Viga: capas (profundidad desde la cara superior)", _layers(beam)],
                ["Viga: estribos", _stirrups(beam)],
                ["Ancho que cubre la capa inferior de la viga", covered],
                ["Malla inferior de la zarpa (barras x fuera de ese ancho; barras y de las aletas)",
                 _mat_text(reinforcement["bottom"])]]
    return [{"kind": "h2", "text": f"{number_text}.1 Zapata combinada"},
            {"kind": "table", "headers": ["Dimensión (dato del usuario)", "Valor", "Unidad"], "rows": rows},
            _axes_note(principal, secondary),
            {"kind": "p", "text": "Propiedades calculadas a partir de las dimensiones (nunca declaradas):"},
            {"kind": "table", "headers": ["Propiedad", "Valor", "Unidad"], "rows": _properties_rows(footing)},
            {"kind": "h2", "text": f"{number_text}.2 Acero de refuerzo"},
            {"kind": "table", "headers": ["Refuerzo", "Descripción"], "rows": bars},
            {"kind": "h2", "text": f"{number_text}.3 Suelo"},
            {"kind": "table", "headers": ["Dimensión (dato del usuario)", "Valor", "Unidad"],
             "rows": [["Altura del relleno sobre la zapata", number(g["fill_height"], "mm"), "mm"]]},
            {"kind": "h2", "text": f"{number_text}.4 Columnas"},
            {"kind": "table",
             "headers": ["Columna", "cx (mm)", "cy (mm)", "x (mm)", "y (mm)", "Pasadores", "Refuerzo bajo la columna (band)",
                         "Band superior"],
             "rows": columns},
            {"kind": "table", "headers": ["Dimensión (dato del usuario)", "Valor", "Unidad"],
             "rows": [["Altura de los pedestales", number(g["pedestal_height"], "mm"), "mm"]]},
            {"kind": "note", "text": "x e y ubican el eje de cada columna respecto al centroide de la base."}]

def _axes_note(principal: str, secondary: str) -> Block:
    """Los ejes de la memoria (D-101): los globales declarados; la dirección principal y la secundaria."""
    return {"kind": "note", "text": f"Ejes globales declarados en toda la memoria. Dirección principal: {principal} global, la de "
                                    f"la viga que une las columnas; dirección secundaria: {secondary} global, la de las franjas "
                                    "transversales o las aletas. El cálculo trabaja en ejes de la viga y sus resultados se "
                                    "devuelven a los ejes declarados (D-094, D-101)."}

def _combined_actions(footing: dict[str, Any], figure: Path | None, diagrams: list[Path] | None, number_text: str) -> list[Block]:
    """3.1 Sobrecargas, 3.2 combinaciones de servicio (ASD), 3.3 combinaciones mayoradas (LRFD), 3.4 presión sobre el suelo
    y 3.5 solicitaciones internas (D-104)."""
    g = footing["geometry [mm]"]
    blocks: list[Block] = [
        {"kind": "h2", "text": f"{number_text}.1 Sobrecargas"},
        {"kind": "table", "headers": ["Sobrecarga (dato del usuario)", "Valor", "Unidad"],
         "rows": [["Sobrecarga muerta (qD)", number(g["surcharge_dead [kN/m2]"], "kN/m²"), "kN/m²"],
                  ["Sobrecarga viva (qL)", number(g["surcharge_live [kN/m2]"], "kN/m²"), "kN/m²"]]}]
    titles = (("service", f"{number_text}.2 Combinaciones de esfuerzos admisibles (ASD)"),
              ("factored", f"{number_text}.3 Combinaciones de resistencia última (LRFD)"))
    for kind, title in titles:
        blocks.append({"kind": "h2", "text": title})
        tables = [_loads_table([load for load in column["loads"] if load["kind"] == kind], column["id"]) for column in footing["columns"]]
        rows = [row for table in tables for row in table["rows"]]
        if not rows:
            blocks.append({"kind": "p", "text": "No aplica: ningún caso de este tipo."})
            continue
        blocks += [{"kind": "p", "text": "Fuerzas de cada columna sobre la zapata, en la base de la columna; P > 0 en compresión."},
                   {**tables[0], "rows": rows}]
    blocks += _soil_pressures(footing, figure, f"{number_text}.4 Presión sobre el suelo")
    blocks += _internal_forces(footing, diagrams, f"{number_text}.5")
    # 3.6 Momentos de diseño por Wood-Armer de las secciones gobernantes (D-118), si hay torsión de placa.
    items = [(_combined_where(check, _combined_axes(footing)), check) for check in footing["checks"]]
    return blocks + _wood_armer_table(items, f"{number_text}.6")

def _internal_forces(footing: dict[str, Any], files: list[Path] | None, number_text: str) -> list[Block]:
    """Solicitaciones internas (D-095, D-104): por elemento (dirección principal, cada franja o las aletas), el diagrama
    envolvente de cortante y el de momento, cada uno con la tabla de sus secciones críticas."""
    blocks: list[Block] = [{"kind": "h2", "text": f"{number_text} Solicitaciones internas"}]
    diagrams = footing.get("diagrams")
    if not diagrams:
        return [*blocks, {"kind": "p", "text": "No aplica: la zapata no tiene casos mayorados en equilibrio."}]
    principal, secondary = _combined_axes(footing)
    blocks.append({"kind": "p", "text": "Envolvente de los casos mayorados: en cada posición, el mayor y el menor valor entre todos "
                                        "los casos. M > 0 tracciona la cara inferior; V es el del cuerpo libre a la izquierda "
                                        f"(desde −{principal} en la dirección principal y desde −{secondary} en la secundaria). "
                                        "Posiciones desde el centroide de la base. Las tablas dan, en cada sección crítica, el "
                                        "máximo y el mínimo de la envolvente y su caso."})
    located = []
    for envelope in [diagrams["principal"], *diagrams["secondary"]]:
        title = envelope["title"]
        where = f"en la dirección principal ({principal} global)" if title == "Dirección principal" else \
            f"en la dirección secundaria ({secondary} global), {title[:1].lower() + title[1:]}"
        located.append((envelope, where))
    return blocks + _envelope_blocks(located, files, number_text)

def _negative(item: Located) -> bool:
    """Verificación del momento negativo (D-095): su sección lo dice en la nota, o es de concreto simple (cara superior)."""
    check = item[1]
    return "momento negativo" in (check["note"] or "") or "concreto simple" in check["name"]

def _flexure_by_sign(number_text: str, items: list[Located], negative: bool, full: bool) -> list[Block]:
    """La revisión del momento de un signo; si ningún caso lo produce, lo dice (D-095)."""
    own = [item for item in items if _negative(item) == negative]
    if not any(classify(check["name"])[0] == "flexure" for _, check in own):
        sign = "negativo (tracción en la cara superior)" if negative else "positivo (tracción en la cara inferior)"
        return [{"kind": "p", "text": f"No aplica: ningún caso mayorado produce momento {sign} en las secciones revisadas."}]
    return _chapter("flexure", number_text, own, full)

def _t_secondary(across: str, strips: list[Located], footing: dict[str, Any],
                 full: bool) -> list[tuple[str, Callable[[str], list[Block]]]]:
    """Los capítulos de la dirección secundaria de la T invertida: las aletas, sin franjas ni torsión de placa (D-093)."""
    return [(f"{across}: momento positivo", lambda n: _flexure_by_sign(n, strips, False, full)),
            (f"{across}: momento negativo", lambda n: _flexure_by_sign(n, strips, True, full)),
            (f"{across}: fuerza cortante", lambda n: [*_chapter("shear", n, strips, full), *_beam_shears(footing)])]

def _per_group(number_text: str, items: list[Located], build: Callable[[str, list[Located]], list[Block]]) -> list[Block]:
    """Un subcapítulo por franja o por columna (D-119): el grupo es el comienzo de la nota ("Franja transversal de la
    columna C1", "Columna C1", "Columnas C1 y C2 (perimetro comun)"); las revisiones de cada grupo con su ubicación
    gobernante, un nivel más abajo."""
    strips: dict[str, list[Located]] = {}
    for item in items:
        strips.setdefault(item[1]["note"].split(",")[0].split(":")[0], []).append(item)
    blocks: list[Block] = []
    for index, (title, own) in enumerate(strips.items(), start=1):
        blocks.append({"kind": "h2", "text": f"{number_text}.{index} {title}"})
        blocks += [{**block, "kind": "h3"} if block["kind"] == "h2" else block for block in build(f"{number_text}.{index}", own)]
    return blocks or build(number_text, items)

def _wood_armer_table(items: list[Located], number_text: str) -> list[Block]:
    """Momentos de diseño por Wood-Armer (D-118) en las secciones que gobiernan la flexión de cada zona y cara: mx, my y
    mxy por unidad de ancho y los mx*, my* de cada cara que trae cada verificación; sin torsión de placa, nada."""
    flexure = [item for item in items if "mxy [kN-m/m]" in item[1]["values"] and classify(item[1]["name"])[0] == "flexure"]
    if not any(abs(check["values"]["mxy [kN-m/m]"]) > 0 for _, check in flexure):
        return []
    keys = ("mx", "my", "mxy", "mx* inf", "mx* sup", "my* inf", "my* sup")
    rows = []
    for title, (where, check) in _governing_by(flexure, _combined_label).items():
        values = check["values"]
        rows.append([title, where, *(number(values.get(f"{key} [kN-m/m]"), "kN·m/m") for key in keys)])
    return [{"kind": "h2", "text": f"{number_text} Momentos de diseño por Wood-Armer (D-118)"},
            {"kind": "p", "text": "Por unidad de ancho (kN·m/m). mx* y my* inf son los momentos de diseño de las barras inferiores "
                                  "(≥ 0) y sup los de las superiores (≤ 0). Las barras x se diseñan con my = 0 y las y con mx = 0 "
                                  "(desacople conservador, D-118); mxy = T/B. Una fila por revisión de flexión en su sección "
                                  "gobernante."},
            {"kind": "table", "headers": ["Revisión", "Ubicación gobernante", "mx", "my", "mxy", "mx* inf", "mx* sup", "my* inf",
                                          "my* sup"], "rows": rows}]

def _outside_chapter(kind: str, number_text: str, items: list[Located], negative: bool | None, full: bool) -> list[Block]:
    """Un capítulo de la dirección secundaria fuera de las franjas band (D-119): la flexión de un signo o el cortante de
    la torsión de placa; sin torsión, no hay nada que revisar allí (solo retracción y temperatura, D-116)."""
    own = [item for item in items if classify(item[1]["name"])[0] == kind and (negative is None or _negative(item) == negative)]
    if not own:
        return [{"kind": "p", "text": "No aplica: sin torsión de placa fuera de las franjas band, my = 0 y solo rige el mínimo "
                                      "de retracción y temperatura (D-116, D-118)."}]
    return _chapter(kind, number_text, own, full)

def combined_document(results: dict[str, Any], footing: dict[str, Any], full: bool,
                      figures: tuple[Path | None, list[Path] | None] = (None, None),
                      drawings: list[DrawingFigure] | None = None) -> list[Block]:
    """Memoria de una zapata combinada (D-080 a D-083): la viga larga y las franjas transversales con las verificaciones de
    vigas, el momento positivo y el negativo por separado y sus diagramas envolventes (D-095), el punzonamiento con los
    esfuerzos de cada esquina, el desarrollo, el aplastamiento y los pasadores. figures = (planta de presiones,
    diagramas); drawings, las vistas del refuerzo (D-126)."""
    figure, diagrams = figures
    axes = _combined_axes(footing)
    principal, secondary = axes
    items: list[Located] = [(_combined_where(check, axes), check) for check in footing["checks"]]
    # La dirección secundaria: franjas o aletas y, aparte, la torsión de placa fuera de las franjas band (D-118, D-119).
    strips = [item for item in items if item[1]["note"].startswith(("Franja", "Aleta"))]
    outside = [item for item in items if item[1]["note"].startswith("Fuera de las franjas")]
    inverted = bool(footing["geometry [mm]"].get("beam"))
    along = f"Dirección principal ({principal} global)"
    across = f"Dirección secundaria ({secondary} global), {'aletas de la zarpa' if inverted else 'franjas transversales'}"
    beyond = f"Dirección secundaria ({secondary} global), fuera de las franjas band"
    beam = [item for item in items if item[1].get("z [mm]") is not None and not item[1]["note"].startswith("Franja")]
    others = [item for item in items if item not in strips and item not in beam and item not in outside]
    counts = {kind: sum(1 for load in footing["columns"][0]["loads"] if load["kind"] == kind) for kind in ("service", "factored")}
    meta = [("Columnas", " y ".join(column["id"] for column in footing["columns"])),
            ("Casos de carga", f"{counts['service']} de servicio y {counts['factored']} mayorados")]
    head = [_title(f"Zapata combinada {footing['id']}", results, meta, items, footing["status"]), _summary(items),
            *_beam_shear_alert(footing),
            *_deep_alert(footing.get("deep_beam", False), "La viga de la dirección principal"),
            *_two_way_alert(footing)]
    chapters: list[tuple[str, Callable[[str], list[Block]]]] = [
        ("Propiedades mecánicas de los materiales", lambda n: _combined_materials(results, n)),
        ("Propiedades geométricas, armado, suelo y columnas", lambda n: _combined_geometry(results, footing, n)),
        ("Solicitaciones", lambda n: _combined_actions(footing, figure, diagrams, n)),
        (_CHAPTER_TITLES["geotechnical"], lambda n: _chapter("geotechnical", n, others, full)),
        (_CHAPTER_TITLES["requirements"], lambda n: _requirements(items, n, axes)),
        (f"{along}: momento positivo", lambda n: _flexure_by_sign(n, beam, False, full)),
        (f"{along}: momento negativo", lambda n: _flexure_by_sign(n, beam, True, full)),
        (f"{along}: fuerza cortante", lambda n: _chapter("shear", n, beam, full)),
        # La torsión de vigas solo en el alma de la T; en la rectangular es de placa y va en la flexión (D-118).
        *([(f"{along}: torsión", lambda n: _chapter("torsion", n, beam, full))] if inverted else []),
        *(_t_secondary(across, strips, footing, full) if inverted else [
            # Franjas (D-119): un subcapítulo por columna; Mu y Vu, la suma de la flexión y la torsión de placa (D-118).
            (f"{across}: momento positivo (flexión + torsión)",
             lambda n: _per_group(n, strips, lambda m, own: _flexure_by_sign(m, own, False, full))),
            (f"{across}: momento negativo (flexión + torsión)",
             lambda n: _per_group(n, strips, lambda m, own: _flexure_by_sign(m, own, True, full))),
            (f"{across}: fuerza cortante (flexión + torsión)",
             lambda n: [*_per_group(n, strips, lambda m, own: _chapter("shear", m, own, full)), *_beam_shears(footing)]),
            # Fuera de las franjas band: M flexión = 0 y la torsión de placa (Wood-Armer) y su cortante ∂mxy/∂x (D-119).
            (f"{beyond}: momento positivo (flexión + torsión)", lambda n: _outside_chapter("flexure", n, outside, False, full)),
            (f"{beyond}: momento negativo (flexión + torsión)", lambda n: _outside_chapter("flexure", n, outside, True, full)),
            (f"{beyond}: fuerza cortante (flexión + torsión)", lambda n: _outside_chapter("shear", n, outside, None, full))]),
        # Punzonamiento: un subcapítulo por columna (y el perímetro común si lo hay), con su cálculo completo.
        *([] if inverted else [(_CHAPTER_TITLES["punching"], lambda n: [
            *_per_group(n, [item for item in others if classify(item[1]["name"])[0] == "punching"],
                        lambda m, own: _chapter("punching", m, own, full)),
            *_punching_corners(others)])]),
        (_CHAPTER_TITLES["development"], lambda n: _chapter("development", n, others, full)),
        (_CHAPTER_TITLES["bearing"], lambda n: _chapter("bearing", n, others, full)),
        ("Índices DCR", lambda _: _dcr(items, _combined_label)),
        *_detailing_chapter(footing, drawings),
        ("Notas y limitaciones", lambda _: _notes(results, _COMBINED_CONVENTIONS, _COMBINED_LIMITATIONS)),
    ]
    return _assemble(head, chapters)
