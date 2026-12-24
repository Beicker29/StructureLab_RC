"""Operaciones de topología de la racionalización del modelo de bielas y tirantes (fase F4b, D-189), según He y Gilbert
(2015), sección 3.3: extracción del layout del LP (3.3.5), fusión de cadenas colineales (3.3.5), grupos de fusión de
nudos (3.3.3) y nudos de cruce (3.3.4). Neutras: no conocen φ ni numerales.

`Truss` es la armadura en curso: nudos, barras, el nudo original de la ground structure de cada nudo (None si se creó
en un cruce), sus restricciones, las cargas por combinación (vectores de dim·n) y los ejes en que cada nudo puede
moverse en la optimización geométrica (fijos los cargados y los apoyados, salvo los declarados `movable`; D-189).
"""

import itertools
import math
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, replace
from typing import Any

from structurelab_rc.mechanics.stm.ground import GroundStructure, on_segment
from structurelab_rc.mechanics.stm.layout import LayoutOptions, LayoutResult, optimize_layout
from structurelab_rc.mechanics.stm.solid import RECTANGLE, area_nodes

Coordinates = tuple[float, ...]
MIN_THRESHOLD = 1e-9  # umbral de área mínimo de la extracción (fracción del máximo)
CHAIN = 2  # barras de un nudo intermedio de una cadena colineal (y la dimensión plana)
PARALLEL = 1e-12  # (sen²) bajo el cual dos rectas en 3D se tratan como paralelas
AREA_LEVEL = 0.5  # mm: un nudo en el nivel y dentro de un área nodal (D-204)

Area = tuple[tuple[float, float, float], tuple[float, float]]  # el centro (x, y, z) y los lados de un área rectangular (mm)


@dataclass(frozen=True)
class Truss:
    """La armadura en curso de la optimización geométrica (ver el docstring del módulo)."""

    nodes: tuple[Coordinates, ...]
    bars: tuple[tuple[int, int], ...]
    origin: tuple[int | None, ...]
    restraints: tuple[tuple[bool, ...], ...]
    loads: tuple[tuple[float, ...], ...]
    axes: tuple[tuple[bool, ...], ...]

    @property
    def dim(self) -> int:
        return len(self.nodes[0]) if self.nodes else 2

    @classmethod
    def from_ground(cls, gs: GroundStructure, restraints: Mapping[int, tuple[bool, ...]], loads: Sequence[Sequence[float]],
                    movable: Mapping[int, tuple[bool, ...]]) -> "Truss":
        """Todos los nudos y barras de la ground structure. Fijos (ningún eje móvil) los nudos cargados en alguna
        combinación y los apoyados, salvo los de `movable` (nudo → ejes en que puede moverse); libres los demás."""
        dim = gs.dim
        fixed = (False,) * dim
        axes = []
        for k in range(len(gs.nodes)):
            loaded = any(load[dim * k + axis] != 0.0 for load in loads for axis in range(dim))
            if k in movable:
                axes.append(tuple(movable[k]))
            elif loaded or any(restraints.get(k, fixed)):
                axes.append(fixed)
            else:
                axes.append((True,) * dim)
        return cls(gs.nodes, gs.bars, tuple(range(len(gs.nodes))), tuple(tuple(restraints.get(k, fixed)) for k in range(len(gs.nodes))),
                   tuple(tuple(load) for load in loads), tuple(axes))

    def loaded(self, node: int) -> bool:
        dim = self.dim
        return any(load[dim * node + axis] != 0.0 for load in self.loads for axis in range(dim))

    def free(self, node: int) -> bool:
        """Sin carga ni restricción y móvil en todos los ejes."""
        return all(self.axes[node]) and not any(self.restraints[node]) and not self.loaded(node)

    def ground(self) -> GroundStructure:
        return GroundStructure(self.dim, self.nodes, self.bars, tuple(math.dist(self.nodes[a], self.nodes[b]) for a, b in self.bars))

    def restraint_map(self) -> dict[int, tuple[bool, ...]]:
        return {k: axes for k, axes in enumerate(self.restraints) if any(axes)}

    def with_nodes(self, nodes: Sequence[Coordinates]) -> "Truss":
        return replace(self, nodes=tuple(tuple(node) for node in nodes))

    def rebuild(self, keep: Sequence[int], bars: Sequence[tuple[int, int]]) -> "Truss":
        """La armadura con los nudos `keep` (índices actuales, en ese orden) y las barras dadas en índices actuales; las
        barras repetidas y las de largo nulo se descartan."""
        index = {old: new for new, old in enumerate(keep)}
        dim = self.dim
        pairs: list[tuple[int, int]] = []
        seen: set[tuple[int, int]] = set()
        for a, b in bars:
            if a == b:
                continue
            key = (min(index[a], index[b]), max(index[a], index[b]))
            if key not in seen:
                seen.add(key)
                pairs.append(key)
        loads = tuple(tuple(load[dim * k + axis] for k in keep for axis in range(dim)) for load in self.loads)
        return Truss(tuple(self.nodes[k] for k in keep), tuple(pairs), tuple(self.origin[k] for k in keep),
                     tuple(self.restraints[k] for k in keep), loads, tuple(self.axes[k] for k in keep))

    def subset(self, bars: Sequence[int]) -> "Truss":
        """Solo las barras dadas (índices de self.bars) y los nudos que tocan alguna, más los cargados."""
        chosen = [self.bars[i] for i in bars]
        touched = {node for bar in chosen for node in bar} | {k for k in range(len(self.nodes)) if self.loaded(k)}
        return self.rebuild(sorted(touched), chosen)


