"""Model-specific fittings for the Rail+, Trek XC, Specialized, Santa Cruz and Giant samples.
All coordinates in side elevation are in mm from the rear contact patch.
"""

import math

import bpy
from bike01 import material, mesh, rod
from bike01_rebuild import X, Y, Z, hose, lettering, sleeve


def finish(name, hexcode, rough=0.36, metal=0.28):
    rgb = tuple((c / 255) ** 2.2 for c in bytes.fromhex(hexcode))
    return material(name, rgb, rough, metal)


def remove_parts(*names):
    for obj in list(bpy.context.scene.objects):
        if obj.type == "MESH" and obj.name.split(".")[0] in names:
            bpy.data.objects.remove(obj, do_unlink=True)


def shell(b, parent, name, profile, half, mat, lateral=0, bevel=2.0):
    """Closed, rounded shell from a clockwise or anticlockwise side outline."""
    n = len(profile)
    if (
        sum(
            x * p[1] - z * p[0] for (x, z), p in zip(profile, profile[1:] + profile[:1])
        )
        < 0
    ):
        profile = profile[::-1]
    vertices = [b.pt(x, z, lateral + d) for d in (-half, half) for x, z in profile]
    faces = [tuple(reversed(range(n))), tuple(range(n, 2 * n))]
    faces.extend((i, (i + 1) % n, n + (i + 1) % n, n + i) for i in range(n))
    obj = mesh(name, vertices, faces, mat, parent, False)
    edge = obj.modifiers.new("Rolled edge", "BEVEL")
    edge.width, edge.segments = bevel * 0.001, 3
    edge.harden_normals = True
    return obj


def fitting(parent, name, center, axis, r, mat):
    sleeve(parent, name, center, axis, [(-2, r), (1, r), (2, 0.85 * r)], mat, 20)
    sleeve(
        parent,
        "Recess",
        center,
        axis,
        [(2, 0.42 * r), (2.2, 0.42 * r)],
        bpy.data.materials["Elastomer"],
        6,
    )


def reservoir(b, anchor, tip, width=15):
    """Piggyback on the air-can side, with a transverse compression circuit."""
    parent = bpy.data.objects["ShockMount_A"]
    joint = b.pt(*anchor)
    end = b.pt(*tip)
    main = min((b.pt(*p) for p in b.s["shock"]), key=lambda q: (q - joint).length)
    axis = (end - joint).normalized()
    length = (end - joint).length * 1000
    navy = finish("Low speed compression", "1365a4", 0.21, 0.76)
    crimson = finish("Rebound", "c3251e", 0.25, 0.53)
    rod("Piggyback bridge", main, joint, 0.012, b.black, parent, 24)
    sleeve(
        parent,
        "Nitrogen can",
        joint,
        axis,
        [
            (-6, width * 0.8),
            (0, width),
            (10, width),
            (14, width - 1),
            (length - 7, width - 1),
            (length - 4, width),
            (length, width - 2),
        ],
        b.black,
    )
    for t in (15, length - 9):
        sleeve(
            parent, "Reservoir seal", joint, axis, [(t, width), (t + 2, width)], b.dark
        )
    for side, color in ((-X, navy), (X, crimson)):
        sleeve(
            parent,
            "Damper adjuster",
            joint,
            side,
            [(10, 8), (17, 8), (20, 6)],
            color,
            12,
        )
        fitting(parent, "Dial spindle", joint + side * 0.020, side, 3, b.steel)


# Angled block letters, traced as individual strokes rather than stretched font text.
TREK = [
    [(0, 0), (192, 0), (188, 19), (122, 19), (112, 66), (52, 66), (62, 19), (0, 19)],
    [
        (201, 0),
        (365, 0),
        (378, 5),
        (370, 36),
        (359, 41),
        (331, 41),
        (369, 66),
        (294, 66),
        (256, 39),
        (258, 27),
        (315, 27),
        (317, 17),
        (255, 17),
        (245, 66),
        (186, 66),
    ],
    [
        (388, 0),
        (555, 0),
        (551, 17),
        (443, 17),
        (441, 25),
        (538, 25),
        (534, 40),
        (438, 40),
        (436, 49),
        (545, 49),
        (541, 66),
        (373, 66),
    ],
    [
        (566, 0),
        (625, 0),
        (620, 25),
        (688, 0),
        (754, 0),
        (665, 33),
        (747, 66),
        (666, 66),
        (617, 42),
        (612, 66),
        (551, 66),
    ],
]


