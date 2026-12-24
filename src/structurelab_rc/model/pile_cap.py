"""Cabezal de una o varias columnas sobre un grupo de pilotes (D-138, D-143). Geometría en mm y fuerzas en kN y kN·m al
declarar, convertidas a N y N·mm al cargar.

El cabezal comparte con la zapata aislada (model/footing.py, FootingBody) su planta, espesor, mallas, relleno, pedestal y
sobrecargas; sus columnas van en columns. cover es el recubrimiento libre de las caras laterales y la superior;
bottom_cover, el de la cara inferior a la malla inferior, que queda sobre la cabeza de los pilotes (mayor que su
empotramiento).

Las cargas llegan de las columnas (columns[].loads, como en la zapata, D-052) o de cada pilote (piles[].loads), según
loads_from.
Las de un pilote son la acción del pilote sobre el cabezal en su cabeza, en ejes globales: P positiva en compresión del
pilote (empuja el cabezal hacia arriba), Vx y Vy la fuerza horizontal y Mx, My el momento (regla de la mano derecha).
"""

import math
from typing import Any, ClassVar, Literal, Self

from pydantic import (
    Field,
    NonNegativeFloat,
    PositiveFloat,
    PositiveInt,
    SerializerFunctionWrapHandler,
    field_validator,
    model_serializer,
    model_validator,
)

from structurelab_rc.model.footing import N_MM3_PER_KN_M3, N_PER_KN, BandLayer, Column, FootingBody, FootingLoad, _Input
from structurelab_rc.model.reinforcement import BarEnd
from structurelab_rc.model.scenarios import proportional_groups

MAX_PILES = 16  # alcance: cabezales de hasta 16 pilotes (decisión del usuario, D-152)
_PROVISIONAL_SPACING = 300.0  # mm: la malla provisional del cabezal con method = stm, que el STM reemplaza (D-201)


class PileCapSoil(_Input):
    """Suelo de los cabezales (bloque soil del proyecto, como en las zapatas; D-138): pesos unitarios del concreto y del
    relleno (kN/m³) y los datos geotécnicos de los pilotes para las cargas de servicio: capacidades admisibles a
    compresión (obligatoria), tracción y lateral (opcionales: si un caso las necesita y faltan, la revisión queda
    INCOMPLETE), el aumento de las capacidades en las combinaciones con sismo (1.0 si no se declara), la eficiencia del
    grupo y la excentricidad máxima de la resultante en las combinaciones de servicio sin sismo (D+L)."""

    unit_weight_concrete: PositiveFloat = Field(validation_alias="unit_weight_concrete_kNm3")
    unit_weight_fill: NonNegativeFloat = Field(validation_alias="unit_weight_fill_kNm3")
    pile_capacity_compression: PositiveFloat = Field(validation_alias="pile_capacity_compression_kN")
    pile_capacity_tension: NonNegativeFloat | None = Field(default=None, validation_alias="pile_capacity_tension_kN")
    pile_capacity_lateral: NonNegativeFloat | None = Field(default=None, validation_alias="pile_capacity_lateral_kN")
    seismic_capacity_factor: float = Field(default=1.0, ge=1.0)
    group_efficiency: float = Field(gt=0, le=1)
    max_eccentricity: NonNegativeFloat = Field(validation_alias="max_eccentricity_mm")

    @field_validator("unit_weight_concrete", "unit_weight_fill")
    @classmethod
    def _kn_m3_to_n_mm3(cls, value: float) -> float:
        return value * N_MM3_PER_KN_M3

    @field_validator("pile_capacity_compression", "pile_capacity_tension", "pile_capacity_lateral")
    @classmethod
    def _kn_to_n(cls, value: float | None) -> float | None:
        return None if value is None else value * N_PER_KN

    def factor(self, seismic: bool) -> float:
        """Aumento de las capacidades del caso: seismic_capacity_factor si incluye sismo, si no 1.0."""
        return self.seismic_capacity_factor if seismic else 1.0


