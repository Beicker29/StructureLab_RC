"""El anclaje de un grupo de tirantes (fase F8a-2, D-203): una sola regla para las cadenas de las regiones 2D y las franjas
de los cabezales (decisión del usuario).

Para cada opción de barras en orden (la elegida por cabida y área, y luego los diámetros menores, cada una con su número
y sus capas, D-197), los extremos recto → gancho de 90° → gancho de 180°: la primera cuyo largo de desarrollo requerido
(domain/development.py, con el perfil) no pasa del disponible, que es el que mide la verificación (ℓanc de R23.8.4 /
C-RA.4.3 hasta la salida del eje menos el recubrimiento; el menor de los extremos del grupo). Con el extremo declarado
por el usuario, solo ese. Las opciones que no caben se saltan. Si nada alcanza, la primera opción con el último extremo
probado y sin anclar: la verificación da FAIL con las salidas (más largo, más altura o barras menores). Las barras con
cabeza (ACI 25.4.4) quedan fuera (decisión del usuario).
"""

from collections.abc import Callable, Sequence
from dataclasses import dataclass

from structurelab_rc.model.reinforcement import BarEnd

ENDS: tuple[BarEnd, ...] = ("straight", "hook90", "hook180")
Option = tuple[str, int, int, bool]  # designación, número total de barras, capas y si caben


@dataclass(frozen=True)
class Anchored:
    """La opción elegida con su extremo y si ancla."""

    designation: str
    count: int
    layers: int
    fits: bool
    end: BarEnd
    anchored: bool


def anchor(options: Sequence[Option], required: Callable[[str, BarEnd], float | None], available: float,
           fixed: BarEnd | None = None) -> Anchored:
    """La primera opción y extremo que anclan (ver el docstring del módulo); required(designación, extremo) es el largo
    requerido (None si no se puede calcular: esa combinación no se elige)."""
    ends: tuple[BarEnd, ...] = (fixed,) if fixed else ENDS
    for name, count, layers, fits in options:
        if not fits:
            continue
        for end in ends:
            need = required(name, end)
            if need is not None and need <= available:
                return Anchored(name, count, layers, fits, end, True)
    name, count, layers, fits = options[0]
    return Anchored(name, count, layers, fits, ends[-1], False)
