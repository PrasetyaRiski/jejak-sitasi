#!/usr/bin/env python3
"""Regenerate the bundled static font instances from the variable sources.

Qt only registers a variable font's default instance.  For Source Sans 3 / Source
Serif 4 the default is ExtraLight (weight 200), which makes every glyph look
thin.  We therefore ship static 400/600/700 faces (plus italic) and keep the
variable originals in ``build/font-sources/``.

Run:  .venv/bin/pip install fonttools && .venv/bin/python build/make_font_statics.py
"""

from __future__ import annotations

from pathlib import Path

from fontTools.ttLib import TTFont
from fontTools.varLib.instancer import instantiateVariableFont

ROOT = Path(__file__).resolve().parent.parent
SOURCES = ROOT / "build" / "font-sources"
TARGET = ROOT / "desktop_app" / "assets" / "fonts"

SANS = "Source Sans 3"
SERIF = "Source Serif 4"


def set_names(font, family: str, style: str, ps_name: str, weight: int, *, italic: bool = False, bold: bool = False) -> None:
    name = font["name"]
    for record in list(name.names):
        name.removeNames(nameID=record.nameID)
    full = f"{family} {style}"
    for platform, encoding, language in ((3, 1, 0x409), (1, 0, 0)):
        name.setName(family, 1, platform, encoding, language)
        name.setName(style, 2, platform, encoding, language)
        name.setName(f"{full} {ps_name}", 3, platform, encoding, language)
        name.setName(full, 4, platform, encoding, language)
        name.setName("Version 1.000", 5, platform, encoding, language)
        name.setName(ps_name, 6, platform, encoding, language)

    font["OS/2"].usWeightClass = weight
    selection = font["OS/2"].fsSelection
    selection &= ~((1 << 0) | (1 << 5) | (1 << 6))
    selection |= (1 << 0) if italic else ((1 << 5) if bold else (1 << 6))
    font["OS/2"].fsSelection = selection

    mac_style = font["head"].macStyle
    mac_style &= ~3
    mac_style |= 1 if bold else 0
    mac_style |= 2 if italic else 0
    font["head"].macStyle = mac_style


JOBS = [
    # source file, output file, family, style, postscript name, weight, italic, bold
    ("SourceSans3.ttf", "SourceSans3-Regular.ttf", SANS, "Regular", "SourceSans3-Regular", 400, False, False),
    ("SourceSans3.ttf", "SourceSans3-Semibold.ttf", SANS, "SemiBold", "SourceSans3-SemiBold", 600, False, False),
    ("SourceSans3.ttf", "SourceSans3-Bold.ttf", SANS, "Bold", "SourceSans3-Bold", 700, False, True),
    ("SourceSans3-Italic-Variable.ttf", "SourceSans3-Italic.ttf", SANS, "Italic", "SourceSans3-Italic", 400, True, False),
    ("SourceSerif4.ttf", "SourceSerif4-Regular.ttf", SERIF, "Regular", "SourceSerif4-Regular", 400, False, False),
    ("SourceSerif4.ttf", "SourceSerif4-Semibold.ttf", SERIF, "SemiBold", "SourceSerif4-SemiBold", 600, False, False),
    ("SourceSerif4.ttf", "SourceSerif4-Bold.ttf", SERIF, "Bold", "SourceSerif4-Bold", 700, False, True),
    ("SourceSerif4-Italic-Variable.ttf", "SourceSerif4-Italic.ttf", SERIF, "Italic", "SourceSerif4-Italic", 400, True, False),
]


def main() -> None:
    TARGET.mkdir(parents=True, exist_ok=True)
    for src, dst, family, style, ps_name, weight, italic, bold in JOBS:
        font = TTFont(SOURCES / src)
        axes = {axis.axisTag: axis.defaultValue for axis in font["fvar"].axes}
        axes["wght"] = weight
        if "opsz" in axes:
            axes["opsz"] = 14
        instantiateVariableFont(font, axes, inplace=True, updateFontNames=False)
        set_names(font, family, style, ps_name, weight, italic=italic, bold=bold)
        font.save(TARGET / dst)
        print(f"✓ {dst}")


if __name__ == "__main__":
    main()
