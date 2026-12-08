"""Tensiones del LP de bielas y tirantes y área de los tirantes según el perfil normativo (fase F5a, D-191).

- σt = φ·mín(fy, límite) y σc = φ·fce, con fce la resistencia efectiva de la biela de la categoría declarada (por
  omisión, la del perfil: biela interior con refuerzo distribuido, βs = 0.75, [M-3]) y βc = 1.0 en el LP (los nudos de
  apoyo no se conocen antes del layout; βc > 1 entra en F5b). φ, βs, βc, fce y fy de diseño quedan en el resultado
  para la memoria: los φ se leen de allí, nunca como literal.
- Tirantes: por miembro que trabaja a tracción (tie o mixed), la mayor tracción entre combinaciones (Fut, la que
  manda) y Ats,req = Fut/(φ·fy) (ACI 23.3.1(b) y 23.7.2; NSR C-A.2.6 y C-A.4.1). Con σt = φ·fy coincide con el área
  de acero del LP.
- single_area solo valida contra lo publicado (D-187): F5 la rechaza con BLOCKED. El concreto liviano (λ no
  implementado, D-028) también da BLOCKED (D-192).
"""

import math
from dataclasses import dataclass, field

from structurelab_rc.codes.registry import Profile
from structurelab_rc.domain.check import Check, check_from_errors
from structurelab_rc.domain.shear_strength import concrete_type_lambda
from structurelab_rc.domain.status import Status
from structurelab_rc.errors import StructuredError, blocked
from structurelab_rc.mechanics.stm.layout import SINGLE_AREA, LayoutResult

TIES = "Tirantes"


@dataclass(frozen=True)
class LpStresses:
    """Las tensiones límite del LP (MPa) y los datos de su cálculo: estado (PASS, o BLOCKED o INCOMPLETE con errores),
    σt, σc, φ, βs, βc, fce, fy de diseño, la categoría de biela y los numerales del perfil."""

    status: Status
    sigma_t: float
    sigma_c: float
    phi: float
    beta_s: float
    beta_c: float
    fce: float
    fy: float
    category: str
    clauses: dict[str, str] = field(default_factory=dict)
    errors: tuple[StructuredError, ...] = ()


@dataclass(frozen=True)
class TieDemand:
    """Un tirante: la barra, la mayor tracción entre combinaciones (N), la combinación que manda y el área requerida (mm²)."""

    bar: int
    force: float
    combination: int
    area: float


@dataclass(frozen=True)
class TieRequirements:
    """El Check «Tirantes» y las áreas requeridas (vacías si el Check no pasa)."""

    check: Check
    ties: tuple[TieDemand, ...] = ()


def _failed(status: Status, category: str, clauses: dict[str, str], error: StructuredError) -> LpStresses:
    nan = math.nan
    return LpStresses(status, nan, nan, nan, nan, nan, nan, nan, category, clauses, (error,))


def lp_stresses(profile: Profile, fc: float, fy: float, category: str | None = None,  # noqa: PLR0913, PLR0917
                concrete: str = "normalweight", beta_c: float = 1.0) -> LpStresses:
    """σt y σc del LP con el perfil dado ([M-3], D-191): f'c y fy en MPa; category en el vocabulario del perfil (None: la
    de omisión del perfil); concrete para λ (C.8.6.1 en NSR; la tabla de ACI no lo usa); beta_c del LP (1.0)."""
    code = profile.strut_and_tie
    chosen = category or code.default_strut_category()
    clauses = code.clauses()
    lam = concrete_type_lambda(profile, concrete)
    if isinstance(lam, StructuredError):  # lo no implementado es BLOCKED (D-192)
        return _failed(Status.BLOCKED, chosen, clauses, lam)
    beta_s = code.strut_coefficient(chosen, lam)
    if beta_s is None:
        return _failed(Status.BLOCKED, chosen, clauses,
                       blocked(f"La categoría de biela «{chosen}» no existe en {profile.id}", category=chosen))
    phi = code.strength_reduction()
    fce = code.strut_effective_strength(fc, beta_s, beta_c)
    fy_design = min(fy, code.tie_yield_limit())
    return LpStresses(Status.PASS, phi * fy_design, phi * fce, phi, beta_s, beta_c, fce, fy_design, chosen, clauses)


def tie_requirements(layout: LayoutResult, stresses: LpStresses) -> TieRequirements:
    """El área requerida de cada tirante del layout y el Check «Tirantes»: BLOCKED con single_area (D-187) y el estado de
    las tensiones si no pasaron."""
    clause = stresses.clauses.get("tie_strength", "")
    if layout.formulation == SINGLE_AREA:
        error = blocked("single_area solo valida contra lo publicado; el diseño usa two_areas (D-187)")
        return TieRequirements(Check(TIES, Status.BLOCKED, (error,), clause=clause))
    if stresses.status != Status.PASS:
        return TieRequirements(Check(TIES, stresses.status, stresses.errors, clause=clause))
    ties = []
    for member in layout.members:
        if member.tension_combination is None:
            continue
        force = member.forces[member.tension_combination]
        ties.append(TieDemand(member.bar, force, member.tension_combination, force / (stresses.phi * stresses.fy)))
    check = check_from_errors(TIES, ())
    values = tuple((f"Ats barra {tie.bar}", tie.area) for tie in ties)
    return TieRequirements(Check(TIES, check.status, clause=clause, unit="mm²", values=values,
                                 note=f"φ = {stresses.phi:g}, fy = {stresses.fy:g} MPa"), tuple(ties))
