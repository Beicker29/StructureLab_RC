"""Barras para un acero requerido (v3 Fase 3A, D-107): pieza neutra del diseño, sin fórmulas propias, que comparten el
diseño de la zapata aislada (D-069), el de la combinada y, más adelante, el de las vigas.

Para cada designación, el As requerido sale de `domain/flexure_strength.required_area` (el del perfil, con φ y el
bloque de Whitney) y se lleva al mínimo que pida quien diseña; las barras se reparten en el ancho útil (ancho menos los
recubrimientos y una barra) a una separación múltiplo del paso, sin pasar de la máxima. Las opciones van de menor a
mayor peso; la verificación decide cuál cumple.
"""

import math
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Any

from structurelab_rc.codes.registry import Profile
from structurelab_rc.domain.flexure_strength import RectangularSection, required_area
from structurelab_rc.model.catalog import RebarSpec
from structurelab_rc.model.project import Materials

_BAND_TRIES = 4  # separaciones que se prueban por designación en la base con franja central (D-059, D-178)


@dataclass(frozen=True)
class Spread:
    """Cómo se reparten las barras en una dirección: ancho (mm) y espesor (mm) de la sección, recubrimiento lateral (mm),
    paso de la separación (mm) y separación máxima (mm)."""

    width: float
    h: float
    cover: float
    step: float
    max_spacing: float


def bar_count(spread: Spread, diameter: float, spacing: float) -> int:
    """Barras a la separación dada en el ancho útil (las de los extremos al recubrimiento)."""
    return math.floor((spread.width - 2 * spread.cover - diameter) / spacing + 1e-6) + 1


def bar_options(
    given: tuple[Profile, Materials, Sequence[RebarSpec]], spread: Spread, depth_of: Callable[[float], float],
    demand: tuple[float, float], limit: int | None = None,
) -> list[tuple[float, dict[str, Any]]]:
    """Opciones de barras (designación y separación) con su peso por metro de barra en todo el ancho (kg/m), ordenadas
    por peso: para cada designación de given, la separación que da max(As requerido, As mínimo) y las menores, hasta que
    la luz libre no pase de un paso. demand es (Mu en N·mm, As mínimo en mm²); depth_of da la altura efectiva con el
    diámetro de la barra. Una designación cuya altura no alcanza el momento con ninguna cuantía se omite. limit es el
    máximo de opciones por designación (D-178): las de mayor separación, que son las más livianas de esa designación. Así
    ninguna designación queda fuera de esta lista y las limit más baratas del total son las mismas que sin límite (quien
    llama puede recortar después la lista total, como las búsquedas con [:_MAT_TRIES])."""
    profile, materials, specs = given
    moment, min_area = demand
    options: list[tuple[float, dict[str, Any]]] = []
    for spec in specs:
        needed = required_area(profile, materials, RectangularSection(spread.width, spread.h), depth_of(spec.diameter_mm), moment)
        if needed is None:  # ninguna cuantía alcanza el momento con esta altura
            continue
        count = max(math.ceil(max(needed, min_area) / spec.area_mm2), 2)
        usable = spread.width - 2 * spread.cover - spec.diameter_mm
        spacing = min(math.floor(usable / (count - 1) / spread.step) * spread.step, spread.max_spacing)
        taken = 0
        while spacing > spec.diameter_mm + spread.step / 2 and (limit is None or taken < limit):
            options.append((bar_count(spread, spec.diameter_mm, spacing) * spec.mass_kg_m,
                            {"designation": spec.designation, "spacing": spacing}))
            spacing -= spread.step
            taken += 1
    return sorted(options, key=lambda option: option[0])


def band_options(
    given: tuple[Profile, Materials, Sequence[RebarSpec]], spread: Spread, depth_of: Callable[[float], float],
    demand: tuple[float, float], band: tuple[float, float],
) -> list[tuple[float, dict[str, Any]]]:
    """Opciones de barras de la dirección corta de una base rectangular con franja central (D-059): band es (ancho de la
    franja, fracción γs que va en ella). Para cada designación, el As total (como en bar_options) se reparte γs·As en la
    franja (band_spacing) y el resto fuera (spacing), con la separación mayor que cabe y las menores de la franja hasta
    cuatro pasos; ordenadas por peso por metro de barra. Si fuera de la franja no cabe ninguna barra, las barras van
    uniformes (D-142), con hasta cuatro opciones por designación (D-178); si cabe alguna pero no a una separación útil,
    la designación se omite."""
    profile, materials, specs = given
    moment, min_area = demand
    width, gamma = band
    options: list[tuple[float, dict[str, Any]]] = []
    for spec in specs:
        needed = required_area(profile, materials, RectangularSection(spread.width, spread.h), depth_of(spec.diameter_mm), moment)
        if needed is None:
            continue
        total = max(needed, min_area)
        zone = (spread.width - width) / 2 - spread.cover - spec.diameter_mm / 2  # ancho útil a cada lado de la franja
        if zone <= 0:  # no cabe ninguna barra fuera de la franja: reparto uniforme (D-142)
            options += bar_options((profile, materials, [spec]), spread, depth_of, demand, limit=_BAND_TRIES)
            continue
        side = max(math.ceil((1 - gamma) * total / spec.area_mm2 / 2), 1)
        outside = min(math.floor(zone / side / spread.step) * spread.step, spread.max_spacing)
        if outside <= spec.diameter_mm + spread.step / 2:
            continue
        inner = max(math.ceil(gamma * total / spec.area_mm2), 2)
        spacing = min(math.floor(width / inner / spread.step) * spread.step, spread.max_spacing)
        for _ in range(_BAND_TRIES):
            if spacing <= spec.diameter_mm + spread.step / 2:
                break
            count = math.floor(width / spacing + 1e-6) + 1 + 2 * math.floor(zone / outside + 1e-6)
            options.append((count * spec.mass_kg_m, {"designation": spec.designation, "spacing": outside, "band_spacing": spacing}))
            spacing -= spread.step
    return sorted(options, key=lambda option: option[0])
