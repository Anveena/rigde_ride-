"""Bike01 second generation. S3 high, neutral reach. All stations in mm.
Run from the repository root in Blender. Reuse only fabrication primitives
and reference artwork from the previous generator. No mesh import.
"""

import argparse
import itertools
import math
import sys
import tempfile
from pathlib import Path

import bmesh
import bpy
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree

sys.path.insert(0, str(Path(__file__).resolve().parent))

from bike01 import (
    anchor,
    batch_export_meshes,
    box,
    decal,
    gear,
    material,
    mesh,
    radial,
    ring,
    rod,
    sweep,
)
from bike01_paint import finish, lacquer_mark

X, Y, Z = (Vector(v) for v in Matrix.Identity(3))
HEAD = math.cos(math.radians(62.5)) * Y + math.sin(math.radians(62.5)) * Z
POST = 0.406737 * Y + 0.913545 * Z
ORIGINS = {}


def p(forward, up, right=0):
    return Vector((-right, -forward, up)) / 1000


def pivot(name, parent, center, axis=None):
    node = anchor(name, parent)
    ORIGINS[node] = center
    node.empty_display_size = 0.015
    if axis is not None:
        node["axis_blender"] = list(axis)
        node.empty_display_type = "ARROWS"
    return node


def set_origins():
    # Model in a shared jig, then preserve geometry when inserting local pivots.
    for node, center in ORIGINS.items():
        node.location = center - ORIGINS.get(node.parent, Vector())
        for obj in node.children:
            if obj.type == "MESH":
                obj.data.transform(Matrix.Translation(-center))


def round_tube(name, stations, mat, parent, sides=20):
    """Transport the radial frame through bends without switching reference axes."""
    points = [station[0] for station in stations]
    vertices, faces = [], [tuple(reversed(range(sides)))]
    tangent = (points[1] - points[0]).normalized()
    across = tangent.orthogonal().normalized()
    for i, (point, radius) in enumerate(stations):
        direction = (points[min(i + 1, len(points) - 1)] - points[max(i - 1, 0)]).normalized()
        across = tangent.rotation_difference(direction) @ across
        tangent = direction
        normal = tangent.cross(across)
        for j in range(sides):
            angle = math.tau * j / sides
            vertices.append(point + radius * (across * math.cos(angle) + normal * math.sin(angle)))
            if i:
                a, b = (i - 1) * sides + j, (i - 1) * sides + (j + 1) % sides
                faces.append((a, b, b + sides, a + sides))
    faces.append(tuple(range(len(vertices) - sides, len(vertices))))
    obj = mesh(name, vertices, faces, mat, parent)
    obj.data.polygons[0].use_smooth = obj.data.polygons[-1].use_smooth = False
    return obj


def hose(name, points, radius, mat, parent):
    stations = []
    for i, (b, c) in enumerate(itertools.pairwise(points)):
        a, d = points[max(i - 1, 0)], points[min(i + 2, len(points) - 1)]
        for step in range(8):
            t = step / 8
            point = b.lerp(c, t * t * (3 - 2 * t)) + ((c - a) * (1 - t) - (d - b) * t) * (0.5 * t * (1 - t))
            stations.append((point, radius))
    stations.append((points[-1], radius))
    return round_tube(name, stations, mat, parent, 14)


def tube(parent, name, mat, stations, shape=0.8):
    return sweep(name, [(p(*pos), w / 1000, h / 1000) for pos, w, h in stations], mat, parent, 24, shape)


def fuse(parts, name, size, iterations):
    bpy.ops.object.select_all(action="DESELECT")
    for obj in parts:
        obj.select_set(True)
    obj = parts[0]
    bpy.context.view_layer.objects.active = obj
    bpy.ops.object.join()
    obj.name = name
    obj.data.remesh_voxel_size = size
    bpy.ops.object.voxel_remesh()
    for kind in ("SMOOTH", "DECIMATE"):
        mod = obj.modifiers.new(kind, kind)
        if kind == "SMOOTH":
            mod.factor, mod.iterations = 0.95, iterations
        else:
            mod.ratio = 0.24
        bpy.ops.object.modifier_apply(modifier=mod.name)
    bpy.ops.object.shade_smooth()
    obj.select_set(False)
    return obj


def bore(obj, origin, axis, depth):
    """Cut the physical post socket before projecting the frame artwork."""
    cutter = sleeve(obj.parent, "Bore", origin, axis, [(-depth, 15.75), (20, 15.75)], black, 64)
    mod = obj.modifiers.new("Seatpost bore", "BOOLEAN")
    mod.operation = "DIFFERENCE"
    mod.object = cutter
    bpy.context.view_layer.objects.active = obj
    bpy.ops.object.modifier_apply(modifier=mod.name)
    bpy.data.objects.remove(cutter, do_unlink=True)


def sleeve(parent, name, origin, axis, profile, mat, sides=32):
    return sweep(
        name, [(origin + axis * (t * 0.001), r * 0.001, r * 0.001) for t, r in profile], mat, parent, sides
    )


def bolt(parent, center, sign, radius=8):
    axis = -sign * X
    sleeve(parent, "Machined washer", center, axis, [(-4, radius), (0, radius), (1, radius * 0.85)], metal)
    sleeve(parent, "Socket", center, axis, [(1, radius * 0.48), (1.2, radius * 0.48)], black, 6)


def lettering(parent, surface, label, contours, start, end, height, mat):
    """Conform traced geometry to the right side with a small print offset."""
    up = (end - start).cross(X).normalized()
    vertices, faces = [], []
    for polygon in contours:
        base = len(vertices)
        vertices.extend(start.lerp(end, u / 760) + up * ((33 - v) * height / 66) for u, v in polygon)
        faces.append(tuple(range(base, len(vertices))))
    mark = mesh(label, vertices, faces, mat, parent, False)
    bm = bmesh.new()
    bm.from_mesh(mark.data)
    bmesh.ops.triangulate(bm, faces=list(bm.faces))
    bmesh.ops.subdivide_edges(
        bm, edges=list(bm.edges), cuts=max(1, round((end - start).length / 0.029)), use_grid_fill=True
    )
    tree = BVHTree.FromPolygons(
        [v.co for v in surface.data.vertices], [f.vertices[:] for f in surface.data.polygons]
    )
    for vertex in bm.verts:
        hit, _, _, _ = tree.ray_cast(vertex.co - X * 0.25, X, 0.25)
        if hit is None:
            raise ValueError(f"{label} outside {surface.name}")
        vertex.co = hit - X * 0.00042
    bm.normal_update()
    for face in bm.faces:
        if face.normal.x > 0:
            face.normal_flip()
    bm.to_mesh(mark.data)
    bm.free()


