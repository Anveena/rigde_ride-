"""Millimetre race ski studies. -Y is the tip and local +X is rider left."""

import argparse
import sys
from dataclasses import dataclass
from math import pi, sin, sqrt
from pathlib import Path

import bpy
from ski02 import batch, fairing, finish, slab, stamp, tube
from snowboard01 import band, disc, empty, lettering, loft, part, plate, rail


@dataclass(frozen=True)
class Shape:
    model: str
    length: int
    widths: tuple
    # from tip: widest points and waist, contact stations, then unloaded rises
    extrema: tuple
    supports: tuple
    heights: tuple
    core: float
    mount: int
    # nose rounding, residual tip width, tail narrowing
    ends: tuple
    plate: tuple
    brake: float
    label: str
    grade: str
    sidewall: tuple
    accent: tuple

    def section(self, s):
        a, b, c = self.extrema
        tip, waist, tail = self.widths
        exponent, flat, cut = self.ends
        if s < a:
            width = flat + (tip - flat) * sqrt(max(0, 1 - (1 - s / a) ** exponent))
        elif s < c:
            r = (s - b) / (a - b if s < b else c - b)
            width = waist + ((tip if s < b else tail) - waist) * r**2 * (1 - r**16 / 9) * 9 / 8
        else:
            width = (
                tail
                - cut * ((s - c) / (self.length - c)) ** 1.8
                - 2.8 * max(0, (s - self.length + 3) / 3) ** 2
            )
        f, r = self.supports
        h0, h1, h2 = self.heights
        if s < f:
            z = h0 * (1 - s / f) ** 2.5
        elif s > r:
            z = h2 * ((s - r) / (self.length - r)) ** 2.4
        else:
            z = h1 * sin(pi * (s - f) / (r - f)) ** 2
        t = 5.4 + (self.core - 5.4) * max(0, 1 - ((s - b + 42) / (self.length * 0.455)) ** 2) ** 1.65
        return width / 2, z, t


def ski(p, side):
    L = shape.length
    stations = sorted(
        set(range(0, L, 7))
        | set(range(95))
        | set(range(L - 50, L + 1))
        | set(shape.extrema + shape.supports)
        | {L / 2 + y for y in (-660, 620, 0, shape.mount)}
    )
    vertices, faces, materials = [], [], []
    slots = [0, 1, 1, 2, 3, 4, 5, 4, 3, 2, 1, 1]
    for s in stations:
        w, z, t = shape.section(s)
        q = min(1, w / 4)
        right = [
            (w - 1.7 * q, 0),
            (w, 0),
            (w, 1.55),
            (w - 0.27 * q, t - 1.58),
            (w - 0.43 * q, t - 1.08),
            (w - 1.32 * q, t),
        ]
        ring = [(-right[0][0], 0), *right, *[(-x, h) for x, h in reversed(right[1:])]]
        i = len(vertices)
        vertices.extend((x, s - L / 2, z + h) for x, h in ring)
        if i:
            faces.extend(band(i - 12, i, 12))
            materials.extend(slots)
    faces.extend((tuple(range(12)), tuple(range(len(vertices) - 12, len(vertices)))))
    materials.extend((3, 3))
    obj = part(
        p, "SkiBody_" + side, vertices, faces, [base, steel, wall, alloy, trim, top], slots=materials
    )
    layer = obj.data.uv_layers.new(name="Print_mm")
    for face in obj.data.polygons:
        face.use_smooth = face.material_index in (0, 5)
        for i in face.loop_indices:
            x, y, _ = vertices[obj.data.loops[i].vertex_index]
            layer.data[i].uv = (0.5 + x / 128 * (-1 if face.material_index == 5 else 1), 0.5 - y / L)
    for label, y in [("Tip", -660), ("Tail", 620), ("Waist", 0)]:
        w, z, t = shape.section(y + L / 2)
        for edge, k in [("Inside", -1), ("Outside", 1)]:
            empty(f"Grab_{side}_{label}_{edge}", p, (k * w * (1 if side == "L" else -1), y, z + t / 2))
    for label, s in zip(("Shovel", "Rear"), shape.supports):
        for k in (-1, 1):
            empty(
                f"Edge_{side}_{label}_" + ("R" if k < 0 else "L"),
                p,
                (k * shape.section(s)[0], s - L / 2, 0),
            )


