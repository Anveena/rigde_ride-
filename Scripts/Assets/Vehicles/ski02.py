"""Rossignol Hero Athlete FIS GS Factory 188 R22, internal study.
Blender metres. Design dimensions in mm. Local -Y nose, -X rider's right.
The fixture is an artistic estimate from the silver/red LOOK example.
"""

import argparse
import sys
from math import cos, pi, sin, sqrt, tau
from pathlib import Path

import bpy
from mathutils import Vector

sys.path.insert(0, str(Path(__file__).resolve().parent))
# Share the metric mesh builders with the XV. Do not load its scene or artwork.
from snowboard01 import band, disc, empty, lettering, loft, part, plate, rail

ASSET = Path(__file__).resolve().parents[3] / "Assets/Vehicles/Skis/Ski02"
MOUNT = 93
BSL = 315
SOLE = 53


def finish(name, color, rough=0.42, metal=0, texture=None):
    mat = bpy.data.materials.new(name)
    mat.diffuse_color = (*color, 1)
    mat.use_nodes = True
    tree = mat.node_tree
    bsdf = tree.nodes["Principled BSDF"]
    bsdf.inputs["Base Color"].default_value = mat.diffuse_color
    bsdf.inputs["Metallic"].default_value = metal
    bsdf.inputs["Roughness"].default_value = rough
    if not metal or name == "Vermilion":
        bsdf.inputs["Specular IOR Level"].default_value = 0.23
    if texture:
        node = tree.nodes.new("ShaderNodeTexImage")
        node.image = bpy.data.images.load(str(ASSET / "Textures" / texture))
        node.location = (-400, 290)
        tree.links.new(node.outputs["Color"], bsdf.inputs["Base Color"])
        bsdf.inputs["Specular IOR Level"].default_value = 0.065
    return mat


def section(y):
    # Transition from round shovel to long GS sidecut, then a square tail.
    s = y + 940
    if s < 65:
        w = max(1.3, 50.5 * sqrt(max(0, 1 - (1 - s / 65) ** 2.55)))
    elif s < 1095:
        w = 32.5 + 18 * ((s - 1095) / 1030) ** 2
    elif s < 1855:
        w = 32.5 + 8.5 * ((s - 1095) / 760) ** 2
    else:
        w = 41 - 0.6 * ((s - 1855) / 25) ** 2 - 2.7 * max(0, (s - 1876) / 4) ** 2
    if s < 168:
        z = 51 * (1 - s / 168) ** 2.45
    elif s > 1800:
        z = 10 * ((s - 1800) / 80) ** 2.4
    else:
        z = 8.2 * sin(pi * (s - 168) / 1632) ** 2
    t = 5.7 + 8.1 * max(0, 1 - ((y - 72) / 868) ** 2) ** 1.68
    return w, z, t


