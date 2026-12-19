"""Render authored race prints in mm from the tip. No photos as inputs."""

import argparse
import os
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

H, W = 8192, 512
WHITE = (249, 248, 247)
BLACK = (24, 23, 30)
INK = (32, 32, 42)
NAVY = (28, 42, 59)
CYAN = (0, 195, 222)
BOLD = "ariblk.ttf"


def pt(x, y):
    return round(W / 2 + x * W / 128), round(y * H / L)


def poly(c, *pts):
    draw.polygon([pt(x, y) for x, y in pts], fill=c)


def rect(c, x, y, w, h):
    draw.rectangle([pt(x - w / 2, y - h / 2), pt(x + w / 2, y + h / 2)], fill=c)


def line(c, w, *pts):
    draw.line([pt(x, y) for x, y in pts], fill=c, width=max(1, round(w * 4)), joint="curve")


def label(text, y, w, h, c, x=0, angle=0, face="arialbd.ttf", slant=0):
    font = ImageFont.truetype(str(Path(os.environ["WINDIR"]) / "Fonts" / face), 300)
    left, top, right, bottom = font.getbbox(text)
    mask = Image.new("L", (right - left, bottom - top))
    ImageDraw.Draw(mask).text((-left, -top), text, fill=255, font=font)
    mask = mask.crop(mask.getbbox())
    if slant:
        off = round(slant * mask.height)
        mask = mask.transform(
            (mask.width + off, mask.height),
            Image.Transform.AFFINE,
            (1, slant, -off, 0, 1, 0),
            Image.Resampling.BICUBIC,
        )
    if angle:
        mask = mask.rotate(angle, expand=True)
    mask = mask.resize((round(w * 4), round(h * H / L)), Image.Resampling.LANCZOS)
    u, v = pt(x, y)
    sheet.paste(c, (u - mask.width // 2, v - mask.height // 2), mask)


def matrix(y, size, fg, bg):
    # Illustration only. No machine-readable serial.
    rect(bg, 0, y, size, size)
    step = size / 19
    for i in range(-8, 9):
        for j in range(-8, 9):
            if (i * i * j + 3 * i + 5 * j * j) % 11 < 5:
                rect(fg, i * step, y + j * step, step, step)
    for i, j in [(-6, -6), (6, -6), (-6, 6)]:
        for w, c in [(6, bg), (5, fg), (3, bg), (2, fg)]:
            rect(c, i * step, y + j * step, w * step, w * step)


def field(colors, mode="grind"):
    global sheet, draw
    image = np.empty((H, W, 3), dtype=np.uint8)
    x = (np.arange(W)[None, :] - 256) / 4
    for start in range(0, H, 256):
        y = np.arange(start, start + 256)[:, None] * L / H
        a = np.stack(
            [np.interp(y, [t[0] for t in colors], [t[1][i] for t in colors]) for i in range(3)], axis=2
        )
        if mode == "mesh":
            grain = 7 * np.cos(3.3 * (x - y)) * np.cos(3.3 * (x + y))
        else:
            grain = 2 * np.sin(6.2 * x + np.sin(0.043 * y)) + 1.55 * np.sin(8 * x + 1.4 * y)
        image[start : start + 256] = np.clip(a + grain[:, :, None], 0, 255)
    sheet = Image.fromarray(image)
    draw = ImageDraw.Draw(sheet)


def arrow(y):
    poly(
        INK,
        (0, y - 33),
        (8, y + 7),
        (11, y + 12),
        (25, y + 34),
        (0, y + 21),
        (-25, y + 34),
        (-11, y + 12),
        (-8, y + 7),
    )


def atomic():
    field(
        [
            (0, (182, 0, 13)),
            (104, (225, 30, 40)),
            (780, (235, 39, 107)),
            (1130, (236, 45, 110)),
            (1750, (226, 29, 41)),
        ],
        "mesh",
    )
    arrow(193)
    poly((37, 36, 40), (-14, 336), (-11, 332), (11, 332), (14, 336), (24, 788), (-24, 788))
    for i, ch in enumerate("REDSTER"):
        label(ch, 472 + i * 11.8, 6.8, 6.9, INK, -26)
    label("R E V O S H O C K", 678, 4.5, 68, (67, 65, 68), -16, 90)
    red = (238, 41, 87)
    rect(INK, 0, 1483, 29, 127)
    label("RACE", 1424, 18, 2.5, red)
    label("TECHNOLOGY", 1428, 21, 2.4, red)
    matrix(1443, 20, BLACK, WHITE)
    label("AA0030562", 1457, 21, 3, red)
    for i, t in enumerate(["ULTRA POWER", "WOODCORE", "FULL SIDEWALL"]):
        label(t, 1478 + 4 * i, 21, 2.7, red)
    label("183", 1500, 21, 11, red)
    label("REDSTER", 1511, 21, 3.8, red)
    label("FIS REVOSHOCK", 1516, 21, 2.7, red)
    label("R = 30 m", 1520, 21, 3, red)
    label("G", 1534, 21, 20, red)
    label("9", 1563, 21, 29, INK)
    for i, t in enumerate(["ULTRA TI POWERED", "CARBON BOOST", "MADE IN AUSTRIA"]):
        label(t, 1582 + 4 * i, 21, 2.7, INK)
    rect(WHITE, 0, 1619, 21, 31)
    label("CUSTOM", 1607, 15, 3, INK)
    line(INK, 1, (-6, 1619), (3, 1611), (-1, 1622), (7, 1614), (0, 1627), (6, 1620))
    label("RACE SERVICE", 1631, 17, 2, INK)
    label("ATOMIC", 1800, 54, 9, INK, face=BOLD)
    rect(BLACK, 0, 1826, 128, 8)
    sheet.save(folder / "Top.png")
    field([(0, (39, 39, 41)), (1830, (24, 24, 27))])
    poly((235, 10, 24), (-64, 0), (64, 0), *[(x, 104 + 0.009 * x * x) for x in range(64, -65, -1)])
    arrow(45)
    rect(BLACK, 0, 1826, 128, 8)


def head_mark(y, x, scale, color):
    def at(i, j):
        return x + i * scale, y + j * scale

    poly(
        color,
        *[
            at(i, j)
            for i, j in [
                (-13, 12),
                (-12, 6),
                (-9, -2),
                (-5, -9),
                (0, -13),
                (6, -10),
                (10, -5),
                (12, 0),
                (9, 1),
                (5, -5),
                (0, -7),
                (-4, -5),
                (-7, 0),
                (-9, 8),
                (-9, 13),
            ]
        ],
    )
    draw.ellipse([pt(*at(-2, 0)), pt(*at(2, 4))], fill=color)


def head_word(c):
    # HEAD stencil built in left-to-right logo coordinates.
    def stroke(*points):
        poly(c, *[(z - 25, 565 - u) for u, z in points])

    stroke(
        (0, 0),
        (22, 0),
        (22, 19),
        (69, 19),
        (69, 0),
        (91, 0),
        (91, 50),
        (69, 50),
        (69, 31),
        (22, 31),
        (22, 50),
        (0, 50),
    )
    stroke(
        (103, 0),
        (194, 0),
        (194, 11),
        (125, 11),
        (125, 19),
        (194, 19),
        (194, 31),
        (125, 31),
        (125, 39),
        (194, 39),
        (194, 50),
        (103, 50),
    )
    stroke((195, 50), (234, 0), (262, 0), (303, 50), (278, 50), (271, 41), (224, 41), (217, 50))
    poly(CYAN, (5, 334), (-14, 317), (5, 299))
    stroke(
        (304, 0),
        (381, 0),
        (390, 2),
        (397, 7),
        (401, 14),
        (402, 24),
        (401, 37),
        (396, 45),
        (390, 48),
        (383, 50),
        (304, 50),
    )
    poly(
        CYAN,
        *[
            (z - 25, 565 - u)
            for u, z in [
                (326, 14),
                (373, 14),
                (378, 17),
                (380, 22),
                (380, 28),
                (378, 33),
                (373, 36),
                (326, 36),
            ]
        ],
    )


def head():
    field([(0, CYAN)])
    head_mark(65, -23, 1, WHITE)
    head_word(WHITE)
    for n in range(-2, 3):
        x = 13 * n
        for y in range(676, 1700, 2):
            w = min(6.6, max(0.4, (y - 674 - abs(n) * 6) / 11), max(0.4, (1700 - y) / 11))
            rect((235, 241, 243), x, y, w, 2.05 if 754 < y < 1614 else 1.4)
    label("e-SPEED", 698, 8, 34, NAVY, 0, 90)
    label("e-SPEED", 1552, 12, 54, NAVY, 0, 90)
    label("PRO", 1516, 5, 13, NAVY, 0, 90)
    label("ENGINEERED IN AUSTRIA", 1630, 4, 59, WHITE, -3, 90)
    label("GRAPHENE WORLDCUP", 1630, 4, 59, WHITE, 3, 90)
    matrix(1355, 20, NAVY, WHITE)
    for i, t in enumerate(["108", "65", "93", "180", "R20.5"]):
        label(t, 1388, 9, 4, NAVY, 13 * (i - 2))
    for k in (-1, 1):
        line(WHITE, 1.8, (-13, 1773 - 8 * k), (13, 1773 + 8 * k))
    label("R", 1760, 6, 5, WHITE)
    rect(INK, 0, 1798, 128, 4)
    sheet.save(folder / "Top.png")
    field([(0, (18, 21, 27)), (1800, (14, 16, 20))])
    head_mark(61, 0, 2.2, CYAN)
    rect(BLACK, 0, 1797, 128, 6)


def triangles(x, y, w, h, c):
    poly(c, (x, y - h / 2), (x + w * 0.24, y - 0.5), (x - w * 0.24, y - 0.5))
    for k in (-1, 1):
        poly(c, (x + k * w * 0.25, y + 0.3), (x + k * w * 0.5, y + h / 2), (x + k * 0.5, y + h / 2))


def fischer_word():
    # Individual strokes in logo coordinates, sheared toward the shovel.
    def logo(offset, *p):
        poly(NAVY, *[(v - 19, 503 - offset - u + 0.62 * v) for u, v in p])

    logo(
        24,
        (0, 38),
        (0, 10),
        (3, 5),
        (9, 1),
        (15, 0),
        (65, 0),
        (65, 9),
        (17, 9),
        (13, 10),
        (13, 15),
        (65, 15),
        (65, 23),
        (13, 23),
        (13, 38),
    )
    logo(95, (0, 0), (13, 0), (13, 38), (0, 38))
    logo(
        114,
        (59, 0),
        (59, 9),
        (15, 9),
        (13, 11),
        (15, 14),
        (49, 18),
        (55, 20),
        (59, 24),
        (59, 30),
        (55, 35),
        (48, 38),
        (0, 38),
        (0, 29),
        (43, 29),
        (45, 27),
        (43, 25),
        (9, 21),
        (3, 19),
        (0, 15),
        (0, 9),
        (4, 3),
        (13, 0),
    )
    logo(
        180,
        (61, 0),
        (61, 9),
        (21, 9),
        (16, 10),
        (13, 14),
        (13, 24),
        (16, 28),
        (21, 29),
        (61, 29),
        (61, 38),
        (16, 38),
        (7, 36),
        (2, 31),
        (0, 25),
        (0, 13),
        (2, 7),
        (7, 2),
        (16, 0),
    )
    logo(
        248,
        (0, 0),
        (13, 0),
        (13, 15),
        (48, 15),
        (48, 0),
        (61, 0),
        (61, 38),
        (48, 38),
        (48, 23),
        (13, 23),
        (13, 38),
        (0, 38),
    )
    logo(
        315,
        (62, 0),
        (62, 9),
        (20, 9),
        (15, 10),
        (13, 15),
        (62, 15),
        (62, 23),
        (13, 23),
        (15, 28),
        (20, 29),
        (62, 29),
        (62, 38),
        (16, 38),
        (7, 36),
        (2, 31),
        (0, 25),
        (0, 13),
        (2, 7),
        (7, 2),
        (16, 0),
    )
    logo(
        384,
        (0, 0),
        (50, 0),
        (58, 2),
        (62, 6),
        (63, 12),
        (62, 17),
        (58, 21),
        (49, 23),
        (63, 38),
        (45, 38),
        (32, 23),
        (13, 23),
        (13, 38),
        (0, 38),
        (0, 15),
        (46, 15),
        (49, 13),
        (49, 11),
        (46, 9),
        (0, 9),
    )


def fischer():
    citron = (233, 250, 0)
    field([(0, (217, 229, 0)), (210, citron), (570, citron), (1510, citron), (1730, (202, 218, 1))], "mesh")
    # Graded field of diagonal perforations and staggered blocks of cyan bars.
    for a, b in [(66, 625), (1294, 1650)]:
        for y in range(a, b, 4):
            for x in range(-55, 56, 5):
                if abs(x) > 22 + abs(255 - y % 510) * 0.035:
                    line((246, 255, 149), 0.55, (x, y), (x + 1, y + 0.85))
    for y, x, w, h in [
        (151, 38, 38, 53),
        (192, -34, 42, 33),
        (247, 40, 35, 47),
        (289, -29, 38, 20),
        (328, 40, 48, 26),
        (386, -31, 27, 64),
        (432, 35, 32, 21),
        (482, -12, 82, 62),
        (514, 38, 28, 54),
        (562, -27, 29, 40),
        (1296, -31, 45, 19),
        (1302, 29, 33, 61),
        (1361, -35, 41, 31),
        (1403, 32, 33, 19),
        (1425, -17, 58, 39),
        (1474, 2, 49, 33),
        (1488, 39, 29, 29),
        (1510, -31, 30, 47),
        (1680, 24, 50, 46),
        (1697, -32, 46, 34),
    ]:
        for j in range(round(w / 4)):
            rect(
                (62, 178, 229) if j % 4 else (136, 206, 174),
                x - w / 2 + j * 4,
                y + h * 0.38 * (j % 2),
                1.45,
                h * (0.6 if j % 2 else 1),
            )
    fischer_word()
    silver = (213, 215, 219)
    rect(silver, 0, 965, 42, 854)
    triangles(0, 673, 35, 31, NAVY)
    rect((58, 132, 160), 0, 566, 41, 55)
    for i in range(3):
        for j in range(7):
            off = 1 - (j - 3) ** 2 / 9
            rect((125, 170, 192), 6 * (j - 3), 546 + i * 17 - off * 3, 4.3, 13)
    matrix(1308, 22, NAVY, silver)
    label("LENGTH / SIDE", 1321, 23, 2.8, NAVY)
    label("173", 1332, 19, 7.4, NAVY, face=BOLD)
    for j, t in enumerate(
        [
            "RADIUS 17.5",
            "108 - 66 - 96",
            "",
            "SHAPED TI 0.8/0.5",
            "WOODCORE",
            "MADE IN AUSTRIA",
            "BY FISCHER",
        ]
    ):
        if t:
            label(t, 1344 + j * 4.8, 23 if j < 2 else 30, 3, NAVY)
    label("FISCHER", 1384, 30, 4, NAVY, face="arialbi.ttf")
    label("NOIZE", 1578, 40, 190, NAVY, angle=90, face=BOLD, slant=0.18)
    for j in range(3):
        rect(citron, (j - 1) * 13, 1492, 8, 20)
        rect(NAVY, (j - 1) * 13, 1505, 8, 17)
    label("LT", 1469, 13, 22, NAVY, angle=90, face=BOLD, slant=0.18)
    label("RC", 1690, 14, 32, NAVY, angle=90, face=BOLD, slant=0.18)
    label("4", 1667, 14, 15, (211, 226, 1), angle=90, face=BOLD, slant=0.18)
    rect(BLACK, 0, 1725, 128, 10)
    sheet.save(folder / "Top.png")
    field([(0, (204, 247, 13)), (119, (221, 254, 58)), (1520, (221, 254, 58)), (1730, (197, 230, 17))])
    triangles(0, 52, 76, 55, BLACK)
    rect(BLACK, 0, 1725, 128, 10)


def stockli_word():
    # Square italic lettering with the reversed cut-ins and split umlaut.
    def stroke(u, *p):
        poly((19, 17, 25), *[(v - 17, L - u - a + 0.38 * v) for a, v in p])

    stroke(
        1369,
        (45, 0),
        (45, 9),
        (14, 9),
        (13, 10),
        (14, 11),
        (39, 17),
        (43, 19),
        (46, 23),
        (46, 26),
        (44, 30),
        (40, 33),
        (35, 34),
        (0, 34),
        (0, 25),
        (31, 25),
        (32, 24),
        (31, 23),
        (7, 17),
        (2, 14),
        (0, 10),
        (1, 6),
        (4, 2),
        (9, 0),
    )
    stroke(1419, (0, 0), (46, 0), (46, 9), (29, 9), (29, 34), (17, 34), (17, 9), (0, 9))
    stroke(
        1469,
        (11, 0),
        (39, 0),
        (43, 1),
        (47, 6),
        (47, 27),
        (45, 31),
        (40, 34),
        (7, 34),
        (2, 32),
        (0, 27),
        (0, 8),
        (3, 3),
        (11, 0),
        (12, 9),
        (12, 25),
        (35, 25),
        (35, 9),
        (10, 9),
    )
    stroke(1469, (10, 0), (14, 0), (14, 9), (10, 9))
    for u in (1478, 1494):
        stroke(u, (0, -8), (12, -8), (12, -2), (0, -2))
    stroke(
        1521,
        (46, 0),
        (46, 9),
        (12, 9),
        (12, 25),
        (46, 25),
        (46, 34),
        (6, 34),
        (2, 32),
        (0, 28),
        (0, 7),
        (2, 3),
        (6, 0),
    )
    stroke(
        1572,
        (0, 0),
        (12, 0),
        (12, 12),
        (30, 0),
        (47, 0),
        (23, 16),
        (47, 34),
        (28, 34),
        (12, 21),
        (12, 34),
        (0, 34),
    )
    stroke(1622, (0, 0), (12, 0), (12, 25), (42, 25), (42, 34), (0, 34))
    stroke(1672, (0, 0), (13, 0), (13, 34), (0, 34))
    label("SWISS MADE", 138, 9, 95, (26, 17, 26), 26, 90)
    rect((131, 70, 78), 26, 82, 10, 10)
    rect(WHITE, 26, 82, 7, 2.5)
    rect(WHITE, 26, 82, 2.5, 7)


def stockli():
    field(
        [
            (0, (246, 26, 52)),
            (220, (252, 45, 64)),
            (452, (252, 39, 56)),
            (704, (152, 34, 43)),
            (983, (174, 47, 57)),
            (1466, (119, 27, 41)),
            (1750, (66, 19, 29)),
        ],
        "mesh",
    )

    def strip(c, a, b, x, w):
        poly(c, (x, L - a), (x, L - b), (x + w, L - b + w * 0.4), (x + w, L - a + w * 0.4))

    # Horizontal race bars, in mm from the tail in the catalogue view.
    poly((37, 32, 47), (-64, L), (-64, 1325), (0, 1367), (64, 1409), (64, L))
    poly((14, 14, 24), (-64, L), (-64, 1496), (64, 1560), (64, L))
    for x in range(-43, 44, 4):
        strip((173, 28, 41), 221 - x * 0.4, 390 - x * 0.36, x, 1.2)
        strip((57, 23, 38), 1085 - x * 0.38, 1257 - x * 0.5, x, 1.3)
    for i in range(7):
        strip((252, 48, 68), 228 - 4.5 * i, 232 - 4.5 * i, -33 + 10 * i, 5.4)
    strip((172, 33, 50), 20, 168, -17, 34)
    strip((104, 22, 38), 51, 137, -3, 6)
    label("GS", 1612, 25, 44, (252, 46, 63), 0, 90, BOLD, slant=0.32)
    label("175", 1563, 25, 45, (255, 65, 80), 0, 90, "arial.ttf", slant=0.32)
    for x, a, b in [
        (-34, 9, 76),
        (-34, 143, 289),
        (-25, 9, 217),
        (10, 12, 109),
        (18, 167, 260),
        (31, 10, 76),
        (35, 90, 209),
    ]:
        strip((54, 51, 66), a, b, x, 3.2)
    for x, a, b in [
        (-27, 287, 528),
        (-18, 259, 405),
        (-15, 435, 565),
        (-4, 524, 733),
        (0, 219, 480),
        (9, 483, 655),
        (15, 627, 757),
        (25, 371, 583),
        (-27, 818, 970),
        (-26, 1008, 1215),
        (-15, 757, 934),
        (-9, 875, 1081),
        (4, 799, 938),
        (10, 1016, 1160),
        (22, 877, 1177),
        (-16, 1110, 1250),
    ]:
        strip((103, 18, 26), a, b, x, 3.8)
        for j in range(3):
            strip((119, 22, 32), b + 3 + 14 * j, b + 14 + 14 * j, x, 3.8)
    for x, a, b in [
        (-46, 1580, 1670),
        (-36, 1430, 1578),
        (-28, 1080, 1427),
        (-16, 1244, 1358),
        (-5, 1288, 1695),
        (7, 1132, 1661),
        (18, 1242, 1420),
        (25, 1448, 1558),
        (37, 1304, 1557),
        (38, 1596, 1716),
    ]:
        strip((202, 24, 42), a, b, x, 3.7)
        for j in range(3):
            strip((195, 29, 41), b + 4 + 16 * j, b + 15 + 16 * j, x, 3.7)
    strip((91, 29, 41), 1178, 1298, -7, 14)
    strip((43, 41, 51), 1255, 1298, -7, 14)
    label("LASER", 533, 5.1, 47, (214, 13, 28), 0, 90, BOLD, slant=0.35)
    label("CSC", 476, 5.4, 25, WHITE, 0, 90, BOLD, slant=0.35)
    stockli_word()
    rect((180, 178, 186), 0, 1745, 128, 10)
    sheet.save(folder / "Top.png")
    # Unverified underside. Only the listed graphite base and grinding texture.
    field([(0, (23, 24, 29)), (1190, (30, 30, 34)), (1750, (19, 20, 23))])
    rect((154, 154, 157), 0, 1745, 128, 10)


def render(code):
    global folder, L
    folder = Path(__file__).resolve().parents[3] / "Assets/Vehicles/Skis" / f"Ski{code:02d}" / "Textures"
    folder.mkdir(parents=True, exist_ok=True)
    L = {1: 1830, 3: 1800, 4: 1730, 5: 1750}[code]
    {1: atomic, 3: head, 4: fischer, 5: stockli}[code]()
    sheet.save(folder / "Base.png")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("model", type=int, choices=[1, 3, 4, 5])
    render(parser.parse_args().model)
