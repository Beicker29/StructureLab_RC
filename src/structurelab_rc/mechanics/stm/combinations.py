"""Varias combinaciones del modelo de bielas y tirantes: la base de las combinaciones y MOST como comparación (fase F3,
D-187).

- RREF de Ψ (Xia, Langelaar y Hendriks 2022, ec. 7): sus filas no nulas son la base Ψr, con los vectores base
  B = Ψr·L (ec. 11), y Ψ′ (ec. 8, C = Ψ′·B) tiene en su columna j la columna de Ψ en el pivote j. Exacta, en fracciones.
- MOST con la ground structure (comparación, no el modo por omisión, D-187): un LP de una carga por vector base; la
  combinación i se arma por superposición, q_i = Σ_j ψ′_ij·q_j, que equilibra C_i porque cada q_j equilibra B_j. El
  modelo compuesto toma por barra a_t = máx_i(q_i)⁺/σt y a_c = máx_i(q_i)⁻/σc (superposición exacta, no la suma de
  áreas). Es una cota superior del LP conjunto, que es el óptimo para las combinaciones declaradas; cada Φ(B_j), en
  cambio, vale para cualquier magnitud y sentido de su vector base, así que MOST cubre cualquier combinación lineal de
  las bases.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from fractions import Fraction

from structurelab_rc.mechanics.stm.ground import GroundStructure
from structurelab_rc.mechanics.stm.layout import TWO_AREAS, LayoutOptions, LayoutResult, optimize_layout
from structurelab_rc.mechanics.stm.loads import combine


@dataclass(frozen=True)
class LoadBasis:
    """base: Ψr (m × k), B = Ψr·L; pivots: la columna pivote de cada fila; relation: Ψ′ (n × m), C = Ψ′·B."""

    base: tuple[tuple[float, ...], ...]
    pivots: tuple[int, ...]
    relation: tuple[tuple[float, ...], ...]


@dataclass(frozen=True)
class MostResult:
    """Volumen y volumen de acero del modelo compuesto (two_areas) y el LP de cada vector base."""

    volume: float
    steel_volume: float
    base_results: tuple[LayoutResult, ...]


def rref(psi: Sequence[Sequence[float]]) -> tuple[list[list[Fraction]], list[int]]:
    """Forma escalonada reducida por filas de Ψ, exacta (Gauss-Jordan en fracciones; ec. 7 de X22): (filas no nulas,
    columna pivote de cada una)."""
    a = [[Fraction(v).limit_denominator() for v in row] for row in psi]
    pivots: list[int] = []
    r = 0
    for c in range(len(a[0]) if a else 0):
        pivot = next((i for i in range(r, len(a)) if a[i][c] != 0), None)
        if pivot is None:
            continue
        a[r], a[pivot] = a[pivot], a[r]
        a[r] = [v / a[r][c] for v in a[r]]
        for i in range(len(a)):
            if i != r and a[i][c] != 0:
                a[i] = [x - a[i][c] * y for x, y in zip(a[i], a[r], strict=True)]
        pivots.append(c)
        r += 1
        if r == len(a):
            break
    return a[:r], pivots


def load_basis(psi: Sequence[Sequence[float]]) -> LoadBasis:
    """La base de las combinaciones (X22, ec. 7, 8 y 11): Ψr, sus pivotes y Ψ′ con Ψ′·Ψr = Ψ."""
    base, pivots = rref(psi)
    relation = tuple(tuple(float(row[p]) for p in pivots) for row in psi)
    return LoadBasis(tuple(tuple(float(v) for v in row) for row in base), tuple(pivots), relation)


def most_superposition(gs: GroundStructure, restraints: Mapping[int, tuple[bool, ...]], base_loads: Sequence[Sequence[float]],
                       psi: Sequence[Sequence[float]], options: LayoutOptions) -> MostResult:
    """MOST con la ground structure (comparación, D-187): un LP de una carga (two_areas) por vector base B_j = Σ ψr_jl·L_l
    y el modelo compuesto por superposición exacta de sus fuerzas en cada combinación declarada."""
    if options.formulation != TWO_AREAS:
        raise ValueError("MOST se compara con la formulación two_areas")
    basis = load_basis(psi)
    vectors = combine(base_loads, basis.base)
    results = tuple(optimize_layout(gs, restraints, [vector], options) for vector in vectors)
    for result in results:
        if result.status != "optimal":
            raise ValueError(f"El LP de un vector base no tiene óptimo: {result.status}")
    steel = concrete = 0.0
    for i, length in enumerate(gs.lengths):
        forces = [sum(factor * result.forces[0][i] for factor, result in zip(row, results, strict=True)) for row in basis.relation]
        steel += length * max(0.0, *forces) / options.sigma_t
        concrete += length * max(0.0, *(-q for q in forces)) / options.sigma_c
    return MostResult(steel + concrete, steel, results)
