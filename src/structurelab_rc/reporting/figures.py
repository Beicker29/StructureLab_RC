"""Figuras de la memoria que no son resultados nuevos: aquí no se calcula nada, solo se dibuja lo que ya trae el
resultado (D-080). Presión del suelo en planta: la zapata (aislada o combinada), sus columnas, los ejes y la presión en
cada esquina del caso de servicio que gobierna la presión admisible. Diagramas de momento y cortante de las zapatas
combinadas (D-095): la envolvente de los casos mayorados, en la dirección larga y en la transversal. Del muro en
voladizo (D-175): el corte con las presiones de cada caso (empuje, relleno sobre el talón y suelo bajo la base) y los
diagramas de la pantalla, la puntera y el talón.
"""

import math
import re
from collections.abc import Callable
from pathlib import Path
from typing import Any

PRESSURE = "Presion admisible del suelo"
CORNERS = (("-x-y", -1, -1), ("+x-y", 1, -1), ("+x+y", 1, 1), ("-x+y", -1, 1))  # nombre y signos de la esquina
_WIDTH, _PLAN, _MARGIN = 640, 480, 90  # ancho de las figuras; alto máximo de la planta y margen lateral
_ABOVE, _BELOW, _LEGEND = 60, 70, 60  # sobre la zapata (título y rótulos), bajo ella (rótulos y ejes), leyenda y nota


def _plan_scale(lx: float, ly: float) -> float:
    """Escala de la planta: llena el ancho o el alto máximo, lo que limite primero."""
    return min((_WIDTH - 2 * _MARGIN) / lx, (_PLAN - _ABOVE - _BELOW) / ly)


def _plan_height(lx: float, ly: float) -> float:
    """Alto de la figura de presiones: sigue la proporción de la zapata, sin franjas en blanco (D-105)."""
    return _ABOVE + ly * _plan_scale(lx, ly) + _BELOW + _LEGEND


def pressure_aspect(lx: float, ly: float) -> float:
    """Alto / ancho de la figura de presiones de una zapata lx × ly (para la memoria)."""
    return _plan_height(lx, ly) / _WIDTH
_INK, _FILL, _COLUMN, _NONE = "#24292f", "#e8eef7", "#9aa4b2", "#c62828"
_ACCENT, _FONT = "#1f3864", "Segoe UI, Helvetica, Arial, sans-serif"  # azul de los títulos de la memoria (D-105)


def _legend(y: float, items: list[tuple[str, str]], figure_width: float = _WIDTH) -> list[str]:
    """Leyenda en una fila centrada a la altura y, fuera del área del dibujo, en un recuadro: cada elemento es (muestra
    SVG de 24 × 12 con origen en su esquina, texto); figure_width, el ancho de la figura en que se centra."""
    widths = [40 + 5.6 * len(text) for _, text in items]
    total = sum(widths) + 16
    x = (figure_width - total) / 2
    parts = [f'<rect x="{x:.1f}" y="{y:.1f}" width="{total:.1f}" height="24" fill="#ffffff" stroke="#c8ced8" stroke-width="1" '
             'rx="3"/>']
    left = x + 8
    for (sample, text), width in zip(items, widths, strict=True):
        parts.append(f'<g transform="translate({left:.1f},{y + 6:.1f})">{sample}</g>')
        parts.append(f'<text x="{left + 30:.1f}" y="{y + 16:.1f}" font-size="11" font-family="{_FONT}" fill="{_INK}">{text}</text>')
        left += width
    return parts


def corner_key(name: str) -> str:
    return f"p esquina {name} [kPa]"


def governing_pressure(checks: list[dict[str, Any]]) -> dict[str, Any] | None:
    """La verificación de presión admisible de mayor razón que tiene las presiones en las esquinas (o en los vértices de
    una planta trapezoidal o en T/L, D-164), o None."""
    candidates = [check for check in checks if check["name"] == PRESSURE and check.get("ratio") is not None
                  and (corner_key("-x-y") in check["values"] or "p vertice 1 [kPa]" in check["values"])]
    return max(candidates, key=lambda check: check["ratio"], default=None)


def pressure_figures(results: dict[str, Any], folder: Path) -> dict[str, Path]:
    """Escribe presion_<zapata>.svg por cada zapata con la presión en las esquinas y devuelve sus rutas (D-080)."""
    figures = {}
    footings = [(footing, [{"cx": footing["geometry [mm]"]["column"]["cx"], "cy": footing["geometry [mm]"]["column"]["cy"],
                            "x": footing["geometry [mm]"]["column"]["offset_x"], "y": footing["geometry [mm]"]["column"]["offset_y"]}])
                for footing in results.get("footings", [])]
    footings += [(footing, [{key: column[key] for key in ("cx", "cy", "x", "y")} for column in footing["columns"]])
                 for footing in results.get("combined_footings", [])]
    for footing, columns in footings:
        governing = governing_pressure(footing["checks"])
        if governing is None:
            continue
        geometry = footing["geometry [mm]"]
        path = folder / f"presion_{footing['id']}.svg"
        svg = (plan_pressure_svg(geometry["outline"], columns, governing) if geometry.get("outline")
               else pressure_svg(geometry["lx"], geometry["ly"], columns, governing))
        path.write_text(svg, encoding="utf-8", newline="\n")
        figures[footing["id"]] = path
    return figures


def _file_slug(text: str) -> str:
    return re.sub(r"[^0-9A-Za-z]+", "_", text).strip("_") or "caso"


def wall_load_figures(results: dict[str, Any], folder: Path) -> dict[str, list[Path]]:
    """Escribe geometria_<muro>.svg (el corte acotado, D-176) y cargas_<muro>_<n>_<caso>.svg por cada caso de cada muro,
    de servicio y mayorado, en su orden (D-175, D-176); la primera ruta de cada muro es la de su geometría."""
    figures: dict[str, list[Path]] = {}
    for wall in results.get("retaining_walls", []):
        geometry = wall["geometry [mm]"]
        path = folder / f"geometria_{wall['id']}.svg"
        path.write_text(wall_geometry_svg(geometry, wall.get("backfill")), encoding="utf-8", newline="\n")
        paths = [path]
        for index, own in enumerate(wall.get("case_pressures", []), start=1):
            path = folder / f"cargas_{wall['id']}_{index:02d}_{_file_slug(own['case'])}.svg"
            surcharge = (wall.get("backfill") or {}).get("surcharge [kPa]")
            path.write_text(wall_loads_svg(geometry, own, surcharge), encoding="utf-8", newline="\n")
            paths.append(path)
        figures[wall["id"]] = paths
    return figures


_LOADS_WIDTH, _LOADS_HEIGHT = 960, 900  # la figura de un caso: dos esquemas lado a lado
WALL_LOADS_ASPECT = _LOADS_HEIGHT / _LOADS_WIDTH
_GEOMETRY_WIDTH, _GEOMETRY_HEIGHT = 640, 620
WALL_GEOMETRY_ASPECT = _GEOMETRY_HEIGHT / _GEOMETRY_WIDTH
_PRESSURE_PX = 70.0  # px de la mayor presión del esquema
_ARROW_PX = 55.0  # px: largo de las flechas de las resultantes
_MIN_ARROW = 8.0  # px: flechas del empuje más cortas no se dibujan
_FORCE_LINES = 15  # px entre las líneas de la lista de resultantes
_DIMENSION_STEP = 16  # px entre cotas apiladas
Point2 = tuple[float, float]
Frame = Callable[[float, float], Point2]

# Rótulo corto y color de cada resultante (D-175, D-176), por su nombre en el resultado.
_FORCES = {"empuje del relleno": ("Pa", "#b5482a"), "empuje de la sobrecarga": ("Pq", "#d9822b"),
           "peso de la pantalla": ("Wp", "#4a5563"), "peso de la base": ("Wb", "#4a5563"), "peso del suelo": ("Ws", "#3d7a3a"),
           "peso de la sobrecarga": ("Wq", "#7a8f2a"), "reaccion del suelo": ("N", "#c62828"),
           "incremento sismico del empuje": ("dPae", "#8e2a8e"), "inercia sismica": ("E", "#5b3fa0")}  # D-177


def _polygon(points: list[Point2], color: str, stroke: str = _INK, extra: str = "") -> str:
    coords = " ".join(f"{px:.1f},{py:.1f}" for px, py in points)
    return f'<polygon points="{coords}" fill="{color}" stroke="{stroke}" stroke-width="1.2"{extra}/>'


