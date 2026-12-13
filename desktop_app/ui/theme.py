"""Visual theme for the desktop control center.

Direction: "Kertas & Tinta" (paper and ink) — an academic reading surface.
Ivory canvas, ink text, a single oxblood accent, hairline borders, 4px radii,
and no drop shadows. Serif is reserved for titles and quotations; body copy
stays in a humanist sans for screen legibility.
"""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import QApplication

from ui.fonts import SANS, SERIF

PALETTES = {
    "light": {
        "bg": "#f7f5f0",
        "surface": "#ffffff",
        "surface_alt": "#f1eee7",
        "border": "#ded8cc",
        "text": "#1c1b18",
        "muted": "#6e6a60",
        "accent": "#7a2e2e",
        "accent_text": "#ffffff",
        "ok": "#2f6b4f",
        "warn": "#8a6a1f",
        "err": "#8c2f2f",
        "quote_bg": "#f7efcb",
        "quote_text": "#5a4410",
    },
    "dark": {
        "bg": "#171614",
        "surface": "#1e1d1a",
        "surface_alt": "#26241f",
        "border": "#35322b",
        "text": "#edeae3",
        "muted": "#a39c8e",
        "accent": "#c97a6e",
        "accent_text": "#1a0f0d",
        "ok": "#6fae8b",
        "warn": "#c9a56a",
        "err": "#d0857f",
        "quote_bg": "#3a2f14",
        "quote_text": "#f0dca0",
    },
}


def resolve_theme(preference: str) -> str:
    if preference in ("dark", "light"):
        return preference
    hints = QApplication.styleHints()
    try:
        scheme = hints.colorScheme()
        if scheme == Qt.ColorScheme.Dark:
            return "dark"
    except AttributeError:
        pass
    palette = QApplication.palette()
    return "dark" if palette.window().color().lightness() < 128 else "light"


def colors_for(preference: str = "system") -> dict:
    """Active palette values (resolves the 'system' preference)."""
    return PALETTES[resolve_theme(preference)]


