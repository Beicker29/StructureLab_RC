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


def _legend(y: float, items: list[tuple[str, str]]) -> list[str]:
    """Leyenda en una fila centrada a la altura y, fuera del área del dibujo, en un recuadro: cada elemento es (muestra
    SVG de 24 × 12 con origen en su esquina, texto)."""
    widths = [40 + 5.6 * len(text) for _, text in items]
    total = sum(widths) + 16
    x = (_WIDTH - total) / 2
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
    """Escribe cargas_<muro>_<n>_<caso>.svg por cada caso de cada muro, de servicio y mayorado, en su orden (D-175)."""
    figures: dict[str, list[Path]] = {}
    for wall in results.get("retaining_walls", []):
        paths = []
        for index, own in enumerate(wall.get("case_pressures", []), start=1):
            path = folder / f"cargas_{wall['id']}_{index:02d}_{_file_slug(own['case'])}.svg"
            path.write_text(wall_loads_svg(wall["geometry [mm]"], own), encoding="utf-8", newline="\n")
            paths.append(path)
        if paths:
            figures[wall["id"]] = paths
    return figures


_LOADS_WIDTH, _LOADS_HEIGHT = 960, 860  # la figura de un caso: dos esquemas lado a lado
WALL_LOADS_ASPECT = _LOADS_HEIGHT / _LOADS_WIDTH
_PRESSURE_PX = 70.0  # px de la mayor presión del esquema
_ARROW_PX = 55.0  # px: largo de las flechas de las resultantes
_MIN_ARROW = 8.0  # px: flechas del empuje más cortas no se dibujan
_SAME_KPA = 0.05  # kPa: la carga del talón es uniforme si sus dos extremos difieren menos
_FORCE_LINES = 16  # px entre las líneas de la lista de resultantes
Point2 = tuple[float, float]
Frame = Callable[[float, float], Point2]

# Rótulo corto y color de cada resultante (D-175), por su nombre en el resultado.
_FORCES = {"empuje en la pantalla": ("E", "#b5482a"), "peso de la pantalla": ("Wp", "#4a5563"),
           "peso de la base": ("Wb", "#4a5563"), "peso del suelo": ("Ws", "#3d7a3a"), "Pv del empuje": ("Pv", "#3d7a3a"),
           "reaccion del suelo": ("N", "#c62828")}


def _polygon(points: list[Point2], color: str, stroke: str = _INK, extra: str = "") -> str:
    coords = " ".join(f"{px:.1f},{py:.1f}" for px, py in points)
    return f'<polygon points="{coords}" fill="{color}" stroke="{stroke}" stroke-width="1.2"{extra}/>'


def _label(x: float, y: float, text: str, anchor: str = "middle", color: str = _INK) -> str:
    return f'<text x="{x:.1f}" y="{y:.1f}" font-size="11" font-family="Helvetica" text-anchor="{anchor}" fill="{color}">{text}</text>'


def _arrow(tail: Point2, head: Point2, color: str, width: float = 2.0) -> list[str]:
    """Una flecha de tail a head con la punta en head."""
    (x0, y0), (x1, y1) = tail, head
    length = math.hypot(x1 - x0, y1 - y0) or 1.0
    ux, uy = (x1 - x0) / length, (y1 - y0) / length
    base = (x1 - 10 * ux, y1 - 10 * uy)
    wing = (-uy * 4.5, ux * 4.5)
    return [f'<line x1="{x0:.1f}" y1="{y0:.1f}" x2="{base[0]:.1f}" y2="{base[1]:.1f}" stroke="{color}" stroke-width="{width}"/>',
            _polygon([(x1, y1), (base[0] + wing[0], base[1] + wing[1]), (base[0] - wing[0], base[1] - wing[1])], color, color)]


def _wall_outline(point: Frame, geometry: dict[str, float]) -> list[str]:
    """El corte del muro y el relleno (punteado), en el marco point."""
    width = geometry["base_width"]
    hb, top = geometry["base_thickness"], geometry["base_thickness"] + geometry["stem_height"]
    fill = hb + geometry["backfill_height"]
    front, back = geometry["toe"], geometry["toe"] + geometry["stem_thickness"]
    concrete = [point(x, z) for x, z in ((0.0, 0.0), (width, 0.0), (width, hb), (back, hb), (back, top), (front, top),
                                         (front, hb), (0.0, hb))]
    backfill = [point(x, z) for x, z in ((back, hb), (width, hb), (width, fill), (back, fill))]
    return [_polygon(backfill, _SOIL, "#b9a77f", ' stroke-dasharray="4 3"'), _polygon(concrete, _FILL)]


