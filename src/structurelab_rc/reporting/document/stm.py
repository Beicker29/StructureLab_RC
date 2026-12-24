"""Memoria de la región de bielas y tirantes (D-195, D-202)."""

from collections.abc import Callable
from pathlib import Path
from typing import Any

from structurelab_rc.reporting.document.common import (
    _CHAPTER_TITLES,
    _END_NAMES,
    _STM_JOINT,
    _STM_SCENARIOS,
    Block,
    DrawingFigure,
    Located,
    _assemble,
    _chapter,
    _dcr,
    _detailing_chapter,
    _materials,
    _notes,
    _requirements,
    _summary,
    _title,
)
from structurelab_rc.reporting.figures import (
    stm_aspect,
)
from structurelab_rc.reporting.glossary import number

_STM_CONVENTIONS = (
    "Modelo de bielas y tirantes generado por optimización de layout (D-184): ground structure y LP de volumen mínimo con "
    "dos áreas por barra y member adding (He, Gilbert y Song 2019; D-186), optimización geométrica (He y Gilbert 2015; "
    "D-189) y nudos en los cruces de bielas (D-191).",
    "Los puntos de carga y de apoyo declarados en una cara se llevan al centroide del tirante: cover perpendicular a la "
    "cara (D-185); las verificaciones de los nudos y las placas usan el contorno real.",
    "Fuerzas de las barras con tracción positiva, por combinación mayorada declarada.",
    "Barras de los tirantes: la menor área ≥ Ats,req con las barras permitidas, prefiriendo un mismo diámetro en el elemento "
    "y en una sola capa a lo ancho del espesor, con el centroide a cover de la cara (wt = 2·cover); las anulaciones del "
    "usuario por posición prevalecen (D-194).",
    "Cadenas de tirantes (D-196): los tramos colineales (desvío ≤ chain_angle) son una sola barra continua, con las barras "
    "elegidas con el mayor Ats,req de sus tramos; el anclaje se revisa solo en los extremos de la cadena, donde la barra "
    "sigue el eje hasta la cara menos el recubrimiento lateral, el mismo extremo del despiece.",
)


_STM_LIMITATIONS = (
    "Sistema sismorresistente (ACI 23.11): solo con el sismo ya multiplicado por Ωo; 23.11.2 a 23.11.5 no están implementados "
    "(D-226).",
    "Combinaciones generadas desde cargas base (F5c), tirantes en varias capas, despiece de la malla con ángulos distintos de "
    "0° y 90°, choque entre la malla y los tirantes, 3D y cabezales (F7): pendientes.",
)


def _stm_where(check: dict[str, Any]) -> str:
    """El lugar de una verificación de la región: su miembro (barra, nudo o la región) y su combinación."""
    member = check.get("member") or "toda la región"
    return f"{member}, combinación {check['case']}" if check.get("case") else member

def _stm_geometry(region: dict[str, Any]) -> list[Block]:
    geometry = region["geometry"]
    rows = [["Espesor", number(geometry["thickness [mm]"], "mm"), "mm"],
            ["Distancia de la cara al centroide del tirante (cover)", number(geometry["cover [mm]"], "mm"), "mm"],
            ["Separación máxima de la malla", number(geometry["grid_spacing [mm]"], "mm"), "mm"],
            ["Vértices del contorno", str(len(geometry["outline [mm]"])), "–"],
            ["Aberturas", str(len(geometry["openings [mm]"])), "–"]]
    blocks: list[Block] = [{"kind": "table", "headers": ["Dato", "Valor", "Unidad"], "rows": rows},
                           {"kind": "p", "text": "Puntos de apoyo y de carga, del lugar declarado al proyectado (D-185):"}]
    points = [[point["label"], _pair(point["original [mm]"]), _pair(point["projected [mm]"]), _pair(point["offset [mm]"])]
              for point in region["points"]]
    blocks.append({"kind": "table", "headers": ["Punto", "Declarado (mm)", "Proyectado (mm)", "Desplazamiento (mm)"], "rows": points})
    combinations = [[item["id"], " + ".join(f"{factor:g}·{load}" for load, factor in item["factors"].items())]
                    for item in region["combinations"]]
    blocks.append({"kind": "table", "headers": ["Combinación", "Cargas"], "rows": combinations})
    return blocks

