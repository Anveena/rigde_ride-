"""Drive-side studies for Firebird through Top Fuel. Stations in millimetres.

These are visual fittings for the neutral position, not suspension kinematics.
Use the assembled jig before the parent transforms in bike_series.
"""

import itertools
import math

import bpy
from bike01 import box, material, mesh, rod, sweep
from bike01_rebuild import X, Y, Z, hose, sleeve, small_type
from mathutils import Vector
from mathutils.bvhtree import BVHTree


def remove_parts(*names):
    for o in list(bpy.context.scene.objects):
        if o.name.split(".")[0] in names:
            bpy.data.objects.remove(o, do_unlink=True)


def ring_at(parent, name, q, axis, radius, thick, mat, sides=32):
    return sleeve(
        parent,
        name,
        q,
        axis,
        [
            (0, radius - 0.6),
            (0.6, radius),
            (thick - 0.6, radius),
            (thick, radius - 0.6),
        ],
        mat,
        sides,
    )


def hexcap(parent, q, axis, radius, black, bright):
    ring_at(parent, "Bearing rim", q, axis, radius, 2.5, bright)
    ring_at(parent, "Countersunk plug", q + axis * 0.002, axis, radius * 0.78, 2, black)
    ring_at(
        parent, "Socket wall", q + axis * 0.0035, axis, radius * 0.39, 1.5, bright, 6
    )
    ring_at(
        parent, "Socket recess", q + axis * 0.0045, axis, radius * 0.31, 1.4, black, 6
    )


def rocker(b, colour, width, contour, pins):
    """Truss plates following the measured outline, with open milled windows."""
    remove_parts("Rocker plate")
    parent = bpy.data.objects["Rocker"]
    for sign in (-1, 1):
        lateral = sign * 46
        for line in contour:
            sweep(
                "Window rail",
                [(b.pt(x, z, lateral), 0.0065, w * 0.0005) for x, z, w in line],
                colour,
                parent,
                20,
                0.52,
            )
        for x, z in pins:
            center = b.pt(x, z, lateral)
            ring_at(parent, "Boss", center + X * 0.007, -X, width, 14, colour)
            hexcap(
                parent, center - X * (sign * 0.009), -X * sign, 11.8, b.black, b.dark
            )


