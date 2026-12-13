#!/usr/bin/env python3
"""Generate desktop_app/assets/splash.png for the application splash screen.

Palette: "Kertas & Tinta" (ivory, oxblood, ink text).
Fonts: Source Serif 4 + Source Sans 3 (from desktop_app/assets/fonts).
"""

from __future__ import annotations

from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "desktop_app" / "assets"
FONTS = ASSETS / "fonts"

W, H = 540, 330
BG = (247, 245, 240)          # ivory
BORDER = (222, 216, 204)      # hairline
FRAME = (122, 46, 46)          # oxblood accent bar
TEXT = (28, 27, 24)           # ink
MUTED = (110, 106, 96)        # muted text
GOLD = (138, 106, 31)

def get_font(name: str, size: int):
    path = FONTS / name
    if path.is_file():
        try:
            return ImageFont.truetype(str(path), size)
        except Exception:
            pass
    return ImageFont.load_default()

def main():
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    # Rounded card background
    draw.rounded_rectangle([0, 0, W - 1, H - 1], radius=8, fill=BG, outline=BORDER, width=1)

    # Top accent line (oxblood)
    draw.rounded_rectangle([0, 0, W - 1, 4], radius=2, fill=FRAME)

    # Paste app icon (64x64)
    icon_path = ASSETS / "icon-64.png"
    if icon_path.is_file():
        icon = Image.open(icon_path).convert("RGBA")
        img.paste(icon, ((W - 64) // 2, 32), icon)

    # Fonts
    f_title = get_font("SourceSerif4-Bold.ttf", 26)
    f_kicker = get_font("SourceSans3-Bold.ttf", 10)
    f_meta = get_font("SourceSans3-Regular.ttf", 12)
    f_author = get_font("SourceSans3-Semibold.ttf", 13)
    f_credit = get_font("SourceSans3-Regular.ttf", 11)

    # Title: Jejak Sitasi
    draw.text((W // 2, 114), "Jejak Sitasi", font=f_title, fill=TEXT, anchor="mm")

    # Kicker: VERIFIKASI BUKTI SITASI
    draw.text((W // 2, 140), "VERIFIKASI BUKTI SITASI", font=f_kicker, fill=FRAME, anchor="mm")

    # Subtle divider
    draw.line([(W // 2 - 40, 156), (W // 2 + 40, 156)], fill=BORDER, width=1)

    # Tagline / Subtitle
    draw.text(
        (W // 2, 175),
        "Sistem Verifikasi Bukti Sitasi & PDF Jurnal Ilmiah",
        font=f_meta,
        fill=MUTED,
        anchor="mm",
    )

    # Developer box
    draw.text(
        (W // 2, 216),
        "Dikembangkan oleh Prasetya Riski Wa'afan",
        font=f_author,
        fill=TEXT,
        anchor="mm",
    )
    draw.text(
        (W // 2, 236),
        "Teknik Informatika • Universitas Muhammadiyah Ponorogo",
        font=f_credit,
        fill=MUTED,
        anchor="mm",
    )
    draw.text(
        (W // 2, 254),
        "prasetyarizki.my.id",
        font=f_credit,
        fill=GOLD,
        anchor="mm",
    )

    # Bottom footer divider
    draw.line([(24, H - 42), (W - 24, H - 42)], fill=BORDER, width=1)

    # Version tag (left)
    draw.text((32, H - 24), "Versi 1.1.0", font=f_credit, fill=MUTED, anchor="lm")

    # Save
    out = ASSETS / "splash.png"
    img.save(out, format="PNG")
    print(f"✓ Splash image created: {out}")

if __name__ == "__main__":
    main()
