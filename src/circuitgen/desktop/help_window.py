"""Searchable desktop help window: topic list, live search, content pane."""
from __future__ import annotations

import json
from pathlib import Path

from PySide6.QtCore import QSize, Qt, QUrl, Signal
from PySide6.QtGui import QDesktopServices, QIcon, QPainter, QPixmap, QShowEvent
from PySide6.QtWidgets import (
    QDialog, QGridLayout, QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem,
    QPushButton, QScrollArea, QSplitter, QStackedWidget, QTextBrowser, QVBoxLayout,
    QWidget,
)

from circuitgen import __version__
from circuitgen._help_resources import DOCUMENTATION_URL

from .help_topics import HELP_TOPICS, HelpTopic, search_topics
from .theme import SPACE

_DOCS_PAGES = (
    ("Getting Started", "getting-started"),
    ("Examples", "examples"),
    ("Command Line", "command-line"),
)


class HelpDialog(QDialog):
    """Help topics with live search; content comes from ``help_topics``."""

    def __init__(self, parent, topics: tuple[HelpTopic, ...] = HELP_TOPICS) -> None:
        super().__init__(parent)
        self.topics = topics
        self.setWindowTitle("Desktop Guide")
        self.resize(820, 560)
        self.setMinimumSize(560, 400)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(2 * SPACE, 2 * SPACE, 2 * SPACE, 2 * SPACE)
        layout.setSpacing(SPACE)

        self.search = QLineEdit()
        self.search.setPlaceholderText("Search help topics")
        self.search.setAccessibleName("Search help topics")
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(self._refresh_topics)
        layout.addWidget(self.search)

        splitter = QSplitter(Qt.Orientation.Horizontal)
        self.topic_list = QListWidget()
        self.topic_list.setObjectName("helpTopics")
        self.topic_list.setAccessibleName("Help topics")
        self.topic_list.currentItemChanged.connect(self._show_topic)
        self.empty_label = QLabel()
        self.empty_label.setTextFormat(Qt.TextFormat.PlainText)
        self.empty_label.setProperty("muted", True)
        self.empty_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.empty_label.setWordWrap(True)
        self.topic_pages = QStackedWidget()
        self.topic_pages.addWidget(self.topic_list)
        self.topic_pages.addWidget(self.empty_label)
        splitter.addWidget(self.topic_pages)

        content = QWidget()
        content_layout = QVBoxLayout(content)
        content_layout.setContentsMargins(SPACE, 0, 0, 0)
        content_layout.setSpacing(SPACE)
        self.topic_title = QLabel()
        self.topic_title.setTextFormat(Qt.TextFormat.PlainText)
        font = self.topic_title.font()
        font.setPointSizeF(14)
        font.setBold(True)
        self.topic_title.setFont(font)
        content_layout.addWidget(self.topic_title)
        self.viewer = QTextBrowser()
        self.viewer.setObjectName("helpContent")
        self.viewer.setAccessibleName("Help topic content")
        self.viewer.setOpenExternalLinks(True)
        content_layout.addWidget(self.viewer, 1)
        splitter.addWidget(content)
        splitter.setStretchFactor(0, 1)
        splitter.setStretchFactor(1, 3)
        splitter.setSizes([220, 560])
        layout.addWidget(splitter, 1)

        footer = QHBoxLayout()
        footer.addWidget(self._action("Online docs", lambda: self._open_url(DOCUMENTATION_URL)))
        footer.addStretch()
        footer.addWidget(self._action("Close", self.close))
        layout.addLayout(footer)
        self._refresh_topics("")

    @staticmethod
    def _action(label, callback):
        button = QPushButton(label)
        button.setProperty("variant", "secondary")
        button.clicked.connect(lambda checked=False: callback())
        return button

    @staticmethod
    def _open_url(url):
        QDesktopServices.openUrl(QUrl(url))

    def showEvent(self, event: QShowEvent) -> None:
        super().showEvent(event)
        self.search.setFocus()
        self.search.selectAll()

    def select_topic(self, topic_id: str) -> bool:
        """Show ``topic_id``, clearing any search that hides it."""
        if topic_id not in {topic.id for topic in self.topics}:
            return False
        if self.search.text():
            # Clearing triggers a refresh with the full topic list.
            self.search.clear()
        for row in range(self.topic_list.count()):
            if self.topic_list.item(row).data(Qt.ItemDataRole.UserRole) == topic_id:
                self.topic_list.setCurrentRow(row)
                return True
        return False

    def _refresh_topics(self, query: str) -> None:
        current = self.topic_list.currentItem()
        current_id = current.data(Qt.ItemDataRole.UserRole) if current else None
        matches = search_topics(query, self.topics)
        self.topic_list.clear()
        for topic in matches:
            item = QListWidgetItem(topic.title)
            item.setData(Qt.ItemDataRole.UserRole, topic.id)
            self.topic_list.addItem(item)
        if matches:
            self.topic_pages.setCurrentWidget(self.topic_list)
            row = next(
                (index for index, topic in enumerate(matches) if topic.id == current_id),
                0,
            )
            self.topic_list.setCurrentRow(row)
        else:
            self.topic_pages.setCurrentWidget(self.empty_label)
            self.empty_label.setText(
                f'No help topics match "{query.strip()}".\n'
                "Try different words, or clear the search to see every topic."
            )
            self.topic_title.setText("No results")
            self.viewer.setPlainText(
                "No help topics match your search. "
                "Clear the search box to see every topic again."
            )

    def _show_topic(self, item: QListWidgetItem | None) -> None:
        if item is None:
            return
        topic_id = item.data(Qt.ItemDataRole.UserRole)
        topic = next((topic for topic in self.topics if topic.id == topic_id), None)
        if topic is None:
            return
        self.topic_title.setText(topic.title)
        self.viewer.setMarkdown(topic.body.replace("{version}", __version__))
        self.viewer.verticalScrollBar().setValue(0)