@dataclass(frozen=True)
class Extracted:
    """El layout extraído: las barras de la ground structure que se conservan, el umbral de área usado y el LP sobre
    ellas (D-189)."""

    bars: tuple[int, ...]
    threshold: float
    layout: LayoutResult
    warnings: tuple[str, ...] = ()


def _total_areas(layout: LayoutResult) -> list[float]:
    if layout.areas is not None:
        return list(layout.areas)
    return [a + b for a, b in zip(layout.steel_areas or (), layout.concrete_areas or (), strict=True)]


def extract(gs: GroundStructure, restraints: Mapping[int, tuple[bool, ...]], loads: Sequence[Sequence[float]],  # noqa: PLR0913, PLR0917
            layout: LayoutResult, options: LayoutOptions, tolerance: float) -> Extracted:
    """Extracción del layout del LP (He y Gilbert 2015, sección 3.3.5): las barras de área > umbral·máximo se
    re-resuelven con el LP (las mismas opciones, sin member adding); si el objetivo sube más que `tolerance` relativa o
    el LP no es factible, el umbral se divide por 10 y se repite, hasta MIN_THRESHOLD (con aviso)."""
    areas = _total_areas(layout)
    largest = max(areas) if areas else 0.0
    threshold = options.threshold
    sub_options = replace(options, initial_length=None)
    while True:
        chosen = tuple(i for i, area in enumerate(areas) if area > threshold * largest)
        sub = GroundStructure(gs.dim, gs.nodes, tuple(gs.bars[i] for i in chosen), tuple(gs.lengths[i] for i in chosen),
                              overlapping=gs.overlapping)
        result = optimize_layout(sub, restraints, loads, sub_options)
        if result.status == "optimal" and result.objective <= layout.objective * (1 + tolerance):
            return Extracted(chosen, threshold, result)
        if threshold <= MIN_THRESHOLD:
            return Extracted(chosen, threshold, result, (f"La extracción no recuperó el objetivo del LP con umbral {threshold:g}",))
        threshold = max(threshold / 10, MIN_THRESHOLD)


def _cross(u: Sequence[float], v: Sequence[float]) -> float:
    return u[0] * v[1] - u[1] * v[0]


def _sine_norms(u: Sequence[float], v: Sequence[float]) -> float:
    """|u × v| (la norma del producto cruz): en 2D el escalar de siempre; en 3D, el del vector (F7a, D-198)."""
    if len(u) == CHAIN:
        return abs(_cross(u, v))
    cx, cy, cz = u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0]
    return math.sqrt(cx * cx + cy * cy + cz * cz)