def make_ski(parent, side):
    stations = sorted(
        set(range(-940, 941, 8))
        | set(range(-939, -870, 2))
        | {-875, -772, 155, 860, 915, 932, 935, 936, 937, 938, 939, 940, -660, 620, 0, MOUNT}
    )
    vertices, faces, mats = [], [], []
    # Underside, steel edge, ABS, metal laminate and bevel, flat print.
    slots = [0, 1, 1, 2, 3, 4, 5, 4, 3, 2, 1, 1]
    count = len(slots)
    for y in stations:
        w, z, t = section(y)
        q = min(1, w / 5)
        ring = [
            (-w + 1.75 * q, 0),
            (w - 1.75 * q, 0),
            (w, 0),
            (w, 1.55),
            (w - 0.26 * q, t - 1.58),
            (w - 0.35 * q, t - 1.02),
            (w - 1.38 * q, t),
            (-w + 1.38 * q, t),
            (-w + 0.35 * q, t - 1.02),
            (-w + 0.26 * q, t - 1.58),
            (-w, 1.55),
            (-w, 0),
        ]
        idx = len(vertices)
        vertices.extend((x, y, z + h) for x, h in ring)
        if idx:
            faces.extend(band(idx - count, idx, count))
            mats.extend(slots)
    faces.extend([tuple(range(count)), tuple(range(len(vertices) - count, len(vertices)))])
    mats.extend([4, 4])
    ski = part(
        parent, "SkiBody_" + side, vertices, faces, [base, steel, ivory, alloy, black, top], slots=mats
    )
    mesh = ski.data
    layer = mesh.uv_layers.new(name="Print_mm")
    for f in mesh.polygons:
        f.use_smooth = f.material_index in (0, 5)
        for k in f.loop_indices:
            x, y, _ = vertices[mesh.loops[k].vertex_index]
            layer.data[k].uv = (0.5 + x / 108 * (-1 if f.material_index == 5 else 1), 0.5 - y / 1880)
    # The frame at x=0, y=0 projects the ski midpoint to the ground.
    for label, y in [("Tip", -660), ("Tail", 620), ("Waist", 0)]:
        w, z, t = section(y)
        for edge, s in [("Inside", -1), ("Outside", 1)]:
            empty(
                "Grab_" + side + "_" + label + "_" + edge,
                parent,
                (s * w * (1 if side == "L" else -1), y, z + t * 0.5),
            )
    for name, y in [("Shovel", -772), ("Rear", 860)]:
        for k in (-1, 1):
            empty(
                "Edge_" + side + "_" + name + ("_R" if k == -1 else "_L"), parent, (k * section(y)[0], y, 0)
            )


def slab(p, name, x, y, z, w, l, h, mat, r=1):
    u, v = w / 2, l / 2
    cut = min(r * 1.75, u * 0.55, v * 0.55)
    return plate(
        p,
        name,
        [
            (x + a, y + b)
            for a, b in [
                (-u + cut, -v),
                (u - cut, -v),
                (u, -v + cut),
                (u, v - cut),
                (u - cut, v),
                (-u + cut, v),
                (-u, v - cut),
                (-u, -v + cut),
            ]
        ],
        z,
        z + h,
        mat,
        r,
    )


def fairing(p, name, sections, mat, r=0.8, x=0):
    # Variable octagonal sections along the binding centreline.
    return loft(
        p,
        name,
        [
            [
                (x + w * u, y, lower + (upper - lower) * v)
                for u, v in [
                    (-0.76, 0),
                    (0.76, 0),
                    (1, 0.21),
                    (0.96, 0.73),
                    (0.65, 1),
                    (-0.65, 1),
                    (-0.96, 0.73),
                    (-1, 0.21),
                ]
            ]
            for y, w, lower, upper in sections
        ],
        mat,
        r,
        True,
    )


def fastener(p, x, y, z, r=3.7):
    disc(p, "Socket_Washer", (x, y, z), r + 0.8, 0.65, black, count=16)
    disc(p, "Socket_Cap", (x, y, z + 0.45), r, 1.3, steel, count=18)
    disc(p, "Socket_Hex", (x, y, z + 1.11), r * 0.53, 0.18, black, count=6)


def stamp(p, word, x, y, z, width, height, mat):
    lettering(
        p, word, 10, mat, lambda u, v, h: (x + (0.5 - u) * width, y - v * height, z + h * 0.6), fit=True
    )


