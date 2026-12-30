"""Collapsible structural validation and electrical rule check results."""
from __future__ import annotations

from html import escape

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFrame, QTextBrowser, QToolButton, QVBoxLayout

from .document import Document
from .theme import SPACE


def _count(number: int, noun: str) -> str:
    return f"{number} {noun}" + ("" if number == 1 else "s")


class Diagnostics(QFrame):
    def __init__(self) -> None:
        super().__init__()
        self.setObjectName("checks")
        self.toggle = QToolButton()
        self.toggle.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.toggle.setCheckable(True)
        self.toggle.toggled.connect(self._expand)
        self.details = QTextBrowser()
        self.details.setAccessibleName("Check results")
        self.details.setFrameShape(QFrame.Shape.NoFrame)
        self.details.setMaximumHeight(200)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(SPACE, 4, SPACE, 4)
        layout.setSpacing(4)
        layout.addWidget(self.toggle, alignment=Qt.AlignmentFlag.AlignLeft)
        layout.addWidget(self.details)
        self.clear()

    def _expand(self, expanded: bool) -> None:
        self.details.setVisible(expanded)
        self.toggle.setArrowType(Qt.ArrowType.DownArrow if expanded else Qt.ArrowType.RightArrow)

    def clear(self) -> None:
        self.toggle.setChecked(False)
        self._expand(False)
        self.toggle.setText("Checks pending")
        self.toggle.setEnabled(False)
        self.details.clear()

    def show_results(self, document: Document, *, expand: bool) -> None:
        report = document.validation.electrical_report
        lines = []
        if report is None:
            summary = "Structure failed   ·   Electrical checks skipped"
            for message in document.validation.errors:
                lines.append(f"<p><b>Structure error</b> &nbsp; {escape(message)}</p>")
        else:
            counts = ", ".join([
                _count(len(report.errors), "error"),
                _count(len(report.warnings), "warning"),
                f"{len(report.infos)} info",
            ])
            summary = f"Structure passed   ·   ERC   {counts}"
            if not report.issues:
                lines.append("<p>No electrical issues found by the implemented checks.</p>")
            for issue in report.issues:
                refs = escape(", ".join(issue.refs))
                suggestion = f"<br>{escape(issue.suggestion)}" if issue.suggestion else ""
                lines.append(
                    f"<p><b>{escape(issue.severity.title())}</b> &nbsp; "
                    f"<code>{escape(issue.code)}</code> &nbsp; {refs}"
                    f"<br>{escape(issue.message)}{suggestion}</p>"
                )
            lines.append("<p><i>These checks do not guarantee electrical correctness or safety.</i></p>")
        if document.render_error:
            lines.insert(0, f"<p><b>Render failed</b> &nbsp; {escape(document.render_error)}</p>")
        self.toggle.setText(summary)
        self.toggle.setEnabled(True)
        self.details.setHtml("".join(lines))
        if expand or report is None or document.render_error or report.errors:
            self.toggle.setChecked(True)