def _pair(point: list[float]) -> str:
    return f"({number(point[0], 'mm')}, {number(point[1], 'mm')})"

def _stm_figures(region: dict[str, Any], files: list[Path] | None) -> list[Block]:
    """Las figuras del modelo (D-195): la envolvente primero, si la hay, y una por combinación."""
    if not files:
        return []
    aspect = stm_aspect(region)
    names = [item["id"] for item in region["combinations"]]
    captions = (["Modelo de bielas y tirantes, envolvente"] if len(files) > len(names) else [])
    captions += [f"Modelo de bielas y tirantes, combinación {name}" for name in names]
    return [{"kind": "image", "path": str(path), "aspect": aspect, "caption": caption}
            for path, caption in zip(files, captions, strict=True)]

def _stm_model(region: dict[str, Any], files: list[Path] | None = None) -> list[Block]:
    flow = region["flow"]
    if not region["members"]:
        return [{"kind": "p", "text": "No se obtuvo el modelo de bielas y tirantes; ver las verificaciones."}]
    steps = "LP de volumen mínimo con member adding" + (", optimización geométrica y nudos en los cruces de bielas"
                                                       if flow["geometry_optimization"] else "")
    text = (f"Flujo: {steps}; longitud de nudo de {flow['joint_fraction']:g} de la mayor dimensión (D-188). Tensiones del LP "
            f"(perfil normativo, F5a): σt = φ·fy = {number(flow['sigma_t [MPa]'], 'MPa')} MPa y σc = φ·fce = "
            f"{number(flow['sigma_c [MPa]'], 'MPa')} MPa, con φ = {flow['phi']:g}, βs = {flow['beta_s']:g} (biela "
            f"{flow['strut_category']}) y fy = {number(flow['fy [MPa]'], 'MPa')} MPa. Volumen del modelo "
            f"{number(flow['volume [mm3]'] / 1e9, 'm3')} m³, de acero {number(flow['steel_volume [mm3]'] / 1e9, 'm3')} m³; "
            f"{flow['nodes']} nudos, {flow['members']} barras y {flow['ties']} tirantes.")
    blocks: list[Block] = [{"kind": "p", "text": text}, *_stm_figures(region, files)]
    nodes = [[str(node["node"]), number(node["x [mm]"], "mm"), number(node["y [mm]"], "mm")] for node in region["nodes"]]
    blocks.append({"kind": "table", "headers": ["Nudo", "x (mm)", "y (mm)"], "rows": nodes})
    names = [item["id"] for item in region["combinations"]]
    kinds = {"strut": "biela", "tie": "tirante", "mixed": "mixta"}
    members = [[str(member["bar"]), f"{member['nodes'][0]}–{member['nodes'][1]}", kinds.get(member["kind"], member["kind"]),
                *(number(force, "kN") for force in member["forces [kN]"])] for member in region["members"]]
    blocks.append({"kind": "table", "headers": ["Barra", "Nudos", "Tipo", *(f"{name} (kN)" for name in names)], "rows": members})
    plates = [[plate["label"], ", ".join(str(n) for n in plate["nodes"]), number(plate["length [mm]"], "mm")]
              for plate in region["plates"]]
    if plates:
        blocks.append({"kind": "table", "headers": ["Placa", "Nudos", "Largo (mm)"], "rows": plates})
    reactions = [[item["support"], item["combination"], number(item["R [kN]"][0], "kN"), number(item["R [kN]"][1], "kN")]
                 for item in region["reactions"]]
    if reactions:
        blocks.append({"kind": "table", "headers": ["Apoyo", "Combinación", "Rx (kN)", "Ry (kN)"], "rows": reactions})
    return blocks

