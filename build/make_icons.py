#!/usr/bin/env python3
"""Generate icon.ico / icon-*.png for the desktop app (Windows + Linux).

Run:  .venv/bin/python build/make_icons.py
"""

from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "desktop_app" / "assets"

BG = (122, 46, 46)          # oxblood
PAPER = (247, 245, 240)     # ivory
LINE = (201, 194, 180)
HIGHLIGHT = (247, 239, 203)
HIGHLIGHT_BORDER = (138, 106, 31)
BADGE = (28, 27, 24)
CHECK = (237, 234, 227)


def _background(size: int) -> Image.Image:
    """Flat oxblood canvas — the theme uses no gradients."""
    return Image.new("RGB", (size, size), BG)


def render(size: int) -> Image.Image:
    scale = 4  # supersample for smooth edges
    s = size * scale
    base = _background(s).convert("RGBA")

    mask = Image.new("L", (s, s), 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, s - 1, s - 1], radius=int(s * 0.2), fill=255)
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    img.paste(base, (0, 0), mask)

    draw = ImageDraw.Draw(img)

    # paper
    px0, py0 = int(s * 0.23), int(s * 0.19)
    px1, py1 = int(s * 0.77), int(s * 0.81)
    draw.rounded_rectangle([px0, py0, px1, py1], radius=int(s * 0.06), fill=PAPER)

    # text lines
    def bar(y: float, x1: float, h: float, color, x0: float = 0.31):
        draw.rounded_rectangle(
            [int(s * x0), int(s * y), int(s * x1), int(s * (y + h))],
            radius=int(s * h / 2),
            fill=color,
        )

    bar(0.29, 0.69, 0.035, LINE)
    bar(0.38, 0.60, 0.028, LINE)
    # highlighted evidence line
    draw.rounded_rectangle(
        [int(s * 0.30), int(s * 0.47), int(s * 0.70), int(s * 0.565)],
        radius=int(s * 0.02),
        fill=HIGHLIGHT,
        outline=HIGHLIGHT_BORDER,
        width=max(1, int(s * 0.012)),
    )
    bar(0.63, 0.65, 0.028, LINE)
    bar(0.71, 0.55, 0.028, LINE)

    # verification badge
    cx, cy, r = int(s * 0.74), int(s * 0.74), int(s * 0.17)
    draw.ellipse([cx - r, cy - r, cx + r, cy + r], fill=BADGE, outline=PAPER, width=max(2, int(s * 0.02)))
    # verification check mark
    w = max(2, int(s * 0.022))
    draw.line(
        [
            (cx - r * 0.45, cy + r * 0.02),
            (cx - r * 0.10, cy + r * 0.38),
            (cx + r * 0.48, cy - r * 0.34),
        ],
        fill=CHECK,
        width=w,
        joint="curve",
    )

    return img.resize((size, size), Image.LANCZOS)


def main() -> None:
    ASSETS.mkdir(parents=True, exist_ok=True)
    sizes = [16, 24, 32, 48, 64, 128, 256]
    images = [render(size) for size in sizes]

    ico_path = ASSETS / "icon.ico"
    images[-1].save(ico_path, format="ICO", sizes=[(s, s) for s in sizes])

    png_path = ASSETS / "icon-256.png"
    images[-1].save(png_path, format="PNG")

    for size, image in zip(sizes, images):
        image.save(ASSETS / f"icon-{size}.png", format="PNG")

    print(f"✓ {ico_path}")
    print(f"✓ {png_path}")


if __name__ == "__main__":
    main()