def merge_collinear(truss: Truss, tol: float) -> Truss:
    """Fusión de cadenas colineales (He y Gilbert 2015, sección 3.3.5): un nudo libre (sin carga ni restricción, móvil en
    todos los ejes) con exactamente dos barras alineadas, a un lado y otro, se elimina y queda una sola barra. `tol`:
    seno máximo del ángulo entre las dos barras."""
    bars = list(truss.bars)
    removed: set[int] = set()
    changed = True
    while changed:
        changed = False
        for node in range(len(truss.nodes)):
            if node in removed or not truss.free(node):
                continue
            touching = [i for i, bar in enumerate(bars) if node in bar]
            if len(touching) != CHAIN:
                continue
            ends = [bars[i][0] if bars[i][1] == node else bars[i][1] for i in touching]
            p, a, b = truss.nodes[node], truss.nodes[ends[0]], truss.nodes[ends[1]]
            u = [p[i] - a[i] for i in range(truss.dim)]
            v = [b[i] - p[i] for i in range(truss.dim)]
            norms = math.hypot(*u) * math.hypot(*v)
            if _sine_norms(u, v) > tol * norms or sum(x * y for x, y in zip(u, v, strict=True)) <= 0:
                continue
            bars = [bar for i, bar in enumerate(bars) if i not in touching] + [(ends[0], ends[1])]
            removed.add(node)
            changed = True
    keep = [k for k in range(len(truss.nodes)) if k not in removed]
    return truss.rebuild(keep, bars)


@dataclass(frozen=True)
class MergeGroup:
    """Un grupo de nudos a fundir y el punto de destino (He y Gilbert 2015, sección 3.3.3)."""

    members: tuple[int, ...]
    point: Coordinates


def _components(nodes: Sequence[Coordinates], radius: float) -> list[list[int]]:
    """Componentes conexas de los nudos a menos de `radius` (celdas de lado radius para no comparar todos los pares)."""
    parent = list(range(len(nodes)))

    def find(i: int) -> int:
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    cells: dict[tuple[int, ...], list[int]] = {}
    for k, node in enumerate(nodes):
        cells.setdefault(tuple(math.floor(c / radius) for c in node), []).append(k)
    for cell, members in cells.items():
        for offset in itertools.product((-1, 0, 1), repeat=len(cell)):
            other = cells.get(tuple(c + o for c, o in zip(cell, offset, strict=True)), [])
            for i in members:
                for j in other:
                    if i < j and math.dist(nodes[i], nodes[j]) < radius:
                        parent[find(i)] = find(j)
    groups: dict[int, list[int]] = {}
    for k in range(len(nodes)):
        groups.setdefault(find(k), []).append(k)
    return [sorted(group) for group in groups.values() if len(group) > 1]


def merge_groups(nodes: Sequence[Coordinates], radius: float, axes: Mapping[int, tuple[bool, ...]]) -> list[MergeGroup]:
    """Los grupos de nudos a menos de r_M (componentes conexas) y su destino, eje por eje: si algún miembro no puede
    moverse en ese eje (fijo, o `movable` en otros ejes), el destino conserva su coordenada, y si dos miembros discrepan
    en ella el grupo no se funde; si todos pueden, el promedio (el centroide de HG15; ajuste del usuario, D-189).
    `axes`: nudo → ejes en que puede moverse (los que faltan, en todos)."""
    tol = 1e-9 * radius
    out = []
    for members in _components(nodes, radius):
        point = []
        for axis in range(len(nodes[members[0]])):
            restricted = [nodes[k][axis] for k in members if not axes.get(k, (True,) * len(nodes[k]))[axis]]
            if restricted and max(restricted) - min(restricted) > tol:
                break
            point.append(restricted[0] if restricted else sum(nodes[k][axis] for k in members) / len(members))
        else:
            out.append(MergeGroup(tuple(members), tuple(point)))
    return out


