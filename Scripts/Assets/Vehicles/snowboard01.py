"""XV 156 studio/fit study. Blender 5.3, dimensions below in mm, nose -Y.
Local reference photographs are used as UV sources for internal review only.
"""

import argparse
import itertools
import sys
from math import cos, pi, radians, sin, sqrt, tau
from pathlib import Path

import bmesh
import bpy
from mathutils import Vector

REF = (
    Path(__file__).resolve().parents[3]
    / "Research/Snowboards/Rossignol/XV 156"
)


def metric(p):
    return Vector(p) * 0.001


def empty(name, parent=None, xyz=(0, 0, 0)):
    ob = bpy.data.objects.new(name, None)
    bpy.context.collection.objects.link(ob)
    ob.parent = parent
    ob.location = metric(xyz)
    ob.empty_display_size = 0.016
    return ob


def finish(name, color, roughness, metal=0, photo=None):
    mat = bpy.data.materials.new(name)
    mat.diffuse_color = (*color, 1)
    mat.use_nodes = True
    tree = mat.node_tree
    shader = tree.nodes.get("Principled BSDF")
    shader.inputs["Base Color"].default_value = mat.diffuse_color
    shader.inputs["Roughness"].default_value = roughness
    shader.inputs["Metallic"].default_value = metal
    if photo or name in {"XV_Ink", "XV_Bronze"}:
        # glTF exports the dielectric weight through KHR_materials_specular.
        shader.inputs["Specular IOR Level"].default_value = 0.095
    if photo:
        tex = tree.nodes.new("ShaderNodeTexImage")
        tex.image = bpy.data.images.load(str(REF / photo))
        tex.location = (-380, 300)
        tree.links.new(tex.outputs["Color"], shader.inputs["Base Color"])
    return mat


def part(parent, name, verts, faces, mat, bevel=0, smooth=False, slots=None):
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata([metric(v) for v in verts], [], faces)
    mesh.update()
    for m in mat if slots is not None else [mat]:
        mesh.materials.append(m)
    for f in mesh.polygons:
        if slots is not None:
            f.material_index = slots[f.index]
        f.use_smooth = smooth
    bm = bmesh.new()
    bm.from_mesh(mesh)
    bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
    bm.to_mesh(mesh)
    bm.free()
    ob = bpy.data.objects.new(name, mesh)
    bpy.context.collection.objects.link(ob)
    ob.parent = parent
    if bevel:
        mod = ob.modifiers.new("Mould radius", "BEVEL")
        mod.width = bevel * 0.001
        mod.segments = 1 if bevel < 0.8 else 2 if bevel < 2 else 3
        mod.angle_limit = 0.38
        mod.harden_normals = True
        ob.modifiers.new("Weighted normals", "WEIGHTED_NORMAL")
    return ob


def band(i, j, n):
    return [(i + k, i + (k + 1) % n, j + (k + 1) % n, j + k) for k in range(n)]


def loft(parent, name, rings, mat, bevel=0, smooth=False, loop=False):
    n = len(rings[0])
    end = (len(rings) - 1) * n
    faces = [face for i in range(0, end, n) for face in band(i, i + n, n)]
    if loop:
        faces.extend(band(end, 0, n))
    else:
        faces.extend([tuple(reversed(range(n))), tuple(range(end, end + n))])
    return part(
        parent, name, [v for row in rings for v in row], faces, mat, bevel, smooth
    )


def plate(parent, name, poly, z0, z1, mat, bevel=1):
    return loft(
        parent, name, [[(x, y, z) for x, y in poly] for z in (z0, z1)], mat, bevel
    )


def disc(parent, name, center, radius, thickness, mat, axis=2, count=32):
    def point(t, h):
        v = [radius * cos(t), radius * sin(t), h]
        v[axis], v[2] = v[2], v[axis]
        return Vector(center) + Vector(v)

    return loft(
        parent,
        name,
        [
            [point(i * tau / count, h) for i in range(count)]
            for h in (-thickness / 2, thickness / 2)
        ],
        mat,
        0 if thickness < 0.5 or name == "M6_Bolt" else min(0.6, thickness * 0.24),
    )


def lerp_table(x, rows):
    for (a, u), (b, v) in itertools.pairwise(rows):
        if x <= b:
            return u + (v - u) * (x - a) / (b - a)
    return rows[-1][1]