def _lateral_parts(top: Point2, bottom: Point2, reach: float, value: float) -> list[str]:
    """El empuje triangular sobre la cara del relleno de la pantalla, con flechas hacia el muro."""
    (bx, z_top), (_, z_bottom) = top, bottom
    parts = [_polygon([(bx, z_top), (bx, z_bottom), (bx + reach, z_bottom)], _LATERAL_FILL, _LATERAL_INK, ' fill-opacity="0.85"')]
    for fraction in (0.35, 0.65, 0.95):
        y, length = z_top + (z_bottom - z_top) * fraction, reach * fraction
        if length > _MIN_ARROW:
            parts += [f'<line x1="{bx + length:.1f}" y1="{y:.1f}" x2="{bx + 2:.1f}" y2="{y:.1f}" stroke="{_LATERAL_INK}" '
                      'stroke-width="1"/>', _polygon([(bx + 2, y), (bx + 8, y - 3), (bx + 8, y + 3)], _LATERAL_INK, _LATERAL_INK)]
    return [*parts, _label(bx + reach + 4, z_bottom - 4, f"{value:.1f}", "start", _LATERAL_INK)]


def _concrete_parts(point: Frame, per_kpa: float, geometry: dict[str, float], own: dict[str, Any]) -> list[str]:
    """El peso propio como presión: el de la pantalla sobre su corona y el de la base sobre la puntera y el talón."""
    stem, base = own["concrete"]["stem [kPa]"], own["concrete"]["base [kPa]"]
    hb, top = geometry["base_thickness"], geometry["base_thickness"] + geometry["stem_height"]
    front, back, width = geometry["toe"], geometry["toe"] + geometry["stem_thickness"], geometry["base_width"]
    parts: list[str] = []
    (fx, fy), (bx, _) = point(front, top), point(back, top)
    parts += [_polygon([(fx, fy), (bx, fy), (bx, fy - stem * per_kpa), (fx, fy - stem * per_kpa)], _WEIGHT_FILL, _WEIGHT_INK),
              _label(bx + 4, fy - stem * per_kpa / 2 + 4, f"{stem:.1f}", "start", _WEIGHT_INK)]
    for low, high in ((0.0, front), (back, width)):
        if high > low:
            (ax, ay), (cx, _) = point(low, hb), point(high, hb)
            parts.append(_polygon([(ax, ay), (cx, ay), (cx, ay - base * per_kpa), (ax, ay - base * per_kpa)], _WEIGHT_FILL, _WEIGHT_INK))
    if front > 0:
        ax, ay = point(front / 2, hb)
        parts.append(_label(ax, ay - base * per_kpa - 4, f"{base:.1f}", "middle", _WEIGHT_INK))
    return parts


def _heel_parts(point: Frame, per_kpa: float, given: tuple[float, float], own: dict[str, Any]) -> list[str]:
    """Las cargas del relleno (y Pv) sobre el talón, hacia abajo, apiladas sobre el peso de la base (given = cara
    superior de la base y presión del peso de la base)."""
    hb, below = given
    parts: list[str] = []
    lift = below * per_kpa
    if own["heel"]:
        line = [(x, y - lift) for x, y in (point(item["x [mm]"], hb) for item in own["heel"])]
        tops = [(x, y - item["w [kPa]"] * per_kpa) for (x, y), item in zip(line, own["heel"], strict=True)]
        parts.append(_polygon([line[0], *tops, line[-1]], _HEEL_FILL, _HEEL_INK, ' fill-opacity="0.85"'))
        # Los valores junto a la cara y junto al extremo (el perfil empieza y termina en cero en los bordes del talón).
        inner = tops[1:-1] or tops
        first, last = own["heel"][1]["w [kPa]"], own["heel"][-2]["w [kPa]"]
        if abs(first - last) < _SAME_KPA:  # uniforme: un rótulo en el centro
            parts.append(_label((inner[0][0] + inner[-1][0]) / 2, min(y for _, y in inner) - 4, f"{first:.1f}", "middle", _HEEL_INK))
        else:
            parts += [_label(inner[0][0] + 3, inner[0][1] - 4, f"{first:.1f}", "start", _HEEL_INK),
                      _label(inner[-1][0] - 3, inner[-1][1] - 4, f"{last:.1f}", "end", _HEEL_INK)]
    for item in own["heel_points"]:
        px, py = point(item["x [mm]"], hb)
        parts += [*_arrow((px, py - lift - 40), (px, py - lift), _HEEL_INK),
                  _label(px + 4, py - lift - 44, f"{item['P [kN]']:.1f} kN/m", "start", _HEEL_INK)]
    return parts


