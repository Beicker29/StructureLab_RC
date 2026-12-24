"""Región de bielas y tirantes del proyecto de verificación (fase F6a, D-184 y D-194): geometría en mm, fuerzas en kN
(se pasan a N al cargar) y combinaciones mayoradas declaradas (no se generan; la generación desde cargas base es F5c).

- `outline` y `openings`: el contorno y las aberturas (mm); `cover`, la distancia de la cara al centroide del tirante
  (recubrimiento libre + estribo + db/2, D-185); `grid_spacing`, la separación máxima de la malla (D-185).
- Apoyos y fuerzas: puntuales (`point`) o en tramo (`start` y `end`); un apoyo restringe los ejes de `fixed`. Una placa
  (`plate`: largo y ancho fuera del plano) es la de la verificación de F5b; en un tramo, su largo es el del tramo.
- `combinations`: Ci = Σ ψij·Lj con los ids de `loads` (Xia et al. 2022, ec. 1–2).
- `reinforcement`: las barras permitidas para los tirantes y la anulación por posición (D-194).
- `mesh` y `restraint`: el refuerzo distribuido, que propone el programa si no se declara (D-219), y la restricción lateral de
  ACI 23.5.3 (D-192).
- `quantity` y `typology`: las unidades y el tipo del despiece (D-159, D-196).
- `options`: la optimización geométrica (sí por omisión, D-191), la fracción de longitud de nudo (D-188; 0.06 por
  omisión, D-194), el tope de tiempo de la GO (D-191) y el método de las combinaciones (`combinations`, D-202: `joint` o
  `scenarios`; obligatorio si las combinaciones forman más de un escenario).
"""

from typing import Literal, Self

from pydantic import Field, NonNegativeFloat, PositiveFloat, PositiveInt, field_validator, model_validator

from structurelab_rc.model.footing import N_PER_KN, _Input
from structurelab_rc.model.scenarios import proportional_groups, required_method

Point2 = tuple[float, float]
MESH_BARS = ("#3", "#4", "#5")  # las barras de la malla distribuida, por omisión (D-219); las del cabezal con el STM (D-229)
_MIN_VERTICES = 3


class StmPlate(_Input):
    """Placa de apoyo o de carga: largo en el plano y ancho fuera del plano (mm; None: el espesor del elemento)."""

    length: PositiveFloat
    depth: PositiveFloat | None = None


class StmPlaced(_Input):
    """Lugar de un apoyo o de una fuerza: un punto o un tramo (start y end), en mm."""

    point: Point2 | None = None
    start: Point2 | None = None
    end: Point2 | None = None
    plate: StmPlate | None = None

    @model_validator(mode="after")
    def _check_place(self) -> Self:
        if self.point is not None and (self.start is not None or self.end is not None):
            raise ValueError("declare point o un tramo (start y end), no los dos")
        if self.point is None and (self.start is None or self.end is None):
            raise ValueError("un tramo necesita start y end (o declare point)")
        return self

    @property
    def segment(self) -> bool:
        return self.point is None


class StmSupport(StmPlaced):
    id: str = Field(min_length=1)
    fixed: tuple[bool, bool]


class StmForce(StmPlaced):
    """Fuerza (Fx, Fy) en kN en la entrada (en N dentro del programa); en un tramo, la resultante repartida."""

    force: tuple[float, float]

    @field_validator("force")
    @classmethod
    def _kn_to_n(cls, value: tuple[float, float]) -> tuple[float, float]:
        return (value[0] * N_PER_KN, value[1] * N_PER_KN)


class StmLoad(_Input):
    """Una carga base Lj: sus fuerzas."""

    id: str = Field(min_length=1)
    forces: tuple[StmForce, ...] = Field(min_length=1)


class StmCombination(_Input):
    """Una combinación mayorada: carga base → factor ψ."""

    id: str = Field(min_length=1)
    factors: dict[str, float] = Field(min_length=1)


class TieOverride(_Input):
    """Barras fijadas por el usuario para el tirante cuyo eje pasa a menos de media separación de malla del punto (D-194):
    designación, número total de barras y, opcional, número de capas (None: el menor en que caben, D-197)."""

    point: Point2
    designation: str = Field(min_length=1)
    count: PositiveInt
    layers: PositiveInt | None = None