def section(s):
    # Directional sidecut with rounded transitions to the contact shoulders.
    if s < 215:
        width = max(1.5, 150 * (1 - (1 - s / 215) ** 2.24) ** 0.66)
    elif s > 1355:
        width = 58 + 87 * sqrt(max(0, 1 - ((s - 1355) / 205) ** 2.75))
    else:
        t = (s - 828) / (613 if s < 828 else 527)
        width = (
            127.5 + (22.5 if t < 0 else 17.5) * t * t * (1 - abs(t) ** 12 / 7) * 7 / 6
        )
    if s < 215:
        z = 57 * ((215 - s) / 215) ** 2.32
    elif s > 1355:
        z = 39 * ((s - 1355) / 205) ** 2.45
    else:
        z = 6.3 * sin(pi * (s - 215) / 1140) ** 2
    thick = 10.4 - 5.2 * (abs(s - 780) / 780) ** 2.8
    return width, z, thick


# Measured photo landmarks, in pixels, from top to bottom. Six 2x4 rows
# per foot. Independent base registration avoids mirroring the typography.
TOP = [
    (0, 22),
    (215, 605),
    (480, 1448),
    (500, 1499),
    (520, 1551),
    (540, 1603),
    (560, 1655),
    (580, 1708),
    (1040, 2865),
    (1060, 2915),
    (1080, 2965),
    (1100, 3013),
    (1120, 3060),
    (1140, 3107),
    (1355, 3630),
    (1560, 4066),
]
TOP_EDGE = [
    (22, 19),
    (40, 79),
    (80, 142),
    (120, 193),
    (160, 233),
    (200, 266),
    (240, 294),
    (280, 316),
    (320, 336),
    (360, 349),
    (400, 361),
    (480, 375),
    (600, 384),
    (800, 375),
    (1000, 360),
    (1400, 332),
    (1800, 316),
    (2200, 312),
    (2500, 305),
    (2800, 309),
    (3200, 324),
    (3570, 345),
    (3690, 344),
    (3770, 336),
    (3850, 318),
    (3930, 288),
    (3970, 263),
    (4010, 231),
    (4050, 190),
    (4066, 158),
]
BASE_EDGE = [
    (20, 38),
    (40, 98),
    (80, 170),
    (120, 225),
    (160, 266),
    (200, 297),
    (240, 320),
    (280, 339),
    (320, 354),
    (400, 373),
    (520, 383),
    (800, 372),
    (1200, 349),
    (1600, 330),
    (2200, 320),
    (2600, 325),
    (3000, 335),
    (3400, 355),
    (3650, 364),
    (3770, 351),
    (3850, 327),
    (3930, 276),
    (3970, 230),
    (3996, 182),
]


def uv(s, u, top):
    if top:
        row = lerp_table(s, TOP)
        span = lerp_table(row, TOP_EDGE)
        # Keep the insert columns precisely centred under their ferrules.
        weight = max(0, 1 - min(abs(s - 530), abs(s - 1090)) / 210)
        center = 400 + 3 * weight
        pitch = lerp_table(s, [(0, 52), (580, 52), (1040, 50), (1140, 49), (1560, 49)])
        px = u * span + weight * min(1, abs(u) * 6.5) * (1 - abs(u)) ** 2 * (
            pitch - span * 20 / section(s)[0]
        ) * 1.4 * (1 if u > 0 else -1)
        return ((center - px) / 800, 1 - row / 4092)
    row = 20 + s * 3976 / 1560
    return ((398 + u * lerp_table(row, BASE_EDGE)) / 800, 1 - row / 4020)


