"""Memoria del muro de contención en voladizo (D-173, D-175, D-176, D-177)."""

from collections.abc import Callable
from pathlib import Path
from typing import Any

from structurelab_rc.reporting.document.common import (
    _CHAPTER_TITLES,
    Block,
    DrawingFigure,
    Located,
    _assemble,
    _bar_text,
    _chapter,
    _dcr,
    _detailing_chapter,
    _envelope_blocks,
    _materials,
    _notes,
    _requirements,
    _summary,
    _title,
)
from structurelab_rc.reporting.figures import (
    WALL_GEOMETRY_ASPECT,
    WALL_LOADS_ASPECT,
)
from structurelab_rc.reporting.glossary import classify, number

_WALL_PARTS = {"Pantalla (por metro)": "en la pantalla", "Puntera (por metro)": "en la puntera", "Talon (por metro)": "en el talón"}


def _wall_internal_forces(wall: dict[str, Any], files: list[Path] | None, number_text: str) -> list[Block]:
    """Solicitaciones internas del muro (D-175): los diagramas de la pantalla, la puntera y el talón con sus secciones
    críticas."""
    envelopes = wall.get("diagrams")
    if not envelopes:
        return [{"kind": "p", "text": "No aplica: el muro no tiene casos mayorados en equilibrio con el suelo."}]
    intro: Block = {"kind": "p", "text": "Envolvente de los casos mayorados por franja de 1 m: en cada posición, el mayor y el menor "
                                         "valor entre todos los casos. Pantalla: posición = altura sobre la cara superior de la "
                                         "base, M > 0 tracciona la cara del relleno y V es el empuje sobre la sección. Puntera y "
                                         "talón: posición desde el borde de la puntera; en la puntera M > 0 tracciona la cara "
                                         "inferior y V > 0 va hacia arriba; en el talón M > 0 tracciona la cara superior y V > 0 "
                                         "va hacia abajo. Las tablas dan, en cada sección crítica, el máximo y el mínimo y su caso."}
    return [intro, *_envelope_blocks([(envelope, _WALL_PARTS[envelope["title"]]) for envelope in envelopes], files, number_text)]

_WALL_CONVENTIONS = (
    "Muro de contención en voladizo de pantalla de espesor constante con relleno horizontal; cálculo por franja de 1 m de "
    "muro (D-173). Cada caso declara sus factores: el del concreto (D), el del suelo sobre el talón y el del empuje (H); "
    "la aplicación no genera combinaciones.",
    "Empuje (Das 2016, decisión 9 de D-173): el plano lo define el talón (largo, corto o sin talón). Rankine en AB (talón "
    "largo) o el de Chu en AC (talón corto); Coulomb (ec. 12.26) en la cara, en AC con δ = φ' o en AB; Ko y el coeficiente "
    "declarado sobre AB. Sobre la cara de la pantalla actúa la misma teoría.",
    "Estabilidad con los casos de servicio: volcamiento alrededor del borde de la puntera, Mr = ΣW·x + Pv·xP frente a "
    "Mo = Ph·yP, sin pasiva; deslizamiento, R = μ·N + Pp (la pasiva solo si se declara, sobre el espesor de la base). "
    "Presión lineal sin tracción de Bellos y Bakas (2017) con la resultante del caso. El suelo sobre la puntera no cuenta.",
    "Pantalla: losa en una dirección empotrada en la base, con Mu = Ph·H/3 y Vu = Ph en la unión, del empuje sobre su "
    "cara por el factor del empuje; la carga axial se desprecia. Vc, el mayor de los procedimientos permitidos del perfil.",
    "Base: zapata en una dirección con las cargas del caso mayorado y la presión de su resultante. Talón con la carga "
    "neta, momento y cortante en la cara de la pantalla; puntera con la presión menos su peso, momento en la cara y "
    "cortante a d. Vc de las zapatas.",
    "Agrietamiento: la mayor separación entre fs calculado con el mayor momento de servicio (sección fisurada elástica) y "
    "fs = 2/3·fy (D-174).",
    "Sismo pseudoestático, en los casos que lo declaran (D-177): el problema estático rotado θ' = atan[kh/(1 − kv)] (Das "
    "2016, §12.8), con kh > 0 hacia afuera y kv > 0 hacia arriba; el talón se clasifica con η_s = η(α + θ', φ') − θ'. Kae "
    "por Mononobe–Okabe con Coulomb y por Chu rotado con Rankine (factor de Seed y Whitman); Pae = ½·γ·H²·(1 − kv)·Kae. "
    "Pa con el factor de H a H/3 y ΔPae = Pae − Pa con el factor de E a 0.6 de la altura del plano. Inercias kh·W y −kv·W "
    "de lo que entra como peso, con el factor de E. Volcamiento alrededor del borde hacia el que van las inercias, con "
    "Pa + ΔPae (y Pq + ΔPq) como una sola fuerza: su momento neto va a Mo o a Mr según su signo (D-183); FS y qa "
    "sísmicos. En la pantalla, ΔPae lineal con la resultante a 0.6·H, la presión neta negativa en cero y la inercia de la "
    "pantalla; con el momento invertido, la cara exterior.",
)


