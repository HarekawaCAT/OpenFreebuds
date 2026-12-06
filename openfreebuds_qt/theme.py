"""Global light theme for OpenFreebuds.

The upstream UI styles everything through ``palette(base)`` /
``palette(highlight)`` / ``palette(alternate-base)`` roles rather than
hard-coded colors, so replacing the application palette re-skins every
widget without touching a single ``.ui`` layout. The stylesheet below
then adds the shape language (radius, borders, spacing, typography).

Widget-level stylesheets declared inside the ``.ui`` files still win over
this one, which is intentional: they carry the structural rules.
"""
from __future__ import annotations

from PyQt6.QtGui import QColor, QPalette

BG_WINDOW = "#f5f6f8"
BG_BASE = "#ffffff"
BG_ALT = "#f0f2f5"
TEXT = "#1f2328"
TEXT_MUTED = "#656d76"
ACCENT = "#1677ff"
BORDER = "#dfe3e8"
BORDER_STRONG = "#c9d0d9"


def build_palette() -> QPalette:
    palette = QPalette()
    roles = QPalette.ColorRole

    palette.setColor(roles.Window, QColor(BG_WINDOW))
    palette.setColor(roles.WindowText, QColor(TEXT))
    palette.setColor(roles.Base, QColor(BG_BASE))
    palette.setColor(roles.AlternateBase, QColor(BG_ALT))
    palette.setColor(roles.Text, QColor(TEXT))
    palette.setColor(roles.BrightText, QColor("#ffffff"))
    palette.setColor(roles.Button, QColor(BG_BASE))
    palette.setColor(roles.ButtonText, QColor(TEXT))
    palette.setColor(roles.Highlight, QColor(ACCENT))
    palette.setColor(roles.HighlightedText, QColor("#ffffff"))
    palette.setColor(roles.ToolTipBase, QColor(BG_BASE))
    palette.setColor(roles.ToolTipText, QColor(TEXT))
    palette.setColor(roles.PlaceholderText, QColor(TEXT_MUTED))
    palette.setColor(roles.Link, QColor(ACCENT))
    palette.setColor(roles.LinkVisited, QColor("#7a5af8"))

    disabled = QPalette.ColorGroup.Disabled
    palette.setColor(disabled, roles.WindowText, QColor("#9aa4b2"))
    palette.setColor(disabled, roles.Text, QColor("#9aa4b2"))
    palette.setColor(disabled, roles.ButtonText, QColor("#9aa4b2"))
    return palette


