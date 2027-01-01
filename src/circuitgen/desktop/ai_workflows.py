"""Native desktop interfaces for CircuitGen's existing AI workflows."""
from __future__ import annotations

from dataclasses import replace
from difflib import unified_diff
from functools import partial
from html import escape

from PySide6.QtCore import Qt, Signal, Slot
from PySide6.QtWidgets import (
    QDialog, QFrame, QHBoxLayout, QLabel, QPlainTextEdit, QProgressBar,
    QPushButton, QTextBrowser, QVBoxLayout, QWidget,
)

from circuitgen import CircuitError, edit, validate
from circuitgen._netlist_json import format_json
from circuitgen.tui.services.config import AppConfig, ConfigService
from circuitgen.tui.services.credentials import CredentialService

from .document import Document, check_document
from .iconography import set_lucide_icon
from .tasks import TaskRunner
from .theme import SPACE


def _provider_status(config: AppConfig) -> str:
    from circuitgen.ai import PROVIDER_DISPLAY_NAMES

    provider = config.default_provider
    model = config.explicit_model
    if not provider or not model:
        return "No provider and model selected"
    _, source = CredentialService.resolve_key(provider)
    source_label = {
        "environment": "environment variable",
        "keyring": "saved key",
        "session": "session key",
        "none": "no usable API key",
    }.get(source, source)
    return f"{PROVIDER_DISPLAY_NAMES.get(provider, provider)} · {model} · {source_label}"


def _provider_identity(config: AppConfig) -> tuple[str, str]:
    from circuitgen.ai import PROVIDER_DISPLAY_NAMES

    provider = config.default_provider
    if not provider or not config.explicit_model:
        return "No provider selected", "Choose a provider and model in Settings"
    return PROVIDER_DISPLAY_NAMES.get(provider, provider), config.explicit_model


def _generate_document(config: AppConfig, description: str) -> Document:
    result = config.generate(description, output=None, output_format="svg")
    document = check_document(None, format_json(result.netlist), draw=False)
    if not document.validation.valid:
        raise CircuitError("Generated circuit failed structural validation.")
    return replace(document, svg=result.svg)


def _propose_document(source: str, instruction: str, config: AppConfig,
                      path, style, foreground: str | None, optimize: bool):
    key, _ = CredentialService.resolve_key(config.default_provider)
    proposal = edit(source, instruction, provider=config.default_provider,
                    model=config.explicit_model, api_key=key,
                    timeout=config.request_timeout)
    proposed_source = format_json(proposal.netlist)
    document = check_document(path, proposed_source, draw=True, style=style,
                              foreground=foreground, optimize=optimize)
    if not document.validation.valid:
        raise CircuitError("Proposed edit failed structural validation.")
    if document.render_error:
        raise CircuitError(f"Could not render the proposed edit: {document.render_error}")
    diff = "".join(unified_diff(source.splitlines(keepends=True),
                                proposed_source.splitlines(keepends=True),
                                fromfile="Current netlist", tofile="Proposed netlist"))
    return proposal, document, diff


class ProgressDialog(QDialog):
    """Indeterminate progress for an existing, non-interruptible service call."""

    def __init__(self, parent, title: str, description: str) -> None:
        super().__init__(parent)
        self.setObjectName("progressDialog")
        self.setWindowTitle(title)
        self.setModal(True)
        self.setMinimumWidth(360)
        self.cancelled = False
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 18)
        layout.setSpacing(12)
        self.heading = QLabel(title)
        font = self.heading.font()
        font.setWeight(font.Weight.DemiBold)
        self.heading.setFont(font)
        layout.addWidget(self.heading)
        self.description = QLabel(description)
        self.description.setWordWrap(True)
        layout.addWidget(self.description)
        self.progress = QProgressBar()
        self.progress.setRange(0, 0)
        self.progress.setTextVisible(False)
        layout.addWidget(self.progress)
        buttons = QHBoxLayout()
        buttons.addStretch(1)
        self.cancel = QPushButton("Cancel")
        self.cancel.setProperty("variant", "secondary")
        self.cancel.clicked.connect(self._cancel)
        buttons.addWidget(self.cancel)
        layout.addLayout(buttons)

    @Slot()
    def _cancel(self) -> None:
        self.cancelled = True
        self.cancel.setDisabled(True)
        self.description.setText(
            "The provider request cannot be interrupted immediately. Its result will be discarded."
        )
        self.hide()

    def reject(self) -> None:
        self._cancel()


