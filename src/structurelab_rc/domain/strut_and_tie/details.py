"""Datos de la verificación de bielas y tirantes con la geometría real (fase F5b-1, D-192), en mm: espesor, placas de
apoyo y de carga, refuerzo de cada tirante, malla distribuida y anulaciones de la clasificación de las bielas. En F6 los
llena la entrada del proyecto (model/strut_and_tie.py)."""

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Literal

RESTRAINT_CASES = ("a", "b", "c")  # ACI 23.5.3: (a) región continua fuera del plano; (b) concreto a cada lado ≥ ½ ancho
# de la biela; (c) biela en un nudo restringido según 15.5.2.5


@dataclass(frozen=True)
class Plate:
    """Placa de apoyo o de carga sobre un borde del dominio: los nudos del layout que toma (varios en un apoyo en tramo,
    que forma una sola zona nodal con la reacción total, D-192), su largo en el plano (ℓb), la dirección de su superficie
    (vector en el plano) y su ancho fuera del plano (None: el espesor del elemento)."""

    nodes: tuple[int, ...]
    length: float
    direction: tuple[float, float] = (1.0, 0.0)
    depth: float | None = None


@dataclass(frozen=True)
class TieBars:
    """Refuerzo declarado de un tirante: designación del catálogo y número de barras; centroid_depth, la distancia de la
    cara del concreto al centroide del refuerzo (wt = 2·centroid_depth, R23.8.1 / C-RA.4.2); el extremo (recto o gancho
    estándar), el recubrimiento libre (lateral y del extremo) y la separación libre entre barras; el número de capas, iguales
    y alineadas con el centroide en centroid_depth, y la separación libre entre ellas (D-197). count es el total. En los tirantes
    verticales del cabezal (D-213): low y high, la cota donde termina la barra por abajo y por arriba (None: hasta la cara del
    prisma menos el recubrimiento), y extra, los otros grupos de barras que toman el mismo tirante, cada uno con su anclaje
    (solo en la verificación 3D). cuts, en las franjas del cabezal (D-222): de cada extremo, su dirección en planta hacia afuera y lo que
    termina antes la barra más corta (mm); con ella se mide el anclaje."""

    designation: str
    count: int
    centroid_depth: float
    end: Literal["straight", "hook90", "hook180"] = "hook90"
    cover: float = 50.0
    clear_spacing: float = 50.0
    layers: int = 1
    layer_spacing: float = 0.0
    low: float | None = None
    high: float | None = None
    extra: "tuple[TieBars, ...]" = ()
    cuts: tuple[tuple[tuple[float, float], float], ...] = ()


@dataclass(frozen=True)
class MeshLayer:
    """Una capa del refuerzo distribuido: designación, separación (mm) y dirección (grados desde el eje x)."""

    designation: str
    spacing: float
    angle: float


@dataclass(frozen=True)
class DistributedMesh:
    """Refuerzo distribuido: las capas (una dirección o una malla ortogonal), el número de planos a través del espesor y
    la separación entre planos (mm)."""

    layers: tuple[MeshLayer, ...]
    planes: int
    plane_spacing: float


@dataclass(frozen=True)
class TieChain:
    """Tramos de tirante colineales (desvío ≤ reinforcement.chain_angle) que forman una sola barra continua (D-196): las
    barras del layout en orden, sus nudos en orden (uno más que las barras) y el mayor desvío entre tramos (grados)."""

    bars: tuple[int, ...]
    nodes: tuple[int, ...]
    deviation: float = 0.0


@dataclass(frozen=True)
class StmDetails:
    """Lo que la verificación necesita además del layout: espesor y recubrimiento (mm); placas; refuerzo de los tirantes
    (barra de la ground structure → barras); malla distribuida; la restricción lateral de las bielas según ACI 23.5.3
    (caso "a", "b" o "c"), para todo el elemento (restraint) o por biela (restrained_struts, que manda), con la que no se
    exige malla (Tabla 23.5.1, fila (c)); anulaciones del papel de las bielas (barra → "interior" o "tension"); y el
    ángulo máximo (grados) con un borde para clasificar una biela como de borde (D-192); y los grupos de nudos que forman
    un solo nudo subdividido sin placa (como B1–B2 de Wight bajo una columna; sus barras internas no son bielas, D-193);
    y las cadenas de tirantes (D-196): un tirante de una cadena se ancla solo en los extremos de la cadena."""

    thickness: float
    cover: float
    plates: tuple[Plate, ...] = ()
    ties: Mapping[int, TieBars] = field(default_factory=dict)
    mesh: DistributedMesh | None = None
    restraint: str | None = None
    restrained_struts: Mapping[int, str] = field(default_factory=dict)
    roles: Mapping[int, str] = field(default_factory=dict)
    boundary_angle: float = 10.0
    node_groups: tuple[tuple[int, ...], ...] = ()
    chains: tuple[TieChain, ...] = ()


@dataclass(frozen=True)
class AreaPlate:
    """Placa 3D de la fase F7b (D-199): un área de apoyo o de carga sobre la cara inferior o superior del prisma (la más
    cercana a sus nudos), con los nudos del layout que toma, su forma ("rectangle", lados size[0] en x y size[1] en y, o
    "circle", diámetro size[0]) en mm, y su centro en planta (None: el centroide de sus nudos; el cabezal lo da porque la
    placa toma además los nudos del modelo dentro de su área, D-204)."""

    nodes: tuple[int, ...]
    size: tuple[float, float]
    shape: Literal["rectangle", "circle"] = "rectangle"
    center: tuple[float, float] | None = None


@dataclass(frozen=True)
class SolidDetails:
    """Lo que la verificación 3D necesita además del layout (F7b, D-199): recubrimiento (mm); placas 3D; refuerzo de los
    tirantes; la restricción lateral declarada de las bielas (ACI 23.5.3, como en StmDetails; sin declaración se evalúa
    23.5.3(b) automáticamente); los papeles declarados de las bielas (barra → "boundary", "interior" o "tension"; en 3D
    una biela solo es de borde por declaración, decisión del usuario); las cadenas de tirantes (D-196); confinement:
    False toma βc = 1 en todas las placas (la hipótesis conservadora de MNL-17 E5); y diagonal_tension: True si el
    elemento cumple el límite de cortante de ACI 23.4.4 (el cabezal, D-200), con lo que las bielas interiores sin malla
    van con la fila (e) de la Tabla 23.4.3(a) en el perfil que la tiene; mesh, la malla distribuida en el plano vertical del modelo y
    thickness, el ancho del elemento perpendicular a él (mm), si los pilotes están en una fila (D-229)."""

    cover: float
    plates: tuple[AreaPlate, ...] = ()
    ties: Mapping[int, TieBars] = field(default_factory=dict)
    restraint: str | None = None
    restrained_struts: Mapping[int, str] = field(default_factory=dict)
    roles: Mapping[int, str] = field(default_factory=dict)
    chains: tuple[TieChain, ...] = ()
    confinement: bool = True
    diagonal_tension: bool = False
    mesh: DistributedMesh | None = None
    thickness: float = 0.0