class StmReinforcement(_Input):
    """Barras permitidas para los tirantes (designaciones del catálogo), número mínimo por tirante, extremo (D-203: sin
    declarar, recto → gancho de 90° → gancho de 180° → diámetro menor, el primero que ancla; declarado, fijo), recubrimiento
    lateral y separación libre (mm), las anulaciones por posición (D-194) y el desvío máximo (grados) entre tramos de
    tirante que forman una sola barra continua, una cadena (D-196; 5° por omisión, ajuste del usuario: la GO deja cordones
    con desvíos de 1–2°); el número máximo de capas de un tirante (D-197; 2 por omisión: una capa salvo que no quepa) y las barras
    entre las que se elige la malla distribuida que propone el programa (mesh_bars, D-219)."""

    bars: tuple[str, ...] = Field(min_length=1)
    min_count: PositiveInt = 2
    end: Literal["straight", "hook90", "hook180"] | None = None  # D-203: sin declarar, automático por cadena; declarado, fijo
    side_cover: PositiveFloat = 50.0
    clear_spacing: PositiveFloat = 50.0
    overrides: tuple[TieOverride, ...] = ()
    chain_angle: float = Field(default=5.0, ge=0.0, lt=90.0)
    max_layers: PositiveInt = 2
    mesh_bars: tuple[str, ...] = Field(default=MESH_BARS, min_length=1)


class StmMeshLayer(_Input):
    designation: str = Field(min_length=1)
    spacing: PositiveFloat
    angle: float


class StmMesh(_Input):
    """Refuerzo distribuido (D-192): capas, planos a través del espesor y separación entre planos (mm); el extremo de sus
    barras en el despiece (D-196; gancho de 90° por omisión, como el de los tirantes)."""

    layers: tuple[StmMeshLayer, ...] = Field(min_length=1)
    planes: PositiveInt
    plane_spacing: NonNegativeFloat
    end: Literal["straight", "hook90", "hook180"] = "hook90"


class StmOptions(_Input):
    """Flujo de diseño (D-191): optimización geométrica después del LP; joint_fraction (D-188); tope de la GO (s), que con
    scenarios se reparte entre los escenarios; y el método de las combinaciones (D-202): joint (un solo modelo, D-187) o
    scenarios (un modelo por escenario y el refuerzo envolvente), obligatorio con más de un escenario."""

    geometry: bool = True
    joint_fraction: NonNegativeFloat = 0.06  # decisión del usuario con la medición de D-194; se vuelve a medir en F7
    time_limit: PositiveFloat = 1800.0
    combinations: Literal["joint", "scenarios"] | None = None


class StmRegion(_Input):
    id: str = Field(min_length=1)
    thickness: PositiveFloat
    outline: tuple[Point2, ...]
    openings: tuple[tuple[Point2, ...], ...] = ()
    cover: PositiveFloat
    grid_spacing: PositiveFloat
    supports: tuple[StmSupport, ...] = Field(min_length=1)
    loads: tuple[StmLoad, ...] = Field(min_length=1)
    combinations: tuple[StmCombination, ...]
    reinforcement: StmReinforcement
    mesh: StmMesh | None = None
    restraint: Literal["a", "b", "c"] | None = None
    options: StmOptions = StmOptions()
    quantity: PositiveInt = 1  # D-159: las veces que se construye (D-196)
    typology: str | None = Field(default=None, min_length=1)  # D-159: el tipo de la cartilla y del despiece (D-196)

    @model_validator(mode="after")
    def _check_names(self) -> Self:
        if len(self.outline) < _MIN_VERTICES:
            raise ValueError(f"el contorno (outline) de la región '{self.id}' necesita al menos 3 vértices")
        if not self.combinations:
            raise ValueError(f"la región '{self.id}' necesita al menos una combinación mayorada (combinations)")
        for kind, ids in (("apoyos", [s.id for s in self.supports]), ("cargas", [load.id for load in self.loads]),
                          ("combinaciones", [c.id for c in self.combinations])):
            repeated = sorted({name for name in ids if ids.count(name) > 1})
            if repeated:
                raise ValueError(f"los ids de {kind} de la región '{self.id}' deben ser únicos: {', '.join(repeated)}")
        known = {load.id for load in self.loads}
        for combination in self.combinations:
            unknown = sorted(set(combination.factors) - known)
            if unknown:
                raise ValueError(f"la combinación '{combination.id}' usa cargas que no existen: {', '.join(unknown)}")
        if any(len(opening) < _MIN_VERTICES for opening in self.openings):
            raise ValueError("cada abertura necesita al menos 3 vértices")
        count = len(self.scenarios())
        if count > 1 and self.options.combinations is None:
            raise ValueError(required_method(f"la región '{self.id}'", count))
        return self

    def scenarios(self) -> tuple[tuple[int, ...], ...]:
        """Los escenarios de las combinaciones (D-202): grupos de las proporcionales por sus factores (filas de Ψ)."""
        names = [load.id for load in self.loads]
        return proportional_groups([[combination.factors.get(name, 0.0) for name in names] for combination in self.combinations])