def _label(x: float, y: float, text: str, anchor: str = "middle", color: str = _INK, *, size: float = 11) -> str:  # noqa: PLR0913
    return (f'<text x="{x:.1f}" y="{y:.1f}" font-size="{size}" font-family="Helvetica" text-anchor="{anchor}" '
            f'fill="{color}">{text}</text>')


def _line(a: Point2, b: Point2, color: str, extra: str = "", width: float = 1.0) -> str:
    return (f'<line x1="{a[0]:.1f}" y1="{a[1]:.1f}" x2="{b[0]:.1f}" y2="{b[1]:.1f}" stroke="{color}" '
            f'stroke-width="{width}"{extra}/>')


def _arrow(tail: Point2, head: Point2, color: str, width: float = 2.0) -> list[str]:
    """Una flecha de tail a head con la punta en head."""
    (x0, y0), (x1, y1) = tail, head
    length = math.hypot(x1 - x0, y1 - y0) or 1.0
    ux, uy = (x1 - x0) / length, (y1 - y0) / length
    base = (x1 - 9 * ux, y1 - 9 * uy)
    wing = (-uy * 4.0, ux * 4.0)
    return [_line(tail, base, color, width=width),
            _polygon([(x1, y1), (base[0] + wing[0], base[1] + wing[1]), (base[0] - wing[0], base[1] - wing[1])], color, color)]


def _dimension(a: Point2, b: Point2, offset: Point2, text: str, color: str = _INK) -> list[str]:
    """Una cota de a a b, desplazada offset (px), con sus líneas de referencia y el texto en el medio."""
    (ax, ay), (bx, by), (ox, oy) = a, b, offset
    p, q = (ax + ox, ay + oy), (bx + ox, by + oy)
    parts = [_line(a, p, "#9aa4b2", width=0.6), _line(b, q, "#9aa4b2", width=0.6), _line(p, q, color, width=0.8)]
    for end in (p, q):  # trazos de cota a 45°
        parts.append(_line((end[0] - 3, end[1] + 3), (end[0] + 3, end[1] - 3), color, width=0.8))
    middle = ((p[0] + q[0]) / 2, (p[1] + q[1]) / 2)
    if abs(ax - bx) >= abs(ay - by):  # horizontal: el texto encima
        parts.append(_label(middle[0], middle[1] - 3, text, "middle", color, size=10))
    else:  # vertical: el texto girado
        parts.append(f'<text x="{middle[0] - 3:.1f}" y="{middle[1]:.1f}" font-size="10" font-family="Helvetica" '
                     f'text-anchor="middle" fill="{color}" transform="rotate(-90 {middle[0] - 3:.1f} {middle[1]:.1f})">{text}</text>')
    return parts


def _frame(geometry: dict[str, Any], box: tuple[float, float, float, float]) -> tuple[Frame, float]:
    """El marco que lleva el corte del muro (mm, x desde la puntera, z desde la cara inferior de la base) al rectángulo
    box = (izquierda, arriba, ancho, alto) en px, a una escala igual en x y en z; (marco, px por mm)."""
    points = [*(tuple(p) for p in geometry["outline"]), tuple(geometry["above_heel_end"])]
    xs, zs = [p[0] for p in points], [p[1] for p in points]
    left, top, width, height = box
    scale = min(width / (max(xs) - min(xs)), height / (max(zs) - min(zs)))
    x0 = left + (width - (max(xs) - min(xs)) * scale) / 2 - min(xs) * scale
    z0 = top + max(zs) * scale

    def point(x: float, z: float) -> Point2:
        return x0 + x * scale, z0 - z * scale

    return point, scale


def _outline_parts(point: Frame, geometry: dict[str, Any], soil: list[list[float]] | None) -> list[str]:
    """El concreto y, si se da, el suelo que cuenta como peso; la superficie del relleno de C a B, punteada."""
    parts: list[str] = []
    if soil:
        parts.append(_polygon([point(*vertex) for vertex in soil], _SOIL, "#b9a77f"))
    parts.append(_polygon([point(*vertex) for vertex in geometry["outline"]], _FILL))
    parts.append(_line(point(*geometry["contact"]), point(*geometry["above_heel_end"]), "#8a7a52", ' stroke-dasharray="5 3"', 1.2))
    return parts


def _plane_parts(point: Frame, own: dict[str, Any], geometry: dict[str, Any], per_kpa: float) -> list[str]:
    """El plano de empuje (AB o AC, D-173) con sus puntos y la presión sobre él: el triángulo del relleno más el rectángulo
    de la sobrecarga, del lado del relleno y en la dirección de P_a (flechas hacia el muro)."""
    plane = own["plane"]
    foot, top = point(*plane["foot [mm]"]), point(*plane["top [mm]"])
    a, b, c = point(geometry["base_width"], 0.0), point(*geometry["above_heel_end"]), point(*geometry["contact"])
    parts = [_line(foot, top, _LATERAL_INK, width=1.6)]
    other = (a, c) if plane["name"] == "AB" else (a, b)  # el otro plano de referencia, punteado
    if plane["name"] in ("AB", "AC"):
        parts.append(_line(*other, "#9aa4b2", ' stroke-dasharray="3 3"'))
        for name, at in (("A", a), ("B", b), ("C", c)):
            parts.append(_label(at[0] + 7, at[1] - 4, name, "start", _LATERAL_INK, size=11))
    angle = math.radians(plane["angle [deg]"])
    away = (math.cos(angle), -math.sin(angle))  # del muro hacia afuera en el papel (contra la flecha de P_a)
    top_p, foot_p = plane["p surcharge [kPa]"], plane["p soil [kPa]"] + plane["p surcharge [kPa]"]
    ends = [(top, top_p), (foot, foot_p)]
    shape = [top, foot, *((at[0] + away[0] * p * per_kpa, at[1] + away[1] * p * per_kpa) for at, p in reversed(ends))]
    parts.append(_polygon(shape, _LATERAL_FILL, _LATERAL_INK, ' fill-opacity="0.8"'))
    for fraction in (0.3, 0.6, 0.9):
        at = (top[0] + (foot[0] - top[0]) * fraction, top[1] + (foot[1] - top[1]) * fraction)
        p = top_p + (foot_p - top_p) * fraction
        if p * per_kpa > _MIN_ARROW:
            parts += _arrow((at[0] + away[0] * p * per_kpa, at[1] + away[1] * p * per_kpa), at, _LATERAL_INK, 1.0)
    tip = (foot[0] + away[0] * foot_p * per_kpa, foot[1] + away[1] * foot_p * per_kpa)
    parts.append(_label(tip[0] + 4, tip[1] + 4, f"{foot_p:.1f}", "start", _LATERAL_INK))
    if top_p:
        parts.append(_label(top[0] + away[0] * top_p * per_kpa + 4, top[1], f"{top_p:.1f}", "start", _LATERAL_INK))
    parts.append(_label((foot[0] + top[0]) / 2 - 6, (foot[1] + top[1]) / 2, plane["name"], "end", _LATERAL_INK, size=12))
    return parts


def _concrete_parts(point: Frame, per_kpa: float, geometry: dict[str, Any], own: dict[str, Any]) -> list[str]:
    """El peso propio como presión: el de la pantalla sobre su corona y el de la base sobre su cara superior, fuera de la
    pantalla."""
    stem, base = own["concrete"]["stem [kPa]"], own["concrete"]["base [kPa]"]
    hb, top = geometry["base_thickness"], geometry["base_thickness"] + geometry["stem_height"]
    (front0, back0), (front1, back1) = _faces(geometry)
    width = geometry["base_width"]
    parts: list[str] = []
    (fx, fy), (bx, _) = point(front1, top), point(back1, top)
    parts += [_polygon([(fx, fy), (bx, fy), (bx, fy - stem * per_kpa), (fx, fy - stem * per_kpa)], _WEIGHT_FILL, _WEIGHT_INK),
              _label(bx + 4, fy - stem * per_kpa / 2 + 4, f"{stem:.1f}", "start", _WEIGHT_INK)]
    for low, high in ((0.0, front0), (back0, width)):
        if high > low:
            (ax, ay), (cx, _) = point(low, hb), point(high, hb)
            parts.append(_polygon([(ax, ay), (cx, ay), (cx, ay - base * per_kpa), (ax, ay - base * per_kpa)], _WEIGHT_FILL, _WEIGHT_INK))
    ax, ay = point(0.0, hb)
    parts.append(_label(ax - 4, ay - base * per_kpa / 2 + 4, f"{base:.1f}", "end", _WEIGHT_INK))
    return parts