def deck(s):
    _, z, t = shape.section(s)
    return z + t


def bolt(p, x, y, z, r=3.3):
    disc(p, "Flange", (x, y, z), r + 0.9, 1, rubber, count=18)
    disc(p, "Pin", (x, y, z + 0.54), r, 1.35, steel, count=20)
    disc(p, "Hex", (x, y, z + 1.22), r * 0.55, 0.22, black, count=6)


def overlays(p):
    # These parts belong to the board, coordinates expressed relative to the binding.
    origin = shape.length / 2 + shape.mount
    if code == 1:
        for n in range(5):
            s = 394 + n * 74.5
            rings = []
            for d, w, h in [
                (-35, 8, 0.42),
                (-33.5, 10.7, 0.95),
                (-15, 10.7, 1.3),
                (0, 10.7, 1.45),
                (15, 10.7, 1.3),
                (33.5, 10.7, 0.95),
                (35, 8, 0.42),
            ]:
                z = deck(s + d)
                rings.append(
                    [
                        (w * x, s + d - origin, z + v)
                        for x, v in (
                            (-1, -0.15),
                            (1, -0.15),
                            (1, h - 0.33),
                            (0.92, h),
                            (-0.92, h),
                            (-1, h - 0.33),
                        )
                    ]
                )
            loft(p, "Revo_Flexure", rings, porcelain, 0.21)
            for k in [-1, 1]:
                for m in range(6):
                    q = s + k * (10 + 3.9 * m)
                    slab(
                        p,
                        "Revo_Sipe",
                        0,
                        q - origin,
                        deck(q) + 1.38 - 0.012 * (abs(q - s) - 10),
                        18,
                        0.8,
                        0.33,
                        alloy,
                        0.11,
                    )
            fairing(
                p,
                "Revo_Bridge",
                [
                    (s + d - origin, w, deck(s + d) + 0.52, deck(s + d) + h)
                    for d, w, h in (
                        (-8, 11, 2.2),
                        (-6, 11.8, 4.1),
                        (0, 11.2, 4.4),
                        (6, 11.8, 4.1),
                        (8, 11, 2.2),
                    )
                ],
                alloy,
                0.6,
            )
        fairing(
            p,
            "Carbon_Boost",
            [
                (s - origin, w, deck(s) - 0.3, deck(s) + 2.2)
                for s, w in ((1310, 18), (1323, 22), (1376, 21), (1405, 18.8), (1410, 15))
            ],
            carbon,
            0.42,
        )
        lettering(
            p,
            "CARBON BOOST",
            8,
            white,
            lambda u, v, h: (-12 + v * 3.1, 1403 - origin - u * 32, deck(1403 - u * 32) + 2.38 + h),
            fit=True,
        )
    if code in (3, 5):
        rings = []
        for i in range(-36, 37):
            s = 32 * (i / 36) ** 2 + 0.05
            w, z, t = shape.section(s)
            x = (w if i > 0 else -w) if i else 0
            inset = x * 0.962
            back = deck(s + 3)
            rings.append(
                [
                    (x, s - origin, z + t - 2.7),
                    (x, s - origin, z + t + 0.3),
                    (inset, s + 3 - origin, back + 0.32),
                    (inset, s + 3 - origin, back - 2.1),
                ]
            )
        loft(p, "Tip_Protector", rings, alloy if code == 3 else black, 0.14, True)
    if code == 3:
        for s in (630, 1478):
            y = s - origin
            z = deck(s)
            for name, w, l, level, mat in [
                ("EMC_Seat", 29, 44, -0.32, steel),
                ("EMC_Badge", 26, 41, 0.33, porcelain),
            ]:
                slab(p, name, 0, y, z + level, w, l, 1, mat, 5)
            stamp(p, "EMC", 0, y - 5, z + 1.5, 17, 5, accent)
            for j in range(5):
                slab(p, "EMC_Trace", 0, y + 3 + j * 1.95, z + 1.31, 18 - j * 1.9, 0.71, 0.27, alloy, 0.09)
    if code == 4:
        # Raised silver tongue over the printed blue grid on the forebody.
        y = 595 - origin
        z = deck(595)
        slab(p, "Noize_Control", 0, y, z - 0.45, 14, 42, 1.5, alloy, 0.85)
        for i, (txt, w) in enumerate((("NOIZE", 20), ("CONTROL", 29))):
            lettering(
                p,
                txt,
                7,
                graphite,
                lambda u, v, h, i=i, w=w: (2.5 - i * 5 + v * 4, y - 16 + (1 - u) * w, z + 1.12 + h * 0.6),
                fit=True,
            )
    if code in (4, 5):
        lip = black if code == 4 else alloy
        fairing(
            p,
            "Tail_Guard",
            [
                (s - origin, shape.section(s)[0] - 0.1, deck(s) - 2.5, deck(s) + 0.25)
                for s in range(shape.length - 10, shape.length + 1)
            ],
            lip,
            0.18,
        )