class HelpLauncher(QDialog):
    """Compact entry point for the desktop help tools."""

    guide_requested = Signal(str)
    examples_requested = Signal()

    def __init__(self, parent):
        super().__init__(parent)
        self.setWindowTitle("Help")
        self.setMinimumWidth(380)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 20)
        layout.setSpacing(SPACE)
        heading = QLabel("Help")
        font = heading.font()
        font.setPointSizeF(font.pointSizeF() + 3)
        font.setBold(True)
        heading.setFont(font)
        layout.addWidget(heading)
        for label, topic in (
            ("Getting started", "getting-started"),
            ("Keyboard shortcuts", "keyboard-shortcuts"),
            ("Examples", "examples"),
            ("Troubleshooting", "troubleshooting"),
            ("Documentation", None),
        ):
            button = HelpDialog._action(label, lambda topic=topic: self._open(topic))
            layout.addWidget(button)

    def _open(self, topic):
        if topic is None:
            QDesktopServices.openUrl(QUrl(DOCUMENTATION_URL))
            return
        self.accept()
        if topic == "examples":
            self.examples_requested.emit()
        else:
            self.guide_requested.emit(topic)


class ExamplesDialog(QDialog):
    """The shared Playground examples, available without a network connection."""

    example_selected = Signal(str)
    _assets = Path(__file__).with_name("examples")

    def __init__(self, parent):
        super().__init__(parent)
        self.setWindowTitle("Examples")
        self.setMinimumSize(500, 320)
        self.resize(640, 490)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(SPACE)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        gallery = QWidget()
        grid = QGridLayout(gallery)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setSpacing(SPACE)
        for index, item in enumerate(json.loads((self._assets / "catalog.json").read_text(encoding="utf-8"))):
            example_id = item["id"]
            button = HelpDialog._action(item["name"], lambda example_id=example_id: self._select(example_id))
            button.setObjectName("exampleCard")
            button.setIcon(self._thumbnail(example_id))
            button.setIconSize(QSize(80, 54))
            button.setMinimumHeight(66)
            grid.addWidget(button, index // 2, index % 2)
        grid.setColumnStretch(0, 1)
        grid.setColumnStretch(1, 1)
        scroll.setWidget(gallery)
        layout.addWidget(scroll)
        layout.addWidget(HelpDialog._action("Close", self.reject), alignment=Qt.AlignmentFlag.AlignRight)

    def _thumbnail(self, example_id):
        size = QSize(160, 108)
        diagram = QIcon(str(self._assets / f"{example_id}.svg")).pixmap(size)
        preview = QPixmap(size)
        preview.fill(Qt.GlobalColor.white)
        painter = QPainter(preview)
        try:
            painter.drawPixmap((preview.width() - diagram.width()) // 2,
                               (preview.height() - diagram.height()) // 2, diagram)
        finally:
            painter.end()
        preview.setDevicePixelRatio(2)
        return QIcon(preview)

    def _select(self, example_id):
        source = (self._assets / f"{example_id}.json").read_text(encoding="utf-8")
        self.accept()
        self.example_selected.emit(source)