_WALL_LIMITATIONS = (
    "Nivel freático, carga axial en la pantalla, relleno cohesivo, talud con quiebre, cargas en franja o en línea, sismo con "
    "Ko o K declarado y relleno parcial durante la construcción: falta implementación (D-173, D-176, D-177).",
)


_WALL_DIMENSIONS = (("stem_height", "Altura de la pantalla sobre la base"), ("stem_thickness", "Espesor de la pantalla"),
                    ("toe", "Puntera (desde la cara exterior de la pantalla)"),
                    ("heel", "Talón (desde la cara del relleno de la pantalla)"), ("base_thickness", "Espesor de la base"),
                    ("backfill_height", "Altura del relleno sobre la base"),
                    ("stem_cover", "Recubrimiento libre de la pantalla"), ("base_cover", "Recubrimiento libre de la base"))


_WALL_BARS = (("stem", "back", "Pantalla, verticales de la cara del relleno (flexión)"),
              ("stem", "front", "Pantalla, verticales de la cara exterior"),
              ("stem", "horizontal", "Pantalla, horizontales de cada cara"),
              ("base", "top", "Base, transversales superiores (talón)"),
              ("base", "bottom", "Base, transversales inferiores (puntera)"),
              ("base", "longitudinal", "Base, longitudinales de cada cara"))


_PRESSURE_STATES = {"active": "activo (Ka)", "at_rest": "en reposo (Ko)"}


_PRESSURE_METHODS = {"rankine": "Rankine", "coulomb": "Coulomb (Das 2016, ec. 12.26)", "jaky": "Jaky (Das 2014, ec. 13.5)",
                     "mayne_kulhawy": "Mayne y Kulhawy (Das 2014, ec. 13.7)", "declared": "declarado"}


