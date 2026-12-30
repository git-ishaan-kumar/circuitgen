"""Shared desktop palette, spacing and branding."""
from pathlib import Path

from PySide6.QtGui import QColor, QIcon, QPalette
from PySide6.QtWidgets import QApplication

SPACE = 8


def application_icon() -> QIcon:
    # Multi-size ICO converted from assets/icon-dark.svg.
    return QIcon(str(Path(__file__).with_name("circuitgen.ico")))


def workspace_icon(*, dark: bool) -> QIcon:
    name = "icon-dark.svg" if dark else "icon-light.svg"
    return QIcon(str(Path(__file__).with_name(name)))


def apply_theme(app: QApplication, *, dark: bool = True) -> None:
    # Match the Playground's neutral surface and action colors.
    background, surface = ("#111111", "#191919") if dark else ("#ffffff", "#f7f7f7")
    text, muted = ("#e5e5e5", "#b8b8b8") if dark else ("#202020", "#595959")
    border, hover = ("#333333", "#242424") if dark else ("#dedede", "#ebebeb")
    primary, on_primary = ("#e5e5e5", "#111111") if dark else ("#292929", "#ffffff")
    primary_hover, primary_pressed = ("#ffffff", "#cccccc") if dark else ("#404040", "#111111")
    stale = "#f5c078" if dark else "#91500d"
    app.setStyle("Fusion")
    palette = app.palette()
    for role, color in {
        QPalette.ColorRole.Window: background,
        QPalette.ColorRole.WindowText: text,
        QPalette.ColorRole.Base: background,
        QPalette.ColorRole.AlternateBase: surface,
        QPalette.ColorRole.Text: text,
        QPalette.ColorRole.PlaceholderText: muted,
        QPalette.ColorRole.Button: surface,
        QPalette.ColorRole.ButtonText: text,
        QPalette.ColorRole.Highlight: primary,
        QPalette.ColorRole.HighlightedText: on_primary,
        QPalette.ColorRole.ToolTipBase: surface,
        QPalette.ColorRole.ToolTipText: text,
    }.items():
        palette.setColor(role, QColor(color))
    app.setPalette(palette)
    app.setStyleSheet(f"""
        QFrame#documentCard {{
            background: {surface};
            border: 1px solid {border};
            border-radius: 6px;
        }}
        QFrame#paneHeader {{
            background: {surface}; border-top: 1px solid {border};
            border-bottom: 1px solid {border};
        }}
        QFrame#checks {{ background: {surface}; border-top: 1px solid {border}; }}
        QSplitter::handle {{ background: {border}; width: 3px; }}
        QSplitter::handle:hover {{ background: {muted}; }}
        QToolButton {{
            background: transparent; border: 1px solid transparent;
            border-radius: 4px; padding: 5px 9px;
        }}
        QToolButton:hover, QToolButton:checked {{ background: {hover}; }}
        QToolButton:focus {{ border-color: {muted}; }}
        QToolButton:disabled {{ color: {muted}; }}
        QToolButton[variant="primary"] {{
            background: {primary}; color: {on_primary}; font-weight: 600; padding: 6px 16px;
        }}
        QToolButton[variant="primary"]:hover {{ background: {primary_hover}; }}
        QToolButton[variant="primary"]:disabled {{ background: {border}; color: {muted}; }}
        QLabel#stale {{ color: {stale}; }}
        QLabel[muted="true"], QStatusBar {{ color: {muted}; }}
        QMenuBar {{ background: {surface}; border-bottom: 1px solid {border}; }}
        QMenuBar::item {{ padding: 6px 12px; }}
        QMenu {{ background: {surface}; border: 1px solid {border}; padding: 4px; }}
        QMenu::item {{ padding: 6px 26px 6px 12px; }}
        QMenu::item:selected, QMenuBar::item:selected {{
            background: {hover}; color: {text};
        }}
        QStatusBar {{ border-top: 1px solid {border}; padding-left: 8px; }}
        QFrame#welcomeDivider {{ background: {border}; }}
        QLabel#welcomeIcon {{ background: {hover}; border-radius: 6px; }}
        QListWidget#welcomeRecents {{ background: transparent; border: none; }}
        QListWidget#welcomeRecents::item:selected {{ background: {hover}; }}
        QPushButton[variant="welcomeRow"] {{
            background: transparent; color: {text}; border: none;
            border-radius: 5px; padding: 5px 8px;
        }}
        QPushButton[variant="welcomeRow"]:hover,
        QPushButton[variant="welcomeRow"]:focus {{ background: {hover}; }}
        QPushButton[variant="welcomeRow"]:disabled {{ color: {muted}; }}
        QPushButton[variant="secondary"] {{
            background: {surface}; color: {text}; border: 1px solid {border};
            padding: 6px 9px; border-radius: 4px;
        }}
        QPushButton[variant="secondary"]:hover,
        QPushButton[variant="secondary"]:focus {{ background: {hover}; }}
        QPushButton[variant="secondary"]:disabled {{ color: {muted}; }}
        QPushButton[variant="primary"] {{
            background: {primary}; color: {on_primary};
            padding: 11px 18px; border: none;
            border-radius: 4px; font-weight: 500;
        }}
        QPushButton[variant="primary"]:hover {{ background: {primary_hover}; }}
        QPushButton[variant="primary"]:focus {{ background: {primary_hover}; }}
        QPushButton[variant="primary"]:pressed {{ background: {primary_pressed}; }}
        QPushButton[variant="primary"]:disabled {{
            background: {border}; color: {muted};
        }}
    """)
