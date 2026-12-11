"""Dominio sólido del modelo de bielas y tirantes en 3D (fase F7a, D-198): un prisma, su malla de nudos y las cargas y
apoyos en área, en mm.

- Prisma: un polígono en planta (con aberturas que atraviesan toda la altura), extruido entre z0 y z1. Cubre los
  cabezales y los elementos de planta en L. Tiene la misma interfaz que el dominio plano de F1 (contains_point,
  contains_segment, convex, openings, grid), así que la ground structure y el LP lo usan sin cambios.
- Un segmento está dentro del prisma si sus dos extremos están entre z0 y z1 (un intervalo convexo) y su proyección en
  planta está dentro del polígono: las aberturas son pasantes y verticales, así que la proyección decide.
- Dominio efectivo: la planta retranqueada `cover` como en F1 (D-185) y las caras z0 y z1 corridas `cover` hacia adentro.
- Malla: la de la planta (F1) por los niveles de z, con la misma separación máxima ajustada al alto (n = ⌈H/s⌉), así que
  las caras del dominio efectivo caen en niveles de la malla.
- Áreas: un rectángulo o un círculo sobre un nivel horizontal (la columna sobre la cara superior, la cabeza de un pilote
  en la inferior). Sus nudos reciben la carga por partes iguales o quedan restringidos en los ejes dados; la reacción
  total del área se verifica en F7b.
"""

import math
from collections.abc import Sequence
from dataclasses import dataclass

from structurelab_rc.mechanics.stm.domain import TOLERANCE_FACTOR, Domain, GridNode, effective_domain, grid_nodes

Coordinates = tuple[float, ...]
RECTANGLE, CIRCLE = "rectangle", "circle"


@dataclass(frozen=True)
class PrismDomain:
    """El prisma: la planta (un dominio plano de F1, con sus aberturas) entre z0 y z1 (mm)."""

    plan: Domain
    z0: float
    z1: float

    @property
    def convex(self) -> bool:
        return self.plan.convex

    @property
    def openings(self) -> tuple[tuple[tuple[float, float], ...], ...]:
        return self.plan.openings

    @property
    def outline(self) -> tuple[tuple[float, float], ...]:
        return self.plan.outline

    def contains_point(self, point: Sequence[float], tol: float) -> bool:
        """Dentro del prisma o sobre su borde (z entre z0 y z1 y la planta como en F1)."""
        return self.z0 - tol <= point[2] <= self.z1 + tol and self.plan.contains_point((point[0], point[1]), tol)

    def contains_segment(self, a: Sequence[float], b: Sequence[float], tol: float) -> bool:
        """El segmento entero dentro del prisma: extremos entre z0 y z1 y la proyección en planta dentro del polígono."""
        if not all(self.z0 - tol <= p[2] <= self.z1 + tol for p in (a, b)):
            return False
        if not all(self.plan.contains_point((p[0], p[1]), tol) for p in (a, b)):
            return False
        if math.hypot(b[0] - a[0], b[1] - a[1]) <= tol:
            return True
        return self.plan.contains_segment((a[0], a[1]), (b[0], b[1]), tol)

    def grid(self, spacing: float) -> tuple[GridNode, ...]:
        """La malla de la planta (F1) por los niveles de z ajustados al alto: índices (i, j, k) y puntos (x, y, z)."""
        plan = grid_nodes(self.plan, spacing)
        count = max(1, math.ceil((self.z1 - self.z0) / spacing - TOLERANCE_FACTOR))
        levels = [self.z0 + k * (self.z1 - self.z0) / count for k in range(count)] + [self.z1]
        return tuple(GridNode((*node.index, k), (*node.point, z)) for k, z in enumerate(levels) for node in plan)


def prism(outline: Sequence[tuple[float, float]], openings: Sequence[Sequence[tuple[float, float]]], z0: float,
          z1: float) -> PrismDomain:
    """El prisma sin retranqueo (contorno y aberturas en planta, en mm)."""
    return effective_prism(outline, openings, z0, z1, 0.0)


def effective_prism(outline: Sequence[tuple[float, float]], openings: Sequence[Sequence[tuple[float, float]]], z0: float,
                    z1: float, cover: float) -> PrismDomain:
    """El dominio efectivo del prisma: la planta retranqueada `cover` (F1, D-185) y las caras z0 y z1 corridas `cover`
    hacia adentro. ValueError si el recubrimiento degenera el alto o la planta."""
    if z1 - z0 <= 2 * cover:
        raise ValueError(f"El recubrimiento de {cover:g} mm degenera el alto del elemento ({z1 - z0:g} mm)")
    plan = effective_domain(tuple(outline), tuple(tuple(o) for o in openings), cover)
    return PrismDomain(plan, z0 + cover, z1 - cover)


def area_nodes(nodes: Sequence[Coordinates], center: Sequence[float], size: tuple[float, float], shape: str,
               tol: float) -> list[int]:
    """Los nudos del área: en el nivel de center (a menos de tol en z) y dentro del rectángulo de lados size (centrado) o
    del círculo de diámetro size[0]; ValueError con una forma desconocida."""
    if shape not in {RECTANGLE, CIRCLE}:
        raise ValueError(f"Forma de área desconocida: {shape} (rectangle o circle)")
    cx, cy, cz = center
    out = []
    for k, node in enumerate(nodes):
        if abs(node[2] - cz) > tol:
            continue
        dx, dy = node[0] - cx, node[1] - cy
        inside = (abs(dx) <= size[0] / 2 + tol and abs(dy) <= size[1] / 2 + tol) if shape == RECTANGLE \
            else math.hypot(dx, dy) <= size[0] / 2 + tol
        if inside:
            out.append(k)
    return out


def area_load(nodes: Sequence[int], total: Sequence[float]) -> dict[int, tuple[float, ...]]:
    """La carga total del área repartida por partes iguales entre sus nudos (las fuerzas nodales suman la total)."""
    if not nodes:
        raise ValueError("El área cargada no contiene nudos de la malla")
    return {node: tuple(value / len(nodes) for value in total) for node in nodes}


def area_restraints(nodes: Sequence[int], axes: tuple[bool, ...]) -> dict[int, tuple[bool, ...]]:
    """Las restricciones de un apoyo en área: todos sus nudos, en los ejes dados (True: restringido)."""
    return dict.fromkeys(nodes, axes)