def _wall_geometry(results: dict[str, Any], wall: dict[str, Any]) -> list[Block]:
    """Dimensiones declaradas, las calculadas, el suelo y el refuerzo del muro."""
    g = wall["geometry [mm]"]
    soil = results["retaining_soil"]
    dimensions = [[text, number(g[key], "mm"), "mm"] for key, text in _WALL_DIMENSIONS]
    # D-176: lo que se declara solo en algunos muros.
    dimensions += [[text, number(g[key], "mm"), "mm"] for key, text in (("stem_thickness_top", "Espesor de la pantalla en la corona"),
                                                                        ("stem_front_batter", "Retiro de la cara exterior en la corona"))
                   if g.get(key) is not None]
    backfill = wall.get("backfill") or {}
    if backfill.get("slope [deg]"):
        dimensions.append(["Talud del relleno (α)", number(backfill["slope [deg]"], "°"), "°"])
    if backfill.get("surcharge [kPa]") is not None:
        dimensions.append(["Sobrecarga uniforme sobre el relleno (q)", number(backfill["surcharge [kPa]"], "kPa"), "kPa"])
    key = wall["reinforcement"].get("shear_key")
    if key is not None:
        dimensions += [["Llave de cortante: distancia desde el borde de la puntera", number(key["position"], "mm"), "mm"],
                       ["Llave de cortante: ancho", number(key["width"], "mm"), "mm"],
                       ["Llave de cortante: profundidad bajo la base", number(key["depth"], "mm"), "mm"],
                       ["Llave de cortante: fricción suelo–suelo delante de ella (μ')", number(key["soil_friction_coefficient"], "–"), "–"]]
    derived = [["Ancho de la base (puntera + pantalla + talón)", number(g["base_width"], "mm"), "mm"],
               ["Altura del empuje para la estabilidad (base + relleno)", number(g["retained_height"], "mm"), "mm"]]
    optional = [("c [kPa]", "Cohesión del relleno (c')", "kPa"), ("Kp [-]", "Coeficiente de empuje pasivo frente a la puntera (Kp)", "–"),
                ("gamma frente [kN/m3]", "Peso unitario del suelo del frente", "kN/m³")]
    soil_rows = [["Peso unitario del relleno (γ)", number(soil["gamma relleno [kN/m3]"], "kN/m³"), "kN/m³"],
                 ["Ángulo de fricción interna del relleno (φ')", number(soil["phi [deg]"], "°"), "°"],
                 *([text, number(soil[key], unit), unit] for key, text, unit in optional if soil.get(key) is not None),
                 ["Peso unitario del concreto (γc)", number(soil["gamma concreto [kN/m3]"], "kN/m³"), "kN/m³"],
                 ["Presión admisible bruta (qa)", number(soil["qa [kPa]"], "kPa"), "kPa"],
                 ["Fracción mínima de contacto", number(soil["contacto minimo [-]"], "–"), "–"],
                 ["Coeficiente de fricción suelo–base (μ)", number(soil["mu [-]"], "–"), "–"],
                 ["FS mínimo al deslizamiento", number(soil["FS deslizamiento [-]"], "–"), "–"],
                 ["FS mínimo al volcamiento", number(soil["FS volcamiento [-]"], "–"), "–"],
                 *([text, number(soil[key], "–"), "–"] for key, text in  # D-177
                   (("FS deslizamiento sismo [-]", "FS mínimo al deslizamiento con sismo"),
                    ("FS volcamiento sismo [-]", "FS mínimo al volcamiento con sismo"),
                    ("contacto minimo sismo [-]", "Fracción mínima de contacto con sismo"),
                    ("factor qa sismo [-]", "Factor de qa con sismo"),
                    ("FS deslizamiento construccion [-]", "FS mínimo al deslizamiento en construcción (sin sismo)"),
                    ("FS volcamiento construccion [-]", "FS mínimo al volcamiento en construcción (sin sismo)"))
                   if soil.get(key) is not None)]
    reinforcement = [[text, _bar_text(wall["reinforcement"][group][key])] for group, key, text in _WALL_BARS]
    if key is not None:
        reinforcement.append(["Llave de cortante, verticales de la cara del lado de la puntera", _bar_text(key["bars"])])
    return [{"kind": "table", "headers": ["Dimensión (dato del usuario)", "Valor", "Unidad"], "rows": dimensions},
            {"kind": "p", "text": "Propiedades calculadas a partir de las dimensiones (nunca declaradas):"},
            {"kind": "table", "headers": ["Propiedad", "Valor", "Unidad"], "rows": derived},
            {"kind": "table", "headers": ["Suelo y pesos (dato del usuario)", "Valor", "Unidad"], "rows": soil_rows},
            {"kind": "table", "headers": ["Refuerzo", "Descripción"], "rows": reinforcement}]

