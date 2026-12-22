"""Plantilla para importar fuerzas de ETABS: todo lo que el archivo de ETABS no trae (D-042)."""

from typing import Any, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, NonNegativeFloat, PositiveFloat, PositiveInt, model_validator

from structurelab_rc.model.design import Side
from structurelab_rc.model.footing import Column, Dowels, Mat
from structurelab_rc.model.layout import internal
from structurelab_rc.model.pile_cap import PileType
from structurelab_rc.model.project import Materials, Section, SeismicFacts
from structurelab_rc.model.reinforcement import ReinforcementLayout


class _Input(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", populate_by_name=True)


class Segment(_Input):
    """Tramo del miembro, en mm desde la estación 0 de ETABS, con su armado."""

    start: NonNegativeFloat = Field(alias="from")
    end: PositiveFloat = Field(alias="to")
    layout: ReinforcementLayout

    @model_validator(mode="after")
    def _check_order(self) -> Self:
        if self.end <= self.start:
            raise ValueError("el tramo debe terminar despues de empezar")
        return self


class TemplateMember(_Input):
    id: str = Field(min_length=1)
    type: Literal["beam", "column", "footing", "wall", "slab"]
    etabs_unique_name: str = Field(min_length=1)
    min_steel_exception: bool  # D-123
    statically_determinate: bool | None = None
    deep_beam: bool = False
    length: PositiveFloat
    section: Section
    segments: tuple[Segment, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def _check_segments(self) -> Self:
        ordered = sorted(self.segments, key=lambda segment: segment.start)
        if any(second.start < first.end for first, second in zip(ordered, ordered[1:], strict=False)):
            raise ValueError("los tramos de armado se superponen")
        return self


class BeamEtabsFiles(_Input):
    """El Excel de ETABS de la plantilla de vigas, con la ruta relativa a la plantilla (D-096): `run` lo usa."""

    workbook: str = Field(min_length=1)


class FootingEtabsFiles(_Input):
    """Los Excel de una plantilla de zapatas, con rutas relativas a la plantilla (D-096): `run` los usa. Uno de los de
    ETABS puede faltar si ninguna zapata toma de ETABS cargas de ese tipo (D-084). combinations es el Excel de
    combinaciones (D-137): las que entran, con su tipo y sus factores. locations (opcional, D-130) es la tabla de
    coordenadas de los nudos ("Point Object Connectivity"), para la planta de localización."""

    service: str | None = Field(default=None, min_length=1)
    factored: str | None = Field(default=None, min_length=1)
    combinations: str = Field(min_length=1)
    locations: str | None = Field(default=None, min_length=1)

    @model_validator(mode="after")
    def _check_any(self) -> Self:
        if self.service is None and self.factored is None:
            raise ValueError("etabs_files debe declarar al menos un Excel (service o factored)")
        return self


class EtabsTemplate(_Input):
    """combinations limita las combinaciones que se importan; si falta, se importan todas. etabs_files: el Excel, para
    `run` (D-096)."""

    @model_validator(mode="before")
    @classmethod
    def _layout(cls, data: Any) -> Any:
        """concrete, reinforcement_steel y soil de la entrada a la estructura interna (D-139)."""
        return internal(data)


    description: str
    profile: str
    seismic: SeismicFacts
    materials: Materials
    combinations: tuple[str, ...] | None = None
    members: tuple[TemplateMember, ...] = Field(min_length=1)
    etabs_files: BeamEtabsFiles | None = None


class TemplateFootingColumn(Column):
    """La columna del tipo de zapata con los nudos de ETABS en que va (D-055, D-168): etabs_unique_names, como en la
    zapata combinada, en la columna."""

    etabs_unique_names: tuple[str, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def _check_names(self) -> Self:
        if len(set(self.etabs_unique_names)) != len(self.etabs_unique_names):
            raise ValueError("la columna del tipo de zapata repite un Unique Name")
        return self


class TemplateFooting(_Input):
    """Tipo de zapata: sus dimensiones y mallas se aplican a cada nudo de apoyo de ETABS que lista su columna
    (column.etabs_unique_names, D-055, D-168)."""

    @model_validator(mode="before")
    @classmethod
    def _names_in_column(cls, data: Any) -> Any:
        """Los Unique Name van en la columna desde D-168: la lista al nivel de la zapata se rechaza con dónde va."""
        if isinstance(data, dict) and "etabs_unique_names" in data:
            raise ValueError(f"el tipo de zapata '{data.get('id', '')}' declara etabs_unique_names en la zapata: van en "
                             "column.etabs_unique_names, como en la zapata combinada (D-168)")
        return data

    id: str = Field(min_length=1)
    quantity: PositiveInt  # D-159: por nudo; el tipo (su grupo) suma la de sus nudos
    lx: PositiveFloat
    ly: PositiveFloat
    h: PositiveFloat
    cover: PositiveFloat
    fill_height: NonNegativeFloat
    pedestal_height: NonNegativeFloat
    surcharge_dead_kNm2: NonNegativeFloat
    surcharge_live_kNm2: NonNegativeFloat
    column: TemplateFootingColumn
    bottom: Mat
    top: Mat | None


class LoadsSource(_Input):
    """De dónde salen las cargas de cada tipo de una zapata combinada (D-084): del Excel de ETABS de ese tipo
    ("etabs") o de la plantilla ("json", en columns[].loads)."""

    service: Literal["etabs", "json"] = "etabs"
    factored: Literal["etabs", "json"] = "etabs"


class TemplateCombinedColumn(_Input):
    """Columna de una zapata combinada en la plantilla: la del proyecto (D-080), con el Unique Name del nudo de ETABS
    del que salen sus reacciones; loads trae solo los casos de los tipos que vienen de la plantilla. property_lines, los
    linderos de la columna, solo en la plantilla de diseño (D-154)."""

    id: str = Field(min_length=1)
    etabs_unique_name: str = Field(min_length=1)
    cx: PositiveFloat
    cy: PositiveFloat
    x: float
    y: float
    dowels: Dowels | None = None
    band: dict[str, Any] | None = None
    band_top: dict[str, Any] | None = None
    property_lines: dict[Side, NonNegativeFloat] | None = None
    loads: tuple[dict[str, Any], ...] = ()


class TemplateCombinedFooting(_Input):
    """Zapata combinada de la plantilla (D-084): la del proyecto con columnas de ETABS y el origen de cada tipo de carga.
    El armado y la geometría se validan con el proyecto que se genera."""

    id: str = Field(min_length=1)
    lx: PositiveFloat | None = None  # sin plan; con plan, se calculan (D-164)
    ly: PositiveFloat | None = None
    h: PositiveFloat
    cover: PositiveFloat
    fill_height: NonNegativeFloat
    pedestal_height: NonNegativeFloat
    surcharge_dead_kNm2: NonNegativeFloat
    surcharge_live_kNm2: NonNegativeFloat
    loads_source: LoadsSource = LoadsSource()
    min_steel_exception: bool  # D-123
    quantity: PositiveInt  # D-159: las veces que se construye; la cartilla se reporta por unidad y por las N unidades
    columns: tuple[TemplateCombinedColumn, ...] = Field(min_length=2)  # D-163
    bottom: dict[str, Any]
    top: dict[str, Any] | None = None
    stirrups: dict[str, Any] | None = None
    skin: dict[str, Any] | None = None
    deep_beam: bool = False
    beam: dict[str, Any] | None = None
    principal_direction: Literal["x", "y"] = "x"  # eje global de la viga (D-094); las fuerzas de ETABS no se tocan
    plan: dict[str, Any] | None = None  # D-164: planta trapezoidal o en T/L; se valida con el proyecto

    @model_validator(mode="after")
    def _check_sources(self) -> Self:
        rectangle = self.lx is not None and self.ly is not None
        planned = self.plan is not None and self.lx is None and self.ly is None
        if not ((self.plan is None and rectangle) or planned):
            raise ValueError(f"la zapata combinada '{self.id}' declara lx y ly o plan (D-164), no los dos")
        _check_loads_source(f"de la zapata combinada '{self.id}'", self.columns, self.loads_source)
        if any(column.property_lines is not None for column in self.columns):
            raise ValueError(f"la zapata combinada '{self.id}' declara property_lines: los linderos son del diseño (D-154); en la "
                             "verificacion los controlan las dimensiones de la zapata y la posicion de las columnas")
        return self

    def etabs_kinds(self) -> tuple[str, ...]:
        """Los tipos de carga que salen de los Excel de ETABS."""
        return _etabs_kinds(self.loads_source)


def _check_loads_source(where: str, columns: tuple["TemplateCombinedColumn", ...], source: LoadsSource) -> None:
    """Cada columna trae en loads justo los tipos que loads_source pide de la plantilla, y los nudos son distintos
    (D-084, D-112)."""
    sources = {"service": source.service, "factored": source.factored}
    for column in columns:
        kinds = {load.get("kind") for load in column.loads}
        for kind, origin in sources.items():
            if origin == "json" and kind not in kinds:
                raise ValueError(f"la columna '{column.id}' {where} no trae casos '{kind}' y loads_source los pide de la plantilla")
            if origin == "etabs" and kind in kinds:
                raise ValueError(f"la columna '{column.id}' {where} trae casos '{kind}' que loads_source toma de ETABS")
    names = [column.etabs_unique_name for column in columns]
    if len(set(names)) != len(names):
        raise ValueError(f"dos columnas {where} tienen el mismo Unique Name")


def _etabs_kinds(source: LoadsSource) -> tuple[str, ...]:
    return tuple(kind for kind in ("service", "factored") if getattr(source, kind) == "etabs")


class LoadFactors(_Input):
    """Factores de carga muerta y viva de una combinación de ETABS (D-054, D-057) y si incluye sismo (D-070); salen del
    Excel de combinaciones (D-137)."""

    dead: NonNegativeFloat
    live: NonNegativeFloat
    seismic: bool = False


class EtabsFootingTemplate(_Input):
    """Plantilla de zapatas: lo que las tablas de reacciones de ETABS no traen. Las combinaciones que entran y sus factores
    de carga muerta y viva (que se aplican al peso propio, al relleno y a las sobrecargas, D-054, D-057) vienen del Excel
    de combinaciones declarado en etabs_files.combinations (D-137)."""

    @model_validator(mode="before")
    @classmethod
    def _layout(cls, data: Any) -> Any:
        """concrete, reinforcement_steel y soil de la entrada a la estructura interna (D-139)."""
        return internal(data)


    description: str
    profile: str
    seismic: SeismicFacts
    materials: Materials
    soil: dict[str, float]
    footings: tuple[TemplateFooting, ...] = ()
    combined_footings: tuple[TemplateCombinedFooting, ...] = ()
    min_clear_spacing: PositiveFloat | None = None  # D-156: pasa al proyecto
    detailing: dict[str, float] | None = None  # D-125: pasa al proyecto y se valida con él
    drawing: dict[str, float] | None = None  # D-126: pasa al proyecto y se valida con él
    etabs_files: FootingEtabsFiles | None = None

    @model_validator(mode="after")
    def _check_names(self) -> Self:
        if not self.footings and not self.combined_footings:
            raise ValueError("la plantilla debe tener al menos una zapata aislada (footings) o combinada (combined_footings)")
        names = [name for footing in self.footings for name in footing.column.etabs_unique_names]
        names += [column.etabs_unique_name for footing in self.combined_footings for column in footing.columns]
        if len(set(names)) != len(names):
            raise ValueError("un Unique Name aparece en dos zapatas")
        return self


class TemplateColumns(_Input):
    """Columnas de la misma sección: los Unique Name de sus nudos de apoyo en ETABS y la sección cx × cy (D-069)."""

    etabs_unique_names: tuple[str, ...] = Field(min_length=1)
    cx: PositiveFloat
    cy: PositiveFloat


class TemplateCombinedPair(_Input):
    """Un par de columnas en zapata combinada dentro del diseño por tipologías (D-153): el id de la zapata, los Unique
    Name de sus dos nudos (que deben estar en columns, de donde sale su sección), la dirección principal (el eje global de
    la viga que las une) y lo propio del par sobre combined_design de la plantilla (por ejemplo placement_case, shape o
    los voladizos máximos). Las posiciones salen de la tabla de coordenadas de ETABS."""

    id: str = Field(min_length=1)
    etabs_unique_names: tuple[str, str]
    principal_direction: Literal["x", "y"]
    design: dict[str, Any] = Field(default_factory=dict)
    property_lines: dict[str, dict[Side, NonNegativeFloat]] = Field(default_factory=dict)  # por Unique Name (D-154)

    @model_validator(mode="after")
    def _check_lines(self) -> Self:
        unknown = sorted(set(self.property_lines) - set(self.etabs_unique_names))
        if unknown:
            raise ValueError(f"property_lines del par '{self.id}' nombra Unique Name que no son del par: {', '.join(unknown)}")
        return self


# Lo que las combinadas toman del bloque design de las tipologías (D-153): un solo f'c para toda la cimentación y los
# mismos precios.
SHARED_DESIGN = ("fc_options", "prices")


class EtabsFootingDesignTemplate(_Input):
    """Plantilla de diseño de zapatas por tipologías: el bloque design y las columnas; la asignación a tipologías la
    hace el diseño (D-069). soil y design se validan con el proyecto de diseño que se genera. Solo entran los Unique Name
    de columns; exclude_unique_names quita algunos de ellos sin borrarlos de su grupo (D-111). combined_pairs declara los
    pares de columnas que van en zapata combinada, diseñadas con combined_design (D-153): sus nudos salen de las
    tipologías aisladas."""

    @model_validator(mode="before")
    @classmethod
    def _layout(cls, data: Any) -> Any:
        """concrete, reinforcement_steel y soil de la entrada a la estructura interna (D-139)."""
        return internal(data)


    description: str
    profile: str
    seismic: SeismicFacts
    materials: dict[str, Any]
    soil: dict[str, float]
    design: dict[str, Any]
    columns: tuple[TemplateColumns, ...] = Field(min_length=1)
    exclude_unique_names: tuple[str, ...] = ()
    combined_design: dict[str, Any] | None = None  # D-153: lo común de las combinadas (sin fc_options ni prices)
    combined_pairs: tuple[TemplateCombinedPair, ...] = ()  # D-153
    min_clear_spacing: PositiveFloat | None = None  # D-156: pasa al proyecto de diseño
    curve: dict[str, Any] | None = None  # D-165: la curva costo–N desde ETABS; pasa al proyecto y se valida con él
    typology_alerts: dict[str, Any] | None = None  # D-172: pasa al proyecto de diseño y se valida con él
    etabs_files: FootingEtabsFiles | None = None
    detailing: dict[str, float] | None = None  # D-127: pasa al proyecto de diseño y se valida con él
    drawing: dict[str, float] | None = None  # D-127: pasa al proyecto de diseño y se valida con él

    @model_validator(mode="after")
    def _check_names(self) -> Self:
        names = [name for group in self.columns for name in group.etabs_unique_names]
        if len(set(names)) != len(names):
            raise ValueError("un Unique Name aparece en dos grupos de columnas")
        unknown = sorted(set(self.exclude_unique_names) - set(names))
        if unknown:
            raise ValueError(f"exclude_unique_names nombra Unique Name que no estan en columns: {', '.join(unknown)}")
        paired = [name for pair in self.combined_pairs for name in pair.etabs_unique_names]
        if len(set(paired)) != len(paired):
            raise ValueError("un Unique Name aparece en dos pares de combined_pairs")
        outside = sorted(set(paired) - set(names))
        if outside:
            raise ValueError(f"combined_pairs nombra Unique Name que no estan en columns (de alli sale su seccion): {', '.join(outside)}")
        excluded = sorted(set(paired) & set(self.exclude_unique_names))
        if excluded:
            raise ValueError(f"combined_pairs nombra Unique Name excluidos: {', '.join(excluded)}")
        if set(names) <= set(self.exclude_unique_names):
            raise ValueError("exclude_unique_names quita todos los Unique Name de columns")
        if self.combined_pairs and self.combined_design is None:
            raise ValueError("combined_pairs necesita el bloque combined_design (D-153)")
        if any(set(pair.design) & set(SHARED_DESIGN) for pair in self.combined_pairs) or (
                self.combined_design is not None and set(self.combined_design) & set(SHARED_DESIGN)):
            raise ValueError(f"combined_design y los pares no declaran {' ni '.join(SHARED_DESIGN)}: las combinadas usan los de "
                             "design (un solo f'c para toda la cimentacion, D-153)")
        return self



class EtabsCombinedDesignTemplate(_Input):
    """Plantilla del diseño de una zapata combinada desde ETABS (D-112, enfoque 1): el proyecto de diseño
    (D-107) con cada columna ligada al Unique Name de su nudo; las cargas de los tipos que loads_source toma de ETABS
    salen de los Excel y las demás, de columns[].loads. combined_design, soil y materials se validan con el proyecto de
    diseño que se genera; placement_case nombra la combinación de ETABS (como la escribe el importador)."""

    @model_validator(mode="before")
    @classmethod
    def _layout(cls, data: Any) -> Any:
        """concrete, reinforcement_steel y soil de la entrada a la estructura interna (D-139)."""
        return internal(data)


    description: str
    profile: str
    seismic: SeismicFacts
    materials: dict[str, Any]
    soil: dict[str, float]
    principal_direction: Literal["x", "y"] = "x"
    quantity: PositiveInt  # D-159: las veces que se construye; la cartilla se reporta por unidad y por las N unidades
    loads_source: LoadsSource = LoadsSource()
    combined_design: dict[str, Any]
    columns: tuple[TemplateCombinedColumn, ...] = Field(min_length=2)  # D-163
    etabs_files: FootingEtabsFiles | None = None
    detailing: dict[str, float] | None = None  # D-127: pasa al proyecto de diseño y se valida con él
    drawing: dict[str, float] | None = None  # D-127: pasa al proyecto de diseño y se valida con él

    @model_validator(mode="after")
    def _check(self) -> Self:
        if any(column.dowels is not None or column.band is not None or column.band_top is not None for column in self.columns):
            raise ValueError("el diseño de la zapata combinada propone los pasadores, el band y el band superior: no se declaran "
                             "en columns")
        _check_loads_source("del diseño de la zapata combinada", self.columns, self.loads_source)
        return self

    def etabs_kinds(self) -> tuple[str, ...]:
        """Los tipos de carga que salen de los Excel de ETABS."""
        return _etabs_kinds(self.loads_source)


class TemplatePile(_Input):
    """Un pilote de la plantilla de cabezales (D-138): su centro respecto al centroide del cabezal y, si las cargas salen
    de los pilotes, el Unique Name del elemento de ETABS que lo modela y el ángulo de su eje local 2 respecto a X global
    (grados; 0 por omisión: eje 2 = X, eje 3 = Y)."""

    id: str = Field(min_length=1)
    x: float
    y: float
    etabs_unique_name: str | None = Field(default=None, min_length=1)
    angle: float = 0.0


def _check_cap_source(cap: str, from_piles: bool, station: float | None, piles: tuple[TemplatePile, ...]) -> None:
    """Con cargas de la columna, ni etabs_station ni Unique Name en los pilotes; con las de los pilotes, ambos (D-138)."""
    if not from_piles:
        if station is not None or any(pile.etabs_unique_name is not None for pile in piles):
            raise ValueError(f"el cabezal '{cap}' declara loads_from = column: sus pilotes no llevan etabs_unique_name ni "
                             "el cabezal etabs_station")
        return
    if not all(pile.etabs_unique_name is not None for pile in piles):
        raise ValueError(f"el cabezal '{cap}' toma las cargas de los pilotes: todos llevan etabs_unique_name")
    if station is None:
        raise ValueError(f"el cabezal '{cap}' toma las cargas de los pilotes: declara etabs_station (m)")


def _check_one_source(caps: tuple[Any, ...]) -> None:
    if len({cap.loads_from for cap in caps}) > 1:
        raise ValueError("todos los cabezales de la plantilla toman las cargas de la misma fuente: la columna o los pilotes")


class TemplateCapColumn(Column):
    """Una columna del cabezal en la plantilla (D-143): id, sección y ubicación como en el cabezal, column_unique_name
    (obligatorio), el Unique Name declarado de la columna en ETABS, y angle, el del eje local 2 respecto a X global
    (grados; con las cargas de los pilotes, para leer sus fuerzas en "Element Forces - Columns"); cover, opcional, su
    recubrimiento hasta el estribo (mm, D-210)."""

    id: str = Field(min_length=1)
    column_unique_name: str = Field(min_length=1)
    angle: float = 0.0
    cover: PositiveFloat | None = None


class TemplatePileCap(_Input):
    """Un cabezal de la plantilla (D-138, D-143): el cuerpo del cabezal del proyecto sin cargas (se valida al armar el
    proyecto), sus columnas con su Unique Name, y loads_from (obligatorio), de dónde salen las cargas: de las columnas
    (column), con esos Unique Name en "Joint Reactions"; o de los pilotes (piles), con el Unique Name de cada uno y
    etabs_station, la estación (en m, como la escribe ETABS) de la que se toman sus fuerzas en "Element Forces - Columns".
    Con las cargas de los pilotes, column_station (opcional) toma de esa misma tabla las fuerzas de cada columna en esa
    estación (su base), solo mayoradas, para el aplastamiento y las secciones que las necesitan. Con la tabla de
    coordenadas (Joint Location), la primera columna ubica el cabezal en la planta de localización. Declara todos sus
    campos (extra = forbid, como el resto de la entrada): un campo mal escrito se rechaza al leer la plantilla."""

    id: str = Field(min_length=1)
    quantity: PositiveInt  # D-159: las veces que se construye; la cartilla se reporta por unidad y por las N unidades
    loads_from: Literal["column", "piles"]
    etabs_station: float | None = None
    column_station: float | None = None
    lx: PositiveFloat
    ly: PositiveFloat
    h: PositiveFloat
    cover: PositiveFloat
    bottom_cover: PositiveFloat
    fill_height: NonNegativeFloat
    pedestal_height: NonNegativeFloat
    surcharge_dead_kNm2: NonNegativeFloat
    surcharge_live_kNm2: NonNegativeFloat
    columns: tuple[TemplateCapColumn, ...] = Field(min_length=1)
    bottom: Mat
    top: Mat | None
    pile: PileType
    mislocation_mm: NonNegativeFloat
    reactions_include_weight: bool | None = None
    piles: tuple[TemplatePile, ...] = Field(min_length=1)
    clipped_corners: tuple[dict[str, Any], ...] = ()

    @property
    def from_piles(self) -> bool:
        return self.loads_from == "piles"

    @model_validator(mode="after")
    def _check_source(self) -> Self:
        _check_cap_source(self.id, self.from_piles, self.etabs_station, self.piles)
        if not self.from_piles and self.column_station is not None:
            raise ValueError(f"el cabezal '{self.id}' declara loads_from = column: column_station solo va con las cargas de los "
                             "pilotes")
        names = [column.column_unique_name for column in self.columns]
        if len(names) != len(set(names)):
            raise ValueError(f"el cabezal '{self.id}' repite un column_unique_name")
        return self


class EtabsPileCapTemplate(_Input):
    """Plantilla de cabezales de ETABS (D-138): lo que ETABS no trae (perfil, materiales, suelo y datos geotécnicos de
    los pilotes, geometría, pilotes y armado) y los Excel. Todos los cabezales toman las
    cargas de la misma fuente: de la columna (tablas Joint Reactions) o de los pilotes (tablas Element Forces - Columns)."""

    @model_validator(mode="before")
    @classmethod
    def _layout(cls, data: Any) -> Any:
        """concrete, reinforcement_steel y soil de la entrada a la estructura interna (D-139)."""
        return internal(data)


    description: str
    profile: str
    seismic: SeismicFacts
    materials: Materials
    soil: dict[str, Any]
    pile_caps: tuple[TemplatePileCap, ...] = Field(min_length=1)
    detailing: dict[str, float] | None = None
    drawing: dict[str, float] | None = None
    etabs_files: FootingEtabsFiles | None = None

    @model_validator(mode="after")
    def _check_source(self) -> Self:
        _check_one_source(self.pile_caps)
        return self

    @property
    def from_piles(self) -> bool:
        return self.pile_caps[0].from_piles


class TemplateDesignCap(_Input):
    """Un cabezal de la plantilla de diseño (D-141): como el del proyecto de diseño, sin cargas, con column_unique_name
    (obligatorio) y, con cargas de los pilotes, el Unique Name de cada pilote y etabs_station, como en la plantilla de
    verificación (D-138). Con cargas de la columna no lleva pilotes: el diseño los elige."""

    id: str = Field(min_length=1)
    quantity: PositiveInt  # D-159: las veces que se construye; la cartilla se reporta por unidad y por las N unidades
    loads_from: Literal["column", "piles"]
    column_unique_name: str = Field(min_length=1)
    etabs_station: float | None = None
    column: dict[str, float]
    piles: tuple[TemplatePile, ...] = ()
    reactions_include_weight: bool | None = None
    clipped_corners: tuple[dict[str, Any], ...] = ()

    @property
    def from_piles(self) -> bool:
        return self.loads_from == "piles"

    @model_validator(mode="after")
    def _check_source(self) -> Self:
        if not self.from_piles and self.piles:
            raise ValueError(f"el cabezal '{self.id}' declara loads_from = column: el diseño elige los pilotes, no se declaran")
        _check_cap_source(self.id, self.from_piles, self.etabs_station, self.piles)
        return self


class EtabsPileCapDesignTemplate(_Input):
    """Plantilla del diseño de cabezales desde ETABS (D-141): el proyecto de diseño con cada cabezal ligado a su columna
    (o a sus pilotes) de ETABS. pile_cap_design, soil y materials se validan con el proyecto de diseño que se genera."""

    @model_validator(mode="before")
    @classmethod
    def _layout(cls, data: Any) -> Any:
        """concrete, reinforcement_steel y soil de la entrada a la estructura interna (D-139)."""
        return internal(data)

    description: str
    profile: str
    seismic: SeismicFacts
    materials: dict[str, Any]
    soil: dict[str, Any]
    pile_cap_design: dict[str, Any]
    caps: tuple[TemplateDesignCap, ...] = Field(min_length=1)
    detailing: dict[str, float] | None = None
    drawing: dict[str, float] | None = None
    etabs_files: FootingEtabsFiles | None = None

    @model_validator(mode="after")
    def _check_source(self) -> Self:
        _check_one_source(self.caps)
        return self

    @property
    def from_piles(self) -> bool:
        return self.caps[0].from_piles