def board(root):
    stations = sorted(
        set(range(0, 1561, 5)) | {1, 2, 3, 7, 12, 828, 1553, 1557, 1558, 1559}
    )
    n = 16
    verts, faces, slots, coords = [], [], [], []
    # Top and base are separate UV islands joined by a continuous stepped rim.
    for top in (False, True):
        for s in stations:
            w, z, t = section(s)
            for j in range(n + 1):
                u = j * 2 / n - 1
                end = max(0, (s - 1490) / 70) ** 2
                y = (
                    s
                    - 780
                    - 11 * (1 - u * u) * end
                    + 1.5 * max(0, 1 - s / 12)
                    - 1.5 * end
                )
                # Fade the lifted edges into the point of the nose.
                roll = (
                    2.4
                    * u**4
                    * max(0, (abs(s - 780) - 600) / 180) ** 2
                    * min(1, s / 42)
                )
                verts.append(
                    (u * (w - min(1.5, w * 0.2)), y, z + roll + (t if top else 0))
                )
                coords.append(uv(s, u, top))
                if j and s:
                    k = len(verts) - 1
                    faces.append((k - n - 2, k - n - 1, k, k - 1))
                    slots.append(int(top))
    count = len(verts) // 2
    rim = [
        *range(n),
        *range(n, count - n - 1, n + 1),
        *range(count - 1, count - n - 1, -1),
        *range(count - n - 1, 0, -n - 1),
    ]
    layers = [rim]
    for offset, height in [(1.5, 0), (1.5, 1.5), (1.1, -1.7), (0.85, -0.7)]:
        layers.append([])
        for i in rim:
            x, y, z = verts[i]
            if i <= n:
                y -= offset
            elif i >= count - n - 1:
                y += offset
            elif i % (n + 1) in (0, n):
                x += (1 if x > 0 else -1) * min(offset, abs(x) * 0.25)
            if height < 0:
                z = verts[i + count][2]
            layers[-1].append(len(verts))
            verts.append((x, y, z + height))
    layers.append([i + count for i in rim])
    for a, b, m in zip(layers, layers[1:], (2, 2, 3, 4, 3)):
        for k in range(len(rim)):
            faces.append((a[k - 1], a[k], b[k], b[k - 1]))
            slots.append(m)
    deck = part(
        root, "XV_Deck", verts, faces, [base, topcoat, steel, wall, flax], slots=slots
    )
    mesh = deck.data
    channel = mesh.uv_layers.new(name="Registered")
    for f in mesh.polygons:
        if f.material_index < 2:
            f.use_smooth = True
            for k in f.loop_indices:
                channel.data[k].uv = coords[mesh.loops[k].vertex_index]
    tail_print(root)
    for center in (530, 1090):
        for s in range(center - 50, center + 51, 20):
            _, z, h = section(s)
            for x in (-20, 20):
                profile = [
                    (5.2, -0.35),
                    (5.2, 0.38),
                    (4.85, 0.62),
                    (3.6, 0.62),
                    (2.9, 0.24),
                    (2.9, -0.35),
                ]
                loft(
                    root,
                    "Insert_Rim",
                    [
                        [
                            (
                                x + r * cos(i * tau / 24),
                                s - 780 + r * sin(i * tau / 24),
                                z + h + dz,
                            )
                            for r, dz in profile
                        ]
                        for i in range(24)
                    ],
                    steel,
                    loop=True,
                )
                disc(
                    root,
                    "Insert_Recess",
                    (x, s - 780, z + h + 0.05),
                    3.05,
                    0.29,
                    black,
                    count=24,
                )
    return deck


def tail_print(root):
    """Rebuild the 156 marking in geometry so the shared 159 photo cannot show through."""
    ink = finish("XV_Bronze", (0.74, 0.45, 0.17), 0.54, 0.14)
    ground = finish("XV_Ink", (0.009, 0.023, 0.038), 0.61)

    # Local u is right and v is up when the board nose is at twelve o'clock.
    def surface(u, v, h):
        s = 1226 - v
        _, z, t = section(s)
        return (79 - u, s - 780, z + t + h)

    # Lay narrow strips along the camber. The inlay only covers the donor label.
    rows = []
    for v in range(-22, 23, 2):
        w = 42 - max(0, abs(v) - 20)
        rows.append(
            [
                surface(u, v, h)
                for u, h in [(-w, -0.14), (w, -0.14), (w, 0.18), (-w, 0.18)]
            ]
        )
    loft(root, "Size_Inlay", rows, ground)
    for word, left, mid, width, height in [
        ("ROSSIGNOL", -37, 15, 46, 6),
        ("156_CM", 1, 4.6, 32, 11.1),
        ("XAVIER DE LE RUE", -37, -5.4, 73, 4.4),
    ]:

        def place(u, v, h, left=left, mid=mid, width=width, height=height):
            return surface(left + width * u, mid + height * v, 0.34 + h * 0.32)

        lettering(root, word, 10, ink, place, fit=True)

    def mark(poly):
        loft(
            root,
            "Size_Mark",
            [[surface(x, y, h) for x, y in poly] for h in (0.24, 0.41)],
            ink,
        )

    mark(
        [
            (-37, 10),
            (-31, 10),
            (-28, 6.6),
            (-25, 10),
            (-19, 10),
            (-25, 4.6),
            (-19, -0.8),
            (-25, -0.8),
            (-28, 2.5),
            (-31, -0.8),
            (-37, -0.8),
            (-32, 4.6),
        ]
    )
    mark(
        [
            (-19, 10),
            (-12.8, 10),
            (-9.6, 3.2),
            (-6.4, 10),
            (-0.2, 10),
            (-6, -0.8),
            (-13, -0.8),
        ]
    )
    for index in range(5):
        x = -33 + index * 9.5
        if index < 4:
            d = 1 if index % 2 == 0 else -1
            loop = [(0, 3.5 * d), (-3.4, -3 * d), (3.4, -3 * d)]
        else:
            loop = [
                (3.25 * cos(i * tau / 24), 3.25 * sin(i * tau / 24)) for i in range(24)
            ]
        loft(
            root,
            "Terrain_Icon",
            [
                [
                    surface(x + u * k, -14 + v * k, h)
                    for k, h in [(1, 0.21), (0.75, 0.21), (0.75, 0.38), (1, 0.38)]
                ]
                for u, v in loop
            ],
            ink,
            loop=True,
        )
        if index in (0, 3, 4):
            r = 1.32 if index == 4 else 0.97
            mark(
                [
                    (x + r * cos(i * tau / 10), -14 + r * sin(i * tau / 10))
                    for i in range(10)
                ]
            )


