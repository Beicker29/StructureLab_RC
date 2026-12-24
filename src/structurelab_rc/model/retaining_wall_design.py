"""Proyecto de diseño del muro de contención en voladizo, etapa B1 (D-180).

Cada muro trae lo que no se diseña, en el formato de entrada del muro (D-173: alturas, talud, sobrecarga, recubrimientos,
teoría del empuje, sismo y casos), sin las dimensiones ni el refuerzo que diseña la etapa B1: toe, heel, stem_thickness,
base_thickness, stem y base. El bloque retaining_wall_design trae los f'c que se evalúan con sus precios, los límites y
pasos de cada dimensión, las barras permitidas, el paso de su separación y cómo terminan. La pantalla variable y la
llave de cortante no se admiten en B1 (quedan para B2). Unidades de entrada como en los muros (mm, kPa, kN/m³, grados);
precios en la moneda del usuario por m³ de concreto y por kg de acero.
"""

import math
from typing import Any, Self

from pydantic import Field, NonNegativeFloat, PositiveFloat, model_validator

from structurelab_rc.model.design import DesignMaterials, _check_drawing, check_options
from structurelab_rc.model.footing import _Input
from structurelab_rc.model.layout import internal
from structurelab_rc.model.prices import Prices
from structurelab_rc.model.project import DetailingSettings, DrawingSettings, SeismicFacts, _check_wall_soil
from structurelab_rc.model.reinforcement import BarEnd
from structurelab_rc.model.retaining_wall import RetainingSoil, RetainingWall

DESIGNED = ("toe", "heel", "stem_thickness", "base_thickness", "stem", "base")  # lo que diseña la etapa B1
NOT_IN_B1 = ("stem_thickness_top", "stem_front_batter", "shear_key")  # pantalla variable y llave: etapa B2


class Range(_Input):
    """Mínimo, máximo y paso de una dimensión (mm)."""

    min: NonNegativeFloat
    max: NonNegativeFloat
    step: PositiveFloat

    @model_validator(mode="after")
    def _check(self) -> Self:
        if self.max < self.min:
            raise ValueError("max debe ser al menos min")
        return self

    def values(self) -> list[float]:
        """Los valores del mínimo al máximo, de a un paso."""
        count = math.floor((self.max - self.min) / self.step + 1e-9) + 1
        return [self.min + index * self.step for index in range(count)]


class WallDesignEnds(_Input):
    """Cómo terminan las barras que diseña (D-134): el pie de las verticales de la cara del relleno (stem_foot, dentro de la
    base) y las barras de la base (base). La corona prueba el gancho de 90° y, si no cabe, el de 180° (D-175)."""

    stem_foot: BarEnd
    base: BarEnd


class RetainingWallDesign(_Input):
    """Límites del diseño del muro (D-180): f'c que se evalúan y sus precios; puntera, talón, espesor de la base y espesor
    de la pantalla (cada uno con mínimo, máximo y paso); barras permitidas, paso de su separación y sus extremos."""

    fc_options: tuple[float, ...] = Field(min_length=1)
    prices: Prices
    toe: Range
    heel: Range
    base_thickness: Range
    stem_thickness: Range
    bars: tuple[str, ...] = Field(min_length=1)
    spacing_step: PositiveFloat
    ends: WallDesignEnds

    @model_validator(mode="after")
    def _check(self) -> Self:
        check_options(self.fc_options, self.prices, (self.base_thickness.min, self.base_thickness.max))
        if self.base_thickness.min <= 0 or self.stem_thickness.min <= 0:
            raise ValueError("los espesores mínimos de la base y de la pantalla deben ser positivos")
        if self.toe.max <= 0 and self.heel.max <= 0:
            raise ValueError("el muro necesita puntera o talón: toe.max o heel.max debe ser positivo (D-176)")
        return self


def probe(raw: dict[str, Any], design: RetainingWallDesign) -> dict[str, Any]:
    """El muro de entrada con las dimensiones mínimas del bloque de diseño y barras provisionales: con él se valida lo que
    no se diseña (D-180)."""
    bars = {"designation": design.bars[0], "spacing": design.spacing_step * 10, "end": "straight"}
    toe = design.toe.min if design.toe.min > 0 or design.heel.min > 0 else design.toe.step
    return {**raw, "toe": toe, "heel": design.heel.min, "stem_thickness": design.stem_thickness.max,
            "base_thickness": design.base_thickness.max,
            "stem": {"back": {**bars, "end": design.ends.stem_foot}, "front": bars, "horizontal": bars, "crown_end": "hook180"},
            "base": {"top": bars, "bottom": bars, "longitudinal": bars}}


class RetainingWallDesignProject(_Input):
    """Proyecto de diseño de muros en voladizo (D-180): concrete sin f'c (lo elige el diseño), reinforcement_steel y
    retaining_soil como en la verificación (D-139, D-173); los muros, en su formato de entrada sin lo que se diseña."""

    description: str
    profile: str
    seismic: SeismicFacts
    materials: DesignMaterials
    retaining_soil: dict[str, Any]
    retaining_wall_design: RetainingWallDesign
    retaining_walls: tuple[dict[str, Any], ...] = Field(min_length=1)
    detailing: DetailingSettings | None = None
    drawing: DrawingSettings | None = None

    @model_validator(mode="before")
    @classmethod
    def _layout(cls, data: Any) -> Any:
        """concrete, reinforcement_steel y retaining_soil de la entrada a la estructura interna (D-139)."""
        return internal(data)

    @model_validator(mode="after")
    def _check(self) -> Self:
        ids, probes = [], []
        for raw in self.retaining_walls:
            name = raw.get("id", "?")
            given = sorted(key for key in (*DESIGNED, *NOT_IN_B1) if key in raw)
            if given:
                raise ValueError(f"el muro '{name}' declara {', '.join(given)}: la etapa B1 diseña las dimensiones y el refuerzo, "
                                 "y la pantalla variable y la llave quedan para B2 (D-180)")
            if self.detailing is not None and raw.get("length") is None:
                raise ValueError(f"el despiece del muro '{name}' requiere su largo (length, D-175)")
            probes.append(RetainingWall.model_validate(probe(raw, self.retaining_wall_design)))
            ids.append(name)
        if len(ids) != len(set(ids)):
            raise ValueError("los identificadores de los muros deben ser unicos")
        _check_wall_soil(tuple(probes), self.soil)  # la cohesión con Coulomb y los FS de los casos sísmicos y de construcción
        _check_drawing(self.detailing, self.drawing)
        return self

    @property
    def soil(self) -> RetainingSoil:
        return RetainingSoil.model_validate(self.retaining_soil)