class GenerationDialog(QDialog):
    """Compact generation form using the shared provider and generation service."""

    generated = Signal(object)
    provider_settings_requested = Signal(object)

    def __init__(self, parent) -> None:
        super().__init__(parent)
        self.setObjectName("generationDialog")
        self.setWindowTitle("CircuitGen - Generate")
        self.setMinimumSize(520, 400)
        self.resize(600, 450)
        self._progress: ProgressDialog | None = None
        self._generated_document: Document | None = None
        self._config = ConfigService.load()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(28, 24, 28, 20)
        layout.setSpacing(0)

        heading = QLabel("Generate circuit")
        heading.setObjectName("generationHeading")
        font = heading.font()
        font.setPointSizeF(font.pointSizeF() + 3)
        font.setWeight(font.Weight.DemiBold)
        heading.setFont(font)
        layout.addWidget(heading)
        description = QLabel("Create a circuit from a natural language description.")
        description.setObjectName("generationDescription")
        description.setProperty("muted", True)
        description.setWordWrap(True)
        layout.addWidget(description)
        layout.addSpacing(20)

        description_label = QLabel("Circuit description")
        description_label.setObjectName("generationFieldLabel")
        layout.addWidget(description_label)
        layout.addSpacing(7)
        self.description = QPlainTextEdit()
        self.description.setObjectName("generationDescriptionInput")
        self.description.setAccessibleName("Circuit description")
        self.description.setPlaceholderText("Describe the circuit you want to create…")
        self.description.setMinimumHeight(145)
        self.description.setMaximumHeight(240)
        layout.addWidget(self.description)
        layout.addSpacing(16)

        provider_card = QFrame()
        provider_card.setObjectName("generationProviderCard")
        provider_layout = QHBoxLayout(provider_card)
        provider_layout.setContentsMargins(14, 10, 12, 10)
        provider_layout.setSpacing(12)
        identity = QVBoxLayout()
        identity.setContentsMargins(0, 0, 0, 0)
        identity.setSpacing(2)
        provider_heading = QLabel("Provider and model")
        provider_heading.setObjectName("generationProviderHeading")
        provider_heading.setProperty("muted", True)
        identity.addWidget(provider_heading)
        self.provider_name = QLabel()
        self.provider_name.setObjectName("generationProviderName")
        provider_font = self.provider_name.font()
        provider_font.setWeight(provider_font.Weight.DemiBold)
        self.provider_name.setFont(provider_font)
        identity.addWidget(self.provider_name)
        self.provider_model = QLabel()
        self.provider_model.setObjectName("generationProviderModel")
        self.provider_model.setProperty("muted", True)
        self.provider_model.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        identity.addWidget(self.provider_model)
        provider_layout.addLayout(identity, 1)
        self.change_provider = QPushButton("Change")
        self.change_provider.setProperty("variant", "secondary")
        self.change_provider.clicked.connect(lambda: self.provider_settings_requested.emit(self))
        provider_layout.addWidget(self.change_provider, 0, Qt.AlignmentFlag.AlignVCenter)
        layout.addWidget(provider_card)
        self.refresh_provider()
        layout.addSpacing(18)

        separator = QFrame()
        separator.setObjectName("generationDivider")
        separator.setFrameShape(QFrame.Shape.HLine)
        layout.addWidget(separator)
        layout.addSpacing(14)
        buttons = QHBoxLayout()
        buttons.setContentsMargins(0, 0, 0, 0)
        buttons.setSpacing(8)
        buttons.addStretch(1)
        self.cancel = QPushButton("Cancel")
        self.cancel.setProperty("variant", "secondary")
        self.cancel.clicked.connect(self.reject)
        buttons.addWidget(self.cancel)
        self.generate = QPushButton("Generate circuit")
        self.generate.setProperty("variant", "primary")
        self.generate.setAccessibleName("Generate circuit")
        set_lucide_icon(self.generate, "sparkles", primary=True)
        self.generate.setEnabled(False)
        self.generate.clicked.connect(self._start)
        buttons.addWidget(self.generate)
        layout.addLayout(buttons)

        self.status = QLabel()
        self.status.setObjectName("generationStatus")
        self.status.setProperty("muted", True)
        self.status.setWordWrap(True)
        layout.insertWidget(layout.count() - 1, self.status)
        self.description.textChanged.connect(self._update_enabled)
        self.tasks = TaskRunner(self)
        self.tasks.succeeded.connect(self._succeeded)
        self.tasks.failed.connect(self._failed)
        self.tasks.busy_changed.connect(self._busy_changed)

    def refresh_provider(self) -> None:
        self._config = ConfigService.load()
        name, model = _provider_identity(self._config)
        self.provider_name.setText(name)
        self.provider_model.setText(model)
        self.provider_name.setToolTip(name)
        self.provider_model.setToolTip(model)

    def _update_enabled(self) -> None:
        self.generate.setEnabled(bool(self.description.toPlainText().strip()) and not self.tasks.busy)

    def _start(self) -> None:
        text = self.description.toPlainText()
        if not text.strip():
            self._update_enabled()
            return
        config = ConfigService.load()
        if not config.default_provider or not config.explicit_model:
            self.status.setText("Choose a provider and model in Settings to generate a circuit.")
            return
        key, _ = CredentialService.resolve_key(config.default_provider)
        if not key:
            self.status.setText("Add an API key in Settings or configure the provider environment variable.")
            return
        self._config = config
        self.status.clear()
        self._progress = ProgressDialog(self, "Generating circuit",
                                        "Generating, validating and rendering with CircuitGen.")
        self._progress.show()
        self.tasks.start(partial(_generate_document, config, text))

    @Slot(object)
    def _succeeded(self, document: Document) -> None:
        if self._progress is not None and self._progress.cancelled:
            self.status.setText("Generation cancelled. The provider result was discarded.")
            return
        self._generated_document = document

    @Slot(str)
    def _failed(self, message: str) -> None:
        if self._progress is not None and self._progress.cancelled:
            self.status.setText("Generation cancelled. The provider result was discarded.")
        else:
            self.status.setText(message)

    @Slot(bool)
    def _busy_changed(self, busy: bool) -> None:
        if self._progress is not None:
            if busy:
                return
            self._progress.close()
            self._progress.deleteLater()
            self._progress = None
        self.description.setReadOnly(busy)
        self.change_provider.setEnabled(not busy)
        self.cancel.setEnabled(not busy)
        self._update_enabled()
        if not busy and self._generated_document is not None:
            document, self._generated_document = self._generated_document, None
            self.generated.emit(document)
            self.tasks.shutdown()
            self.accept()

    def reject(self) -> None:
        if self.tasks.busy:
            self.status.setText("Wait for the current request to finish, or cancel its result.")
            return
        self.tasks.shutdown()
        super().reject()