def _stm_ties(region: dict[str, Any]) -> list[Block]:
    if not region["ties"]:
        return [{"kind": "p", "text": "El modelo no tiene tirantes."}]
    common = region["common_designation"]
    text = ("Selección automática (D-194, D-197): la menor área ≥ Ats,req con las barras permitidas, en una capa a lo ancho "
            "del espesor; si no cabe, en capas iguales y alineadas con el centroide a `cover` de la cara. El extremo, por "
            "cadena (D-203): el declarado o, sin declarar, recto, gancho de 90° o de 180° y luego un diámetro menor, el "
            "primero que ancla con el largo disponible. "
            + (f"Designación común a los tirantes: {common}." if common
               else "Sin designación común a todos los tirantes: cada uno toma su menor área."))
    rows = [[str(tie["bar"]), f"{tie['nodes'][0]}–{tie['nodes'][1]}", f"C{tie['chain']}", number(tie["Ats,req [mm2]"], "mm2"),
             f"{tie['count']} {tie['designation']}", str(tie.get("layers", 1)), _END_NAMES.get(tie.get("end", ""), "–"),
             number(tie["As [mm2]"], "mm2"), number(tie["length [mm]"], "mm"), "sí" if tie["fits"] else "no",
             "sí" if tie["override"] else "no"]
            for tie in region["ties"]]
    chains = [[f"C{chain['chain']}", ", ".join(str(bar) for bar in chain["bars"]), "–".join(str(node) for node in chain["nodes"]),
               f"{chain['deviation [deg]']:.1f}"] for chain in region["chains"]]
    return [{"kind": "p", "text": text},
            {"kind": "table", "headers": ["Barra", "Nudos", "Cadena", "Ats,req (mm²)", "Barras", "Capas", "Extremo", "As (mm²)",
                                          "Largo (mm)", "Cabe", "Anulación"], "rows": rows},
            {"kind": "p", "text": "Cadenas de tirantes (D-196): cada una es una barra continua, elegida con el mayor Ats,req de sus "
                                  "tramos; desvío máximo entre tramos en grados."},
            {"kind": "table", "headers": ["Cadena", "Barras", "Nudos", "Desvío máx. (°)"], "rows": chains}]

def _stm_scenarios(region: dict[str, Any], figures: dict[str, list[Path]] | None) -> list[Block]:
    """El modelo de cada escenario (D-202), con sus figuras y las barras de sus tirantes."""
    blocks: list[Block] = []
    for scenario in region["scenarios"]:
        names = ", ".join(item["id"] for item in scenario["combinations"])
        blocks.append({"kind": "p", "text": f"Escenario {scenario['scenario']} (combinaciones {names}):"})
        blocks += _stm_model(scenario, (figures or {}).get(scenario["id"]))
        blocks += _stm_ties(scenario)
    return blocks

def _stm_envelope(region: dict[str, Any]) -> list[Block]:
    """Los tirantes envolventes (D-202): el refuerzo que se construye."""
    if not region["envelope"]:
        return [{"kind": "p", "text": "Ningún escenario tiene tirantes."}]
    text = ("Tirantes envolventes (D-202): los tirantes de los escenarios en la misma posición (paralelos dentro de "
            "chain_angle, ejes a no más de wt/2 y tramos que se solapan o se tocan) son una sola barra, de la unión de sus "
            "tramos, elegida con el mayor Ats,req (D-194, D-197).")
    rows = [[f"T{tie['tie']}", _pair(tie["start [mm]"]), _pair(tie["end [mm]"]), ", ".join(tie["scenarios"]), tie["governing"],
             number(tie["Ats,req [mm2]"], "mm2"), f"{tie['count']} {tie['designation']}", str(tie["layers"]),
             _END_NAMES.get(tie.get("end", ""), "–"), number(tie["As [mm2]"], "mm2"), number(tie["length [mm]"], "mm"),
             "sí" if tie["fits"] else "no", "sí" if tie["override"] else "no"] for tie in region["envelope"]]
    return [{"kind": "p", "text": text},
            {"kind": "table", "headers": ["Tirante", "Inicio (mm)", "Fin (mm)", "Escenarios", "Manda", "Ats,req (mm²)", "Barras",
                                          "Capas", "Extremo", "As (mm²)", "Largo (mm)", "Cabe", "Anulación"], "rows": rows}]