def _soil_parts(point: Frame, per_kpa: float, width: float, own: dict[str, Any]) -> list[str]:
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


def _force_parts(point: Frame, own: dict[str, Any], list_at: Point2) -> list[str]:
    """Cada resultante como flecha con la punta en su punto de aplicación, su rótulo corto en la cola, y la lista de
    valores y puntos debajo del esquema (list_at = esquina superior izquierda de la lista)."""
    parts: list[str] = []
    for index, force in enumerate(own["forces"]):
        short, color = _FORCES.get(force["name"], (force["name"], _INK))
        fx, fz = force["Fx [kN]"], force["Fz [kN]"]
        size = math.hypot(fx, fz) or 1.0
        head = point(force["x [mm]"], force["z [mm]"])
        tail = (head[0] - fx / size * _ARROW_PX, head[1] + fz / size * _ARROW_PX)  # z hacia arriba en el papel
        parts += [*_arrow(tail, head, color), f'<circle cx="{head[0]:.1f}" cy="{head[1]:.1f}" r="2.5" fill="{color}"/>']
        anchor = "end" if fx < 0 else "middle"
        parts.append(_label(tail[0] + (4 if fx < 0 else 0), tail[1] + (-5 if fz <= 0 else 14), short, anchor, color))
        angle = math.degrees(math.atan2(abs(fz), abs(fx)))
        direction = "horizontal" if fz == 0 else ("vertical" if fx == 0 else f"{angle:.1f}° con la horizontal")
        sense = ("hacia abajo" if fz < 0 else "hacia arriba") if fx == 0 else ("hacia la puntera" if fx < 0 else "hacia el talón")
        text = (f"{short} = {size:.1f} kN/m, {force['name']}: {direction}, {sense}; en x = {force['x [mm]']:.0f} mm, "
                f"z = {force['z [mm]']:.0f} mm")
        parts.append(f'<text x="{list_at[0]:.1f}" y="{list_at[1] + index * _FORCE_LINES:.1f}" font-size="10.5" '
                     f'font-family="{_FONT}" fill="{color}">{text}</text>')
    return parts


