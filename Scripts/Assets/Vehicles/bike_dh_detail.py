"""Drive-side details measured against the selected downhill builds.

All frame landmarks in mm relative to the rear contact patch. Applied before
pivots move to local space. Letterforms and cast parts are visual estimates.
"""

import math
import random

import bpy
from bike01 import mesh, rod, sweep
from bike01_rebuild import X, Y, Z, hose, sleeve
from bike_series import finish, print_mark
from mathutils import Vector
from mathutils.bvhtree import BVHTree


def _drop(name):
    obj = bpy.data.objects.get(name)
    if obj is not None:
        bpy.data.objects.remove(obj, do_unlink=True)


def _spot(parent, p, mat, radius=7):
    # Recessed dark center of a retaining screw.
    sleeve(
        parent,
        "Socket collar",
        p,
        -X,
        [(-4, radius), (0, radius), (1, radius * 0.83)],
        mat,
        24,
    )
    sleeve(
        parent,
        "Socket",
        p,
        -X,
        [(1, radius * 0.48), (1.2, radius * 0.48)],
        bpy.data.materials["Satin carbon"],
        6,
    )


def _reservoir(b, high, tip, *, dial="#2079ac", label="FOX", end=False):
    # The reservoir is offset from the shock in side view, not displaced laterally.
    a = b.pt(*high)
    z = b.pt(*tip)
    axis = (z - a).normalized()
    n = (z - a).length * 1000
    shock = b.pt(*b.s["shock"][0 if end else 1])
    parent = bpy.data.objects["ShockMount_A" if end else "ShockMount_B"]
    anodised = finish("Compression dial", dial, 0.22, 0.69)
    neck = a + axis * 0.008
    sweep(
        "Piggyback bridge",
        [(shock, 0.015, 0.014), (neck, 0.014, 0.012)],
        b.dark,
        parent,
        20,
        0.55,
    )
    can = sleeve(
        parent,
        "Piggyback",
        a,
        axis,
        [(0, 10), (4, 15), (11, 15), (13, 14), (n - 8, 14), (n - 4, 15), (n, 11)],
        b.black,
    )
    sleeve(parent, "End plug", z, axis, [(-1, 9), (2, 9), (3, 6)], b.dark)
    sleeve(
        parent, "Damper control", a, -axis, [(-3, 12), (8, 12), (9, 10)], anodised, 16
    )
    _spot(parent, neck - X * 0.016, anodised, 10)
    if label:
        ink = finish("Can lettering", "#e0bd7d", 0.33, 0.48)
        up = axis.cross(X)
        print_mark(
            parent,
            can,
            label,
            0.032,
            0.010,
            lambda t, h: a.lerp(z, 0.3 + 0.46 * t) + up * h,
            ink,
        )


def _mudguard(b, name, start, stop, rear=False, clearance=14, depth=16):
    """Thin arched shell. The rolled shoulders extend below the centre strip."""
    node, hub = (b.swing, b.rear) if rear else (b.lower, b.front)
    pts, faces = [], []
    for i in range(33):
        t = i / 32
        theta = math.radians(start + t * (stop - start))
        v = Y * math.sin(theta) + Z * math.cos(theta)
        width = 0.043 * (0.62 + 0.38 * min(1, t * 13, (1 - t) * 11))
        for j in range(13):
            x = j / 6 - 1
            pts.append(
                hub
                + X * x * width
                + v * (hub.z + (clearance + 4 * t - depth * x * x) * 0.001)
            )
            if i and j:
                k = len(pts) - 1
                faces.append((k - 14, k - 13, k, k - 1))
    shell = mesh(name, pts, faces, b.rubber, node)
    shell.modifiers.new("Molded wall", "SOLIDIFY").thickness = 0.003
    m = shell.modifiers.new("Lip", "BEVEL")
    m.width, m.segments = 0.001, 2


def _rim(b, label, length, *, top=None):
    for hub, node in [(b.front, bpy.data.objects["FrontAxle"]), (b.rear, b.rear_node)]:
        rim = next(c for c in node.children if c.name.startswith("Double-wall"))
        r = (
            min(
                (0.311, 0.292, 0.2795),
                key=lambda n: abs(hub.z - n - b.s["tire"] * 0.001),
            )
            - 0.005
        )
        for theta, txt in ((0, top or label), (math.pi, label)):

            def arc(t, h, theta=theta, r=r, hub=hub):
                angle = theta + (0.5 - t) * length / r
                return hub + (Y * math.sin(angle) + Z * math.cos(angle)) * (r + h)

            print_mark(node, rim, txt, length, 0.010, arc, b.steel)


def _mark(b, surface, text, start, stop, height, ink, parent=None):
    a, z = b.pt(*start), b.pt(*stop)
    up = (z - a).cross(X).normalized()
    return print_mark(
        parent or b.root,
        bpy.data.objects[surface],
        text,
        (z - a).length,
        height * 0.001,
        lambda t, h: a.lerp(z, t) + up * h,
        ink,
    )