def riser(p):
    origin = shape.length / 2 + shape.mount
    front, rear, width = shape.plate
    span = rear - front
    y0 = (front + rear) / 2
    for a, b in [(front, rear)] if code in (1, 4) else [(front, -8), (8, rear)]:
        rings = []
        for s in sorted(set(range(a, b, 7)) | {a + 4, b - 4, b}):
            z = deck(origin + s) - 0.14
            w = width / 2 - max(0, 1 - min(s - a, b - s) / 21) * (7 if code == 3 else 4.6)
            if code == 4:
                w -= max(0, 1 - (s - a) / 14) * 13
            if code == 5:
                w -= 4 * max(0, 1 - abs(s) / 85)
            h = 36.5 - (max(0, (s - rear + 78) / 78) * 3 if code == 1 else 0)
            rings.append(
                [
                    (w * x, s, v)
                    for x, v in (
                        (-0.94, z),
                        (0.94, z),
                        (1, z + 1.6),
                        (0.98, h - 3),
                        (0.88, h),
                        (-0.88, h),
                        (-0.98, h - 3),
                        (-1, z + 1.6),
                    )
                ]
            )
        loft(p, ("Icon", "", "WCR14", "MPlate", "SRT")[code - 1] + "_Deck", rings, black, 0.7)
        slab(p, "Top_Channel", 0, (a + b) / 2, 35.3, width - 10, b - a - 8, 1.9, carbon, 1.2)
    slab(
        p,
        "Bridge",
        0,
        y0,
        36,
        25 if code != 1 else 39,
        span - 50,
        2.45,
        porcelain if code == 4 else graphite,
        0.85,
    )
    for k in (-1, 1):
        for y in (front + 20, -72, 72, rear - 22):
            bolt(p, k * 17, y, 37.1)
        for y in range(-60, 61, 10):
            slab(p, "Scale", k * 20, y, 37, 4.8 if y % 30 == 0 else 2.3, 0.88, 0.54, steel, 0.1)
        for y in (front + 77, rear - 79):
            slab(p, "Track", k * 22, y, 36.6, 3.9, 126, 2, graphite, 0.7)
            slab(p, "Track_Edge", k * 22, y, 38.4, 1.5, 110, 0.48, steel, 0.16)
        if code == 1:
            for y in range(-110, 111, 21):
                slab(p, "Interface_Rib", k * 28.2, y, 24.1, 3.4, 11, 7.5, graphite, 0.65)
        elif code == 4:
            for j in range(2):
                x = k * (7.6 + j * 1.9)
                for y in range(-38, -7, 2):
                    slab(p, "Freeflex_Tick", x, y, 38.48, 1.5, 0.51, 0.19, graphite, 0.05)
            slab(p, "Spring_Guide", k * 14, 47, 38, 2.3, 47, 1.9, steel, 0.5)
        else:
            for y in (-48, 48):
                disc(p, "Freeflex_Washer", (k * 7, y, 38.4), 5, 1.1, black, count=20)
                bolt(p, k * 7, y, 39.2, 3)
    if code == 5:
        # SRT Speed's black sliding interface and short central length scale.
        slab(p, "D20_Slider", 0, 0, 38.4, 18, 63, 2.3, black, 1.2)
        slab(p, "D20_Face", 0, 0, 40.65, 13, 51, 0.7, graphite, 0.5)
        for k in (-1, 1):
            for j in range(-5, 6):
                slab(p, "D20_Notch", k * 5, j * 4, 41.3, 4 if j % 2 else 2, 0.55, 0.33, alloy, 0.1)
            for y in (-68, 68):
                spar(
                    p,
                    "D20_Flange",
                    k,
                    [
                        (24, y - 26, 32, 3, 3),
                        (27, y - 10, 32, 3, 5),
                        (27, y + 10, 32, 3, 5),
                        (24, y + 26, 32, 3, 3),
                    ],
                    carbon,
                    1.1,
                )
        stamp(p, "SRT", 0, 1, 41.45, 6, 2.6, porcelain)
    elif code == 1:
        disc(p, "Central_Collar", (0, 0, 38.33), 10, 1.5, black)
        bolt(p, 0, 0, 39, 6)
    elif code == 4:
        slab(p, "Flex_Spring", 0, 40, 38.43, 29, 52, 1.6, steel, 0.6)
        slab(p, "AFS_Pedal", 0, 64, 39, 44, 41, 7.8, black, 2)
        disc(p, "AFS_Pivot", (0, 72, 46.8), 3.5, 1, steel)
        for j in range(-6, 7):
            slab(p, "AFS_Bar", j * 2, 59, 46.7, 1.1, 18, 0.6, rubber, 0.21)
    else:
        slab(p, "Lug_Track", 0, 0, 38.44, 15, 62, 1.15, black, 0.6)
        for y in range(-27, 28, 4):
            slab(p, "Rack_Tooth", 0, y, 39.5, 13, 1.8, 1.06, steel, 0.32)