def apply_merge(truss: Truss, group: MergeGroup) -> Truss:
    """Funde el grupo en su menor índice, en el punto del grupo: restricciones por eje con o lógico, cargas sumadas, ejes
    móviles con y lógico; el nudo original es el de un miembro restringido o cargado si lo hay."""
    target = group.members[0]
    dim = truss.dim
    special = [k for k in group.members if any(truss.restraints[k]) or truss.loaded(k)]
    nodes = list(truss.nodes)
    nodes[target] = group.point
    origin = list(truss.origin)
    origin[target] = truss.origin[special[0]] if special else truss.origin[target]
    restraints = list(truss.restraints)
    restraints[target] = tuple(any(truss.restraints[k][axis] for k in group.members) for axis in range(dim))
    axes = list(truss.axes)
    axes[target] = tuple(all(truss.axes[k][axis] for k in group.members) for axis in range(dim))
    loads = []
    for load in truss.loads:
        values = list(load)
        for axis in range(dim):
            values[dim * target + axis] = sum(load[dim * k + axis] for k in group.members)
        loads.append(tuple(values))
    merged = Truss(tuple(nodes), truss.bars, tuple(origin), tuple(restraints), tuple(loads), tuple(axes))
    others = set(group.members[1:])
    bars = [(target if a in others else a, target if b in others else b) for a, b in truss.bars]
    return merged.rebuild([k for k in range(len(nodes)) if k not in others], bars)


def crossing_pairs(nodes: Sequence[Coordinates], bars: Sequence[tuple[int, int]], subset: Iterable[int], tol: float,
                   overlapping: bool = False) -> list[tuple[int, int]]:
    """Los pares (i < j) de barras del subconjunto que se cruzan fuera de sus extremos: los segmentos se cortan con
    parámetro en (tol, 1 − tol) en los dos y sin nudo común (He y Gilbert 2015, sección 3.3.4; Fairclough y Gilbert
    2020, ec. 5). Con overlapping, también los pares colineales que se superponen en un tramo de largo relativo > tol
    (con solapes, una barra larga puede superponerse a otra). Vectorizado con numpy; lo comparten el MILP de F4c y
    crossovers (D-190)."""
    import numpy as np

    index = np.array(sorted(set(subset)), dtype=np.int64)
    if index.size < CHAIN:
        return []
    if len(nodes[0]) > CHAIN:
        return _crossing_pairs_3d(nodes, bars, index, tol, overlapping)
    pts = np.asarray(nodes, dtype=np.float64)[:, :2]
    ends = np.asarray(bars, dtype=np.int64)[index]
    p, r = pts[ends[:, 0]], pts[ends[:, 1]] - pts[ends[:, 0]]
    length = np.hypot(r[:, 0], r[:, 1])
    first, second = np.triu_indices(index.size, k=1)
    shared = ((ends[first, 0] == ends[second, 0]) | (ends[first, 0] == ends[second, 1])
              | (ends[first, 1] == ends[second, 0]) | (ends[first, 1] == ends[second, 1]))
    ri, rj = r[first], r[second]
    den = ri[:, 0] * rj[:, 1] - ri[:, 1] * rj[:, 0]
    w = p[second] - p[first]
    parallel = np.abs(den) <= tol * length[first] * length[second]
    safe = np.where(parallel, 1.0, den)
    t = (w[:, 0] * rj[:, 1] - w[:, 1] * rj[:, 0]) / safe
    u = (w[:, 0] * ri[:, 1] - w[:, 1] * ri[:, 0]) / safe
    proper = ~parallel & ~shared & (t > tol) & (t < 1 - tol) & (u > tol) & (u < 1 - tol)
    if overlapping:
        offset = np.abs(w[:, 0] * ri[:, 1] - w[:, 1] * ri[:, 0]) / length[first]  # distancia de la recta i al inicio de j
        a = ((p[second] - p[first]) * ri).sum(axis=1) / length[first] ** 2
        b = ((p[second] + rj - p[first]) * ri).sum(axis=1) / length[first] ** 2
        overlap = np.minimum(np.maximum(a, b), 1.0) - np.maximum(np.minimum(a, b), 0.0)
        proper |= parallel & (offset <= tol * length[first]) & (overlap > tol)
    found = sorted((int(index[i]), int(index[j])) for i, j in zip(first[proper], second[proper], strict=True))
    return [(min(i, j), max(i, j)) for i, j in found]