def _wall_actions(wall: dict[str, Any]) -> list[Block]:
    """La teoría del empuje declarada, los empujes calculados (estabilidad y pantalla) y los casos de carga."""
    pressure = wall["earth_pressure"]
    theory = f"Empuje {_PRESSURE_STATES[pressure['state']]} por {_PRESSURE_METHODS[pressure['method']]}"
    if pressure.get("coefficient") is not None:
        theory += f", K = {number(pressure['coefficient'], '–')}"
    if pressure.get("ocr") is not None:
        theory += f", OCR = {number(pressure['ocr'], '–')}"
    if pressure.get("wall_friction_angle [deg]") is not None:
        theory += f", δ' suelo–concreto = {number(pressure['wall_friction_angle [deg]'], '°')}°"
    blocks: list[Block] = [{"kind": "p", "text": f"{theory} (dato del usuario)."}]
    thrust = wall.get("thrust")
    if thrust is not None:
        rows = []
        for label, key in (("Estabilidad", "estabilidad"), ("Cara de la pantalla", "pantalla")):
            own = thrust[key]
            plane = f"{own['plano']} (talón {own['talon']})" if key == "estabilidad" else own["plano"]
            rows.append([label, plane, number(own["K [-]"], "–"), number(own["Pa [kN]"], "kN"),
                         number(own["Ph [kN]"], "kN"), number(own["Pv [kN]"], "kN"), number(own["altura del plano [mm]"], "mm"),
                         number(own["delta [deg]"], "°")])
        blocks += [{"kind": "h2", "text": "Empuje del relleno sin factores, por franja de 1 m"},
                   {"kind": "table", "headers": ["Uso", "Plano", "K", "Pa (kN)", "Ph (kN)", "Pv (kN)", "Altura (mm)", "δ (°)"],
                    "rows": rows},
                   {"kind": "note", "text": f"Talón largo si θv ≥ η (Das 2016, ec. 13.1): θv = "
                                            f"{number(thrust['estabilidad']['theta_v [deg]'], '°')}°, η = "
                                            f"{number(thrust['estabilidad']['eta [deg]'], '°')}°. AB es el plano vertical por "
                                            "el extremo del talón y AC el que une ese extremo con la corona de la pantalla. "
                                            "δ es el ángulo de Pa con la normal al plano."}]
        invalid = [own["invalida"] for own in thrust.values() if own["invalida"]]
        blocks += [{"kind": "alert", "text": f"La fórmula del empuje no vale para este muro: {text}"} for text in invalid[:1]]
    blocks += _wall_seismic_thrust(wall)
    seismic = any(case.get("seismic") for case in wall["cases"])
    rows = []
    for case in wall["cases"]:
        row = [case["case"], "servicio" if case["kind"] == "service" else "mayorado", f"{case['dead_factor']:.2f}",
               f"{case['fill_factor']:.2f}", f"{case['earth_factor']:.2f}"]
        if seismic:  # D-177
            own = case.get("seismic")
            sense = "–" if own is None else f"{_INERTIA[own['horizontal']]}, {_INERTIA[own['vertical']]}"
            if case.get("backfill") is False:
                sense += ", sin relleno"
            row += [sense, "–" if case.get("seismic_factor") is None else f"{case['seismic_factor']:.2f}"]
        rows.append(row)
    headers = ["Caso", "Tipo", "Factor del concreto (D)", "Factor del suelo sobre el talón", "Factor del empuje (H)"]
    if seismic:
        headers += ["Sentido de las inercias", "Factor del sismo (E)"]
    return [*blocks, {"kind": "h2", "text": "Casos de carga"},
            {"kind": "table", "headers": headers, "rows": rows},
            {"kind": "note", "text": "Servicio: estabilidad, presiones y momento de servicio del agrietamiento. Mayorados: "
                                     "resistencia de la pantalla y de la base."}]