def trek(b, start, end, height, outline=False):
    remove_parts("Print TREK")
    surface = bpy.data.objects["Front triangle"]
    ink = bpy.data.materials["Frame print"]
    a, c = b.pt(*start), b.pt(*end)
    lettering(b.root, surface, "Trek transfer", TREK, a, c, height * 0.001, ink)
    if outline:
        # Lift an inset panel a fraction above the silver outline.
        inner = []
        for poly in TREK:
            cx = sum(x for x, _ in poly) / len(poly)
            inner.append(
                [(cx + (x - cx) * 0.964, 33 + (y - 33) * 0.937) for x, y in poly]
            )
        lettering(
            b.root, surface, "Trek knockout", inner, a, c, height * 0.001, b.paint
        )
        for v in bpy.data.objects["Trek knockout"].data.vertices:
            v.co.x -= 0.00025


def rail(b):
    trek(b, (617, 458), (745, 672), 36)
    # Rail portrait and dealer views 02 / 04. Recessed Bosch powertrain, battery rail, side latch.
    remove_parts("Motor casing", "Vent", "PowerTube guard")
    case = [
        (399, 354),
        (406, 320),
        (428, 290),
        (482, 275),
        (542, 285),
        (583, 319),
        (606, 370),
        (580, 402),
        (534, 409),
        (458, 397),
        (416, 380),
    ]
    shell(b, b.root, "Rail drive unit", case, 48, b.black, bevel=8)
    for side in (-1, 1):
        shell(
            b,
            b.root,
            "CX finned cover",
            [(469, 302), (512, 304), (574, 337), (566, 367), (503, 379), (463, 355)],
            5,
            b.dark,
            side * 48,
            3,
        )
        for x, z in [(489, 313), (553, 347), (487, 360)]:
            fitting(b.root, "Cover bolt", b.pt(x, z, 53 * side), -X * side, 4, b.steel)
        for i in range(4):
            b.profile(
                b.root,
                "Cooling fin",
                [(509 + i * 10, 321 + i * 4, 5, 4), (516 + i * 10, 359 + i * 2, 6, 5)],
                b.black,
                side * 54,
            )
        b.profile(
            b.root,
            "Battery cover joint",
            [(606, 380, 4, 7), (661, 470, 4, 5), (835, 759, 4, 4)],
            b.rubber,
            side * 42,
        )
    b.profile(
        b.root,
        "Lower battery sled",
        [
            (461, 277, 50, 16),
            (520, 277, 91, 21),
            (573, 301, 92, 22),
            (623, 359, 97, 19),
            (861, 754, 87, 14),
            (870, 778, 69, 11),
        ],
        b.rubber,
    )
    b.profile(
        b.root,
        "Charge hatch",
        [(774, 722, 8, 20), (800, 762, 8, 23), (811, 780, 7, 19)],
        b.black,
        -51,
    )
    reservoir(b, (566, 575), (566, 497), 14)
    # Mud flap wraps over the rear tyre at its leading shoulder.
    b.profile(
        b.swing,
        "Rail rear splash guard",
        [
            (331, 507, 51, 6),
            (312, 557, 77, 7),
            (276, 608, 74, 5),
            (247, 636, 55, 4),
            (232, 648, 43, 3),
        ],
        b.rubber,
    )
    b.profile(b.swing, "Guard foot", [(320, 529, 51, 9), (354, 554, 49, 15)], b.black)
    b.profile(
        b.root,
        "Rail top reinforcement",
        [(393, 724, 42, 24), (424, 673, 42, 33), (472, 683, 43, 22)],
        b.paint,
    )