def _faces(geometry: dict[str, Any]) -> tuple[tuple[float, float], tuple[float, float]]:
    """Las caras de la pantalla: ((x exterior, x del relleno) en la base, (las mismas) en la corona), D-176."""
    toe, base_thickness = geometry["toe"], geometry["stem_thickness"]
    crown = geometry.get("stem_thickness_top") or base_thickness
    batter = geometry.get("stem_front_batter") or 0.0
    return (toe, toe + base_thickness), (toe + batter, toe + batter + crown)


def _surcharge_parts(point: Frame, geometry: dict[str, Any], surcharge: float | None) -> list[str]:
    """La sobrecarga uniforme sobre la superficie del relleno, de C a B, con su valor."""
    if not surcharge:
        return []
    c, b = geometry["contact"], geometry["above_heel_end"]
    parts = []
    for fraction in (0.15, 0.4, 0.65, 0.9):
        x, z = c[0] + (b[0] - c[0]) * fraction, c[1] + (b[1] - c[1]) * fraction
        head = point(x, z)
        parts += _arrow((head[0], head[1] - 22), head, _SURCHARGE_INK, 1.2)
    middle = point((c[0] + b[0]) / 2, (c[1] + b[1]) / 2)
    parts.append(_label(middle[0], middle[1] - 26, f"q = {surcharge:.1f}", "middle", _SURCHARGE_INK))
    return parts


def _reaction_parts(point: Frame, per_kpa: float, width: float, own: dict[str, Any]) -> list[str]:
    """La presión del suelo bajo la base, lineal en el largo en contacto."""
    soil = own["soil"]
    if soil is None:
        return []
    low, high = soil["contact [mm]"]
    q_low = soil["q puntera [kPa]"] if low <= 0 else 0.0
    q_high = soil["q talon [kPa]"] if high >= width else 0.0
    (ax, ay), (cx, _) = point(low, 0.0), point(high, 0.0)
    return [_polygon([(ax, ay), (cx, ay), (cx, ay + q_high * per_kpa), (ax, ay + q_low * per_kpa)], _PRESSURE_FILL, _MAX_INK),
            _label(ax - 4, ay + q_low * per_kpa / 2 + 4, f"{q_low:.1f}", "end", _MAX_INK),
            _label(cx + 4, ay + q_high * per_kpa / 2 + 4, f"{q_high:.1f}", "start", _MAX_INK)]


def _force_parts(point: Frame, own: dict[str, Any], given: tuple[float, float, float]) -> list[str]:
    """Cada resultante como flecha con la punta en su punto de aplicación y su rótulo corto en la cola; cotas que la
    ubican (x desde el borde de la puntera, abajo; z desde la cara inferior de la base, a la derecha, para las que tienen
    componente horizontal); y la lista de valores. given = (y de la primera cota, x de las cotas verticales, y de la
    lista)."""
    first_y, right_x, list_y = given
    parts: list[str] = []
    right = 0
    for below, force in enumerate(own["forces"]):
        short, color = _FORCES.get(force["name"], (force["name"], _INK))
        fx, fz = force["Fx [kN]"], force["Fz [kN]"]
        size = math.hypot(fx, fz)  # no nula: wall_loads_svg deja fuera las nulas
        head = point(force["x [mm]"], force["z [mm]"])
        tail = (head[0] - fx / size * _ARROW_PX, head[1] + fz / size * _ARROW_PX)
        parts += [*_arrow(tail, head, color), f'<circle cx="{head[0]:.1f}" cy="{head[1]:.1f}" r="2.5" fill="{color}"/>',
                  _label(tail[0] + (4 if fx < 0 else 0), tail[1] + (-5 if fz <= 0 else 14), short, "end" if fx < 0 else "middle", color)]
        origin = point(0.0, 0.0)
        y = first_y + below * _DIMENSION_STEP
        parts += _dimension((origin[0], y), (head[0], y), (0.0, 0.0), f"{force['x [mm]']:.0f}", color)
        if fx:
            x = right_x + right * _DIMENSION_STEP
            parts += _dimension((x, origin[1]), (x, head[1]), (0.0, 0.0), f"{force['z [mm]']:.0f}", color)
            parts.append(_line((head[0], head[1]), (x, head[1]), "#c8ced8", ' stroke-dasharray="2 3"', 0.6))
            right += 1
        angle = math.degrees(math.atan2(abs(fz), abs(fx)))
        direction = "horizontal" if fz == 0 else ("vertical" if fx == 0 else f"{angle:.1f}° con la horizontal")
        sense = ("hacia abajo" if fz < 0 else "hacia arriba") if fx == 0 else ("hacia la puntera" if fx < 0 else "hacia el talón")
        text = (f"{short} = {size:.1f} kN/m, {force['name']}: {direction}, {sense}; en x = {force['x [mm]']:.0f} mm, "
                f"z = {force['z [mm]']:.0f} mm")
        parts.append(f'<text x="{40:.1f}" y="{list_y + below * _FORCE_LINES:.1f}" font-size="10" '
                     f'font-family="{_FONT}" fill="{color}">{text}</text>')
    return parts


def wall_loads_svg(geometry: dict[str, Any], own: dict[str, Any], surcharge: float | None = None) -> str:
    """Las presiones de un caso sobre el muro, con sus factores (D-175, D-176), en dos esquemas lado a lado: a la izquierda
    las presiones en kPa (el empuje sobre el plano de la estabilidad, AB o AC según el talón, con el suelo que cuenta como
    peso, el peso propio del concreto, la sobrecarga y la presión del suelo bajo la base); a la derecha la resultante de
    cada una como flecha en su punto de aplicación, con sus cotas y su valor en kN por metro. Una resultante nula (el
    empuje en un caso de construcción sin relleno, D-177) no se dibuja (decisión del usuario, 2026-12-19)."""
    own = {**own, "forces": [force for force in own["forces"] if force["Fx [kN]"] or force["Fz [kN]"]]}
    width = geometry["base_width"]
    soil, plane = own["soil"], own["plane"]
    peak = max([plane["p soil [kPa]"] + plane["p surcharge [kPa]"], own["concrete"]["stem [kPa]"], own["concrete"]["base [kPa]"],
                *((soil["q puntera [kPa]"], soil["q talon [kPa]"]) if soil else ())])
    per_kpa = _PRESSURE_PX / (peak or 1.0)
    panel = _LOADS_WIDTH / 2
    left_point, _ = _frame(geometry, (40.0, 70.0 + _PRESSURE_PX, panel - 80.0 - _PRESSURE_PX, 400.0))
    right_point, _ = _frame(geometry, (panel + 40.0, 70.0 + _PRESSURE_PX, panel - 140.0, 400.0))
    kind = "servicio" if own["kind"] == "service" else "mayorado"
    heel = f"talón {plane['heel']}, plano {plane['name']}"
    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{_LOADS_WIDTH}" height="{_LOADS_HEIGHT}" '
             f'viewBox="0 0 {_LOADS_WIDTH} {_LOADS_HEIGHT}">',
             f'<rect x="0" y="0" width="{_LOADS_WIDTH}" height="{_LOADS_HEIGHT}" fill="#ffffff"/>',
             f'<text x="{_LOADS_WIDTH / 2}" y="22" font-size="14" font-family="{_FONT}" text-anchor="middle" fill="{_ACCENT}" '
             f'font-weight="bold">Caso {own["case"]} ({kind}), por metro de muro; {heel}</text>',
             f'<text x="{panel / 2}" y="44" font-size="12" font-family="{_FONT}" text-anchor="middle" fill="{_INK}">Presiones (kPa)</text>',
             f'<text x="{panel * 1.5}" y="44" font-size="12" font-family="{_FONT}" text-anchor="middle" fill="{_INK}">'
             'Resultantes (kN/m) y su ubicación (mm)</text>',
             _line((panel, 34), (panel, _LOADS_HEIGHT - _LEGEND - 10), "#d0d5dd")]
    parts += _outline_parts(left_point, geometry, own["soil_polygon [mm]"])
    parts += _concrete_parts(left_point, per_kpa, geometry, own)
    parts += _surcharge_parts(left_point, geometry, surcharge)
    parts += _plane_parts(left_point, own, geometry, per_kpa)
    parts += _reaction_parts(left_point, per_kpa, width, own)
    parts += _outline_parts(right_point, geometry, own["soil_polygon [mm]"])
    lowest = min(z for _, z in geometry["outline"])
    base_y = right_point(0.0, lowest)[1] + 30
    list_y = base_y + len(own["forces"]) * _DIMENSION_STEP + 22  # la lista, debajo de las cotas apiladas
    parts += _force_parts(right_point, own, (base_y, right_point(width, 0.0)[0] + 24, list_y))
    parts += _loads_legend(_LOADS_HEIGHT - _LEGEND + 14)
    parts.append("</svg>")
    return "\n".join(parts) + "\n"


