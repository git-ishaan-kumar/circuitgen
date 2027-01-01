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
    destructive = "#f09292" if dark else "#a32e35"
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
    dropdown_arrow = Path(__file__).with_name("icons").joinpath("chevron-down.svg").as_posix()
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
        QFrame#statusDivider {{ background: {border}; }}
        QFrame#checks {{ background: {surface}; border-top: 1px solid {border}; }}
        QFrame#aiEditPanel {{ background: {surface}; border-bottom: 1px solid {border}; }}
        QTextBrowser#aiProposalDiff {{
            background: {background}; color: {text}; border: 1px solid {border};
            border-radius: 4px; padding: 6px; font-family: Consolas, monospace;
        }}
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
        QToolButton[variant="export"] {{
            border-color: {border}; padding-right: 22px; font-weight: 600;
        }}
        QToolButton[variant="export"]::menu-indicator {{
            subcontrol-origin: padding; subcontrol-position: right center; right: 7px;
        }}
        QMenu#exportMenu {{ padding: 6px; border-radius: 7px; }}
        QMenu#exportMenu::item {{
            padding: 8px 14px 8px 32px; border-radius: 4px;
        }}
        QMenu#exportMenu::separator {{
            height: 1px; margin: 5px 6px; background: {border};
        }}
        QLabel#exportHeading, QLabel#settingsHeading {{
            color: {muted}; font-size: 11px; font-weight: 600; padding: 5px 8px;
        }}
        QLabel#stale {{ color: {stale}; }}
        QLabel[muted="true"], QStatusBar {{ color: {muted}; }}
        QDialog {{ background: {background}; color: {text}; }}
        QLabel {{ color: {text}; }}
        QDialog QPushButton, QFrame#aiEditPanel QPushButton {{
            background: {surface}; color: {text}; border: 1px solid {border};
            border-radius: 5px; min-height: 18px; padding: 6px 12px;
        }}
        QDialog QPushButton:hover, QDialog QPushButton:focus,
        QFrame#aiEditPanel QPushButton:hover, QFrame#aiEditPanel QPushButton:focus {{
            background: {hover}; border-color: {muted};
        }}
        QDialog QPushButton:pressed {{ background: {border}; }}
        QDialog QPushButton:disabled {{ color: {muted}; border-color: {border}; }}
        QDialog QPushButton[iconOnly="true"] {{ min-width: 20px; padding: 6px 7px; }}
        QDialog QPushButton[iconOnly="true"]:checked {{ background: {hover}; border-color: {muted}; }}
        QMenuBar {{ background: {surface}; border-bottom: 1px solid {border}; }}
        QMenuBar::item {{ padding: 6px 12px; }}
        QMenu {{ background: {surface}; border: 1px solid {border}; padding: 4px; }}
        QMenu::item {{ padding: 6px 26px 6px 12px; }}
        QMenu::item:selected, QMenuBar::item:selected {{
            background: {hover}; color: {text};
        }}
        QStatusBar {{ border-top: 1px solid {border}; padding-left: 8px; }}
        QDialog QLineEdit, QDialog QPlainTextEdit, QDialog QTextEdit,
        QDialog QComboBox, QDialog QAbstractSpinBox {{
            background: {surface}; color: {text}; border: 1px solid {border};
            border-radius: 5px; padding: 7px 9px;
            selection-background-color: {primary}; selection-color: {on_primary};
        }}
        QDialog QLineEdit:hover, QDialog QPlainTextEdit:hover, QDialog QTextEdit:hover,
        QDialog QComboBox:hover, QDialog QAbstractSpinBox:hover {{ border-color: {muted}; }}
        QDialog QLineEdit:focus, QDialog QPlainTextEdit:focus, QDialog QTextEdit:focus,
        QDialog QComboBox:focus, QDialog QAbstractSpinBox:focus {{ border-color: {muted}; }}
        QDialog QLineEdit:disabled, QDialog QPlainTextEdit:disabled, QDialog QTextEdit:disabled,
        QDialog QComboBox:disabled, QDialog QAbstractSpinBox:disabled {{ color: {muted}; }}
        QDialog QComboBox {{ padding-right: 26px; }}
        QDialog QComboBox::drop-down {{ border: none; width: 24px; }}
        QDialog QComboBox QAbstractItemView {{
            background: {surface}; color: {text}; border: 1px solid {border};
            selection-background-color: {hover}; selection-color: {text};
            outline: none; padding: 3px;
        }}
        QDialog#bomDialog QComboBox::down-arrow {{
            image: url("{dropdown_arrow}"); width: 14px; height: 14px;
        }}
        QScrollArea#bomScroll {{ border: none; background: {background}; }}
        QLabel#bomSection {{ font-weight: 600; padding-top: 4px; }}
        QDialog#bomDialog QTableWidget {{
            background: {surface}; color: {text}; border: 1px solid {border};
            border-radius: 5px; gridline-color: {border};
            selection-background-color: {hover}; selection-color: {text};
        }}
        QDialog#bomDialog QHeaderView::section {{
            background: {hover}; color: {text}; font-weight: 600; padding: 5px;
            border: none; border-bottom: 1px solid {border};
        }}
        QDialog#bomDialog QTableWidget::item {{ padding: 4px 6px; }}
        QDialog QCheckBox {{
            color: {text}; spacing: 8px; padding: 3px 5px;
            border: 1px solid transparent; border-radius: 4px;
        }}
        QDialog QCheckBox:hover {{ background: {hover}; }}
        QDialog QCheckBox:focus {{ border-color: {muted}; }}
        QDialogButtonBox {{ button-layout: 0; }}
        QDialog QProgressBar {{
            background: {surface}; color: {text}; border: 1px solid {border};
            border-radius: 4px; min-height: 8px; text-align: center;
        }}
        QDialog QProgressBar::chunk {{ background: {primary}; border-radius: 3px; }}
        QScrollBar:vertical, QScrollBar:horizontal {{
            background: transparent; border: none; width: 9px; height: 9px; margin: 0;
        }}
        QScrollBar::handle:vertical, QScrollBar::handle:horizontal {{
            background: {border}; min-width: 24px; min-height: 24px; border-radius: 4px;
        }}
        QScrollBar::handle:vertical:hover, QScrollBar::handle:horizontal:hover {{ background: {muted}; }}
        QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; }}
        QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}
        QFrame#dialogSectionDivider {{ background: {border}; border: none; max-height: 1px; }}
        QLabel#dialogSectionHeading {{ color: {muted}; font-size: 11px; font-weight: 600; }}
        QToolButton[variant="toolbarIcon"] {{
            background: {surface}; color: {text}; border: 1px solid {border};
            border-radius: 5px; padding: 5px;
        }}
        QToolButton[variant="toolbarIcon"]:hover,
        QToolButton[variant="toolbarIcon"]:focus,
        QToolButton[variant="toolbarIcon"]:checked {{ background: {hover}; border-color: {muted}; }}
        QToolButton[variant="toolbarIcon"]:pressed {{ background: {border}; }}
        QToolButton[variant="toolbarIcon"]:disabled {{ color: {muted}; }}
        QPushButton[variant="destructive"] {{
            background: transparent; color: {destructive}; border-color: {border};
        }}
        QPushButton[variant="destructive"]:hover {{ background: {hover}; }}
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
        QPushButton#clearRecents:hover:enabled {{ color: {destructive}; background: transparent; }}
        QListWidget#welcomeRecents QScrollBar:vertical {{
            background: transparent; width: 9px; margin: 0;
        }}
        QListWidget#welcomeRecents QScrollBar::handle:vertical {{
            background: {border}; min-height: 24px; border-radius: 4px;
        }}
        QListWidget#welcomeRecents QScrollBar::handle:vertical:hover {{ background: {muted}; }}
        QListWidget#welcomeRecents QScrollBar::add-line:vertical,
        QListWidget#welcomeRecents QScrollBar::sub-line:vertical {{ height: 0; }}
        QListWidget#welcomeRecents QScrollBar::add-page:vertical,
        QListWidget#welcomeRecents QScrollBar::sub-page:vertical {{ background: transparent; }}
        QPushButton[variant="welcomeRow"]:disabled {{ color: {muted}; }}
        QPushButton[variant="secondary"] {{
            background: {surface}; color: {text}; border: 1px solid {border};
            padding: 6px 12px; border-radius: 5px;
        }}
        QPushButton[variant="secondary"]:hover,
        QPushButton[variant="secondary"]:focus {{ background: {hover}; }}
        QPushButton[variant="secondary"]:disabled {{ color: {muted}; }}
        QPushButton[variant="primary"],
        QFrame#aiEditPanel QPushButton[variant="primary"] {{
            background: {primary}; color: {on_primary};
            padding: 6px 12px; border: 1px solid transparent;
            border-radius: 5px; font-weight: 600;
        }}
        QPushButton[variant="primary"]:hover,
        QFrame#aiEditPanel QPushButton[variant="primary"]:hover {{ background: {primary_hover}; }}
        QPushButton[variant="primary"]:focus,
        QFrame#aiEditPanel QPushButton[variant="primary"]:focus {{ background: {primary_hover}; }}
        QPushButton[variant="primary"]:pressed,
        QFrame#aiEditPanel QPushButton[variant="primary"]:pressed {{ background: {primary_pressed}; }}
        QPushButton[variant="primary"]:disabled,
        QFrame#aiEditPanel QPushButton[variant="primary"]:disabled {{
            background: {border}; color: {muted};
        }}
        QToolBar#editorToolbar {{
            background: {surface}; border-bottom: 1px solid {border};
            spacing: 2px; padding: 3px 6px;
        }}
        QToolBar#editorToolbar QToolButton {{
            background: transparent; color: {text}; border: none;
            border-radius: 3px; padding: 4px 8px;
        }}
        QToolBar#editorToolbar QToolButton:hover,
        QToolBar#editorToolbar QToolButton:focus {{ background: {hover}; }}
        QToolBar#editorToolbar QToolButton:disabled {{ color: {muted}; }}
        QListWidget#componentPalette {{
            background: {surface}; border: 1px solid {border};
            border-radius: 4px; outline: none;
        }}
        QListWidget#componentPalette::item {{ padding: 4px 8px; }}
        QListWidget#componentPalette::item:hover {{ background: {hover}; }}
        QListWidget#componentPalette::item:selected {{
            background: {hover}; color: {text};
        }}
        QLineEdit#paletteFilter {{
            background: {background}; color: {text};
            border: 1px solid {border}; border-radius: 4px; padding: 5px 8px;
        }}
        QPlainTextEdit#simCode, QPlainTextEdit#simConsole {{
            background: {surface}; color: {text};
            border: 1px solid {border}; border-radius: 4px; padding: 4px;
        }}
        QComboBox {{
            background: {surface}; color: {text};
            border: 1px solid {border}; border-radius: 4px; padding: 4px 8px;
        }}
        QDialog#generationDialog {{ background: {background}; color: {text}; }}
        QDialog#generationDialog QLabel#generationHeading {{ color: {text}; }}
        QDialog#generationDialog QLabel#generationDescription,
        QDialog#generationDialog QLabel#generationProviderHeading,
        QDialog#generationDialog QLabel#generationProviderModel,
        QDialog#generationDialog QLabel#generationStatus {{ color: {muted}; }}
        QDialog#generationDialog QLabel#generationFieldLabel {{
            color: {text}; font-weight: 600;
        }}
        QFrame#generationProviderCard {{
            background: {surface}; border: 1px solid {border}; border-radius: 6px;
        }}
        QDialog#generationDialog QPlainTextEdit#generationDescriptionInput {{
            background: {surface}; color: {text};
            border: 1px solid {border}; border-radius: 6px; padding: 11px 12px;
            selection-background-color: {primary}; selection-color: {on_primary};
        }}
        QDialog#jsonInputDialog QPlainTextEdit#jsonInputText {{
            background: {surface}; color: {text};
            border: 1px solid {border}; border-radius: 6px; padding: 11px 12px;
            selection-background-color: {primary}; selection-color: {on_primary};
        }}
        QDialog#generationDialog QPlainTextEdit#generationDescriptionInput:focus {{
            border: 1px solid {muted};
        }}
        QDialog#jsonInputDialog QPlainTextEdit#jsonInputText:focus {{ border: 1px solid {muted}; }}
        QDialog#generationDialog QPlainTextEdit#generationDescriptionInput:read-only {{
            color: {muted};
        }}
        QFrame#generationDivider {{ background: {border}; border: none; max-height: 1px; }}
        QDialog#generationDialog QPushButton[variant="secondary"] {{
            background: transparent; color: {text}; border: 1px solid {border};
            padding: 8px 13px; border-radius: 5px;
        }}
        QDialog#generationDialog QPushButton[variant="secondary"]:hover,
        QDialog#generationDialog QPushButton[variant="secondary"]:focus {{
            background: {hover}; border-color: {muted};
        }}
        QDialog#generationDialog QPushButton[variant="secondary"]:pressed {{
            background: {border};
        }}
        QDialog#generationDialog QPushButton[variant="secondary"]:disabled {{
            color: {muted}; border-color: {border};
        }}
        QDialog#generationDialog QPushButton[variant="primary"] {{
            padding: 8px 15px; border-radius: 5px; font-weight: 600;
        }}
        QDialog#generationDialog QPushButton[variant="primary"]:focus {{
            border: 1px solid {muted};
        }}
    """)