def cable(b, points):
    remove_parts("Rear hose")
    brake = b.rear + X * (b.back - 0.005) - Y * 0.052 + Z * 0.067
    hose(
        "Rear brake entry",
        [brake, *[b.pt(*p) for p in points]],
        0.00255,
        b.rubber,
        b.swing,
    )


def boss_line(b, start, end, stand):
    a = b.pt(*start)
    c = b.pt(*end)
    along = (c - a).normalized()
    normal = along.cross(X)
    for center in (a, c):
        sleeve(
            b.root,
            "Accessory boss",
            center,
            normal,
            [(stand - 8, 5.8), (stand + 2, 5.8)],
            b.black,
        )
        fitting(
            b.root,
            "Accessory button",
            center + normal * (stand * 0.001 + 0.003),
            normal,
            4,
            b.dark,
        )


def roscoe(b):
    trek(b, (525, 389), (634, 543), 23)
    canvas = finish("Roscoe clay canvas", "b1442e", 0.78, 0)
    welt = finish("Zipper tape", "763328", 0.74, 0)
    thread = finish("Topstitch", "dd8751", 0.67, 0)
    bag = [
        (495, 718),
        (545, 746),
        (791, 877),
        (816, 884),
        (816, 868),
        (665, 644),
        (644, 626),
        (618, 634),
        (502, 691),
    ]
    shell(b, b.root, "Roscoe triangle bag", bag, 26, canvas, bevel=10)
    for side in (-1, 1):
        p = b.pt(520, 705, 26 * side)
        q = b.pt(792, 850, 26 * side)
        rod("Zipper track", p, q, 0.004, welt, b.root)
        for j in range(29):
            rod(
                "Zipper stitch",
                p.lerp(q, j / 29) + Z * 0.006,
                p.lerp(q, (j + 0.53) / 29) + Z * 0.006,
                0.00065,
                thread,
                b.root,
                6,
            )
        hose(
            "Pull tab",
            [
                q,
                q - Z * 0.012 - X * 0.008 * side,
                q + Y * 0.022 - Z * 0.025 - X * 0.006 * side,
                q - Y * 0.002 - Z * 0.009,
            ],
            0.0025,
            welt,
            b.root,
        )
    for x, z in ((555, 766), (742, 877)):
        b.profile(
            b.root,
            "Bag webbing",
            [(x - 6, z + 16, 40, 12), (x, z - 12, 56, 16), (x + 4, z - 38, 42, 18)],
            welt,
        )
    for x, z in ((385, 478), (374, 510), (367, 537)):
        for side in (-1, 1):
            shell(
                b,
                b.root,
                "Seat mast olive panel",
                [(x - 9, z), (x + 8, z - 5), (x + 3, z + 13), (x - 10, z + 20)],
                2,
                welt if z == 510 else b.dark,
                side * 18,
                1,
            )
    cable(
        b,
        [
            (78, 431, -69),
            (163, 471, -56),
            (238, 531, -47),
            (303, 622, -29),
            (332, 649, -13),
        ],
    )


def marlin(b):
    trek(b, (547, 444), (859, 797), 39)
    grip = finish("Marlin grip gum", "ca9158", 0.66, 0)
    for side in ("L", "R"):
        for obj in bpy.data.objects[f"Grip_{side}"].children:
            if obj.name.startswith(("Grip rib", "Lock-on")):
                obj.data.materials[0] = grip
    boss_line(b, (558, 457), (601, 505), 26)
    for side in (-1, 1):
        shell(
            b,
            b.root,
            "Marlin dropout web",
            [
                (-15, 366),
                (-9, 383),
                (9, 397),
                (52, 397),
                (72, 387),
                (63, 373),
                (37, 354),
                (8, 353),
            ],
            7,
            b.paint,
            side * 68,
            4,
        )
        fitting(b.root, "Rack eyelet", b.pt(26, 383, 75 * side), -X * side, 7, b.dark)
    b.profile(
        b.root,
        "Marlin down tube protection",
        [(441, 285, 37, 6), (500, 343, 48, 4), (523, 374, 29, 3)],
        b.rubber,
    )
    cable(b, [(63, 436, -73), (160, 511, -62), (250, 584, -50), (319, 648, -23)])