class PileAnchorage(_Input):
    """Las barras del pilote ancladas en el cabezal (D-201): el tirante vertical del STM sobre el pilote."""

    designation: str = Field(min_length=1)
    count: PositiveInt


class PileType(_Input):
    """El pilote del cabezal: sección circular (size = diámetro) o cuadrada (size = lado) y empotramiento en el cabezal.
    Sus capacidades van en el suelo (PileCapSoil). anchorage: las barras del pilote ancladas en el cabezal (opcional; el
    STM las pide si el modelo tiene un tirante vertical sobre el pilote, D-201). cover: el recubrimiento de esas barras hasta su
    refuerzo transversal (mm); sin él, el mínimo del perfil: con él se ubican para acomodar entre ellas las franjas (D-221)."""

    shape: Literal["circular", "square"]
    size: PositiveFloat
    embedment: NonNegativeFloat
    anchorage: PileAnchorage | None = None
    cover: PositiveFloat | None = None

    @model_serializer(mode="wrap")
    def _without_empty_cover(self, handler: SerializerFunctionWrapHandler) -> dict[str, object]:
        """Sin recubrimiento declarado, el campo no se escribe (D-221)."""
        data: dict[str, object] = handler(self)
        if self.cover is None:
            data.pop("cover", None)
        return data

    @property
    def side(self) -> float:
        """Lado del cuadrado de igual área (ACI 13.2.7.3, NSR-10 C.15.3), para el perímetro de punzonamiento, en mm."""
        return self.size if self.shape == "square" else self.size * math.sqrt(math.pi) / 2


class Pile(_Input):
    """Un pilote: centro (x, y) respecto al centroide del cabezal, en mm, y, si las cargas llegan de los pilotes, su
    acción sobre el cabezal en cada caso."""

    id: str = Field(min_length=1)
    x: float
    y: float
    loads: tuple[FootingLoad, ...] = ()


_ON_EDGE = 1e-9  # mm²: tolerancia del producto cruz para un punto sobre el borde
Corner = Literal["+x+y", "-x+y", "-x-y", "+x-y"]
_CORNER_SIGNS: dict[str, tuple[float, float]] = {"-x-y": (-1.0, -1.0), "+x-y": (1.0, -1.0), "+x+y": (1.0, 1.0), "-x+y": (-1.0, 1.0)}


class CornerClip(_Input):
    """Una esquina recortada del cabezal (D-141): la esquina y lo que el recorte quita de cada borde, along_x sobre el
    borde paralelo a X y along_y sobre el paralelo a Y, en mm. El recorte es la recta que une esos dos puntos."""

    corner: Corner
    along_x: PositiveFloat
    along_y: PositiveFloat


def _inside_convex(outline: tuple[tuple[float, float], ...], point: tuple[float, float]) -> bool:
    """Si el punto queda dentro del polígono convexo (en sentido antihorario) o en su borde."""
    count = len(outline)
    return all((outline[(i + 1) % count][0] - outline[i][0]) * (point[1] - outline[i][1])
               - (outline[(i + 1) % count][1] - outline[i][1]) * (point[0] - outline[i][0]) >= -_ON_EDGE for i in range(count))


class Starter(_Input):
    """Un grupo de barras verticales que entra al cabezal bajo una columna (D-213): las barras de la columna o los pasadores,
    con su única ubicación, que leen el modelo, los anclajes, el despiece, los planos y la memoria: la cota de su extremo
    inferior (foot, el exterior del gancho, en mm sobre la cara inferior), la distancia del eje de la columna a su línea en x
    y en y, hacia dónde va la pata (None: no hay pata o no cabe) y si toma la tracción de la columna. rise: lo que suben, sobre
    foot, las barras con la pata a lo largo de y cuando se cruza con las de x (D-221; 0, todas a la misma cota)."""

    group: Literal["column", "dowels"]
    designation: str
    count: PositiveInt
    end: BarEnd
    foot: float
    line: tuple[float, float]
    leg: Literal["inward", "outward"] | None
    tension: bool
    rise: NonNegativeFloat = 0.0

    @property
    def seat(self) -> float:
        """La cota de los ganchos más altos del grupo: con ella se miden los anclajes de todas sus barras (D-221)."""
        return self.foot + self.rise

    @property
    def title(self) -> str:
        """El rótulo del grupo en la cartilla, los planos y la memoria."""
        return "barras de la columna" if self.group == "column" else "pasadores"