def _loads_legend(y: float) -> list[str]:
    """La leyenda de la figura de un caso, centrada en su ancho."""
    shift = (_LOADS_WIDTH - _WIDTH) / 2
    items = [(f'<rect x="0" y="0" width="22" height="12" fill="{_LATERAL_FILL}" stroke="{_LATERAL_INK}" stroke-width="1"/>',
              "Empuje en su plano"),
             (f'<rect x="0" y="0" width="22" height="12" fill="{_SOIL}" stroke="#b9a77f" stroke-width="1"/>', "Suelo que cuenta como peso"),
             (f'<rect x="0" y="0" width="22" height="12" fill="{_WEIGHT_FILL}" stroke="{_WEIGHT_INK}" stroke-width="1"/>',
              "Peso propio"),
             (f'<rect x="0" y="0" width="22" height="12" fill="{_PRESSURE_FILL}" stroke="{_MAX_INK}" stroke-width="1"/>',
              "Presión del suelo")]
    return [f'<g transform="translate({shift:.1f},0)">', *_legend(y, items), "</g>"]


def wall_geometry_svg(geometry: dict[str, Any], backfill: dict[str, Any] | None) -> str:
    """El corte del muro acotado para la memoria (D-176), en mm: la puntera, la pantalla en la base y en la corona y el
    talón; el ancho y el espesor de la base; la altura de la pantalla y la del relleno en su cara; el talud y la
    sobrecarga; y la llave de cortante."""
    point, _ = _frame(geometry, (110.0, 70.0, _GEOMETRY_WIDTH - 220.0, _GEOMETRY_HEIGHT - 200.0))
    outline = geometry["outline"]
    hb, top = geometry["base_thickness"], geometry["base_thickness"] + geometry["stem_height"]
    width = geometry["base_width"]
    (front0, back0), crown = _faces(geometry)
    contact = geometry["contact"]
    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{_GEOMETRY_WIDTH}" height="{_GEOMETRY_HEIGHT}" '
             f'viewBox="0 0 {_GEOMETRY_WIDTH} {_GEOMETRY_HEIGHT}">',
             f'<rect x="0" y="0" width="{_GEOMETRY_WIDTH}" height="{_GEOMETRY_HEIGHT}" fill="#ffffff"/>',
             f'<text x="{_GEOMETRY_WIDTH / 2}" y="24" font-size="14" font-family="{_FONT}" text-anchor="middle" fill="{_ACCENT}" '
             'font-weight="bold">Geometría del muro (mm)</text>']
    soil = [(back0, hb), (width, hb), tuple(geometry["above_heel_end"]), tuple(contact)]
    parts.append(_polygon([point(*vertex) for vertex in dict.fromkeys(soil)], _SOIL, "#b9a77f", ' stroke-dasharray="4 3"'))
    parts.append(_polygon([point(*vertex) for vertex in outline], _FILL))
    bottom = point(0.0, min(z for _, z in outline))[1]
    drop = bottom - point(0.0, 0.0)[1]  # las cotas de la base, debajo de la llave si la hay
    chain = sorted({0.0, front0, back0, width})
    for a, b in zip(chain, chain[1:], strict=False):  # puntera, pantalla y talón en la base
        parts += _dimension(point(a, 0.0), point(b, 0.0), (0.0, drop + 40.0), f"{b - a:.0f}")
    parts += _dimension(point(0.0, 0.0), point(width, 0.0), (0.0, drop + 62.0), f"{width:.0f}")
    parts += _dimension(point(crown[0], top), point(crown[-1], top), (0.0, -16.0), f"{crown[-1] - crown[0]:.0f}")
    parts += _dimension(point(0.0, 0.0), point(0.0, hb), (-30.0, 0.0), f"{hb:.0f}")
    parts += _dimension(point(0.0, hb), point(0.0, top), (-30.0, 0.0), f"{geometry['stem_height']:.0f}")
    parts += _dimension(point(width, hb), point(width, contact[1]), (30.0, 0.0), f"{geometry['backfill_height']:.0f}")
    key = geometry.get("shear_key")
    if key:
        parts += _dimension(point(0.0, -key["depth"]), point(key["position"], -key["depth"]), (0.0, 16.0), f"{key['position']:.0f}")
        parts += _dimension(point(key["position"] + key["width"], 0.0), point(key["position"] + key["width"], -key["depth"]),
                            (18.0, 0.0), f"{key['depth']:.0f}")
        parts.append(_label(*point(key["position"] + key["width"] / 2, -key["depth"] / 2), f"{key['width']:.0f}", "middle", _INK, size=10))
    notes = []
    if backfill:
        if backfill.get("slope [deg]"):
            notes.append(f"talud del relleno alfa = {backfill['slope [deg]']:.1f}°")
        if backfill.get("surcharge [kPa]"):
            notes.append(f"sobrecarga q = {backfill['surcharge [kPa]']:.1f} kPa")
    notes.append(f"H' = {geometry['retained_height']:.0f} mm en el extremo del talón")
    parts.append(f'<text x="{_GEOMETRY_WIDTH / 2}" y="{bottom + 100:.0f}" font-size="11" font-family="{_FONT}" text-anchor="middle" '
                 f'fill="{_INK}">{"; ".join(notes)}</text>')
    parts.append("</svg>")
    return "\n".join(parts) + "\n"


def plan_pressure_svg(outline: list[list[float]], columns: list[dict[str, float]], check: dict[str, Any]) -> str:
    """Planta trapezoidal o en T/L (D-164; vértices desde el centroide, mm) con sus columnas y la presión en cada vértice
    (kPa) del caso; los vértices sin contacto van en rojo."""
    xs, ys = [point[0] for point in outline], [point[1] for point in outline]
    lx, ly = max(xs) - min(xs), max(ys) - min(ys)
    middle = ((max(xs) + min(xs)) / 2, (max(ys) + min(ys)) / 2)
    scale = _plan_scale(lx, ly)
    height = _plan_height(lx, ly)
    cx0, cy0 = _WIDTH / 2, _ABOVE + ly * scale / 2

    def point(x: float, y: float) -> tuple[float, float]:
        return cx0 + (x - middle[0]) * scale, cy0 - (y - middle[1]) * scale  # Y hacia arriba en la planta

    shape = " ".join(f"{px:.1f},{py:.1f}" for px, py in (point(x, y) for x, y in outline))
    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{_WIDTH}" height="{height:.0f}" viewBox="0 0 {_WIDTH} {height:.0f}">',
             f'<rect x="0" y="0" width="{_WIDTH}" height="{height:.0f}" fill="#ffffff"/>',
             f'<text x="{_WIDTH / 2}" y="24" font-size="14" font-family="{_FONT}" text-anchor="middle" fill="{_ACCENT}" '
             f'font-weight="bold">Presión del suelo en planta, caso {check.get("case", "")} (kPa)</text>',
             f'<polygon points="{shape}" fill="{_FILL}" stroke="{_INK}" stroke-width="1.5"/>']
    for column in columns:
        x0, y0 = point(column["x"] - column["cx"] / 2, column["y"] + column["cy"] / 2)
        parts.append(f'<rect x="{x0:.1f}" y="{y0:.1f}" width="{column["cx"] * scale:.1f}" height="{column["cy"] * scale:.1f}" '
                     f'fill="{_COLUMN}" stroke="{_INK}" stroke-width="1"/>')
    count = len(outline)
    for index, (x, y) in enumerate(outline, start=1):
        value = check["values"][f"p vertice {index} [kPa]"]
        px, py = point(x, y)
        color = _NONE if value == 0 else _INK
        parts.append(f'<circle cx="{px:.1f}" cy="{py:.1f}" r="4" fill="{color}"/>')
        # El número del vértice hacia afuera, por la suma de las normales exteriores de sus dos lados (contorno
        # antihorario); la presión de cada vértice va en la tabla.
        (ax, ay), (bx, by) = outline[index - 2], outline[index % count]
        nx, ny = (y - ay) + (by - y), -(x - ax) - (bx - x)
        if (x - ax) * (by - y) - (y - ay) * (bx - x) < 0:  # esquina entrante: el número va hacia adentro
            nx, ny = -nx, -ny
        size = math.hypot(nx, ny) or 1.0
        lx_, ly_ = px + 14 * nx / size, py - 14 * ny / size + 4
        parts.append(f'<text x="{lx_:.1f}" y="{ly_:.1f}" font-size="12" font-family="Helvetica" text-anchor="middle" '
                     f'fill="{color}">{index}</text>')
    parts += [f'<text x="{_WIDTH / 2}" y="{height - 16:.0f}" font-size="12" font-family="{_FONT}" text-anchor="middle" '
              f'fill="{_INK}">Caja {lx:.0f} × {ly:.0f} mm; {check.get("note", "")}</text>']
    parts += _legend(height - _LEGEND + 2, [
        (f'<rect x="0" y="0" width="22" height="12" fill="{_FILL}" stroke="{_INK}" stroke-width="1"/>', "Zapata"),
        (f'<rect x="0" y="0" width="22" height="12" fill="{_COLUMN}" stroke="{_INK}" stroke-width="1"/>', "Columna"),
        (f'<circle cx="11" cy="6" r="4" fill="{_INK}"/>', "Vértice (su presión, en la tabla)"),
        (f'<circle cx="11" cy="6" r="4" fill="{_NONE}"/>', "Sin contacto")])
    parts.append("</svg>")
    return "\n".join(parts)