def _stripes(parent, surface, name, mat, polygons):
    """Project small drive-side ink patches from the side, preserving folds."""
    tree = BVHTree.FromPolygons(
        [v.co for v in surface.data.vertices],
        [p.vertices[:] for p in surface.data.polygons],
    )
    vs, fs = [], []
    for poly in polygons:
        points = []
        for q in poly:
            hit = tree.ray_cast(q - X * 0.25, X, 0.25)[0]
            if hit is None:
                break
            points.append(hit - X * 0.00046)
        else:
            if (points[1] - points[0]).cross(points[2] - points[1]).x > 0:
                points.reverse()
            fs.append(tuple(range(len(vs), len(vs) + len(points))))
            vs.extend(points)
    if fs:
        mesh(name, vs, fs, mat, parent, False)


def _supreme(b):
    root = b.root
    _mudguard(b, "Supreme fork guard", 9, 59, clearance=20, depth=21)
    for sign in (-1, 1):
        q = b.front + Y * 0.161 + Z * 0.366 + X * (sign * 0.04)
        rod(
            "Mudguard tab",
            q,
            q + X * (sign * 0.027) - Z * 0.025,
            0.007,
            b.black,
            b.lower,
        )
    _reservoir(b, (584, 576), (598, 497))
    _rim(b, "DT SWISS", 0.096, top="FR 571")
    # Match the 2026 widely tracked marks individually, not one stretched word.
    _drop("Print COMMENCAL")
    ink = bpy.data.materials["Frame print"]
    for i, c in enumerate("COMMENCAL"):
        t = i / 8
        a = Vector((682, 484)).lerp(Vector((884, 820)), t)
        if not _mark(
            b, "Front triangle", c, a - Vector((6, 10)), a + Vector((6, 10)), 21, ink
        ):
            raise ValueError("Supreme decal outside frame")
    _mark(
        b,
        "Seatpost",
        "RIDE ALPHA",
        (385, 822),
        (402, 767),
        7,
        b.steel,
        bpy.data.objects["SeatpostAxis"],
    )
    b.profile(root, "Cable port", [(923, 886, 9, 9), (939, 906, 9, 9)], b.black, 31)
    # Separate the lower idler guard and its machined support from the upright.
    b.profile(
        root,
        "Idler spider",
        [(382, 446, 10, 31), (411, 426, 11, 40), (439, 385, 12, 41)],
        b.dark,
        42,
    )
    b.profile(
        root,
        "Guide cap",
        [(338, 463, 12, 8), (368, 489, 12, 12), (388, 488, 12, 12), (398, 473, 12, 8)],
        b.black,
        61,
    )
    _spot(root, b.pt(383, 446, 72), b.steel, 10)
    for j in range(5):
        angle = j * math.tau / 5
        _spot(
            root,
            b.pt(383 + 21 * math.cos(angle), 446 + 21 * math.sin(angle), 64),
            b.dark,
            4,
        )
    b.profile(
        b.swing,
        "Rear pad",
        [
            (61, 366, 18, 8),
            (110, 358, 20, 14),
            (128, 347, 22, 23),
            (186, 347, 22, 24),
            (225, 362, 20, 10),
            (323, 364, 20, 9),
        ],
        b.rubber,
        63,
    )
    for x in range(91, 307, 35):
        b.profile(b.swing, "Rib", [(x, 367, 22, 8), (x + 19, 367, 22, 7)], b.rubber, 62)
    for x, z in [(50, 355), (412, 352), (441, 433), (457, 492)]:
        _spot(
            b.swing if x < 420 else root,
            b.pt(x, z, 84 if x < 60 else 58),
            b.dark,
            10 if x < 420 else 6,
        )
    b.profile(
        root,
        "Bash skid",
        [(346, 328, 22, 10), (388, 303, 20, 24), (409, 321, 25, 16)],
        b.black,
        56,
    )
    b.profile(root, "Guide stay", [(379, 308, 15, 15), (420, 348, 15, 18)], b.dark, 45)
    b.profile(
        b.swing, "Rear splash lip", [(432, 592, 49, 7), (425, 631, 39, 5)], b.rubber
    )
    b.profile(root, "Exit boot", [(431, 522, 14, 12), (441, 551, 16, 17)], b.rubber, 41)
    hose(
        "Supreme brake routing",
        [
            b.pt(430, 523, -46),
            b.pt(326, 482, -56),
            b.pt(161, 426, -64),
            b.pt(48, 510, -70),
            b.pt(9, 483, -70),
            b.pt(2, 433, -73),
        ],
        0.0024,
        b.rubber,
        root,
    )


def refine(b):
    functions = {
        3: _supreme,
        4: _session,
        5: _sender,
        6: _summum,
        7: _rallon,
        8: _gambler,
        9: _torrent,
        10: _glory,
        11: _legend,
        12: _jekyll,
        13: _wilson,
        14: _m1,
        15: _process,
    }
    fn = functions.get(int(b.root.name[-2:]))
    if fn:
        fn(b)


def _patch(b, surface, name, start, stop, width, ink, parent=None):
    a, z = b.pt(*start), b.pt(*stop)
    span = (z - a).cross(X).normalized() * width * 0.0005
    patches = []
    for i in range(32):
        p = a.lerp(z, i / 32)
        q = a.lerp(z, (i + 1) / 32)
        for j in range(12):
            l = span * (j / 6 - 1)
            h = span * ((j + 1) / 6 - 1)
            patches.append((p + l, p + h, q + h, q + l))
    _stripes(parent or b.root, bpy.data.objects[surface], name, ink, patches)