def spar(p, name, k, sections, mat, r=1.5):
    return rail(p, name, [((k * x, y, z), (k * w, 0, 0), (0, 0, d)) for x, y, z, w, d in sections], mat, r)


def toe(p):
    a = shape.plate[0] + 5
    shell = accent if code == 1 else graphite
    wing = accent if code == 1 else black
    flare = {1: 32, 3: 40, 4: 44, 5: 45}[code]
    fairing(
        p,
        "Toe_Chassis",
        [
            (a, 14, 37, 42),
            (a + 13, 24, 37, 46),
            (-189, 27, 37, 48),
            (-140, 28, 37, 44),
            (-74, 21, 37, 43),
            (-66, 14, 37, 41),
        ],
        black,
        1.5,
    )
    slab(p, "Toe_Stop", 0, -170, 44, 35, 24, 20, rubber, 2)
    for j in range(-2, 3):
        slab(p, "Toe_Groove", j * 5, -158.25, 48, 2, 0.7, 14, graphite, 0.25)
    slab(p, "Toe_Pad_Bed", 0, -127, 43, 56, 55, 8, rubber, 2)
    slab(p, "Toe_Contact", 0, -127, 50.4, 50, 30, 2.6, porcelain if code == 1 else graphite, 1)
    for y in (-104, -100, -96):
        slab(p, "Pedal_Tread", 0, y, 49.1, 42, 2, 1.6, black, 0.5)
    fairing(
        p,
        "Toe_Link",
        [(a + 7, 11, 42, 58), (-221, 18, 43, 69), (-182, 19, 43, 66), (-161, 15, 45, 57)],
        black,
        1.9,
    )
    if code == 5:
        fairing(
            p,
            "SRT_Toe_Shell",
            [
                (a + 8, 11, 48, 64),
                (a + 13, 19, 47, 71),
                (-244, 22, 46, 78),
                (-207, 26, 49, 81),
                (-185, 26, 52, 80),
                (-169, 23, 58, 75),
                (-162, 18, 63, 72),
            ],
            graphite,
            2.7,
        )
        for k in (-1, 1):
            spar(
                p,
                "SRT_Ridge",
                k,
                [
                    (11, a + 18, 70, 2.5, 2),
                    (16, -234, 75, 2.3, 4),
                    (19, -208, 77, 2.2, 4),
                    (22, -185, 77, 2, 3),
                ],
                carbon,
                1.2,
            )
            spar(
                p,
                "SRT_Bumper",
                k,
                [(18, -183, 76, 5, 4), (32, -170, 77, 5, 7), (40, -154, 78, 5, 6), (41, -145, 77, 4, 5)],
                black,
                1.6,
            )
            for j in range(4):
                slab(p, "SRT_Pad", k * (37 + j), -162 + j * 4, 82, 5.6, 1.4, 1.3, graphite, 0.32)
    else:
        fairing(
            p,
            "Toe_Housing",
            [
                (a + 8, 8, 50, 64),
                (a + 12, 15, 48, 72),
                (-232, 19, 47, 79),
                (-207, 24 if code == 1 else 19, 49, 81),
                (-184, 20, 52, 80),
                (-168, 17, 58, 75),
                (-161, 9, 63, 72),
            ],
            shell,
            2,
        )
    fairing(
        p,
        "Toe_Cowl",
        [
            (a + 12, 7, 65, 72),
            (-232, 12, 74, 82),
            (-213, 14, 77, 83),
            (-184, 13, 74, 83),
            (-176, 11, 74, 80),
        ],
        black,
        1.2,
    )
    disc(p, "Toe_Adjuster", (0, a + 9, 61), 7, 7, steel, 1, 26)
    disc(p, "Toe_Screw", (0, a + 5, 61), 4, 1, black, 1, 6)
    slab(p, "Toe_DIN", 0, -224, 81, 14, 13, 2.5, alloy, 0.6)
    for i in range(-2, 3):
        slab(
            p,
            "Toe_Indicator",
            2.25 * i,
            -224,
            83.38,
            0.87,
            7 if i else 11,
            0.48,
            accent if not i else black,
            0.15,
        )
    slab(p, "Toe_Badge", 0, -198.5, 82.5, 21, 32, 1.1, black, 0.44)
    if code == 4:
        lettering(p, "Z13", 10, accent, lambda u, v, h: (v * 10, -187 - u * 21, 83.77 + h * 0.7), fit=True)
        stamp(p, "RC4", 0, -184, 83.77, 12, 3.2, white)
    else:
        stamp(p, shape.label, 0, -206, 83.78, 17, 5.5, white)
        stamp(p, shape.grade, 0, -193, 83.78, 16, 10, accent)
    for k in (-1, 1):
        bolt(p, k * 16, a + 14, 44, 3.1)
        bolt(p, k * 19, -89, 43, 2.8)
        spar(
            p,
            "Toe_Pincer",
            k,
            [
                (12, -239, 60, 5, 8),
                (19, -222, 62, 6, 12),
                (26, -199, 64, 7, 12),
                (28, -182, 66, 7, 11),
                (25, -165, 66, 8, 9),
            ],
            shell,
            2.7,
        )
        spar(
            p,
            "Toe_Talon",
            k,
            [
                (26, -187, 65, 6, 10),
                (29, -173, 66, 7, 11),
                (flare - 5, -158, 75 if flare < 40 else 69, 6, 5 if flare < 40 else 9),
                (flare - 4, -145, 75, 5, 6),
                (flare - 5, -139, 76, 4, 4),
            ],
            wing,
            2.1,
        )
        spar(
            p,
            "Toe_Lip",
            k,
            [
                (26, -178, 66, 6, 9),
                (29, -166, 68, 7, 8),
                (30, -157, 73, 8, 5),
                (29, -145, 73, 7, 5),
                (25, -139, 73, 4, 3),
            ],
            graphite,
            1.8,
        )
        spar(
            p,
            "Toe_Fin",
            k,
            [(13, -239, 67, 1.6, 3), (18, -224, 74, 2, 4), (25, -198, 75, 3, 4), (26, -182, 74, 3, 4)],
            black if code == 1 else carbon,
            0.82,
        )
        disc(p, "Jaw_Axle", (k * 24, -186, 77), 5, 3.5, steel, count=22)
        disc(p, "Jaw_Socket", (k * 24, -186, 79), 2.4, 0.8, black, count=6)
        for j in range(3):
            slab(p, "Jaw_Strike", k * (flare - 5), -157 + j * 4, 77.4, 6, 1.7, 1.5, graphite, 0.4)
        disc(p, "Toe_Pin", (k * 29, -205, 65), 5, 7, alloy, 0, 22)
        disc(p, "Toe_Socket", (k * 32.6, -205, 65), 2.6, 1, black, 0, 6)
        if code == 4:
            spar(
                p,
                "Z13_Shoulder",
                k,
                [(17, -225, 78, 2, 3), (22, -205, 78, 2, 4), (22, -180, 77, 3.5, 4)],
                black,
                1.2,
            )
            spar(
                p,
                "AFS_Index",
                k,
                [(17, -177, 74, 2, 2), (19, -169, 74, 3, 2), (19, -163, 73, 2, 2)],
                accent,
                0.7,
            )
        for j in range(3):
            slab(
                p, "Toe_Index", k * 22, -122 + j * 7, 50.5, 3, 2, 0.72, accent if code == 4 else rubber, 0.2
            )


