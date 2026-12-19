"""Draw Ski02's print layers from authored geometry. No photo inputs.
The graphics use millimetres measured down from the nose, looking straight at
the surface being printed. Intended only for the internal brand study.
"""

import argparse
import os
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

W, H = 512, 8192
SX, SY = W / 108, H / 1880
WHITE = (252, 246, 228)
DARK = (18, 17, 26)
BLUE = (0, 126, 191)


def px(x, y):
    return round(W / 2 + x * SX), round(y * SY)


def label(sheet, text, y, width, height, color, *, x=0, vertical=False, face="arialbd.ttf", stripe=False):
    font = ImageFont.truetype(str(FONTS / face), 290)
    l, t, r, b = font.getbbox(text)
    mask = Image.new("L", (r - l, b - t))
    ImageDraw.Draw(mask).text((-l, -t), text, fill=255, font=font)
    mask = mask.crop(mask.getbbox())
    if vertical:
        mask = mask.transpose(Image.Transpose.ROTATE_90)
    mask = mask.resize((round(width * SX), round(height * SY)), Image.Resampling.LANCZOS)
    if stripe:
        v, u = np.indices((mask.height, mask.width))
        a = np.asarray(mask).copy()
        a[(v > mask.height * 0.47) & ((u - v * 0.72) % 20 < 7)] = 0
        mask = Image.fromarray(a)
    i, j = px(x, y)
    sheet.paste(
        color,
        (
            i - mask.width // 2,
            j - mask.height // 2,
            i - mask.width // 2 + mask.width,
            j - mask.height // 2 + mask.height,
        ),
        mask,
    )


def emblem(sheet, y, size):
    draw = ImageDraw.Draw(sheet)

    def loc(x, z):
        return px(x * size, y + z * size)

    for scale in (1, 0.89):
        path = []
        for a, b, c in [
            ((-34, -19), (0, -31), (34, -19)),
            ((34, -19), (27, 11), (0, 32)),
            ((0, 32), (-27, 11), (-34, -19)),
        ]:
            for k in range(24):
                f = k / 24
                u = (1 - f) ** 2
                v = 2 * (1 - f) * f
                path.append(
                    loc(
                        scale * (a[0] * u + b[0] * v + c[0] * f * f),
                        scale * (a[1] * u + b[1] * v + c[1] * f * f),
                    )
                )
        draw.line(path + [path[0]], fill=WHITE, width=round(1.15 * SX * size), joint="curve")
    label(sheet, "ROSSIGNOL", y - 14 * size, 43 * size, 5.9 * size, WHITE, face="ariblk.ttf")
    bird = [
        (-22, -1),
        (-19, -4),
        (-15, -7),
        (-11, -6),
        (-7, -8),
        (-9, -5),
        (-5, -5),
        (-11, -2),
        (-12, 1),
        (-10, 4),
        (-5, 6),
        (0, 6),
        (6, 1),
        (12, -2),
        (17, -1),
        (21, 2),
        (22, 6),
        (19, 4),
        (18, 7),
        (16, 5),
        (14, 9),
        (13, 7),
        (10, 10),
        (8, 9),
        (3, 13),
        (-3, 14),
        (-10, 11),
        (-14, 7),
        (-16, 2),
        (-18, 0),
    ]
    draw.polygon([loc(x * 0.85, z * 0.89) for x, z in bird], fill=WHITE)
    draw.line([loc(-4, -7), loc(-4, 18)], (189, 13, 21), round(3.3 * SX * size))
    draw.line([loc(-1, -7), loc(-1, 18)], WHITE, round(2 * SX * size))


