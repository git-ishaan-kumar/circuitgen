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


class _Task(QRunnable):
    def __init__(self, operation: Callable[[], object], signals: _TaskSignals) -> None:
        super().__init__()
        self.operation = operation
        self.signals = signals

    def run(self) -> None:
        try:
            self.signals.succeeded.emit(self.operation())
        except (CircuitError, OSError, ValueError) as exc:
            self.signals.failed.emit(str(exc))
        except Exception as exc:
            logger.error("Unexpected desktop task failure (%s)", type(exc).__name__)
            self.signals.failed.emit("An unexpected error occurred while running the operation.")
        finally:
            self.signals.finished.emit()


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
        self.busy = False
        self._closed = False

    def start(self, operation: Callable[[], object]) -> bool:
        if self.busy or self._closed:
            return False
        self.busy = True
        self._pool.start(_Task(operation, self._signals))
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
        if not self._closed:
            self.busy = False
            self.busy_changed.emit(False)

    @Slot()
    def shutdown(self) -> None:
        self._closed = True
        self._pool.waitForDone()
        self.busy = False
