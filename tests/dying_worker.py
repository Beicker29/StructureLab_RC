"""Una entrada que mata al proceso que la recibe (D-214), para las pruebas de tests/test_pile_cap_stm_parallel.py: un texto que, al
llegar a otro proceso, lo termina con os._exit hasta times veces (cuenta las muertes en una carpeta) y después es el texto."""

import os
from pathlib import Path
from typing import Any


class Dying(str):
    __slots__ = ("folder", "times")

    folder: str
    times: int

    def __reduce__(self) -> tuple[Any, ...]:
        return _arrive, (str(self), self.folder, self.times)


def dying(text: str, folder: Path, times: int) -> Dying:
    out = Dying(text)
    out.folder, out.times = str(folder), times
    return out


def _arrive(text: str, folder: str, times: int) -> str:
    deaths = len(list(Path(folder).glob("muerte_*")))
    if deaths < times:
        (Path(folder) / f"muerte_{deaths}").touch()
        os._exit(1)
    return text
