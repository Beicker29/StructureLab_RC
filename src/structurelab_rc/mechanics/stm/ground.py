"""Ground structure del modelo de bielas y tirantes (fase F1, D-184): las barras potenciales entre los nudos de la malla
y los puntos de carga y apoyo, y la matriz de equilibrio B, en mm.

Reglas (He, Gilbert y Song 2019, secciones 3.1 y 3.5; docs/stm/NOTES.md, HGS19):
- todos los pares de nudos cuyo segmento queda dentro del dominio efectivo;
- sin solapes (por omisión), se descarta la barra que contiene otro nudo: entre nudos de la malla, si el mcd de sus
  diferencias de índice es mayor que 1; además, si pasa por un punto extra (carga o apoyo fuera de la malla); con un
  nudo extra, si otro nudo queda sobre ella. Con `overlapping=True` se conservan (costo por nudo, F4a, y MILP, F4c);
- un punto extra a menos de la tolerancia de un nudo de la malla se ajusta a ese nudo (decisión del usuario, plan de F1);
- B (ec. 5–6): la columna de cada barra lleva los cosenos directores, −d/l en su primer nudo y +d/l en el segundo, en
  los `dim` grados de libertad de cada nudo; los grados restringidos quedan sin entradas.

Las coordenadas son tuplas de largo `dim`: 2 con el dominio plano (F1) y 3 con el prisma (F7a, D-198).
"""

import math
from collections.abc import Mapping
from dataclasses import dataclass

from structurelab_rc.mechanics.stm.domain import TOLERANCE_FACTOR, Domain
from structurelab_rc.mechanics.stm.solid import PrismDomain

Coordinates = tuple[float, ...]


@dataclass(frozen=True)
class GroundStructure:
    """Nudos (mm), barras potenciales (pares de índices de nudo) y sus longitudes (mm). `extra_nodes`: el nudo de cada
    punto extra, en el orden dado (el de la malla si se ajustó a él). `overlapping`: si se conservaron las barras
    solapadas (el LP con costo por nudo la exige, F4a, D-188)."""

    dim: int
    nodes: tuple[Coordinates, ...]
    bars: tuple[tuple[int, int], ...]
    lengths: tuple[float, ...]
    extra_nodes: tuple[int, ...] = ()
    overlapping: bool = False


@dataclass(frozen=True)
class SparseMatrix:
    """Matriz dispersa en tripletas (fila, columna, valor) y su forma."""

    rows: tuple[int, ...]
    cols: tuple[int, ...]
    values: tuple[float, ...]
    shape: tuple[int, int]


def _on_segment(point: Coordinates, a: Coordinates, b: Coordinates, tol: float) -> bool:
    """Si el punto está sobre el segmento ab, fuera de sus extremos (a menos de tol de la recta y entre ellos)."""
    d = [q - p for p, q in zip(a, b, strict=True)]
    length2 = sum(c * c for c in d)
    w = [q - p for p, q in zip(a, point, strict=True)]
    t = sum(x * y for x, y in zip(w, d, strict=True)) / length2
    if t * math.sqrt(length2) <= tol or (1 - t) * math.sqrt(length2) <= tol:
        return False
    return math.dist(point, [p + t * c for p, c in zip(a, d, strict=True)]) <= tol


def _contains(domain: Domain | PrismDomain, point: Coordinates, tol: float) -> bool:
    """Si el punto está en el dominio: el plano (F1) toma (x, y); el prisma (F7a), (x, y, z)."""
    if isinstance(domain, PrismDomain):
        return domain.contains_point(point, tol)
    return domain.contains_point((point[0], point[1]), tol)


def _inside(domain: Domain | PrismDomain, a: Coordinates, b: Coordinates, tol: float) -> bool:
    """Si el segmento ab está dentro del dominio, plano o prismático."""
    if isinstance(domain, PrismDomain):
        return domain.contains_segment(a, b, tol)
    return domain.contains_segment((a[0], a[1]), (b[0], b[1]), tol)


