"""Welcome action rows and recent circuit navigation."""
from pathlib import Path

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QFrame, QGridLayout, QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QMenu,
    QPushButton, QSizePolicy, QVBoxLayout, QWidget,
)

from .iconography import IconMark, set_lucide_icon
from .theme import SPACE

ACTIONS = (
    ("Generate", "Create a circuit from a description.", "sparkles"),
    ("Edit", "Modify an existing netlist using AI.", "pencil"),
    ("Render", "Render a JSON netlist.", "eye"),
    ("Validate", "Check electrical connections.", "shield-check"),
    ("Settings", "", "settings"),
    ("Help", "", "circle-help"),
)


def _label(text: str, *, muted: bool = False, bold: bool = False) -> QLabel:
    label = QLabel(text)
    label.setTextFormat(Qt.TextFormat.PlainText)
    label.setProperty("muted", muted)
    if bold:
        font = label.font()
        font.setBold(True)
        label.setFont(font)
    return label


def _divider() -> QFrame:
    line = QFrame()
    line.setObjectName("welcomeDivider")
    line.setFixedHeight(1)
    return line


class _Row(QPushButton):
    def __init__(self, title: str, description: str, icon: str, *, entry: str = "") -> None:
        super().__init__()
        self.setProperty("variant", entry or "welcomeRow")
        self.setAccessibleName(title)
        self.setAccessibleDescription(description)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(SPACE, 2, SPACE, 2)
        layout.setSpacing(12)
        self.mark = IconMark(icon, 18, 36 if description else 26, primary=entry == "welcomePrimary")
        if description and not entry:
            self.mark.setObjectName("welcomeIcon")
        layout.addWidget(self.mark)
        text = QWidget()
        text_layout = QVBoxLayout(text)
        text_layout.setContentsMargins(0, 0, 0, 0)
        text_layout.setSpacing(2)
        title_label = _label(title, bold=True)
        title_label.setWordWrap(True)
        text_layout.addWidget(title_label)
        if description:
            detail = _label(description, muted=True)
            detail.setWordWrap(True)
            text_layout.addWidget(detail)
        layout.addWidget(text, 1, Qt.AlignmentFlag.AlignVCenter)
        if not entry:
            self.chevron = IconMark("chevron-right", 16, 16)
            layout.addWidget(self.chevron)
            self.chevron.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        for child in (self.mark, text):
            child.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setMinimumHeight(72 if entry else 56 if description else 38)


def _column(heading: str) -> tuple[QWidget, QVBoxLayout]:
    column = QWidget()
    layout = QVBoxLayout(column)
    layout.setContentsMargins(0, 0, 0, 0)
    layout.setSpacing(SPACE)
    label = _label(heading, bold=True)
    font = label.font()
    font.setPointSizeF(13)
    label.setFont(font)
    layout.addWidget(label)
    card = QFrame()
    card.setObjectName("documentCard")
    layout.addWidget(card, 1)
    body = QVBoxLayout(card)
    body.setContentsMargins(12, 12, 12, 12)
    body.setSpacing(4)
    return column, body