def damper(
    b,
    num,
    lower_can,
    travel,
    diameter,
    label,
    offset,
    res_length,
    gold=False,
    blue=False,
):
    """Rebuild the two coaxial sleeves, trunnion and piggyback on the actual eye line."""
    remove_parts("Shock shaft", "Damper", "Seal", "Air can")
    start, end = [b.pt(*v) for v in b.s["shock"]]
    # All coil reservoirs in this family are next to the head of the unit.
    coil = b.s["coil"]
    if start.z < end.z:
        start, end = end, start
    if lower_can:
        start, end = end, start
    d = (end - start).normalized()
    n = (end - start).length * 1000
    fwd = d.cross(X).normalized()
    if fwd.y > 0:
        fwd = -fwd
    parent = bpy.data.objects[
        "ShockMount_A" if start == b.pt(*b.s["shock"][0]) else "ShockMount_B"
    ]
    other = bpy.data.objects[
        "ShockMount_B" if parent.name.endswith("A") else "ShockMount_A"
    ]
    gold_mat = material("Kashima", (0.48, 0.248, 0.058), 0.21, 0.74)
    accent = material("Rebound red", (0.61, 0.014, 0.018), 0.26, 0.58)
    adjust = (
        material("Compression blue", (0.015, 0.176, 0.45), 0.23, 0.71)
        if blue
        else b.dark
    )
    deep = material("Shock hard anodising", (0.006, 0.006, 0.008), 0.26, 0.52)
    ink = material("Suspension screen print", (0.50, 0.48, 0.455), 0.38, 0.2)
    piston = gold_mat if gold else b.black
    sleeve(
        other,
        "Damper rod",
        end,
        -d,
        [(7, 12), (13, 14), (20, 11), (n - 30, 11)],
        piston,
    )
    ring_at(other, "Rod end nut", end, -d, 14, 8, b.dark)
    cylinder = n - travel - 15
    r = diameter / 2
    can = sleeve(
        parent,
        "Shock barrel",
        start,
        d,
        [
            (9, 13),
            (19, r * 0.75),
            (23, r),
            (30, r),
            (35, r - 0.75),
            (cylinder - 12, r - 0.75),
            (cylinder - 6, r),
            (cylinder, r * 0.91),
        ],
        gold_mat if num == 26 else deep,
        40,
    )
    if not coil:
        for t in [24, 31, cylinder - 13, cylinder - 5]:
            ring_at(
                parent, "Reservoir band", start + d * t * 0.001, d, r + 1.7, 3, b.black
            )
        ring_at(
            other,
            "Travel indicator",
            start + d * (cylinder + 6) * 0.001,
            d,
            12.6,
            2,
            accent,
        )
        if label:
            loc = start + d * (cylinder * 0.5 + 0.010 * 1000) * 0.001
            small_type(
                parent,
                can,
                label,
                loc + Y * 0.017,
                loc - Y * 0.017,
                0.012,
                gold_mat if lower_can else ink,
                0.08,
            )
        valve = start + d * 0.043 + fwd * 0.017
        sleeve(
            parent,
            "Schrader valve",
            valve,
            fwd,
            [(0, 4), (9, 4), (10, 5), (18, 5)],
            b.dark,
            12,
        )
    else:
        ring_at(parent, "Adjustable spring retainer", start + d * 0.032, d, 25, 6, deep)
        for j in range(4):
            ring_at(
                parent,
                "Preload thread",
                start + d * (0.022 + 0.0025 * j),
                d,
                20,
                1.6,
                b.dark,
            )
    crown = end if lower_can else start
    down = -d if lower_can else d
    mount = other if lower_can else parent
    if offset:
        joint = crown + fwd * offset * 0.001 + down * 0.016
        rod("Reservoir transfer", crown + down * 0.013, joint, 0.012, deep, mount, 24)
        sleeve(
            mount,
            "Piggyback vessel",
            joint,
            down,
            [
                (-12, 12),
                (-5, 15),
                (6, 15),
                (13, 17),
                (res_length - 8, 17),
                (res_length - 4, 16),
                (res_length, 13),
            ],
            deep,
            32,
        )
        ring_at(
            mount, "End plug", joint + down * (res_length * 0.001), down, 10, 3, b.dark
        )
        ring_at(mount, "Compression lock", joint, -down, 11, 18, adjust, 16)
        ring_at(mount, "Compression index", joint - X * 0.015, -X, 8, 4, adjust, 14)
        for j in range(3):
            ring_at(
                mount,
                "Reservoir knurl",
                joint + down * (0.007 + 0.0025 * j),
                down,
                16,
                1.6,
                b.dark,
            )
    ring_at(mount, "Rebound wheel", crown + down * 0.012, -fwd, 7, 23, accent, 16)


def cover(b, path, offset, ribs=0, parent=None, mat=None):
    parent = parent or b.swing
    body = b.profile(parent, "Moulded protector", path, mat or b.rubber, offset)
    if ribs:
        a, c = (
            b.pt(x, z, offset) + Z * h * 0.0004 for x, z, _, h in (path[0], path[-1])
        )
        for i in range(ribs):
            p = a.lerp(c, (i + 0.5) / ribs)
            box("Raised impact rib", p, (0.013, 0.008, 0.005), b.rubber, parent, 0.002)
    return body


