"""Interactive read-only BOM review and CSV/JSON export."""
from __future__ import annotations

from pathlib import Path
from typing import Any

from textual.app import ComposeResult
from textual.containers import Container, VerticalScroll
from textual.screen import Screen
from textual.widgets import Header, Select, Static

from circuitgen import bom, bom_csv, bom_json, bom_table
from ..services.config import ConfigService
from ..services.file_io import FileIOService
from ..widgets import EnhancedInput, MenuItem, SelectableMenu
from .export import confirm_output


class BomScreen(Screen[None]):
    """Show deterministic BOM data and save CSV or JSON with overwrite checks."""

    BINDINGS = [("escape", "back", "Back")]
    DEFAULT_CSS = "BomScreen #home-card { max-height: 100%; } BomScreen #bom-preview { height: 10; }"

    def __init__(self, netlist: dict[str, Any], directory: str = ".", stem: str = "circuit",
                 source: Path | None = None) -> None:
        super().__init__()
        self.netlist = netlist
        self.directory = directory or "."
        self.stem = stem or "circuit"
        self.source = source
        self.config = ConfigService.load()
        self.result = bom(netlist)

    def compose(self) -> ComposeResult:
        yield Header(show_clock=False)
        with Container(id="home-container"):
            with VerticalScroll(id="home-card"):
                yield Static("Bill of materials", classes="setup-title")
                yield Static("Derived locally from the current netlist. Unknown and excluded parts remain listed.",
                             markup=False)
                with VerticalScroll(id="bom-preview", can_focus=True):
                    yield Static(bom_table(self.result), markup=False)
                yield Static("Preferred-value suggestions", classes="input-field-label")
                yield Select([("None", ""), *((name, name) for name in ("E6", "E12", "E24", "E96"))],
                             value="", allow_blank=False, id="bom-series")
                yield Static("Output folder", classes="input-field-label")
                yield EnhancedInput(value=self.directory, id="bom-directory")
                yield Static("Filename", classes="input-field-label")
                yield EnhancedInput(value=f"{self.stem}.bom.csv", id="bom-filename")
                yield Select([("CSV (.csv)", "csv"), ("JSON (.json)", "json")],
                             value="csv", allow_blank=False, id="bom-format")
                yield Static("", id="bom-status", classes="status-message", markup=False)
                yield SelectableMenu([MenuItem("save", "Save BOM", ""),
                                      MenuItem("back", "Back", "")], id="bom-menu")

    def on_mount(self) -> None:
        self.query_one("#bom-menu", SelectableMenu).focus()

    def on_select_changed(self, event: Select.Changed) -> None:
        if event.select.id == "bom-series":
            try:
                self.result = bom(self.netlist, series=str(event.value) or None)
                self.query_one("#bom-preview", VerticalScroll).query_one(Static).update(bom_table(self.result))
            except (ValueError, TypeError) as exc:
                self.set_status(str(exc))
        elif event.select.id == "bom-format":
            field = self.query_one("#bom-filename", EnhancedInput)
            suffix = Path(field.value).suffix
            stem = field.value[:-len(suffix)] if suffix else field.value
            field.value = f"{stem}.{event.value}"

    def set_status(self, message: str) -> None:
        self.query_one("#bom-status", Static).update(message)

    def on_selectable_menu_selected(self, event: SelectableMenu.Selected) -> None:
        if event.item.key == "back":
            self.action_back()
        else:
            self._save()

    def _save(self) -> None:
        directory = self.query_one("#bom-directory", EnhancedInput).value.strip() or "."
        name = self.query_one("#bom-filename", EnhancedInput).value.strip()
        selected = str(self.query_one("#bom-format", Select).value)
        try:
            if not name or Path(name).name != name or "\\" in name or "/" in name:
                raise ValueError("Enter a filename without a folder.")
            dest = (Path(directory).expanduser() / name).resolve()
            if self.source is not None and dest == self.source.expanduser().resolve():
                raise ValueError("Cannot replace the source netlist.")
            if dest.suffix.lower() != f".{selected}":
                raise ValueError(f"The filename must end in .{selected}.")
            content = bom_csv(self.result) if selected == "csv" else bom_json(self.result)
        except (OSError, TypeError, ValueError) as exc:
            self.set_status(str(exc))
            return

        def save(approved: set[Path]) -> None:
            ok, message = FileIOService.save_output(content, dest, dest in approved)
            self.set_status(f"Saved {dest}" if ok else message)

        confirm_output(self, [dest], self.config.overwrite_confirmation, save)

    def action_back(self) -> None:
        self.app.pop_screen()