def _fleck(b, name, ink, factor, seed, parent=None):
    """Place clusters in the projected surface area, not in UV space."""
    rng = random.Random(seed)
    obj = bpy.data.objects[name]
    faces = [f for f in obj.data.polygons if f.normal.x < -0.25]
    polys = []
    for f in rng.choices(faces, weights=[f.area for f in faces], k=factor):
        p = f.center.copy()
        p.x = 0
        for _ in range(6):
            step = rng.uniform(0.002, 0.011)
            d = (
                Y * rng.uniform(-1, 0.7) + Z * rng.uniform(-1, 0.95)
            ).normalized() * step
            w = X.cross(d) * rng.uniform(0.11, 0.43)
            polys.append((p - w, p + w, p + d + w * 0.35, p + d - w * 0.1))
            p += d
    _stripes(parent or b.root, obj, "Paint flecks", ink, polys)


def _side_text(
    node, center, theta, radius, length, text, height, ink, kind="Double-wall"
):
    surface = next(c for c in node.children if c.name.startswith(kind))

    def arc(t, h):
        angle = theta + (0.5 - t) * length / radius
        return center + (Y * math.sin(angle) + Z * math.cos(angle)) * (radius + h)

    print_mark(node, surface, text, length, height, arc, ink)


def _session(b):
    _reservoir(b, (598, 651), (583, 572))
    black = bpy.data.materials["Frame print"]
    _mark(b, "Front triangle", "TREK FACTORY RACING", (630, 809), (807, 916), 13, black)
    # Debris-dipped finish concentrated at both ends of each tube.
    for i, name in enumerate(["Front triangle", "stay.001", "chainstay.001"]):
        _fleck(b, name, black, 260 if not i else 75, 61 + i, b.swing if i else b.root)
    for node, hub in ((b.rear_node, b.rear), (bpy.data.objects["FrontAxle"], b.front)):
        for theta in (math.pi * 0.5, -math.pi * 0.5):
            _side_text(node, hub, theta, 0.306, 0.392, "BONTRAGER", 0.013, b.steel)
    _rim(b, "LINE 30", 0.086)
    for sign in (-1, 1):
        b.profile(
            b.root,
            "Cast seat gusset",
            [
                (435, 778, 19, 30),
                (478, 740, 25, 65),
                (520, 728, 22, 52),
                (595, 778, 21, 24),
            ],
            b.paint,
            sign * 10,
        )
        b.profile(
            b.root,
            "Shock arch",
            [(494, 414, 14, 35), (528, 414, 19, 31), (565, 419, 18, 23)],
            b.paint,
            sign * 27,
        )
    b.profile(
        b.swing,
        "Session chain damping",
        [(60, 392, 19, 13), (264, 443, 24, 16), (335, 455, 23, 13), (407, 487, 20, 17)],
        b.rubber,
        66,
    )
    b.profile(
        b.root,
        "Pulley guide",
        [(364, 484, 14, 9), (430, 511, 20, 9), (438, 502, 20, 9)],
        b.black,
        63,
    )
    _spot(b.root, b.pt(411, 464, 76), b.dark, 11)
    b.profile(
        b.root,
        "Frame guard",
        [(682, 483, 46, 9), (803, 687, 54, 9), (871, 797, 46, 8)],
        b.black,
    )
    hose(
        "Session external loop",
        [
            b.pt(392, 470, 42),
            b.pt(421, 533, 32),
            b.pt(450, 637, 31),
            b.pt(461, 705, 31),
        ],
        0.0023,
        b.black,
        b.root,
    )


def _sender(b):
    _rim(b, "DT SWISS", 0.122, top="EX 1501")
    _reservoir(b, (560, 660), (510, 616), dial="#282830", end=True)
    _mudguard(b, "Rear carbon mud shield", -76, -33, True, clearance=29, depth=12)
    b.profile(
        b.swing,
        "Guard bridge",
        [(327, 544, 52, 10), (348, 536, 62, 14), (391, 530, 97, 18)],
        b.black,
    )
    b.profile(
        b.swing,
        "Dorsal pad",
        [(80, 356, 18, 10), (329, 353, 19, 20), (380, 360, 24, 31)],
        b.rubber,
        65,
    )
    b.profile(
        b.swing,
        "End shield",
        [(18, 375, 21, 15), (136, 406, 23, 10), (262, 464, 27, 13)],
        b.black,
        67,
    )
    b.profile(
        b.root, "KIS bracket", [(863, 870, 10, 10), (902, 923, 15, 12)], b.black, 31
    )
    for x, z in ((863, 870), (902, 923)):
        _spot(b.root, b.pt(x, z, 38), b.dark, 4)
    for x, z in [(258, 472), (285, 485), (311, 499)]:
        _patch(
            b, "stay.001", "Sender hash", (x, z), (x + 16, z + 7), 15, b.steel, b.swing
        )
    _spot(b.root, b.pt(400, 467, 74), b.steel, 12)
    b.profile(
        b.root,
        "Bash guide",
        [(414, 287, 18, 11), (465, 285, 16, 7), (507, 333, 14, 10)],
        b.black,
        54,
    )
    b.profile(
        b.root,
        "Seat shield",
        [(347, 586, 55, 7), (395, 620, 27, 10), (442, 655, 34, 12)],
        b.rubber,
    )
    hose(
        "Sender chain guide support",
        [
            b.pt(394, 480, 38),
            b.pt(454, 503, 36),
            b.pt(511, 506, 37),
            b.pt(553, 521, 34),
        ],
        0.004,
        b.dark,
        b.root,
    )