def rail(parent, name, path, mat, bevel=1):
    """Sweep a rounded rectangular profile along a 3D path.
    Each row has a centre and two section half-vectors.
    """
    return loft(
        parent,
        name,
        [
            [
                Vector(p) + a * Vector(u) + b * Vector(v)
                for a, b in [(-1, -1), (1, -1), (1, 1), (-1, 1)]
            ]
            for p, u, v in path
        ],
        mat,
        bevel,
        True,
    )


def lettering(p, text, size, mat, mapping, fit=False):
    """Project small pieces of raised type onto their moulded support."""
    curve = bpy.data.curves.new("Stamp", "FONT")
    curve.body = text
    curve.size = size
    curve.align_x = "CENTER"
    curve.align_y = "CENTER"
    curve.extrude = 0.15
    curve.resolution_u = 5
    obj = bpy.data.objects.new("Stamp", curve)
    bpy.context.collection.objects.link(obj)
    obj.parent = p
    mesh = bpy.data.meshes.new_from_object(
        obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
    )
    bpy.data.objects.remove(obj, do_unlink=True)
    bpy.data.curves.remove(curve)
    if fit:
        xmin = min(v.co.x for v in mesh.vertices)
        xmax = max(v.co.x for v in mesh.vertices)
        ymin = min(v.co.y for v in mesh.vertices)
        ymax = max(v.co.y for v in mesh.vertices)
    for v in mesh.vertices:
        if fit:
            v.co.x = (v.co.x - xmin) / (xmax - xmin)
            v.co.y = (v.co.y - ymin) / (ymax - ymin) - 0.5
        v.co = metric(mapping(*v.co))
    stamp = bpy.data.objects.new("Stamp_" + text, mesh)
    bpy.context.collection.objects.link(stamp)
    stamp.parent = p
    mesh.materials.append(mat)


