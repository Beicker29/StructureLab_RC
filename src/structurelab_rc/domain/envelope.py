"""Envolvente de un diagrama de momento y cortante (D-095, D-104): en cada posición, el máximo y el mínimo de los casos,
los extremos globales con su caso y las secciones críticas con sus valores exactos. Neutra: la usan las zapatas
combinadas y el muro de contención (D-175), cada uno con sus propias funciones de M y V."""

from dataclasses import dataclass


@dataclass(frozen=True)
class CriticalValues:
    """Una sección crítica de un diagrama: el máximo y el mínimo de M y de V entre los casos, cada uno con su caso."""

    label: str
    position: float
    moment_max: tuple[float, str]
    moment_min: tuple[float, str]
    shear_max: tuple[float, str]
    shear_min: tuple[float, str]


@dataclass(frozen=True)
class Envelope:
    """Envolvente de un diagrama: en cada posición, el máximo y el mínimo de M y de V entre los casos, y el caso de cada
    extremo global. segments agrupa las posiciones en tramos continuos (los voladizos de una franja son dos tramos)."""

    title: str
    positions: tuple[float, ...]
    moment_max: tuple[float, ...]
    moment_min: tuple[float, ...]
    shear_max: tuple[float, ...]
    shear_min: tuple[float, ...]
    segments: tuple[tuple[int, int], ...]
    marks: tuple[tuple[float, str], ...]
    extremes: tuple[tuple[str, float, float, str], ...]  # (magnitud, valor, posición, caso)
    per_metre: bool = False
    sections: tuple[CriticalValues, ...] = ()


Layout = tuple[list[tuple[float, str]], list[tuple[int, int]], bool]  # marcas, tramos y si es por metro
Section = tuple[tuple[float, ...], str]  # la posición de la sección en cada caso y su nombre


def fixed(position: float, count: int) -> tuple[float, ...]:
    """La misma posición en los count casos (una cara, o un extremo de momento)."""
    return (position,) * count


def critical(samples: list[list[tuple[float, float, float]]], cases: list[str], section: Section) -> CriticalValues:
    """Máximo y mínimo de M y de V en una sección, cada caso en su posición (que es una de las posiciones muestreadas). La
    posición reportada es la del caso del mayor V."""
    positions, label = section
    values = [(next(point for point in own if point[0] == position), case)
              for own, case, position in zip(samples, cases, positions, strict=True)]

    def pick(key: int, largest: bool) -> tuple[float, str]:
        # Con empate gobierna el primer caso, como en los extremos de la envolvente.
        point, case = (max if largest else min)(values, key=lambda item: item[0][key])
        return point[key], case

    shear_max = pick(2, True)
    position = next(point[0] for point, case in values if case == shear_max[1])
    return CriticalValues(label, position, pick(1, True), pick(1, False), shear_max, pick(2, False))


def envelope(title: str, samples: list[list[tuple[float, float, float]]], cases: list[str], layout: Layout,
             sections: list[Section] | None = None) -> Envelope:
    """samples[c] = [(posición, M, V)] del caso c, con las mismas posiciones en todos los casos; sections, las secciones
    críticas (posición, nombre), que deben estar entre las posiciones."""
    marks, segments, per_metre = layout
    positions = tuple(point for point, _, _ in samples[0])
    columns = list(zip(*samples, strict=True))  # por posición: los (posición, M, V) de cada caso
    moment_max = tuple(max(value[1] for value in column) for column in columns)
    moment_min = tuple(min(value[1] for value in column) for column in columns)
    shear_max = tuple(max(value[2] for value in column) for column in columns)
    shear_min = tuple(min(value[2] for value in column) for column in columns)
    extremes = []
    for name, index, pick in (("M+", 1, max), ("M-", 1, min), ("V+", 2, max), ("V-", 2, min)):
        case, point = pick(((case, point) for case, own in zip(cases, samples, strict=True) for point in own),
                           key=lambda item: item[1][index])
        extremes.append((name, point[index], point[0], case))
    return Envelope(title, positions, moment_max, moment_min, shear_max, shear_min, tuple(segments), tuple(marks),
                    tuple(extremes), per_metre, tuple(critical(samples, cases, section) for section in sections or []))
