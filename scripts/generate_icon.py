"""Generate the Hush brand icon for Android (adaptive + legacy) and iOS.

Produces crisp, anti-aliased PNGs from a single vector-style design:
  - mobile/assets/icon.png            (1024x1024, iOS / general)
  - mobile/assets/adaptive-icon.png   (1024x1024, mark inside 66% safe zone)
  - mobile/assets/splash-icon.png     (512x512, transparent mark)
  - Android mipmap PNGs + adaptive icon XML under mobile/android/app/src/main/res/
"""

from __future__ import annotations

import math
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

ROOT = Path(__file__).resolve().parents[1]
MOBILE = ROOT / "mobile"
RES = MOBILE / "android" / "app" / "src" / "main" / "res"

BG = (11, 13, 16)  # #0B0D10
ACCENT_A = (158, 184, 255)  # #9EB8FF
ACCENT_B = (108, 145, 255)  # #6C91FF
DENSITIES = {
    "mdpi": 48,
    "hdpi": 72,
    "xhdpi": 96,
    "xxhdpi": 144,
    "xxxhdpi": 192,
}


def lerp(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


def gradient(size: int, top=ACCENT_A, bottom=ACCENT_B) -> Image.Image:
    img = Image.new("RGB", (size, size))
    px = img.load()
    for y in range(size):
        c = lerp(top, bottom, y / max(1, size - 1))
        for x in range(size):
            px[x, y] = c
    return img


def rounded_rect(draw: ImageDraw.ImageDraw, box, radius, fill):
    draw.rounded_rectangle(box, radius=radius, fill=fill)


def draw_mark(size: int, *, safe_zone: bool = False) -> Image.Image:
    """Return RGBA image with the Hush speech-wave mark on transparent background."""
    s = size
    scale = 0.66 if safe_zone else 0.78
    # Work at 4x supersampling for smooth curves.
    ss = 4
    S = s * ss
    canvas = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(canvas)

    # Speech bubble dimensions (centered).
    bw = S * scale
    bh = bw * 0.62
    left = (S - bw) / 2
    top = (S - bh) / 2 - S * 0.015
    right = left + bw
    bottom = top + bh
    r = bw * 0.24

    # Soft glow behind the bubble.
    glow = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow)
    gd.rounded_rectangle((left - S * 0.02, top - S * 0.02, right + S * 0.02, bottom + S * 0.02),
                         radius=r * 1.1, fill=(108, 145, 255, 90))
    glow = glow.filter(ImageFilter.GaussianBlur(S * 0.045))
    canvas = Image.alpha_composite(canvas, glow)
    d = ImageDraw.Draw(canvas)

    # Bubble body + tail (single smooth silhouette).
    d.rounded_rectangle((left, top, right, bottom), radius=r, fill=(255, 255, 255, 255))
    tail_x = left + bw * 0.28
    tail_y = bottom - r * 0.35
    d.polygon(
        [
            (tail_x, tail_y),
            (tail_x + bw * 0.02, bottom + bh * 0.22),
            (tail_x + bw * 0.24, tail_y + r * 0.05),
        ],
        fill=(255, 255, 255, 255),
    )

    # Apply periwinkle vertical gradient only where the silhouette exists.
    grad = gradient(S).convert("RGBA")
    grad.putalpha(canvas.getchannel("A"))
    canvas = grad

    # Cut three rounded "whisper wave" bars out of the bubble.
    d = ImageDraw.Draw(canvas)
    bar_w = bw * 0.075
    gap = bw * 0.085
    center_y = (top + bottom) / 2 - bh * 0.02
    heights = [bh * 0.30, bh * 0.52, bh * 0.30]
    start_x = (S - (3 * bar_w + 2 * gap)) / 2
    for i, h in enumerate(heights):
        x = start_x + i * (bar_w + gap)
        box = (x, center_y - h / 2, x + bar_w, center_y + h / 2)
        d.rounded_rectangle(box, radius=bar_w / 2, fill=(*BG, 255))

    return canvas.resize((s, s), Image.Resampling.LANCZOS)


def background(size: int) -> Image.Image:
    """Subtle radial charcoal gradient background."""
    img = Image.new("RGB", (size, size))
    px = img.load()
    c = size / 2
    max_d = math.hypot(c, c)
    for y in range(size):
        for x in range(size):
            t = min(1.0, math.hypot(x - c, y - c) / max_d)
            px[x, y] = lerp((22, 27, 38), BG, t ** 0.8)
    return img.convert("RGBA")


