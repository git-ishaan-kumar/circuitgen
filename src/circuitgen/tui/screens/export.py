"""Interactive, single-file export of a validated netlist."""
from __future__ import annotations

from functools import partial
from pathlib import Path
from typing import Any, Callable

from textual import work
from textual.app import ComposeResult
from textual.containers import Container, Vertical, VerticalScroll
from textual.screen import Screen
from textual.widgets import Header, Select, Static

from circuitgen._exports import (
    ExportError, ExportResult, ImageOptions, SpiceOptions, encode_netlist,
)
from circuitgen.tui.screens.confirm_dialog import CreateDirectoryModal, OverwriteModal
from circuitgen.tui.services.background import run_background_stage
from circuitgen.tui.services.config import ConfigService
from circuitgen.tui.widgets.export_format import ExportFormat, output_path
from circuitgen.tui.widgets import EnhancedInput, MenuItem, SelectableMenu


def confirm_output(screen: Screen, targets: list[Path], overwrite: bool,
                   proceed: Callable[[set[Path]], None]) -> None:
    directory = targets[0].parent
    try:
        for parent in (directory, *directory.parents):
            if parent.exists() and not parent.is_dir():
                screen.set_status(f"A file is blocking the output folder: {parent}")
                return
        for target in targets:
            if target.is_dir():
                screen.set_status(f"The output filename is already a folder: {target}")
                return
    except OSError:
        screen.set_status("Could not access the output folder.")
        return

    def confirm(approved: set[Path]) -> None:
        existing = next((path for path in targets if path.exists() and path not in approved), None)
        if existing is not None and overwrite:
            screen.app.push_screen(
                OverwriteModal(existing),
                lambda yes: confirm(approved | {existing}) if yes else None,
            )
        else:
            proceed(approved if overwrite else set(targets))

    if not directory.exists():
        screen.app.push_screen(CreateDirectoryModal(directory), lambda yes: confirm(set()) if yes else None)
    else:
        confirm(set())