def down_mark(root, body):
    # Traced on the supplied 1298..1587 crop, in a 760 by 66 baseline grid.
    s = [
        (0, 64),
        (7, 57),
        (55, 57),
        (60, 54),
        (65, 46),
        (64, 42),
        (29, 27),
        (27, 23),
        (39, 5),
        (45, 1),
        (52, 0),
        (126, 0),
        (119, 9),
        (74, 9),
        (68, 12),
        (63, 20),
        (65, 24),
        (99, 38),
        (101, 43),
        (90, 60),
        (81, 66),
        (4, 66),
    ]
    contours = [
        s,
        [(112, 49), (124, 35), (163, 35), (153, 49)],
        [
            (177, 0),
            (210, 0),
            (210, 42),
            (246, 0),
            (283, 0),
            (283, 42),
            (319, 0),
            (337, 0),
            (288, 58),
            (279, 66),
            (250, 66),
            (250, 24),
            (212, 63),
            (206, 66),
            (178, 66),
        ],
        [
            (306, 61),
            (342, 6),
            (350, 2),
            (390, 2),
            (388, 8),
            (377, 8),
            (343, 59),
            (370, 59),
            (400, 10),
            (392, 8),
            (394, 2),
            (430, 2),
            (435, 7),
            (400, 60),
            (393, 65),
            (312, 65),
        ],
        [(413, 65), (450, 3), (482, 3), (445, 65)],
        [
            (460, 45),
            (468, 36),
            (486, 36),
            (505, 3),
            (538, 3),
            (537, 10),
            (518, 37),
            (510, 42),
            (493, 42),
            (514, 64),
            (482, 64),
        ],
        [(522, 64), (560, 2), (592, 2), (554, 64)],
        [(568, 44), (625, 1), (662, 1), (601, 46), (625, 63), (590, 63)],
        [(634 + u, v) for u, v in s],
    ]
    lettering(root, body, "S-WORKS", contours, p(61, 593), p(239, 846), 0.025, ivory)


def small_type(parent, surface, label, start, end, height, mat, shear=0):
    # Typeset the smaller reference labels, then project their outlines.
    font = bpy.data.curves.new(label, "FONT")
    font.body, font.shear = label, shear
    font.resolution_u = 4
    obj = bpy.data.objects.new(label, font)
    bpy.context.collection.objects.link(obj)
    bpy.context.view_layer.update()
    data = bpy.data.meshes.new_from_object(obj.evaluated_get(bpy.context.evaluated_depsgraph_get()))
    points = [v.co for v in data.vertices]
    x0, x1 = min(v.x for v in points), max(v.x for v in points)
    y0, y1 = min(v.y for v in points), max(v.y for v in points)
    coords = [((v.x - x0) * 760 / (x1 - x0), (y1 - v.y) * 66 / (y1 - y0)) for v in points]
    contours = [[coords[j] for j in face.vertices] for face in data.polygons]
    bpy.data.objects.remove(obj, do_unlink=True)
    bpy.data.curves.remove(font)
    bpy.data.meshes.remove(data)
    lettering(parent, surface, label, contours, start, end, height, mat)