def build_stylesheet(preference: str = "system") -> tuple[str, dict]:
    name = resolve_theme(preference)
    c = dict(PALETTES[name])
    c["serif"] = SERIF
    c["sans"] = SANS

    qss = f"""
    * {{
        font-family: "{SANS}", "Segoe UI", "Cantarell", "Noto Sans", sans-serif;
        font-size: 13px;
    }}
    QWidget {{
        background-color: {c['bg']};
        color: {c['text']};
    }}
    QMainWindow, QDialog {{ background-color: {c['bg']}; }}
    QLabel {{ background: transparent; }}

    /* Sidebar ------------------------------------------------------------ */
    QWidget#SidebarShell {{
        background-color: {c['surface']};
        border: none;
        border-right: 1px solid {c['border']};
    }}
    QLabel#BrandName {{
        font-family: "{SERIF}", Georgia, serif;
        font-size: 18px;
        font-weight: 600;
        color: {c['text']};
    }}
    QLabel#BrandKicker {{
        font-size: 9px;
        font-weight: 700;
        letter-spacing: 1.6px;
        color: {c['muted']};
    }}
    QListWidget#Sidebar {{
        background: transparent;
        border: none;
        outline: 0;
        padding: 2px 8px 10px 8px;
    }}
    QListWidget#Sidebar::item {{
        padding: 8px 10px;
        border-left: 2px solid transparent;
        margin: 1px 0;
        color: {c['muted']};
    }}
    QListWidget#Sidebar::item:hover {{
        background-color: {c['surface_alt']};
        color: {c['text']};
    }}
    QListWidget#Sidebar::item:selected {{
        background-color: {c['surface_alt']};
        color: {c['text']};
        border-left: 2px solid {c['accent']};
        font-weight: 600;
    }}
    QPushButton#SidebarAbout {{
        background: transparent;
        border: none;
        border-top: 1px solid {c['border']};
        border-radius: 0;
        padding: 10px 8px;
        color: {c['muted']};
        font-size: 11px;
        font-weight: 600;
        text-align: left;
    }}
    QPushButton#SidebarAbout:hover {{
        color: {c['accent']};
    }}

    /* Cards -------------------------------------------------------------- */
    Card, #Card, QFrame#Card, StepCard {{
        background-color: {c['surface']};
        border: 1px solid {c['border']};
        border-radius: 4px;
    }}
    QFrame#Quote, #Quote {{
        background-color: {c['quote_bg']};
        border: 1px solid {c['border']};
        border-left: 3px solid {c['warn']};
        border-radius: 3px;
    }}

    /* Type scale --------------------------------------------------------- */
    QLabel#PageTitle {{
        font-family: "{SERIF}", Georgia, serif;
        font-size: 23px;
        font-weight: 600;
        color: {c['text']};
    }}
    QLabel#CardTitle {{
        font-size: 10px;
        font-weight: 700;
        letter-spacing: 1.2px;
        color: {c['muted']};
        text-transform: uppercase;
    }}
    QLabel#Muted {{ color: {c['muted']}; }}
    QLabel#Value {{
        font-family: "{SERIF}", Georgia, serif;
        font-size: 16px;
        font-weight: 600;
    }}
    QLabel#Quote {{
        font-family: "{SERIF}", Georgia, serif;
        color: {c['quote_text']};
        font-style: italic;
    }}

    QScrollArea {{
        background-color: transparent;
        border: none;
    }}
    QScrollArea > QWidget > QWidget {{
        background-color: transparent;
    }}

    /* Guide components --------------------------------------------------- */
    QLabel#StepTitle {{
        font-family: "{SERIF}", Georgia, serif;
        font-size: 16px;
        font-weight: 600;
        color: {c['text']};
    }}
    QLabel#StepBadge {{
        font-family: "{SERIF}", Georgia, serif;
        font-size: 15px;
        font-weight: 600;
        color: {c['accent']};
        background: transparent;
        padding: 0 2px 0 0;
    }}
    QFrame#TipsBox, #TipsBox {{
        background-color: {c['surface_alt']};
        border: 1px solid {c['border']};
        border-radius: 3px;
    }}
    QLabel#TipItem {{
        font-size: 12px;
        color: {c['text']};
    }}
    CalloutCard, QFrame#CalloutInfo, #CalloutInfo {{
        border: 1px solid {c['border']};
        border-left: 3px solid {c['accent']};
        background-color: {c['surface']};
        border-radius: 4px;
    }}
    CalloutCard, QFrame#CalloutWarn, #CalloutWarn {{
        border: 1px solid {c['border']};
        border-left: 3px solid {c['warn']};
        background-color: {c['surface']};
        border-radius: 4px;
    }}
    QFrame#SegmentedBar, #SegmentedBar {{
        background-color: {c['surface_alt']};
        border: 1px solid {c['border']};
        border-radius: 4px;
    }}
    QPushButton#SegmentBtn {{
        background: transparent;
        border: none;
        border-radius: 3px;
        padding: 6px 14px;
        font-weight: 600;
        color: {c['muted']};
    }}
    QPushButton#SegmentBtn:hover {{
        color: {c['text']};
    }}
    QPushButton#SegmentBtn:checked {{
        background-color: {c['accent']};
        color: {c['accent_text']};
    }}

    /* Buttons ------------------------------------------------------------ */
    QPushButton {{
        background-color: {c['surface']};
        border: 1px solid {c['border']};
        border-radius: 3px;
        padding: 6px 14px;
        font-weight: 600;
    }}
    QPushButton:hover {{ border-color: {c['accent']}; color: {c['accent']}; }}
    QPushButton:pressed {{ background-color: {c['surface_alt']}; }}
    QPushButton:disabled {{ color: {c['muted']}; border-color: {c['border']}; }}
    QPushButton#Primary {{
        background-color: {c['accent']};
        color: {c['accent_text']};
        border: 1px solid {c['accent']};
    }}
    QPushButton#Primary:hover {{ background-color: {c['accent']}; color: {c['accent_text']}; }}
    QPushButton#Danger {{ color: {c['err']}; }}
    QPushButton#Danger:hover {{ border-color: {c['err']}; color: {c['err']}; }}

    /* Inputs ------------------------------------------------------------- */
    QLineEdit, QSpinBox, QComboBox, QPlainTextEdit, QTableWidget {{
        background-color: {c['surface']};
        border: 1px solid {c['border']};
        border-radius: 3px;
        padding: 6px 10px;
        selection-background-color: {c['accent']};
        selection-color: {c['accent_text']};
    }}
    QLineEdit:focus, QSpinBox:focus, QComboBox:focus, QPlainTextEdit:focus {{
        border-color: {c['accent']};
    }}
    QPlainTextEdit {{
        font-family: "JetBrains Mono", "Fira Code", "DejaVu Sans Mono", monospace;
        font-size: 11px;
    }}
    QTableWidget {{
        gridline-color: {c['border']};
        border-radius: 3px;
    }}
    QTableWidget::item {{ padding: 6px 4px; }}
    QHeaderView::section {{
        background-color: {c['surface_alt']};
        color: {c['muted']};
        border: none;
        border-bottom: 1px solid {c['border']};
        padding: 7px 8px;
        font-weight: 700;
        font-size: 10px;
        letter-spacing: 1px;
    }}
    QTableWidget::item:selected {{
        background-color: {c['accent']};
        color: {c['accent_text']};
    }}

    QProgressBar {{
        background-color: {c['surface_alt']};
        border: 1px solid {c['border']};
        border-radius: 3px;
        height: 6px;
        text-align: center;
        font-size: 10px;
    }}
    QProgressBar::chunk {{ background-color: {c['accent']}; border-radius: 2px; }}

    QStatusBar {{ background-color: {c['surface']}; border-top: 1px solid {c['border']}; }}
    QScrollBar:vertical {{ background: transparent; width: 10px; margin: 2px; }}
    QScrollBar::handle:vertical {{ background: {c['border']}; border-radius: 3px; min-height: 28px; }}
    QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; }}
    QToolTip {{
        background-color: {c['surface']};
        color: {c['text']};
        border: 1px solid {c['border']};
        padding: 5px;
    }}
    """
    return qss, c


def apply_palette(app: QApplication, preference: str = "system") -> dict:
    name = resolve_theme(preference)
    c = PALETTES[name]

    palette = QPalette()
    palette.setColor(QPalette.Window, QColor(c["bg"]))
    palette.setColor(QPalette.WindowText, QColor(c["text"]))
    palette.setColor(QPalette.Base, QColor(c["surface"]))
    palette.setColor(QPalette.AlternateBase, QColor(c["surface_alt"]))
    palette.setColor(QPalette.Text, QColor(c["text"]))
    palette.setColor(QPalette.Button, QColor(c["surface"]))
    palette.setColor(QPalette.ButtonText, QColor(c["text"]))
    palette.setColor(QPalette.Highlight, QColor(c["accent"]))
    palette.setColor(QPalette.HighlightedText, QColor(c["accent_text"]))
    palette.setColor(QPalette.ToolTipBase, QColor(c["surface"]))
    palette.setColor(QPalette.ToolTipText, QColor(c["text"]))
    app.setPalette(palette)

    stylesheet, colors = build_stylesheet(preference)
    app.setStyleSheet(stylesheet)
    return colors