class CapColumn(Column):
    """Una columna del cabezal (D-143): id, sección cx × cy centrada en (offset_x, offset_y) respecto al centroide del
    cabezal, sus pasadores y sus cargas (loads). Con loads_from = column son las fuerzas de la columna en su base; con
    loads_from = piles son opcionales y solo mayoradas: dan la carga de la columna para el aplastamiento, los pasadores y
    las secciones que la necesitan (si faltan, esas revisiones quedan INCOMPLETE). cover es el recubrimiento de la columna
    hasta su estribo, en mm (D-210): ubica la línea de sus barras en el STM; sin él, el mínimo del perfil con aviso. starters,
    los grupos de barras que entran al cabezal, los propone el STM (D-213): no se declaran."""

    id: str = Field(min_length=1)
    loads: tuple[FootingLoad, ...] = ()
    cover: PositiveFloat | None = None
    starters: tuple[Starter, ...] = ()

    @model_validator(mode="before")
    @classmethod
    def _starters_are_proposed(cls, data: Any) -> Any:
        if isinstance(data, dict) and data.get("starters"):
            raise ValueError(f"la columna '{data.get('id', '')}' declara starters: los propone el STM con sus barras (bars) y los "
                             "pasadores (D-213)")
        return data

    @model_serializer(mode="wrap")
    def _without_empty_cover(self, handler: SerializerFunctionWrapHandler) -> dict[str, object]:
        """Sin recubrimiento, barras ni grupos propuestos, los campos no se escriben (D-203, D-210, D-213)."""
        data: dict[str, object] = handler(self)
        for key in ("bars", "cover", "starters"):
            if not getattr(self, key):
                data.pop(key, None)
        return data

    @property
    def area(self) -> float:
        return self.cx * self.cy


class CapBandOverride(_Input):
    """Barras fijadas por el usuario para la franja del tirante cuyo eje pasa a menos de media separación de malla del
    punto (en planta, mm), como en 2D (D-194, D-201); layers opcional (D-197)."""

    point: tuple[float, float]
    designation: str = Field(min_length=1)
    count: PositiveInt
    layers: PositiveInt | None = None


class CapStmReinforcement(_Input):
    """El refuerzo que propone el STM del cabezal (D-201): barras permitidas, número mínimo por franja, capas máximas de
    una franja (D-197), separación libre, extremo de las barras y anulaciones por posición."""

    bars: tuple[str, ...] = Field(default=("#5", "#6", "#7", "#8", "#9", "#10"), min_length=1)
    min_count: PositiveInt = 2
    max_layers: PositiveInt = 3
    clear_spacing: PositiveFloat = 50.0
    end: BarEnd | None = None  # D-203: sin declarar, automático por franja; declarado, fijo
    overrides: tuple[CapBandOverride, ...] = ()