def procaliber(b):
    trek(b, (536, 440), (802, 818), 36, True)
    remove_parts("Seatstay bridge", "IsoBow shoulders")
    # Tangential upper stays pass alongside the mast before blending into the top tube.
    for side in (-1, 1):
        b.profile(
            b.root,
            "IsoBow transition",
            [
                (311, 610, 15, 14),
                (358, 642, 18, 14),
                (394, 666, 16, 15),
                (456, 701, 15, 14),
                (500, 728, 15, 13),
                (549, 754, 10, 11),
            ],
            b.tail,
            lambda i, _x, _z, side=side: side * [50, 41, 33, 24, 18, 12][i],
        )
    cable(
        b,
        [
            (70, 436, -72),
            (158, 501, -56),
            (306, 611, -51),
            (368, 650, -34),
            (427, 684, -26),
            (490, 724, -12),
        ],
    )
    boss_line(b, (558, 471), (595, 523), 25)
    boss_line(b, (417, 468), (397, 530), 20)
    hose(
        "IsoBow underside guide",
        [b.pt(602, 772, -7), b.pt(643, 794, -8), b.pt(707, 829, -9)],
        0.003,
        b.black,
        b.root,
    )
    for x, z in [(629, 787), (681, 813)]:
        fitting(b.root, "Tool mount", b.pt(x, z, -4), -Z, 5, b.dark)


def supercaliber(b):
    trek(b, (532, 421), (820, 809), 35, True)
    cable(
        b,
        [
            (96, 452, -68),
            (180, 494, -58),
            (271, 554, -51),
            (342, 619, -44),
            (401, 670, -16),
        ],
    )
    remove_parts("Air can", "Damper", "Seal", "Shock shaft", "IsoStrutGuide")
    a, c = (b.pt(*p) for p in b.s["shock"])
    axis = (c - a).normalized()
    length = (c - a).length * 1000
    mount = bpy.data.objects["ShockMount_A"]
    sleeve(
        mount,
        "IsoStrut inner rail",
        a,
        axis,
        [(0, 12), (33, 12), (35, 15), (length - 2, 15)],
        b.black,
    )
    sleeve(
        mount,
        "IsoStrut can",
        a,
        axis,
        [(33, 14), (39, 19), (102, 19), (104, 17), (125, 17)],
        b.dark,
    )
    sleeve(
        b.swing,
        "Sliding guide",
        a,
        axis,
        [(125, 17), (134, 21), (185, 21), (length, 16)],
        b.paint,
    )
    sleeve(
        mount,
        "Travel ring",
        a,
        axis,
        [(110, 18), (113, 18)],
        finish("Sag band", "d44e31", 0.55, 0),
    )
    for t in (46, 79, 130, 183):
        sleeve(mount, "Machined seam", a, axis, [(t, 20), (t + 2, 20)], b.black)
    b.profile(
        b.root,
        "IsoStrut front support",
        [(625, 786, 35, 30), (645, 805, 31, 31), (677, 837, 35, 21)],
        b.paint,
    )
    boss_line(b, (555, 452), (593, 505), 27)


