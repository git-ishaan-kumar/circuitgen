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
    FORMATS, ExportError, ExportResult, ImageOptions, SpiceOptions, encode_netlist, resolve_format,
)
from circuitgen.tui.screens.confirm_dialog import CreateDirectoryModal, OverwriteModal
from circuitgen.tui.services.background import run_background_stage
from circuitgen.tui.services.config import ConfigService
from circuitgen.tui.services.file_io import FileIOService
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
                 source: Path | None = None) -> None:
        super().__init__()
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
                choices = [(f"{f.name.upper()} ({f.extension})", f.name)
                           for f in FORMATS if f.can_export]
                yield Select(choices, value="json", allow_blank=False, id="export-format")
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
        self.query_one(Select).focus()

    def on_select_changed(self, event: Select.Changed) -> None:
        target = resolve_format(str(event.value))
        self.query_one("#spice-options").display = target.name == "spice"
        field = self.query_one("#export-filename", EnhancedInput)
        name = field.value.strip()
        suffix = Path(name).suffix
        if suffix.lower() in {f.extension for f in FORMATS}:
            name = name[:-len(suffix)]
        if name:
            field.value = name + target.extension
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
            target = resolve_format(str(self.query_one(Select).value))
            if not name or name in {".", ".."} or Path(name).name != name or "\\" in name:
                self.set_status("Enter a filename without a folder.")
                return
            if not Path(name).suffix:
                name += target.extension
            dest = Path(directory).expanduser().resolve() / name
            resolve_format(target.name, dest)
            if self.source and dest.resolve() == self.source.expanduser().resolve():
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
        image = ImageOptions(style=self.config.schematic_style()) if target.image else None
        encode = partial(encode_netlist, self.data, output_format=target.name,
                         spice=spice, image=image)
        confirm_output(self, [dest], self.config.overwrite_confirmation,
                       lambda approved: self._save(dest, dest in approved, encode))

    @work(exclusive=True)
    async def _save(self, dest: Path, overwrite: bool, encode: Callable[[], ExportResult]) -> None:
        self.saving = True
        for field in self.query("Input, Select"):
            field.disabled = True
        self.set_status("Preparing export…")
        try:
            result = await run_background_stage(encode)
            if not self.is_mounted or not self.app.is_running or self.app.screen is not self:
                return
            ok, message = FileIOService.save_output(result.content, dest, overwrite)
            if ok:
                message = "\n".join([f"Saved {dest}", *(d.message for d in result.diagnostics)])
            self.set_status(message)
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
