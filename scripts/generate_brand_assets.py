#!/usr/bin/env python3
"""Generate the original Meditation App icon and logo.

Pillow is a development-only dependency. The generated PNGs are committed, so
Home Assistant does not need Pillow at build or runtime.
"""

from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont


ROOT = Path(__file__).resolve().parents[1]
APP_DIR = ROOT / "meditation"
SCALE = 4
BLUE = (41, 98, 219, 255)
INDIGO = (77, 70, 229, 255)
PALE = (236, 242, 255, 255)
INK = (29, 37, 55, 255)
MUTED = (91, 101, 122, 255)


def points_on_bezier(points: tuple[tuple[float, float], ...], steps: int = 40):
    for index in range(steps + 1):
        t = index / steps
        if len(points) == 3:
            a, b, c = points
            x = (1 - t) ** 2 * a[0] + 2 * (1 - t) * t * b[0] + t**2 * c[0]
            y = (1 - t) ** 2 * a[1] + 2 * (1 - t) * t * b[1] + t**2 * c[1]
        else:
            a, b, c, d = points
            x = (
                (1 - t) ** 3 * a[0]
                + 3 * (1 - t) ** 2 * t * b[0]
                + 3 * (1 - t) * t**2 * c[0]
                + t**3 * d[0]
            )
            y = (
                (1 - t) ** 3 * a[1]
                + 3 * (1 - t) ** 2 * t * b[1]
                + 3 * (1 - t) * t**2 * c[1]
                + t**3 * d[1]
            )
        yield (round(x * SCALE), round(y * SCALE))


def lotus(draw: ImageDraw.ImageDraw, cx: float, cy: float, size: float) -> None:
    width = max(2, round(size * 0.035 * SCALE))
    petals = (
        (
            (cx, cy + size * 0.20),
            (cx - size * 0.26, cy - size * 0.28),
            (cx, cy - size * 0.48),
            (cx, cy + size * 0.20),
        ),
        (
            (cx, cy + size * 0.22),
            (cx + size * 0.26, cy - size * 0.28),
            (cx, cy - size * 0.48),
            (cx, cy + size * 0.22),
        ),
        (
            (cx - size * 0.04, cy + size * 0.25),
            (cx - size * 0.52, cy + size * 0.08),
            (cx - size * 0.48, cy - size * 0.26),
            (cx - size * 0.04, cy + size * 0.25),
        ),
        (
            (cx + size * 0.04, cy + size * 0.25),
            (cx + size * 0.52, cy + size * 0.08),
            (cx + size * 0.48, cy - size * 0.26),
            (cx + size * 0.04, cy + size * 0.25),
        ),
        (
            (cx, cy + size * 0.27),
            (cx - size * 0.32, cy + size * 0.32),
            (cx - size * 0.54, cy + size * 0.02),
        ),
        (
            (cx, cy + size * 0.27),
            (cx + size * 0.32, cy + size * 0.32),
            (cx + size * 0.54, cy + size * 0.02),
        ),
    )
    for index, petal in enumerate(petals):
        color = INDIGO if index < 2 else BLUE
        draw.line(list(points_on_bezier(petal)), fill=color, width=width, joint="curve")
    draw.arc(
        tuple(
            round(value * SCALE)
            for value in (
                cx - size * 0.58,
                cy + size * 0.06,
                cx + size * 0.58,
                cy + size * 0.43,
            )
        ),
        12,
        168,
        fill=INDIGO,
        width=width,
    )


def font(size: int, bold: bool = False) -> ImageFont.ImageFont:
    candidates = (
        "C:/Windows/Fonts/arialbd.ttf" if bold else "C:/Windows/Fonts/arial.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
        if bold
        else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    )
    for candidate in candidates:
        if Path(candidate).exists():
            return ImageFont.truetype(candidate, size * SCALE)
    return ImageFont.load_default(size=size * SCALE)


def save_icon() -> None:
    image = Image.new("RGBA", (128 * SCALE, 128 * SCALE), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    draw.ellipse((8 * SCALE, 8 * SCALE, 120 * SCALE, 120 * SCALE), fill=PALE)
    lotus(draw, 64, 65, 82)
    image.resize((128, 128), Image.Resampling.LANCZOS).save(
        APP_DIR / "icon.png", optimize=True
    )


def save_logo() -> None:
    image = Image.new("RGBA", (250 * SCALE, 100 * SCALE), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    draw.rounded_rectangle(
        (1 * SCALE, 1 * SCALE, 249 * SCALE, 99 * SCALE),
        radius=18 * SCALE,
        fill=(255, 255, 255, 255),
        outline=(218, 226, 242, 255),
        width=2 * SCALE,
    )
    draw.ellipse((11 * SCALE, 15 * SCALE, 81 * SCALE, 85 * SCALE), fill=PALE)
    lotus(draw, 46, 51, 48)
    draw.text(
        (92 * SCALE, 28 * SCALE), "Meditation", fill=INK, font=font(22, bold=True)
    )
    draw.text(
        (93 * SCALE, 58 * SCALE), "breathe • rest • restore", fill=MUTED, font=font(10)
    )
    image.resize((250, 100), Image.Resampling.LANCZOS).save(
        APP_DIR / "logo.png", optimize=True
    )


def main() -> None:
    save_icon()
    save_logo()
    print(APP_DIR / "icon.png")
    print(APP_DIR / "logo.png")


if __name__ == "__main__":
    main()