def farley(b):
    trek(b, (565, 478), (787, 798), 39)
    # Reverse arch of the wide tyre fork, with space for the shoulder lugs.
    remove_parts("Fork arch")
    axle = b.front
    line = b.bottom - b.axis * (b.bottom - axle).dot(b.axis)
    q = line + b.axis * 0.379
    mid = q + Y * 0.058 + b.axis * 0.041
    hose(
        "Mastodon reverse bridge",
        [
            q - X * 0.084 - b.axis * 0.042,
            q - X * 0.084 + Y * 0.032,
            mid - X * 0.053,
            mid,
            mid + X * 0.053,
            q + X * 0.084 + Y * 0.032,
            q + X * 0.084 - b.axis * 0.042,
        ],
        0.013,
        b.black,
        b.lower,
    )
    fitting(
        b.lower,
        "Mastodon axle lever",
        axle - X * 0.096,
        -X,
        9,
        finish("Axle blue", "196d95", 0.3, 0.6),
    )
    # Add split auxiliary shoulder paddles, retaining the 385 mm rolling radius.
    for name, center in (("FrontAxle", axle), ("RearAxle", b.rear)):
        arm = bpy.data.objects[name]
        vertices, faces = [], []
        from bike01 import add_box

        for i in range(84):
            a = (i + 0.22) * math.tau / 84
            n = Y * math.sin(a) + Z * math.cos(a)
            t = Y * math.cos(a) - Z * math.sin(a)
            for sign in (-1, 1):
                add_box(
                    vertices,
                    faces,
                    center + n * 0.378 + X * 0.031 * sign,
                    X * 0.007 + t * 0.0035 * sign,
                    t * 0.007,
                    n * 0.0048,
                )
        mesh("Gnarwhal lug blocks", vertices, faces, b.rubber, arm, False)
    boss_line(b, (609, 540), (646, 593), 34)
    boss_line(b, (717, 697), (754, 750), 34)
    cable(b, [(63, 439, -93), (137, 494, -84), (310, 612, -71), (377, 654, -15)])
    for side in (-1, 1):
        shell(
            b,
            b.root,
            "Farley rack tab",
            [(0, 397), (29, 421), (49, 413), (39, 391), (12, 386)],
            8,
            b.paint,
            side * 91,
        )
        fitting(b.root, "Cargo mount", b.pt(22, 401, 99 * side), -X * side, 7, b.dark)


def refine(bike):
    index = int(bike.root.name[4:])
    names = (
        "rail",
        "roscoe",
        "marlin",
        "procaliber",
        "supercaliber",
        "farley",
        "enduro",
        "stumpjumper",
        "nomad",
        "megatower",
        "reign",
        "trance",
    )
    globals()[names[index - 29]](bike)


def passage(b, lower, upper, radius, offset):
    """Cut a physical passage through a seat mast, then bridge both sides of the tunnel."""
    obj = bpy.data.objects["Front triangle"]
    a, c = (b.pt(*p) for p in b.s["shock"])
    axis = (c - a).normalized()
    cutter = rod(
        "Clearance jig",
        c - axis * 0.087,
        c + axis * 0.034,
        radius * 0.001,
        b.dark,
        b.root,
        40,
    )
    mod = obj.modifiers.new("Damper bore", "BOOLEAN")
    mod.operation = "DIFFERENCE"
    mod.object = cutter
    bpy.context.view_layer.objects.active = obj
    bpy.ops.object.modifier_apply(modifier=mod.name)
    bpy.data.objects.remove(cutter, do_unlink=True)
    for sign in (-1, 1):
        b.profile(
            b.root,
            "Tunnel shoulder",
            [
                (*lower, 21, 34),
                (*b.s["post"][1][:2], 15, 32),
                (*b.s["post"][2][:2], 14, 30),
                (*upper, 18, 31),
            ],
            b.paint,
            lambda i, x, z, sign=sign: sign * [16, offset, offset, 17][i],
        )


def chain_pad(b, start, end, lateral):
    delta = b.pt(*end, lateral) - b.pt(*start, lateral)
    origin = b.pt(*start, lateral)
    along = delta.normalized()
    normal = along.cross(X)
    for i in range(11):
        center = origin + delta * (i / 10)
        rod(
            "Chain silencer",
            center - X * 0.011,
            center + X * 0.011,
            0.006,
            b.rubber,
            b.swing,
            12,
        )
        rod(
            "Ramp lip",
            center + Z * 0.003 - X * 0.011 + normal * 0.001,
            center + Z * 0.003 + X * 0.011 + normal * 0.001,
            0.004,
            b.rubber,
            b.swing,
        )