def wall_loads_svg(geometry: dict[str, float], own: dict[str, Any]) -> str:
    """Las presiones de un caso sobre el muro (mm), con sus factores (D-175), en dos esquemas lado a lado: a la izquierda
    las presiones (el empuje lateral sobre la pantalla, el peso propio del concreto, las cargas del relleno sobre el talón
    y la presión del suelo bajo la base, lineal en el largo en contacto), en kPa; a la derecha la resultante de cada una
    como flecha en su punto de aplicación, con su dirección y su sentido, en kN por metro."""
    width = geometry["base_width"]
    hb, top = geometry["base_thickness"], geometry["base_thickness"] + geometry["stem_height"]
    fill = hb + geometry["backfill_height"]
    lateral, soil, concrete = own["lateral"], own["soil"], own["concrete"]
    heel_peak = max((abs(item["w [kPa]"]) for item in own["heel"]), default=0.0)
    values = [lateral["p [kPa]"], concrete["stem [kPa]"], concrete["base [kPa]"] + heel_peak,
              *((soil["q puntera [kPa]"], soil["q talon [kPa]"]) if soil else ())]
    per_kpa = _PRESSURE_PX / (max(values) or 1.0)
    panel = _LOADS_WIDTH / 2
    list_height = _FORCE_LINES * len(own["forces"]) + 10
    room = (_LOADS_HEIGHT - 50 - _PRESSURE_PX * 2 - list_height - _LEGEND - 20, panel - 2 * _PRESSURE_PX - 40)
    scale = min(room[1] / width, room[0] / max(top, fill))
    base_y = 50 + _PRESSURE_PX + max(top, fill) * scale

    def frame(left: float) -> Frame:
        x0 = left + (panel - width * scale) / 2 - _PRESSURE_PX / 3

        def point(x: float, z: float) -> Point2:
            return x0 + x * scale, base_y - z * scale

        return point

    pressures, forces = frame(0.0), frame(panel)
    kind = "servicio" if own["kind"] == "service" else "mayorado"
    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{_LOADS_WIDTH}" height="{_LOADS_HEIGHT}" '
             f'viewBox="0 0 {_LOADS_WIDTH} {_LOADS_HEIGHT}">',
             f'<rect x="0" y="0" width="{_LOADS_WIDTH}" height="{_LOADS_HEIGHT}" fill="#ffffff"/>',
             f'<text x="{_LOADS_WIDTH / 2}" y="22" font-size="14" font-family="{_FONT}" text-anchor="middle" fill="{_ACCENT}" '
             f'font-weight="bold">Caso {own["case"]} ({kind}), por metro de muro</text>',
             f'<text x="{panel / 2}" y="42" font-size="12" font-family="{_FONT}" text-anchor="middle" fill="{_INK}">Presiones (kPa)</text>',
             f'<text x="{panel * 1.5}" y="42" font-size="12" font-family="{_FONT}" text-anchor="middle" fill="{_INK}">'
             'Resultantes (kN/m)</text>',
             f'<line x1="{panel}" y1="34" x2="{panel}" y2="{_LOADS_HEIGHT - _LEGEND - 10}" stroke="#d0d5dd" stroke-width="1"/>']
    parts += _wall_outline(pressures, geometry)
    parts += _concrete_parts(pressures, per_kpa, geometry, own)
    parts += _heel_parts(pressures, per_kpa, (hb, concrete["base [kPa]"]), own)
    back = geometry["toe"] + geometry["stem_thickness"]
    parts += _lateral_parts(pressures(back, lateral["z top [mm]"]), pressures(back, lateral["z bottom [mm]"]),
                            lateral["p [kPa]"] * per_kpa, lateral["p [kPa]"])
    parts += _soil_parts(pressures, per_kpa, width, own)
    parts += _wall_outline(forces, geometry)
    parts += _force_parts(forces, own, (16.0, base_y + _PRESSURE_PX + 22))
    thrust = own["thrust"]
    note = (f"Empuje para la estabilidad (sobre su plano): Ph = {thrust['Ph [kN]']:.1f} kN/m, Pv = {thrust['Pv [kN]']:.1f} kN/m. "
            "x desde el borde de la puntera, z desde la cara inferior de la base.")
    parts.append(f'<text x="{_LOADS_WIDTH / 2}" y="{_LOADS_HEIGHT - _LEGEND - 2:.0f}" font-size="10.5" font-family="{_FONT}" '
                 f'text-anchor="middle" fill="{_INK}">{note}</text>')
    parts += _loads_legend(_LOADS_HEIGHT - _LEGEND + 14)
    parts.append("</svg>")
    return "\n".join(parts) + "\n"


def _loads_legend(y: float) -> list[str]:
    """La leyenda de la figura de un caso, centrada en su ancho."""
    shift = (_LOADS_WIDTH - _WIDTH) / 2
    items = [(f'<rect x="0" y="0" width="22" height="12" fill="{_LATERAL_FILL}" stroke="{_LATERAL_INK}" stroke-width="1"/>',
              "Empuje en la pantalla"),
             (f'<rect x="0" y="0" width="22" height="12" fill="{_WEIGHT_FILL}" stroke="{_WEIGHT_INK}" stroke-width="1"/>',
              "Peso propio del concreto"),
             (f'<rect x="0" y="0" width="22" height="12" fill="{_HEEL_FILL}" stroke="{_HEEL_INK}" stroke-width="1"/>',
              "Suelo y Pv sobre el talón"),
             (f'<rect x="0" y="0" width="22" height="12" fill="{_PRESSURE_FILL}" stroke="{_MAX_INK}" stroke-width="1"/>',
              "Presión del suelo")]
    return [f'<g transform="translate({shift:.1f},0)">', *_legend(y, items), "</g>"]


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