def _closest(p: Any, r: Any, q: Any, s: Any) -> tuple[Any, Any, Any]:
    """Los parámetros (t, u) de los puntos más cercanos entre las rectas p + t·r y q + u·s (vectorizado) y si son
    paralelas (denominador nulo)."""
    import numpy as np

    w0 = p - q
    a, b, c = (r * r).sum(axis=1), (r * s).sum(axis=1), (s * s).sum(axis=1)
    d, e = (r * w0).sum(axis=1), (s * w0).sum(axis=1)
    den = a * c - b * b
    parallel = den <= PARALLEL * a * c
    safe = np.where(parallel, 1.0, den)
    return (b * e - c * d) / safe, (a * e - b * d) / safe, parallel


def _crossing_pairs_3d(nodes: Sequence[Coordinates], bars: Sequence[tuple[int, int]], index: Any, tol: float,
                       overlapping: bool) -> list[tuple[int, int]]:
    """En 3D (F7a, D-198) dos barras «se cruzan» si sus puntos más cercanos están fuera de los extremos (parámetro en
    (tol, 1 − tol) en las dos), sin nudo común, y a una distancia ≤ tol·(el mayor de sus largos): es el cruce propio de 2D
    llevado al espacio, donde dos barras alabeadas no se cortan. Con overlapping, también las colineales superpuestas."""
    import numpy as np

    pts = np.asarray(nodes, dtype=np.float64)
    ends = np.asarray(bars, dtype=np.int64)[index]
    p, r = pts[ends[:, 0]], pts[ends[:, 1]] - pts[ends[:, 0]]
    length = np.linalg.norm(r, axis=1)
    first, second = np.triu_indices(index.size, k=1)
    shared = ((ends[first, 0] == ends[second, 0]) | (ends[first, 0] == ends[second, 1])
              | (ends[first, 1] == ends[second, 0]) | (ends[first, 1] == ends[second, 1]))
    t, u, parallel = _closest(p[first], r[first], p[second], r[second])
    gap = np.linalg.norm(p[first] + t[:, None] * r[first] - p[second] - u[:, None] * r[second], axis=1)
    scale = np.maximum(length[first], length[second])
    proper = ~parallel & ~shared & (t > tol) & (t < 1 - tol) & (u > tol) & (u < 1 - tol) & (gap <= tol * scale)
    if overlapping:
        w = p[second] - p[first]
        offset = np.linalg.norm(np.cross(w, r[first]), axis=1) / length[first]
        a = (w * r[first]).sum(axis=1) / length[first] ** 2
        b = ((w + r[second]) * r[first]).sum(axis=1) / length[first] ** 2
        overlap = np.minimum(np.maximum(a, b), 1.0) - np.maximum(np.minimum(a, b), 0.0)
        proper |= parallel & ~shared & (offset <= tol * length[first]) & (overlap > tol)
    found = sorted((int(index[i]), int(index[j])) for i, j in zip(first[proper], second[proper], strict=True))
    return [(min(i, j), max(i, j)) for i, j in found]


