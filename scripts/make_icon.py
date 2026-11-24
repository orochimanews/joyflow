"""Generate the Joyflow application icon (PNG + ICO + web favicon).

Run with: uv run python scripts/make_icon.py
The script is deterministic and kept in the repo so the branding can evolve.
"""

from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
SIZE = 1024
SCALE = 2
CANVAS = SIZE * SCALE

NAVY_TOP = (19, 32, 45)
NAVY_BOTTOM = (8, 13, 19)
MINT = (79, 209, 176)
MINT_DARK = (42, 160, 136)
INK = (10, 20, 20)
WHITE = (245, 251, 249)


def rounded_mask(size: int, radius: int) -> Image.Image:
    mask = Image.new("L", (size, size), 0)
    draw = ImageDraw.Draw(mask)
    draw.rounded_rectangle((0, 0, size - 1, size - 1), radius=radius, fill=255)
    return mask


def background() -> Image.Image:
    image = Image.new("RGB", (CANVAS, CANVAS), NAVY_BOTTOM)
    draw = ImageDraw.Draw(image)
    for y in range(CANVAS):
        ratio = y / (CANVAS - 1)
        color = tuple(
            int(NAVY_TOP[index] + (NAVY_BOTTOM[index] - NAVY_TOP[index]) * ratio)
            for index in range(3)
        )
        draw.line((0, y, CANVAS, y), fill=color)

    glow = Image.new("RGBA", (CANVAS, CANVAS), (0, 0, 0, 0))
    glow_draw = ImageDraw.Draw(glow)
    glow_draw.ellipse(
        (int(CANVAS * -0.15), int(CANVAS * -0.35), int(CANVAS * 0.75), int(CANVAS * 0.55)),
        fill=(79, 209, 176, 36),
    )
    glow_draw.ellipse(
        (int(CANVAS * 0.55), int(CANVAS * 0.55), int(CANVAS * 1.15), int(CANVAS * 1.15)),
        fill=(90, 140, 255, 20),
    )
    image = Image.alpha_composite(image.convert("RGBA"), glow).convert("RGB")

    mask = rounded_mask(CANVAS, int(CANVAS * 0.22))
    result = Image.new("RGBA", (CANVAS, CANVAS), (0, 0, 0, 0))
    result.paste(image, (0, 0), mask)
    return result


def draw_icon() -> Image.Image:
    image = background()
    layer = Image.new("RGBA", (CANVAS, CANVAS), (0, 0, 0, 0))
    draw = ImageDraw.Draw(layer)

    s = CANVAS / 1024.0

    def p(value: float) -> int:
        return int(value * s)

    # Controller body + grips (all coordinates scaled to the canvas).
    body = (p(150), p(430), p(720), p(740))
    draw.rounded_rectangle(body, radius=p(132), fill=MINT + (255,))
    draw.ellipse((p(70), p(580), p(360), p(910)), fill=MINT + (255,))
    draw.ellipse((p(510), p(580), p(800), p(910)), fill=MINT + (255,))
    draw.rounded_rectangle(body, radius=p(132), outline=(255, 255, 255, 60), width=p(6))

    # D-pad cutout.
    cx, cy = p(280), p(585)
    arm, thick = p(52), p(18)
    draw.rounded_rectangle((cx - arm, cy - thick, cx + arm, cy + thick), radius=p(12), fill=INK + (255,))
    draw.rounded_rectangle((cx - thick, cy - arm, cx + thick, cy + arm), radius=p(12), fill=INK + (255,))

    # Face buttons.
    for bx, by, color in (
        (p(535), p(555), INK),
        (p(600), p(610), INK),
        (p(535), p(665), (255, 255, 255)),
    ):
        radius = p(21)
        draw.ellipse((bx - radius, by - radius, bx + radius, by + radius), fill=color + (255,))

    # Cursor arrow, slightly overlapping the controller.
    arrow = [
        (p(660), p(170)),
        (p(860), p(370)),
        (p(765), p(385)),
        (p(815), p(500)),
        (p(755), p(528)),
        (p(705), p(410)),
        (p(640), p(465)),
    ]
    draw.polygon(arrow, fill=WHITE + (255,))
    draw.line(arrow + [arrow[0]], fill=(9, 22, 20, 255), width=p(12), joint="curve")

    # Small motion accents.
    draw.line((p(880), p(190), p(940), p(190)), fill=MINT + (220,), width=p(14))
    draw.line((p(905), p(260), p(965), p(260)), fill=MINT + (160,), width=p(10))

    composed = Image.alpha_composite(image, layer)
    return composed.resize((SIZE, SIZE), Image.LANCZOS)


def main() -> None:
    assets = ROOT / "assets"
    public = ROOT / "frontend" / "public"
    assets.mkdir(parents=True, exist_ok=True)
    public.mkdir(parents=True, exist_ok=True)

    icon = draw_icon()
    png_path = assets / "icon.png"
    icon.save(png_path)
    icon.save(assets / "icon.ico", sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
    icon.resize((256, 256), Image.LANCZOS).save(public / "icon.png")
    print(f"Icon written: {png_path}")


if __name__ == "__main__":
    main()