# Drive-side block letter outlines, normalised to each brand's nominal cap height.
# Split the counters so the metal beneath the stroke stays visible.
PIVOT = [
    [(0, 0), (0.19, 0), (0.19, 1), (0, 1)],
    [(0.19, 1), (0.68, 1), (0.68, 0.81), (0.19, 0.81)],
    [(0.19, 0.55), (0.68, 0.55), (0.62, 0.35), (0.19, 0.35)],
    [(0.5, 0.55), (0.68, 0.55), (0.68, 0.81), (0.5, 0.81)],
    [(0.76, 0), (0.96, 0), (0.96, 1), (0.76, 1)],
    [(1.05, 1), (1.05, 0.25), (1.27, 0), (1.43, 0.14), (1.26, 0.31), (1.26, 1)],
    [
        (1.27, 0),
        (1.56, 0),
        (1.78, 0.25),
        (1.78, 1),
        (1.58, 1),
        (1.58, 0.31),
        (1.43, 0.14),
    ],
    [(1.87, 0), (2.54, 0), (2.54, 0.19), (1.87, 0.19)],
    [(1.87, 0.81), (2.54, 0.81), (2.54, 1), (1.87, 1)],
    [(1.87, 0.19), (2.06, 0.19), (2.06, 0.81), (1.87, 0.81)],
    [(2.35, 0.19), (2.54, 0.19), (2.54, 0.81), (2.35, 0.81)],
    [
        (2.62, 1),
        (3.36, 1),
        (3.36, 0.81),
        (3.09, 0.81),
        (3.09, 0),
        (2.89, 0),
        (2.89, 0.81),
        (2.62, 0.81),
    ],
]
TREK = [
    [
        (0, 1),
        (0.96, 1),
        (0.96, 0.78),
        (0.64, 0.78),
        (0.64, 0),
        (0.29, 0),
        (0.29, 0.78),
        (0, 0.78),
    ],
    [(1.02, 0), (1.36, 0), (1.36, 1), (1.02, 1)],
    [(1.36, 1), (1.95, 1), (1.95, 0.8), (1.36, 0.8)],
    [(1.63, 0.8), (1.95, 0.8), (1.95, 0.61), (1.63, 0.61)],
    [(1.36, 0.61), (1.95, 0.61), (1.95, 0.4), (1.36, 0.4)],
    [(1.36, 0.4), (1.73, 0.4), (2.03, 0), (1.58, 0)],
    [(2.07, 0), (2.4, 0), (2.4, 1), (2.07, 1)],
    [(2.4, 0), (3.04, 0), (3.04, 0.2), (2.4, 0.2)],
    [(2.4, 0.4), (3, 0.4), (3, 0.60), (2.4, 0.60)],
    [(2.4, 0.80), (3.04, 0.80), (3.04, 1), (2.4, 1)],
    [(3.14, 0), (3.45, 0), (3.45, 1), (3.14, 1)],
    [(3.45, 0.39), (3.75, 0), (4.17, 0), (3.72, 0.52), (3.45, 0.52)],
    [(3.45, 0.52), (3.72, 0.52), (4.11, 1), (3.75, 1), (3.45, 0.65)],
]


def graphic(b, start, stop, height):
    """Position the hand-drawn drive-side mark along the curved down tube."""
    import bmesh

    logo = PIVOT if b.s["brand"] == "PIVOT" else TREK
    panel = b.s.get("brandPanel")
    body = bpy.data.objects[panel or "Front triangle"]
    path = (
        next(q["path"] for q in b.s["extra"] if q["name"] == panel)
        if panel
        else b.s["down"]
    )
    center = [b.pt(*row[:2]) for row in path]
    segments = [(a, c, (c - a).length) for a, c in itertools.pairwise(center)]
    span = sum(seg[2] for seg in segments)
    width = max(u for poly in logo for u, v in poly) + 0.20
    tree = BVHTree.FromPolygons(
        [v.co for v in body.data.vertices], [p.vertices[:] for p in body.data.polygons]
    )
    bm = bmesh.new()
    for poly in logo:
        bm.faces.new(
            [
                bm.verts.new(
                    (
                        (u + 0.2 * v) / width * span * (stop - start),
                        (v - 0.5) * height * 0.001,
                        0,
                    )
                )
                for u, v in poly
            ]
        )
    bmesh.ops.triangulate(bm, faces=list(bm.faces))
    bmesh.ops.subdivide_edges(
        bm, edges=list(bm.edges), cuts=max(3, int(height / 6)), use_grid_fill=True
    )
    for v in bm.verts:
        at = span * start + v.co.x
        for a, c, length in segments:
            if at <= length:
                p = a.lerp(c, at / length) + (c - a).cross(X).normalized() * v.co.y
                hit = tree.ray_cast(p - X * 0.2, X, 0.2)[0]
                if hit is None:
                    bm.free()
                    return False
                v.co = hit - X * 0.0007
                break
            at -= length
    bm.normal_update()
    for f in bm.faces:
        if f.normal.x > 0:
            f.normal_flip()
    name = "Print " + b.s["brand"]
    mat = bpy.data.objects[name].data.materials[0]
    remove_parts(name)
    mark = mesh(name, [], [], mat, b.root, False)
    bm.to_mesh(mark.data)
    bm.free()
    return True