class ExportScreen(Screen[None]):
    DEFAULT_CSS = """
    ExportScreen #home-card { max-height: 100%; }
    ExportScreen #spice-options { height: auto; }
    """
    BINDINGS = [("escape", "back", "Back")]

    def __init__(self, data: dict[str, Any], directory: str, filename: str,
                 source: Path | None = None, *, selected: str | None = None,
                 image_preferences: bool = False) -> None:
        super().__init__()
        self.selected = selected
        self.image_preferences = image_preferences
        self.data = data
        self.source = source
        self.directory = directory
        self.filename = filename
        self.config = ConfigService.load()
        self.phases = {
            part["id"]: EnhancedInput(placeholder="Degrees")
            for part in data["components"] if part["type"] == "ac_source"
        }
        self.saving = False

    def compose(self) -> ComposeResult:
        yield Header(show_clock=False)
        with Container(id="home-container"):
            with VerticalScroll(id="home-card"):
                yield Static("Export as", classes="setup-title")
                yield ExportFormat(self.config.output_format, "#export-filename", self.selected)
                yield Static("Output folder", classes="input-field-label")
                yield EnhancedInput(value=self.directory, id="export-directory")
                yield Static("Filename", classes="input-field-label")
                yield EnhancedInput(value=self.filename, id="export-filename")
                with Vertical(id="spice-options"):
                    yield Static("Reference net (leave blank for a ground symbol)",
                                 classes="input-field-label")
                    yield EnhancedInput(id="reference-net", placeholder="Net name for node 0")
                    for cid, field in self.phases.items():
                        yield Static(f"{cid} small-signal AC phase (degrees)",
                                     classes="input-field-label", markup=False)
                        yield field
                yield Static("", id="export-status", classes="status-message", markup=False)
                yield SelectableMenu([MenuItem("save", "Save export", ""),
                                      MenuItem("back", "Back", "")])

    def on_mount(self) -> None:
        if self.selected == "spice":
            self.query_one("#reference-net", EnhancedInput).focus()
        elif self.selected:
            self.query_one(SelectableMenu).focus()
        else:
            self.query_one(ExportFormat).focus()

    def on_select_changed(self, event: Select.Changed) -> None:
        self.query_one("#spice-options").display = event.value == "spice"
        self.set_status("")

    def set_status(self, message: str) -> None:
        self.query_one("#export-status", Static).update(message)

    def on_selectable_menu_selected(self, event: SelectableMenu.Selected) -> None:
        if event.item.key == "back":
            self.action_back()
        elif not self.saving:
            self._submit()

    def _submit(self) -> None:
        directory = self.query_one("#export-directory", EnhancedInput).value.strip()
        name = self.query_one("#export-filename", EnhancedInput).value.strip()
        try:
            target = self.query_one(ExportFormat).target
            dest = output_path(directory, name, target)
            if self.source and dest.resolve() == self.source.expanduser().resolve():
                self.set_status("Cannot replace the source netlist. Choose another filename.")
                return
            sidecar = None
            if self.image_preferences and target.image and self.config.save_netlist:
                sidecar = dest.with_suffix(".json")
                if self.source and sidecar.resolve() == self.source.expanduser().resolve():
                    sidecar = dest.with_suffix(".netlist.json")
                    if sidecar.resolve() == self.source.expanduser().resolve():
                        self.set_status("Cannot replace the source netlist. Choose another filename.")
                        return
            spice = None
            if target.name == "spice":
                reference = self.query_one("#reference-net", EnhancedInput).value.strip()
                phases = {}
                for cid, field in self.phases.items():
                    try:
                        phases[cid] = float(field.value)
                    except ValueError:
                        self.set_status(f"Enter a numeric phase in degrees for {cid}.")
                        return
                spice = SpiceOptions(reference or None, phases)
        except ExportError as exc:
            self.set_status(str(exc))
            return
        except (ValueError, RuntimeError, OSError):
            self.set_status("Enter a valid output folder and filename.")
            return
        # Image preferences also style the schematic embedded in an HTML report.
        image = (ImageOptions(style=self.config.schematic_style())
                 if target.image or target.name == "html" else None)
        encode = partial(encode_netlist, self.data, output_format=target.name,
                         spice=spice, image=image)
        targets = [dest, sidecar] if sidecar is not None else [dest]
        confirm_output(self, targets, self.config.overwrite_confirmation,
                       lambda approved: self._save(dest, sidecar, approved, encode,
                                                   self.image_preferences and target.image
                                                   and self.config.auto_open))

    @work(exclusive=True)
    async def _save(self, dest: Path, sidecar: Path | None, approved: set[Path],
                    encode: Callable[[], ExportResult], auto_open: bool) -> None:
        from .render import open_file_in_system_viewer, write_outputs

        self.saving = True
        for field in self.query("Input, Select"):
            field.disabled = True
        self.set_status("Preparing export…")
        try:
            result = await run_background_stage(encode)
            if not self.is_mounted or not self.app.is_running or self.app.screen is not self:
                return
            ok, message = write_outputs(result.content, dest, self.data, sidecar, approved)
            if ok:
                message = "\n".join(filter(None, [f"Saved {dest}", message,
                                                  *(d.message for d in result.diagnostics)]))
            self.set_status(message)
            if ok and auto_open:
                opened, error = await run_background_stage(partial(open_file_in_system_viewer, dest))
                if self.is_mounted and self.app.screen is self:
                    self.set_status(f"{message}\n{'Opened schematic.' if opened else error}")
        except ExportError as exc:
            self.set_status(f"{exc.diagnostic.code}: {exc}")
        except (OSError, ValueError) as exc:
            self.set_status(f"Could not save export: {exc}")
        finally:
            self.saving = False
            for field in self.query("Input, Select"):
                field.disabled = False

    def action_back(self) -> None:
        self.app.pop_screen()