def enduro(b):
    # Open the forked mast around the coil instead of burying the spring in the paint.
    obj = bpy.data.objects["Front triangle"]
    a, c = (b.pt(*p) for p in b.s["shock"])
    axis = (c - a).normalized()
    cutter = rod(
        "Enduro clearance", c - axis * 0.14, c + axis * 0.042, 0.032, b.dark, b.root, 40
    )
    mod = obj.modifiers.new("Enduro bore", "BOOLEAN")
    mod.operation = "DIFFERENCE"
    mod.object = cutter
    bpy.context.view_layer.objects.active = obj
    bpy.ops.object.modifier_apply(modifier=mod.name)
    bpy.data.objects.remove(cutter, do_unlink=True)
    for sign in (-1, 1):
        b.profile(
            b.root,
            "Enduro split mast",
            [
                (522, 402, 22, 36),
                (504, 434, 18, 40),
                (484, 500, 18, 39),
                (465, 549, 20, 39),
                (452, 581, 22, 35),
            ],
            b.paint,
            lambda i, x, z, sign=sign: sign * [18, 34, 40, 33, 17][i],
        )
    reservoir(b, (604, 569), (536, 542), 15)
    chain_pad(b, (101, 376), (338, 370), 58)
    for side in (-1, 1):
        fitting(
            b.swing, "Horst bearing", b.pt(52, 357, 83 * side), -X * side, 10, b.dark
        )
        shell(
            b,
            b.swing,
            "Rear pivot plate",
            [(10, 369), (49, 344), (81, 348), (73, 365), (47, 373), (21, 388)],
            6,
            b.tail,
            side * 75,
        )
    b.profile(
        b.root,
        "SWAT door",
        [(648, 552, 39, 10), (688, 620, 44, 8), (760, 729, 42, 9)],
        b.black,
    )
    cable(
        b,
        [
            (95, 424, -71),
            (211, 491, -61),
            (342, 573, -43),
            (403, 588, -28),
            (449, 607, -18),
        ],
    )


def stumpjumper(b):
    # Compact Genie can with a two-part air sleeve and bare Kashima shaft.
    parent = bpy.data.objects["ShockMount_A"]
    a, c = (b.pt(*p) for p in b.s["shock"])
    axis = (c - a).normalized()
    bronze = finish("Genie gold", "bc8449", 0.2, 0.75)
    sleeve(
        parent,
        "Genie sleeve",
        a,
        axis,
        [(12, 16), (20, 24), (28, 28), (54, 29), (70, 28), (115, 26), (138, 24)],
        b.black,
    )
    for t in (25, 32, 60, 107, 114):
        sleeve(parent, "Genie seal", a, axis, [(t, 29), (t + 3, 29)], b.dark)
    sleeve(parent, "Genie shaft", a, axis, [(139, 13), (190, 13)], bronze)
    fitting(
        parent,
        "Genie lever",
        a - X * 0.035,
        -X,
        7,
        finish("Genie tune", "276d93", 0.23, 0.72),
    )
    # Moulded mudguard fixed to the slider, arced at constant distance from the tyre.
    crown = b.front
    for side in (-1, 1):
        hose(
            "Arch brace",
            [
                crown + X * side * 0.043 + Y * 0.103 + Z * 0.386,
                crown + X * side * 0.064 + Y * 0.154 + Z * 0.307,
                crown + X * side * 0.069 + Y * 0.175 + Z * 0.278,
            ],
            0.006,
            b.black,
            b.lower,
        )
    b.profile(
        b.lower,
        "Front guard",
        [
            (b.wb - 396 * math.sin(t), 375 + 396 * math.cos(t), w, 6)
            for t, w in [(0.18, 67), (0.29, 79), (0.48, 88), (0.61, 82), (0.70, 60)]
        ],
        b.black,
    )
    chain_pad(b, (87, 385), (332, 382), 56)
    fitting(b.swing, "Horst chip", b.pt(51, 370, 83), -X, 10, b.dark)
    cable(
        b,
        [
            (99, 425, -65),
            (212, 477, -55),
            (342, 544, -48),
            (390, 572, -43),
            (467, 567, -19),
        ],
    )


