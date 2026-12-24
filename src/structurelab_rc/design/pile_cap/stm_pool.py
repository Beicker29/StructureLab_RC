"""El grupo de procesos que resuelve los modelos de los escenarios del STM de los cabezales (D-214).

Un solo grupo sirve a todo lo que corre a la vez: los escenarios de un cabezal que se verifica o los de varias candidatas del
diseño (stm_search.py). Cada una lo usa con su LayoutRunner, que se puede detener sin afectar a las demás: suelta los
escenarios que no han empezado; el que ya corre termina y se descarta.

Si un proceso muere (no una excepción: p. ej., sin memoria), el grupo entero deja de servir: se abre otro, los escenarios que
estaban en curso se resuelven otra vez y queda el aviso (LayoutPool.notice); si uno vuelve a quedarse sin su proceso,
ProcessDied con el motivo (decisión del usuario).

Los hilos de BLAS de cada proceso no se limitan: con otro número cambia el último dígito de algunas sumas y el resultado dejaría
de ser idéntico al de un solo proceso (medición de D-214)."""

from __future__ import annotations

from collections.abc import Generator, Sequence
from concurrent.futures import BrokenExecutor, CancelledError, Future, ProcessPoolExecutor
from threading import Event, Lock
from types import TracebackType
from typing import Self

from structurelab_rc.codes.registry import PROFILES
from structurelab_rc.domain.basis import Basis
from structurelab_rc.domain.pile_cap.layouts import Built, LayoutTask, ProcessDied
from structurelab_rc.domain.pile_cap.stm import CapStm, solve_layout
from structurelab_rc.model.catalog import RebarSpec
from structurelab_rc.model.project import Materials, Overstrength

_WORKER: tuple[str, tuple[RebarSpec, ...]] | None = None  # el perfil y las barras de cada proceso del grupo


def _start_worker(profile: str, bars: tuple[RebarSpec, ...]) -> None:
    global _WORKER  # noqa: PLW0603 - lo que no cambia en cada proceso, como en design/footing/typologies
    _WORKER = profile, bars


def _in_worker(materials: Materials, level: str, overstrength: Overstrength | None, task: LayoutTask) -> Built | CapStm:
    assert _WORKER is not None
    profile, bars = _WORKER
    # el perfil (módulos) no se copia entre procesos
    return solve_layout(Basis(PROFILES[profile], materials, bars, level, overstrength), task)


class LayoutPool:
    """El grupo de procesos de un perfil: with LayoutPool(perfil, barras, procesos) as pool; pool.runner() por cada cabezal.
    deaths: las veces que murió un proceso y se abrió otro grupo."""

    def __init__(self, profile: str, bars: Sequence[RebarSpec], workers: int) -> None:
        self._given = profile, tuple(bars), workers
        self._executor = self._open()
        self._lock = Lock()
        self.deaths = 0

    @property
    def notice(self) -> str:
        """El aviso para el resultado si murió algún proceso."""
        if not self.deaths:
            return ""
        return (f"Un proceso del STM murió ({self.deaths} {'vez' if self.deaths == 1 else 'veces'}; p. ej., por falta de memoria) y sus "
                "escenarios se resolvieron de nuevo (D-214); con menos --workers se usa menos memoria")

    def runner(self) -> LayoutRunner:
        return LayoutRunner(self)

    def submit(self, basis: Basis, task: LayoutTask) -> tuple[Future[Built | CapStm], ProcessPoolExecutor]:
        """El modelo pedido y el grupo donde se resuelve."""
        while True:
            executor = self._executor
            try:
                return executor.submit(_in_worker, basis.materials, basis.seismic_level, basis.overstrength, task), executor
            except BrokenExecutor:
                self.renew(executor)

    def renew(self, broken: ProcessPoolExecutor) -> None:
        """Abre otro grupo en lugar de broken, una sola vez aunque lo pidan varios hilos."""
        with self._lock:
            if self._executor is broken:
                self.deaths += 1
                broken.shutdown(wait=False, cancel_futures=True)
                self._executor = self._open()

    def _open(self) -> ProcessPoolExecutor:
        profile, bars, workers = self._given
        return ProcessPoolExecutor(workers, initializer=_start_worker, initargs=(profile, bars))

    def __enter__(self) -> Self:
        return self

    def __exit__(self, kind: type[BaseException] | None, error: BaseException | None, trace: TracebackType | None) -> None:
        self._executor.shutdown(cancel_futures=True)


class LayoutRunner:
    """layouts.Run sobre el grupo: entrega juntos los escenarios que se le piden y los devuelve en orden."""

    def __init__(self, pool: LayoutPool) -> None:
        self._pool = pool
        self._stopped = Event()
        self._sent: list[tuple[Future[Built | CapStm], ProcessPoolExecutor]] = []

    def __call__(self, basis: Basis, tasks: Sequence[LayoutTask]) -> Generator[Built | CapStm, None, None]:
        """Los modelos de tasks; CancelledError si se detiene, ProcessDied si un escenario se queda dos veces sin su proceso."""
        self._check()
        self._sent = [self._pool.submit(basis, task) for task in tasks]
        try:
            for index, task in enumerate(tasks):
                found = self._result(index, basis, task)
                self._check()
                yield found
        finally:
            self._drop()

    def stop(self) -> None:
        """No resuelve más escenarios; se puede llamar desde otro hilo."""
        self._stopped.set()
        self._drop()

    def _result(self, index: int, basis: Basis, task: LayoutTask) -> Built | CapStm:
        future, executor = self._sent[index]
        try:
            return future.result()
        except BrokenExecutor:
            self._pool.renew(executor)
        self._check()
        self._sent[index] = future, executor = self._pool.submit(basis, task)
        try:
            return future.result()
        except BrokenExecutor as error:
            self._pool.renew(executor)
            cases = ", ".join(item.case.case for item in task.factored)
            raise ProcessDied(f"El proceso que resolvía el STM del cabezal {task.cap.id} ({cases}) murió dos veces (p. ej., por falta de "
                              "memoria): repetir con menos --workers o con menos programas abiertos (D-214)") from error

    def _check(self) -> None:
        if self._stopped.is_set():
            raise CancelledError("la candidata ya no puede ganar (D-214)")

    def _drop(self) -> None:
        for future, _ in self._sent:
            future.cancel()
