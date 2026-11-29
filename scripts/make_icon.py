"""Generate the Joyflow application icon (PNG + ICO).

Run with: uv run python scripts/make_icon.py
The script is deterministic and kept in the repo so the branding can evolve.

Current brand: a gradient-green "J" centered on the canvas, with a gamepad
thumbstick above it (top view: cap in its well), playing the role of the dot
of a "j".
"""

from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = Path(__file__).resolve().parents[1]
SIZE = 1024
SCALE = 2
CANVAS = SIZE * SCALE

# Green gradient for the "J" (bright mint -> vivid emerald -> deep green).
GREEN_TOP = (172, 255, 198)
GREEN_MID = (52, 211, 126)
GREEN_BOTTOM = (9, 101, 62)
GLOW_GREEN = (46, 200, 120)

# Joystick thumbstick above the J (top view: cap + surrounding ring).
ACCENT_BODY = (242, 248, 244)
ACCENT_RING = (150, 168, 158)

FONT_CANDIDATES = (
    "C:/Windows/Fonts/ariblk.ttf",  # Arial Black
    "C:/Windows/Fonts/arialbd.ttf",  # Arial Bold
    "C:/Windows/Fonts/segoeuib.ttf",  # Segoe UI Bold
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
)


def load_font(size: int) -> ImageFont.FreeTypeFont:
    for path in FONT_CANDIDATES:
        if Path(path).is_file():
            return ImageFont.truetype(path, size)
    raise FileNotFoundError("No bold TTF font found to draw the 'J'.")


def rounded_mask(size: int, radius: int) -> Image.Image:
    mask = Image.new("L", (size, size), 0)
    draw = ImageDraw.Draw(mask)
    draw.rounded_rectangle((0, 0, size - 1, size - 1), radius=radius, fill=255)
    return mask


def lerp(start: tuple[int, int, int], end: tuple[int, int, int], t: float) -> tuple[int, int, int]:
    return tuple(int(start[i] + (end[i] - start[i]) * t) for i in range(3))


def green_at(t: float) -> tuple[int, int, int]:
    """Three-stop gradient color for t in [0, 1]."""
    t = max(0.0, min(1.0, t))
    if t < 0.5:
        return lerp(GREEN_TOP, GREEN_MID, t * 2)
    return lerp(GREEN_MID, GREEN_BOTTOM, (t - 0.5) * 2)


def background() -> Image.Image:
    """Black rounded square with a faint green glow for depth."""
    image = Image.new("RGBA", (CANVAS, CANVAS), (0, 0, 0, 255))

    glow = Image.new("RGBA", (CANVAS, CANVAS), (0, 0, 0, 0))
    glow_draw = ImageDraw.Draw(glow)
    glow_draw.ellipse(
        (int(CANVAS * 0.06), int(CANVAS * 0.08), int(CANVAS * 0.94), int(CANVAS * 1.02)),
        fill=GLOW_GREEN + (26,),
    )
    image = Image.alpha_composite(image, glow)

    mask = rounded_mask(CANVAS, int(CANVAS * 0.22))
    result = Image.new("RGBA", (CANVAS, CANVAS), (0, 0, 0, 0))
    result.paste(image, (0, 0), mask)
    return result


def draw_icon() -> Image.Image:
    image = background()
    layer = Image.new("RGBA", (CANVAS, CANVAS), (0, 0, 0, 0))

    s = CANVAS / 1024.0

    def p(value: float) -> int:
        return int(value * s)

    # --- Gradient "J" -------------------------------------------------------
    mask = Image.new("L", (CANVAS, CANVAS), 0)
    mask_draw = ImageDraw.Draw(mask)

    target_height = p(420)
    font = load_font(100)
    for _ in range(24):
        bbox = mask_draw.textbbox((0, 0), "J", font=font)
        height = bbox[3] - bbox[1]
        if height <= 0 or abs(height - target_height) <= 1:
            break
        font = load_font(max(8, int(font.size * target_height / height)))

    # Render at the origin, measure the vertical stem (the J hook extends left,
    # so the bbox center is misleading), then shift the stem to the optical
    # center ``j_cx``.
    mask_draw.text((0, 0), "J", font=font, fill=255)
    bbox = mask_draw.textbbox((0, 0), "J", font=font)
    probe_y = int(bbox[1] + 0.28 * (bbox[3] - bbox[1]))
    ink = [x for x in range(bbox[0], bbox[2]) if mask.getpixel((x, probe_y)) > 128]
    stem_center_x = (ink[0] + ink[-1]) / 2 if ink else (bbox[0] + bbox[2]) / 2
    j_cx, j_cy = p(512), p(642)
    jx = int(j_cx - stem_center_x)
    jy = int(j_cy - (bbox[1] + bbox[3]) / 2)
    mask = Image.new("L", (CANVAS, CANVAS), 0)
    mask_draw = ImageDraw.Draw(mask)
    mask_draw.text((jx, jy), "J", font=font, fill=255)
    bbox = mask_draw.textbbox((jx, jy), "J", font=font)

    # Soft green halo behind the J.
    halo = mask.filter(ImageFilter.GaussianBlur(p(30)))
    halo = Image.eval(halo, lambda a: int(a * 0.6))
    glow_layer = Image.new("RGBA", (CANVAS, CANVAS), GLOW_GREEN + (0,))
    glow_layer.putalpha(halo)
    layer = Image.alpha_composite(layer, glow_layer)

    # Vertical green gradient clipped to the glyph.
    top, bottom = bbox[1], bbox[3]
    span = max(1, bottom - top)
    gradient = Image.new("RGBA", (CANVAS, CANVAS), (0, 0, 0, 0))
    gradient_draw = ImageDraw.Draw(gradient)
    for y in range(top, bottom + 1):
        gradient_draw.line((0, y, CANVAS, y), fill=green_at((y - top) / span) + (255,))
    gradient.putalpha(mask)
    layer = Image.alpha_composite(layer, gradient)

    # --- Joystick thumbstick above the J -----------------------------------
    # Top view of a gamepad stick, drawn as the "dot" of the j: the cap (a
    # filled disk) sitting in its well (a ring around it); the black gap
    # between the two gives the relief.
    stick = Image.new("RGBA", (CANVAS, CANVAS), (0, 0, 0, 0))
    stick_draw = ImageDraw.Draw(stick)

    cx, cy = p(512), p(272)
    stick_draw.ellipse(
        (cx - p(62), cy - p(62), cx + p(62), cy + p(62)), fill=ACCENT_BODY + (255,)
    )
    stick_draw.ellipse(
        (cx - p(100), cy - p(100), cx + p(100), cy + p(100)),
        outline=ACCENT_RING + (255,),
        width=p(13),
    )

    # Soft green aura behind the stick, matching the halo of the J.
    halo = stick.split()[3].filter(ImageFilter.GaussianBlur(p(16)))
    halo = Image.eval(halo, lambda a: int(a * 0.45))
    stick_glow = Image.new("RGBA", (CANVAS, CANVAS), GLOW_GREEN + (0,))
    stick_glow.putalpha(halo)
    layer = Image.alpha_composite(layer, stick_glow)
    layer = Image.alpha_composite(layer, stick)

    composed = Image.alpha_composite(image, layer)
    return composed.resize((SIZE, SIZE), Image.LANCZOS)


def main() -> None:
    assets = ROOT / "assets"
    assets.mkdir(parents=True, exist_ok=True)

    icon = draw_icon()
    png_path = assets / "icon.png"
    icon.save(png_path)
    icon.save(
        assets / "icon.ico",
        sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)],
    )
    print(f"Icon written: {png_path}")


if __name__ == "__main__":
    main()