def pressure_svg(lx: float, ly: float, columns: list[dict[str, float]], check: dict[str, Any]) -> str:
    """Planta de la zapata (mm) con sus columnas ({cx, cy, x, y}: sección y posición del eje respecto al centroide) y la
    presión en cada esquina (kPa) del caso; las esquinas sin contacto (presión 0) van en rojo."""
    scale = _plan_scale(lx, ly)
    height = _plan_height(lx, ly)
    cx0, cy0 = _WIDTH / 2, _ABOVE + ly * scale / 2

    def point(x: float, y: float) -> tuple[float, float]:
        return cx0 + x * scale, cy0 - y * scale  # Y hacia arriba en la planta

    left, top = point(-lx / 2, ly / 2)
    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{_WIDTH}" height="{height:.0f}" viewBox="0 0 {_WIDTH} {height:.0f}">',
             f'<rect x="0" y="0" width="{_WIDTH}" height="{height:.0f}" fill="#ffffff"/>',
             f'<text x="{_WIDTH / 2}" y="24" font-size="14" font-family="{_FONT}" text-anchor="middle" fill="{_ACCENT}" '
             f'font-weight="bold">Presión del suelo en planta, caso {check.get("case", "")} (kPa)</text>',
             f'<rect x="{left:.1f}" y="{top:.1f}" width="{lx * scale:.1f}" height="{ly * scale:.1f}" fill="{_FILL}" '
             f'stroke="{_INK}" stroke-width="1.5"/>']
    for column in columns:
        x0, y0 = point(column["x"] - column["cx"] / 2, column["y"] + column["cy"] / 2)
        parts.append(f'<rect x="{x0:.1f}" y="{y0:.1f}" width="{column["cx"] * scale:.1f}" height="{column["cy"] * scale:.1f}" '
                     f'fill="{_COLUMN}" stroke="{_INK}" stroke-width="1"/>')
    for name, sx, sy in CORNERS:
        value = check["values"][corner_key(name)]
        x, y = point(sx * lx / 2, sy * ly / 2)
        color = _NONE if value == 0 else _INK
        parts.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="4" fill="{color}"/>')
        dx, anchor = (10, "start") if sx > 0 else (-10, "end")
        dy = -10 if sy > 0 else 20
        label = "0 (sin contacto)" if value == 0 else f"{value:.1f}"
        parts.append(f'<text x="{x + dx:.1f}" y="{y + dy:.1f}" font-size="13" font-family="Helvetica" text-anchor="{anchor}" '
                     f'fill="{color}">{label}</text>')
    ax, ay = point(-lx / 2, -ly / 2)
    parts += [f'<line x1="{ax:.1f}" y1="{ay + 40:.1f}" x2="{ax + 50:.1f}" y2="{ay + 40:.1f}" stroke="{_INK}" stroke-width="1"/>',
              f'<text x="{ax + 56:.1f}" y="{ay + 44:.1f}" font-size="12" font-family="Helvetica" fill="{_INK}">X</text>',
              f'<line x1="{ax - 40:.1f}" y1="{ay:.1f}" x2="{ax - 40:.1f}" y2="{ay - 50:.1f}" stroke="{_INK}" stroke-width="1"/>',
              f'<text x="{ax - 44:.1f}" y="{ay - 56:.1f}" font-size="12" font-family="Helvetica" fill="{_INK}">Y</text>',
              f'<text x="{_WIDTH / 2}" y="{height - 16:.0f}" font-size="12" font-family="{_FONT}" text-anchor="middle" '
              f'fill="{_INK}">lx = {lx:.0f} mm, ly = {ly:.0f} mm; {check.get("note", "")}</text>']
    parts += _legend(height - _LEGEND + 2, [
        (f'<rect x="0" y="0" width="22" height="12" fill="{_FILL}" stroke="{_INK}" stroke-width="1"/>', "Zapata"),
        (f'<rect x="0" y="0" width="22" height="12" fill="{_COLUMN}" stroke="{_INK}" stroke-width="1"/>', "Columna"),
        (f'<circle cx="11" cy="6" r="4" fill="{_INK}"/>', "Presión en la esquina (kPa)"),
        (f'<circle cx="11" cy="6" r="4" fill="{_NONE}"/>', "Esquina sin contacto")])
    parts.append("</svg>")
    return "\n".join(parts) + "\n"


_PANEL = 220  # alto de cada panel de un diagrama
_MAX_INK, _MIN_INK, _MARK = "#1f4e9c", "#c62828", "#8a94a3"
_SOIL, _PRESSURE_FILL = "#f3ecdc", "#cfdcf0"
_LATERAL_FILL, _LATERAL_INK, _HEEL_FILL, _HEEL_INK = "#f6d5c8", "#b5482a", "#d9ead3", "#3d7a3a"
_WEIGHT_FILL, _WEIGHT_INK = "#dfe3ea", "#4a5563"
_SURCHARGE_INK = "#7a8f2a"


_LEGEND_BAND = 80  # alto debajo del panel para la leyenda y la nota
DIAGRAM_ASPECT = (_PANEL + _LEGEND_BAND) / _WIDTH  # alto / ancho de una figura de diagrama (un panel)
QUANTITIES = (("V", "Fuerza cortante", "kN", "cortante"), ("M", "Momento flector", "kN·m", "momento"))


def _slug(envelope: dict[str, Any], index: int) -> str:
    """Nombre de archivo de un diagrama: principal, franja_<columna> o aletas."""
    title = envelope["title"]
    if index == 0:
        return "principal"
    if title.startswith("Franja transversal de la columna "):
        return f"franja_{title.removeprefix('Franja transversal de la columna ')}"
    return "aletas"


def diagram_figures(results: dict[str, Any], folder: Path) -> dict[str, list[Path]]:
    """Un SVG por magnitud y elemento de cada zapata combinada con diagramas (D-104): diagrama_<zapata>_<elemento>_cortante
    y _momento, con el elemento principal, franja_<columna> o aletas; en el orden de la memoria (dirección principal,
    luego cada franja o las aletas; en cada uno, cortante y momento)."""
    figures = {}
    for footing in results.get("combined_footings", []):
        diagrams = footing.get("diagrams")
        if not diagrams:
            continue
        paths = []
        for index, envelope in enumerate([diagrams["principal"], *diagrams["secondary"]]):
            for key, name, unit, word in QUANTITIES:
                path = folder / f"diagrama_{footing['id']}_{_slug(envelope, index)}_{word}.svg"
                path.write_text(diagram_svg(envelope, key, f"{name} ({unit}{' por metro' if envelope['per_metre'] else ''})"),
                                encoding="utf-8", newline="\n")
                paths.append(path)
        figures[footing["id"]] = paths
    for wall in results.get("retaining_walls", []):  # D-175: la pantalla, la puntera y el talón
        paths = []
        for envelope in wall.get("diagrams", []):
            slug, note = _WALL_DIAGRAMS[envelope["title"]]
            for key, name, unit, word in QUANTITIES:
                path = folder / f"diagrama_{wall['id']}_{slug}_{word}.svg"
                path.write_text(diagram_svg(envelope, key, f"{name} ({unit} por metro)", note), encoding="utf-8", newline="\n")
                paths.append(path)
        if paths:
            figures[wall["id"]] = paths
    return figures


# Nombre de archivo y convención de signos de cada diagrama del muro (D-175), por su título en el resultado.
_WALL_DIAGRAMS = {
    "Pantalla (por metro)": ("pantalla", "Posición: altura sobre la base. M &gt; 0 tracciona la cara del relleno; V, el empuje."),
    "Puntera (por metro)": ("puntera", "Posición: desde el borde de la puntera. M &gt; 0 tracciona la cara inferior; "
                                       "V &gt; 0 hacia arriba."),
    "Talon (por metro)": ("talon", "Posición: desde el borde de la puntera. M &gt; 0 tracciona la cara superior; "
                                   "V &gt; 0 hacia abajo."),
}