class CapStmOptions(_Input):
    """El STM del cabezal (D-200, D-201): separación máxima de la malla de nudos (300 mm por omisión, por las mediciones de
    D-198), fracción de longitud de nudo (D-188), optimización geométrica (D-189), tope de la GO (s), desvío máximo (°)
    de una cadena de tirantes (D-196) y de un tirante vertical y el refuerzo que propone (D-201). Siempre es un modelo por
    escenario con las franjas envolventes (D-202): combinations se puede omitir y solo admite scenarios (D-218)."""

    grid_spacing: PositiveFloat = 300.0
    joint_fraction: NonNegativeFloat = 0.06
    geometry: bool = True
    time_limit: PositiveFloat = 600.0
    chain_angle: float = Field(default=5.0, ge=0.0, lt=45.0)
    reinforcement: CapStmReinforcement = CapStmReinforcement()
    combinations: Literal["scenarios"] = "scenarios"

    @field_validator("combinations", mode="before")
    @classmethod
    def _one_model_per_scenario(cls, value: Any) -> Any:
        if value == "joint":
            raise ValueError("un cabezal no admite combinations = \"joint\": un solo modelo para todas las combinaciones propone un "
                             "refuerzo que no se puede construir (D-218); quite el campo o declare \"scenarios\"")
        return value


def _case_key(load: FootingLoad) -> tuple[float, float, bool]:
    return load.dead_factor, load.live_factor, load.seismic


class SideMesh(_Input):
    """La malla distribuida de las caras laterales de un cabezal con los pilotes en una fila, que propone el STM (D-229; ACI Tabla
    23.5.1(a)): axis, el eje de la fila; las mismas barras y la misma separación (mm) en las horizontales y en las verticales; planes, los
    planos a lo ancho. La ubicación de cada barra está en domain/pile_cap/side_mesh.py."""

    axis: Literal["x", "y"]
    designation: str = Field(min_length=1)
    spacing: PositiveFloat
    planes: int = Field(ge=2)


