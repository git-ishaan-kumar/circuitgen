"""Run engine calls off the GUI thread and deliver their results through Qt."""
from __future__ import annotations

import logging
from collections.abc import Callable

from PySide6.QtCore import QObject, QRunnable, QThreadPool, Qt, Signal, Slot

from circuitgen import CircuitError

logger = logging.getLogger(__name__)


class _TaskSignals(QObject):
    succeeded = Signal(object)
    failed = Signal(str)
    finished = Signal()


def _run_task(operation: Callable[[], object], signals: _TaskSignals) -> None:
    try:
        signals.succeeded.emit(operation())
    except (CircuitError, OSError, ValueError) as exc:
        signals.failed.emit(str(exc))
    except Exception as exc:
        logger.error("Unexpected desktop task failure (%s)", type(exc).__name__)
        signals.failed.emit("An unexpected error occurred while running the operation.")
    finally:
        signals.finished.emit()


class TaskRunner(QObject):
    """Run one operation at a time. Submit work from the GUI thread."""

    succeeded = Signal(object)
    failed = Signal(str)
    busy_changed = Signal(bool)

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._pool = QThreadPool(self)
        self._pool.setMaxThreadCount(1)
        self._signals = _TaskSignals(self)
        self._signals.succeeded.connect(self._deliver_result, Qt.ConnectionType.QueuedConnection)
        self._signals.failed.connect(self._deliver_error, Qt.ConnectionType.QueuedConnection)
        self._signals.finished.connect(self._finish, Qt.ConnectionType.QueuedConnection)
        self._task: QRunnable | None = None
        self.busy = False
        self._closed = False

    def start(self, operation: Callable[[], object]) -> bool:
        if self.busy or self._closed:
            return False
        self.busy = True
        # QRunnable.create keeps the C++ runnable native instead of routing
        # Qt's worker-thread virtual run() callback through a Python subclass.
        signals = self._signals
        task = QRunnable.create(lambda: _run_task(operation, signals))
        task.setAutoDelete(False)
        self._task = task
        self._pool.start(task)
        self.busy_changed.emit(True)
        return True

    @Slot(object)
    def _deliver_result(self, result: object) -> None:
        if not self._closed:
            self.succeeded.emit(result)

    @Slot(str)
    def _deliver_error(self, message: str) -> None:
        if not self._closed:
            self.failed.emit(message)

    @Slot()
    def _finish(self) -> None:
        # finished is emitted as the last worker operation. Wait for the
        # runnable to return before dropping its Python/C++ wrapper on the GUI
        # thread; otherwise Qt may still be unwinding its callable trampoline.
        self._pool.waitForDone()
        self._task = None
        if not self._closed:
            self.busy = False
            self.busy_changed.emit(False)

    @Slot()
    def shutdown(self) -> None:
        self._closed = True
        self._pool.waitForDone()
        self._task = None
        self.busy = False