def highback(p):
    # Wrap-around heel hoop, split shell, padded crown and lean adjuster.
    hoop = []
    for i in range(41):
        a = pi * i / 40
        hoop.append(
            (
                (-88 - 78 * sin(a), 65 * cos(a), 52 + 13 * sin(a)),
                (-5 * sin(a), 5 * cos(a), 0),
                (0, 0, 13),
            )
        )
    rail(p, "Heel_Hoop", hoop, alloy, 3)
    # Single continuous thermoformed shell around the teardrop vent.
    rows = [
        (54, 59, 0),
        (66, 62, 0),
        (78, 61, 0),
        (91, 57, 0),
        (108, 52, 0),
        (118, 50, 0),
        (120, 49, 5),
        (124, 48, 10),
        (133, 46, 15),
        (147, 47, 20),
        (162, 50, 27),
        (175, 55, 33),
        (186, 59, 37),
        (195, 61, 38),
        (202, 62, 34),
        (208, 62, 25),
        (211, 61, 15),
        (212, 61, 0),
        (220, 59, 0),
        (230, 54, 0),
        (241, 46, 0),
        (247, 39, 0),
        (251, 29, 0),
        (253, 15, 0),
    ]
    for pad in (False, True):
        verts, faces = [], []
        lookup = {}

        def point(y, z, pad=pad, lookup=lookup, verts=verts):
            center = -163 + max(0, 94 - z) * 0.19 + max(0, z - 100) * 0.24
            x = center + 0.008 * y * y
            key = (x, y, z)
            if key not in lookup:
                lookup[key] = len(verts)
                verts.append((x + (8 if pad else 0), y, z))
            return lookup[key]

        for side in (-1, 1):
            previous = []
            for z, w, hole in rows:
                line = [point(side * (hole + (w - hole) * j / 7), z) for j in range(8)]
                if previous:
                    for j in range(7):
                        faces.append(
                            (previous[j], previous[j + 1], line[j + 1], line[j])
                        )
                previous = line
        shell = part(
            p,
            "Highback_Pad" if pad else "Highback",
            verts,
            faces,
            foam if pad else nylon,
            smooth=True,
        )
        sub = shell.modifiers.new("Contour", "SUBSURF")
        sub.levels = sub.render_levels = 1
        solid = shell.modifiers.new("Shell", "SOLIDIFY")
        solid.thickness = 0.008 if pad else 0.009
        solid.offset = 0
        radius = shell.modifiers.new("Edge", "BEVEL")
        radius.width = 0.0018
        radius.segments = 2
    rail(
        p,
        "Lean_Carriage",
        [
            ((-166, 0, 78), (6, 0, 0), (0, 19, 0)),
            ((-168, 0, 86), (8, 0, 0), (0, 22, 0)),
            ((-167, 0, 94), (8, 0, 0), (0, 16, 0)),
            ((-161, 0, 116), (6, 0, 0), (0, 12, 0)),
        ],
        rubber,
        3,
    )
    # An actual opening through the lever, seen through the highback window.
    loop = []
    for i in range(32):
        a = tau * i / 32
        y, z = cos(a), sin(a)
        loop.append(
            [
                (-173 + dx + (z * 22 + 41) * 0.24, y * ry, 126 + z * rz)
                for dx, ry, rz in [
                    (-5, 14, 25),
                    (-5, 8.5, 11),
                    (5, 8.5, 11),
                    (5, 14, 25),
                ]
            ]
        )
    loft(p, "Lean_Lever", loop, nylon, 1.35, True, True)
    for i in range(4):
        disc(p, "Lean_Index", (-170 + i * 0.55, 0, 104 + i * 3), 0.92, 13, trim, 1, 10)
    for k in (-1, 1):
        x = k * 10
        d = k * 4.5
        loft(
            p,
            "Heel_Engraving",
            [
                [
                    (-171.3 + 0.006 * y * y + dx, y, z)
                    for dx, y, z in [
                        (0, x + u, 65 + v),
                        (0.28, x + u, 65 + v),
                        (0.28, x + u * 0.68, 65 + v * 0.68),
                        (0, x + u * 0.68, 65 + v * 0.68),
                    ]
                ]
                for u, v in [(-5, -d), (0, d), (5, -d)]
            ],
            steel,
            loop=True,
        )
    for side in (-1, 1):
        for r, y, th, m in [(11, 70, 9, nylon), (7, 75, 3, steel), (4, 77, 2, rubber)]:
            disc(p, "Pivot", (-88, side * y, 52), r, th, m, 1, 6 if r == 4 else 28)
    for i, word in enumerate(["XAVIER", "DE LE", "RUE"]):

        def crown(u, v, h, i=i):
            z = 237 - 7 * i + v
            y = -u - 19
            return -168.15 + 0.24 * (z - 100) + 0.008 * y * y - h, y, z

        lettering(p, word, 8.4, alloy, crown)


def arc(a, ankle):
    h = sin(a)
    return Vector(
        (
            (-88 + 71 * h) if ankle else (96 + 13 * h),
            -68 * cos(a),
            (52 + 119 * h) if ankle else (21 + 89 * h),
        )
    )


