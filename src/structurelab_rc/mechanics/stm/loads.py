"""Cargas y apoyos del modelo de bielas y tirantes sobre los nudos de la ground structure (fase F2, D-186).

- Puntuales: el punto se proyecta con project_point (F1) y entra como punto extra de ground_structure; su nudo es el de
  extra_nodes.
- En tramos (decisión 8 de D-184): los dos extremos, ya proyectados, entran como puntos extra; los nudos sobre el tramo
  (a menos de la tolerancia de F1) reciben la carga. En F2 solo carga uniforme: cada nudo toma la carga total por su
  longitud tributaria, la mitad de la distancia real a cada vecino sobre el tramo (decisión del usuario, D-186). Es la
  regla del trapecio: las nodales suman la total y conservan su centroide.
- Apoyo en tramo: restringe todos sus nudos en los ejes declarados; la reacción se reporta por nudo (en F5, el nudo de
  apoyo se revisa con la reacción total y el ancho de placa).

Fuerzas nodales: un vector de dim·n por combinación, ya mayoradas (f_k = Σ ψ·L_j).
"""

import math
from collections.abc import Mapping, Sequence

Coordinates = tuple[float, ...]


def nodal_forces(count: int, dim: int, forces: Mapping[int, Sequence[float]]) -> tuple[float, ...]:
    """El vector f de dim·count componentes con las fuerzas dadas por nudo (nudo → una componente por eje)."""
    vector = [0.0] * (dim * count)
    for node, force in forces.items():
        for axis, value in enumerate(force):
            vector[dim * node + axis] += value
    return tuple(vector)


def nodes_on_segment(nodes: Sequence[Coordinates], a: Coordinates, b: Coordinates, tol: float) -> list[int]:
    """Los nudos sobre el segmento ab, extremos incluidos (a menos de tol de la recta y entre a y b), ordenados de a a b."""
    d = [q - p for p, q in zip(a, b, strict=True)]
    length = math.hypot(*d)
    found: list[tuple[float, int]] = []
    for k, node in enumerate(nodes):
        w = [q - p for p, q in zip(a, node, strict=True)]
        t = sum(x * y for x, y in zip(w, d, strict=True)) / length
        if -tol <= t <= length + tol and math.dist(node, [p + t * c / length for p, c in zip(a, d, strict=True)]) <= tol:
            found.append((t, k))
    return [k for _, k in sorted(found)]


def uniform_load(nodes: Sequence[Coordinates], a: Coordinates, b: Coordinates, total: Sequence[float],
                 tol: float) -> dict[int, tuple[float, ...]]:
    """Carga uniforme de resultante `total` sobre el tramo ab, repartida en sus nudos por longitud tributaria real (la
    mitad de la distancia a cada vecino sobre el tramo). Los extremos deben ser nudos (puntos extra de la ground
    structure)."""
    on = nodes_on_segment(nodes, a, b, tol)
    if len(on) <= 1 or math.dist(nodes[on[0]], a) > tol or math.dist(nodes[on[-1]], b) > tol:
        raise ValueError("Los extremos del tramo cargado deben ser nudos de la ground structure")
    length = math.dist(a, b)
    gaps = [math.dist(nodes[i], nodes[j]) for i, j in zip(on, on[1:], strict=False)]
    tributary = [((gaps[k - 1] if k > 0 else 0.0) + (gaps[k] if k < len(gaps) else 0.0)) / 2 for k in range(len(on))]
    return {node: tuple(value * share / length for value in total) for node, share in zip(on, tributary, strict=True)}


def segment_restraints(nodes: Sequence[Coordinates], a: Coordinates, b: Coordinates, axes: tuple[bool, ...],
                       tol: float) -> dict[int, tuple[bool, ...]]:
    """Las restricciones de un apoyo en el tramo ab: todos sus nudos, en los ejes declarados (True: restringido)."""
    return dict.fromkeys(nodes_on_segment(nodes, a, b, tol), axes)


def combine(base_loads: Sequence[Sequence[float]], psi: Sequence[Sequence[float]]) -> tuple[tuple[float, ...], ...]:
    """Las combinaciones C_i = Σ_j ψ_ij·L_j (Xia, Langelaar y Hendriks 2022, ec. 1–2 y 6, C = Ψ·L) de las cargas base
    L_j (vectores nodales de dim·n) con la matriz Ψ (una fila por combinación, una columna por carga base; D-187)."""
    sizes = {len(load) for load in base_loads}
    if len(sizes) > 1:
        raise ValueError("Las cargas base deben tener el mismo número de componentes")
    if any(len(row) != len(base_loads) for row in psi):
        raise ValueError(f"Cada fila de Ψ debe tener un factor por carga base ({len(base_loads)})")
    size = sizes.pop() if sizes else 0
    return tuple(tuple(sum(factor * load[d] for factor, load in zip(row, base_loads, strict=True)) for d in range(size))
                 for row in psi)
