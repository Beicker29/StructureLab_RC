"""Zapata aislada rectangular (D-052, D-055, D-057). Geometría en mm; pesos unitarios en kN/m³, presión admisible en
kPa y sobrecargas en kN/m² al declarar, convertidos a N/mm³ y MPa al cargar. Las fuerzas se convierten a N y N·mm.

Ejes globales de ETABS: X a lo largo de lx, Y a lo largo de ly y Z hacia arriba, con origen en el centroide de la
base. Las propiedades derivadas (área, inercias, módulos, núcleo central, pesos) se calculan de las dimensiones;
nunca se declaran.
"""

import math
from typing import ClassVar, Literal, Protocol, Self

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    NonNegativeFloat,
    NonNegativeInt,
    PositiveFloat,
    PositiveInt,
    SerializerFunctionWrapHandler,
    field_validator,
    model_serializer,
    model_validator,
)

from structurelab_rc.model.reinforcement import BarEnd

N_PER_KN = 1e3
NMM_PER_KNM = 1e6
MPA_PER_KPA = 1e-3  # también kN/m² a N/mm²
N_MM3_PER_KN_M3 = 1e-6


class _Input(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class FootingBase(Protocol):
    """Lo que las revisiones comunes necesitan de una zapata, aislada o combinada (D-080): su base rectangular, su
    espesor, su recubrimiento y la altura del relleno."""

    @property
    def id(self) -> str: ...

    @property
    def lx(self) -> float: ...

    @property
    def ly(self) -> float: ...

    @property
    def h(self) -> float: ...

    @property
    def cover(self) -> float: ...

    @property
    def fill_height(self) -> float: ...

    @property
    def area(self) -> float: ...


class UnitWeighted(Protocol):
    """Lo que los pesos propios necesitan: los pesos unitarios del concreto y del relleno, en N/mm³ (el suelo de las
    zapatas o los pesos unitarios de los cabezales, D-138)."""

    @property
    def unit_weight_concrete(self) -> float: ...

    @property
    def unit_weight_fill(self) -> float: ...


class BearingSoil(_Input):
    """Lo común del suelo bajo una base apoyada en él, la zapata (Soil) o el muro de contención (RetainingSoil, D-173): el
    peso unitario del concreto, la presión admisible, la fracción mínima de la base en contacto, el coeficiente de
    fricción μ en la base, los factores de seguridad mínimos al deslizamiento y al volcamiento (de los casos sin sismo) y
    seismic_bearing_factor, que aumenta la presión admisible en los casos con sismo (D-079; 1.0, sin aumento, si no se
    declara)."""

    allowable_pressure: PositiveFloat = Field(validation_alias="allowable_pressure_kPa")
    min_contact_fraction: float = Field(gt=0, le=1)
    unit_weight_concrete: PositiveFloat = Field(validation_alias="unit_weight_concrete_kNm3")
    friction_coefficient: NonNegativeFloat
    sliding_safety_factor: PositiveFloat
    overturning_safety_factor: PositiveFloat
    seismic_bearing_factor: float = Field(default=1.0, ge=1.0)

    def bearing_capacity(self, seismic: bool) -> float:
        """Presión admisible bruta (MPa) de un caso de servicio: qa, multiplicada por seismic_bearing_factor si el caso
        incluye sismo (D-079)."""
        return self.allowable_pressure * (self.seismic_bearing_factor if seismic else 1.0)

    @field_validator("allowable_pressure")
    @classmethod
    def _bearing_kpa_to_mpa(cls, value: float) -> float:
        return value * MPA_PER_KPA

    @field_validator("unit_weight_concrete")
    @classmethod
    def _concrete_kn_m3_to_n_mm3(cls, value: float) -> float:
        return value * N_MM3_PER_KN_M3


class Soil(BearingSoil):
    """Datos del suelo y de los pesos propios de las zapatas; obligatorios salvo passive_factor (D-052, puntos 3 y 5;
    D-070).

    Estabilidad (D-070): friction_coefficient es μ en la interfaz suelo–zapata y adhesion la adherencia c_a sobre el
    área en contacto; passive_coefficient (Kp) y cohesion (c) dan el empuje pasivo sobre el espesor de la zapata, que
    se suma afectado por passive_factor. Los factores de seguridad mínimos al deslizamiento y al volcamiento tienen un
    valor para los casos sin sismo y otro para los marcados seismic (seismic_bearing_factor, en BearingSoil).
    """

    unit_weight_fill: NonNegativeFloat = Field(validation_alias="unit_weight_fill_kNm3")
    adhesion: NonNegativeFloat = Field(validation_alias="adhesion_kPa")
    passive_coefficient: NonNegativeFloat
    cohesion: NonNegativeFloat = Field(validation_alias="cohesion_kPa")
    passive_factor: float = Field(default=0.5, ge=0, le=1)
    sliding_safety_factor_seismic: PositiveFloat
    overturning_safety_factor_seismic: PositiveFloat

    @field_validator("adhesion", "cohesion")
    @classmethod
    def _kpa_to_mpa(cls, value: float) -> float:
        return value * MPA_PER_KPA

    @field_validator("unit_weight_fill")
    @classmethod
    def _kn_m3_to_n_mm3(cls, value: float) -> float:
        return value * N_MM3_PER_KN_M3


class Dowels(_Input):
    """Pasadores entre la columna (o el pedestal) y la zapata: designación, número de barras (D-059, punto 7) y cómo
    termina su pie (D-134)."""

    designation: str = Field(min_length=1)
    count: int = Field(ge=1)
    end: BarEnd


class ColumnBars(_Input):
    """Las barras longitudinales de la columna: designación y número (D-203). En un cabezal con el STM son obligatorias: entran
    con su gancho y toman la tracción de la columna, y los pasadores se agregan solo si no alcanzan (D-213). El diseño de la
    columna está fuera del alcance."""

    designation: str = Field(min_length=1)
    count: int = Field(ge=1)


class Location(_Input):
    """Dónde está el eje de una columna en el proyecto (D-130), para la planta de localización: x e y globales en mm, el
    nivel (story) y el nudo de ETABS (joint). Lo llena el importador desde la tabla de coordenadas de ETABS o se declara;
    el cálculo no lo usa."""

    x: float
    y: float
    story: str = Field(min_length=1)
    joint: str = Field(min_length=1)


class Column(_Input):
    """Columna rectangular cx × cy (cx a lo largo de X); offset_x y offset_y ubican su eje respecto al centroide de la base.

    dowels son los pasadores; si faltan, sus verificaciones quedan INCOMPLETE (no se suponen). bars son sus barras
    longitudinales (opcionales, D-203).
    """

    cx: PositiveFloat
    cy: PositiveFloat
    offset_x: float
    offset_y: float
    dowels: Dowels | None = None
    bars: ColumnBars | None = None

    @model_serializer(mode="wrap")
    def _without_empty_bars(self, handler: SerializerFunctionWrapHandler) -> dict[str, object]:
        """Sin barras declaradas, el campo no se escribe (D-203): el proyecto diseñado y el resultado de las zapatas y los
        cabezales quedan como antes del campo."""
        data: dict[str, object] = handler(self)
        if self.bars is None:
            data.pop("bars", None)
        return data


class BarSet(_Input):
    """Barras paralelas de designación única, a una separación centro a centro.

    band_spacing es la separación en la franja central de una zapata rectangular, de ancho igual al lado corto y
    centrada en la columna; solo la admiten las barras de la dirección corta (D-059, punto 4). spacing rige fuera de
    la franja, o en todo el ancho si no hay franja. end es cómo terminan las barras (D-134).
    """

    designation: str = Field(min_length=1)
    spacing: PositiveFloat
    end: BarEnd
    band_spacing: PositiveFloat | None = None


class Band(_Input):
    """Una franja concentrada de barras (D-201, el refuerzo que propone el STM del cabezal): el eje en planta de start a
    end (mm, de extremo exterior a extremo exterior de las barras; puede ser oblicuo), el ancho en que caben sus barras,
    la designación, el número de barras, las capas (D-197) y la separación libre entre ellas (layer_spacing), el nivel en planta
    (0 junto a la cara; las franjas que se cruzan van en niveles distintos), el extremo y el área requerida que la originó
    (mm², informativa)."""

    start: tuple[float, float]
    end: tuple[float, float]
    width: PositiveFloat
    designation: str = Field(min_length=1)
    count: PositiveInt
    layers: PositiveInt = 1
    layer_spacing: NonNegativeFloat = 0.0
    level: NonNegativeInt = 0
    bar_end: BarEnd = "hook90"
    required: NonNegativeFloat = 0.0

    @property
    def length(self) -> float:
        return math.dist(self.start, self.end)

    @property
    def angle(self) -> float:
        """El ángulo del eje en planta respecto al eje x, en rad (de 0 a π)."""
        return math.atan2(self.end[1] - self.start[1], self.end[0] - self.start[0]) % math.pi


class BandLayer(_Input):
    """Una capa de barras dentro del cabezal, que propone el STM: la intermedia, cuando la columna queda en tracción (D-210), con sus
    franjas paralelas a x y a y, en dos niveles; o la de los pilotes, cuando uno queda en tracción (D-225), con franjas de pilote a
    pilote. level es la cota z de la capa sobre la cara inferior (mm)."""

    level: PositiveFloat
    bands: tuple[Band, ...] = Field(min_length=1)


class Mat(_Input):
    """Malla: x son las barras paralelas a X y y las paralelas a Y, cada una con su extremo (D-134). first es la dirección
    más cercana a la cara. bands: las franjas concentradas que propone el STM del cabezal (D-201; solo en cabezales)."""

    first: Literal["x", "y"]
    x: BarSet
    y: BarSet
    bands: tuple[Band, ...] = ()

    @model_serializer(mode="wrap")
    def _without_empty_bands(self, handler: SerializerFunctionWrapHandler) -> dict[str, object]:
        """Sin franjas, la malla se escribe como antes de D-201 (sin la clave bands)."""
        data: dict[str, object] = handler(self)
        if not self.bands:
            data.pop("bands", None)
        return data


class FootingLoad(_Input):
    """Fuerzas de la columna sobre la zapata en la base de la columna, ejes globales (D-052, punto 4).

    P positiva en compresión contra el suelo; Vx y Vy son las fuerzas horizontales y Mx, My los momentos con la regla
    de la mano derecha. kind distingue los casos de servicio de los mayorados. Cada caso declara los factores de su
    combinación: dead_factor multiplica el peso de la zapata, el pedestal y el relleno y la sobrecarga muerta;
    live_factor, la sobrecarga viva (D-054, D-057). seismic marca los casos con sismo, que se revisan a deslizamiento
    y volcamiento con los factores de seguridad sísmicos (D-070).
    """

    case: str = Field(min_length=1)
    kind: Literal["service", "factored"]
    dead_factor: NonNegativeFloat
    live_factor: NonNegativeFloat
    seismic: bool = False
    p: float = Field(validation_alias="P_kN")
    vx: float = Field(validation_alias="Vx_kN")
    vy: float = Field(validation_alias="Vy_kN")
    mx: float = Field(validation_alias="Mx_kNm")
    my: float = Field(validation_alias="My_kNm")

    @field_validator("p", "vx", "vy")
    @classmethod
    def _kn_to_n(cls, value: float) -> float:
        return value * N_PER_KN

    @field_validator("mx", "my")
    @classmethod
    def _knm_to_nmm(cls, value: float) -> float:
        return value * NMM_PER_KNM


class RectangularBase:
    """Propiedades derivadas de una base rectangular lx × ly con columnas (o pedestales) de área column_area, comunes a
    la zapata aislada y a la combinada; se calculan, nunca se declaran."""

    lx: float
    ly: float
    h: float
    fill_height: float
    pedestal_height: float
    surcharge_dead: float
    surcharge_live: float

    @property
    def column_area(self) -> float:
        raise NotImplementedError

    @property
    def area(self) -> float:
        """Área de la base, en mm²."""
        return self.lx * self.ly

    @property
    def inertia_x(self) -> float:
        """Inercia de la base respecto al eje X (flexión en la dirección Y), en mm⁴."""
        return self.lx * self.ly**3 / 12

    @property
    def inertia_y(self) -> float:
        """Inercia de la base respecto al eje Y (flexión en la dirección X), en mm⁴."""
        return self.ly * self.lx**3 / 12

    @property
    def modulus_x(self) -> float:
        """Módulo de sección respecto al eje X, en mm³."""
        return self.lx * self.ly**2 / 6

    @property
    def modulus_y(self) -> float:
        """Módulo de sección respecto al eje Y, en mm³."""
        return self.ly * self.lx**2 / 6

    @property
    def kern(self) -> tuple[float, float]:
        """Semidiagonales del núcleo central (lx/6, ly/6): con |ex|/lx + |ey|/ly ≤ 1/6 todo el contacto se comprime."""
        return self.lx / 6, self.ly / 6

    def weights(self, soil: UnitWeighted) -> tuple[float, float, float]:
        """Pesos de la zapata, de los pedestales y del relleno, en N. El relleno ocupa la base menos las columnas o
        pedestales."""
        footing = soil.unit_weight_concrete * self.area * self.h
        pedestal = soil.unit_weight_concrete * self.column_area * self.pedestal_height
        fill = soil.unit_weight_fill * (self.area - self.column_area) * self.fill_height
        return footing, pedestal, fill

    def surcharges(self) -> tuple[float, float]:
        """Fuerzas de las sobrecargas muerta y viva sobre el área de la base menos la de las columnas, en N."""
        area = self.area - self.column_area
        return self.surcharge_dead * area, self.surcharge_live * area


class FootingBody(RectangularBase, _Input):
    """Lo común a la zapata aislada y al cabezal (D-143): planta lx × ly, espesor h, recubrimiento libre de las mallas
    (cover), relleno (fill_height), pedestal de la sección de cada columna (pedestal_height), sobrecargas muerta y viva
    sobre el relleno (repartidas en la base menos las columnas, D-057), malla inferior y superior (top None si no la hay).
    location y typology (opcionales, D-130) ubican el elemento en el proyecto y dan el tipo que rotula la planta de
    localización. Las columnas y las cargas las declara cada elemento."""

    id: str = Field(min_length=1)
    quantity: PositiveInt  # D-159: las veces que se construye; la cartilla se reporta por unidad y por las N unidades
    location: Location | None = None
    typology: str | None = Field(default=None, min_length=1)
    lx: PositiveFloat
    ly: PositiveFloat
    h: PositiveFloat
    cover: PositiveFloat
    fill_height: NonNegativeFloat
    pedestal_height: NonNegativeFloat
    surcharge_dead: NonNegativeFloat = Field(validation_alias="surcharge_dead_kNm2")
    surcharge_live: NonNegativeFloat = Field(validation_alias="surcharge_live_kNm2")
    bottom: Mat
    top: Mat | None
    allows_bands: ClassVar[bool] = False  # las franjas concentradas solo en el cabezal (D-201)

    @field_validator("surcharge_dead", "surcharge_live")
    @classmethod
    def _kn_m2_to_mpa(cls, value: float) -> float:
        return value * MPA_PER_KPA

    @model_validator(mode="after")
    def _check_body(self) -> Self:
        if 2 * self.cover >= self.h:
            raise ValueError(f"el recubrimiento de '{self.id}' no deja espacio para las mallas")
        for mat in (self.bottom, self.top):
            if mat is None:
                continue
            if mat.bands and not self.allows_bands:
                raise ValueError(f"en '{self.id}' las franjas (bands) solo las admite el cabezal con method = stm (D-201)")
            for direction, bar_set in (("x", mat.x), ("y", mat.y)):
                if bar_set.band_spacing is not None and (direction != self.short_direction or self.band_centre is None):
                    raise ValueError(f"en '{self.id}' solo las barras de la direccion corta admiten band_spacing, y solo con una "
                                     "columna")
        return self

    @property
    def bottom_face_cover(self) -> float:
        """Recubrimiento libre de la malla inferior a la cara inferior: el mismo cover en la zapata; en el cabezal, el que
        deja la malla sobre la cabeza de los pilotes (D-138)."""
        return self.cover

    @property
    def short_direction(self) -> str | None:
        """Dirección corta: la de las barras paralelas al lado corto ("y" si lx > ly); None si la base es cuadrada."""
        if self.lx == self.ly:
            return None
        return "y" if self.lx > self.ly else "x"

    @property
    def band_centre(self) -> tuple[float, float] | None:
        """Centro de la franja central de la dirección corta (el eje de la única columna); None si no hay franja γs."""
        raise NotImplementedError

    @property
    def all_columns(self) -> tuple[Column, ...]:
        """Las columnas del elemento: la de la zapata o las del cabezal."""
        raise NotImplementedError


class Footing(FootingBody):
    """Zapata aislada de una columna (column), con las cargas de la columna (loads)."""

    column: Column
    loads: tuple[FootingLoad, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def _check_geometry(self) -> Self:
        column = self.column
        if abs(column.offset_x) + column.cx / 2 > self.lx / 2 or abs(column.offset_y) + column.cy / 2 > self.ly / 2:
            raise ValueError(f"la columna de la zapata '{self.id}' se sale de la base")
        names = [(load.kind, load.case) for load in self.loads]
        if len(names) != len(set(names)):
            raise ValueError(f"la zapata '{self.id}' repite un caso de carga")
        return self

    @property
    def band_centre(self) -> tuple[float, float] | None:
        return self.column.offset_x, self.column.offset_y

    @property
    def all_columns(self) -> tuple[Column, ...]:
        return (self.column,)

    @property
    def column_area(self) -> float:
        return self.column.cx * self.column.cy
