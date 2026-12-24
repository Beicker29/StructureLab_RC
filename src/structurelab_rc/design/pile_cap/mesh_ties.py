"""Los tirantes horizontales del STM del cabezal que toma la malla (D-224): los que van en x o en y fuera de las líneas de pilote a
pilote. El modelo solo los usa si con las franjas de pilote a pilote no hay equilibrio (domain/pile_cap/stm.solve_layout), como el empuje
transversal de un cabezal de dos pilotes.

- **Ancho:** cada tirante se reparte por igual entre las barras de la malla de su dirección que caen en el ancho de la cara nodal,
  wt = 2·(h − d), centrado en su eje (el de D-185; las barras del ancho del tirante, MNL-17 E5, Step 7; ACI 23.8.1, NSR-10 C-A.4.2).
  Donde hay una franja paralela no hay barras de la malla (D-201).
- **Barras compartidas:** dos tirantes del mismo escenario que se solapan a lo largo y comparten barras las cargan a la vez: cada barra
  toma la suma. Entre escenarios, la envolvente (D-202).
- **Brazo:** el modelo pone los tirantes en el nivel de los nudos (el centroide de las franjas). Si la malla queda más adentro, su brazo
  es menor y su Ats,req aumenta en z/(z − Δ), con z la distancia entre los nudos inferiores y los superiores.
"""

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from structurelab_rc.domain.basis import Basis
from structurelab_rc.domain.footing.mesh import mat_rows, mat_stack
from structurelab_rc.domain.strut_and_tie.details import TieBars
from structurelab_rc.model.footing import Mat
from structurelab_rc.model.pile_cap import PileCap

BOTTOM, TOP = "inferior", "superior"
MESH_TIES = "Tirantes de la malla"  # el motivo con que la malla se hace más densa (stm.bottom_mesh)
_SLACK = 1e-6


@dataclass(frozen=True)
class MeshTie:
    """Un tirante que toma la malla: el escenario y las barras de su layout, la cara, la dirección de las barras que lo arman, la
    coordenada de su eje a lo ancho, su tramo a lo largo, el ancho en que se reparte y su Ats,req en el nivel de los nudos (mm²)."""

    scenario: int
    bars: tuple[int, ...]
    face: str
    direction: str
    at: float
    span: tuple[float, float]
    width: float
    required: float


@dataclass(frozen=True)
class MeshShare:
    """Lo que la malla le da a un tirante: las barras de su ancho, su Ats,req con el brazo real, la carga de su barra más exigida
    (mm² por barra, con los demás tirantes que la comparten) y el área de una barra."""

    tie: MeshTie
    count: int
    required: float
    load: float
    bar_area: float

    @property
    def fits(self) -> bool:
        return self.count > 0 and self.load <= self.bar_area * (1 + _SLACK)

    @property
    def own(self) -> int:
        """Las barras que le corresponden al tirante: las de su ancho, menos lo que toman los que las comparten."""
        if not self.count:
            return 0
        shared = math.floor(self.required / self.load + _SLACK)
        return min(self.count, max(shared, math.ceil(self.required / self.bar_area - _SLACK))) if self.fits else shared


def _mat(cap: PileCap, face: str) -> Mat | None:
    return cap.bottom if face == BOTTOM else cap.top


def _overlap(a: tuple[float, float], b: tuple[float, float]) -> bool:
    return min(a[1], b[1]) - max(a[0], b[0]) > _SLACK


def mesh_shares(basis: Basis, cap: PileCap, ties: Sequence[MeshTie], node: float, face: str) -> list[MeshShare]:
    """Cómo reparte la malla de una cara de cap sus tirantes; node es la distancia de los nudos a su cara. Sin malla, ninguna barra."""
    own = [tie for tie in ties if tie.face == face]
    mat = _mat(cap, face)
    if mat is None:
        return [MeshShare(tie, 0, tie.required, math.inf, 0.0) for tie in own]
    rows = mat_rows(cap, mat, basis.bars)
    levels = mat_stack(mat, basis.bars, cap.bottom_cover if face == BOTTOM else cap.cover).rows
    lever = cap.h - 2 * node
    needs, taken = [], []
    for tie in own:
        inner = max(levels[tie.direction] - node, 0.0)
        needs.append(tie.required * lever / (lever - inner) if inner < lever else math.inf)
        half = tie.width / 2 + _SLACK
        taken.append({k for k, at in enumerate(rows[tie.direction].positions) if abs(at - tie.at) <= half})
    out = []
    for i, tie in enumerate(own):
        with_me = [j for j, other in enumerate(own) if other.scenario == tie.scenario and other.direction == tie.direction and taken[j]
                   and (j == i or _overlap(tie.span, other.span))]
        load = max((sum(needs[j] / len(taken[j]) for j in with_me if k in taken[j]) for k in taken[i]), default=math.inf)
        out.append(MeshShare(tie, len(taken[i]), needs[i], load, rows[tie.direction].bar_area))
    return out


def failing_directions(basis: Basis, cap: PileCap, ties: Sequence[MeshTie], node: float, face: str) -> tuple[str, ...]:
    """Las direcciones en que la malla de la cara no alcanza para sus tirantes, con el nombre que lee stm.bottom_mesh."""
    short = {share.tie.direction for share in mesh_shares(basis, cap, ties, node, face) if not share.fits}
    return tuple(f"{MESH_TIES} (barras {direction})" for direction in ("x", "y") if direction in short)


def with_mesh_ties(basis: Basis, cap: PileCap, ties: Sequence[MeshTie], node: float,
                   given: Sequence[Mapping[int, TieBars]]) -> tuple[dict[int, TieBars], ...]:
    """El refuerzo de cada escenario (given) con las barras de la malla definitiva de cap en los tirantes que toma."""
    out = [dict(own) for own in given]
    for face in (BOTTOM, TOP):
        mat = _mat(cap, face)
        if mat is None:
            continue
        levels = mat_stack(mat, basis.bars, cap.bottom_cover if face == BOTTOM else cap.cover).rows
        for share in mesh_shares(basis, cap, ties, node, face):
            bar_set = getattr(mat, share.tie.direction)
            bars = TieBars(bar_set.designation, share.own, levels[share.tie.direction], end=bar_set.end, cover=cap.cover,
                           clear_spacing=cap.stm.reinforcement.clear_spacing)
            for bar in share.tie.bars:
                out[share.tie.scenario][bar] = bars
    return tuple(out)
