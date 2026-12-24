"""Proyecto de entrada. Geometría en mm y esfuerzos en MPa; las demandas se convierten a N y N·mm."""

from typing import Any, Literal, Self

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    NonNegativeFloat,
    PositiveFloat,
    SerializerFunctionWrapHandler,
    field_validator,
    model_serializer,
    model_validator,
)

from structurelab_rc.model.combined import CombinedFooting
from structurelab_rc.model.footing import Footing, Soil
from structurelab_rc.model.layout import internal
from structurelab_rc.model.pile_cap import PileCap, PileCapSoil
from structurelab_rc.model.prices import Prices
from structurelab_rc.model.reinforcement import ReinforcementLayout
from structurelab_rc.model.retaining_wall import RetainingSoil, RetainingWall
from structurelab_rc.model.strut_and_tie import StmRegion

N_PER_KN = 1e3
NMM_PER_KNM = 1e6


class _Input(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class Overstrength(_Input):
    """El factor de sobrerresistencia Ωo que ya multiplica al sismo E en las cargas mayoradas de los elementos con bielas y
    tirantes (D-226; ACI 23.11.1(b)): un hecho declarado, el programa no amplifica nada. justification es el análisis
    detallado que permite un Ωo menor que el de la norma."""

    factor: float = Field(ge=1.0)
    justification: str | None = Field(default=None, min_length=1)


class SeismicFacts(_Input):
    """El nivel sísmico declarado, con su justificación, y el Ωo de las cargas, si lo llevan (D-226)."""

    level: str = Field(min_length=1)
    justification: str = Field(min_length=1)
    overstrength: Overstrength | None = None

    @model_serializer(mode="wrap")
    def _without_empty_overstrength(self, handler: SerializerFunctionWrapHandler) -> dict[str, object]:
        """Sin Ωo declarado, el campo no se escribe (D-226)."""
        data: dict[str, object] = handler(self)
        if self.overstrength is None:
            data.pop("overstrength", None)
        elif self.overstrength.justification is None:
            data["overstrength"] = {"factor": self.overstrength.factor}
        return data


Coating = Literal["uncoated", "galvanized", "epoxy", "zinc_epoxy"]


class Materials(_Input):
    """fy del refuerzo longitudinal y fyt de los estribos; concrete declara el tipo de concreto (D-028) y coating el
    recubrimiento de las barras, que cambia su longitud de desarrollo (D-071). max_aggregate es el tamaño máximo nominal
    del agregado grueso, en mm (D-102): sin él, la separación mínima de las barras queda INCOMPLETE."""

    fc: PositiveFloat
    fy: PositiveFloat
    fyt: PositiveFloat
    concrete: Literal["normalweight", "lightweight"]
    coating: Coating
    max_aggregate: PositiveFloat | None = None


class Section(_Input):
    """Ejes de ETABS (D-044): X = eje 3 (horizontal), Y = eje 2 (vertical, hacia arriba), Z = eje 1 (eje del miembro).

    El alma va de x = 0 (cara del lado −3) a x = bw. Una sección con ala declara hf y los salientes a cada lado
    (overhang_x_neg hacia −3 y overhang_x_pos hacia +3; 0 si no hay): T con ambos, L con uno. El ala está en la
    cara superior. cover es el recubrimiento libre a los estribos.
    """

    bw: PositiveFloat
    h: PositiveFloat
    cover: PositiveFloat
    hf: PositiveFloat | None = None
    overhang_x_neg: NonNegativeFloat | None = None
    overhang_x_pos: NonNegativeFloat | None = None

    @model_validator(mode="after")
    def _check_flange(self) -> Self:
        overhangs = (self.overhang_x_neg, self.overhang_x_pos)
        if self.hf is None:
            if any(overhang is not None for overhang in overhangs):
                raise ValueError("los salientes del ala requieren hf")
            return self
        if any(overhang is None for overhang in overhangs):
            raise ValueError("una sección con ala declara overhang_x_neg y overhang_x_pos (0 si no hay)")
        if self.flange_width == self.bw:
            raise ValueError("una sección con ala necesita al menos un saliente mayor que cero")
        if self.hf >= self.h:
            raise ValueError("hf debe ser menor que h")
        return self

    @property
    def flange_width(self) -> float:
        """Ancho total en la cara superior: bw más los salientes."""
        return self.bw + (self.overhang_x_neg or 0.0) + (self.overhang_x_pos or 0.0)

    @property
    def bf(self) -> float | None:
        """Ancho del ala, o None en secciones rectangulares."""
        return None if self.hf is None else self.flange_width

    @property
    def area(self) -> float:
        """Área bruta, en mm²."""
        return self.bw * self.h + (self.flange_width - self.bw) * (self.hf or 0.0)


class Demands(_Input):
    """Fuerzas mayoradas con la convención de ETABS (D-044).

    Pu positiva en compresión. Mu (M3) positivo comprime la cara +2 (superior); M2 positivo comprime la cara +3
    (x = bw). Vu es V2 (vertical) y V3 es el cortante horizontal; Tu es la torsión.
    """

    pu: float | None = Field(default=None, validation_alias="Pu_kN")
    mu: float | None = Field(default=None, validation_alias="Mu_kNm")
    m2: float | None = Field(default=None, validation_alias="M2_kNm")
    vu: float | None = Field(default=None, validation_alias="Vu_kN")
    v3: float | None = Field(default=None, validation_alias="V3_kN")
    tu: float | None = Field(default=None, validation_alias="Tu_kNm")

    @field_validator("mu", "m2", "tu")
    @classmethod
    def _knm_to_nmm(cls, value: float | None) -> float | None:
        return None if value is None else value * NMM_PER_KNM

    @field_validator("pu", "vu", "v3")
    @classmethod
    def _kn_to_n(cls, value: float | None) -> float | None:
        return None if value is None else value * N_PER_KN


class Station(_Input):
    """z es la posición a lo largo del miembro (eje 1), en mm. case nombra el estado de carga; es solo informativo."""

    z: NonNegativeFloat
    layout: ReinforcementLayout
    demands: Demands
    case: str | None = None


class Member(_Input):
    """type declara el tipo de miembro; statically_determinate solo se exige para As,min con el ala a tracción (D-021);
    deep_beam declara que es viga de gran altura (ACI 9.9.1.1, NSR-10 C.11.7.1): se verifican sus criterios (D-089);
    min_steel_exception declara si el As,min de flexión admite la excepción de 4/3 del As requerido por análisis (ACI
    9.6.1.3, NSR-10 C.10.5.3), en los dos ejes (obligatorio, D-123)."""

    id: str = Field(min_length=1)
    type: Literal["beam", "column", "footing", "wall", "slab"]
    min_steel_exception: bool
    statically_determinate: bool | None = None
    deep_beam: bool = False
    length: PositiveFloat
    section: Section
    stations: tuple[Station, ...] = Field(min_length=1)


class DetailingSettings(_Input):
    """Despiece (D-125): longitud comercial de las barras en mm; las más largas se empalman por traslapo."""

    stock_length: PositiveFloat = Field(validation_alias="stock_length_mm")


class DrawingSettings(_Input):
    """Dibujo del refuerzo (D-126): escala de impresión (50 para 1:50), que fija la altura de los textos y las cotas."""

    scale: PositiveFloat


def _check_wall_detailing(walls: tuple[RetainingWall, ...]) -> None:
    """El despiece de un muro necesita su largo y el gancho de la corona (D-175)."""
    for wall in walls:
        missing = [name for name, value in (("length", wall.length), ("stem.crown_end", wall.stem.crown_end)) if value is None]
        if missing:
            raise ValueError(f"el despiece del muro '{wall.id}' requiere {' y '.join(missing)} (D-175)")


def _check_wall_soil(walls: tuple[RetainingWall, ...], soil: RetainingSoil | None) -> None:
    """El suelo de los muros: obligatorio con muros y solo con ellos (D-173), con la cohesión si alguno usa Coulomb y con
    los factores de seguridad sísmicos si alguno tiene casos con sismo (D-177)."""
    if walls and soil is None:
        raise ValueError("los muros de contención requieren los datos de su suelo (retaining_soil, D-173)")
    if soil is None:
        return
    if not walls:
        raise ValueError("retaining_soil solo se declara con muros de contención (D-173)")
    coulomb = [wall.id for wall in walls if wall.earth_pressure.method == "coulomb"]
    if coulomb and soil.cohesion is None:
        raise ValueError(f"los muros {', '.join(coulomb)} usan Coulomb: declare la cohesion c' del relleno en "
                         "retaining_soil (D-173)")
    seismic = [wall.id for wall in walls if any(case.seismic is not None for case in wall.cases)]
    if seismic and None in (soil.sliding_safety_factor_seismic, soil.overturning_safety_factor_seismic,
                            soil.min_contact_fraction_seismic):
        raise ValueError(f"los muros {', '.join(seismic)} tienen casos con sismo: declare sliding_safety_factor_seismic, "
                         "overturning_safety_factor_seismic y min_contact_fraction_seismic en retaining_soil (D-177)")
    building = [wall.id for wall in walls if any(not case.backfill and case.seismic is None for case in wall.cases)]
    if building and None in (soil.sliding_safety_factor_construction, soil.overturning_safety_factor_construction):
        raise ValueError(f"los muros {', '.join(building)} tienen casos de construcción sin sismo: declare "
                         "sliding_safety_factor_construction y overturning_safety_factor_construction en retaining_soil (D-177)")


def _check_stm_prices(project: "Project") -> None:
    """El costo de las regiones de bielas y tirantes sale de su cartilla (D-228): sus precios se declaran con regiones, con
    despiece y con el precio del f'c del proyecto."""
    if project.stm_prices is None:
        return
    if not project.stm_regions:
        raise ValueError("stm_prices solo se declara con regiones de bielas y tirantes (stm_regions, D-228)")
    if project.detailing is None:
        raise ValueError("stm_prices requiere detailing: el costo del acero sale de la cartilla (D-228)")
    if not project.stm_prices.has(project.materials.fc):
        raise ValueError(f"f'c = {project.materials.fc:g} MPa no tiene precio en stm_prices.concrete_per_m3 (D-228)")


class Project(_Input):
    """Vigas (members), zapatas aisladas (footings), zapatas combinadas (combined_footings, D-080), cabezales sobre
    pilotes (pile_caps, D-138) o varios; las zapatas requieren los datos del suelo (D-052) y los cabezales, el suyo
    (PileCapSoil). Los dos se declaran en soil: con cabezales y sin zapatas, soil es el de los cabezales (pile_soil). Un
    proyecto no mezcla zapatas y cabezales."""

    description: str
    profile: str
    seismic: SeismicFacts
    materials: Materials
    members: tuple[Member, ...] = ()
    soil: Soil | None = None
    footings: tuple[Footing, ...] = ()
    combined_footings: tuple[CombinedFooting, ...] = ()
    pile_soil: PileCapSoil | None = None
    pile_caps: tuple[PileCap, ...] = ()
    retaining_soil: RetainingSoil | None = None  # D-173: el suelo de los muros de contención
    retaining_walls: tuple[RetainingWall, ...] = ()  # D-173: muros de contención en voladizo
    stm_regions: tuple[StmRegion, ...] = ()  # D-194: regiones de bielas y tirantes
    stm_prices: Prices | None = None  # D-228: sin ellos, las regiones no llevan costo
    detailing: DetailingSettings | None = None  # D-125: sin él no se despieza
    drawing: DrawingSettings | None = None  # D-126: sin él no se dibuja; requiere detailing
    min_clear_spacing: PositiveFloat | None = None  # D-156: separación libre mínima entre zapatas vecinas (mm); solo avisa

    @model_validator(mode="before")
    @classmethod
    def _pile_soil(cls, data: Any) -> Any:
        """concrete, reinforcement_steel y soil de la entrada a la estructura interna (D-139); soil de un proyecto de
        cabezales es el suelo de los cabezales (D-138)."""
        data = internal(data)
        if isinstance(data, dict) and data.get("pile_caps") and not data.get("footings") and not data.get("combined_footings"):
            data = {key: value for key, value in data.items() if key != "soil"} | {"pile_soil": data.get("soil")}
        return data

    @model_validator(mode="after")
    def _check_content(self) -> Self:
        any_footing = bool(self.footings or self.combined_footings)
        _check_wall_soil(self.retaining_walls, self.retaining_soil)
        if not self.members and not any_footing and not self.pile_caps and not self.retaining_walls and not self.stm_regions:
            raise ValueError("el proyecto debe tener al menos un miembro, una zapata, un cabezal, un muro de contención o una "
                             "región de bielas y tirantes")
        if self.pile_caps and (self.footings or self.combined_footings):
            raise ValueError("un proyecto no mezcla zapatas y cabezales: cada uno lleva su suelo (soil)")
        if self.pile_caps and self.pile_soil is None:
            raise ValueError("los cabezales requieren los datos del suelo (soil)")
        if self.pile_soil is not None and not self.pile_caps:
            raise ValueError("el suelo de los cabezales solo se declara con cabezales")
        if any_footing and self.soil is None:
            raise ValueError("las zapatas requieren los datos del suelo (soil)")
        if self.soil is not None and not any_footing:
            raise ValueError("soil solo se declara con zapatas")
        ids = ([member.id for member in self.members] + [footing.id for footing in self.footings]
               + [footing.id for footing in self.combined_footings] + [cap.id for cap in self.pile_caps]
               + [wall.id for wall in self.retaining_walls] + [region.id for region in self.stm_regions])
        if len(ids) != len(set(ids)):
            raise ValueError("los identificadores de miembros, zapatas, cabezales, muros y regiones de bielas y tirantes deben ser "
                             "únicos")
        if self.drawing is not None and self.detailing is None:
            raise ValueError("drawing requiere detailing: el dibujo rotula las marcas de la cartilla (D-126)")
        if self.detailing is not None:
            _check_wall_detailing(self.retaining_walls)
        _check_stm_prices(self)
        return self