_INERTIA = {"out": "hacia afuera", "in": "hacia el relleno", "up": "kv hacia arriba", "down": "kv hacia abajo"}


def _wall_seismic_thrust(wall: dict[str, Any]) -> list[Block]:
    """El empuje sísmico de cada caso con sismo y relleno, sin factores (D-177)."""
    seismic, given = wall.get("seismic_thrust"), wall.get("seismic")
    if not seismic or given is None:
        return []
    coefficients = f"kh = {number(given['kh'], '–')}, kv = {number(given['kv'], '–')}"
    if given.get("kh_construction") is not None:
        coefficients += (f"; construcción: kh = {number(given['kh_construction'], '–')}, "
                         f"kv = {number(given['kv_construction'], '–')}")
    rows = [[own["case"], number(own["theta [deg]"], "°"), number(own["eta_s [deg]"], "°"),
             f"{own['plano']} (talón {own['talon']})", number(own["Kae [-]"], "–"), number(own["Pae [kN]"], "kN"),
             number(own["dPae H [kN]"], "kN"), number(own["dPae V [kN]"], "kN"), number(own["Kae pantalla [-]"], "–"),
             number(own["dPae H pantalla [kN]"], "kN")] for own in seismic]
    return [{"kind": "h2", "text": "Empuje sísmico sin factores, por franja de 1 m (D-177)"},
            {"kind": "p", "text": f"Coeficientes sísmicos (dato del usuario): {coefficients}."},
            {"kind": "table", "headers": ["Caso", "θ' (°)", "η_s (°)", "Plano", "Kae", "Pae (kN)", "ΔPae h (kN)",
                                          "ΔPae v (kN)", "Kae pantalla", "ΔPae h pantalla (kN)"], "rows": rows},
            {"kind": "note", "text": "θ' = atan[kh/(1 − kv)] con los signos del caso; el talón es largo si θv ≥ η_s. ΔPae = Pae "
                                     "− Pa sobre el mismo plano, a 0.6 de su altura; positivo hacia afuera y hacia abajo."}]

def _wall_geometry_figure(path: Path | None) -> list[Block]:
    """El corte del muro acotado (D-176), junto a sus dimensiones."""
    return [] if path is None else [{"kind": "image", "path": str(path), "aspect": WALL_GEOMETRY_ASPECT,
                                     "caption": "Geometría del muro: corte transversal acotado, en mm"}]

def _wall_case_loads(wall: dict[str, Any], files: list[Path] | None) -> list[Block]:
    """Las presiones sobre el muro en cada caso, de servicio y mayorado, una figura por caso (D-175)."""
    if not files:
        return []
    blocks: list[Block] = [{"kind": "h2", "text": "Presiones y resultantes sobre el muro por caso"},
                           {"kind": "p", "text": "Con los factores de cada caso y por metro de muro. A la izquierda, las presiones en "
                                                 "kPa: el empuje sobre el plano de la estabilidad (AB o AC según el talón, D-173), "
                                                 "con el suelo que cuenta como peso sombreado; el peso propio del concreto; la "
                                                 "sobrecarga; y la presión del suelo bajo la base de Bellos y Bakas (2017), lineal "
                                                 "en el largo en contacto. A la derecha, la resultante de cada presión en kN/m, "
                                                 "con su punto de aplicación acotado (x desde el borde de la puntera, z desde la "
                                                 "cara inferior de la base), su dirección y su sentido; las verticales suman N."}]
    for own, path in zip(wall.get("case_pressures", []), files, strict=False):
        kind = "servicio" if own["kind"] == "service" else "mayorado"
        blocks.append({"kind": "image", "path": str(path), "aspect": WALL_LOADS_ASPECT,
                       "caption": f"Presiones sobre el muro, caso {own['case']} ({kind})"})
    return blocks