class Welcome(QWidget):
    action = Signal(str)
    open_file = Signal()
    open_recent = Signal(object)
    remove_recent = Signal(object)
    clear_recents = Signal()

    def __init__(self) -> None:
        super().__init__()
        columns = QGridLayout(self)
        columns.setContentsMargins(0, 0, 0, 0)
        columns.setSpacing(2 * SPACE)
        columns.setColumnStretch(0, 1)
        columns.setColumnStretch(1, 1)
        columns.setRowStretch(1, 1)
        self.new_circuit = _Row("New Circuit", "Start a blank circuit", "plus", entry="welcomePrimary")
        self.open_netlist = _Row("Open Netlist", "Open a JSON file or paste a netlist", "folder-open",
                                 entry="welcomeSecondary")
        self.new_circuit.clicked.connect(lambda: self.action.emit("New Circuit"))
        self.open_netlist.clicked.connect(lambda: self.action.emit("Open"))
        columns.addWidget(self.new_circuit, 0, 0)
        columns.addWidget(self.open_netlist, 0, 1)
        actions, body = _column("Get Started")
        self.action_rows = []
        for label, description, icon in ACTIONS:
            if label == "Settings":
                body.addWidget(_divider())
            title = "Configure provider" if label == "Settings" else label
            row = _Row(title, description, icon)
            self.action_rows.append(row)
            row.clicked.connect(lambda checked=False, name=label: self.action.emit(name))
            body.addWidget(row)
        body.addStretch()
        columns.addWidget(actions, 1, 0)

        recent, body = _column("Recent Circuits")
        self.empty = _label("Recently opened circuits will appear here.", muted=True)
        self.empty.setWordWrap(True)
        self.empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        body.addWidget(self.empty, 1)
        self.list = QListWidget()
        self.list.setObjectName("welcomeRecents")
        self.list.setAccessibleName("Recent Circuits")
        self.list.setVerticalScrollMode(QListWidget.ScrollMode.ScrollPerPixel)
        self.list.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.list.itemActivated.connect(self._open_item)
        self.list.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.list.customContextMenuRequested.connect(self._recent_menu)
        self.remove_shortcut = QShortcut(QKeySequence(Qt.Key.Key_Delete), self.list)
        self.remove_shortcut.setContext(Qt.ShortcutContext.WidgetShortcut)
        self.remove_shortcut.activated.connect(self._remove_selected)
        body.addWidget(self.list, 1)
        body.addWidget(_divider())
        footer = QHBoxLayout()
        self.open = QPushButton("Open")
        set_lucide_icon(self.open, "folder-open")
        self.open.setProperty("variant", "welcomeRow")
        self.open.clicked.connect(self.open_file)
        footer.addWidget(self.open)
        footer.addStretch()
        self.clear = QPushButton("Clear list")
        set_lucide_icon(self.clear, "trash-2")
        self.clear.setProperty("variant", "welcomeRow")
        self.clear.setObjectName("clearRecents")
        self.clear.clicked.connect(self.clear_recents)
        footer.addWidget(self.clear)
        body.addLayout(footer)
        columns.addWidget(recent, 1, 1)
        self.refresh([])

    def refresh(self, entries: list[tuple[Path, str]]) -> None:
        self.list.clear()
        for index, (path, summary) in enumerate(entries):
            item = QListWidgetItem()
            item.setData(Qt.ItemDataRole.AccessibleTextRole, f"{path.name}: {summary}")
            item.setData(Qt.ItemDataRole.UserRole, str(path))
            item.setToolTip(str(path))
            row = _Row(path.name, summary, "file-json")
            row.setObjectName("recentCircuitRow")
            row.setToolTip(str(path))
            row.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            row.clicked.connect(lambda checked=False, entry=item: self._open_item(entry))
            entry = QWidget()
            layout = QVBoxLayout(entry)
            layout.setContentsMargins(0, 0, 0, 0)
            layout.setSpacing(8)
            row.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
            if index == 0:
                layout.addSpacing(6)
            layout.addWidget(row)
            if index + 1 < len(entries):
                layout.addWidget(_divider())
                layout.addSpacing(6)
            item.setSizeHint(QSize(0, layout.sizeHint().height()))
            self.list.addItem(item)
            self.list.setItemWidget(item, entry)
        self.list.setVisible(bool(entries))
        self.empty.setVisible(not entries)
        self.clear.setEnabled(bool(entries))

    def _open_item(self, item: QListWidgetItem) -> None:
        self.open_recent.emit(Path(item.data(Qt.ItemDataRole.UserRole)))

    def _recent_menu(self, position) -> None:
        item = self.list.itemAt(position)
        if item is None:
            return
        self.list.setCurrentItem(item)
        menu = QMenu(self)
        remove = menu.addAction("Remove from recent circuits")
        set_lucide_icon(remove, "trash-2")
        if menu.exec(self.list.viewport().mapToGlobal(position)) == remove:
            self._remove_selected()

    def _remove_selected(self) -> None:
        item = self.list.currentItem()
        if item is not None:
            self.remove_recent.emit(Path(item.data(Qt.ItemDataRole.UserRole)))
