"""Format choices shared by interactive output forms and Settings."""
from pathlib import Path

from textual.widgets import Input, Select

from circuitgen._exports import FORMATS, ExportDiagnostic, ExportError, Format, resolve_format


def format_choices(default: str | None = None) -> list[tuple[str, str]]:
    choices = []
    for target in FORMATS:
        if target.can_export:
            name = "KiCad" if target.name == "kicad" else target.name.upper()
            marker = " (default)" if target.name == default else ""
            choices.append((f"{name} ({target.extension}){marker}", target.name))
    return sorted(choices, key=lambda item: item[1] != default)


class ExportFormat(Select):
    """Change the suggested suffix only when the selected format changes."""

    def __init__(self, default: str, filename_id: str, selected: str | None = None):
        self.filename_id = filename_id
        super().__init__(format_choices(default), value=selected or default,
                         allow_blank=False, id="export-format")

    @property
    def target(self) -> Format:
        return resolve_format(str(self.value))

    def on_select_changed(self, event: Select.Changed) -> None:
        field = self.screen.query_one(self.filename_id, Input)
        name = field.value.strip()
        suffix = Path(name).suffix
        if suffix.lower() in {f.extension for f in FORMATS}:
            name = name[:-len(suffix)]
        if name:
            field.value = name + self.target.extension


def output_path(directory: str, filename: str, target: Format) -> Path:
    name = filename.strip()
    if not name or name in {".", ".."} or Path(name).name != name or "\\" in name:
        raise ExportError(ExportDiagnostic("invalid_path", "Enter a filename without a folder."))
    if not Path(name).suffix:
        name += target.extension
    dest = Path(directory).expanduser().resolve() / name
    resolve_format(target.name, dest)
    return dest