def _wall_stability(wall: dict[str, Any]) -> list[Block]:
    """La resultante, las presiones y los factores de seguridad de cada caso de servicio."""
    by_case: dict[str, dict[str, dict[str, Any]]] = {}
    for check in wall["checks"]:
        if check.get("case") and classify(check["name"])[0] == "geotechnical":
            by_case.setdefault(check["case"], {})[check["name"]] = check
    rows = []
    for case, checks in by_case.items():
        values = next(iter(checks.values()))["values"]
        sliding, overturning = checks.get("Deslizamiento", {}).get("values", {}), checks.get("Volcamiento", {}).get("values", {})
        rows.append([case, number(values.get("N [kN]"), "kN"), number(values.get("H [kN]"), "kN"),
                     number(values.get("e [mm]"), "mm"), number(values.get("q puntera [kPa]"), "kPa"),
                     number(values.get("q talon [kPa]"), "kPa"), number(sliding.get("FS"), "–"), number(overturning.get("FS"), "–")])
    if not rows:
        return []
    return [{"kind": "h2", "text": "Resultante, presiones y factores de seguridad por caso de servicio"},
            {"kind": "table", "headers": ["Caso", "N (kN)", "Ph (kN)", "e (mm)", "q puntera (kPa)", "q talón (kPa)",
                                          "FS deslizamiento", "FS volcamiento"], "rows": rows},
            {"kind": "note", "text": "Por franja de 1 m. e es la excentricidad de la resultante respecto al centro de la base "
                                     "(positiva hacia el talón); q, la presión de Bellos y Bakas (2017) en los bordes."}]

def retaining_wall_document(results: dict[str, Any], wall: dict[str, Any], full: bool,
                            figures: tuple[list[Path] | None, list[Path] | None] = (None, None),
                            drawings: list[DrawingFigure] | None = None) -> list[Block]:
    """Memoria de un muro de contención en voladizo (D-173), con las presiones de cada caso, los diagramas de la
    pantalla, la puntera y el talón y el despiece y sus vistas si se pidieron (D-175)."""
    load_files, diagram_files = figures
    geometry_figure, case_files = (load_files[0], load_files[1:]) if load_files else (None, [])
    items: list[Located] = [(f"caso {check['case']}" if check.get("case") else "todo el muro", check) for check in wall["checks"]]
    counts = {kind: sum(1 for case in wall["cases"] if case["kind"] == kind) for kind in ("service", "factored")}
    meta = [("Casos de carga", f"{counts['service']} de servicio y {counts['factored']} mayorados"),
            ("Franja de cálculo", "1 m de muro")]
    head = [_title(f"Muro de contención {wall['id']}", results, meta, items, wall["status"]), _summary(items)]
    chapters: list[tuple[str, Callable[[str], list[Block]]]] = [
        ("Propiedades mecánicas de los materiales", lambda _: _materials(results)),
        ("Propiedades geométricas, suelo y armado", lambda _: [*_wall_geometry_figure(geometry_figure), *_wall_geometry(results, wall)]),
        ("Empuje del relleno y casos de carga", lambda _: [*_wall_actions(wall), *_wall_case_loads(wall, case_files)]),
        ("Solicitaciones internas", lambda n: _wall_internal_forces(wall, diagram_files, n)),
        (_CHAPTER_TITLES["geotechnical"], lambda n: [*_wall_stability(wall), *_chapter("geotechnical", n, items, full)]),
        (_CHAPTER_TITLES["requirements"], lambda n: _requirements(items, n)),
        (_CHAPTER_TITLES["flexure"], lambda n: _chapter("flexure", n, items, full)),
        (_CHAPTER_TITLES["one_way"], lambda n: _chapter("one_way", n, items, full)),
        (_CHAPTER_TITLES["development"], lambda n: _chapter("development", n, items, full)),
        ("Índices DCR", lambda _: _dcr(items)),
        *_detailing_chapter(wall, drawings),
        ("Notas y limitaciones", lambda _: _notes(results, _WALL_CONVENTIONS, _WALL_LIMITATIONS)),
    ]
    return _assemble(head, chapters)