# Condensed straight-sided Santa Cruz wordmark. Separate strokes retain the counters.
SANTA = {
    "S": [
        [
            (60, 0),
            (5, 0),
            (0, 6),
            (0, 35),
            (6, 40),
            (43, 40),
            (43, 51),
            (0, 51),
            (0, 66),
            (54, 66),
            (60, 60),
            (60, 31),
            (54, 26),
            (17, 26),
            (17, 15),
            (60, 15),
        ]
    ],
    "A": [
        [(0, 66), (16, 0), (44, 0), (60, 66), (42, 66), (30, 12), (18, 66)],
        [(19, 40), (41, 40), (44, 53), (16, 53)],
    ],
    "N": [
        [
            (0, 66),
            (0, 0),
            (19, 0),
            (44, 39),
            (44, 0),
            (60, 0),
            (60, 66),
            (42, 66),
            (16, 27),
            (16, 66),
        ]
    ],
    "T": [[(0, 0), (60, 0), (60, 16), (39, 16), (39, 66), (21, 66), (21, 16), (0, 16)]],
    "C": [
        [
            (60, 0),
            (6, 0),
            (0, 6),
            (0, 60),
            (6, 66),
            (60, 66),
            (60, 50),
            (17, 50),
            (17, 16),
            (60, 16),
        ]
    ],
    "R": [
        [
            (0, 66),
            (0, 0),
            (54, 0),
            (60, 6),
            (60, 38),
            (54, 43),
            (40, 43),
            (60, 66),
            (38, 66),
            (17, 39),
            (17, 30),
            (43, 30),
            (43, 15),
            (17, 15),
            (17, 66),
        ]
    ],
    "U": [
        [
            (0, 0),
            (17, 0),
            (17, 50),
            (43, 50),
            (43, 0),
            (60, 0),
            (60, 60),
            (54, 66),
            (6, 66),
            (0, 60),
        ]
    ],
    "Z": [
        [
            (0, 0),
            (60, 0),
            (60, 13),
            (25, 51),
            (60, 51),
            (60, 66),
            (0, 66),
            (0, 53),
            (35, 15),
            (0, 15),
        ]
    ],
}


def vpp(b, start, end, height):
    remove_parts("Print SANTA CRUZ")
    polygons = []
    offset = 0
    for letter in "SANTA CRUZ":
        if letter == " ":
            offset += 22
            continue
        for stroke in SANTA[letter]:
            polygons.append(
                [((offset + x + (0.25 * (66 - y))) * 760 / 636, y) for x, y in stroke]
            )
        offset += 67
    lettering(
        b.root,
        bpy.data.objects["Front triangle"],
        "Santa Cruz transfer",
        polygons,
        b.pt(*start),
        b.pt(*end),
        height * 0.001,
        bpy.data.materials["Frame print"],
    )
    cable(b, [(82, 410, -72), (248, 474, -53), (403, 527, -42), (456, 541, -27)])
    a, c = (b.pt(*p) for p in b.s["shock"])
    axis = (c - a).normalized()
    sleeve(
        bpy.data.objects["ShockMount_A"],
        "Float X chamber",
        a,
        axis,
        [(7, 14), (21, 27), (60, 29), (110, 29), (137, 26)],
        b.black,
    )
    for t in (23, 67, 108):
        sleeve(
            bpy.data.objects["ShockMount_A"],
            "Float X band",
            a,
            axis,
            [(t, 30), (t + 3, 30)],
            b.dark,
        )
    for sign in (-1, 1):
        b.profile(
            b.swing,
            "VPP lower yoke",
            [
                (b.s["pivot"][0], b.s["pivot"][1], 19, 28),
                (429, 377, 20, 49),
                (*b.s["shock"][1], 18, 30),
            ],
            b.black,
            sign * 38,
        )
        fitting(
            b.swing,
            "VPP eccentric cap",
            b.pt(429, 377, 48 * sign),
            -X * sign,
            12,
            b.dark,
        )