def _cut(nodes: Sequence[Coordinates], bar_i: tuple[int, int], bar_j: tuple[int, int]) -> tuple[float, float, Coordinates]:
    """Los parámetros del cruce en cada barra y el punto: en 2D el corte exacto; en 3D, el punto medio de los dos puntos
    más cercanos (D-198)."""
    import numpy as np

    (a, b), (c, d) = bar_i, bar_j
    if len(nodes[a]) == CHAIN:
        p, r = nodes[a], [nodes[b][0] - nodes[a][0], nodes[b][1] - nodes[a][1]]
        q, s = nodes[c], [nodes[d][0] - nodes[c][0], nodes[d][1] - nodes[c][1]]
        den = _cross(r, s)
        w = [q[0] - p[0], q[1] - p[1]]
        t, u = _cross(w, s) / den, _cross(w, r) / den
        return t, u, (p[0] + t * r[0], p[1] + t * r[1])
    pa, ra = np.asarray(nodes[a], dtype=np.float64), np.subtract(nodes[b], nodes[a])
    pc, rc = np.asarray(nodes[c], dtype=np.float64), np.subtract(nodes[d], nodes[c])
    ts, us, _ = _closest(pa[None, :], ra[None, :], pc[None, :], rc[None, :])
    t, u = float(ts[0]), float(us[0])
    middle = (pa + t * ra + pc + u * rc) / 2
    return t, u, tuple(float(v) for v in middle)


def _node_crossings(truss: Truss, subset: Iterable[int], tol: float, areas: Sequence[Area]) -> list[tuple[int, int]]:
    """Los cruces de crossing_pairs que piden nudo: todos, menos los de dos barras que quedan enteras dentro de la misma área nodal, en
    su nivel, porque son internas a esa zona (D-215; ACI 23.2.6 y NSR C-A.2.4 dejan cruzar las bielas en las zonas nodales)."""
    pairs = crossing_pairs(truss.nodes, truss.bars, subset, tol)
    for centre, size in areas if pairs else ():
        inside = set(area_nodes(truss.nodes, centre, size, RECTANGLE, AREA_LEVEL))
        pairs = [(i, j) for i, j in pairs if not inside.issuperset((*truss.bars[i], *truss.bars[j]))]
    return pairs


def crossovers(truss: Truss, tol: float, subset: Iterable[int] | None = None, areas: Sequence[Area] = ()) -> tuple[Truss, int]:
    """Nudos en los cruces propios entre barras (He y Gilbert 2015, sección 3.3.4; detectados con crossing_pairs), solo
    entre las barras de `subset` si se da (las bielas, D-190): cada barra cruzada se parte en sus cruces. Un cruce que cae
    sobre un nudo que ya existe (a menos de tol·el mayor largo) usa ese nudo (D-204: antes se creaba otro encima, p. ej.
    en el centro de la columna de un cabezal). Dentro de una de las áreas nodales no se crean (_node_crossings).
    Devuelve la armadura y cuántos nudos de cruce se usaron, creados o existentes (los cruces que coinciden comparten
    nudo)."""
    nodes = list(truss.nodes)
    cuts: dict[int, list[tuple[float, int]]] = {}
    created: list[int] = []
    used: set[int] = set()
    chosen = range(len(truss.bars)) if subset is None else subset
    for i, j in _node_crossings(truss, chosen, tol, areas):
        (a, b), (c, d) = truss.bars[i], truss.bars[j]
        t, u, point = _cut(nodes, truss.bars[i], truss.bars[j])
        scale = tol * max(math.dist(nodes[a], nodes[b]), math.dist(nodes[c], nodes[d]))
        node = next((k for k in range(len(nodes)) if math.dist(nodes[k], point) <= scale), None)
        if node is None:
            nodes.append(point)
            node = len(nodes) - 1
            created.append(node)
        used.add(node)
        cuts.setdefault(i, []).append((t, node))
        cuts.setdefault(j, []).append((u, node))
    if not used:
        return truss, 0
    bars: list[tuple[int, int]] = []
    for i, (a, b) in enumerate(truss.bars):
        chain = [a] + [node for _, node in sorted(cuts.get(i, []))] + [b]
        bars += [(m, n) for m, n in zip(chain, chain[1:], strict=False) if m != n]
    extra = len(created)
    dim = truss.dim
    grown = Truss(tuple(nodes), truss.bars, (*truss.origin, *([None] * extra)), (*truss.restraints, *([(False,) * dim] * extra)),
                  tuple((*load, *([0.0] * (dim * extra))) for load in truss.loads), (*truss.axes, *([(True,) * dim] * extra)))
    return grown.rebuild(list(range(len(nodes))), bars), len(used)