def _proposed_mesh(region: dict[str, Any]) -> list[Block]:
    """La malla distribuida que propone el programa (D-219); nada si la declaró el usuario."""
    mesh = region.get("proposed_mesh")
    if mesh is None:
        return []
    first = mesh["layers"][0]
    return [{"kind": "p", "text": f"Malla distribuida propuesta (D-219): {first['designation']} c/{number(first['spacing [mm]'], 'mm')} mm "
                                  f"horizontal y vertical, en {mesh['planes']} planos a {number(mesh['plane_spacing [mm]'], 'mm')} mm. Es "
                                  "la de menor acero que cumple el refuerzo distribuido del perfil para cualquier dirección de biela."}]


def stm_document(results: dict[str, Any], region: dict[str, Any], full: bool, figures: list[Path] | None = None,  # noqa: PLR0913
                 drawings: list[DrawingFigure] | None = None, *, scenario_figures: dict[str, list[Path]] | None = None) -> list[Block]:
    """Memoria de una región de bielas y tirantes (D-194): geometría y puntos proyectados, el modelo (nudos, barras con sus
    fuerzas, placas y reacciones; figuras, D-195), las barras de los tirantes con su selección y sus cadenas, las
    verificaciones de F5b y, si el proyecto pidió despiece, la cartilla y las vistas del refuerzo (D-196)."""
    items: list[Located] = [(_stm_where(check), check) for check in region["checks"]]
    flow = region["flow"]
    meta = [("Combinaciones mayoradas", str(len(region["combinations"]))),
            ("Modelo", f"{flow.get('nodes', '–')} nudos, {flow.get('members', '–')} barras y {flow.get('ties', '–')} tirantes")]
    head = [_title(f"Región de bielas y tirantes {region['id']}", results, meta, items, region["status"]), _summary(items)]
    chapters: list[tuple[str, Callable[[str], list[Block]]]] = [
        ("Propiedades mecánicas de los materiales", lambda _: _materials(results)),
        ("Geometría, apoyos y cargas", lambda _: _stm_geometry(region)),
        ("Modelo de bielas y tirantes", lambda _: [{"kind": "p", "text": _STM_SCENARIOS if region.get("scenarios") else _STM_JOINT},
                                                   *(_stm_scenarios(region, scenario_figures) if region.get("scenarios")
                                                     else _stm_model(region, figures))]),
        ("Barras de los tirantes", lambda _: [*(_stm_envelope(region) if region.get("scenarios") else _stm_ties(region)),
                                              *_proposed_mesh(region)]),
        (_CHAPTER_TITLES["strut_and_tie"], lambda n: _chapter("strut_and_tie", n, items, full)),
        (_CHAPTER_TITLES["requirements"], lambda n: _requirements(items, n)),
        (_CHAPTER_TITLES["development"], lambda n: _chapter("development", n, items, full)),
        ("Índices DCR", lambda _: _dcr(items)),
        *_detailing_chapter(region, drawings),
        ("Notas y limitaciones", lambda _: [*({"kind": "alert", "text": warning} for warning in region["warnings"]),
                                            *_notes(results, _STM_CONVENTIONS, _STM_LIMITATIONS)]),
    ]
    return _assemble(head, chapters)