class PileCap(FootingBody):
    """Cabezal (D-138) de una o varias columnas (columns, D-143). mislocation es la tolerancia de mala ubicación de los
    pilotes, en mm (obligatoria en los dos perfiles; con ACI 318-25, menor que 75 mm no cumple, 13.4.1.4): con las cargas
    de las columnas aumenta los brazos y las reacciones (excentricidad accidental); con las de los pilotes, solo los brazos
    (decisión del usuario, D-138). reactions_include_weight dice, con las cargas de los pilotes, si sus reacciones ya
    incluyen el peso del cabezal, el relleno y las sobrecargas; si no, se suman repartidos por igual. loads_from declara,
    sin ambigüedad, de dónde llegan las cargas: column (loads de cada columna) o piles (loads de cada pilote). method
    (D-200): sections (por omisión, la guía CRSI) o stm, el modelo de bielas y tirantes 3D, que reemplaza el cortante en
    una y dos direcciones (ACI 13.2.6.5 y 13.4.6.5; NSR-10 C.15.5.3), con sus opciones en stm."""

    loads_from: Literal["column", "piles"]
    method: Literal["sections", "stm"] = "sections"
    stm: CapStmOptions = CapStmOptions()
    bottom_cover: PositiveFloat
    pile: PileType
    piles: tuple[Pile, ...] = Field(min_length=1)
    columns: tuple[CapColumn, ...] = Field(min_length=1)
    mislocation: NonNegativeFloat = Field(validation_alias="mislocation_mm")
    reactions_include_weight: bool | None = None
    clipped_corners: tuple[CornerClip, ...] = ()
    middle: BandLayer | None = None  # la capa intermedia que propone el STM (D-210)
    pile_layer: BandLayer | None = None  # la capa de los pilotes en tracción que propone el STM (D-225)
    side_mesh: SideMesh | None = None  # la malla de las caras laterales que propone el STM (D-229)
    allows_bands: ClassVar[bool] = True  # las franjas que propone el STM (D-201)

    @model_serializer(mode="wrap")
    def _without_empty_layer(self, handler: SerializerFunctionWrapHandler) -> dict[str, object]:
        """Las capas que no hay no se escriben: el cabezal sin ellas queda como antes de D-210, D-225 y D-229."""
        data: dict[str, object] = handler(self)
        for name in ("middle", "pile_layer", "side_mesh"):
            if getattr(self, name) is None:
                data.pop(name, None)
        return data

    @model_validator(mode="before")
    @classmethod
    def _stm_mesh(cls, data: Any) -> Any:
        """Con method = "stm" la malla no se declara: la propone el STM (decisión del usuario, D-201). Hasta el diseño, el
        cabezal lleva una malla provisional con la menor barra permitida a 300 mm, que el STM reemplaza."""
        if not isinstance(data, dict) or data.get("method") != "stm":
            return data
        if any(key in data for key in ("bottom", "top", "middle", "pile_layer", "side_mesh")):
            raise ValueError(f"el cabezal '{data.get('id', '')}' usa method = stm: la malla (bottom, top, middle, pile_layer, "
                             "side_mesh) no se declara, la propone el STM (D-201)")
        options = data.get("stm") or {}
        bars = (options.get("reinforcement") or {}).get("bars") or CapStmReinforcement().bars
        provisional = {"designation": bars[0], "spacing": _PROVISIONAL_SPACING, "end": "hook90"}
        return {**data, "bottom": {"first": "x", "x": provisional, "y": provisional}, "top": None}

    @model_validator(mode="after")
    def _check_piles(self) -> Self:
        ids = [pile.id for pile in self.piles]
        if len(ids) > MAX_PILES:
            raise ValueError(f"el cabezal '{self.id}' tiene {len(ids)} pilotes: el alcance es de hasta {MAX_PILES} (D-152)")
        if len(ids) != len(set(ids)):
            raise ValueError(f"el cabezal '{self.id}' repite un pilote")
        self._check_clips()
        outline = self.outline
        for pile in self.piles:
            if not _inside_convex(outline, (pile.x, pile.y)) or abs(pile.x) >= self.lx / 2 or abs(pile.y) >= self.ly / 2:
                raise ValueError(f"el pilote '{pile.id}' del cabezal '{self.id}' queda fuera del cabezal")
        self._check_columns()
        if self.bottom_cover <= self.pile.embedment:
            raise ValueError(f"en el cabezal '{self.id}' bottom_cover debe ser mayor que el empotramiento de los pilotes: "
                             "la malla inferior va sobre su cabeza")
        if self.bottom_cover + self.cover >= self.h:
            raise ValueError(f"los recubrimientos del cabezal '{self.id}' no dejan espacio para las mallas")
        self._check_loads()
        if self.method != "stm" and (self.bottom.bands or (self.top is not None and self.top.bands)):
            raise ValueError(f"el cabezal '{self.id}' declara franjas (bands): solo las propone el STM (method = stm, D-201)")
        if self.method != "stm" and self.middle is not None:
            raise ValueError(f"el cabezal '{self.id}' declara la capa intermedia (middle): solo la propone el STM (D-210)")
        if self.method != "stm" and self.pile_layer is not None:
            raise ValueError(f"el cabezal '{self.id}' declara la capa de los pilotes (pile_layer): solo la propone el STM (D-225)")
        if self.method != "stm" and self.side_mesh is not None:
            raise ValueError(f"el cabezal '{self.id}' declara la malla lateral (side_mesh): solo la propone el STM (D-229)")
        return self

    def scenarios(self) -> tuple[tuple[int, ...], ...]:
        """Los escenarios de los casos mayorados, en su orden (D-202): grupos de los proporcionales. El vector de un caso
        son las fuerzas de cada columna (o de cada pilote) y sus factores del peso y de la sobrecarga viva, que también
        cargan el modelo (D-200)."""
        rows = []
        for load, piles, columns in self.case_loads():
            if load.kind != "factored":
                continue
            owners = piles if self.from_piles else tuple(item for item in columns if item is not None)
            rows.append([value for item in owners for value in (item.p, item.vx, item.vy, item.mx, item.my)]
                        + [load.dead_factor, load.live_factor])
        return proportional_groups(rows)

    def scenario_cases(self) -> tuple[tuple[str, ...], ...]:
        """Los nombres de los casos mayorados de cada escenario (D-202)."""
        names = [load.case for load, _, _ in self.case_loads() if load.kind == "factored"]
        return tuple(tuple(names[index] for index in group) for group in self.scenarios())

    def _check_columns(self) -> None:
        """Ids únicos, cada columna dentro del contorno y sin traslaparse con otra."""
        ids = [column.id for column in self.columns]
        if len(ids) != len(set(ids)):
            raise ValueError(f"el cabezal '{self.id}' repite una columna")
        if self.clipped_corners and len(self.columns) > 1:
            raise ValueError(f"el cabezal '{self.id}' tiene esquinas recortadas y varias columnas: fuera del alcance (las "
                             "esquinas recortadas aplican solo a cabezales de una columna, D-145, D-152)")
        outline = self.outline
        for column in self.columns:
            corners = [(column.offset_x + sx * column.cx / 2, column.offset_y + sy * column.cy / 2) for sx, sy in _CORNER_SIGNS.values()]
            if not all(_inside_convex(outline, point) and abs(point[0]) <= self.lx / 2 and abs(point[1]) <= self.ly / 2
                       for point in corners):
                raise ValueError(f"la columna '{column.id}' del cabezal '{self.id}' queda fuera de su contorno")
        for index, a in enumerate(self.columns):
            for b in self.columns[index + 1 :]:
                if (abs(a.offset_x - b.offset_x) < (a.cx + b.cx) / 2 and abs(a.offset_y - b.offset_y) < (a.cy + b.cy) / 2):
                    raise ValueError(f"las columnas '{a.id}' y '{b.id}' del cabezal '{self.id}' se traslapan")

    def _check_loads(self) -> None:
        """Una sola fuente de cargas, con los mismos casos y factores en todas las columnas o en todos los pilotes; con las
        de los pilotes, reactions_include_weight, y las cargas de las columnas (opcionales) solo mayoradas y de casos de
        los pilotes."""
        with_loads = [bool(pile.loads) for pile in self.piles]
        if self.loads_from == "column":
            if not all(column.loads for column in self.columns) or any(with_loads):
                raise ValueError(f"el cabezal '{self.id}' declara loads_from = column: cada columna lleva sus cargas (loads) y "
                                 "sus pilotes no llevan cargas")
            if self.reactions_include_weight is not None:
                raise ValueError(f"reactions_include_weight del cabezal '{self.id}' solo se declara con las cargas de los pilotes")
            self._same_cases([(f"la columna '{column.id}'", column.loads) for column in self.columns], "columnas")
            return
        if not all(with_loads):
            raise ValueError(f"el cabezal '{self.id}' declara loads_from = piles: cada pilote lleva sus cargas")
        if self.reactions_include_weight is None:
            raise ValueError(f"el cabezal '{self.id}' toma las cargas de los pilotes: declara reactions_include_weight")
        self._same_cases([(f"el pilote '{pile.id}'", pile.loads) for pile in self.piles], "pilotes")
        factored = {(load.case): _case_key(load) for load in self.piles[0].loads if load.kind == "factored"}
        for column in self.columns:
            names = [load.case for load in column.loads]
            if len(names) != len(set(names)):
                raise ValueError(f"la columna '{column.id}' del cabezal '{self.id}' repite un caso de carga")
            for load in column.loads:
                if load.kind != "factored" or factored.get(load.case) != _case_key(load):
                    raise ValueError(f"con las cargas de los pilotes, la columna '{column.id}' del cabezal '{self.id}' solo lleva "
                                     "casos mayorados de los pilotes, con sus mismos factores (D-143)")

    def _same_cases(self, owners: list[tuple[str, tuple[FootingLoad, ...]]], plural: str) -> None:
        first = {(load.kind, load.case): _case_key(load) for load in owners[0][1]}
        for name, loads in owners:
            cases = {(load.kind, load.case): _case_key(load) for load in loads}
            if len(cases) != len(loads):
                raise ValueError(f"{name} del cabezal '{self.id}' repite un caso de carga")
            if cases != first:
                raise ValueError(f"los {plural} del cabezal '{self.id}' deben tener los mismos casos, con los mismos factores")

    def _check_clips(self) -> None:
        """Una esquina se recorta una vez; los recortes caben en sus bordes sin cruzarse."""
        corners = [clip.corner for clip in self.clipped_corners]
        if len(corners) != len(set(corners)):
            raise ValueError(f"el cabezal '{self.id}' recorta dos veces la misma esquina")
        taken = {"x": {1.0: 0.0, -1.0: 0.0}, "y": {1.0: 0.0, -1.0: 0.0}}  # lo recortado de cada borde: y = ±ly/2, x = ±lx/2
        for clip in self.clipped_corners:
            sx, sy = _CORNER_SIGNS[clip.corner]
            taken["x"][sy] += clip.along_x
            taken["y"][sx] += clip.along_y
        if any(value >= self.lx for value in taken["x"].values()) or any(value >= self.ly for value in taken["y"].values()):
            raise ValueError(f"los recortes de esquina del cabezal '{self.id}' no caben en sus bordes")

    @property
    def outline(self) -> tuple[tuple[float, float], ...]:
        """Contorno del cabezal en sentido antihorario, con las esquinas recortadas (D-141), en mm."""
        hx, hy = self.lx / 2, self.ly / 2
        clips: dict[str, CornerClip] = {clip.corner: clip for clip in self.clipped_corners}
        points: list[tuple[float, float]] = []
        for corner, (sx, sy) in _CORNER_SIGNS.items():
            clip = clips.get(corner)
            if clip is None:
                points.append((sx * hx, sy * hy))
                continue
            vertical, horizontal = (sx * hx, sy * (hy - clip.along_y)), (sx * (hx - clip.along_x), sy * hy)
            points.extend((vertical, horizontal) if corner in ("-x-y", "+x+y") else (horizontal, vertical))
        return tuple(points)

    @property
    def area(self) -> float:
        """Área del cabezal: el rectángulo menos los triángulos de las esquinas recortadas, en mm²."""
        return self.lx * self.ly - sum(clip.along_x * clip.along_y / 2 for clip in self.clipped_corners)

    @property
    def bottom_face_cover(self) -> float:
        return self.bottom_cover

    @property
    def column_area(self) -> float:
        """Área de las columnas (o pedestales), donde no hay relleno ni sobrecarga, en mm²."""
        return sum(column.area for column in self.columns)

    @property
    def all_columns(self) -> tuple[Column, ...]:
        return self.columns

    @property
    def band_centre(self) -> tuple[float, float] | None:
        """La franja central γs solo con una columna (D-138); con varias, la franja de cada columna (D-143)."""
        if len(self.columns) != 1:
            return None
        return self.columns[0].offset_x, self.columns[0].offset_y

    @property
    def from_piles(self) -> bool:
        """Si las cargas llegan de los pilotes (no de las columnas)."""
        return self.loads_from == "piles"

    def case_loads(self) -> list[tuple[FootingLoad, tuple[FootingLoad, ...], tuple[FootingLoad | None, ...]]]:
        """Cada caso: su carga de referencia (la de la primera columna, o la del primer pilote, para el nombre, el tipo y los
        factores), la de cada pilote (vacía con las cargas de las columnas) y la de cada columna (None si no la declara)."""
        def own(loads: tuple[FootingLoad, ...], load: FootingLoad) -> FootingLoad | None:
            return next((item for item in loads if (item.kind, item.case) == (load.kind, load.case)), None)

        source = self.piles[0].loads if self.from_piles else self.columns[0].loads
        cases = []
        for load in source:
            piles = tuple(item for pile in self.piles if (item := own(pile.loads, load)) is not None) if self.from_piles else ()
            cases.append((load, piles, tuple(own(column.loads, load) for column in self.columns)))
        return cases
