"""Persist the desktop recent list alongside CircuitGen settings."""
from __future__ import annotations

import json
import os
from pathlib import Path

from PySide6.QtCore import QSettings

from circuitgen.tui.services.config import ConfigService

from .document import Document

LIMIT = 15


def path_key(path: Path) -> str:
    return os.path.normcase(str(path.resolve()))


class Recents:
    def __init__(self) -> None:
        directory = ConfigService.get_config_dir()
        self.settings = QSettings(str(directory / "desktop.ini"), QSettings.Format.IniFormat)

    def entries(self) -> list[tuple[Path, str]]:
        try:
            records = json.loads(self.settings.value("recentCircuits", "[]", type=str))
        except ValueError:
            return []
        if not isinstance(records, list):
            return []
        return [(Path(record[0]), record[1]) for record in records
                if isinstance(record, list) and len(record) == 2
                and all(isinstance(value, str) for value in record)
                and Path(record[0]).is_absolute()][:LIMIT]

    def _write(self, entries: list[tuple[Path, str]]) -> None:
        self.settings.setValue("recentCircuits", json.dumps(
            [(str(path), summary) for path, summary in entries[:LIMIT]]
        ))
        self.settings.sync()
        if self.settings.status() != QSettings.Status.NoError:
            raise OSError("Could not save the recent circuits list.")

    def remember(self, document: Document, summary: str) -> None:
        path = document.path.resolve()
        key = path_key(path)
        self._write([(path, summary), *((p, s) for p, s in self.entries() if path_key(p) != key)])

    def remove(self, path: Path) -> None:
        key = path_key(path)
        self._write([(p, s) for p, s in self.entries() if path_key(p) != key])

    def clear(self) -> None:
        self._write([])
