"""La envolvente de los tirantes de varios escenarios (fase F8a-1, D-202), neutra para las regiones 2D y los cabezales 3D.

Cada combinación (o grupo de combinaciones proporcionales) es un escenario con su propio modelo de bielas y tirantes. No
ocurren dos escenarios a la vez, así que el refuerzo que se construye es la envolvente (decisión del usuario): un tirante
que aparece en varios escenarios en la misma posición se pone una sola vez, con el mayor Ats,req, nunca la suma.

- Tramo (Run): una cadena de tirantes de un escenario (D-196) como el segmento entre sus nudos extremos, con su Ats,req
  (el mayor de sus tramos), el ancho de su franja y una etiqueta (en el cabezal, la cara: solo se funden tramos de la
  misma cara).
- Mismo tirante: dos tramos de escenarios distintos, con la misma etiqueta, paralelos dentro de max_angle (la tolerancia
  de las cadenas, chain_angle), cuyos tramos se solapan o se tocan a lo largo del eje y cuyos ejes, en el solape, están a
  no más de la mitad del menor ancho. La relación se cierra por transitividad (un tirante largo de un escenario puede unir
  dos cortos de otro: una sola barra continua).
- Tirante envolvente: por el eje del tramo que manda (el de mayor Ats,req; empate, el primero), cubriendo la unión de las
  proyecciones de todos sus tramos sobre ese eje, con el mayor Ats,req.
"""

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from structurelab_rc.domain.strut_and_tie.details import TieChain
from structurelab_rc.mechanics.stm import nodal
from structurelab_rc.mechanics.stm.layout import LayoutResult

_TOUCH = 1.0  # mm: dos tramos colineales a esta distancia o menos se tocan
_SLACK = 1e-9


@dataclass(frozen=True)
class Run:
    """Una cadena de tirantes de un escenario: el escenario, su índice en las cadenas del escenario, sus extremos (mm), su
    Ats,req (mm²), el ancho de su franja (mm) y su etiqueta."""

    scenario: int
    index: int
    start: tuple[float, ...]
    end: tuple[float, ...]
    required: float
    width: float
    tag: str = ""


@dataclass(frozen=True)
class EnvelopeTie:
    """Un tirante de la envolvente: los tramos que cubre (índices en la lista de entrada y los tramos), sus extremos, el
    mayor Ats,req y el tramo que manda."""

    runs: tuple[int, ...]
    runs_data: tuple[Run, ...]
    start: tuple[float, ...]
    end: tuple[float, ...]
    required: float
    governing: int

    @property
    def length(self) -> float:
        return math.dist(self.start, self.end)


def _unit(run: Run) -> tuple[float, ...]:
    length = math.dist(run.start, run.end) or 1.0
    return tuple((b - a) / length for a, b in zip(run.start, run.end, strict=True))


def _dot(a: Sequence[float], b: Sequence[float]) -> float:
    return sum(x * y for x, y in zip(a, b, strict=True))


def _same(a: Run, b: Run, max_angle: float) -> bool:
    """Si dos tramos son el mismo tirante (ver el docstring del módulo)."""
    if a.scenario == b.scenario or a.tag != b.tag:
        return False
    u, v = _unit(a), _unit(b)
    if math.degrees(nodal.acute_angle(u, v)) > max_angle + _SLACK:
        return False
    length = math.dist(a.start, a.end)
    t0 = _dot([p - q for p, q in zip(b.start, a.start, strict=True)], u)
    t1 = _dot([p - q for p, q in zip(b.end, a.start, strict=True)], u)
    low, high = max(0.0, min(t0, t1)), min(length, max(t0, t1))
    if high < low - _TOUCH or abs(t1 - t0) <= _SLACK:
        return False
    limit = min(a.width, b.width) / 2
    for t in (low, high):
        s = (t - t0) / (t1 - t0)
        point = [p + s * (q - p) for p, q in zip(b.start, b.end, strict=True)]
        axis = [p + t * w for p, w in zip(a.start, u, strict=True)]
        if math.dist(point, axis) > limit + _SLACK:
            return False
    return True


def envelope(runs: Sequence[Run], max_angle: float) -> tuple[EnvelopeTie, ...]:
    """Los tirantes de la envolvente de los tramos (D-202), en el orden de su primer tramo."""
    parent = list(range(len(runs)))

    def root(i: int) -> int:
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    for i in range(len(runs)):
        for j in range(i + 1, len(runs)):
            if _same(runs[i], runs[j], max_angle):
                parent[root(j)] = root(i)
    groups: dict[int, list[int]] = {}
    for i in range(len(runs)):
        groups.setdefault(root(i), []).append(i)
    out = []
    for members in sorted(groups.values()):
        governing = max(members, key=lambda i: (runs[i].required, -i))
        lead = runs[governing]
        u = _unit(lead)
        ts = [_dot([p - q for p, q in zip(point, lead.start, strict=True)], u) for i in members for point in (runs[i].start, runs[i].end)]
        low, high = min(ts), max(ts)
        if len(members) == 1:  # un tramo solo conserva sus extremos exactos (con un solo modelo, lo de siempre)
            start, end = lead.start, lead.end
        else:
            start = tuple(p + low * w for p, w in zip(lead.start, u, strict=True))
            end = tuple(p + high * w for p, w in zip(lead.start, u, strict=True))
        out.append(EnvelopeTie(tuple(members), tuple(runs[i] for i in members), start, end, lead.required, governing))
    return tuple(out)


def scenario_runs(layout: LayoutResult, chains: Sequence[TieChain], demands: Mapping[int, float], scenario: int,  # noqa: PLR0913
                  width: float, *, tag: str = "") -> list[Run]:
    """Los tramos de las cadenas de un escenario: de su primer a su último nudo, con el mayor Ats,req de sus barras."""
    return [Run(scenario, index, tuple(layout.nodes[chain.nodes[0]]), tuple(layout.nodes[chain.nodes[-1]]),
                max(demands[bar] for bar in chain.bars), width, tag) for index, chain in enumerate(chains)]
