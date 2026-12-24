"""Los modelos de los escenarios del STM de un cabezal, sin repetir los ya resueltos (D-214).

Casi todo el tiempo del STM del cabezal es resolver el modelo de cada escenario (stm.solve_layout), y el mismo vuelve a aparecer
en pasadas y niveles distintos: los que no tienen la columna en tracción no dependen de la capa intermedia. LayoutTask es todo
de lo que depende un modelo además de la base; Layouts guarda los resueltos con esa clave exacta y le pide los demás a run, que
los resuelve en este proceso (stm.solve_layouts) o los reparte (design/pile_cap/stm_pool.py). El resultado no cambia."""

from __future__ import annotations

from collections.abc import Callable, Generator, Sequence
from contextlib import closing
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from structurelab_rc.domain.basis import Basis
from structurelab_rc.domain.pile_cap.column_entry import ColumnEntry
from structurelab_rc.domain.strut_and_tie.details import AreaPlate
from structurelab_rc.mechanics.stm.geometry import TIME_NOTICE
from structurelab_rc.mechanics.stm.layout import LayoutResult
from structurelab_rc.model.pile_cap import PileCap

if TYPE_CHECKING:
    from structurelab_rc.domain.pile_cap.loads import FactoredCap
    from structurelab_rc.domain.pile_cap.stm import CapStm

Entries = tuple[tuple[ColumnEntry, ...], ...]  # por combinación, la entrada de cada columna
Built = tuple[LayoutResult, tuple[tuple[float, ...], ...], tuple[tuple[str, AreaPlate], ...], list[str]]


class ProcessDied(RuntimeError):
    """Un escenario se quedó dos veces sin el proceso que lo resolvía (stm_pool.py): el cálculo termina con el motivo."""


@dataclass(frozen=True)
class LayoutTask:
    """El modelo de un escenario: el cabezal declarado (con su parte del tope de la optimización geométrica), sus casos mayorados,
    las cotas de los nudos inferiores y superiores (mm), la fila de las bielas interiores, la cota de la capa intermedia si el
    escenario la usa (mm), la entrada de las columnas, la cota hasta donde se anclan las barras de los pilotes, si limita sus tirantes, y
    si ahí va una capa de franjas porque algún pilote tira (D-225)."""

    cap: PileCap
    factored: tuple[FactoredCap, ...]
    levels: tuple[float, float]
    row: str
    layer: float | None
    entries: Entries
    hung: float | None = None
    strips: bool = False


Run = Callable[[Basis, Sequence[LayoutTask]], "Generator[Built | CapStm, None, None]"]  # los modelos, en el orden de las tareas


@dataclass
class Layouts:
    """La memoria de los modelos de un cabezal; un CapStm es un modelo que no se pudo armar, con su motivo."""

    basis: Basis
    run: Run
    solved: dict[LayoutTask, Built | CapStm] = field(default_factory=dict)

    @property
    def cut(self) -> int:
        """Los modelos que el tope de reloj de la optimización geométrica cortó: en otro equipo podrían ser otros."""
        return sum(1 for built in self.solved.values() if isinstance(built, tuple) and any(TIME_NOTICE in text for text in built[3]))

    def solve(self, tasks: Sequence[LayoutTask]) -> Generator[Built | CapStm, None, None]:
        """Los modelos de tasks en su orden; al cerrar el iterador, run deja lo que falte."""
        missing = [task for task in dict.fromkeys(tasks) if task not in self.solved]
        with closing(self.run(self.basis, missing)) as found:
            for task in tasks:
                if task not in self.solved:
                    self.solved[task] = next(found)
                yield self.solved[task]