def fitting(b, x, z, offset):
    box(
        "Cable port", b.pt(x, z, offset), (0.004, 0.013, 0.008), b.rubber, b.root, 0.003
    )
    ring_at(b.root, "Housing ferrule", b.pt(x, z, offset), -X, 4, 7, b.dark, 12)


def firebird(b):
    damper(b, 16, True, 72, 53, "FOX", 40, 37, gold=True, blue=True)
    rocker(
        b,
        b.black,
        16,
        [
            [(452, 621, 19), (497, 608, 13), (532, 593, 22)],
            [(452, 621, 23), (480, 593, 13), (477, 560, 25)],
            [(477, 560, 30), (503, 576, 22), (532, 593, 23)],
        ],
        b.s["link"][:3],
    )
    remove_parts("Protector")
    cover(
        b,
        [
            (109, 367, 31, 22),
            (189, 374, 33, 25),
            (306, 369, 29, 26),
            (366, 374, 29, 25),
        ],
        61,
        8,
    )
    b.profile(
        b.root,
        "Firebird cradle",
        [(492, 376, 65, 38), (555, 379, 64, 46), (602, 397, 63, 33)],
        b.paint,
    )
    b.profile(
        b.root,
        "Firebird skid",
        [
            (426, 316, 61, 10),
            (545, 325, 60, 10),
            (601, 347, 61, 12),
            (697, 504, 60, 11),
        ],
        b.black,
    )
    for i in (0, 1):
        ring_at(
            b.root,
            "Bottle insert",
            b.pt(671 + 31 * i, 582 + 56 * i),
            Vector((0, 0.87, 0.49)),
            5.5,
            8,
            b.dark,
        )
    fitting(b, 895, 877, 31)


def phoenix(b):
    damper(b, 17, True, 75, 57, "FOX", 41, 38, gold=True, blue=True)
    rocker(
        b,
        b.black,
        16,
        [
            [(419, 642, 18), (450, 638, 14), (475, 621, 24)],
            [(419, 642, 20), (430, 610, 13), (434, 585, 18)],
            [(434, 585, 26), (456, 605, 20), (475, 621, 22)],
        ],
        b.s["link"],
    )
    # Twin-chain idler shroud with an open inspection window.
    for row in [
        [
            (357, 504, 12, 16),
            (407, 503, 12, 19),
            (445, 477, 12, 26),
            (465, 424, 13, 22),
        ],
        [(363, 497, 11, 17), (377, 454, 11, 23), (463, 426, 11, 18)],
        [(401, 469, 10, 10), (443, 453, 10, 11)],
        [(396, 453, 11, 11), (424, 487, 10, 10)],
    ]:
        b.profile(b.swing, "Phoenix idler cage", row, b.black, 84)
    hexcap(b.swing, b.pt(383, 483, 86), -X, 10, b.black, b.dark)
    cover(b, [(93, 383, 27, 21), (274, 425, 31, 30), (355, 449, 28, 29)], 62, 8)
    b.profile(
        b.root,
        "Phoenix carbon guard",
        [
            (439, 318, 67, 15),
            (566, 350, 58, 16),
            (620, 394, 55, 14),
            (714, 527, 52, 13),
        ],
        b.black,
    )
    fitting(b, 913, 885, 32)


