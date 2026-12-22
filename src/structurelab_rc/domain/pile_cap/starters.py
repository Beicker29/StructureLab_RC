"""Las barras verticales que entran al cabezal bajo una columna con el STM (fase F8c, D-213): las barras de la columna y los
pasadores que se agregan si aquellas no alcanzan. Aquí se fija, una sola vez, la ubicación de cada grupo (Starter); el modelo,
los anclajes, el despiece, la cartilla, los planos y la memoria la leen y ninguno la recalcula.

Decisiones del usuario (D-213):

- Cota: el gancho se apoya sobre toda la pila inferior, franjas y malla (mesh.mat_stack).
- Línea en planta: las barras de la columna, a c/2 − recubrimiento de la columna − estribo − db/2 de su eje; los pasadores, a
  c/2 − recubrimiento del cabezal. La tracción entra en el centroide, por áreas, de los grupos que la toman.
- Pata: la de la cartilla (D-147, D-207), hacia adentro si no pasa de la línea opuesta y, si no cabe, hacia afuera hasta la cara
  del cabezal menos el recubrimiento; si tampoco, el gancho de 180°. Las barras de la columna llevan 90° o 180°; los pasadores
  declarados, el extremo que declaran.

La interferencia en planta entre las barras verticales y las horizontales no se verifica.
"""

from collections.abc import Sequence
from typing import Literal

from structurelab_rc.detailing.schedule import bend_width, hook_length
from structurelab_rc.domain.basis import Basis
from structurelab_rc.domain.check import Check
from structurelab_rc.domain.footing.detailing import bar_hook
from structurelab_rc.domain.footing.mesh import mat_stack
from structurelab_rc.domain.pile_cap.column_entry import Point, column_bar_line
from structurelab_rc.domain.pile_cap.outline import chord
from structurelab_rc.domain.status import Status
from structurelab_rc.model.footing import Dowels, Mat
from structurelab_rc.model.pile_cap import CapColumn, PileCap, Starter
from structurelab_rc.model.reinforcement import BarEnd

HOOK_FIT = "Gancho: cabida de la pata"
HOOKS: tuple[BarEnd, ...] = ("hook90", "hook180")  # el orden en que se prueban
Leg = Literal["inward", "outward"]
_SLACK = 1e-6  # mm


def _diameter(basis: Basis, designation: str) -> float:
    return next(bar.diameter_mm for bar in basis.bars if bar.designation == designation)


def leg_length(basis: Basis, designation: str, end: BarEnd) -> float:
    """La pata de la cartilla del gancho de una barra (hook_length, D-147), con 180° no menor que el ancho del doblez
    (bend_width, D-207); 0 si es recta. En mm."""
    db = _diameter(basis, designation)
    hook = bar_hook(basis, db, end)
    if hook is None:
        return 0.0
    leg = hook_length(hook, db)
    return max(leg, bend_width(hook, db)) if end == "hook180" else leg


def dowel_line(cap: PileCap, column: CapColumn) -> Point:
    """La distancia del eje de la columna a la línea de los pasadores, c/2 − recubrimiento del cabezal: la del plano (D-213)."""
    return column.cx / 2 - cap.cover, column.cy / 2 - cap.cover


def leg_rooms(cap: PileCap, column: CapColumn, line: Point) -> dict[Leg, float]:
    """Lo que puede medir la pata de las barras en line, en x y en y: hacia adentro, hasta la línea opuesta; hacia afuera, hasta
    el contorno del cabezal menos el recubrimiento, en las barras de esquina (el contorno es convexo: son las que mandan)."""
    centre = (column.offset_x, column.offset_y)
    outward = []
    for axis in (0, 1):
        for side in (-1.0, 1.0):
            span = chord(cap, 1 - axis, centre[1 - axis] + side * line[1 - axis])
            if span is not None:
                outward += [span[1] - centre[axis] - line[axis], centre[axis] - line[axis] - span[0]]
    return {"inward": 2 * min(line), "outward": min(outward, default=0.0) - cap.cover}


def leg_place(basis: Basis, cap: PileCap, given: tuple[CapColumn, Point], designation: str,
              ends: Sequence[BarEnd]) -> tuple[BarEnd, Leg | None, bool]:
    """El primer extremo de ends cuya pata cabe, hacia dónde va y si cabe; si ninguna cabe, el primero sin pata ubicada.
    given = (la columna, la línea de sus barras)."""
    rooms = leg_rooms(cap, *given)
    for end in ends:
        length = leg_length(basis, designation, end)
        if length <= 0:
            return end, None, True
        for leg, room in rooms.items():
            if length <= room + _SLACK:
                return end, leg, True
    return ends[0], None, False