class AIEditPanel(QFrame):
    """Inline proposal and review UI; the current editor stays authoritative."""

    provider_settings_requested = Signal(object)

    def __init__(self, window) -> None:
        super().__init__(window)
        self.window = window
        self.setObjectName("aiEditPanel")
        self._dark = getattr(window, "dark_theme", True)
        self._config = ConfigService.load()
        self._snapshot: str | None = None
        self._proposal = None
        self._document: Document | None = None
        self._preview_before: tuple[str | None, str] | None = None
        self._mode = "instruction"
        self._diff_source = ""
        layout = QVBoxLayout(self)
        layout.setContentsMargins(2 * SPACE, SPACE, 2 * SPACE, SPACE)
        layout.setSpacing(SPACE)
        top = QHBoxLayout()
        self.heading = QLabel("Edit circuit with AI")
        font = self.heading.font()
        font.setWeight(font.Weight.DemiBold)
        self.heading.setFont(font)
        top.addWidget(self.heading)
        top.addStretch(1)
        self.close_button = QPushButton("Close")
        self.close_button.setProperty("variant", "secondary")
        set_lucide_icon(self.close_button, "x")
        self.close_button.clicked.connect(window.workspace.ai_edit_action.trigger)
        top.addWidget(self.close_button)
        layout.addLayout(top)

        self.explanation = QLabel("Describe a change. CircuitGen sends the current netlist and instruction to the selected AI provider.")
        self.explanation.setProperty("muted", True)
        self.explanation.setWordWrap(True)
        layout.addWidget(self.explanation)
        self.instruction = QPlainTextEdit()
        self.instruction.setAccessibleName("AI circuit editing instruction")
        self.instruction.setPlaceholderText("Describe the change to make…")
        self.instruction.setFixedHeight(76)
        layout.addWidget(self.instruction)

        provider_row = QHBoxLayout()
        self.provider = QLabel()
        self.provider.setProperty("muted", True)
        self.provider.setWordWrap(True)
        provider_row.addWidget(self.provider)
        self.change_provider = QPushButton("Change")
        self.change_provider.setProperty("variant", "secondary")
        self.change_provider.clicked.connect(lambda: self.provider_settings_requested.emit(self))
        provider_row.addWidget(self.change_provider)
        provider_row.addStretch(1)
        self.propose = QPushButton("Propose edit")
        self.propose.setProperty("variant", "primary")
        set_lucide_icon(self.propose, "sparkles", primary=True)
        self.propose.clicked.connect(self._start_proposal)
        provider_row.addWidget(self.propose)
        layout.addLayout(provider_row)

        self.review = QWidget()
        review_layout = QVBoxLayout(self.review)
        review_layout.setContentsMargins(0, 0, 0, 0)
        review_layout.setSpacing(SPACE // 2)
        self.review_heading = QLabel("Review proposed changes")
        review_layout.addWidget(self.review_heading)
        self.change_summary = QLabel()
        self.change_summary.setWordWrap(True)
        review_layout.addWidget(self.change_summary)
        self.diff = QTextBrowser()
        self.diff.setObjectName("aiProposalDiff")
        self.diff.setAccessibleName("Proposed netlist diff")
        self.diff.setMaximumHeight(180)
        review_layout.addWidget(self.diff)
        self.validation = QLabel()
        self.validation.setWordWrap(True)
        review_layout.addWidget(self.validation)
        actions = QHBoxLayout()
        actions.addStretch(1)
        self.reject_proposal = QPushButton("Reject")
        self.reject_proposal.setProperty("variant", "secondary")
        self.reject_proposal.clicked.connect(self._reject_proposal)
        actions.addWidget(self.reject_proposal)
        self.apply_proposal = QPushButton("Apply changes")
        self.apply_proposal.setProperty("variant", "primary")
        self.apply_proposal.clicked.connect(self._accept_proposal)
        actions.addWidget(self.apply_proposal)
        review_layout.addLayout(actions)
        layout.addWidget(self.review)
        self.review.hide()

        self.undo_ai = QPushButton("Undo AI edit")
        self.undo_ai.setProperty("variant", "secondary")
        self.undo_ai.setToolTip("Undo the last accepted AI edit if the netlist has not changed since.")
        self.undo_ai.clicked.connect(self._undo_ai_edit)
        self.undo_ai.hide()
        layout.addWidget(self.undo_ai, alignment=Qt.AlignmentFlag.AlignRight)
        self._undo_before: str | None = None
        self._undo_after: str | None = None

        self.status = QLabel()
        self.status.setWordWrap(True)
        self.status.setProperty("muted", True)
        layout.addWidget(self.status)
        self.tasks = TaskRunner(self)
        self.tasks.succeeded.connect(self._proposal_ready)
        self.tasks.failed.connect(self._proposal_failed)
        self.tasks.busy_changed.connect(self._busy_changed)
        self.window.workspace.editor.textChanged.connect(self._editor_changed)
        self.refresh_provider()

    def refresh_provider(self) -> None:
        self._config = ConfigService.load()
        self.provider.setText(_provider_status(self._config))
        self.provider.setToolTip(self.provider.text())

    def reset_for_document(self) -> None:
        self._proposal = None
        self._document = None
        self._snapshot = None
        self._preview_before = None
        self._mode = "instruction"
        self.instruction.clear()
        self.status.clear()
        self.review.hide()
        self.heading.setText("Edit circuit with AI")
        self.instruction.show()
        self.provider.show()
        self.change_provider.show()
        self.propose.show()
        self._undo_before = None
        self._undo_after = None
        self.undo_ai.hide()

    def set_dark(self, dark: bool) -> None:
        self._dark = dark
        if self._mode == "review" and self._diff_source:
            self._render_diff(self._diff_source)

    def _start_proposal(self) -> None:
        source = self.window.workspace.editor.source()
        instruction = self.instruction.toPlainText()
        if not instruction.strip():
            self.status.setText("Enter an editing instruction first.")
            return
        try:
            config = ConfigService.load()
            if not config.default_provider or not config.explicit_model:
                raise ValueError("Choose a provider and model in Settings before editing.")
            key, _ = CredentialService.resolve_key(config.default_provider)
            if not key:
                raise ValueError("Add an API key in Settings or configure the provider environment variable.")
            from circuitgen._netlist_json import parse_json
            checked = validate(parse_json(source))
            if not checked.valid:
                raise ValueError("Fix the current netlist before using AI Edit: " + " ".join(checked.errors))
        except (ValueError, CircuitError) as exc:
            self.status.setText(str(exc))
            return
        self._config = config
        self._snapshot = source
        self._proposal = None
        self._document = None
        self._preview_before = None
        self._mode = "pending"
        self.status.setText("Preparing a proposal from the current netlist…")
        progress = ProgressDialog(self, "Proposing circuit edit",
                                  "Sending the current netlist and instruction, then validating and rendering the proposal.")
        self._progress = progress
        progress.show()
        self.tasks.start(partial(_propose_document, source, instruction, config,
                                 self.window.path, self.window.schematic_style,
                                 self.window.foreground, self.window.optimize))

    @Slot(object)
    def _proposal_ready(self, result) -> None:
        if self._progress is not None and self._progress.cancelled:
            self.status.setText("Proposal cancelled. The provider result was discarded.")
            self._mode = "instruction"
            return
        if self.window.workspace.editor.source() != self._snapshot:
            self.status.setText("The netlist changed while the proposal was being prepared. Propose again.")
            self._mode = "instruction"
            return
        proposal, document, diff = result
        self._proposal, self._document = proposal, document
        preview = self.window.workspace.preview
        self._preview_before = (preview.source, preview._svg)
        self.window.workspace.preview_heading.setText("<b>Proposed preview</b>")
        self.window.workspace.preview.show_schematic(document.source, document.svg)
        self.window.workspace._source_changed()
        self.change_summary.setText(self._change_summary(proposal.changes))
        self._render_diff(diff)
        report = proposal.electrical_report
        self.validation.setText(
            f"Structure valid · ERC: {len(report.errors)} errors, {len(report.warnings)} warnings"
        )
        self._mode = "review"
        self.heading.setText("Review proposed changes")
        self.review.show()
        self.instruction.hide()
        self.provider.hide()
        self.change_provider.hide()
        self.propose.hide()
        self.status.clear()

    @staticmethod
    def _change_summary(changes) -> str:
        if not changes:
            return "No netlist changes were proposed."
        return "Proposed changes: " + "; ".join(
            f"{change.entity} {change.reference} " +
            ("added" if change.before is None else "removed" if change.after is None else "updated")
            for change in changes
        )

    def _render_diff(self, diff: str) -> None:
        self._diff_source = diff
        removed, added, normal = (("#f0a0a5", "#a6d8ae", "#e5e5e5") if self._dark
                                  else ("#9f2835", "#176b36", "#202020"))
        rows = []
        for line in diff.splitlines():
            color = added if line.startswith("+") and not line.startswith("+++") else \
                removed if line.startswith("-") and not line.startswith("---") else normal
            rows.append(f"<div style='color:{color}; white-space:pre-wrap'>{escape(line)}</div>")
        self.diff.setHtml("".join(rows) or "<i>No textual differences.</i>")

    @Slot(str)
    def _proposal_failed(self, message: str) -> None:
        self._mode = "instruction"
        self.status.setText(message)

    @Slot(bool)
    def _busy_changed(self, busy: bool) -> None:
        progress = getattr(self, "_progress", None)
        if progress is not None and not busy:
            progress.close()
            progress.deleteLater()
            self._progress = None
        self.instruction.setReadOnly(busy)
        self.propose.setEnabled(not busy)
        self.change_provider.setEnabled(not busy)

    @Slot()
    def _editor_changed(self) -> None:
        self._sync_undo()
        if self._mode == "review" and self.window.workspace.editor.source() != self._snapshot:
            self._restore_preview()
            self._clear_review()
            self.status.setText("The netlist changed. The proposal was discarded; propose again.")

    def _restore_preview(self) -> None:
        before = self._preview_before
        preview = self.window.workspace.preview
        if before and before[0] is not None:
            preview.show_schematic(before[0], before[1])
        else:
            preview.clear()
        self.window.workspace.preview_heading.setText("<b>Preview</b>")
        self.window.workspace._source_changed()
        self._preview_before = None

    def _clear_review(self) -> None:
        self._proposal = None
        self._document = None
        self._snapshot = None
        self._mode = "instruction"
        self.heading.setText("Edit circuit with AI")
        self.review.hide()
        self.instruction.show()
        self.provider.show()
        self.change_provider.show()
        self.propose.show()

    @Slot()
    def _reject_proposal(self) -> None:
        self._restore_preview()
        self._clear_review()
        self.status.setText("Proposal rejected. Your netlist and editing instruction are unchanged.")
        self.instruction.setFocus()

    @Slot()
    def _accept_proposal(self) -> None:
        if self._document is None or self._snapshot is None:
            return
        editor = self.window.workspace.editor
        if editor.source() != self._snapshot:
            self._editor_changed()
            return
        document = self._document
        self._mode = "applying"
        editor.replace_source(document.source)
        self._undo_before = self._snapshot
        self._undo_after = document.source
        self.window._accept_ai_document(document)
        self.window.workspace.preview_heading.setText("<b>Preview</b>")
        self._preview_before = None
        self._clear_review()
        self.status.setText("Changes applied. Save the circuit to write them to disk.")
        self.instruction.clear()
        self.instruction.setFocus()
        self.undo_ai.show()
        self._sync_undo()

    @Slot()
    def _undo_ai_edit(self) -> None:
        editor = self.window.workspace.editor
        if self._undo_before is None or editor.source() != self._undo_after:
            self.status.setText("Undo is unavailable because the netlist has changed since the AI edit.")
            self._sync_undo()
            return
        editor.undo()
        if editor.source() == self._undo_before:
            self.window.check(draw=True)
            self.status.setText("AI edit undone. Save to keep the restored netlist.")
        self._sync_undo()

    def _sync_undo(self) -> None:
        if self._undo_before is None:
            self.undo_ai.hide()
            return
        unchanged = self.window.workspace.editor.source() == self._undo_after
        self.undo_ai.setEnabled(unchanged and not self.tasks.busy and not self.window.tasks.busy)
        self.undo_ai.setToolTip(
            "Undo the last accepted AI edit." if unchanged
            else "Unavailable: the netlist changed after the AI edit."
        )

    def cancel_pending_result(self) -> None:
        progress = getattr(self, "_progress", None)
        if progress is not None:
            progress._cancel()