def slayer(b):
    damper(b, 18, False, 76, 36, None, 56, 65)
    rocker(
        b,
        b.black,
        16,
        [
            [(464, 577, 29), (462, 653, 13), (441, 705, 19)],
            [(464, 577, 28), (501, 592, 33), (512, 618, 31)],
            [(512, 618, 24), (486, 666, 12), (441, 705, 20)],
        ],
        b.s["link"][:3],
    )
    for side in (-1, 1):
        b.profile(
            b.swing,
            "Horst dropout",
            [(0, 356, 24, 54), (38, 351, 25, 52), (68, 340, 29, 32)],
            b.tail,
            side * 76,
        )
        hexcap(b.swing, b.pt(66, 341, 87 * side), -X * side, 11, b.black, b.dark)
    cover(b, [(99, 356, 25, 10), (280, 366, 27, 12), (339, 372, 23, 12)], 61)
    b.profile(
        b.root,
        "Slayer skid",
        [
            (436, 319, 56, 15),
            (528, 338, 58, 13),
            (596, 375, 58, 14),
            (721, 559, 52, 10),
        ],
        b.rubber,
    )
    fitting(b, 893, 880, 33)


def refine(bike):
    n = int(bike.root.name[-2:])
    if n != 18:
        start, stop, h = {
            16: (0.34, 0.83, 49),
            17: (0.35, 0.86, 47),
            19: (0.27, 0.85, 56),
            20: (0.27, 0.85, 50),
            21: (0.315, 0.505, 22),
            22: (0.310, 0.50, 22),
            23: (0.40, 0.87, 24),
            24: (0.26, 0.86, 47),
            25: (0.314, 0.50, 22),
            26: (0.313, 0.50, 22),
            27: (0.32, 0.51, 22),
            28: (0.155, 0.855, 22),
        }[n]
        for factor in [1, 0.91, 0.79, 0.62]:
            if graphic(bike, start, stop, h * factor):
                break
        else:
            raise ValueError("Could not place frame graphic")
    if n == 16:
        firebird(bike)
    elif n == 17:
        phoenix(bike)
    elif n == 18:
        slayer(bike)
    else:
        trek(bike, n)


def session(b, n):
    damper(b, n, False, 72.5, 32, None, 45 if n == 19 else 48, 79)
    a, c, d = b.s["link"][:3]
    rocker(
        b,
        b.paint,
        17,
        [
            [(*a, 25), (451, 658, 17), (*d, 32)],
            [(*a, 20), (442, 631, 12), (*c, 35)],
            [(*c, 30), (526, 650, 32), (*d, 31)],
            [(444, 634, 10), (451, 657, 10)],
        ],
        [a, c, d],
    )
    remove_parts("ChainShield", "Guard")
    if n == 19:
        cover(
            b,
            [
                (96, 383, 30, 39),
                (212, 403, 34, 47),
                (309, 421, 29, 47),
                (334, 432, 29, 46),
            ],
            60,
            7,
        )
        b.profile(
            b.root,
            "Session shuttle",
            [
                (454, 322, 65, 14),
                (541, 353, 58, 15),
                (634, 409, 56, 12),
                (735, 570, 55, 8),
            ],
            b.black,
        )
        fitting(b, 891, 899, 32)
    else:
        cover(
            b,
            [
                (84, 380, 32, 34),
                (191, 398, 33, 38),
                (304, 415, 29, 50),
                (322, 418, 30, 43),
            ],
            60,
            8,
        )
        b.profile(
            b.root,
            "Session skid",
            [
                (450, 324, 68, 13),
                (555, 362, 62, 13),
                (627, 411, 55, 15),
                (743, 591, 50, 9),
            ],
            b.black,
        )
        fitting(b, 899, 897, 32)
    # Thin welded gusset retaining the open face visible beside the saddle clamp.
    link = bpy.data.objects["Rocker"]
    for sign in [-1, 1]:
        b.profile(
            link,
            "Forged cheek",
            [(447, 646, 5, 18), (490, 653, 6, 37), (540, 672, 7, 25)],
            b.paint,
            sign * 52,
        )
    hose(
        "Rear hydraulic line",
        [
            b.pt(390, 482, -47),
            b.pt(433, 613, -48),
            b.pt(458, 699, -37),
            b.pt(542, 713, -25),
            b.pt(636, 790, -15),
        ],
        0.003,
        b.rubber,
        b.root,
    )


