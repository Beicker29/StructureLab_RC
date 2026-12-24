"""Resistencia a flexión común a todos los elementos (vigas, zapatas y los que vengan): una sola fuente de verdad.

El equilibrio y la compatibilidad son de `mechanics`; aquí se toman del perfil los valores que mechanics recibe como
números (εcu, 0.85, β1, Es), el factor φ según εt y la εt mínima. Cada elemento solo elige la sección, las capas y el
numeral que cita.
"""

from dataclasses import dataclass
from functools import cache

from structurelab_rc.codes.registry import Profile
from structurelab_rc.domain.check import Check
from structurelab_rc.domain.status import Status
from structurelab_rc.errors import StructuredError, invalid_input
from structurelab_rc.mechanics.flexure import CompressionStrip, FlexureState, SteelLayer, cracked_steel_stress, flexure_state
from structurelab_rc.mechanics.materials import ConcreteBlock, SteelModel
from structurelab_rc.mechanics.roots import find_root
from structurelab_rc.model.project import Materials

_RELATIVE_TOLERANCE = 1e-10


@dataclass(frozen=True)
class RectangularSection:
    """Sección rectangular de ancho width y altura height, en mm."""

    width: float
    height: float


@dataclass(frozen=True)
class MomentStrength:
    """Estado nominal, φ y φMn de una sección; momentos en N·mm."""

    state: FlexureState
    phi: float

    @property
    def nominal(self) -> float:
        return self.state.nominal_moment

    @property
    def design(self) -> float:
        return self.phi * self.state.nominal_moment


def material_models(profile: Profile, materials: Materials) -> tuple[ConcreteBlock, SteelModel] | StructuredError:
    assumptions = profile.strength_assumptions
    beta1 = assumptions.beta1(materials.fc)
    if beta1 is None:
        return invalid_input(f"{profile.id} no define beta1 para fc = {materials.fc} MPa")
    concrete = ConcreteBlock(materials.fc, assumptions.stress_block_factor(), beta1, assumptions.max_concrete_strain())
    return concrete, SteelModel(materials.fy, assumptions.steel_modulus())


def yield_strain(profile: Profile, materials: Materials) -> float:
    return profile.flexure.yield_strain(materials.fy, profile.strength_assumptions.steel_modulus())


def flexure_phi(profile: Profile, materials: Materials, extreme_strain: float) -> float:
    return profile.flexure.strength_reduction_moment(extreme_strain, yield_strain(profile, materials))


def service_steel_stress(profile: Profile, fc: float, moment: float,
                         section: tuple[tuple[CompressionStrip, ...], tuple[SteelLayer, ...]]) -> float:
    """fs de servicio de la capa más alejada de la cara comprimida (sección fisurada elástica) con n = Es/Ec del perfil;
    section = (franjas, capas) desde la cara comprimida. El momento, en valor absoluto."""
    assumptions = profile.strength_assumptions
    strips, layers = section
    return cracked_steel_stress(abs(moment), strips, layers, assumptions.steel_modulus() / assumptions.concrete_modulus(fc))


@dataclass(frozen=True)
class CrackLimit:
    """La separación máxima por control de agrietamiento y el fs con que sale: fs calculado si da la mayor separación;
    None si la da fs = 2/3·fy."""

    spacing: float
    fs: float | None

    @property
    def note(self) -> str:
        return "fs de servicio calculado (seccion fisurada elastica)" if self.fs is not None else "fs = 2/3 fy"


def crack_limit(profile: Profile, fy: float, cc: float, fs: float | None) -> CrackLimit:
    """La mayor de las dos separaciones que permite el perfil (ACI 24.3.2.1; NSR-10 C.10.6.4): con el fs calculado con el
    momento sin mayorar y con fs = 2/3·fy (decisión del usuario, D-174). Sin fs calculado, la de 2/3·fy."""
    estimated = profile.flexure.crack_control_spacing(fy, cc)
    if fs is None:
        return CrackLimit(estimated, None)
    computed = profile.flexure.crack_control_spacing(fy, cc, fs)
    return CrackLimit(computed, fs) if computed > estimated else CrackLimit(estimated, None)


def rectangular_strength(
    profile: Profile, materials: Materials, section: RectangularSection, layers: tuple[SteelLayer, ...]
) -> MomentStrength | StructuredError:
    """Sección rectangular sin carga axial; las capas se miden desde la cara comprimida. Una capa que no queda dentro de la sección
    (más franjas apiladas de las que caben en el cabezal, D-216) no da resistencia: error, que la verificación reporta como FAIL."""
    if (depth := min(layer.depth for layer in layers)) <= 0:
        return invalid_input(f"Las barras no caben en el espesor: su centroide queda a {section.height - depth:.0f} mm de la cara y "
                             f"h = {section.height:.0f} mm")
    models = material_models(profile, materials)
    if isinstance(models, StructuredError):
        return models
    state = flexure_state((CompressionStrip(section.width, 0.0, section.height),), layers, *models)
    return MomentStrength(state, flexure_phi(profile, materials, state.extreme_strain))


@cache
def required_area(profile: Profile, materials: Materials, section: RectangularSection, depth: float, moment: float) -> float | None:
    """Área de una capa a la profundidad depth con φMn = moment, por Brent (D-124); None si ninguna cuantía la alcanza.

    Memoizada: el diseño la pide muchas veces con los mismos datos. Se detiene con tolerancia relativa.
    """
    if moment <= 0:
        return 0.0
    if depth <= 0:
        return None
    low, high = 0.0, section.width * depth  # cuantía 100 %: cota superior holgada

    def design(area: float) -> float:
        result = rectangular_strength(profile, materials, section, (SteelLayer(depth, area),))
        return result.design if isinstance(result, MomentStrength) else 0.0

    top = design(high)
    if top < moment:
        return None
    # Sin acero φMn = 0: el valor en el extremo inferior se conoce y no se evalúa (la sección sin acero no tiene equilibrio).
    return find_root(lambda area: design(area) - moment, (low, high), (-moment, top - moment),
                     lambda area: _RELATIVE_TOLERANCE * abs(area))


def net_tensile_strain_check(name: str, clause: str, profile: Profile, materials: Materials, strain: float | None) -> Check:
    """εt en el estado nominal frente a la εt mínima del perfil; strain None si no hay momento en esa dirección."""
    if strain is None:
        return Check(name, Status.PASS, clause=clause, note="Sin momento en esta direccion")
    minimum = profile.flexure.min_net_tensile_strain(yield_strain(profile, materials))
    return Check(name, Status.PASS if strain >= minimum else Status.FAIL, clause=clause, demand=minimum, capacity=strain)
