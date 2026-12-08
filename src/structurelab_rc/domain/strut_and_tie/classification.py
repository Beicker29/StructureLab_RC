"""Clasificación de nudos y bielas a partir del layout (fase F5b-1, D-192).

- Nudos, por combinación (decisión 5): con el signo de cada barra en esa combinación, CCC sin tirantes, CCT con uno y
  CTT con dos o más (ACI Tabla 23.9.2; NSR C-A.5.2). Las cargas y reacciones cuentan como compresión, salvo las que
  tiran de una placa (tension_externals).
- Bielas (decisión 3): de borde si su eje forma con un borde del dominio un ángulo ≤ boundary_angle y corre a no más de
  la mitad de su ancho más el recubrimiento (el ancho, el del área de concreto del LP sobre el espesor); interiores las
  demás; las anulaciones del usuario mandan. Solo la de borde sube βs, por eso se marca como automática.
"""

import math
from collections.abc import Collection, Sequence

from structurelab_rc.domain.strut_and_tie.details import StmDetails
from structurelab_rc.mechanics.stm import nodal
from structurelab_rc.mechanics.stm.domain import Domain
from structurelab_rc.mechanics.stm.layout import LayoutResult

BOUNDARY, INTERIOR, TENSION = "boundary", "interior", "tension"
_KINDS = ("CCC", "CCT", "CTT")
_ZERO = 1e-9  # fracción de la mayor fuerza por debajo de la cual una barra no trabaja en esa combinación


def node_kinds(layout: LayoutResult, loads: Sequence[Sequence[float]],
               tension_externals: Collection[tuple[int, int]] = ()) -> tuple[dict[int, str], ...]:
    """La clase de cada nudo que toca un miembro, por combinación: CCC, CCT o CTT según los tirantes que ancla.
    tension_externals: pares (combinación, nudo) cuya carga o reacción tira (cuenta como un tirante)."""
    largest = max((abs(f) for member in layout.members for f in member.forces), default=0.0)
    out = []
    for k in range(len(loads)):
        ties: dict[int, int] = {}
        for member in layout.members:
            for node in member.nodes:
                ties.setdefault(node, 0)
                if member.forces[k] > _ZERO * largest:
                    ties[node] += 1
        for combination, node in tension_externals:
            if combination == k and node in ties:
                ties[node] += 1
        out.append({node: _KINDS[min(count, 2)] for node, count in ties.items()})
    return tuple(out)


def strut_roles(layout: LayoutResult, domain: Domain, details: StmDetails) -> dict[int, tuple[str, bool]]:
    """El papel de cada biela (strut o mixed) y si se asignó automáticamente como de borde: barra → (papel,
    automático)."""
    polygons = (domain.outline, *domain.openings)
    limit = math.radians(details.boundary_angle)
    roles: dict[int, tuple[str, bool]] = {}
    for member in layout.members:
        if member.kind not in {"strut", "mixed"}:
            continue
        if member.bar in details.roles:
            roles[member.bar] = (details.roles[member.bar], False)
            continue
        area = member.concrete_area if member.concrete_area is not None else member.area or 0.0
        width = area / details.thickness
        a, b = (tuple(layout.nodes[node][:2]) for node in member.nodes)
        offset = nodal.boundary_offset((a[0], a[1]), (b[0], b[1]), polygons, limit)
        boundary = offset is not None and offset <= width / 2 + details.cover
        roles[member.bar] = (BOUNDARY, True) if boundary else (INTERIOR, False)
    return roles