def compose_icon(size: int, *, safe_zone: bool = False, rounded: bool = False) -> Image.Image:
    base = background(size)
    mark = draw_mark(size, safe_zone=safe_zone)
    out = Image.alpha_composite(base, mark)
    if rounded:
        mask = Image.new("L", (size, size), 0)
        md = ImageDraw.Draw(mask)
        radius = int(size * 0.22)
        md.rounded_rectangle((0, 0, size - 1, size - 1), radius=radius, fill=255)
        out.putalpha(mask)
    return out


def save_all():
    assets = MOBILE / "assets"
    assets.mkdir(parents=True, exist_ok=True)

    # iOS / general icon: full square, no transparency.
    compose_icon(1024).convert("RGB").save(assets / "icon.png", optimize=True)
    # Android adaptive icon: background + mark inside the central 66% safe zone.
    compose_icon(1024, safe_zone=True).convert("RGB").save(assets / "adaptive-icon.png", optimize=True)
    # Splash: transparent mark only (app.json), plus Android splashscreen drawables.
    splash_mark = draw_mark(512, safe_zone=False)
    splash_mark.save(assets / "splash-icon.png", optimize=True)
    splash_density = {"mdpi": 288, "hdpi": 432, "xhdpi": 576, "xxhdpi": 864, "xxxhdpi": 1152}
    for density, px in splash_density.items():
        out = Image.alpha_composite(background(px), splash_mark.resize((px, px), Image.Resampling.LANCZOS))
        folder = RES / f"drawable-{density}"
        folder.mkdir(parents=True, exist_ok=True)
        out.convert("RGB").save(folder / "splashscreen_logo.png", optimize=True)

    # Android adaptive foreground (transparent, mark in safe zone) at high density.
    fg_dir = RES / "drawable-nodpi"
    fg_dir.mkdir(parents=True, exist_ok=True)
    draw_mark(1024, safe_zone=True).save(fg_dir / "ic_launcher_foreground.png", optimize=True)
    (RES / "drawable").mkdir(parents=True, exist_ok=True)
    (RES / "drawable" / "ic_launcher_background.xml").write_text(
        '<?xml version="1.0" encoding="utf-8"?>\n'
        '<shape xmlns:android="http://schemas.android.com/apk/res/android">'
        '<solid android:color="#0B0D10"/>'
        '</shape>\n',
        encoding="utf-8",
    )

    anydpi = RES / "mipmap-anydpi-v26"
    anydpi.mkdir(parents=True, exist_ok=True)
    adaptive_xml = (
        '<?xml version="1.0" encoding="utf-8"?>\n'
        '<adaptive-icon xmlns:android="http://schemas.android.com/apk/res/android">\n'
        '    <background android:drawable="@drawable/ic_launcher_background"/>\n'
        '    <foreground android:drawable="@drawable/ic_launcher_foreground"/>\n'
        '</adaptive-icon>\n'
    )
    (anydpi / "ic_launcher.xml").write_text(adaptive_xml, encoding="utf-8")
    (anydpi / "ic_launcher_round.xml").write_text(adaptive_xml, encoding="utf-8")

    # Legacy (pre-Android 8) launcher icons for every mipmap density.
    for density, px in DENSITIES.items():
        folder = RES / f"mipmap-{density}"
        folder.mkdir(parents=True, exist_ok=True)
        # Remove Expo's default generated webp icons so our PNGs take precedence.
        for stale in folder.glob("ic_launcher*.webp"):
            stale.unlink()
        compose_icon(px * 4, rounded=True).resize((px, px), Image.Resampling.LANCZOS).save(
            folder / "ic_launcher.png", optimize=True
        )
        round_img = compose_icon(px * 4).resize((px, px), Image.Resampling.LANCZOS).convert("RGBA")
        mask = Image.new("L", (px * 4, px * 4), 0)
        ImageDraw.Draw(mask).ellipse((0, 0, px * 4 - 1, px * 4 - 1), fill=255)
        round_img.putalpha(mask.resize((px, px), Image.Resampling.LANCZOS))
        round_img.save(folder / "ic_launcher_round.png", optimize=True)

    print("Generated Hush icons for Android and iOS")


if __name__ == "__main__":
    save_all()