def strap(p, ankle, outer):
    # Follow a common curved centreline for the pads, seam, ladder and buckle.
    def frame(a):
        v = (arc(a + 0.001, ankle) - arc(a - 0.001, ankle)).normalized()
        u = Vector((1, 0, -0.60 if ankle else -0.15)).normalized()
        return u, v, u.cross(v).normalized()

    def pos(a, offset, rise):
        u, _v, w = frame(a)
        return arc(a, ankle) + u * offset + w * rise

    def strip(name, start, stop, offset, w, h, depth, mat, bevel, taper=0):
        path = []
        for i in range(25):
            a = start + (stop - start) * i / 24
            u, _v, normal = frame(a)
            path.append(
                (pos(a, offset, h), u * (w + taper * sin(i * pi / 24)), normal * depth)
            )
        rail(p, name, path, mat, bevel)

    def angle(a):
        return a if outer < 0 else pi - a

    # Cut clear openings in the inside ladder instead of painting on black rectangles.
    strip("Webbing", angle(0), angle(pi - 0.70), 0, 10, 0, 3.2, rubber, 1.3)
    for side in (-1, 1):
        strip(
            "Ladder_Edge",
            angle(pi),
            angle(pi - 0.72),
            side * 7,
            3.3,
            0,
            3.2,
            rubber,
            0.9,
        )
    for i in range(5):
        t = 0.105 if ankle else 0.13
        a = angle(pi - 0.10 - i * t)
        u, v, normal = frame(a)
        rail(
            p,
            "Ladder_Rung",
            [
                (pos(a, x, 0), v * (3.55 if ankle else 3.1), normal * 3.18)
                for x in (-4.5, 4.5)
            ],
            rubber,
            0.8,
        )
    # Snap keeper across the adjustment end of the ladder.
    a = angle(pi - 0.695)
    u, v, normal = frame(a)
    for k in (-1, 1):
        rail(
            p,
            "Keeper",
            [(pos(a, 11 * k, h), v * 11, u * 1.5) for h in (2, 10)],
            nylon,
            1,
        )
    rail(
        p,
        "Keeper_Cap",
        [(pos(a, x, 10), v * 10, normal * 1.9) for x in (-12, 12)],
        nylon,
        1.3,
    )
    for d in (-4, 4):
        rail(
            p,
            "Thumb_Grip",
            [(pos(a, x, 12) + v * d, v * 0.85, normal * 0.72) for x in (-6, 6)],
            trim,
            0.4,
        )

    w = 26 if ankle else 14
    bulge = 14 if ankle else 8
    strip("Cushion", 0.59, pi - 0.59, 0, w, -3, 6, foam, 3, bulge)
    strip("Strap_Skin", 0.60, pi - 0.60, 0, w, 3, 3, nylon, 2.5, bulge)
    # Thread follows the moulded edge in short, tapered segments.
    stitches = []
    faces = []
    for side in (-1, 1):
        count = 42 if ankle else 34
        for i in range(count):
            start = len(stitches)
            for j in (0.08, 0.77):
                t = (i + j) / count
                a = 0.62 + (pi - 1.24) * t
                edge = side * (w + bulge * sin(pi * t) - 4.65)
                for x, h in [(-0.39, 5.9), (0.39, 5.9), (0, 6.45)]:
                    stitches.append(pos(a, edge + x, h))
            faces.extend(band(start, start + 3, 3))
            faces.extend(
                [(start, start + 1, start + 2), (start + 3, start + 4, start + 5)]
            )
    part(p, "Lockstitch", stitches, faces, trim)
    if ankle:
        # Sample each embossed stroke along the curve. Straight font triangles
        # otherwise disappear through the convex centre of the strap.
        for x0, x1 in [(-17, -2), (-2, -17), (1, 8), (16, 9)]:
            path = []
            for j in range(11):
                t = j / 10
                a = pi / 2 + (x0 + (x1 - x0) * t) / 68
                u, v, normal = frame(a)
                cross = (v * 14 - u * (x1 - x0)).normalized()
                path.append((pos(a, 11 + 14 * t, 6.2), cross * 1.75, normal * 0.48))
            rail(p, "XV_Emboss", path, trim, 0.28)
        for k in (-1, 1):
            start = 0.425 if k < 0 else pi - 0.425
            stop = 0.795 if k < 0 else pi - 0.795
            strip("Ankle_Wing", start, stop, 0, 19, -4.1, 4.2, foam, 2.8, 10)
            # Recess marks on the exposed portions of the two soft pads.
            holes, panels = [], []
            for row in range(4):
                a = start + (stop - start) * (0.10 + 0.097 * row)
                for col in (-20, -15, 15, 20):
                    i = len(holes)
                    for j in range(8):
                        theta = tau * j / 8
                        holes.append(
                            pos(a + 0.007 * sin(theta), col + 0.85 * cos(theta), 0.35)
                        )
                    panels.append(tuple(range(i, i + 8)))
            part(p, "Pad_Dimples", holes, panels, rubber)
    for side in (-1, 1):
        piping = []
        for i in range(25):
            a = 0.60 + (pi - 1.2) * i / 24
            u, v, normal = frame(a)
            edge = side * (w + bulge * sin(pi * i / 24) - 2.4)
            piping.append((pos(a, edge, 5.6), u * 0.84, normal * 0.85))
        rail(p, "Piping", piping, trim, 0.5)

    # Buckles face the outside of the respective foot.
    step = 0.030 if ankle else 0.047
    for i in range(12):
        a = angle(0.09 + step * i)
        u, v, normal = frame(a)
        rail(
            p,
            "Ratchet_Tooth",
            [(pos(a, t, 3.6), v * 1.05, normal * 1.1) for t in (-8, 8)],
            nylon,
            0.45,
        )
    a = angle(0.68)
    u, v, normal = frame(a)
    pivot = pos(a, 0, 9)
    for k in (-1, 1):
        rail(
            p,
            "Buckle_Frame",
            [
                (pivot + u * k * r + v * d + normal * z, u * 2.4, normal * 3.7)
                for d, r, z in [(-26, 8, 1), (-17, 13, 4), (14, 13, 6), (25, 9, 4)]
            ],
            alloy,
            1.5,
        )
    for d, r, z in [(-24, 9, 2), (4, 13, 6), (23, 10, 4)]:
        rail(
            p,
            "Buckle_Bridge",
            [
                (pivot + u * k * r + v * d + normal * z, v * 2.4, normal * 3.6)
                for k in (-1, 1)
            ],
            alloy,
            1.2,
        )
    rail(
        p,
        "Release",
        [
            (pivot + v * d + normal * z, u * 7, normal * 3)
            for d, z in [(-22, 4), (-15, 8), (1, 6)]
        ],
        rubber,
        1.8,
    )
    # The ratchet axis is parallel to the width of the ladder.
    for k in (-1, 1):
        loft(
            p,
            "Ratchet_Axle",
            [
                [
                    pivot
                    + u * k * x
                    + v * (3 + 2.5 * cos(i * tau / 12))
                    + normal * (6 + 2.5 * sin(i * tau / 12))
                    for i in range(12)
                ]
                for x in (12, 16.5)
            ],
            steel,
            0.4,
        )