def slash(b, n):
    a, c, d = b.s["link"][:3]
    rocker(
        b,
        b.paint if n == 23 else b.black,
        16,
        [
            [(*a, 16), (458, 666, 12), (*d, 20)],
            [(*a, 24), (435, 625, 19), (*c, 22)],
            [(*c, 25), (495, 644, 19), (*d, 26)],
        ],
        [a, c, d],
    )
    if n == 22:
        damper(b, n, True, 81, 49, "VIVID", 46, 68, blue=True)
    else:
        damper(b, n, False, 86, 46, "FOX", 53, 81)
    # Rear hugger follows the top of the tyre and stops before the seat mast.
    radius = b.s["radii"][1]
    hugger = []
    for i in range(10):
        theta = math.radians(28 + i * 2.5)
        r = radius + 14 + i * 1.1
        hugger.append(
            [math.cos(theta) * r, radius + math.sin(theta) * r, 74 - i * 2, 5]
        )
    b.profile(b.swing, "Slash hugger", hugger, b.rubber)
    for side in (-1, 1):
        rod(
            "Hugger bracket",
            b.pt(*hugger[2][:2], 28 * side),
            b.pt(320, 575, 51 * side),
            0.006,
            b.black,
            b.swing,
        )
    if n == 21:
        cover(
            b,
            [
                (85, 386, 35, 39),
                (199, 417, 39, 48),
                (324, 448, 36, 52),
                (388, 469, 35, 46),
            ],
            64,
            9,
        )
        b.profile(
            b.root,
            "Rail hatch",
            [(619, 418, 54, 15), (674, 491, 57, 16), (785, 715, 48, 12)],
            b.rubber,
        )
        fitting(b, 923, 917, 30)
    elif n == 22:
        cover(
            b,
            [
                (106, 396, 32, 16),
                (246, 439, 37, 17),
                (358, 466, 34, 17),
                (388, 472, 34, 19),
            ],
            62,
            8,
        )
        b.profile(
            b.root,
            "ZEB shuttle guard",
            [(580, 383, 46, 13), (642, 448, 52, 17), (744, 624, 42, 12)],
            b.rubber,
        )
        fitting(b, 914, 907, 31)
    else:
        cover(
            b,
            [
                (113, 396, 33, 14),
                (203, 414, 36, 13),
                (349, 450, 34, 19),
                (386, 463, 34, 19),
            ],
            62,
            7,
        )
        b.profile(
            b.root,
            "Slash motor bash plate",
            [
                (414, 306, 63, 24),
                (510, 303, 81, 27),
                (580, 342, 80, 28),
                (622, 412, 52, 21),
            ],
            b.rubber,
        )
        fitting(b, 923, 898, 36)
        # Extend the battery silhouette past the lower split into the motor.
        b.profile(
            b.root,
            "Slash lower interlock",
            [(417, 348, 109, 123), (476, 360, 117, 125), (535, 375, 115, 118)],
            bpy.data.materials["Battery"],
        )
    # Outer guide plate; no simulated chain tension.
    q = b.pt(*b.s["idler"], 83)
    hexcap(b.root, q, -X, 14, b.dark, b.steel)
    ring_at(b.root, "Guide roller", q + X * 0.027, -X, 29, 28, b.black)
    b.profile(
        b.root,
        "Guide arm",
        [
            (b.s["idler"][0], b.s["idler"][1], 9, 23),
            (425, 437, 10, 17),
            (426, 403, 9, 19),
        ],
        b.dark,
        79,
    )


def remedy(b):
    damper(b, 24, False, 76, 44, "DELUXE", 48, 69)
    a, c, d = b.s["link"][:3]
    rocker(
        b,
        b.paint,
        16,
        [
            [(*a, 21), (457, 652, 15), (*d, 18)],
            [(*a, 23), (432, 628, 24), (*c, 34)],
            [(*c, 31), (492, 640, 24), (*d, 31)],
        ],
        [a, c, d],
    )
    for side in (-1, 1):
        b.profile(
            bpy.data.objects["Rocker"],
            "Remedy inset",
            [(398, 629, 4, 16), (462, 634, 5, 30), (474, 646, 4, 20)],
            b.dark,
            53 * side,
        )
    cover(b, [(99, 364, 31, 32), (195, 361, 30, 36), (320, 359, 32, 40)], 64, 7)
    for j in range(2):
        hose(
            "BB hose",
            [
                b.pt(384, 383 + j * 15, -42),
                b.pt(428, 412 + j * 14, -55),
                b.pt(492, 451 + j * 15, -37),
                b.pt(607, 489 + j * 12, -13),
            ],
            0.003,
            b.rubber,
            b.root,
        )
    fitting(b, 870, 847, 30)