GLOBAL_QSS = f"""
* {{
    font-family: "Microsoft YaHei UI", "Segoe UI", "PingFang SC", sans-serif;
    font-size: 13px;
}}

QPushButton {{
    border: 1px solid {BORDER};
    border-radius: 6px;
    padding: 6px 14px;
    background: {BG_BASE};
    color: {TEXT};
}}
QPushButton:hover {{ background: #f3f5f9; border-color: {BORDER_STRONG}; }}
QPushButton:pressed {{ background: #e8ecf2; }}
QPushButton:disabled {{ color: #9aa4b2; background: #fafbfc; }}
QPushButton:focus {{ border-color: {ACCENT}; }}

/* Flat buttons are icon-only affordances (the header menu button, expanders).
   The bordered/padded chrome above is meant for text buttons and would blow
   their 22x32 box up to a tall pill. */
QPushButton[flat="true"] {{
    border: none;
    padding: 0;
    background: transparent;
}}
QPushButton[flat="true"]:hover {{
    background: #eef1f6;
    border-radius: 6px;
}}
QPushButton[flat="true"]:pressed {{
    background: #e3e8ef;
}}

QToolButton {{
    border: 1px solid transparent;
    border-radius: 6px;
    padding: 4px;
    background: transparent;
}}
QToolButton:hover {{ background: #eef1f6; }}
QToolButton:pressed {{ background: #e3e8ef; }}

QComboBox {{
    border: 1px solid {BORDER};
    border-radius: 6px;
    padding: 4px 10px;
    background: {BG_BASE};
    min-height: 22px;
}}
QComboBox:hover {{ border-color: {BORDER_STRONG}; }}
QComboBox:focus {{ border-color: {ACCENT}; }}
QComboBox::drop-down {{ border: none; width: 20px; }}
QComboBox QAbstractItemView {{
    border: 1px solid {BORDER};
    border-radius: 6px;
    background: {BG_BASE};
    padding: 4px;
    outline: none;
    selection-background-color: #e8f1ff;
    selection-color: {TEXT};
}}
QComboBox QAbstractItemView::item {{
    padding: 5px 8px;
    border-radius: 4px;
    min-height: 20px;
}}

QLineEdit, QSpinBox, QDoubleSpinBox {{
    border: 1px solid {BORDER};
    border-radius: 6px;
    padding: 5px 10px;
    background: {BG_BASE};
    selection-background-color: {ACCENT};
    selection-color: #ffffff;
}}
QLineEdit:focus, QSpinBox:focus {{ border-color: {ACCENT}; }}
QLineEdit:disabled {{ background: #fafbfc; color: #9aa4b2; }}

QGroupBox {{
    border: 1px solid {BORDER};
    border-radius: 10px;
    margin-top: 22px;
    padding: 14px 14px 10px 14px;
    background: {BG_BASE};
}}
QGroupBox::title {{
    subcontrol-origin: margin;
    subcontrol-position: top left;
    top: 3px;
    left: 12px;
    padding: 0 5px;
    color: {TEXT_MUTED};
    font-weight: 600;
}}

QScrollArea {{ border: none; background: transparent; }}
QScrollBar:vertical {{
    background: transparent;
    width: 10px;
    margin: 2px 0;
}}
QScrollBar::handle:vertical {{
    background: #ccd2da;
    border-radius: 5px;
    min-height: 32px;
}}
QScrollBar::handle:vertical:hover {{ background: #aab3bf; }}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{ background: transparent; }}
QScrollBar:horizontal {{
    background: transparent;
    height: 10px;
    margin: 0 2px;
}}
QScrollBar::handle:horizontal {{
    background: #ccd2da;
    border-radius: 5px;
    min-width: 32px;
}}
QScrollBar::handle:horizontal:hover {{ background: #aab3bf; }}
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {{ width: 0; }}
QScrollBar::add-page:horizontal, QScrollBar::sub-page:horizontal {{ background: transparent; }}

QListWidget {{ border: none; background: transparent; outline: none; }}
QListWidget::item {{
    padding: 6px 8px;
    border-radius: 6px;
    color: {TEXT};
}}
QListWidget::item:hover {{ background: {BG_ALT}; }}
QListWidget::item:selected {{ background: #e8f1ff; color: {TEXT}; }}

QTreeView, QTreeWidget {{ border: none; background: transparent; outline: none; }}
QTreeView::item, QTreeWidget::item {{
    padding: 5px 6px;
    border-radius: 6px;
    color: {TEXT};
}}
QTreeView::item:hover {{ background: {BG_ALT}; }}
QTreeView::item:selected {{ background: #e8f1ff; color: {TEXT}; }}

QCheckBox, QRadioButton {{
    spacing: 10px;
    padding-left: 2px;
    min-height: 24px;
}}
QCheckBox::indicator, QRadioButton::indicator {{
    width: 18px;
    height: 18px;
}}

QLabel {{ background: transparent; }}

QMenu {{
    border: 1px solid {BORDER};
    border-radius: 8px;
    background: {BG_BASE};
    padding: 5px;
}}
QMenu::item {{
    padding: 6px 22px 6px 12px;
    border-radius: 5px;
    color: {TEXT};
}}
QMenu::item:selected {{ background: #e8f1ff; color: {TEXT}; }}
QMenu::separator {{ height: 1px; background: {BORDER}; margin: 4px 8px; }}

QToolTip {{
    border: 1px solid {BORDER};
    border-radius: 6px;
    background: {BG_BASE};
    color: {TEXT};
    padding: 5px 8px;
}}
"""


def apply_theme(app) -> None:
    """Apply palette + global stylesheet to the running QApplication."""
    app.setPalette(build_palette())
    app.setStyleSheet(GLOBAL_QSS)
