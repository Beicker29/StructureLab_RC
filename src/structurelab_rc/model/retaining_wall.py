"""Muro de contención en voladizo (D-173). Geometría en mm; pesos unitarios en kN/m³, presiones en kPa y ángulos en
grados al declarar, convertidos a N/mm³, MPa y radianes al cargar. Los nombres de los campos propios del muro no llevan
la unidad (decisión del usuario); los comunes con las zapatas (BearingSoil) conservan los suyos. El cálculo es por metro
de muro.

Sección transversal: la pantalla (stem) se apoya en la base, que se extiende hacia el lado del relleno (talón, heel) y
hacia el frente (puntera, toe); una de las dos puede faltar (D-176). La pantalla tiene stem_thickness en la base y,
opcionalmente, stem_thickness_top en la corona, con su cara exterior retirada stem_front_batter en la corona: espesor
lineal, con la cara del relleno, la exterior o ambas inclinadas (D-176). El relleno llega a backfill_height sobre la
cara superior de la base en la cara de la pantalla y sube desde allí con backfill_slope (talud infinito, D-176), con la
sobrecarga uniforme surcharge por área horizontal. Las propiedades que salen de las dimensiones (ancho de la base,
alturas, pesos) se calculan; nunca se declaran.
"""

import math
from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, Field, NonNegativeFloat, PositiveFloat, PositiveInt, field_validator, model_validator

from structurelab_rc.model.footing import MPA_PER_KPA, N_MM3_PER_KN_M3, BarSet, BearingSoil