def fuel(b, n):
    a, c, d = b.s["link"][:3]
    rocker(
        b,
        b.paint if n == 28 else b.black,
        16,
        [
            [(*a, 21), ((a[0] + d[0]) / 2, (a[1] + d[1]) / 2 + 7, 13), (*d, 19)],
            [(*a, 21), ((a[0] + c[0]) / 2, (a[1] + c[1]) / 2, 11), (*c, 24)],
            [(*c, 24), ((d[0] + c[0]) / 2, (c[1] + d[1]) / 2, 15), (*d, 23)],
        ],
        [a, c, d],
    )
    if n == 28:
        damper(b, n, False, 59, 42, "SID", 0, 0)
        face = b.pt(*b.s["saddle"]) + Y * 0.042 - Z * 0.060
        box(
            "Dropper battery",
            face,
            (0.018, 0.022, 0.016),
            b.black,
            bpy.data.objects["SeatpostAxis"],
            0.006,
        )
        ring_at(
            b.root,
            "Polished post collar",
            b.seat,
            (b.pt(*b.s["saddle"]) - b.seat).normalized(),
            18,
            21,
            b.steel,
        )
        cover(b, [(79, 385, 28, 10), (204, 382, 29, 11), (353, 382, 28, 13)], 63, 8)
        fitting(b, 901, 882, 32)
        return
    if n == 25:
        damper(b, n, False, 65, 45, "RS", 42, 64, blue=True)
        fitting(b, 891, 884, 32)
        b.profile(
            b.root,
            "EX carbon skid",
            [(441, 307, 46, 8), (558, 363, 63, 10), (623, 412, 51, 8)],
            b.rubber,
        )
    elif n == 26:
        damper(b, n, False, 66, 45, "FOX", 45, 73, gold=True, blue=True)
        fitting(b, 885, 882, 32)
        b.profile(
            b.root,
            "MX carbon skid",
            [(444, 316, 50, 9), (546, 358, 62, 12), (630, 422, 56, 9)],
            b.rubber,
        )
        b.profile(
            b.root,
            "MX matte seat finish",
            [
                (458, 494, 57, 50),
                (449, 570, 52, 52),
                (416, 646, 50, 47),
                (380, 731, 43, 42),
            ],
            b.black,
        )
    else:
        damper(b, n, False, 72, 32, None, 36, 27, blue=True)
        b.profile(
            b.root,
            "LX cradle guard",
            [
                (448, 315, 60, 14),
                (570, 346, 66, 13),
                (633, 378, 60, 14),
                (687, 451, 65, 10),
            ],
            b.rubber,
        )
        fitting(b, 905, 894, 32)
    remove_parts("Protector")
    h = b.s["radii"][1]
    cover(
        b,
        [
            (78, h + 12, 28, 12),
            (141, h + 14, 31, 14),
            (313, h + 10, 33, 16),
            (361, h + 10, 27, 15),
        ],
        62,
        11,
    )
    for x in (112, 275):
        b.profile(
            b.swing,
            "Protection return",
            [(x, h + 14, 9, 18), (x + 14, h - 18, 9, 13)],
            b.rubber,
            74,
        )
    b.profile(
        b.swing,
        "Protection lip",
        [(126, h - 18, 9, 8), (288, h - 19, 9, 8)],
        b.rubber,
        74,
    )
    for x in [b.s["shock"][0][0]]:
        hexcap(b.root, b.pt(x, b.s["shock"][0][1], 35), -X, 7, b.black, b.dark)


def trek(b, n):
    if n <= 20:
        session(b, n)
    elif n <= 23:
        slash(b, n)
    elif n == 24:
        remedy(b)
    else:
        fuel(b, n)