_COMBINED_NOTE = "M &gt; 0 tracciona la cara inferior; V del cuerpo libre a la izquierda."


def diagram_svg(envelope: dict[str, Any], key: str, title: str, note: str = _COMBINED_NOTE) -> str:
    """Un panel: la curva del máximo (azul) y la del mínimo (rojo) de los casos mayorados en cada posición, el eje cero y
    las marcas (columnas o caras)."""
    height = _PANEL + _LEGEND_BAND
    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{_WIDTH}" height="{height}" viewBox="0 0 {_WIDTH} {height}">',
             f'<rect x="0" y="0" width="{_WIDTH}" height="{height}" fill="#ffffff"/>']
    parts += _panel(envelope, key, 20, f"{title}, envolvente de los casos mayorados")
    parts += _legend(_PANEL + 20, [
        (f'<line x1="0" y1="6" x2="24" y2="6" stroke="{_MAX_INK}" stroke-width="2"/>', "Máximo de los casos mayorados"),
        (f'<line x1="0" y1="6" x2="24" y2="6" stroke="{_MIN_INK}" stroke-width="2"/>', "Mínimo de los casos mayorados")])
    parts.append(f'<text x="{_WIDTH / 2}" y="{height - 10}" font-size="11" font-family="{_FONT}" text-anchor="middle" '
                 f'fill="{_INK}">{note}</text>')
    parts.append("</svg>")
    return "\n".join(parts) + "\n"


def _panel(envelope: dict[str, Any], key: str, top: float, title: str) -> list[str]:
    positions = envelope["positions [mm]"]
    upper = envelope[f"{key} max [{'kN-m' if key == 'M' else 'kN'}]"]
    lower = envelope[f"{key} min [{'kN-m' if key == 'M' else 'kN'}]"]
    left, right = 70.0, _WIDTH - 30.0
    plot_top, plot_bottom = top + 34, top + _PANEL - 36
    start, end = min(positions), max(positions)
    low, high = min(0.0, *lower), max(0.0, *upper)
    span = (high - low) or 1.0

    def point(position: float, value: float) -> tuple[float, float]:
        x = left + (position - start) / ((end - start) or 1.0) * (right - left)
        return x, plot_bottom - (value - low) / span * (plot_bottom - plot_top)

    zero = point(start, 0.0)[1]
    parts = [f'<text x="{_WIDTH / 2}" y="{top + 16}" font-size="12" font-family="{_FONT}" text-anchor="middle" '
             f'fill="{_ACCENT}" font-weight="bold">{title}</text>',
             f'<line x1="{left:.1f}" y1="{zero:.1f}" x2="{right:.1f}" y2="{zero:.1f}" stroke="{_INK}" stroke-width="1"/>']
    for mark in envelope["marks"]:
        x = point(mark["position [mm]"], 0.0)[0]
        parts += [f'<line x1="{x:.1f}" y1="{plot_top:.1f}" x2="{x:.1f}" y2="{plot_bottom:.1f}" stroke="{_MARK}" '
                  f'stroke-dasharray="4 3" stroke-width="1"/>',
                  f'<text x="{x:.1f}" y="{plot_bottom + 14:.1f}" font-size="10" font-family="Helvetica" text-anchor="middle" '
                  f'fill="{_MARK}">{mark["label"]}</text>']
    for first, last in envelope["segments"]:
        for values, color in ((upper, _MAX_INK), (lower, _MIN_INK)):
            path = " ".join(f"{x:.1f},{y:.1f}" for x, y in (point(positions[i], values[i]) for i in range(first, last + 1)))
            parts.append(f'<polyline points="{path}" fill="none" stroke="{color}" stroke-width="1.6"/>')
    for label, value in ((f"{high:.1f}", high), (f"{low:.1f}", low)):
        parts.append(f'<text x="{left - 6:.1f}" y="{point(start, value)[1] + 4:.1f}" font-size="10" font-family="Helvetica" '
                     f'text-anchor="end" fill="{_INK}">{label}</text>')
    parts.append(f'<text x="{left:.1f}" y="{plot_bottom + 28:.1f}" font-size="10" font-family="Helvetica" fill="{_INK}">'
                 f'{start:.0f} mm</text>')
    parts.append(f'<text x="{right:.1f}" y="{plot_bottom + 28:.1f}" font-size="10" font-family="Helvetica" text-anchor="end" '
                 f'fill="{_INK}">{end:.0f} mm</text>')
    return parts


# --- Modelo de bielas y tirantes (F6b, D-195) ---

STRUT_COLOR, TIE_COLOR, MIXED_COLOR = "#1f5fbf", "#c62828", "#7b4fa8"  # biela, tirante y barra mixta
_IDLE_COLOR, _FAIL_COLOR, _PLATE_COLOR = "#9aa4b2", "#ef6c00", "#4a5563"
STM_MIN_WIDTH, STM_MAX_WIDTH = 1.0, 8.0  # px: grosor de una barra sin fuerza y de la de mayor |F| de la región
_STM_WIDTH, _STM_SIDE, _STM_TOP, _STM_BOTTOM, _STM_DRAW_HEIGHT = 760, 50, 46, 96, 620
_STM_IDLE = 1e-9  # fracción de la mayor |F| por debajo de la cual una barra no trabaja en la combinación
_SCALES = (100.0, 200.0, 250.0, 500.0, 1000.0, 2000.0, 2500.0, 5000.0, 10000.0)  # barras de escala posibles (mm)
_LABEL_POSITIONS = (0.5, 0.35, 0.65, 0.25, 0.75, 0.15, 0.85)  # lugares del rótulo a lo largo de la barra
_LABEL_OFFSETS = (20.0, -20.0, 38.0, -38.0, 56.0, -56.0)  # px: corrimientos perpendiculares a la barra si no hay lugar


def _stm_box(region: dict[str, Any]) -> tuple[float, float, float, float]:
    xs = [p[0] for p in region["geometry"]["outline [mm]"]]
    ys = [p[1] for p in region["geometry"]["outline [mm]"]]
    return min(xs), min(ys), max(xs), max(ys)


def _stm_scale(region: dict[str, Any]) -> float:
    """px por mm: el contorno llena el ancho o el alto máximo del dibujo, lo que limite primero."""
    x0, y0, x1, y1 = _stm_box(region)
    return min((_STM_WIDTH - 2 * _STM_SIDE) / (x1 - x0), _STM_DRAW_HEIGHT / (y1 - y0))


def _stm_height(region: dict[str, Any]) -> float:
    x0, y0, x1, y1 = _stm_box(region)
    return _STM_TOP + (y1 - y0) * _stm_scale(region) + _STM_BOTTOM


def stm_aspect(region: dict[str, Any]) -> float:
    """Alto / ancho de la figura del modelo de una región (para la memoria y el PDF; sin franjas en blanco, D-105)."""
    return _stm_height(region) / _STM_WIDTH


def stm_figures(results: dict[str, Any], folder: Path) -> dict[str, list[Path]]:
    """Escribe, por región de bielas y tirantes (D-195), stm_<región>_envolvente.svg (con más de una combinación) y
    stm_<región>_<nn>_<combinación>.svg por combinación, en ese orden, y devuelve sus rutas. Con escenarios (D-202), lo
    mismo por escenario (su id, «VGA1 E1»), cada uno con su modelo."""
    figures: dict[str, list[Path]] = {}
    models = [model for region in results.get("stm_regions", []) for model in (region.get("scenarios") or [region])]
    for region in models:
        if not region["members"]:
            continue
        folder.mkdir(parents=True, exist_ok=True)
        names = [item["id"] for item in region["combinations"]]
        planned: list[tuple[Path, str | None]] = []
        if len(names) > 1:
            planned.append((folder / f"stm_{_file_slug(region['id'])}_envolvente.svg", None))
        planned += [(folder / f"stm_{_file_slug(region['id'])}_{index:02d}_{_file_slug(name)}.svg", name)
                    for index, name in enumerate(names, start=1)]
        for path, name in planned:
            path.write_text(stm_svg(region, name), encoding="utf-8", newline="\n")
        figures[region["id"]] = [path for path, _ in planned]
    return figures