def binding(root, front, face):
    end = "Front" if front else "Rear"
    foot = "L" if front == (face == 1) else "R"
    y = -240 if front else 300
    _, z, t = section(y + 780)
    p = empty("Binding_" + end, root, (0, y, z + t))
    p.rotation_euler.z = radians(
        (180 if face > 0 else 0) + (14 if front else -14) * face
    )
    p["foot"] = foot
    p["local_toe"] = "+X"
    empty("BootSole_" + end, p, (0, 0, 29))
    empty("Toe_" + end, p, (145, 0, 29))
    empty("Heel_" + end, p, (-145, 0, 29))
    # Flexible gasket conforms to the curved topsheet at the underside.
    outline = [
        (-135, -28),
        (-123, -48),
        (-92, -57),
        (101, -57),
        (127, -46),
        (134, -24),
        (134, 24),
        (127, 46),
        (101, 57),
        (-92, 57),
        (-123, 48),
        (-135, 28),
    ]
    angle = p.rotation_euler.z

    def offset(x, b):
        _, h, d = section(780 + y + x * sin(angle) + b * cos(angle))
        return h + d - z - t

    loft(
        p,
        "Gasket",
        [
            [(x, b, offset(x, b) - 0.35) for x, b in outline],
            [(x, b, 4) for x, b in outline],
        ],
        rubber,
        0.55,
    )
    plate(p, "Chassis", outline, 4, 15, nylon, 3)
    for side in (-1, 1):
        rail(
            p,
            "Side_Spar",
            [
                ((x, side * 58, h), (0, 5, 0), (0, 0, d))
                for x, h, d in [
                    (-121, 26, 15),
                    (-90, 34, 20),
                    (-69, 30, 19),
                    (-40, 24, 14),
                    (32, 17, 10),
                    (80, 16, 9),
                    (98, 18, 13),
                    (124, 12, 7),
                ]
            ],
            nylon,
            3,
        )
        disc(p, "Toe_Pin", (96, side * 64, 21), 7, 12, nylon, 1)
        disc(p, "Toe_Axle", (96, side * 71, 21), 4, 2, steel, 1)
        lettering(
            p,
            "ROSSIGNOL",
            9,
            alloy,
            lambda u, v, h, side=side: (60 - side * u, side * (63.13 + h), 16 + v),
        )
    for k in (-1, 1):
        plate(
            p,
            "EVA",
            [
                (k * x, y1)
                for x, y1 in [
                    (36, -49),
                    (105, -49),
                    (130, -39),
                    (139, -19),
                    (139, 19),
                    (130, 39),
                    (105, 49),
                    (36, 49),
                ]
            ],
            15,
            29,
            foam,
            4,
        )
        for j in range(9):
            x = k * (49 + j * 9)
            rail(
                p,
                "Grip_Sipe",
                [
                    ((x + abs(b) * k * 0.17, b, 28.55), (1.25, 0, 0), (0, 0, 0.45))
                    for b in (-33, 0, 33)
                ],
                trim,
                0.3,
            )
    disc(p, "Index_Ring", (0, 0, 19), 44, 8, rubber, 2, 64)
    disc(p, "Mount_Disc", (0, 0, 23), 39, 4, nylon, 2, 64)
    for i in range(36):
        a = i * pi / 18
        rail(
            p,
            "Scale",
            [
                (
                    (r * cos(a), r * sin(a), 25),
                    (-0.45 * sin(a), 0.45 * cos(a), 0),
                    (0, 0, 0.19),
                )
                for r in (33 if i % 3 == 0 else 35, 38)
            ],
            alloy,
            0,
        )
    for x in (-20, 20):
        for b in (-20, 20):
            # Disc is indexed to the board, independent of the boot angle.
            c = x * cos(angle) + b * sin(angle)
            d = b * cos(angle) - x * sin(angle)
            disc(p, "M6_Bolt", (c, d, 11), 3, 30, steel)
            disc(p, "M6_Washer", (c, d, 25.6), 6.1, 1.5, alloy)
            disc(p, "M6_Head", (c, d, 26.7), 4.8, 1.6, steel)
            disc(p, "M6_Socket", (c, d, 27.5), 2.45, 0.3, rubber, 2, 6)
    highback(p)
    for ankle in (True, False):
        strap(p, ankle, 1 if foot == "L" else -1)


