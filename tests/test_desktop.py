"""Headless checks for the optional Qt desktop shell."""
import os
from pathlib import Path
import subprocess
import sys
from threading import Event, get_ident

import pytest

from circuitgen.desktop.document import open_document

EXAMPLE = Path(__file__).resolve().parents[1] / "examples" / "led.json"


def test_desktop_reports_missing_qt():
    result = subprocess.run(
        [sys.executable, "-c",
         "import sys; sys.modules['PySide6'] = None; "
         "import circuitgen.cli; from circuitgen.desktop import main; sys.exit(main())"],
        capture_output=True, text=True, timeout=15,
    )
    assert result.returncode == 1
    assert "pip install circuitgen[desktop]" in result.stderr


def test_document_load_uses_engine():
    document = open_document(EXAMPLE)
    assert document.path == EXAMPLE
    assert document.validation.valid
    assert document.validation.electrical_report.ok
    assert len(document.netlist["components"]) == 3


@pytest.fixture
def qt_app(monkeypatch):
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    if os.environ.get("CIRCUITGEN_REQUIRE_QT"):
        import PySide6.QtWidgets
    else:
        pytest.importorskip("PySide6.QtWidgets")
    from circuitgen.desktop.app import create_application

    app = create_application([])
    assert create_application([]) is app
    return app


def wait_until(predicate):
    from PySide6.QtTest import QTest

    for _ in range(300):
        if predicate():
            return
        QTest.qWait(10)
    pytest.fail("Qt operation did not finish")


def test_desktop_event_loop(qt_app):
    from PySide6.QtCore import QTimer
    from circuitgen.desktop.app import run

    QTimer.singleShot(0, qt_app.quit)
    assert run([]) == 0


def test_window_opens_netlist_and_preserves_it_on_error(qt_app, tmp_path):
    from circuitgen.desktop.window import MainWindow

    window = MainWindow()
    window.show()
    try:
        assert window.isVisible()
        assert not qt_app.windowIcon().isNull()
        assert not window.windowIcon().isNull()
        assert window.document_title.text() == "No netlist open"
        assert window.open_file(EXAMPLE)
        wait_until(lambda: not window.tasks.busy)
        assert window.document.path == EXAMPLE
        assert window.document_title.text() == EXAMPLE.name
        assert "3 components" in window.summary.text()
        document = window.document
        assert window.open_file(tmp_path / "missing.json")
        wait_until(lambda: not window.tasks.busy)
        assert window.document is document
        assert "missing.json" in window.statusBar().currentMessage()
    finally:
        window.tasks.shutdown()
        window.close()
    assert not window.isVisible()


def test_worker_runs_off_thread_and_blocks_close_while_busy(qt_app):
    from circuitgen.desktop.window import MainWindow

    window = MainWindow()
    received = []
    worker_threads = []
    release = Event()

    def operation():
        worker_threads.append(get_ident())
        if not release.wait(5):
            raise RuntimeError("Test did not release the worker")
        return 42

    window.tasks.succeeded.disconnect(window._show_document)
    window.tasks.succeeded.connect(lambda value: received.append((value, get_ident())))
    window.show()
    try:
        assert window.tasks.start(operation)
        assert not window.tasks.start(operation)
        assert not window.close()
        assert window.isVisible()
        assert not window.open_button.isEnabled()
        release.set()
        wait_until(lambda: not window.tasks.busy)
        assert worker_threads and worker_threads[0] != get_ident()
        assert received == [(42, get_ident())]
    finally:
        release.set()
        window.tasks.shutdown()
        window.close()