def heel(p):
    end = shape.plate[1] - 4
    stem = accent if code in (1, 3) else graphite
    jaw = accent if code == 1 else graphite
    slab(p, "Rear_Stop", 0, 161, 48, 33, 6, 25, rubber, 1.2)
    slab(p, "Heel_Track", 0, (end + 95) / 2, 37, 51, end - 95, 7, black, 2)
    slab(p, "Heel_Carriage", 0, (end + 141) / 2, 43.8, 46, end - 148, 5, graphite, 1.3)
    slab(p, "Heel_Pad_Bed", 0, 122, 40, 57, 60, 10, black, 2)
    slab(p, "Heel_Contact", 0, 126, 49.7, 54, 42, 3.3, rubber, 1.3)
    for k in (-1, 1):
        for y in (96, 170, end - 16):
            bolt(p, 18 * k, y, 48 if y > 100 else 41)
        x = shape.brake / 2 + 4
        tube(
            p,
            "Brake_Wire",
            [
                (k * u, v, h)
                for u, v, h in [
                    (21, 132, 45),
                    (29, 137, 46),
                    (37, 147, 44),
                    (x - 2, 162, 37),
                    (x, 185, 31),
                    (x, 208, 27),
                    (x, 232, 26),
                ]
            ],
            2.35,
            steel,
        )
        fairing(
            p,
            "Brake_Tip",
            [(185, 2.8, 25, 35), (191, 4, 21, 34), (231, 4.2, 19, 31), (245, 3, 19, 29)],
            rubber,
            1.2,
            x * k,
        )
        for i in range(4):
            slab(p, "Brake_Grip", x * k, 201 + i * 7, 32 - i * 0.5, 7, 2, 1.8, graphite, 0.4)
        spar(
            p,
            "Heel_Fork",
            k,
            [(19, 170, 51, 5, 5), (24, 191, 61, 5, 13), (24, 211, 62, 5, 13), (20, 245, 53, 4, 5)],
            graphite,
            2,
        )
        for x, r, m in [(26, 10, black), (29, 7.8, steel), (30.6, 5.8, alloy), (31.6, 3.2, black)]:
            disc(p, "Heel_Axle", (k * x, 196, 66), r, 2.9, m, 0, 24 if r > 4 else 6)
        disc(p, "Heel_Rod", (k * 13, (end + 218) / 2, 58), 3, end - 218, steel, 1, 16)
        for j in range(11):
            disc(p, "Return_Collar", (k * 13, 224 + j * (end - 245) / 10, 58), 4.9, 2.6, graphite, 1, 16)
        slab(p, "Slide_Stop", k * 13, end - 13, 48.7, 12, 11, 16, black, 1.7)
        for i in range(6):
            slab(
                p, "Heel_Scale", 20 * k, end - 54 + i * 6, 48.72, 3.5 if i % 2 else 5, 1, 0.35, alloy, 0.12
            )
    fairing(
        p,
        "Heel_Link",
        [
            (162, 17, 49, 66),
            (183, 22, 49, 77),
            (208, 24, 52, 81),
            (241, 19, 59, 84),
            (end - 22, 17, 67, 89),
            (end - 6, 12, 76, 88),
        ],
        black,
        2.6,
    )
    fairing(
        p,
        "Heel_Clamp",
        [(137, 18, 74, 81), (145, 23, 74, 83), (158, 24, 74, 83), (173, 23, 63, 80), (190, 20, 62, 78)],
        jaw,
        1.9,
    )
    for k in (-1, 1):
        spar(
            p,
            "Heel_Wing",
            k,
            [
                (21, 136, 86, 3, 9),
                (20, 154, 82, 5, 9),
                (19, 173, 78, 6, 8),
                (15, 205, 76, 7, 9),
                (12, 239, 78, 4, 5),
            ],
            jaw,
            2.6,
        )
        spar(
            p,
            "Lever_Flange",
            k,
            [
                (18, 184, 82, 3, 4),
                (20, 212, 85, 4, 9),
                (19, 241, 89, 4, 10),
                (16, end - 25, 91, 4, 10),
                (12, end - 10, 90, 4, 8),
            ],
            stem,
            2,
        )
        for j in range(3):
            disc(p, "Rocker_End", (k * (21 + j), 155 + j * 6, 83 - j * 2), 2.8, 7, graphite, 0, 12)
    fairing(
        p,
        "Heel_Lever",
        [
            (165, 8, 73, 84),
            (180, 15, 76, 91),
            (215, 19, 79, 97),
            (242, 19, 80, 99),
            (end - 17, 16, 82, 102),
            (end - 6, 12, 81, 99),
        ],
        stem,
        2.3,
    )
    fairing(
        p,
        "Heel_Inset",
        [(173, 6, 83, 90), (183, 13, 84, 95), (202, 15, 90, 98), (223, 12, 94, 99), (247, 8, 96, 102)],
        black,
        1,
    )
    for j in range(5):
        slab(p, "Lever_Grip", 0, 205 + j * 4.5, 97.4 + j * 0.37, 16, 1.9, 1.5, graphite, 0.47)
    slab(p, "Lever_Crest", 0, 194, 95, 20, 17, 3.2, black, 0.83)
    if code == 5:
        # Black lock lever with the Stöckli silver triangular side rails.
        for k in (-1, 1):
            spar(
                p,
                "SRT_Spine",
                k,
                [
                    (5, 187, 94, 1.5, 2),
                    (9, 220, 97, 2, 2),
                    (17, 251, 98, 3, 3),
                    (17, 269, 98, 2, 3),
                    (10, 287, 99, 2, 2),
                ],
                alloy,
                1,
            )
            spar(
                p,
                "SRT_Spur",
                k,
                [(14, 250, 98, 2, 2), (10, 264, 100, 2.1, 2), (8, 285, 101, 2, 2)],
                black,
                0.95,
            )
        stamp(p, shape.label, 0, 194, 98.42, 13, 4.5, accent)
        stamp(p, "SPEED", 0, 268, 101.8, 13, 3.8, black)
    elif code == 4:
        for a, b in [(0, 188.5), (-4, 194.9), (4, 194.9)]:
            plate(
                p, "Z13_Emblem", [(a, b), (a + 3.6, b + 5.8), (a - 3.6, b + 5.8)], 98.2, 98.63, accent, 0.08
            )
        for k in (-1, 1):
            spar(
                p,
                "Z13_Cage",
                k,
                [(12, 202, 96, 2, 3), (15, 221, 98, 2.7, 3), (14, 253, 99, 2, 3), (10, 266, 100, 2, 2)],
                graphite,
                1,
            )
    else:
        stamp(p, shape.label, 0, 194, 98.42, 17, 6, accent)
    slab(p, "Heel_Window", 0, 242, 100, 15, 15, 2.9, alloy, 0.96)
    stamp(p, shape.grade, 0, 242, 103.1, 10, 6, black)
    disc(p, "Lever_Bezel", (0, end - 21, 101.6), 7.9, 2.1, black, count=24)
    bolt(p, 0, end - 21, 102.66, 4)
    disc(p, "Heel_Retainer", (0, end - 7, 84), 5, 5, steel, 1, 18)
    disc(p, "Heel_Socket", (0, end - 4.2, 84), 3.1, 1, black, 1, 6)