def _cap_projection(cap: dict[str, Any], view: str, model: dict[str, Any] | None = None) -> dict[str, Any]:
    """El modelo 3D del STM de un cabezal (D-200) proyectado como una región de F6b: en planta (x, y) o en alzado (x, z),
    sin placas, sin marcas de FAIL (las verificaciones del cabezal no se ubican por barra en el plano) y sin rótulos de las
    barras (en la proyección se tapan; las fuerzas van en la tabla de la memoria)."""
    stm = model or cap["stm"]
    geometry = cap["geometry [mm]"]
    suffix = f" {model['scenario']}" if model is not None else ""
    if view == "planta":
        outline = cap["stm"]["outline [mm]"]
        nodes = [{"node": n["node"], "x [mm]": n["xyz [mm]"][0], "y [mm]": n["xyz [mm]"][1]} for n in stm["nodes"]]
    else:
        hx, h = geometry["lx"] / 2, geometry["h"]
        outline = [[-hx, 0.0], [hx, 0.0], [hx, h], [-hx, h]]
        nodes = [{"node": n["node"], "x [mm]": n["xyz [mm]"][0], "y [mm]": n["xyz [mm]"][2]} for n in stm["nodes"]]
    return {"id": f"{cap['id']}{suffix} ({view})", "title": "Cabezal", "labels": False,
            "geometry": {"outline [mm]": outline, "openings [mm]": [], "cover [mm]": 0.0}, "nodes": nodes,
            "members": stm["members"], "plates": [], "checks": [],
            "combinations": [{"id": case} for case in stm["cases"]]}


def cap_stm_figures(results: dict[str, Any], folder: Path) -> dict[str, list[tuple[Path, float]]]:
    """Por cabezal con STM (D-200): stm_<cabezal>_planta.svg y stm_<cabezal>_alzado.svg, la envolvente del modelo 3D en
    planta (x, y) y en alzado (x, z), con su proporción alto/ancho."""
    figures: dict[str, list[tuple[Path, float]]] = {}
    for cap in results.get("pile_caps", []):
        stm = cap.get("stm", {})
        models: list[dict[str, Any] | None] = list(stm.get("scenarios", [])) or ([None] if stm.get("members") else [])
        if not models:
            continue
        folder.mkdir(parents=True, exist_ok=True)
        figures[cap["id"]] = []
        for model in models:  # D-202: con escenarios, planta y alzado de cada uno
            for view in ("planta", "alzado"):
                region = _cap_projection(cap, view, model)
                name = f"{_file_slug(cap['id'])}_{_file_slug(model['scenario'])}" if model is not None else _file_slug(cap["id"])
                path = folder / f"stm_{name}_{view}.svg"
                path.write_text(stm_svg(region, None), encoding="utf-8", newline="\n")
                figures[cap["id"]].append((path, stm_aspect(region)))
    return figures


def _force_text(force: float) -> str:
    return f"{force:.0f}" if force >= 10 else f"{force:.1f}"  # noqa: PLR2004 - kN: sin decimales desde 10 kN


def _failures(region: dict[str, Any], combination: str | None) -> tuple[dict[int, str], dict[int, str]]:
    """Las barras y los nudos con alguna verificación FAIL en la combinación (o en cualquiera, en la envolvente), más las
    que no dependen de la combinación: elemento → el miembro de la primera verificación que falla."""
    bars: dict[int, str] = {}
    nodes: dict[int, str] = {}
    for check in region["checks"]:
        if check["status"] != "FAIL" or (combination is not None and check.get("case") not in (None, combination)):
            continue
        member = check.get("member") or ""
        for found in re.findall(r"barra (\d+)", member):
            bars.setdefault(int(found), member)
        for group in re.findall(r"nudos? ([\d, ]+)", member):
            for found in re.findall(r"\d+", group):
                nodes.setdefault(int(found), member)
    return bars, nodes


def _inside(point: Point2, polygon: list[list[float]]) -> bool:
    """Si el punto está dentro del polígono (cruce de rayos)."""
    x, y = point
    inside = False
    for (x1, y1), (x2, y2) in zip(polygon, [*polygon[1:], polygon[0]], strict=True):
        if (y1 > y) != (y2 > y) and x < x1 + (y - y1) * (x2 - x1) / (y2 - y1):
            inside = not inside
    return inside


def _plate_parts(region: dict[str, Any], point: Callable[[float, float], Point2], scale: float) -> list[str]:
    """Cada placa sobre la cara del elemento: centrada en sus nudos y corrida el recubrimiento hacia la cara (la que
    queda fuera del concreto), con su largo real en su dirección."""
    nodes = {node["node"]: (node["x [mm]"], node["y [mm]"]) for node in region["nodes"]}
    outline, cover = region["geometry"]["outline [mm]"], region["geometry"]["cover [mm]"]
    parts = []
    for plate in region["plates"]:
        placed = [nodes[n] for n in plate["nodes"] if n in nodes]
        if not placed:
            continue
        cx, cy = sum(p[0] for p in placed) / len(placed), sum(p[1] for p in placed) / len(placed)
        dx, dy = plate.get("direction") or (1.0, 0.0)
        normal = (-dy, dx)
        if _inside((cx + normal[0] * cover * 1.5, cy + normal[1] * cover * 1.5), outline):
            normal = (dy, -dx)
        fx, fy = cx + normal[0] * cover, cy + normal[1] * cover
        half, thick = plate["length [mm]"] / 2, 3.0 / scale
        corners = [(fx - dx * half - normal[0] * thick, fy - dy * half - normal[1] * thick),
                   (fx + dx * half - normal[0] * thick, fy + dy * half - normal[1] * thick),
                   (fx + dx * half + normal[0] * thick, fy + dy * half + normal[1] * thick),
                   (fx - dx * half + normal[0] * thick, fy - dy * half + normal[1] * thick)]
        parts.append(_polygon([point(*corner) for corner in corners], _PLATE_COLOR, _PLATE_COLOR,
                              f' class="plate" data-ref="{plate["label"]}"'))
    return parts


def _member_force(member: dict[str, Any], names: list[str], combination: str | None) -> tuple[float, str]:
    """La fuerza de la barra en la combinación (kN, tracción positiva) o, en la envolvente, la de mayor |F|, y su
    combinación."""
    forces = member["forces [kN]"]
    if combination is not None:
        return forces[names.index(combination)], combination
    k = max(range(len(forces)), key=lambda index: (abs(forces[index]), -index))
    return forces[k], names[k]


def _overlaps(box: tuple[float, float, float, float], placed: list[tuple[float, float, float, float]]) -> bool:
    x0, y0, x1, y1 = box
    return any(x0 < b[2] and b[0] < x1 and y0 < b[3] and b[1] < y1 for b in placed)


def _stm_members(region: dict[str, Any], combination: str | None, nodes: dict[int, Point2],
                 largest: float) -> list[tuple[dict[str, Any], float, str, Point2, Point2, float, str]]:
    """Cada barra con su fuerza (kN), su combinación, sus extremos (px), su grosor (px) y su tipo en la figura: en una
    combinación, por el signo de su fuerza («idle» si no trabaja); en la envolvente, el del resultado."""
    names = [item["id"] for item in region["combinations"]]
    drawn = []
    for member in sorted(region["members"], key=lambda item: item["bar"]):
        force, where = _member_force(member, names, combination)
        width = STM_MIN_WIDTH + (STM_MAX_WIDTH - STM_MIN_WIDTH) * abs(force) / largest
        if combination is not None:
            kind = "idle" if abs(force) <= _STM_IDLE * largest else ("tie" if force > 0 else "strut")
        else:
            kind = member["kind"]
        drawn.append((member, force, where, nodes[member["nodes"][0]], nodes[member["nodes"][1]], width, kind))
    return drawn


def _stm_lines(drawn: list[tuple[dict[str, Any], float, str, Point2, Point2, float, str]], failing: dict[int, str]) -> list[str]:
    """Los halos de FAIL (debajo) y las barras."""
    colors = {"strut": STRUT_COLOR, "tie": TIE_COLOR, "mixed": MIXED_COLOR, "idle": _IDLE_COLOR}
    parts = [_line(a, b, _FAIL_COLOR, f' class="fail" data-ref="{failing[member["bar"]]}" stroke-dasharray="6 4" '
                                      'stroke-linecap="round" opacity="0.85"', width + 7)
             for member, _, _, a, b, width, _ in drawn if member["bar"] in failing]
    for member, _, _, a, b, width, kind in drawn:
        dash = ' stroke-dasharray="4 3"' if kind == "idle" else ""
        parts.append(_line(a, b, colors[kind], f' class="{kind}" data-bar="{member["bar"]}" stroke-linecap="round"{dash}',
                           round(width, 2)))
    return parts