def wheel(parent, name, center, radius, bead, half, rotor):
    node = pivot(name, parent, center, X)
    # Wheel subparts are built around their axle. Shift back to the jig after UV projection.
    section = [
        (17, bead),
        (23, bead + 7),
        (28, radius - 45),
        (30.5, radius - 35),
        (30.5, radius - 26),
        (29, radius - 19),
        (24, radius - 13),
        (15, radius - 9),
        (6, radius - 8),
    ]

    def lathe(label, half_profile, mat):
        profile = [(-x / 1000, r / 1000) for x, r in half_profile]
        return ring(label, profile + [(-x, r) for x, r in reversed(profile)], mat, node, 192)

    casing = lathe("Casing", section, rubber)
    rim = lathe(
        "Roval rim",
        [(10, bead - 21), (16, bead - 16), (17.5, bead - 8), (17.5, bead + 4), (14, bead + 5)],
        black,
    )
    lathe(
        "DT barrel",
        [(half, 10), (half, 14), (half - 12, 14), (34, 19), (33, 27), (30, 27), (29, 19), (18, 13)],
        metal,
    )
    # Staggered shoulder lugs and split alternating centre blocks with a ramped leading edge.
    vertices, faces = [], []
    for i in range(80):
        for sign in (-1, 1):
            for outer in (False, True):
                theta = (i + 0.48 * outer) * math.tau / 80
                n = Vector(radial(0, theta, 1))
                t = Y * math.cos(theta) - Z * math.sin(theta)
                a = 24 if outer else 7 + 3 * (i % 2)
                top = radius - (6 if outer else 0.1)
                start = len(vertices)
                for h, scale in ((-11, 1), (0, 0.8)):
                    for x, y in ((-6, -8), (4, -8), (6, -4), (6, 8), (-6, 8)):
                        vertices.append(
                            (
                                X * sign * (a + x * scale)
                                + t * (y * scale + sign * x * 0.27)
                                + n * (top + h - (x * 0.46 if outer else 0))
                            )
                            / 1000
                        )
                for j in range(5):
                    k = (j + 1) % 5
                    face = (start + j, start + k, start + k + 5, start + j + 5)
                    faces.append(face if sign == 1 else face[::-1])
                for h in (0, 5):
                    face = tuple(range(start + h, start + h + 5))
                    faces.append(face if (h == 5) == (sign == 1) else face[::-1])
    tread = mesh("Cannibal tread", vertices, faces, rubber, node, False)
    bevel = tread.modifiers.new("Shoulder radii", "BEVEL")
    bevel.width, bevel.segments = 0.00065, 1
    for i in range(32):
        angle = math.tau * i / 32
        s = (-1) ** i
        a = Vector(radial(0.032 * s, angle + (-1) ** (i // 2) * math.tau * 6 / 32, 0.024))
        b = Vector(radial(0.003 * s, angle, bead / 1000 - 0.019))
        rod("Cross lacing", a, b, 0.001, spoke, node, 8)
        rod("Nipple", a.lerp(b, 0.962), b, 0.002, metal, node, 8)
    rod(
        "Presta", radial(0, 0.1, bead / 1000 - 0.045), radial(0, 0.1, bead / 1000 - 0.019), 0.003, black, node
    )
    # Six swept arms with separated inner and outer braking tracks.
    plane = (half - 10) / 1000
    for r1, r2 in [(13, 26), (rotor - 14, rotor - 9), (rotor - 5, rotor)]:
        ring(
            "Brake track",
            [
                (plane - 0.001, r1 / 1000),
                (plane - 0.001, r2 / 1000),
                (plane + 0.001, r2 / 1000),
                (plane + 0.001, r1 / 1000),
            ],
            steel,
            node,
            144,
        )
    for i in range(48):
        a = math.tau * i / 48

        def disc(t, r):
            return Vector(radial(plane, t, r / 1000))

        rod("Rotor vent", disc(a, rotor - 11), disc(a + 0.058, rotor - 3), 0.002, steel, node, 6)
        if i % 8 == 0:
            sweep(
                "Rotor web",
                [
                    (disc(a, 20), 0.0016, 0.008),
                    (disc(a + 0.27, rotor * 0.68), 0.0015, 0.005),
                    (disc(a + 0.33, rotor - 11), 0.0015, 0.009),
                ],
                metal,
                node,
                10,
                0.54,
            )
            bolt(node, disc(a + 0.33, rotor - 11), -1, 4)
    if name == "FrontAxle":
        decal(
            "Front CANNIBAL",
            "Bike01-Front-1831.png",
            (1831, 528, 2158, 597),
            ((1982, 910), (2082, 910)),
            ((0, 0), (-0.092, 0)),
            1,
            node,
            "Casing",
            sidewall_registration=(1982, 910, 355, 0.342, 0.096, 0.00080),
        )
    else:
        decal(
            "Rear CANNIBAL",
            "Bike01-Front-1831.png",
            (1831, 528, 2158, 597),
            ((1982, 910), (2082, 910)),
            ((0, 0), (-0.092, 0)),
            1,
            node,
            "Casing",
            sidewall_registration=(1982, 910, 355, 0.323, -0.025, 0.00080),
        )
    small_type(node, casing, "SPECIALIZED", p(43, 32 - radius), p(-43, 32 - radius), 0.0105, gold, 0.45)
    small_type(node, rim, "roval", p(-37, 10 - bead), p(37, 10 - bead), 0.009, metal, 0.32)
    for obj in node.children:
        obj.data.transform(Matrix.Translation(center))
    return node


def chassis(root):
    parts = [
        sleeve(root, "Head", head, HEAD, [(-110, 36), (-99, 36), (-47, 31), (-8, 34), (0, 34)], carbon),
        tube(
            root,
            "Top",
            carbon,
            [
                ((248, 969), 31, 25),
                ((207, 944), 34, 23),
                ((140, 901), 29, 17),
                ((40, 829), 26, 14),
                ((-67, 748), 23, 13),
                ((-117, 710), 24, 14),
                ((-159, 691), 27, 20),
                ((-183, 682), 23, 18),
            ],
        ),
        tube(
            root,
            "Down",
            carbon,
            [
                ((280, 929), 34, 36),
                ((267, 891), 35, 33),
                ((226, 830), 34, 31),
                ((168, 754), 33, 30),
                ((101, 666), 34, 32),
                ((61, 594), 37, 30),
                ((14, 539), 38, 34),
                ((-32, 495), 41, 36),
                ((-98, 453), 43, 40),
                ((-164, 428), 46, 44),
                ((-191, 393), 42, 39),
                ((-196, 354), 39, 35),
            ],
        ),
        tube(
            root,
            "Mast",
            carbon,
            [
                ((-217, 765), 20, 20),
                ((-192, 710), 22, 21),
                ((-165, 662), 30, 31),
                ((-156, 627), 30, 32),
                ((-183, 582), 25, 22),
                ((-194, 535), 23, 23),
                ((-189, 496), 28, 28),
                ((-164, 448), 39, 39),
            ],
        ),
        tube(
            root,
            "Spine",
            carbon,
            [((-184, 649), 19, 18), ((-141, 668), 26, 21), ((-110, 706), 23, 15), ((-66, 747), 23, 12)],
        ),
        rod("Shock lug", p(44, 677), p(107, 682), 0.021, carbon, root, 28),
        rod("BB", bb - X * 0.044, bb + X * 0.044, 0.039, carbon, root, 40),
    ]
    body = fuse(parts, "FACT monocoque", 0.0022, 42)
    bore(body, p(-217, 765), POST, 162)
    down_mark(root, body)
    lacquer_mark(root, "S-WORKS", body)
    decal(
        "Head badge",
        "Bike01-HeadBadge.png",
        (1617, 554, 1757, 843),
        ((1685, 812), (1685, 575)),
        ((0, 0.918), (0, 0.974)),
        1,
        root,
        "FACT",
        from_front=True,
    )
    lacquer_mark(root, "Head badge", body)
    tube(
        root,
        "Bash guard",
        black,
        [((-15, 474), 27, 6), ((-69, 423), 36, 8), ((-135, 390), 38, 8), ((-170, 348), 28, 6)],
    )
    rod("Bearing pin", p(-77, 491, -42), p(-77, 491, 42), 0.008, metal, root)
    for s in (-1, 1):
        bolt(root, p(-77, 491, 42 * s), s, 10)
        bolt(root, p(44, 677, 23 * s), s, 11)


def saddle(root):
    base = p(-217, 765)
    collar = sleeve(root, "Binder", base, POST, [(-11, 22), (0, 22), (4, 21)], black)
    bore(collar, base, POST, 15)
    rod("Binder bridge", base + Y * 0.021 - X * 0.012, base + Y * 0.021 + X * 0.012, 0.006, metal, root)
    bolt(root, base + Y * 0.021 - X * 0.012, 1, 5)
    post = pivot("SeatpostAxis", root, base, POST)
    # Demo 11 setup sheet ECV3-9461. Measure to the rail cradle centre.
    post["insertion_mm"] = [75, 118, 160]
    post["offset_mm"] = [-42, 43]
    stem = pivot("PostTube", post, base, POST)
    shaft = sleeve(stem, "Thomson", base, POST, [(-118, 15.45), (132, 15.45)], metal, 48)
    small_type(stem, shaft, "THOMSON", base + POST * 0.099, base + POST * 0.023, 0.007, ivory)
    for mm in range(48, 89, 5):
        mark = base + POST * (mm / 1000) - X * 0.0132 + POST.cross(X) * 0.008
        length = 0.004 if mm % 10 == 8 else 0.002
        rod("Height mark", mark - Y * length, mark + Y * length, 0.00032, steel, post, 8)
    clamp = base + POST * 0.132
    rod("Rail cradle", clamp - X * 0.024, clamp + X * 0.024, 0.014, black, post, 28)
    for s in (-1, 1):
        bolt(post, clamp - X * 0.024 * s, s)
        hose(
            "Hollow rail",
            [
                p(f, h, s * x)
                for f, h, x in [
                    (-369, 898, 39),
                    (-328, 879, 30),
                    (-281, 884, 22),
                    (-231, 905, 19),
                    (-205, 930, 13),
                    (-185, 945, 8),
                ]
            ],
            0.004,
            metal,
            post,
        )
    form = [
        (-408, 912, 8, 3),
        (-401, 908, 47, 10),
        (-378, 904, 65, 14),
        (-345, 905, 64, 17),
        (-310, 907, 55, 18),
        (-272, 919, 38, 17),
        (-229, 936, 24, 13),
        (-188, 949, 19, 11),
        (-164, 951, 15, 10),
        (-157, 949, 6, 6),
    ]
    for height, mat, thickness in [(0, grip, 1), (-8, black, 0.68)]:
        tube(post, "Henge", mat, [((f, h + height), w, r * thickness) for f, h, w, r in form], 0.82)
    pivot("SaddleContact", post, p(-310, 925), Z)
    pivot("SaddleGrab", post, p(-390, 895), -Z)


def front_end(root):
    steer = pivot("SteerPivot", root, head, HEAD)
    lower = pivot("ForkSlider", steer, front, HEAD)
    wheel(lower, "FrontAxle", front, 375, 311, 55, 110)
    # Stanchions are offset forward of the steering axis, trailing the axle lugs.
    foot = front + 0.035 * Y
    for s, side in ((1, "R"), (-1, "L")):
        leg = foot - X * s * 0.069
        sleeve(
            lower,
            "Casting",
            leg,
            HEAD,
            [(-24, 15), (-16, 22), (32, 24), (257, 22), (317, 24), (345, 25), (351, 25)],
            red,
        )
        sleeve(lower, "Wiper", leg, HEAD, [(348, 26), (355, 26), (358, 22)], black)
        sleeve(steer, "Stanchion", leg, HEAD, [(138, 19), (691, 19), (695, 18)], stanchion)
        sleeve(steer, "Top cap", leg, HEAD, [(692, 16), (699, 16), (701, 11)], metal)
        sleeve(steer, "Rebound dial", leg, HEAD, [(700, 10), (706, 10)], red, 14)
        tube(
            lower,
            "Dropout",
            red,
            [((590, 362, s * 69), 21, 22), ((613, 369, s * 68), 19, 20), ((631, 375, s * 67), 15, 18)],
        )
        bolt(lower, front - X * s * 0.083, s, 12)
        for distance in (580, 680):
            collar = leg + HEAD * (distance / 1000)
            sleeve(steer, "Crown bore", collar, HEAD, [(-11, 24), (11, 24)], metal)
            middle = head + HEAD * ((distance - 647) / 1000)
            tube_end = collar + X * s * 0.008
            sweep(
                "Crown",
                [
                    (middle, 0.019, 0.025),
                    (middle.lerp(tube_end, 0.5), 0.016, 0.019),
                    (tube_end, 0.016, 0.020),
                ],
                metal,
                steer,
                16,
                0.6,
            )
            bolt(steer, collar - X * s * 0.023, s, 6)
        # Variable diameter handlebar with 30 mm rise and backsweep.
        bar = head + HEAD * 0.050 - Y * 0.050
        tip = bar + p(-38, 30, s * 397.7)
        round_tube(
            "Descendant",
            [
                (bar + p(f, h, s * x), r / 1000)
                for x, f, h, r in [
                    (0, 0, 0, 17.5),
                    (67, 0, 0, 17.5),
                    (88, -2, 3, 16),
                    (117, -4, 18, 14),
                    (150, -7, 24, 12),
                    (205, -13, 26, 11),
                    (397.7, -38, 30, 11),
                ]
            ],
            black,
            steer,
            24,
        )
        axis = p(-25, 4, s * 195).normalized()
        sleeve(steer, "Supracush", tip, axis, [(-133, 16), (-126, 17), (-6, 17), (-4, 18), (0, 18)], grip)
        for i in range(31):
            t = -121 + i * 3.8
            sleeve(steer, "Grip fins", tip, axis, [(t, 16.8), (t + 0.8, 17.4), (t + 1.4, 16.8)], rubber, 32)
        sleeve(steer, "Plug", tip, axis, [(0, 12), (0.4, 11)], black)
        sleeve(steer, "Lock ring", tip, axis, [(-136, 18), (-129, 18)], metal)
        pivot("Grip_" + side, steer, tip - axis * 0.0665, axis)
        perch = tip - axis * 0.151
        sleeve(steer, "Lever clamp", perch, axis, [(-8, 15), (8, 15)], metal)
        if side == "R":
            # Independent AXS thumb pod on the drive side.
            mount = perch - axis * 0.019
            sleeve(steer, "Pod band", mount, axis, [(-5, 14), (5, 14)], black)
            pod = mount + p(-14, -39, 40)
            rod("Pod bracket", mount, pod, 0.007, metal, steer)
            box("Pod body", pod, (0.014, 0.009, 0.021), black, steer, 0.006)
            for h in (-10, 10):
                key = pod + p(-7, h)
                sleeve(steer, "Pod bezel", key, Y, [(0, 10), (3, 10), (4, 9)], metal)
                sleeve(steer, "Pod switch", key, Y, [(4, 8.5), (6, 8.5), (7, 7)], grip)
                rod(
                    "Switch index",
                    key + Y * 0.007 - X * 0.003,
                    key + Y * 0.007 + X * 0.003,
                    0.00075,
                    ivory,
                    steer,
                )
                if h > 0:
                    rod(
                        "Switch index",
                        key + Y * 0.007 - Z * 0.003,
                        key + Y * 0.007 + Z * 0.003,
                        0.00075,
                        ivory,
                        steer,
                    )
        cylinder = perch + p(44, -23)
        rod("Master cylinder", perch, cylinder, 0.012, metal, steer)
        bolt(steer, cylinder + Z * 0.012, s, 6)
        hose(
            "Blade",
            [
                cylinder,
                cylinder + p(14, -9, 22 * s),
                cylinder + p(7, -13, 56 * s),
                cylinder + p(4, -14, 73 * s),
                cylinder + p(9, -14, 81 * s),
            ],
            0.005,
            metal,
            steer,
        )
        hose(
            "Hydraulic line",
            [
                cylinder,
                cylinder + p(24, -16, -45 * s),
                p(406, 958, 85 * s),
                p(387, 857, 59 * s),
                p(305, 870, 54 * s) if s == 1 else p(410, 775, -62),
                p(255, 875, 13 * s) if s == 1 else p(430, 712, -62),
            ],
            0.0026,
            grip,
            steer,
        )
    for s in (-1, 1):
        rod("DM stem", head + HEAD * 0.032 - X * 0.021 * s, bar - X * 0.021 * s, 0.017, black, steer)
        sleeve(steer, "Faceplate", bar - X * 0.021 * s, X, [(-9, 22), (9, 22)], metal)
        for h in (-16, 16):
            rod("Clamp screw", bar + p(9, h, 21 * s), bar + p(21, h, 21 * s), 0.004, steel, steer, 6)
    # Bridge outside the tread envelope, with an independent concave mudguard.
    tube(
        lower,
        "Arch",
        red,
        [
            ((f, h, x), w, d)
            for x, f, h, w, d in [
                (-69, 444, 662, 15, 22),
                (-61, 465, 679, 12, 17),
                (-43, 481, 719, 11, 15),
                (-27, 485, 748, 10, 14),
                (0, 485, 753, 10, 13),
                (27, 485, 748, 10, 14),
                (43, 481, 719, 11, 15),
                (61, 465, 679, 12, 17),
                (69, 444, 662, 15, 22),
            ]
        ],
    )
    stations = []
    for i in range(29):
        a = 0.19 + i * 0.026
        stations.append((front + Vector(radial(0, a, 0.393)), 0.041 - i * 0.00035, 0.004))
    sweep("Guard", stations, black, lower, 16, 0.6)
    rod("Through axle", front - X * 0.079, front + X * 0.079, 0.010, black, lower)
    caliper(lower, front, 45)
    hose(
        "Brake hose",
        [p(430, 712, -62), p(468, 614, -76), p(509, 470, -78), p(531, 398, -55)],
        0.0026,
        grip,
        lower,
    )
    decal(
        "RockShox",
        "Bike01-ROCKSHOX-1882.png",
        (1882, 805, 1957, 899),
        ((1908, 835), (1930, 880)),
        ((-0.557, 0.451), (-0.578, 0.411)),
        0.94,
        lower,
        "Casting",
    )


def caliper(parent, center, offset):
    a = center + (p(-102, 17, -offset) if offset == 45 else p(49, 78, -offset))
    sweep(
        "Maven",
        [
            (a + p(f, h), w * 0.001, d * 0.001)
            for f, h, w, d in [
                (4, -34, 11, 10),
                (0, -25, 16, 19),
                (-2, 2, 18, 20),
                (0, 25, 16, 18),
                (4, 32, 10, 12),
            ]
        ],
        metal,
        parent,
        18,
        0.65,
    )
    for h in (-14, 14):
        rod("Piston cover", a + p(0, h, -11), a + p(0, h, -18), 0.012, black, parent, 24)
    for h in (-15, 15):
        bolt(parent, a + p(0, h, -17), -1, 9)
    rod(
        "Post mount",
        a,
        center + p(-45, 49, -66) if offset == 45 else center + p(83, 55, -72),
        0.009,
        black,
        parent,
    )


def rear_end(root):
    # Approximate concentric carrier and sprocket. The buried joints are fitted
    # for travel and closure, not factory pivot measurements.
    main = p(-104, 418)
    arm = pivot("Swingarm", root, main, X)
    seat = pivot("Seatstay", arm, rear, X)
    rocker = pivot("Rocker", root, p(-150, 617), X)
    wheel(arm, "RearAxle", rear, 356, 292, 74, 100)
    caliper(seat, rear, 64)
    pivot("UpperJoint", rocker, p(-272, 589), X)
    pivot("StayJoint", seat, p(-272, 589), X)
    for s in (-1, 1):
        for f, h in [(-272, 589), (-150, 617)]:
            rod("Stub spindle", p(f, h, 19 * s), p(f, h, 47 * s), 0.009, metal, rocker, 24)
    rod("Through axle", rear - X * 0.087, rear + X * 0.087, 0.006, steel, arm)
    for s in (-1, 1):
        tube(
            arm,
            "Chainstay",
            carbon,
            [
                ((f, h, x * s), w, d)
                for f, h, x, w, d in [
                    (-631, 356, 81, 10, 19),
                    (-596, 349, 80, 10, 16),
                    (-481, 362, 67, 12, 19),
                    (-356, 374, 57, 15, 29),
                    (-291, 384, 52, 16, 34),
                    (-242, 402, 46, 15, 34),
                    (-196, 413, 37, 14, 24),
                    (-104, 418, 34, 12, 18),
                    (-56, 447, 34, 10, 12),
                ]
            ],
        )
        tube(
            seat,
            "Seat stay",
            carbon,
            [
                ((f, h, x * s), w, d)
                for f, h, x, w, d in [
                    (-631, 356, 81, 11, 23),
                    (-597, 387, 77, 10, 15),
                    (-452, 479, 62, 11, 13),
                    (-321, 561, 49, 12, 15),
                    (-272, 589, 54, 7, 16),
                ]
            ],
        )
        tube(
            rocker,
            "OBB link",
            black,
            [((-272, 589, 39 * s), 7, 16), ((-211, 603, 41 * s), 7, 12), ((-150, 617, 42 * s), 8, 17)],
        )
        for par, f, h, x in [
            (rocker, -150, 617, 51),
            (seat, -272, 589, 62),
            (arm, -104, 418, 46),
            (arm, -630, 356, 92),
        ]:
            bolt(par, p(f, h, x * s), s, 11)
    tube(
        arm,
        "Protector",
        black,
        [
            ((-599, 368, 80), 11, 4),
            ((-430, 393, 63), 14, 6),
            ((-320, 408, 54), 16, 6),
            ((-240, 430, 44), 14, 5),
        ],
    )
    decal(
        "Specialized",
        "Bike01-SPECIALIZED-634.png",
        (634, 908, 782, 964),
        ((657, 942), (765, 927)),
        ((0.544, 0.358), (0.443, 0.369)),
        0.86,
        arm,
        "Chainstay",
    )
    drive_stay = next(
        obj for obj in arm.children if obj.name.startswith("Chainstay") and obj.data.vertices[0].co.x < 0
    )
    lacquer_mark(arm, "Specialized", drive_stay)
    a = p(44, 677)
    direction = p(-202, -147).normalized()
    b = a + direction * 0.250
    bell = pivot("ShockRocker", root, p(-77, 491), X)
    link = pivot("PullLink", arm, p(-56, 447), X)
    pivot("LinkJoint", link, p(-58, 507), X)
    pivot("RockerJoint", bell, p(-58, 507), X)
    for s in (-1, 1):
        tube(
            bell,
            "Clevis wing",
            black,
            [
                ((-58, 507, 34 * s), 7, 9),
                ((-77, 491, 34 * s), 9, 13),
                ((-117, 508, 31 * s), 8, 10),
                ((-158, 530, 30 * s), 10, 14),
            ],
        )
        bolt(bell, b - X * s * 0.040, s, 9)
        tube(
            link,
            "Pull link",
            metal,
            [((-56, 447, 46 * s), 4, 9), ((-57, 477, 46 * s), 4, 6), ((-58, 507, 46 * s), 4, 9)],
        )
        for f, h in [(-56, 447), (-58, 507)]:
            bolt(link, p(f, h, 50 * s), s, 7)
    rod("Shock clevis", b - X * 0.039, b + X * 0.039, 0.009, black, bell)
    fixed = pivot("ShockMount_A", root, a, direction)
    moving = pivot("ShockMount_B", bell, b, -direction)
    for node, origin, axis in [(fixed, a, direction), (moving, b, -direction)]:
        rod("Eyelet", origin - X * 0.022, origin + X * 0.022, 0.014, metal, node, 32)
        sleeve(node, "Seat", origin, axis, [(7, 11), (21, 16), (25, 29), (29, 29)], black)
    sleeve(fixed, "Damper body", a, direction, [(21, 20), (106, 20), (110, 17)], metal)
    sleeve(moving, "Shaft", b, -direction, [(21, 10), (148, 10)], steel)
    rod("Reservoir bridge", a + direction * 0.031, a + direction * 0.035 + p(-27, 36), 0.014, black, fixed)
    sleeve(fixed, "Vivid", a + p(-27, 36), direction, [(17, 15), (23, 18), (75, 18), (78, 16)], black)
    sleeve(fixed, "Adjuster", a + p(-27, 36), direction, [(77, 14), (83, 14)], metal, 12)
    points = []
    for i in range(257):
        angle = math.tau * 8 * i / 256
        offset = 0.027 * (X * math.cos(angle) + direction.cross(X) * math.sin(angle))
        points.append((a + direction * (0.030 + 0.190 * i / 256) + offset, 0.0046, 0.0046))
    spring = pivot("Spring", fixed, a + direction * 0.029)
    round_tube("Coil", [(point, r) for point, r, _ in points], coil, spring, 14)
    return arm


def drivetrain(root, arm):
    hub = p(-104, 418, 61)
    output = pivot("HighGearOutput", arm, hub, X)
    cassette = pivot("Freehub", arm, rear, X)
    tube(
        root,
        "HighGear housing",
        black,
        [((-201, 356, 27), 25, 45), ((-172, 388, 27), 24, 47), ((-104, 418, 27), 24, 47)],
    )
    decal(
        "HighGear",
        "Bike01-HIGHGEAR-1004.png",
        (1004, 875, 1065, 901),
        ((1016, 885), (1057, 885)),
        ((0.191, 0.403), (0.155, 0.403)),
        0.85,
        root,
        "HighGear housing",
    )
    # Open machined spider, closed toothed perimeter.
    vertices, faces = [], []
    count = 24 * 4
    for x, r in [(-0.002, 0.041), (-0.002, 0.051), (0.002, 0.051), (0.002, 0.041)]:
        for i in range(count):
            radius = r - 0.004 if r > 0.05 and i % 4 in (0, 3) else r
            vertices.append(hub + Vector(radial(x, math.tau * i / count, radius)))
    for j in range(4):
        for i in range(count):
            k = (i + 1) % count
            a, b = j * count, ((j + 1) % 4) * count
            faces.append((a + i, b + i, b + k, a + k))
    mesh("Final", vertices, faces, steel, output, False)
    rod("Carrier", hub - X * 0.005, hub + X * 0.016, 0.019, black, output, 32)
    for i in range(5):
        a = math.tau * i / 5
        sweep(
            "Spider",
            [
                (hub + Vector(radial(0, a + offset, r)), 0.0027, h)
                for r, offset, h in [(0.014, 0, 0.01), (0.03, 0.14, 0.005), (0.045, 0.15, 0.009)]
            ],
            metal,
            output,
            12,
            0.62,
        )
        bolt(output, hub + Vector(radial(-0.003, a + 0.15, 0.041)), 1, 3)
    bolt(output, hub - X * 0.005, 1, 15)
    for i, t in enumerate((24, 21, 18, 16, 14, 12, 10)):
        gear(
            "XS",
            rear - X * (0.041 + 0.005 * i),
            t * 0.00203 + 0.002,
            0.0015,
            t,
            metal if i % 2 else steel,
            cassette,
        )
    mech = pivot("Derailleur", arm, rear, X)
    tube(
        mech,
        "AXS",
        black,
        [
            ((-630, 356, 96), 15, 16),
            ((-644, 314, 95), 17, 19),
            ((-625, 296, 94), 14, 21),
            ((-562, 286, 85), 14, 19),
        ],
    )
    box("Battery", p(-570, 285, 85), (0.020, 0.029, 0.022), black, mech, 0.009)
    for f, h in [(-628, 310), (-552, 288), (-600, 292)]:
        bolt(mech, p(f, h, 109), 1, 7)
    tube(
        mech,
        "Cage",
        metal,
        [
            ((-568, 286, 73), 5, 11),
            ((-553, 266, 73), 4, 10),
            ((-566, 210, 73), 4, 12),
            ((-593, 215, 73), 4, 7),
        ],
    )
    for f, h in ((-568, 286), (-566, 210)):
        gear("Pulley", p(f, h, 61), 0.025, 0.002, 12, black, mech)
        bolt(mech, p(f, h, 78), 1, 8)
    # Neutral chain. Individual plates and rollers along a closed planar path.
    chain = pivot("Chain", arm, Vector())
    path = []
    for f, h, r, start, end in [
        (-104, 418, 49, 2, 158),
        (-566, 210, 24, 158, 308),
        (-568, 286, 24, 130, 43),
        (-630, 356, 29, 225, 13),
    ]:
        for i in range(19):
            a = math.radians(start + (end - start) * i / 18)
            path.append(p(f + r * math.sin(a), h + r * math.cos(a), 61))
    path.append(path[0])
    length = sum((a - b).length for a, b in itertools.pairwise(path))
    count = round(length / 0.0127)
    pins = []
    j = 0
    d = 0
    for i in range(count):
        target = length * i / count
        while d + (path[j + 1] - path[j]).length < target:
            d += (path[j + 1] - path[j]).length
            j += 1
        pins.append(path[j] + (path[j + 1] - path[j]).normalized() * (target - d))
    for i, (a, b) in enumerate(zip(pins, pins[1:] + pins[:1])):
        rod("Roller", a - X * 0.004, a + X * 0.004, 0.0027, metal, chain, 8)
        for s in (-1, 1):
            x = X * s * (0.0025 + 0.0008 * (i % 2))
            sweep(
                "Plate",
                [(a + x, 0.0005, 0.0036), ((a + b) / 2 + x, 0.0005, 0.0026), (b + x, 0.0005, 0.0036)],
                steel,
                chain,
                8,
                0.48,
            )
    crank = pivot("CrankPivot", root, bb, X)
    rod("Spindle", bb - X * 0.097, bb + X * 0.097, 0.011, steel, crank)
    for s, side in ((1, "R"), (-1, "L")):
        tip = bb + p(s * 165, 0, s * 98)
        tube(
            crank,
            "XX",
            black,
            [
                ((-195 + f * s, 355, x * s), w, h)
                for f, x, w, h in [
                    (-16, 86, 9, 10),
                    (0, 86, 13, 21),
                    (42, 91, 12, 19),
                    (133, 98, 10, 15),
                    (165, 98, 11, 16),
                    (176, 98, 7, 10),
                ]
            ],
            0.62,
        )
        trim = tube(
            crank,
            "Inlay",
            metal,
            [
                ((-195 + f * s, 355, x * s), 2, h)
                for f, x, h in [(22, 98, 10), (70, 104, 12), (99, 106, 11), (140, 108, 2)]
            ],
        )
        if s == 1:
            small_type(crank, trim, "XX", p(-124, 357), p(-100, 357), 0.008, ivory, 0.28)
            small_type(crank, trim, "SRAM", p(-123, 350), p(-102, 350), 0.004, ivory, 0.18)
        bolt(crank, bb - X * 0.099 * s, s, 15)
        pedal = pivot("Pedal_" + side, crank, tip, X)
        center = tip - X * s * 0.068
        rod("Axle", tip, tip - X * s * 0.118, 0.006, steel, pedal)
        for k in (-1, 1):
            box("Rail", center + Y * k * 0.047, (0.052, 0.006, 0.007), metal, pedal, 0.003)
            box("Rail", center + X * k * 0.046, (0.006, 0.047, 0.007), metal, pedal, 0.003)
            for j in range(5):
                pin = center + Y * k * 0.047 + X * (j - 2) * 0.022
                rod("Stud", pin - Z * 0.011, pin + Z * 0.011, 0.002, steel, pedal, 6)
            rod(
                "Brace",
                center - Y * 0.045 + X * k * 0.025,
                center + Y * 0.045 - X * k * 0.025,
                0.004,
                black,
                pedal,
            )
        pivot("PedalContact_" + side, pedal, center + Z * 0.011, Z)


def turn(v, w):
    return math.atan2(v.cross(w).x, v.dot(w))


def close_link(center, joint, remote, target):
    """Intersect two circles, selecting the assembly branch from the rest pose."""
    spoke = joint - center
    line = target - center
    radius = (joint - remote).length
    cosine = (spoke.length_squared + line.length_squared - radius * radius) / (2 * spoke.length * line.length)
    if abs(cosine) > 1:
        raise ValueError("Unreachable linkage joint")
    side = math.copysign(1, turn(remote - center, spoke))
    rotation = turn(spoke, line) + side * math.acos(cosine)
    return rotation, center + Matrix.Rotation(rotation, 3, "X") @ spoke


def suspension_cycle():
    """Bake the closed mechanism so a GLB viewer needs no constraints or drivers."""
    scene = bpy.context.scene
    nodes = scene.objects

    def point(name):
        return ORIGINS[nodes[name]]

    main = point("Swingarm")
    upper = point("Rocker")
    joint = point("UpperJoint")
    crank = point("ShockRocker")
    tip = point("RockerJoint")
    pull = point("PullLink")
    a, b = point("ShockMount_A"), point("ShockMount_B")
    spring = nodes["Spring"]
    # Use local Z along the damper. Scaling only the pitch preserves coil diameter.
    basis = Matrix.Rotation(turn(Z, b - a), 4, "X")
    for obj in spring.children:
        obj.data.transform(basis.inverted())
    spring.rotation_euler = basis.to_euler()
    scene.frame_start, scene.frame_end = 1, 49
    scene.name = "RearSuspension"
    scene.render.fps = 24
    for frame in range(1, 50):
        lift = 0.1 * (1 - math.cos(math.tau * (frame - 1) / 48))
        arm_angle = math.asin((rear.z - main.z + lift) / (rear - main).length) - math.asin(
            (rear.z - main.z) / (rear - main).length
        )
        arm_matrix = Matrix.Rotation(arm_angle, 3, "X")
        axle = main + arm_matrix @ (rear - main)
        low = main + arm_matrix @ (pull - main)
        top_angle, knee = close_link(upper, joint, rear, axle)
        bell_angle, high = close_link(crank, tip, pull, low)
        eye = crank + Matrix.Rotation(bell_angle, 3, "X") @ (b - crank)
        shock_angle = turn(b - a, eye - a)
        angles = {
            "Swingarm": arm_angle,
            "Rocker": top_angle,
            "Seatstay": turn(joint - rear, knee - axle) - arm_angle,
            "ShockRocker": bell_angle,
            "PullLink": turn(tip - pull, high - low) - arm_angle,
            "ShockMount_A": shock_angle,
            "ShockMount_B": shock_angle - bell_angle,
        }
        for name, angle in angles.items():
            node = nodes[name]
            node.rotation_euler.x = angle if frame not in (1, 49) else 0
            node.keyframe_insert(data_path="rotation_euler", frame=frame)
        spring.scale.z = ((eye - a).length - 0.058) / 0.192 if frame not in (1, 49) else 1
        spring.keyframe_insert(data_path="scale", frame=frame)
    scene.frame_set(1)


def build(textures):
    global black, metal, steel, rubber, spoke, grip, red, stanchion, coil, carbon
    global head, front, rear, bb, ivory, gold
    bpy.ops.wm.read_factory_settings(use_empty=True)
    ORIGINS.clear()
    head, front, rear, bb = p(250, 995), p(630, 375), p(-630, 356), p(-195, 355)
    carbon = material("Mottled carbon", (0.035, 0.032, 0.03), 0.34, 0.43)
    ivory = material("Ivory print", (0.79, 0.76, 0.69), 0.42)
    gold = material("Sidewall ochre", (0.68, 0.49, 0.19), 0.59)
    black = material("Graphite", (0.009, 0.009, 0.012), 0.33, 0.26)
    metal = material("Gunmetal", (0.065, 0.069, 0.076), 0.28, 0.75)
    steel = material("Steel", (0.46, 0.46, 0.43), 0.27, 0.81)
    rubber = material("T9", (0.005, 0.0045, 0.006), 0.75)
    spoke = material("Sapim", (0.026, 0.029, 0.031), 0.28, 0.66)
    grip = material("Elastomer", (0.013, 0.012, 0.014), 0.59)
    red = material("BoXXer", (0.58, 0.002, 0.012), 0.22, 0.26)
    stanchion = material("DLC", (0.02, 0.019, 0.021), 0.19, 0.67)
    coil = material("Enamel", (0.48, 0.003, 0.009), 0.21, 0.37)
    root = pivot("Bike01", None, Vector())
    root["configuration"] = "S-Works Demo 11 S3 High 94527-01"
    chassis(root)
    saddle(root)
    front_end(root)
    arm = rear_end(root)
    drivetrain(root, arm)
    finish(carbon, textures)
    set_origins()
    suspension_cycle()
    bpy.context.view_layer.update()
    for area in bpy.context.screen.areas:
        if area.type == "VIEW_3D":
            space = area.spaces.active
            space.overlay.show_overlays = False
            space.shading.color_type = "MATERIAL"
            space.shading.type = "MATERIAL"
            space.region_3d.view_location = (0, 0, 0.54)
            space.region_3d.view_distance = 2.15
            space.region_3d.view_rotation = Vector((1, 0.58, -0.19)).to_track_quat("-Z", "Y")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1 :])
    output = args.output.resolve()
    build(output.parent.parent / "Textures")
    output.parent.mkdir(parents=True, exist_ok=True)
    source = output.parent.parent / "Source" / "Demo11-S3.blend"
    source.parent.mkdir(parents=True, exist_ok=True)
    bpy.context.preferences.filepaths.save_version = 0
    bpy.ops.file.pack_all()
    bpy.ops.wm.save_as_mainfile(filepath=str(source), compress=True)
    batch_export_meshes()
    with tempfile.TemporaryDirectory(dir=output.parent) as staging:
        candidate = Path(staging) / output.name
        if "FINISHED" not in bpy.ops.export_scene.gltf(
            filepath=str(candidate),
            export_format="GLB",
            export_apply=True,
            export_tangents=True,
            export_extras=True,
            export_animation_mode="SCENE",
            export_anim_scene_split_object=False,
            export_frame_range=True,
            export_force_sampling=True,
        ):
            raise RuntimeError("GLB export failed")
        candidate.replace(output)
