"""Cadenas de tirantes (fase F6c, D-196): los tramos de tirante colineales que comparten un nudo forman una sola barra
continua. Decisión del usuario: la selección de las barras se hace por cadena y el anclaje se revisa solo en los extremos
de la cadena; dos tramos son colineales si su desvío (180° menos el ángulo entre ellos en el nudo) no pasa de
reinforcement.chain_angle (5° por omisión: la GO deja cordones con desvíos de 1–2°).

En cada nudo, los pares de tramos se emparejan del menor desvío al mayor, cada tramo con uno solo por nudo. Geometría
pura del layout: sin φ ni numerales."""

import math
from collections.abc import Sequence

from structurelab_rc.domain.strut_and_tie.details import TieChain
from structurelab_rc.mechanics.stm.layout import LayoutResult

_SLACK = 1e-9  # grados: holgura de la tolerancia


def _direction(layout: LayoutResult, nodes: tuple[int, int], node: int) -> tuple[float, float]:
    """Dirección unitaria del tramo desde node hacia su otro extremo."""
    other = nodes[1] if nodes[0] == node else nodes[0]
    (x0, y0), (x1, y1) = layout.nodes[node][:2], layout.nodes[other][:2]
    length = math.hypot(x1 - x0, y1 - y0) or 1.0
    return (x1 - x0) / length, (y1 - y0) / length


def _deviation(first: tuple[float, float], second: tuple[float, float]) -> float:
    """Desvío en grados entre dos tramos que salen del mismo nudo: 0 si siguen en línea recta."""
    cosine = max(-1.0, min(1.0, first[0] * second[0] + first[1] * second[1]))
    return 180.0 - math.degrees(math.acos(cosine))


def _links(layout: LayoutResult, ends: dict[int, tuple[int, int]], max_angle: float) -> dict[tuple[int, int], tuple[int, float]]:
    """(barra, nudo) → (barra con la que sigue en línea por ese nudo, desvío)."""
    at: dict[int, list[int]] = {}
    for bar, nodes in ends.items():
        for node in nodes:
            at.setdefault(node, []).append(bar)
    links: dict[tuple[int, int], tuple[int, float]] = {}
    for node, bars in sorted(at.items()):
        candidates = sorted((_deviation(_direction(layout, ends[a], node), _direction(layout, ends[b], node)), a, b)
                            for i, a in enumerate(bars) for b in bars[i + 1:])
        used: set[int] = set()
        for deviation, a, b in candidates:
            if deviation <= max_angle + _SLACK and a not in used and b not in used:
                used |= {a, b}
                links[a, node] = (b, deviation)
                links[b, node] = (a, deviation)
    return links


def tie_chains(layout: LayoutResult, bars: Sequence[int], max_angle: float) -> tuple[TieChain, ...]:
    """Las cadenas de los tirantes bars (barras del layout) con el desvío máximo max_angle (grados), D-196. Cada cadena va
    de un extremo al otro, empezando por el nudo de menor (x, y); en orden de su menor barra."""
    wanted = set(bars)
    ends = {member.bar: member.nodes for member in layout.members if member.bar in wanted}
    links = _links(layout, ends, max_angle)
    seen: set[int] = set()
    chains: list[TieChain] = []
    for bar in sorted(ends):
        if bar in seen:
            continue
        current, node = bar, ends[bar][0]  # hacia un extremo
        for _ in range(len(ends)):
            partner = links.get((current, node))
            if partner is None or partner[0] == bar:
                break
            current = partner[0]
            node = ends[current][1] if ends[current][0] == node else ends[current][0]
        order, nodes, deviations = [current], [node], []
        node = ends[current][1] if ends[current][0] == node else ends[current][0]
        nodes.append(node)
        while (current, node) in links and links[current, node][0] not in order:
            current, deviation = links[current, node]
            deviations.append(deviation)
            order.append(current)
            node = ends[current][1] if ends[current][0] == node else ends[current][0]
            nodes.append(node)
        if tuple(layout.nodes[nodes[-1]][:2]) < tuple(layout.nodes[nodes[0]][:2]):
            order.reverse()
            nodes.reverse()
        seen.update(order)
        chains.append(TieChain(tuple(order), tuple(nodes), max(deviations, default=0.0)))
    return tuple(sorted(chains, key=lambda chain: min(chain.bars)))