def riser(p):
    # The moulded underside follows the actual camber, upper surface at 37.
    path = []
    for y in range(-329, 332, 10):
        _, z, t = section(MOUNT + y)
        w = 29 - max(0, (abs(y) - 308) / 24) * 4
        path.append(
            [
                (w * u, y, h)
                for u, h in [
                    (-0.97, z + t - 0.10),
                    (0.97, z + t - 0.10),
                    (1, 26.2),
                    (0.94, 32),
                    (0.86, 36),
                    (-0.86, 36),
                    (-0.94, 32),
                    (-1, 26.2),
                ]
            ]
        )
    loft(p, "R22_Platform", path, black, 0.9)
    slab(p, "R22_Spine", 0, 0, 35.2, 51, 650, 2, graphite, 0.7)
    for k in (-1, 1):
        for y in (-209, 207):
            slab(p, "Upper_Rail", 24 * k, y, 37, 4, 210, 2.1, black, 0.6)
            slab(p, "Rail_Glint", 24 * k, y, 39, 1.8, 185, 0.45, steel, 0.18)
        for i in range(-7, 8):
            slab(p, "Gauge_Tick", 24 * k, i * 10, 37.12, 4.2 if i % 5 == 0 else 2.3, 1, 0.3, steel, 0.1)
        for y in (-306, -93, 83, 311):
            fastener(p, k * 18, y, 37.4)
    for y in (-53, 53):
        disc(p, "Mount_Port", (0, y, 37.1), 6.3, 0.6, rubber)
        fastener(p, 0, y, 37.8, 3)
    slab(p, "Look_Field", 0, 0, 37.17, 39, 17, 0.42, white, 0.12)
    for i, mat in enumerate((red, yellow, blue)):
        slab(p, "Look_Flag", 12 - i * 12, -4.35, 37.61, 11.7, 5, 0.25, mat, 0.1)
    stamp(p, "LOOK", 0, 3, 37.83, 33, 7, black)


def toe(p):
    slab(p, "Toe_Stop", 0, -170, 44, 33, 24, 20, rubber, 2)
    for j in range(-2, 3):
        slab(p, "Toe_Groove", j * 5, -158.25, 48, 2, 0.7, 14, graphite, 0.25)
    fairing(
        p,
        "Toe_Base",
        [
            (-317, 19, 37, 41),
            (-303, 25, 36, 45),
            (-209, 27, 37, 47),
            (-154, 27.5, 37, 44),
            (-80, 25, 37, 44),
            (-69, 17, 37, 41),
        ],
        black,
        1.2,
    )
    slab(p, "Toe_Pad_Bed", 0, -127, 43, 55, 55, 8, rubber, 2)
    slab(p, "Toe_Contact", 0, -127, 50.4, 50, 30, 2.6, white, 1)
    for k in (-1, 1):
        fastener(p, k * 17, -169, 46.6)
        fastener(p, k * 15, -297, 44.2)
        slab(p, "Toe_Channel", k * 19, -257, 44.4, 4, 51, 1.4, graphite, 0.5)
    fairing(
        p,
        "Toe_Link",
        [(-287, 15, 44, 63), (-241, 21, 44, 73), (-195, 19, 45, 66), (-178, 15, 45, 57)],
        black,
        2,
    )
    fairing(
        p,
        "Toe_Shell",
        [
            (-290, 9, 54, 66),
            (-282, 17, 51, 72),
            (-258, 24, 50, 80),
            (-234, 25, 50, 82),
            (-213, 22, 51, 80),
            (-200, 18, 55, 76),
            (-185, 17, 63, 73),
            (-179, 9, 65, 70),
        ],
        alloy,
        2.8,
    )
    fairing(
        p,
        "Toe_Bezel",
        [(-281, 5, 65, 73), (-262, 12, 75, 82), (-233, 16, 78, 84), (-219, 14, 76, 82), (-211, 6, 75, 80)],
        black,
        0.7,
    )
    fairing(
        p,
        "Toe_Enamel",
        [
            (-278, 4, 71, 74),
            (-259, 10, 79, 82.8),
            (-234, 14, 81, 85),
            (-219, 11, 80, 83),
            (-215, 7, 79, 82),
        ],
        red,
        0.6,
    )
    disc(p, "Toe_Dial", (0, -256, 83.4), 6.4, 1.8, black, count=24)
    for i in range(-2, 3):
        slab(p, "Toe_Indicator", i * 1.85, -256, 84.3, 0.65, 6 if i else 10, 0.25, white, 0.06)
    slab(p, "Toe_Dial_Face", 0, -232, 82.3, 22, 21, 2.9, red, 0.9)
    stamp(p, "LOOK", 0, -235, 85.41, 20, 5.7, black)
    stamp(p, "15", 0, -226, 85.41, 6.6, 4.9, black)
    for k in (-1, 1):
        # Articulated jaws flank the 68 mm toe lug with the lips above it.
        rail(
            p,
            "Toe_Arm",
            [
                ((k * x, y, h), (k * w, 0, 0), (0, 0, d))
                for x, y, h, w, d in [
                    (17, -244, 63, 6, 12),
                    (23, -220, 64, 6, 12),
                    (29, -197, 63, 6, 12),
                    (32, -175, 64, 5, 11),
                    (32, -158, 69, 5, 6),
                ]
            ],
            alloy,
            3,
        )
        rail(
            p,
            "Toe_Lip",
            [
                ((k * x, y, h), (k * w, 0, 0), (0, 0, d))
                for x, y, h, w, d in [
                    (28, -192, 65, 5, 8),
                    (30, -174, 64, 6, 9),
                    (30, -157, 72, 6, 4),
                    (28, -146, 72, 6, 4),
                    (26, -141, 73, 4, 2),
                ]
            ],
            black,
            2,
        )
        disc(p, "Toe_Pin", (k * 25, -264, 64), 4.1, 6, steel, 0, 20)
        disc(p, "Toe_Socket", (k * 28, -264, 64), 2.1, 1, black, 0, 6)
        slab(p, "Jaw_Badge", 26 * k, -240, 58, 5, 36, 15, alloy, 1.3)
        for word, z, width in [("BINDINGS", 68.5, 28), ("LOOK", 63, 21)]:
            lettering(
                p,
                word,
                8,
                red,
                lambda u, v, h, k=k, z=z, width=width: (
                    k * (28.67 + h),
                    -240 + k * (u - 0.5) * width,
                    z + 4 * v,
                ),
                fit=True,
            )