def field(base):
    # Fine parallel ink lines curve through the two red-to-indigo fades.
    result = np.empty((H, W, 3), dtype=np.uint8)
    x = (np.arange(W, dtype=np.float32)[None, :] - W / 2) / SX
    for start in range(0, H, 256):
        y = np.arange(start, start + 256, dtype=np.float32)[:, None] / SY
        if base:
            cap = np.clip((117 - y - 0.015 * x * x) * 3, 0, 1)[:, :, None]
            weave = (0.5 + 0.5 * np.sin((y - 0.63 * x) * 1.55)) ** 4
            rib = 7 * weave + 3 * np.sin(6 * x + 0.4 * y)
            colors = (1 - cap) * (np.array([18, 19, 23]) + rib[:, :, None]) + cap * np.array([214, 12, 25])
        else:
            rise = np.interp(
                y.ravel(),
                [0, 52, 120, 240, 350, 514, 621, 715, 1535, 1610, 1670, 1855, 1880],
                [0.38, 0.87, 1, 1, 0.66, 0.25, 0.025, 0.01, 0.025, 0.14, 0.94, 0.92, 0.77],
            )[:, None]
            pos = x + 35 * np.tanh((y - 572) / 96) + 48 * np.tanh((y - 1483) / 107)
            phase = (pos / 5.1) % 1
            lines = (phase < 0.16).astype(float)
            accent = np.clip(1 - np.abs(y - 1480) / 215, 0, 1)
            colors = np.zeros((256, W, 3), float)
            colors[:] = [12, 12, 19]
            colors += rise[:, :, None] * [209, 0, -2]
            colors[:, :, 0] += lines * (1 - rise) * np.clip((650 - y) / 90, 0, 1) * 95
            colors[:, :, 0] -= (
                lines * rise * np.clip((y - 245) / 170, 0, 1) * np.clip((680 - y) / 100, 0, 1) * 53
            )
            blue = np.floor(pos / 5.1) % 3 == 1
            colors += (lines * accent)[:, :, None] * np.where(blue[:, :, None], [4, 37, 81], [98, 1, 3])
            edge = np.clip((abs(x) - 23) / 18, 0, 1)
            colors[:, :, 0] -= (0.52 + 0.48 * np.cos(x * 3.5)) * edge * rise * 133
            colors[:, :, 0] -= np.exp(-y / 50) * (25 * np.cos(5 * x))
        result[start : start + 256] = np.clip(colors, 0, 255)
    return Image.fromarray(result)


def draw_print(output):
    output.mkdir(parents=True, exist_ok=True)
    sheet = field(False)
    emblem(sheet, 152, 1)
    label(sheet, "ROSSIGNOL", 461, 33, 229, WHITE, vertical=True)
    for name, y, w, h in [("HERO", 647, 39, 12), ("ATHLETE", 660, 37, 7), ("GS", 680, 35, 23)]:
        label(sheet, name, y, w, h, BLUE, face="ariblk.ttf")
    label(sheet, "LCT", 1419, 19, 53, (153, 13, 26), vertical=True, face="ariblk.ttf")
    label(sheet, "HERO", 1721, 34, 114, WHITE, vertical=True, stripe=True, face="ariblk.ttf")
    label(sheet, "GS", 1798, 30, 21, DARK, face="ariblk.ttf")
    label(sheet, "ATHLETE", 1815, 32, 6, DARK)
    label(sheet, "188", 1831, 22, 13, DARK, face="ariblk.ttf")
    label(sheet, "R:30m", 1842, 23, 6, DARK)
    label(sheet, "101/65/82", 1849, 23, 4, DARK)
    label(sheet, "DESIGNED IN THE ALPS", 1857, 36, 3, DARK)
    draw = ImageDraw.Draw(sheet)
    draw.rectangle([px(-17, 1861), px(17, 1867)], WHITE)
    for i in range(51):
        x = -16 + i * 0.63
        draw.line([px(x, 1861.35), px(x, 1866.65)], DARK, width=1 + (i * i + 3 * i) % 3)
    label(sheet, "MADE IN FRANCE", 1871, 27, 3, DARK)
    draw.rectangle([px(-54, 1875), px(54, 1880)], DARK)
    sheet.save(output / "HeroTop.png")
    bottom = field(True)
    emblem(bottom, 60, 1.08)
    bottom.save(output / "HeroBase.png")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--fonts", type=Path, default=Path(os.environ.get("WINDIR", ".")) / "Fonts")
    args = parser.parse_args()
    FONTS = args.fonts
    draw_print(args.output)
