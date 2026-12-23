"""Draw the CRK Wraith app icon: a warm cookie on a dark rounded square.

    python scripts/make_icon.py

Writes assets/icon.ico (16, 24, 32, 48, 64, 128, 256 px) and assets/icon.png
(256 px). The installer, the exe and the window shortcuts use the .ico.
"""
from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "assets"
SIZES = (16, 24, 32, 48, 64, 128, 256)
BG = (11, 14, 19, 255)
EDGE = (38, 45, 58, 255)
COOKIE = (245, 166, 35, 255)
COOKIE_LIGHT = (255, 196, 92, 255)
CHIP = (122, 72, 18, 255)
EYE = (28, 20, 12, 255)


def draw_icon(size: int = 256) -> Image.Image:
    scale = 4
    big = size * scale
    img = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    radius = int(big * 0.22)
    draw.rounded_rectangle((0, 0, big - 1, big - 1), radius=radius, fill=BG, outline=EDGE, width=max(2, big // 64))
    cx, cy = big // 2, big // 2
    r = int(big * 0.34)
    draw.ellipse((cx - r, cy - r, cx + r, cy + r), fill=COOKIE)
    draw.ellipse((cx - r, cy - r, cx + r, cy + r), outline=COOKIE_LIGHT, width=max(2, big // 48))
    bite_r = int(r * 0.34)
    draw.ellipse((cx + r - bite_r, cy - r - bite_r // 2, cx + r + bite_r, cy - r + bite_r * 2), fill=BG)
    chip_r = max(2, int(r * 0.13))
    for dx, dy in ((-0.42, -0.30), (0.10, -0.52), (-0.10, 0.38), (0.46, 0.22), (-0.55, 0.22)):
        px, py = cx + int(r * dx), cy + int(r * dy)
        draw.ellipse((px - chip_r, py - chip_r, px + chip_r, py + chip_r), fill=CHIP)
    eye_r = max(2, int(r * 0.12))
    for dx in (-0.24, 0.24):
        px, py = cx + int(r * dx), cy + int(r * 0.02)
        draw.ellipse((px - eye_r, py - eye_r, px + eye_r, py + eye_r), fill=EYE)
    return img.resize((size, size), Image.LANCZOS)


def main() -> int:
    ASSETS.mkdir(parents=True, exist_ok=True)
    frames = [draw_icon(size) for size in SIZES]
    frames[-1].save(ASSETS / "icon.png")
    frames[-1].save(ASSETS / "icon.ico", format="ICO", sizes=[(s, s) for s in SIZES])
    print(f"OK: assets/icon.ico ({len(SIZES)} sizes) and assets/icon.png")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