def tube(p, name, points, r, mat):
    rings = []
    for i, pt in enumerate(points):
        t = Vector(points[min(i + 1, len(points) - 1)]) - Vector(points[max(i - 1, 0)])
        u = t.cross(Vector((0, 0, 1))).normalized()
        v = u.cross(t).normalized()
        rings.append([Vector(pt) + r * (u * cos(tau * j / 12) + v * sin(tau * j / 12)) for j in range(12)])
    loft(p, name, rings, mat, 0, True)


def heel(p):
    slab(p, "Rear_Stop", 0, 161, 48, 33, 6, 25, rubber, 1.2)
    slab(p, "Heel_Rail", 0, 211, 37, 51, 223, 7, black, 2)
    slab(p, "Heel_Slider", 0, 229, 43.8, 46, 168, 5, graphite, 1.3)
    slab(p, "Heel_Pad_Bed", 0, 122, 40, 57, 60, 10, black, 2)
    slab(p, "Heel_Contact", 0, 126, 49.7, 54, 42, 3.3, rubber, 1.3)
    for k in (-1, 1):
        for y in (96, 170, 304):
            fastener(p, 18 * k, y, 48 if y > 100 else 41)
        # Stowed brake arms for clipped-in form, independent from the sole.
        points = [
            (k * x, y, h)
            for x, y, h in [
                (21, 132, 45),
                (29, 137, 46),
                (37, 147, 44),
                (42, 165, 37),
                (45, 203, 27),
                (45, 228, 24),
                (45, 256, 24),
            ]
        ]
        tube(p, "Brake_Wire", points, 2.35, steel)
        fairing(
            p,
            "Brake_Tip",
            [(211, 3, 21, 30), (222, 4.7, 17, 30), (259, 5, 16, 29), (266, 4, 18, 28)],
            rubber,
            1.2,
            45 * k,
        )
        for i in range(4):
            slab(p, "Brake_Grip", 45 * k, 230 + i * 7, 28, 9, 2, 1.8, graphite, 0.4)
        rail(
            p,
            "Heel_Fork",
            [
                ((k * x, y, h), (k * w, 0, 0), (0, 0, d))
                for x, y, h, w, d in [
                    (20, 171, 51, 5, 5),
                    (24, 201, 61, 5, 13),
                    (24, 223, 62, 5, 13),
                    (21, 263, 53, 4, 5),
                ]
            ],
            graphite,
            2,
        )
    fairing(
        p,
        "Heel_Core",
        [
            (162, 17, 49, 66),
            (183, 22, 49, 77),
            (208, 25, 52, 81),
            (245, 22, 57, 84),
            (296, 17, 67, 91),
            (319, 12, 76, 89),
        ],
        black,
        2.6,
    )
    # Heel clamp, cut back around the upper part of the lug.
    fairing(
        p,
        "Heel_Jaw",
        [(137, 18, 74, 81), (145, 23, 74, 83), (158, 24, 74, 83), (173, 23, 63, 80), (190, 20, 62, 78)],
        alloy,
        1.9,
    )
    for k in (-1, 1):
        rail(
            p,
            "Heel_Wing",
            [
                ((k * x, y, h), (k * w, 0, 0), (0, 0, d))
                for x, y, h, w, d in [
                    (21, 136, 86, 3, 9),
                    (20, 154, 82, 5, 9),
                    (19, 173, 78, 6, 8),
                    (15, 205, 76, 7, 9),
                    (12, 242, 78, 4, 5),
                ]
            ],
            alloy,
            2.6,
        )
        rail(
            p,
            "Heel_Flash",
            [
                ((k * x, y, h), (k * w, 0, 0), (0, 0, d))
                for x, y, h, w, d in [
                    (17, 180, 79, 2, 3),
                    (19, 202, 78, 4, 6),
                    (17, 230, 75, 4, 6),
                    (16, 267, 80, 3, 6),
                    (11, 308, 83, 3, 8),
                ]
            ],
            red,
            1.8,
        )
        for x, r, m in [(26, 10, black), (29, 7.8, steel), (30.6, 5.8, alloy), (31.6, 3.2, black)]:
            disc(p, "Heel_Axle", (k * x, 205, 66), r, 2.9, m, 0, 24 if r > 4 else 6)
        # Paired spring channels, scale marks and slider end stops.
        disc(p, "Heel_Rod", (k * 13, 271, 59), 3.0, 75, steel, 1, 16)
        for n in range(11):
            disc(p, "Return_Collar", (k * 13, 245 + n * 4.6, 59), 4.9, 2.7, graphite, 1, 14)
        slab(p, "Slide_Stop", k * 13, 303, 48.7, 12, 11, 16, black, 1.7)
        for i in range(6):
            slab(p, "Heel_Scale", 20 * k, 256 + i * 6, 48.72, 3.5 if i % 2 else 5, 1, 0.35, alloy, 0.12)
    fairing(
        p,
        "Heel_Paddle",
        [
            (198, 6, 76, 86),
            (213, 12, 76, 89),
            (247, 15, 78, 92),
            (290, 17, 80, 96),
            (314, 13, 77, 96),
            (324, 9, 77, 92),
        ],
        graphite,
        2.4,
    )
    fairing(
        p,
        "Heel_Cap",
        [(235, 4, 87, 92), (265, 12, 88, 96), (295, 17, 83, 98), (315, 14, 80, 98), (326, 8, 79, 92)],
        red,
        1.6,
    )
    fairing(
        p,
        "Heel_Panel",
        [(202, 6, 83, 87), (222, 11, 85, 91), (267, 11, 91, 98), (289, 6, 94, 99)],
        black,
        1.1,
    )
    for j in range(6):
        slab(p, "Heel_Rib", 0, 224 + j * 6, 91 + j * 0.9, 14, 1.6, 1, graphite, 0.35)
    disc(p, "Heel_Bezel", (0, 305, 98), 9.3, 2, black, count=32)
    disc(p, "Heel_Window", (0, 305, 99), 7.9, 1.7, alloy, count=32)
    stamp(p, "15", 0, 305, 100.05, 8, 6, black)
    stamp(p, "SPX", 0, 274, 98.9, 14, 5.5, white)
    disc(p, "Heel_Retainer", (0, 324, 84), 5, 5, steel, 1, 18)
    disc(p, "Heel_Socket", (0, 326.8, 84), 3.1, 1, black, 1, 6)


