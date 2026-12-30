"""Review and refine a validated netlist before exporting it."""
from __future__ import annotations

from functools import partial
from pathlib import Path
from typing import Any, Callable

from rich.text import Text
from textual import work
from textual.app import ComposeResult
from textual.containers import Container, VerticalScroll
from textual.screen import Screen
from textual.widgets import Header, Static
from textual.worker import Worker, get_current_worker

from circuitgen import CircuitError, EditResult, ProviderRequestError, edit
from circuitgen._netlist_json import format_json
from ..services.background import run_background_stage
from ..services.config import AppConfig, ConfigService
from ..services.credentials import CredentialService
from ..widgets import EnhancedInput, JsonEditor, MenuItem, SelectableMenu
from .export import ExportScreen
from .bom import BomScreen
from .settings import ProviderSettings


class EditScreen(Screen[None]):
    BINDINGS = [("escape", "back", "Back or cancel")]
    DEFAULT_CSS = """
    EditScreen #home-card { max-height: 100%; }
    EditScreen #edit-preview, EditScreen #edit-diff-scroll { height: 8; }
    """

    def __init__(self, data: dict[str, Any], directory: str, filename: str, *,
                 selected: str, config: AppConfig | None = None, source: Path | None = None,
                 image_preferences: bool = False, assumptions: tuple[str, ...] = (),
                 prioritize_edit: bool = False) -> None:
        super().__init__()
        self.data = data
        self.history: list[dict[str, Any]] = []
        self.pending: EditResult | None = None
        self.request: Worker | None = None
        self.config = config or ConfigService.load()
        self.directory, self.filename = directory, filename
        self.selected, self.source = selected, source
        self.image_preferences = image_preferences
        self.assumptions = assumptions
        self.prioritize_edit = prioritize_edit

    def compose(self) -> ComposeResult:
        yield Header(show_clock=False)
        with Container(id="home-container"):
            with VerticalScroll(id="home-card"):
                yield Static("Review netlist", classes="setup-title")
                yield Static("AI edits send the current netlist and instruction to the selected provider.")
                yield Static(self._provider_label(), id="edit-provider", markup=False)
                if self.assumptions:
                    yield Static("Assumptions: " + "; ".join(self.assumptions), markup=False)
                yield Static("Describe a change", classes="input-field-label")
                yield EnhancedInput(id="edit-instruction", placeholder="Describe what you want to change")
                yield Static("Netlist preview", id="edit-preview-label", classes="input-field-label")
                preview = JsonEditor(language=None, id="edit-preview")
                preview.read_only = True
                yield preview
                with VerticalScroll(id="edit-diff-scroll", can_focus=True):
                    yield Static("", id="edit-diff", markup=False)
                yield Static("", id="edit-status", classes="status-message", markup=False)
                yield SelectableMenu(self._actions(), id="edit-menu")

    def on_mount(self) -> None:
        self._refresh_review()

    def _provider_label(self) -> str:
        if self.config.default_provider and self.config.explicit_model:
            return f"Provider: {self.config.default_provider} / {self.config.explicit_model}"
        return "Choose a provider and model before requesting an edit."

    def _actions(self) -> list[MenuItem]:
        if self.request is not None:
            return [MenuItem("cancel", "Cancel request", "Keep the current netlist")]
        if self.pending is not None:
            return [MenuItem("accept", "Accept edit", ""), MenuItem("discard", "Discard edit", "")]
        propose = MenuItem("edit", "Propose edit", "")
        actions = [
            MenuItem("export", "Export schematic or netlist", ""),
            MenuItem("bom", "View bill of materials", ""),
            MenuItem("provider", "Change provider / model", ""),
        ]
        actions.insert(0 if self.prioritize_edit else 2, propose)
        if self.history:
            actions.append(MenuItem("undo", "Undo last edit", ""))
        return [*actions, MenuItem("back", "Back", "")]

    def set_status(self, text: str) -> None:
        self.query_one("#edit-status", Static).update(text)

    def _refresh_review(self) -> None:
        menu = self.query_one(SelectableMenu)
        menu.set_items(self._actions())
        menu.focus()
        self.query_one("#edit-instruction", EnhancedInput).disabled = (
            self.request is not None or self.pending is not None
        )
        label = self.query_one("#edit-preview-label", Static)
        preview = self.query_one("#edit-preview", JsonEditor)
        diff_scroll = self.query_one("#edit-diff-scroll", VerticalScroll)
        diff_scroll.display = self.pending is not None
        if self.pending is None:
            label.update("Netlist preview")
            preview.text = format_json(self.data)
            return
        diff = Text()
        for change in self.pending.changes:
            diff.append(f"{change.entity.capitalize()} {change.reference}\n", style="bold")
            for record, marker, color in (
                (change.before, "-", self.app.theme_variables["error"]),
                (change.after, "+", self.app.theme_variables["success"]),
            ):
                if record is not None:
                    for line in format_json(record).splitlines():
                        diff.append(f"{marker} {line}\n", style=color)
        diff.append("\n" + self.pending.electrical_report.format_text())
        label.update("Proposed netlist")
        preview.text = format_json(self.pending.netlist)
        self.query_one("#edit-diff", Static).update(diff)
        diff_scroll.scroll_home(animate=False)

    def on_selectable_menu_selected(self, event: SelectableMenu.Selected) -> None:
        key = event.item.key
        if self.request is not None:
            if key == "cancel":
                self.action_back()
            return
        if self.pending is not None:
            if key == "accept":
                self.history.append(self.data)
                self.data = self.pending.netlist
                self.query_one("#edit-instruction", EnhancedInput).value = ""
                self._discard("Edit accepted.")
            elif key == "discard":
                self._discard("Edit discarded.")
            return
        if key == "edit":
            self._submit()
        elif key == "provider":
            self.app.push_screen(ProviderSettings(self.config), self._use_provider)
        elif key == "undo" and self.history:
            self.data = self.history.pop()
            self.set_status("Last edit undone.")
            self._refresh_review()
        elif key == "export":
            self.app.push_screen(ExportScreen(
                self.data, self.directory, self.filename, self.source, selected=self.selected,
                image_preferences=self.image_preferences,
            ))
        elif key == "bom":
            self.app.push_screen(BomScreen(self.data, self.directory, Path(self.filename).stem, self.source))
        elif key == "back":
            self.action_back()

    def _use_provider(self, config: AppConfig | None) -> None:
        if config is not None:
            self.config = config
            self.query_one("#edit-provider", Static).update(self._provider_label())

    def _submit(self) -> None:
        field = self.query_one("#edit-instruction", EnhancedInput)
        instruction = field.value.strip()
        if not instruction:
            self.set_status("Enter a change to propose.")
            field.focus()
            return
        provider, model = self.config.default_provider, self.config.explicit_model
        if not provider or not model:
            self.set_status("Choose a provider and model first.")
            return
        key, _ = CredentialService.resolve_key(provider)
        if not key:
            self.set_status("Add an API key using Change provider / model.")
            return
        self.request = self._propose(partial(edit, self.data, instruction, provider=provider,
                                             model=model, api_key=key, timeout=self.config.request_timeout))
        self.set_status("Waiting for an edit proposal…")
        self._refresh_review()

    @work(exclusive=True, description="Propose circuit edit")
    async def _propose(self, operation: Callable[[], EditResult]) -> None:
        worker = get_current_worker()
        try:
            result = await run_background_stage(operation)
            if self.request is worker and self.is_mounted:
                if result.changes:
                    self.pending = result
                    self.set_status("Review the changes before accepting.")
                else:
                    self.set_status("The proposal did not change the netlist.")
        except (CircuitError, ValueError) as exc:
            if self.request is worker and self.is_mounted:
                if isinstance(exc, ProviderRequestError):
                    from .generate import provider_error_message

                    message = provider_error_message(exc)
                else:
                    message = str(exc)
                self.set_status(message)
        finally:
            if self.request is worker:
                self.request = None
                if self.is_mounted:
                    self._refresh_review()

    def _discard(self, message: str) -> None:
        self.pending = None
        self.set_status(message)
        self._refresh_review()

    def action_back(self) -> None:
        if self.request is not None:
            worker, self.request = self.request, None
            worker.cancel()
            self.set_status("Edit request cancelled.")
            self._refresh_review()
        elif self.pending is not None:
            self._discard("Edit discarded.")
        else:
            self.app.pop_screen()