def place_starters(basis: Basis, cap: PileCap, column: CapColumn, dowels: Dowels | None, alone: bool = False) -> tuple[Starter, ...]:
    """Los grupos de barras que entran al cabezal bajo la columna, con la malla inferior de cap ya propuesta: las barras de la
    columna y los pasadores, si los hay. Toman la tracción los dos o, con alone, solo los pasadores (D-213)."""
    foot = mat_stack(cap.bottom, basis.bars, cap.bottom_face_cover).top
    out = []
    if column.bars is not None:
        name = column.bars.designation
        line, _ = column_bar_line(basis.profile.detailing, basis.bars, (column.cx, column.cy), column.cover, name)
        end, leg, _ = leg_place(basis, cap, (column, line), name, HOOKS)
        out.append(Starter(group="column", designation=name, count=column.bars.count, end=end, foot=foot, line=line, leg=leg,
                           tension=not alone))
    if dowels is not None:
        line = dowel_line(cap, column)
        end, leg, _ = leg_place(basis, cap, (column, line), dowels.designation, (dowels.end,))
        out.append(Starter(group="dowels", designation=dowels.designation, count=dowels.count, end=end, foot=foot, line=line, leg=leg,
                           tension=True))
    return tuple(out)


def centroid_line(basis: Basis, starters: Sequence[Starter]) -> Point:
    """La línea por donde entra la tracción de la columna: el centroide por áreas de los grupos que la toman (D-213)."""
    areas = {bar.designation: bar.area_mm2 for bar in basis.bars}
    own = [item for item in starters if item.tension] or list(starters)
    total = sum(item.count * areas[item.designation] for item in own)
    x, y = (sum(item.count * areas[item.designation] * item.line[axis] for item in own) / total for axis in (0, 1))
    return x, y


def horizontal_room(cap: PileCap, face: str, level: float) -> float:
    """El alto libre para la pata vertical de una barra horizontal: de su cara exterior, a level de la cara del cabezal en que va
    (o a level de la inferior, en la capa intermedia, donde puede subir o bajar), al recubrimiento de la cara opuesta."""
    if face == "inferior":
        return cap.h - cap.cover - level
    if face == "superior":
        return cap.h - cap.bottom_face_cover - level
    return max(cap.h - cap.cover - level, level - cap.bottom_face_cover)


def _horizontal_legs(basis: Basis, cap: PileCap) -> list[tuple[float, float, str]]:
    """(pata, espacio, rótulo) de las barras de las mallas y de las franjas con gancho."""
    out = []

    def add(label: str, designation: str, end: BarEnd, given: tuple[str, float]) -> None:
        length = leg_length(basis, designation, end)
        if length > 0:
            out.append((length, horizontal_room(cap, *given), f"{label}, {designation}"))

    def face_legs(name: str, mat: Mat, start: float) -> None:
        stack = mat_stack(mat, basis.bars, start)
        for direction, centre in stack.rows.items():
            bars = getattr(mat, direction)
            add(f"malla {name} {direction}", bars.designation, bars.end, (name, centre - _diameter(basis, bars.designation) / 2))
        for number, (band, centre) in enumerate(zip(mat.bands, stack.bands, strict=True), start=1):
            half = (band.layers * _diameter(basis, band.designation) + (band.layers - 1) * band.layer_spacing) / 2
            # con varias capas manda la de más adentro, la que menos alto tiene
            add(f"franja {name} {number}", band.designation, band.bar_end, (name, centre + half - _diameter(basis, band.designation)))

    face_legs("inferior", cap.bottom, cap.bottom_face_cover)
    if cap.top is not None:
        face_legs("superior", cap.top, cap.cover)
    if cap.middle is not None:
        for number, band in enumerate(cap.middle.bands, start=1):
            add(f"franja intermedia {number}", band.designation, band.bar_end, ("intermedia", cap.middle.level))
    return out


def leg_checks(basis: Basis, cap: PileCap, piles: bool = False) -> list[Check]:
    """La cabida de las patas de los ganchos del armado propuesto (D-213; en el muro, D-207): la barra horizontal que manda, cada
    grupo de barras verticales y, con piles, las barras del pilote que toman tracción, cuya pata queda sobre él."""
    items = []
    horizontal = _horizontal_legs(basis, cap)
    if horizontal:
        items.append(max(horizontal, key=lambda item: item[0] / item[1] if item[1] > 0 else float("inf")))
    for column in cap.columns:
        for starter in column.starters:
            length = leg_length(basis, starter.designation, starter.end)
            if length <= 0:
                continue
            rooms = leg_rooms(cap, column, starter.line)
            room = rooms[starter.leg] if starter.leg is not None else max(rooms.values())
            towards = {"inward": "hacia adentro", "outward": "hacia afuera", None: "no cabe hacia adentro ni hacia afuera"}[starter.leg]
            items.append((length, room, f"{starter.title} {starter.designation} de la columna {column.id}, {towards}"))
    if piles and cap.pile.anchorage is not None:
        name = cap.pile.anchorage.designation
        items.append((leg_length(basis, name, "hook90"), cap.pile.size, f"barras del pilote {name}"))
    clause = f"{basis.profile.detailing.clauses()['hook']}; cabe en el cabezal (D-213)"
    return [Check(HOOK_FIT, Status.PASS if length <= room + _SLACK else Status.FAIL, clause=clause, member=cap.id, demand=length,
                  capacity=max(room, 0.0), unit="mm", note=label) for length, room, label in items]