def build(side, x):
    p = empty("Ski_" + side, xyz=(x, 0, 0))
    p["model"] = "Hero Athlete FIS GS Factory 188 R22 | RAPGQ01000"
    p["side"] = side
    make_ski(p, side)
    b = empty("Binding_" + side, p, (0, MOUNT, 0))
    b["boot_length_mm"] = BSL
    b["toe_axis"] = "-Y"
    empty("BootSole_" + side, b, (0, 0, SOLE))
    empty("Toe_" + side, b, (0, -BSL / 2, SOLE))
    empty("Heel_" + side, b, (0, BSL / 2, SOLE))
    riser(b)
    toe(b)
    heel(b)


def batch():
    groups = {}
    for obj in bpy.context.scene.objects:
        if obj.type != "MESH" or obj.name.startswith("SkiBody_"):
            continue
        key = obj.name.split(".")[0]
        if key not in ("Toe_Contact", "Heel_Contact"):
            key = "Hardware"
        groups.setdefault((obj.parent, key), []).append(obj)
    bpy.ops.object.select_all(action="DESELECT")
    for (p, name), items in groups.items():
        for obj in items:
            obj.select_set(True)
        bpy.context.view_layer.objects.active = items[0]
        bpy.ops.object.convert(target="MESH")
        if len(items) > 1:
            bpy.ops.object.join()
        obj = bpy.context.object
        obj.name = obj.data.name = name + "_" + p.name[-1]
        bpy.ops.object.select_all(action="DESELECT")