def _with_extra(nodes: list[Coordinates], extra_points: tuple[Coordinates, ...], domain: Domain | PrismDomain,
                tol: float) -> tuple[list[int], list[int]]:
    """Agrega los puntos extra a los nudos (o los ajusta al nudo de la malla a menos de tol): (nudo de cada punto, nudos
    agregados)."""
    extra_nodes: list[int] = []
    added: list[int] = []
    for point in extra_points:
        match = next((k for k, node in enumerate(nodes) if math.dist(node, point) <= tol), None)
        if match is None:
            if not _contains(domain, point, tol):
                raise ValueError(f"El punto {tuple(round(c, 6) for c in point)} está fuera del dominio efectivo")
            nodes.append(tuple(point))
            match = len(nodes) - 1
            added.append(match)
        extra_nodes.append(match)
    return extra_nodes, added


def ground_structure(domain: Domain | PrismDomain, spacing: float, extra_points: tuple[Coordinates, ...] = (), overlapping: bool = False,
                     max_length: float | None = None) -> GroundStructure:
    """La ground structure de la malla de `spacing` (separación máxima) más los puntos extra (cargas y apoyos ya
    proyectados), con las barras dentro del dominio, sin solapes salvo `overlapping`, y de longitud ≤ max_length si se
    da (conjunto inicial del member adding, F2)."""
    tol = TOLERANCE_FACTOR * spacing
    grid = domain.grid(spacing)
    nodes: list[Coordinates] = [node.point for node in grid]
    indices = [node.index for node in grid]
    extra_nodes, added = _with_extra(nodes, extra_points, domain, tol)
    grid_count = len(grid)
    simple = domain.convex and not domain.openings
    limit = math.inf if max_length is None else max_length + tol
    bars: list[tuple[int, int]] = []
    lengths: list[float] = []
    for a in range(len(nodes)):
        pa, ia = nodes[a], indices[a] if a < grid_count else None
        for b in range(a + 1, len(nodes)):
            pb = nodes[b]
            if not overlapping:
                if ia is not None and b < grid_count:
                    if math.gcd(*(abs(i - j) for i, j in zip(ia, indices[b], strict=True))) != 1:
                        continue
                    if added and any(_on_segment(nodes[e], pa, pb, tol) for e in added):
                        continue
                elif any(_on_segment(nodes[k], pa, pb, tol) for k in range(len(nodes)) if k not in (a, b)):
                    continue
            length = math.dist(pa, pb)
            if length > limit:
                continue
            if not simple and not _inside(domain, pa, pb, tol):
                continue
            bars.append((a, b))
            lengths.append(length)
    return GroundStructure(len(nodes[0]) if nodes else 2, tuple(nodes), tuple(bars), tuple(lengths), tuple(extra_nodes),
                           overlapping)


def equilibrium_matrix(gs: GroundStructure, restraints: Mapping[int, tuple[bool, ...]]) -> SparseMatrix:
    """B de He, Gilbert y Song (2019), ec. 5–6, genérica en `dim`: forma (dim·n, m); `restraints`: nudo → un booleano por
    eje (True: grado restringido, sin entradas)."""
    dim = gs.dim
    free = (False,) * dim
    rows: list[int] = []
    cols: list[int] = []
    values: list[float] = []
    for col, ((a, b), length) in enumerate(zip(gs.bars, gs.lengths, strict=True)):
        cosines = [(q - p) / length for p, q in zip(gs.nodes[a], gs.nodes[b], strict=True)]
        for node, sign in ((a, -1.0), (b, 1.0)):
            fixed = restraints.get(node, free)
            for axis, cosine in enumerate(cosines):
                if cosine != 0.0 and not fixed[axis]:
                    rows.append(dim * node + axis)
                    cols.append(col)
                    values.append(sign * cosine)
    return SparseMatrix(tuple(rows), tuple(cols), tuple(values), (dim * len(gs.nodes), len(gs.bars)))