def build(side, x):
    p = empty("Ski_" + side, xyz=(x, 0, 0))
    p["model"] = shape.model
    p["side"] = side
    ski(p, side)
    b = empty("Binding_" + side, p, (0, shape.mount, 0))
    b["boot_length_mm"] = 315
    b["toe_axis"] = "-Y"
    for name, y in (("BootSole", 0), ("Toe", -157.5), ("Heel", 157.5)):
        empty(name + "_" + side, b, (0, y, 53))
    overlays(b)
    riser(b)
    toe(b)
    heel(b)


def generate(number, spec):
    global \
        code, \
        shape, \
        base, \
        top, \
        trim, \
        accent, \
        wall, \
        steel, \
        alloy, \
        black, \
        white, \
        rubber, \
        carbon, \
        graphite, \
        porcelain
    code, shape = number, spec
    name = f"Ski{code:02d}"
    asset = Path(__file__).resolve().parents[3] / "Assets/Vehicles/Skis" / name
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=asset / "Export" / (name + ".glb"))
    parser.add_argument("--blend", type=Path, default=asset / "Source" / (name + ".blend"))
    opt = parser.parse_args(sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else [])
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.context.preferences.filepaths.save_version = 0
    top = finish("Race_Top", (0.22, 0.21, 0.2), 0.37, texture=asset / "Textures" / "Top.png")
    base = finish("Race_Base", (0.01, 0.02, 0.01), 0.56, texture=asset / "Textures" / "Base.png")
    wall = finish("ABS", shape.sidewall, 0.5)
    accent = finish(shape.label + "_Enamel", shape.accent, 0.32, 0.09)
    white = finish("Print", (0.94, 0.94, 0.94))
    porcelain = finish("Ceramic", (0.72, 0.75, 0.77), 0.3, 0.16)
    steel = finish("Steel", (0.38, 0.41, 0.43), 0.24, 0.82)
    alloy = finish("Aluminium", (0.39, 0.42, 0.46), 0.31, 0.66)
    black = finish("Anodised", (0.008, 0.009, 0.013), 0.29, 0.24)
    graphite = finish("Graphite", (0.025, 0.027, 0.032), 0.48)
    rubber = finish("Elastomer", (0.012, 0.013, 0.017), 0.72)
    carbon = finish("Carbon", (0.034, 0.036, 0.038), 0.34, 0.37)
    trim = {1: wall, 3: accent, 4: black, 5: black}[code]
    for side, x in (("L", 190), ("R", -190)):
        build(side, x)
    opt.blend.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.file.pack_all()
    bpy.ops.wm.save_as_mainfile(filepath=str(opt.blend.resolve()))
    batch()
    opt.output.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.export_scene.gltf(
        filepath=str(opt.output.resolve()), export_format="GLB", export_apply=True, export_extras=True
    )