def batch_export_meshes():
    """Bake display meshes only. Keep each binding in its own local space."""
    groups = {}
    for obj in bpy.context.scene.objects:
        if obj.type != "MESH" or obj.name == "XV_Deck":
            continue
        # Keep the geometry used for fit measurements independently identifiable.
        prefix = obj.name.split(".")[0]
        if prefix in {"EVA", "M6_Bolt", "Insert_Rim"}:
            name = prefix
        elif obj.parent.name.startswith("Binding_"):
            name = "XV_Hardware"
        else:
            name = "XV_Decals"
        groups.setdefault((obj.parent, name), []).append(obj)

    bpy.ops.object.select_all(action="DESELECT")
    for (parent, name), parts in groups.items():
        for obj in parts:
            obj.select_set(True)
        bpy.context.view_layer.objects.active = parts[0]
        bpy.ops.object.convert(target="MESH")
        bpy.ops.object.join()
        result = bpy.context.object
        result.name = result.data.name = (
            name + "_" + parent.name.removeprefix("Binding_")
        )
        bpy.ops.object.select_all(action="DESELECT")


def main():
    global topcoat, base, steel, alloy, wall, flax, nylon, rubber, foam, trim, black
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--goofy", action="store_true")
    parser.add_argument("--blend", type=Path)
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1 :])
    bpy.ops.wm.read_factory_settings(use_empty=True)
    topcoat = finish("XV_Clearcoat", (0.1, 0.2, 0.3), 0.50, photo="01-topsheet.jpg")
    base = finish("XV_Sintered", (0.04, 0.1, 0.14), 0.51, photo="02-base.jpg")
    steel = finish("Ground_Steel", (0.33, 0.37, 0.40), 0.26, 0.79)
    alloy = finish("Brushed_Aluminium", (0.67, 0.65, 0.61), 0.31, 0.58)
    wall = finish("Ivory_ABS", (0.81, 0.75, 0.61), 0.48)
    flax = finish("Core_Ply", (0.38, 0.25, 0.14), 0.49)
    nylon = finish("Graphite_PA", (0.019, 0.020, 0.023), 0.39)
    rubber = finish("Rubber", (0.009, 0.010, 0.012), 0.58)
    foam = finish("Microcell_EVA", (0.032, 0.033, 0.036), 0.8)
    trim = finish("Emboss", (0.063, 0.065, 0.068), 0.55)
    black = finish("Recess", (0.002, 0.002, 0.002), 0.75)
    root = empty("Snowboard01")
    root["model"] = "Rossignol XV 156 | RENV101000 | internal fit study"
    root["stance"] = "Goofy" if args.goofy else "Regular"
    root["stance_cm"] = 54
    root["setback_cm"] = 3
    board(root)
    face = -1 if args.goofy else 1
    for front in (True, False):
        binding(root, front, face)
    for label, y in [("Nose", -730), ("Waist", 0), ("Tail", 730)]:
        w, z, t = section(780 + y)
        for edge, k in [("Toe", -face), ("Heel", face)]:
            empty(
                "Grab_" + label + "_" + edge,
                root,
                (k * w, y, z + t / 2 + 2.4 * max(0, (abs(y) - 600) / 180) ** 2),
            )
    args.output.parent.mkdir(parents=True, exist_ok=True)
    if args.blend:
        args.blend.parent.mkdir(parents=True, exist_ok=True)
        bpy.context.preferences.filepaths.save_version = 0
        bpy.ops.file.pack_all()
        bpy.ops.wm.save_as_mainfile(filepath=str(args.blend.resolve()))
    batch_export_meshes()
    bpy.ops.export_scene.gltf(
        filepath=str(args.output.resolve()),
        export_format="GLB",
        export_apply=True,
        export_extras=True,
        export_image_format="AUTO",
    )


if __name__ == "__main__":
    main()