def _summum(b):
    _reservoir(b, (573, 596), (548, 533), dial="#376695", label=None)
    _mudguard(b, "Short Fox fender", -0.08, 40, clearance=22, depth=15)
    for sign in (-1, 1):
        rod(
            "Arch clamp",
            b.front + Y * 0.156 + Z * 0.353 + X * (sign * 0.031),
            b.front + Y * 0.158 + Z * 0.313 + X * (sign * 0.067),
            0.009,
            b.black,
            b.lower,
        )
    blue = finish("Michelin blue", "#144691", 0.64, 0.02)
    yellow = finish("Michelin yellow", "#f6c812", 0.66, 0.01)
    white = finish("Michelin white", "#fefef5", 0.66, 0.01)
    for node, hub in ((b.rear_node, b.rear), (bpy.data.objects["FrontAxle"], b.front)):
        for obj in list(node.children):
            if obj.name.startswith("Print MICHELIN"):
                bpy.data.objects.remove(obj, do_unlink=True)
        surface = next(c for c in node.children if c.name.startswith("Casing"))
        for angle in (0, math.pi):

            def stripe(t, h, a=angle, v=hub):
                return v + (Y * math.sin(a + t) + Z * math.cos(a + t)) * (0.336 + h)

            for m in (yellow, blue):
                tiles = []
                for j in range(64):
                    for k in range(4):
                        u = 0.525 - j * 0.016
                        v = 0.009 - k * 0.0045
                        is_blue = j in range(3, 26) or (j >= 47 and ((k + j // 2) % 2))
                        if is_blue == (m == blue):
                            tiles.append(
                                (
                                    stripe(u, v),
                                    stripe(u - 0.016, v),
                                    stripe(u - 0.016, v - 0.0045),
                                    stripe(u, v - 0.0045),
                                )
                            )
                _stripes(node, surface, "DH racing ribbon", m, tiles)
            _side_text(
                node,
                hub,
                angle + 0.29,
                0.336,
                0.106,
                "MICHELIN",
                0.012,
                white,
                "Casing",
            )
            _side_text(
                node,
                hub,
                angle - 0.044,
                0.336,
                0.076,
                "DH 34",
                0.011,
                b.black,
                "Casing",
            )
    _rim(b, "FR 30", 0.06)
    b.profile(
        b.root,
        "Moulded downtube shield",
        [(502, 353, 60, 13), (561, 411, 57, 10), (662, 532, 47, 8)],
        b.rubber,
    )
    rocker = bpy.data.objects["Rocker"]
    b.profile(
        rocker,
        "Zero clevis",
        [(444, 625, 15, 41), (476, 587, 16, 36), (533, 611, 16, 37)],
        bpy.data.materials["BlueRocker"],
        56,
    )
    for q in ((474, 581), (525, 608)):
        _spot(rocker, b.pt(*q, 65), b.dark, 11)
    b.profile(
        b.swing,
        "Chain guide protector",
        [(95, 376, 15, 13), (281, 362, 27, 15), (379, 367, 29, 29)],
        b.rubber,
        59,
    )


def _rallon(b):
    _reservoir(b, (571, 625), (589, 589), dial="#1f6199", label=None)
    gold = finish("Air shaft", "#bc8640", 0.21, 0.69)
    seat = bpy.data.objects["ShockMount_A"]
    sleeve(
        seat,
        "Coated shaft",
        b.pt(553, 388),
        (b.pt(542, 613) - b.pt(553, 388)).normalized(),
        [(158, 11), (202, 11)],
        gold,
    )
    ink = bpy.data.materials["Frame print"]
    # The small upper type is supplemented by the main insignia on the sloping wall.
    _mark(b, "Front triangle", "ORBEA", (651, 499), (697, 577), 17, ink)
    _patch(b, "Front triangle", "Mast trim", (412, 730), (451, 606), 6, ink)
    _mark(
        b,
        "Seatpost",
        "OC",
        (379, 692 + 90),
        (384, 759),
        11,
        b.steel,
        bpy.data.objects["SeatpostAxis"],
    )
    _patch(b, "Front triangle", "Internal routing", (915, 888), (938, 906), 15, ink)
    # The graduated squares straddle the colour break on the drive-side seatstay.
    cyan = finish("Gradient turquoise", "#6fded2", 0.3, 0.18, 0.45)
    violet = finish("Gradient violet", "#83426c", 0.3, 0.18, 0.45)
    for part, color, xa, xb in (
        ("stay.001", cyan, 134, 173),
        ("UpperColor.001", violet, 174, 269),
    ):
        squares = []
        for x in range(xa, xb, 6):
            z = 356 + x * 0.478
            for k in range(-2, 3):
                size = (2.6 - abs(k) * 0.24) * (1 - 0.58 * abs(171 - x) / 100)
                squares.append(
                    [
                        b.pt(x + u * size, z + k * 4 + v * size)
                        for u, v in ((-1, -1), (-1, 1), (1, 1), (1, -1))
                    ]
                )
        _stripes(b.swing, bpy.data.objects[part], "Seatstay gradient", color, squares)
    b.profile(
        b.swing,
        "Rear rubber rail",
        [(87, 371, 16, 9), (323, 363, 27, 16), (391, 378, 17, 12)],
        b.rubber,
        64,
    )
    for j in range(8):
        b.profile(
            b.swing,
            "Raised cell",
            [(97 + j * 32, 373, 20, 10), (113 + j * 32, 373, 19, 8)],
            b.rubber,
            64,
        )
    b.profile(
        b.root,
        "Lower protector",
        [(506, 350, 53, 34), (555, 375, 70, 41), (617, 431, 48, 21)],
        b.black,
    )
    for x, z in ((415, 599), (493, 558)):
        _spot(bpy.data.objects["Rocker"], b.pt(x, z, 62), b.black, 15)


def _gambler(b):
    # The shock is enclosed, except for the side inspection ports.
    b.profile(
        b.root,
        "Internal shock enclosure",
        [
            (479, 513, 72, 58),
            (527, 488, 85, 69),
            (584, 479, 89, 74),
            (637, 466, 91, 68),
        ],
        b.paint,
    )
    b.profile(
        b.root,
        "Compression access",
        [(662, 484, 11, 24), (673, 463, 14, 28)],
        b.black,
        51,
    )
    _spot(b.root, b.pt(668, 475, 58), b.dark, 9)
    _drop("Print SCOTT")
    _patch(b, "Front triangle", "Model panel", (729, 562), (842, 814), 39, b.black)
    if _mark(b, "Front triangle", "SCOTT", (743, 590), (831, 793), 25, b.paint):
        for vertex in bpy.data.objects["Print SCOTT"].data.vertices:
            vertex.co.x -= 0.00048
    _mark(b, "chainstay.001", "SCOTT", (105, 347), (232, 341), 14, b.black, b.swing)
    _patch(b, "Front triangle", "Head badge", (852, 925), (894, 963), 23, b.black)
    salmon = finish("Mistyade strands", "#efb9cc", 0.28, 0.15, 0.45)
    _fleck(b, "Front triangle", salmon, 240, 89)
    _fleck(b, "stay.001", salmon, 70, 90, b.swing)
    for hub, node in ((b.rear, b.rear_node), (b.front, bpy.data.objects["FrontAxle"])):
        r = 0.287 if hub == b.rear else 0.306
        _side_text(node, hub, math.pi / 2, r, 0.429, "RACE FACE", 0.013, b.steel)
    b.profile(
        b.swing,
        "Chainstrip",
        [(65, 359, 23, 15), (168, 355, 23, 14), (328, 351, 24, 13)],
        b.black,
        64,
    )
    _spot(b.swing, b.pt(77, 353, 82), b.black, 12)
    hose(
        "Swingarm brake loop",
        [
            b.pt(62, 432, -67),
            b.pt(134, 452, -71),
            b.pt(398, 539, -67),
            b.pt(461, 550, -36),
        ],
        0.0025,
        b.black,
        b.swing,
    )


def _torrent(b):
    _reservoir(b, (554, 682), (560, 623), dial="#17181c", label=None)
    b.profile(
        b.root, "Frame port", [(844, 866, 13, 16), (885, 921, 13, 20)], b.black, 31
    )
    b.profile(
        b.root, "Shock index", [(478, 458, 19, 11), (537, 455, 16, 8)], b.dark, 27
    )
    b.profile(
        b.swing,
        "Chain silencer",
        [(73, 370, 21, 14), (142, 369, 23, 23), (335, 397, 24, 32), (382, 410, 23, 25)],
        b.rubber,
        64,
    )
    for i in range(22):
        b.profile(
            b.swing,
            "Silencer ridge",
            [
                (137 + 10 * i, 381 + i * 1.45, 24, 6),
                (141 + 10 * i, 382 + i * 1.45, 24, 7),
            ],
            b.black,
            64,
        )
    _patch(b, "stay.001", "Torrent band", (251, 555), (279, 577), 35, b.black, b.swing)
    _mark(b, "stay.001", "N", (257, 562), (269, 572), 13, b.steel, b.swing)
    _spot(b.swing, b.pt(54, 349, 79), b.dark, 9)
    hose(
        "Outer shift line",
        [
            b.pt(383, 407, 47),
            b.pt(512, 446, 44),
            b.pt(575, 469, 45),
            b.pt(707, 676, 31),
            b.pt(819, 821, 32),
            b.pt(851, 873, 38),
        ],
        0.0026,
        b.black,
        b.root,
    )
    b.profile(
        b.root, "Shock wire clip", [(666, 599, 62, 6), (671, 606, 63, 6)], b.black
    )
    rocker = bpy.data.objects["Rocker"]
    b.profile(
        rocker,
        "Forged web",
        [(358, 640, 17, 24), (411, 645, 18, 44), (453, 643, 16, 58)],
        b.black,
        51,
    )
    _spot(rocker, b.pt(356, 638, 61), b.dark, 13)


def _glory(b):
    _reservoir(b, (571, 633), (590, 598), dial="#1c729c", label=None)
    b.profile(
        b.root, "Glory exit port", [(908, 889, 11, 14), (930, 905, 11, 14)], b.black, 31
    )
    b.profile(
        b.root,
        "Guard extension",
        [(748, 658, 49, 19), (810, 755, 44, 11), (891, 869, 41, 10), (948, 899, 44, 9)],
        b.rubber,
    )
    for i in range(9):
        b.profile(
            b.root,
            "Protector louver",
            [
                (639 + 14 * i, 430 + 27 * i, 49, 11),
                (646 + 14 * i, 444 + 27 * i, 42, 11),
            ],
            b.rubber,
        )
    b.profile(
        b.swing,
        "Moulded protector",
        [(63, 375, 18, 14), (172, 365, 24, 14), (341, 353, 23, 17)],
        b.black,
        64,
    )
    b.profile(
        b.root,
        "Maestro guard",
        [(390, 411, 12, 16), (439, 438, 14, 27), (496, 426, 16, 14)],
        b.rubber,
        51,
    )
    _patch(b, "Front triangle", "Shift grommet", (607, 459), (619, 482), 12, b.black)
    hose(
        "Maestro internal routing",
        [
            b.pt(415, 447, 46),
            b.pt(499, 445, 44),
            b.pt(565, 452, 41),
            b.pt(614, 474, 36),
        ],
        0.0025,
        b.black,
        b.root,
    )
    rocker = bpy.data.objects["Rocker"]
    for x, z in ((373, 638), (471, 590), (537, 629)):
        _spot(rocker, b.pt(x, z, 62), b.black, 13)
    for hub, node in ((b.rear, b.rear_node), (b.front, bpy.data.objects["FrontAxle"])):
        _side_text(
            node, hub, 0, 0.287 if hub == b.rear else 0.306, 0.135, "TRX", 0.013, b.dark
        )


def _weld(b, mid, direction, width, depth, beads=42):
    axis = Vector((0, -direction[0], direction[1])).normalized()
    up = axis.cross(X)
    center = b.pt(*mid)
    for i in range(beads):
        angle = i * math.tau / beads
        da = math.tau * 0.65 / beads
        q = (
            center
            + width * 0.001 * math.cos(angle) * X
            + depth * 0.001 * math.sin(angle) * up
        )
        tangent = (-X * math.sin(angle) + up * math.cos(angle)) * (
            min(width, depth) * da * 0.001
        )
        sweep(
            "Weld bead",
            [
                (q - tangent, 0.0015, 0.0015),
                (q + axis * 0.001, 0.0021, 0.0027),
                (q + tangent, 0.0015, 0.0015),
            ],
            b.paint,
            b.root,
            10,
        )


def _legend(b):
    _reservoir(b, (573, 534), (523, 512), dial="#0c121a", label=None, end=True)
    _weld(b, (881, 847), (225, 281), 28, 27)
    _weld(b, (434, 685), (54, -109), 19, 18)
    _weld(b, (573, 475), (111, 133), 31, 23)
    _weld(b, (594, 749), (163, 109), 18, 16)
    # Legend's milled top link has two rails separated by a through slot.
    for o in list(bpy.data.objects["Rocker"].children):
        if o.name.startswith("Rocker plate"):
            bpy.data.objects.remove(o, do_unlink=True)
    rocker = bpy.data.objects["Rocker"]
    for sign in (-1, 1):
        for dz in (-1, 1):
            stations = [
                (365, 545, 15, 27),
                (386, 545 + dz * 9, 14, 12),
                (419, 545 + dz * 11, 14, 9),
                (451, 545 + dz * 9, 14, 12),
                (474, 545, 15, 27),
            ]
            b.profile(rocker, "Top link rail", stations, b.black, sign * 46)
    _spot(rocker, b.pt(409, 541, 52), b.dark, 7)
    b.profile(
        b.root, "Cable ferrule", [(890, 872, 9, 14), (908, 893, 9, 13)], b.black, 33
    )
    hose(
        "Full-length brake line",
        [
            b.pt(21, 460, -68),
            b.pt(163, 489, -67),
            b.pt(365, 560, -57),
            b.pt(532, 572, -41),
            b.pt(659, 632, -37),
            b.pt(894, 886, -33),
        ],
        0.0028,
        b.black,
        b.root,
    )
    b.profile(
        b.swing,
        "Drive protector",
        [(107, 382, 20, 8), (240, 379, 22, 12), (314, 369, 23, 13)],
        b.rubber,
        63,
    )
    b.profile(
        b.root,
        "Skid plate",
        [(401, 327, 49, 13), (489, 312, 59, 13), (566, 434, 41, 11)],
        b.rubber,
    )
    _spot(b.root, b.pt(607, 508, 36), b.dark, 8)
    orange = finish("Rim code", "#ec7027", 0.53, 0.07)
    for hub, node in ((b.rear, b.rear_node), (b.front, bpy.data.objects["FrontAxle"])):
        rim = next(c for c in node.children if c.name.startswith("Double-wall"))
        casing = next(c for c in node.children if c.name.startswith("Casing"))
        for obj in list(node.children):
            if (
                obj.name.startswith("Print e*thirteen")
                and obj.data.vertices[0].co.z > hub.z
            ):
                bpy.data.objects.remove(obj, do_unlink=True)
        for theta, r, surface in [
            (0, 0.306, rim),
            (math.pi, 0.306, rim),
            (0, 0.343, casing),
        ]:

            def pt(a, h, v=hub, t=theta, radius=r):
                return v + (Y * math.sin(t + a) + Z * math.cos(t + a)) * (radius + h)

            stripes = []
            for i in range(-29, 30):
                if abs(i) in (0, 1, 6, 7):
                    continue
                a = i * 0.015
                stripes.append(
                    (
                        pt(a, 0.006),
                        pt(a + 0.009, 0.006),
                        pt(a + 0.02, -0.006),
                        pt(a + 0.011, -0.006),
                    )
                )
            _stripes(node, surface, "Rim fingerprint", b.steel, stripes)
        _side_text(node, hub, 3.85, 0.306, 0.064, "LG1", 0.012, orange)


def _jekyll(b):
    # Leave a window around the exposed remote chamber in front of the upright.
    _reservoir(b, (518, 453), (560, 514), dial="#128faf", end=True)
    b.profile(
        b.root,
        "Gravity Cavity lip",
        [(554, 384, 77, 25), (619, 447, 79, 31), (684, 567, 83, 23)],
        b.paint,
    )
    b.profile(
        b.root,
        "Idler guide plate",
        [(396, 468, 17, 18), (417, 491, 19, 19), (449, 486, 18, 19)],
        b.black,
        53,
    )
    _spot(b.root, b.pt(410, 456, 72), b.dark, 10)
    _spot(b.root, b.pt(566, 428, 50), b.black, 11)
    for sign in (-1, 1):
        b.profile(
            b.root,
            "Trunnion return",
            [(485, 447, 13, 37), (516, 407, 11, 33), (566, 427, 16, 38)],
            b.paint,
            sign * 36,
        )
    _spot(b.swing, b.pt(61, 342, 85), b.black, 12)
    b.profile(
        b.swing,
        "Stay pad",
        [(104, 369, 21, 8), (179, 380, 21, 8), (360, 410, 25, 10)],
        b.rubber,
        62,
    )
    _patch(b, "Front triangle", "Headset inlet", (908, 915), (925, 929), 9, b.black)
    hose(
        "Jekyll cable",
        [
            b.pt(79, 463, -61),
            b.pt(227, 506, -65),
            b.pt(393, 538, -45),
            b.pt(535, 566, -38),
            b.pt(588, 582, -32),
        ],
        0.0025,
        b.black,
        b.root,
    )
    hose(
        "Cavity edge",
        [
            b.pt(577, 399, 33),
            b.pt(635, 475, 38),
            b.pt(688, 551, 37),
            b.pt(723, 637, 32),
        ],
        0.003,
        b.dark,
        b.root,
    )


def _wilson(b):
    _reservoir(b, (640, 632), (586, 598), dial="#17171d", label=None, end=True)
    _drop("Air can")
    _drop("Seal")
    parent = bpy.data.objects["ShockMount_A"]
    a = b.pt(486, 445)
    axis = (b.pt(678, 605) - a).normalized()
    shell = sleeve(
        parent,
        "Float X2",
        a,
        axis,
        [(10, 16), (26, 22), (38, 28), (105, 28), (120, 31), (125, 23)],
        b.black,
    )
    sleeve(parent, "Seal lip", a, axis, [(122, 25), (134, 25)], b.dark)
    print_mark(
        parent,
        shell,
        "FOX",
        0.05,
        0.018,
        lambda t, h: a + axis * (0.051 + t * 0.05) + axis.cross(X) * h,
        b.steel,
    )
    b.profile(
        b.root,
        "Downtube cradle",
        [(607, 441, 37, 9), (673, 484, 44, 10), (714, 521, 34, 9)],
        b.black,
    )
    hose(
        "Internal line entry",
        [
            b.pt(495, 442, 27),
            b.pt(497, 549, 28),
            b.pt(547, 624, 21),
            b.pt(704, 762, 23),
            b.pt(795, 846, 24),
        ],
        0.0025,
        b.black,
        b.root,
    )
    b.profile(
        b.swing,
        "Wilson pad",
        [(59, 372, 18, 11), (111, 379, 24, 16), (246, 370, 22, 19), (326, 357, 27, 13)],
        b.rubber,
        72,
    )
    _spot(b.swing, b.pt(8, 374, 93), b.black, 14)
    for x, z in [(49, 360), (373, 351), (339, 353)]:
        b.profile(
            b.swing, "Heel rib", [(x, z + 14, 5, 6), (x + 13, z - 7, 5, 8)], b.dark, 70
        )


def _m1(b):
    # Bore the BB shell on the standalone frame, leaving its sleeve visible.
    body = bpy.data.objects["Front triangle"]
    for o in list(b.root.children):
        if (
            o.name.startswith(("Pivot housing", "Bearing cap", "Hex socket"))
            and o.type == "MESH"
        ) and min((v.co - b.bb).length for v in o.data.vertices) < 0.062:
            bpy.data.objects.remove(o, do_unlink=True)
    bore = rod(
        "BB cutting tool", b.bb - X * 0.12, b.bb + X * 0.12, 0.021, b.black, b.root, 64
    )
    mod = body.modifiers.new("Open shell", "BOOLEAN")
    mod.operation = "DIFFERENCE"
    mod.object = bore
    bpy.context.view_layer.objects.active = body
    bpy.ops.object.modifier_apply(modifier=mod.name)
    bpy.data.objects.remove(bore, do_unlink=True)
    for side in (-1, 1):
        vs = []
        fs = []
        for j in range(64):
            a = j * math.tau / 64
            for x, r in [(41, 25), (43, 25), (43, 20.6), (2, 20.6)]:
                vs.append(
                    b.bb
                    + X * (side * x * 0.001)
                    + (Y * math.cos(a) + Z * math.sin(a)) * (r * 0.001)
                )
            for t in range(3):
                i = j * 4 + t
                f = (i, i + 1, (i + 5) % 256, (i + 4) % 256)
                fs.append(f if side < 0 else f[::-1])
        mesh("Bare alloy shell", vs, fs, b.steel, b.root)
    _weld(b, (466, 719), (44, -80), 19, 20)
    _weld(b, (891, 888), (56, 61), 31, 30)
    _weld(b, (601, 689), (165, 154), 22, 17)
    b.profile(
        b.root,
        "M1 full guard",
        [
            (467, 333, 55, 13),
            (562, 371, 61, 15),
            (676, 459, 56, 16),
            (770, 626, 57, 13),
            (857, 783, 51, 7),
        ],
        b.rubber,
    )
    b.profile(
        b.swing,
        "Debris deflector",
        [(331, 526, 48, 12), (314, 575, 42, 13), (277, 632, 39, 7)],
        b.black,
    )
    b.profile(
        b.root,
        "Idler cap",
        [(362, 471, 14, 8), (399, 492, 15, 12), (435, 490, 14, 12)],
        b.dark,
        57,
    )
    _spot(b.root, b.pt(401, 451, 71), b.steel, 9)
    _mark(b, "stay.001", "INTENSE", (128, 445), (258, 512), 12, b.steel, b.swing)
    _mark(b, "stay.001", "M1", (264, 514), (312, 539), 17, b.black, b.swing)
    _spot(b.swing, b.pt(49, 358, 79), b.black, 9)
    b.profile(b.swing, "Hanger", [(5, 353, 12, 26), (-4, 329, 11, 14)], b.dark, 80)
    for j in range(17):
        b.profile(
            b.swing,
            "Sloped ridge",
            [
                (94 + j * 13, 379 + j * 0.69, 19, 8),
                (102 + j * 13, 386 + j * 0.69, 19, 8),
            ],
            b.rubber,
            59,
        )
    axis = (b.seat - b.pt(497, 666)).normalized()
    sleeve(b.root, "M1 clamp", b.seat, axis, [(-8, 23), (4, 23)], b.black)
    _spot(b.root, b.seat + Y * 0.022 - X * 0.007, b.steel, 5)


def _process(b):
    _reservoir(b, (606, 636), (618, 570), dial="#262728", label=None)
    rocker = bpy.data.objects["Rocker"]
    b.profile(
        rocker,
        "Process sculpted recess",
        [(462, 603, 5, 9), (505, 591, 5, 33), (532, 603, 4, 30), (538, 608, 4, 19)],
        b.dark,
        59,
    )
    for x, z in ((413, 588), (509, 565), (563, 615)):
        _spot(rocker, b.pt(x, z, 62), b.dark, 11)
    b.profile(
        b.swing,
        "Process brake plate",
        [(32, 375, 19, 28), (48, 395, 21, 22), (113, 428, 21, 33)],
        b.tail,
        72,
    )
    b.profile(
        b.swing,
        "Chain pad",
        [
            (93, 363, 21, 10),
            (126, 345, 21, 18),
            (170, 375, 22, 28),
            (302, 372, 27, 27),
            (332, 351, 26, 18),
            (359, 364, 27, 19),
        ],
        b.rubber,
        59,
    )
    _mark(b, "stay.001", "PROCESS X", (181, 466), (288, 523), 10, b.black, b.swing)
    _spot(b.swing, b.pt(45, 395, 84), b.dark, 11)
    _spot(b.root, b.pt(577, 411, 43), b.dark, 9)
    hose(
        "Process downtube line",
        [
            b.pt(503, 408, 35),
            b.pt(611, 398, 36),
            b.pt(660, 448, 33),
            b.pt(730, 624, 33),
            b.pt(834, 863, 31),
        ],
        0.0025,
        b.black,
        b.root,
    )
    _patch(b, "Front triangle", "Cable port", (851, 925), (883, 947), 19, b.black)
    _weld(b, (467, 653), (199, 138), 21, 17)
    _weld(b, (882, 944), (60, 27), 24, 20)
    _weld(b, (443, 662), (29, -78), 22, 22)