def split_overlaps(gs: GroundStructure, layout: LayoutResult, tol: float) -> GroundStructure | None:
    """Las barras del modelo sin superposiciones (D-225): dos barras colineales superpuestas son una sola pieza, con la suma de sus
    fuerzas en el tramo común. La barra que pasa por el extremo de otra paralela que la recorre se parte en ese nudo. Los nudos no
    cambian y el modelo anterior sigue siendo factible en los tramos, con las barras de ruido que cierran su equilibrio exacto (las que
    llevan alguna fuerza sin ser miembros, D-194). None si no hay ninguna. tol, relativa al largo de la barra."""
    active = [gs.bars[member.bar] for member in layout.members]
    away: dict[int, list[Coordinates]] = {}
    for a, b in active:
        p, q = gs.nodes[a], gs.nodes[b]
        away.setdefault(a, []).append(tuple(v - u for u, v in zip(p, q, strict=True)))
        away.setdefault(b, []).append(tuple(u - v for u, v in zip(p, q, strict=True)))
    pieces: dict[tuple[int, int], None] = {}
    for a, b in active:
        start = gs.nodes[a]
        whole = tuple(v - u for u, v in zip(start, gs.nodes[b], strict=True))
        length = math.hypot(*whole)
        inner = [(math.dist(start, gs.nodes[node]), node) for node, ways in away.items()
                 if on_segment(gs.nodes[node], start, gs.nodes[b], tol * length)
                 and any(_sine_norms(whole, way) <= tol * length * math.hypot(*way) for way in ways)]
        chain = [a, *(node for _, node in sorted(inner)), b]
        pieces |= dict.fromkeys((min(m, n), max(m, n)) for m, n in itertools.pairwise(chain))
    if set(pieces) == {(min(bar), max(bar)) for bar in active}:
        return None
    members = {member.bar for member in layout.members}
    noise = [bar for index, bar in enumerate(gs.bars) if index not in members and any(forces[index] for forces in layout.forces)]
    bars = tuple(pieces | dict.fromkeys((min(bar), max(bar)) for bar in noise))
    return GroundStructure(gs.dim, gs.nodes, bars, tuple(math.dist(gs.nodes[a], gs.nodes[b]) for a, b in bars), gs.extra_nodes)


def struts_of(layout: LayoutResult) -> list[int]:
    """Las barras que trabajan a compresión en alguna combinación (strut o mixed): las que la norma no deja cruzar fuera
    de un nudo (D-190)."""
    return [member.bar for member in layout.members if member.kind in {"strut", "mixed"}]


def resolve_strut_crossings(truss: Truss, layout: LayoutResult, options: LayoutOptions, tol: float,  # noqa: PLR0913, PLR0917
                            every: bool = False, areas: Sequence[Area] = ()) -> tuple[Truss, LayoutResult, int, int]:
    """Posproceso de cruces (decisiones del usuario, D-190 y D-191): un nudo en cada cruce entre bielas del layout (el LP
    de la armadura), o en todos los cruces con every, y el LP una sola vez sobre las barras partidas, sin longitud de
    nudo (el layout anterior sigue siendo factible, así que el objetivo no sube). Devuelve la armadura, su LP, los nudos
    insertados y los cruces que quedan sin nudo tras el LP (de bielas, o todos con every; si una barra pasó de tirante a
    biela, no se itera). areas: las áreas nodales donde un cruce no lleva nudo (D-215)."""
    crossed, created = crossovers(truss, tol, None if every else struts_of(layout), areas)
    if not created:
        return truss, layout, 0, 0
    result = optimize_layout(crossed.ground(), crossed.restraint_map(), crossed.loads,
                             replace(options, initial_length=None, joint_fraction=0.0))
    if result.status != "optimal":
        return crossed, result, created, 0
    left = [member.bar for member in result.members] if every else struts_of(result)
    return crossed, result, created, len(_node_crossings(crossed, left, tol, areas))
