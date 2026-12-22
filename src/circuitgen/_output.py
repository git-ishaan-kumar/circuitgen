"""Atomic output shared by file exports and interactive saves."""
from __future__ import annotations

from contextlib import suppress
import os
from pathlib import Path
import tempfile


def write_atomic(destination: Path, content: str | bytes, *, overwrite: bool) -> None:
    """Publish complete UTF-8 or binary content in an existing directory."""
    data = content.encode("utf-8") if isinstance(content, str) else content
    file = tempfile.NamedTemporaryFile(dir=destination.parent, prefix=".tmp_", delete=False)
    temporary = Path(file.name)
    try:
        with file:
            file.write(data)
            file.flush()
            os.fsync(file.fileno())
        if overwrite:
            os.replace(temporary, destination)
        else:
            # An existence check alone races with another writer.
            os.link(temporary, destination)
    finally:
        with suppress(OSError):
            temporary.unlink(missing_ok=True)