def _stm_nodes(nodes: dict[int, Point2], failing: dict[int, str]) -> tuple[list[str], list[tuple[float, float, float, float]]]:
    """Los anillos de FAIL, los nudos y sus números (arriba a la derecha); y las cajas que ocupan, para los rótulos."""
    parts = []
    placed = []
    for node, (px, py) in nodes.items():
        if node in failing:
            parts.append(f'<circle class="fail" data-ref="{failing[node]}" cx="{px:.1f}" cy="{py:.1f}" r="10" fill="none" '
                         f'stroke="{_FAIL_COLOR}" stroke-width="2.5" stroke-dasharray="4 3"/>')
        parts.append(f'<circle class="node" cx="{px:.1f}" cy="{py:.1f}" r="4" fill="#ffffff" stroke="{_INK}" stroke-width="1.2"/>')
        parts.append(_label(px + 8, py - 7, str(node), "start", _INK, size=10))
        placed += [(px - 6, py - 6, px + 6, py + 6), (px + 6, py - 18, px + 8 + 7 * len(str(node)), py - 4)]
    return parts, placed


def _overlap_area(box: tuple[float, float, float, float], placed: list[tuple[float, float, float, float]]) -> float:
    x0, y0, x1, y1 = box
    return sum(max(0.0, min(x1, b[2]) - max(x0, b[0])) * max(0.0, min(y1, b[3]) - max(y0, b[1])) for b in placed)


def _label_spots(a: Point2, b: Point2) -> list[tuple[Point2, Point2]]:
    """Los lugares candidatos del rótulo de una barra, (centro, punto de la barra al que se refiere): primero a lo largo de
    la barra; si no hay lugar, corrido perpendicular a ella (con línea guía)."""
    length = math.hypot(b[0] - a[0], b[1] - a[1]) or 1.0
    normal = (-(b[1] - a[1]) / length, (b[0] - a[0]) / length)
    spots = []
    for t in _LABEL_POSITIONS:
        on = (a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1]))
        spots.append((on, on))
    for offset in _LABEL_OFFSETS:
        for t in (0.5, 0.35, 0.65):
            on = (a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1]))
            spots.append(((on[0] + normal[0] * offset, on[1] + normal[1] * offset), on))
    return spots


def _stm_labels(drawn: list[tuple[dict[str, Any], float, str, Point2, Point2, float, str]], envelope: bool,
                placed: list[tuple[float, float, float, float]]) -> list[str]:
    """El rótulo de cada barra, «B3 · 242» (en la envolvente con su combinación), sobre un recuadro blanco: en el primer
    lugar a lo largo de la barra que no tapa otro rótulo ni un nudo; si no lo hay, corrido perpendicular a la barra con una
    línea guía; si tampoco, en el lugar de menor superposición."""
    parts = []
    for member, force, where, a, b, _, _ in drawn:
        text = f"B{member['bar']} · {_force_text(abs(force))}" + (f" ({where})" if envelope else "")
        half_w, half_h = 3.3 * len(text) + 4, 8.0
        spots = [((cx - half_w, cy - half_h, cx + half_w, cy + half_h), anchor) for (cx, cy), anchor in _label_spots(a, b)]
        box, anchor = next(((box, anchor) for box, anchor in spots if not _overlaps(box, placed)),
                           min(spots, key=lambda item: _overlap_area(item[0], placed)))
        placed.append(box)
        cx, cy = (box[0] + box[2]) / 2, (box[1] + box[3]) / 2
        if math.hypot(cx - anchor[0], cy - anchor[1]) > 1.0:  # rótulo corrido: línea guía a su barra
            parts.append(_line((cx, cy), anchor, "#8c959f", ' stroke-dasharray="2 2"', 0.8))
        parts.append(f'<rect x="{box[0]:.1f}" y="{box[1]:.1f}" width="{2 * half_w:.1f}" height="{2 * half_h:.1f}" fill="#ffffff" '
                     f'fill-opacity="0.9" stroke="#d0d7de" stroke-width="0.6" rx="2"/>')
        parts.append(_label(cx, cy + 3.5, text, "middle", _INK, size=10))
    return parts


def _stm_footer(base: float, left: float, given: tuple[float, float, float], mixed: bool) -> list[str]:
    """La barra de escala (un valor redondo en mm), la leyenda y la nota del grosor; given = (ancho del contorno en mm,
    px por mm, mayor |F| en kN)."""
    span, scale, largest = given
    length = max((value for value in _SCALES if value <= 0.3 * span), default=_SCALES[0])
    sx, sy, ex = left, base + 24, left + length * scale
    parts = [_line((sx, sy), (ex, sy), _INK, width=2.0), _line((sx, sy - 4), (sx, sy + 4), _INK, width=1.2),
             _line((ex, sy - 4), (ex, sy + 4), _INK, width=1.2), _label((sx + ex) / 2, sy - 6, f"{length:.0f} mm", "middle", _INK, size=10)]
    sample = '<line x1="0" y1="6" x2="24" y2="6" stroke="{}" stroke-width="4"/>'
    items = [(sample.format(STRUT_COLOR), "Biela"), (sample.format(TIE_COLOR), "Tirante")]
    if mixed:
        items.append((sample.format(MIXED_COLOR), "Mixta"))
    items += [(f'<rect x="0" y="3" width="24" height="6" fill="{_PLATE_COLOR}"/>', "Placa"),
              (f'<line x1="0" y1="6" x2="24" y2="6" stroke="{_FAIL_COLOR}" stroke-width="5" stroke-dasharray="6 4"/>', "FAIL")]
    parts += _legend(base + 40, items, _STM_WIDTH)
    parts.append(f'<text x="{_STM_WIDTH / 2}" y="{base + 84:.1f}" font-size="11" font-family="{_FONT}" text-anchor="middle" '
                 f'fill="{_INK}">Grosor proporcional a |F|; mayor |F| de la región = {_force_text(largest)} kN; fuerzas en kN</text>')
    return parts


def stm_svg(region: dict[str, Any], combination: str | None) -> str:
    """El modelo de bielas y tirantes de una región (D-195) en una combinación (None: la envolvente): contorno real y
    aberturas, placas, bielas en azul y tirantes en rojo (mixtas en violeta en la envolvente) con grosor proporcional a
    |F| en la escala de toda la región, nudos y barras numerados con su fuerza («B3 · 242»), marcas de FAIL, escala y
    leyenda. Solo dibuja lo que trae el resultado."""
    x0, y0, x1, y1 = _stm_box(region)
    scale, height = _stm_scale(region), _stm_height(region)
    left = (_STM_WIDTH - (x1 - x0) * scale) / 2

    def point(x: float, y: float) -> Point2:
        return left + (x - x0) * scale, _STM_TOP + (y1 - y) * scale

    largest = max((abs(f) for member in region["members"] for f in member["forces [kN]"]), default=0.0) or 1.0
    title = f"{region.get('title', 'Región')} {region['id']} · " + ("envolvente" if combination is None else combination)
    geometry = region["geometry"]
    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{_STM_WIDTH}" height="{height:.0f}" '
             f'viewBox="0 0 {_STM_WIDTH} {height:.0f}">',
             f'<rect x="0" y="0" width="{_STM_WIDTH}" height="{height:.0f}" fill="#ffffff"/>',
             f'<text x="{_STM_WIDTH / 2}" y="26" font-size="14" font-family="{_FONT}" text-anchor="middle" fill="{_ACCENT}" '
             f'font-weight="bold">{title}</text>',
             _polygon([point(*p) for p in geometry["outline [mm]"]], _FILL, _INK, ' class="outline"')]
    parts += [_polygon([point(*p) for p in opening], "#ffffff", _INK, ' class="opening"') for opening in geometry["openings [mm]"]]
    parts += _plate_parts(region, point, scale)
    nodes = {node["node"]: point(node["x [mm]"], node["y [mm]"]) for node in region["nodes"]}
    failing_bars, failing_nodes = _failures(region, combination)
    drawn = _stm_members(region, combination, nodes, largest)
    parts += _stm_lines(drawn, failing_bars)
    node_parts, placed = _stm_nodes(nodes, failing_nodes)
    parts += node_parts
    if region.get("labels", True):  # las proyecciones del cabezal (D-200) van sin rótulos: las fuerzas, en la tabla
        parts += _stm_labels(drawn, combination is None and len(region["combinations"]) > 1, placed)
    parts += _stm_footer(_STM_TOP + (y1 - y0) * scale, left, (x1 - x0, scale, largest), any(item[6] == "mixed" for item in drawn))
    parts.append("</svg>")
    return "\n".join(parts) + "\n"