def nomad(b):
    passage(b, (452, 361), (455, 567), 31, 39)
    vpp(b, (688, 512), (870, 850), 42)
    reservoir(b, (621, 543), (551, 532), 14)
    b.profile(
        b.swing,
        "Nomad chain guard",
        [(84, 347, 26, 31), (206, 333, 28, 35), (322, 315, 35, 49)],
        b.rubber,
        62,
    )
    chain_pad(b, (105, 361), (320, 341), 63)
    b.profile(
        b.root,
        "MX shuttle plate",
        [(668, 425, 64, 11), (698, 466, 67, 12), (732, 522, 55, 8)],
        b.rubber,
    )
    boss_line(b, (757, 640), (788, 697), 35)


def megatower(b):
    passage(b, (446, 361), (448, 587), 31, 39)
    vpp(b, (670, 516), (862, 852), 40)
    reservoir(b, (625, 559), (551, 540), 15)
    chain_pad(b, (98, 382), (323, 356), 59)
    b.profile(
        b.root,
        "Storage panel",
        [(713, 655, 45, 8), (786, 784, 48, 8), (797, 806, 29, 9)],
        b.black,
    )
    boss_line(b, (763, 677), (795, 734), 31)
    for side in (-1, 1):
        shell(
            b,
            b.swing,
            "Megatower heel plate",
            [(291, 345), (327, 372), (358, 351), (335, 331), (302, 327)],
            6,
            b.black,
            side * 59,
        )


def reign(b):
    reservoir(b, (575, 598), (577, 526), 15)
    a, c = (b.pt(*p) for p in b.s["shock"])
    axis = (c - a).normalized()
    parent = bpy.data.objects["ShockMount_A"]
    sleeve(
        parent,
        "X2 Kashima",
        a,
        axis,
        [(140, 15), (192, 15)],
        finish("X2 coating", "b77837", 0.2, 0.75),
    )
    for t in (41, 55, 110, 118):
        sleeve(parent, "X2 air band", a, axis, [(t, 29), (t + 3, 29)], b.black)
    # Rear bridge, upper rocker flange and the tapered lower-link saddle.
    for sign in (-1, 1):
        b.profile(
            b.swing,
            "Reign chainstay fin",
            [(253, 344, 17, 23), (342, 339, 24, 41), (372, 373, 24, 33)],
            b.dark,
            sign * 56,
        )
        b.profile(
            b.root,
            "Reign lower shock clevis",
            [(456, 384, 19, 26), (502, 392, 15, 29), (526, 393, 17, 31)],
            b.black,
            sign * 27,
        )
    boss_line(b, (714, 590), (739, 648), 35)
    fitting(b.root, "Storage lock", b.pt(733, 707, 14), Y, 7, b.dark)
    cable(
        b,
        [
            (70, 400, -69),
            (165, 464, -60),
            (357, 559, -52),
            (394, 578, -42),
            (446, 601, -24),
        ],
    )


def trance(b):
    remove_parts("Piggyback")
    reservoir(b, (588, 596), (579, 508), 15)
    arm = bpy.data.objects["Rocker"]
    for side in (-1, 1):
        b.profile(
            arm,
            "Trance split rocker",
            [(393, 575, 12, 27), (435, 602, 13, 21), (521, 608, 15, 18)],
            b.black,
            side * 45,
        )
        b.profile(
            b.swing,
            "Trance chainstay spine",
            [
                (330, 345, 14, 23),
                (370, 371, 19, 34),
                (379, 459, 15, 20),
                (367, 553, 15, 16),
            ],
            b.tail,
            side * 49,
        )
    b.profile(
        b.swing,
        "Chain scuff strip",
        [(121, 365, 21, 23), (300, 358, 21, 21), (350, 361, 24, 29)],
        b.rubber,
        56,
    )
    boss_line(b, (730, 621), (756, 680), 34)
    cable(
        b,
        [
            (81, 425, -72),
            (193, 481, -54),
            (324, 544, -49),
            (389, 570, -42),
            (443, 593, -24),
        ],
    )