def main():
    global base, top, white, black, steel, red, blue, yellow, graphite, ivory, alloy, rubber
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--blend", type=Path)
    opt = parser.parse_args(sys.argv[sys.argv.index("--") + 1 :])
    bpy.ops.wm.read_factory_settings(use_empty=True)
    top = finish("Race_Top", (0.55, 0.01, 0.02), 0.39, texture="HeroTop.png")
    base = finish("Race_Base", (0.015, 0.017, 0.02), 0.55, texture="HeroBase.png")
    white = finish("AFD", (0.86, 0.88, 0.90))
    ivory = finish("ABS", (0.84, 0.79, 0.68), 0.5)
    black = finish("Anodised", (0.008, 0.009, 0.013), 0.29, 0.24)
    graphite = finish("Graphite", (0.023, 0.026, 0.033), 0.48)
    rubber = finish("Elastomer", (0.013, 0.014, 0.017), 0.70)
    steel = finish("Steel", (0.38, 0.41, 0.43), 0.24, 0.82)
    alloy = finish("Satin_Aluminium", (0.39, 0.415, 0.45), 0.31, 0.66)
    red = finish("Vermilion", (0.58, 0.003, 0.006), 0.32, 0.15)
    blue = finish("Race_Blue", (0.01, 0.16, 0.61))
    yellow = finish("Race_Yellow", (0.99, 0.66, 0.04))
    for side, x in [("L", 190), ("R", -190)]:
        build(side, x)
    if opt.blend:
        opt.blend.parent.mkdir(parents=True, exist_ok=True)
        bpy.ops.file.pack_all()
        bpy.ops.wm.save_as_mainfile(filepath=str(opt.blend.resolve()))
    batch()
    opt.output.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.export_scene.gltf(
        filepath=str(opt.output.resolve()), export_format="GLB", export_apply=True, export_extras=True
    )


if __name__ == "__main__":
    main()