class _Input(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


# Cómo se obtiene cada coeficiente (D-173): Ka con Rankine o Coulomb, Ko con Jaky o Mayne y Kulhawy, o declarado.
METHODS = {"active": ("rankine", "coulomb", "declared"), "at_rest": ("jaky", "mayne_kulhawy", "declared")}


class EarthPressure(_Input):
    """La teoría de presión lateral del muro (D-173, decisión 9), declarada por muro y usada en todos sus cálculos: state
    es el activo (Ka) o el de reposo (Ko); method, cómo se obtiene (Das 2016, capítulo 12, y Das 2014, §13.3): rankine o
    coulomb (ec. 12.26) para Ka; jaky (ec. 13.5) o mayne_kulhawy (ec. 13.7, con ocr) para Ko; declared, con
    coefficient. wall_friction_angle es el δ' declarado (fricción suelo–concreto, en grados), solo con coulomb: se usa
    en las caras de concreto; en los planos dentro del suelo, δ' sale del plano (decisión 9)."""

    state: Literal["active", "at_rest"]
    method: Literal["rankine", "coulomb", "jaky", "mayne_kulhawy", "declared"]
    coefficient: PositiveFloat | None = None
    ocr: float | None = Field(default=None, ge=1.0)
    wall_friction_angle: float | None = Field(default=None, ge=0.0, lt=90.0)

    @field_validator("wall_friction_angle")
    @classmethod
    def _degrees_to_radians(cls, value: float | None) -> float | None:
        return None if value is None else math.radians(value)

    @model_validator(mode="after")
    def _check(self) -> Self:
        if self.method not in METHODS[self.state]:
            raise ValueError(f"el coeficiente {self.state} se obtiene con {', '.join(METHODS[self.state])}, no con "
                             f"{self.method} (D-173)")
        if (self.method == "declared") != (self.coefficient is not None):
            raise ValueError("coefficient se declara solo con method = 'declared' (D-173)")
        if (self.method == "mayne_kulhawy") != (self.ocr is not None):
            raise ValueError("ocr se declara solo con method = 'mayne_kulhawy' (D-173)")
        if (self.method == "coulomb") != (self.wall_friction_angle is not None):
            raise ValueError("wall_friction_angle (δ', suelo–concreto) se declara solo con el método coulomb (D-173)")
        return self


class RetainingSoil(BearingSoil):
    """El suelo del muro, todo declarado (D-173): lo común con las zapatas (BearingSoil: concreto, qa, contacto mínimo, μ
    y factores de seguridad) y lo propio del relleno: su peso unitario, su ángulo de fricción interna φ' (en grados), su
    cohesión c' (en kPa; obligatoria con Coulomb, que solo la admite nula) y la pasiva frente a la puntera
    (passive_coefficient; sin él no cuenta) con el peso unitario del suelo del frente. Los mínimos de cada situación son
    datos (D-177; la NSR-10 los da en la tabla H.6.9-1): los de los casos con sismo (los FS con los nombres de las zapatas,
    D-079, y la fracción de contacto), obligatorios si algún caso tiene sismo, y los FS de los casos de construcción sin
    sismo, obligatorios si alguno lo es; los casos de construcción con sismo usan los sísmicos."""

    unit_weight_backfill: PositiveFloat
    friction_angle: float = Field(gt=0.0, lt=90.0)
    cohesion: NonNegativeFloat | None = None
    passive_coefficient: PositiveFloat | None = None
    unit_weight_front: PositiveFloat | None = None
    sliding_safety_factor_seismic: PositiveFloat | None = None
    overturning_safety_factor_seismic: PositiveFloat | None = None
    min_contact_fraction_seismic: float | None = Field(default=None, gt=0, le=1)
    sliding_safety_factor_construction: PositiveFloat | None = None
    overturning_safety_factor_construction: PositiveFloat | None = None

    def case_minimums(self, case: "WallCase") -> tuple[float, float, float]:
        """(FS al deslizamiento, FS al volcamiento, fracción de contacto) mínimos del caso (D-177): los sísmicos si tiene
        sismo; los de construcción si no tiene relleno ni sismo (con la fracción de contacto estática); si no, los
        estáticos."""
        if case.seismic is not None:
            given = (self.sliding_safety_factor_seismic, self.overturning_safety_factor_seismic, self.min_contact_fraction_seismic)
        elif not case.backfill:
            given = (self.sliding_safety_factor_construction, self.overturning_safety_factor_construction,
                     self.min_contact_fraction)
        else:
            return self.sliding_safety_factor, self.overturning_safety_factor, self.min_contact_fraction
        sliding, overturning, contact = given
        assert sliding is not None and overturning is not None and contact is not None
        return sliding, overturning, contact

    @field_validator("unit_weight_backfill", "unit_weight_front")
    @classmethod
    def _kn_m3_to_n_mm3(cls, value: float | None) -> float | None:
        return None if value is None else value * N_MM3_PER_KN_M3

    @field_validator("cohesion")
    @classmethod
    def _kpa_to_mpa(cls, value: float | None) -> float | None:
        return None if value is None else value * MPA_PER_KPA

    @field_validator("friction_angle")
    @classmethod
    def _degrees_to_radians(cls, value: float) -> float:
        return math.radians(value)

    @model_validator(mode="after")
    def _check(self) -> Self:
        if (self.passive_coefficient is not None) != (self.unit_weight_front is not None):
            raise ValueError("la pasiva frente a la puntera necesita passive_coefficient y unit_weight_front (D-173)")
        return self


class StemReinforcement(_Input):
    """El refuerzo de la pantalla: back, las barras verticales de la cara del relleno (las de flexión, que bajan a la
    base y terminan con su extremo); front, las verticales de la cara exterior; horizontal, las horizontales de cada
    cara. crown_end, el gancho de las verticales de las dos caras en la corona (D-175): obligatorio con despiece."""

    back: BarSet
    front: BarSet
    horizontal: BarSet
    crown_end: Literal["hook90", "hook180"] | None = None


class BaseReinforcement(_Input):
    """El refuerzo de la base: top, las barras transversales superiores (las de flexión del talón); bottom, las
    transversales inferiores (las de flexión de la puntera); longitudinal, las paralelas al muro en cada cara."""

    top: BarSet
    bottom: BarSet
    longitudinal: BarSet


class ShearKey(_Input):
    """La llave de cortante bajo la base (D-176, manual ACI MNL-17(21), ejemplo 5): position, de la cara inferior del
    borde de la puntera a la cara de la llave del lado de la puntera; width y depth (bajo la cara inferior de la base);
    soil_friction_coefficient, la fricción suelo–suelo delante de la llave (declarada, como el manual); bars, las barras
    verticales de la cara de la llave del lado de la puntera (la cara en tracción bajo la pasiva), con su recubrimiento
    libre cover."""

    position: NonNegativeFloat
    width: PositiveFloat
    depth: PositiveFloat
    soil_friction_coefficient: PositiveFloat
    bars: BarSet
    cover: PositiveFloat


class WallSeismic(_Input):
    """Los coeficientes sísmicos del muro (D-177), magnitudes declaradas: kh y kv con el relleno y, para los casos de
    construcción sin relleno, kh_construction y kv_construction."""

    kh: NonNegativeFloat
    kv: float = Field(ge=0.0, lt=1.0)
    kh_construction: NonNegativeFloat | None = None
    kv_construction: float | None = Field(default=None, ge=0.0, lt=1.0)


class CaseSeismic(_Input):
    """El sentido de las inercias de un caso con sismo (D-177): horizontal, hacia afuera del relleno (out, escenario 1)
    o hacia el relleno (in, escenario 2); vertical, hacia arriba (up, factor 1 − kv) o hacia abajo (down, 1 + kv)."""

    horizontal: Literal["out", "in"]
    vertical: Literal["up", "down"]


class WallCase(_Input):
    """Un caso de carga del muro (D-173, como D-057): kind distingue servicio (estabilidad y presiones) de mayorado
    (resistencia); cada caso declara los factores de su combinación: dead_factor multiplica el peso propio del concreto,
    fill_factor el peso del relleno sobre el talón y earth_factor el empuje del relleno. Con sobrecarga (D-176),
    surcharge_factor multiplica su empuje y surcharge_weight_factor su peso sobre el talón (los dos obligatorios con
    sobrecarga y prohibidos sin ella). Con sismo (D-177), seismic da el sentido de las inercias y seismic_factor el factor
    de E (el incremento ΔPae y las inercias); backfill = false es un caso de construcción, sin relleno ni empuje."""

    case: str = Field(min_length=1)
    kind: Literal["service", "factored"]
    dead_factor: NonNegativeFloat
    fill_factor: NonNegativeFloat
    earth_factor: NonNegativeFloat
    surcharge_factor: NonNegativeFloat | None = None
    surcharge_weight_factor: NonNegativeFloat | None = None
    seismic: CaseSeismic | None = None
    seismic_factor: NonNegativeFloat | None = None
    backfill: bool = True

    @model_validator(mode="after")
    def _check(self) -> Self:
        if (self.seismic is None) != (self.seismic_factor is None):
            raise ValueError(f"el caso '{self.case}' declara seismic y seismic_factor juntos (D-177)")
        return self


class RetainingWall(_Input):
    """Muro de contención en voladizo (D-173): la pantalla (altura sobre la base y espesor constante), la puntera y el
    talón (salientes desde las caras de la pantalla), el espesor de la base, la altura del relleno sobre la cara superior
    de la base, los recubrimientos libres de la pantalla y de la base, la teoría de presión lateral (earth_pressure,
    decisión 9), el refuerzo y los casos de carga."""

    id: str = Field(min_length=1)
    quantity: PositiveInt  # D-159: las veces que se construye
    typology: str | None = Field(default=None, min_length=1)  # D-159: el tipo de la cartilla y del despiece (D-175)
    length: PositiveFloat | None = None  # mm, a lo largo del muro: las cantidades de la cartilla (D-175); obligatorio con despiece
    stem_height: PositiveFloat
    stem_thickness: PositiveFloat
    stem_thickness_top: PositiveFloat | None = None  # D-176: espesor en la corona; sin él, constante
    stem_front_batter: NonNegativeFloat | None = None  # D-176: retiro de la cara exterior en la corona, con stem_thickness_top
    toe: NonNegativeFloat
    heel: NonNegativeFloat
    base_thickness: PositiveFloat
    backfill_height: PositiveFloat
    backfill_slope: float = Field(default=0.0, ge=0.0, lt=90.0)  # D-176: talud α del relleno, en grados (0: horizontal)
    surcharge: PositiveFloat | None = None  # D-176: sobrecarga uniforme sobre el relleno, kPa por área horizontal
    stem_cover: PositiveFloat
    base_cover: PositiveFloat
    earth_pressure: EarthPressure
    shear_key: ShearKey | None = None  # D-176
    seismic: WallSeismic | None = None  # D-177
    stem: StemReinforcement
    base: BaseReinforcement
    cases: tuple[WallCase, ...] = Field(min_length=1)

    @field_validator("backfill_slope")
    @classmethod
    def _slope_to_radians(cls, value: float) -> float:
        return math.radians(value)

    @field_validator("surcharge")
    @classmethod
    def _surcharge_to_mpa(cls, value: float | None) -> float | None:
        return None if value is None else value * MPA_PER_KPA

    @model_validator(mode="after")
    def _check(self) -> Self:
        if self.backfill_height > self.stem_height:
            raise ValueError(f"el relleno del muro '{self.id}' pasa de la altura de la pantalla")
        if self.toe <= 0 and self.heel <= 0:
            raise ValueError(f"el muro '{self.id}' necesita puntera o talón (D-176)")
        self._check_stem()
        self._check_surcharge()
        self._check_seismic()
        key = self.shear_key
        if key is not None:
            if key.position + key.width > self.base_width:
                raise ValueError(f"la llave de cortante del muro '{self.id}' sale de la base (D-176)")
            if 2 * key.cover >= key.width:
                raise ValueError(f"el recubrimiento de la llave del muro '{self.id}' no deja espacio para el refuerzo (D-176)")
        for part, cover, thickness in (("la pantalla", self.stem_cover, self.stem_thickness_top or self.stem_thickness),
                                       ("la base", self.base_cover, self.base_thickness)):
            if 2 * cover >= thickness:
                raise ValueError(f"el recubrimiento de {part} del muro '{self.id}' no deja espacio para el refuerzo")
        names = [(case.kind, case.case) for case in self.cases]
        if len(names) != len(set(names)):
            raise ValueError(f"el muro '{self.id}' repite un caso de carga")
        bar_sets = (self.stem.back, self.stem.front, self.stem.horizontal, self.base.top, self.base.bottom,
                    self.base.longitudinal)
        if any(bar_set.band_spacing is not None for bar_set in bar_sets):
            raise ValueError(f"el refuerzo del muro '{self.id}' no lleva band_spacing (es de las zapatas)")
        return self

    def _check_stem(self) -> None:
        """La pantalla de espesor variable (D-176): los dos datos juntos, más delgada en la corona y con la cara del relleno
        sin inclinarse hacia el relleno."""
        if (self.stem_thickness_top is None) != (self.stem_front_batter is None):
            raise ValueError(f"el muro '{self.id}' declara stem_thickness_top y stem_front_batter juntos (D-176)")
        if self.stem_thickness_top is None or self.stem_front_batter is None:
            return
        if self.stem_thickness_top > self.stem_thickness:
            raise ValueError(f"la pantalla del muro '{self.id}' es más gruesa en la corona que en la base (D-176)")
        if self.stem_front_batter > self.stem_thickness - self.stem_thickness_top:
            raise ValueError(f"el retiro de la cara exterior del muro '{self.id}' pasa de la diferencia de espesores: "
                             "la cara del relleno quedaría hacia el relleno (D-176)")

    def _check_surcharge(self) -> None:
        """Los factores de la sobrecarga en cada caso, obligatorios con ella y prohibidos sin ella (D-176)."""
        for case in self.cases:
            declared = (case.surcharge_factor is not None, case.surcharge_weight_factor is not None)
            if self.surcharge is not None and not all(declared):
                raise ValueError(f"el caso '{case.case}' del muro '{self.id}' necesita surcharge_factor y "
                                 "surcharge_weight_factor: el muro tiene sobrecarga (D-176)")
            if self.surcharge is None and any(declared):
                raise ValueError(f"el caso '{case.case}' del muro '{self.id}' declara factores de sobrecarga sin sobrecarga (D-176)")

    def _check_seismic(self) -> None:
        """Los casos con sismo necesitan los coeficientes del muro, y los de construcción con sismo, los suyos (D-177)."""
        for case in self.cases:
            if case.seismic is None:
                continue
            if self.seismic is None:
                raise ValueError(f"el caso '{case.case}' del muro '{self.id}' tiene sismo: declare seismic (kh, kv) en el "
                                 "muro (D-177)")
            if not case.backfill and (self.seismic.kh_construction is None or self.seismic.kv_construction is None):
                raise ValueError(f"el caso de construcción '{case.case}' del muro '{self.id}' necesita kh_construction y "
                                 "kv_construction (D-177)")

    def case_seismic(self, case: WallCase) -> tuple[float, float]:
        """(kh, kv) del caso con su signo (D-177): kh > 0 hacia afuera del relleno y kv > 0 hacia arriba; los de
        construcción sin relleno; (0, 0) sin sismo."""
        if case.seismic is None or self.seismic is None:
            return 0.0, 0.0
        kh, kv = self.seismic.kh, self.seismic.kv
        if not case.backfill:
            assert self.seismic.kh_construction is not None and self.seismic.kv_construction is not None
            kh, kv = self.seismic.kh_construction, self.seismic.kv_construction
        return (kh if case.seismic.horizontal == "out" else -kh), (kv if case.seismic.vertical == "up" else -kv)

    @property
    def base_width(self) -> float:
        """Ancho de la base: puntera + pantalla + talón, en mm."""
        return self.toe + self.stem_thickness + self.heel

    @property
    def crown_thickness(self) -> float:
        """Espesor de la pantalla en la corona (D-176): stem_thickness_top o, sin él, el de la base."""
        return self.stem_thickness if self.stem_thickness_top is None else self.stem_thickness_top

    @property
    def front_batter(self) -> float:
        """Retiro de la cara exterior de la pantalla en la corona (D-176): 0 con espesor constante."""
        return self.stem_front_batter or 0.0

    def case_surcharge(self, case: WallCase) -> tuple[float, float]:
        """(factor del empuje, factor del peso) de la sobrecarga en el caso; (0, 0) sin sobrecarga (D-176) o sin relleno
        (construcción, D-177)."""
        if not case.backfill:
            return 0.0, 0.0
        return (case.surcharge_factor or 0.0, case.surcharge_weight_factor or 0.0)
