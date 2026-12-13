"""Bundled typography for the desktop control center.

The app ships Source Serif 4 (headings, quotations) and Source Sans 3 (body),
both SIL Open Font License. Registering them before the window is built keeps
Linux and Windows visually identical and avoids relying on fonts the user may
not have installed.

The .ttf files next to this module are static 400/600/700 instances (plus
italic). Qt only registers a variable font's default instance, which for these
families is ExtraLight — hence the static builds. The original variable files
are kept in ``build/font-sources/`` for regenerating the instances, and
are intentionally outside the ``*.ttf`` glob used below.
"""

from __future__ import annotations

from pathlib import Path

from PySide6.QtGui import QFont, QFontDatabase
from PySide6.QtWidgets import QApplication

import platform_paths as paths

SERIF = "Source Serif 4"
SANS = "Source Sans 3"

SANS_FALLBACKS = [SANS, "Segoe UI", "Cantarell", "Noto Sans", "DejaVu Sans"]
SERIF_FALLBACKS = [SERIF, "Georgia", "Noto Serif", "DejaVu Serif"]


def fonts_dir() -> Path | None:
    root = paths.resource_root()
    for base in (
        root / "desktop_app" / "assets" / "fonts",
        root / "assets" / "fonts",
        Path(__file__).resolve().parent.parent / "assets" / "fonts",
    ):
        if base.is_dir():
            return base
    return None


def register_fonts(app: QApplication) -> list[str]:
    """Load bundled families and set the application-wide body font."""
    families: list[str] = []
    directory = fonts_dir()
    if directory:
        for font_file in sorted(directory.glob("*.ttf")):
            font_id = QFontDatabase.addApplicationFont(str(font_file))
            if font_id >= 0:
                for family in QFontDatabase.applicationFontFamilies(font_id):
                    if family not in families:
                        families.append(family)

    body = QFont()
    body.setFamilies(SANS_FALLBACKS)
    body.setPixelSize(13)
    app.setFont(body)
    return families
