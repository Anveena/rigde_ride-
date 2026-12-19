"""Build individual, editable mountain bikes in Blender from measured side profiles."""

import argparse
import itertools
import json
import math
import sys
from pathlib import Path

import bmesh
import bpy
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))


from bike01 import (
    add_box,
    batch_export_meshes,
    box,
    chain,
    gear,
    material,
    mesh,
    ring,
    rod,
    sweep,
    wheel,
)
from bike01_rebuild import (
    ORIGINS,
    X,
    Y,
    Z,
    fuse,
    hose,
    pivot,
    round_tube,
    set_origins,
    sleeve,
)

ROOT = HERE.parents[2]
BIKES = ROOT / "Assets/Vehicles/Bikes"
from bike_components import enamel, hardware, sprocket


def finish(name, color, rough=0.32, metallic=0.24, coat=0):
    def linear(n):
        v = n / 255
        return v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4

    mat = material(
        name, tuple(map(linear, bytes.fromhex(color.lstrip("#")))), rough, metallic
    )
    bsdf = next(n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    bsdf.inputs["Coat Weight"].default_value = coat
    bsdf.inputs["Coat Roughness"].default_value = 0.16
    return mat


def print_mark(parent, surface, text, width, height, layout, ink):
    """Map typeset outlines along a path and project onto the drive side."""
    if not text:
        return
    font = bpy.data.curves.new(text, "FONT")
    font.body, font.shear, font.resolution_u = text, 0.16, 4
    original = bpy.data.objects.new(text, font)
    bpy.context.collection.objects.link(original)
    bpy.context.view_layer.update()
    data = bpy.data.meshes.new_from_object(
        original.evaluated_get(bpy.context.evaluated_depsgraph_get())
    )
    bpy.data.objects.remove(original, do_unlink=True)
    bpy.data.curves.remove(font)
    bm = bmesh.new()
    bm.from_mesh(data)
    bpy.data.meshes.remove(data)
    lo, hi = [
        Vector(fn(v.co[i] for v in bm.verts) for i in range(3)) for fn in (min, max)
    ]
    for v in bm.verts:
        v.co = (
            (v.co.x - lo.x) / (hi.x - lo.x) * width,
            ((v.co.y - lo.y) / (hi.y - lo.y) - 0.5) * height,
            0,
        )
    bmesh.ops.triangulate(bm, faces=list(bm.faces))
    bmesh.ops.subdivide_edges(
        bm, edges=list(bm.edges), cuts=max(2, int(height / 0.006)), use_grid_fill=True
    )
    tree = BVHTree.FromPolygons(
        [v.co for v in surface.data.vertices],
        [p.vertices[:] for p in surface.data.polygons],
    )
    for v in bm.verts:
        q = layout(v.co.x / width, v.co.y)
        hit, _normal, _, _ = tree.ray_cast(q - X * 0.24, X, 0.24)
        if hit is None:
            bm.free()
            return False
        v.co = hit - X * 0.0006
    bm.normal_update()
    for f in bm.faces:
        if f.normal.x > 0:
            f.normal_flip()
    obj = mesh("Print " + text, [], [], ink, parent, False)
    bm.to_mesh(obj.data)
    bm.free()
    return True


class Bike:
    def __init__(self, name, spec):
        self.s = s = spec
        self.wb = s["wheelbase"]
        self.root = pivot(name, None, Vector())
        self.root["model"], self.root["size"] = s["model"], str(s["size"])
        self.root["travel_mm"] = s["travel"]
        self.root["wheelbase_mm"] = self.wb
        self.bb, self.head, self.seat = [self.pt(*s[k]) for k in ("bb", "head", "seat")]
        self.front = self.pt(self.wb, s["radii"][0])
        self.rear = self.pt(0, s["radii"][1])
        a = math.radians(s["angle"])
        self.axis = math.cos(a) * Y + math.sin(a) * Z
        self.bottom = self.head - self.axis * s["headLength"] * 0.001
        self.paint = finish("Frame enamel", s["paint"], 0.29, 0.3, 0.54)
        self.tail = finish("Swingarm", s.get("rearPaint", s["paint"]), 0.32, 0.26, 0.45)
        self.black = finish("Satin carbon", "15161b", 0.32, 0.27)
        self.rubber = finish("Elastomer", "1a191a", 0.75, 0)
        self.dark = finish("Anodised alloy", "434450", 0.29, 0.72)
        self.steel = finish("Machined steel", "b7b8ba", 0.24, 0.86)
        self.half = max(0.055, s["tire"] * 0.0005 + 0.028)
        self.back = max(0.074, self.half + 0.018)
        if "hubs" in s:
            self.half, self.back = (n * 0.0005 for n in s["hubs"])

    def pt(self, forward, up, right=0):
        return Vector((-right, self.wb / 2 - forward, up)) * 0.001

    def pin(self, parent, at, half=0.045, radius=0.014):
        rod(
            "Pivot housing", at - X * half, at + X * half, radius, self.dark, parent, 24
        )
        for side in (-X, X):
            sleeve(
                parent,
                "Bearing cap",
                at + side * half,
                side,
                [(-1, radius * 790), (2, radius * 790), (3, radius * 660)],
                self.steel,
                24,
            )
            sleeve(
                parent,
                "Hex socket",
                at + side * half,
                side,
                [(3, 4), (3.25, 4)],
                self.black,
                6,
            )

    def profile(self, parent, name, stations, mat, offset=0):
        return sweep(
            name,
            [
                (
                    self.pt(x, z, offset(i, x, z) if callable(offset) else offset),
                    w * 0.0005,
                    h * 0.0005,
                )
                for i, (x, z, w, h) in enumerate(stations)
            ],
            mat,
            parent,
            24,
            0.78,
        )

    def frame(self):
        s, root = self.s, self.root
        parts = [
            self.profile(root, k, s[k], self.paint) for k in ("down", "top", "post")
        ]
        parts.append(
            sleeve(
                root,
                "Head tube",
                self.head,
                self.axis,
                [
                    (-s["headLength"], 35),
                    (-s["headLength"] * 0.5, 31),
                    (-8, 33),
                    (0, 33),
                ],
                self.paint,
            )
        )
        parts.append(
            sleeve(root, "BB shell", self.bb, X, [(-42, 29), (42, 29)], self.paint)
        )
        body = fuse(parts, "Front triangle", 0.0027, 12)
        top_print = s.get("brandTube") == "top"
        panel = s.get("brandPanel")
        path = (
            next(piece["path"] for piece in s["extra"] if piece["name"] == panel)
            if panel
            else s["top" if top_print else "down"]
        )
        line = [self.pt(*q[:2]) for q in path]
        if line[0].z > line[-1].z:
            line.reverse()
        lengths = [(b - a).length for a, b in itertools.pairwise(line)]
        start, stop = s.get("brandSpan", [0.30, 0.84])

        def along(t, h):
            distance = sum(lengths) * (start + (stop - start) * t)
            for a, b, length in zip(line, line[1:], lengths):
                if distance <= length:
                    return (
                        a.lerp(b, distance / length) + (b - a).cross(X).normalized() * h
                    )
                distance -= length
            raise ValueError("Invalid downtube profile")

        ink = finish("Frame print", s["ink"], 0.3, 0.18, 0.5)

        def mark(surface):
            for height in (
                [0.020, 0.015, 0.012]
                if top_print
                else [0.029, 0.022, 0.016]
                if len(s["brand"]) > 8
                else [0.044, 0.035, 0.026, 0.016]
            ):
                if print_mark(
                    root,
                    surface,
                    s["brand"],
                    sum(lengths) * (stop - start),
                    min(height, s.get("brandHeight", 100) * 0.001),
                    along,
                    ink,
                ):
                    return
            raise ValueError("Check frame print projection")

        if not panel:
            mark(body)
        sleeve(
            root,
            "Headset",
            self.head,
            self.axis,
            [(-1, 27), (8, 27), (13, 21), (24, 18)],
            self.black,
        )
        sleeve(
            root,
            "Lower headset",
            self.bottom,
            self.axis,
            [(-10, 29), (2, 29)],
            self.dark,
        )
        if s.get("motor"):
            engine = self.bb - Y * 0.041 + Z * 0.019
            for d, r, mat in [
                (0, 67, self.black),
                (44, 52, self.dark),
                (49, 39, self.black),
            ]:
                sleeve(
                    root,
                    "Motor casing",
                    engine,
                    X,
                    [(-d - 3 if d else -44, r), (d + 3 if d else 44, r)],
                    mat,
                    40,
                )
            for i in range(5):
                box(
                    "Vent",
                    engine - Y * (0.017 + i * 0.011) - Z * 0.029,
                    (0.046, 0.002, 0.012),
                    self.dark,
                    root,
                    0.001,
                )
        self.pin(root, self.bb, 0.046, 0.022)
        at = self.pt(*s["pivot"])
        rear = pivot("RearTriangle", root, at, X) if s["travel"][1] else root
        self.swing = rear
        if rear != root:
            self.pin(root, at, 0.055, 0.021)
        else:
            seat_joint = self.pt(*s["upper"])
            rod(
                "Seatstay bridge",
                seat_joint - X * 0.036,
                seat_joint + X * 0.036,
                0.015,
                self.tail,
                root,
            )
        for sign in (-1, 1):
            for key in ("stay", "chainstay"):

                def offset(i, x, z, key=key, sign=sign):
                    dist = math.hypot(x, z - s["radii"][1])
                    mid = max(50, s["tire"] * 0.5 + 18)
                    end = 28 if rear == root else 43
                    if rear == root and i == len(s[key]) - 1:
                        return sign * end
                    return sign * max(
                        end,
                        max(mid, min(self.back * 1000, self.back * 1000 - dist * 0.1))
                        - max(0, dist - s["radii"][1] - 6) * 0.55,
                    )

                self.profile(rear, key, s[key], self.tail, offset)
        self.pin(rear, self.rear, self.back + 0.009, 0.014)
        link = rear
        if s.get("link"):
            pts = [self.pt(*q) for q in s["link"]]
            link = pivot("Rocker", root, pts[1], X)
            for q in pts:
                self.pin(link, q, 0.054, 0.016)
            for side in (-X, X):
                for a, b in itertools.pairwise(pts):
                    if (a - b).length > 0.002:
                        sweep(
                            "Rocker plate",
                            [
                                (a + side * 0.046, 0.006, 0.017),
                                (b + side * 0.046, 0.006, 0.018),
                            ],
                            self.dark,
                            link,
                            16,
                            0.55,
                        )
        for piece in s.get("extra", []):
            parent = {"frame": root, "rear": rear, "link": link}[
                piece.get("part", "frame")
            ]
            color = finish(
                piece["name"], piece.get("color", s["paint"]), 0.31, 0.25, 0.42
            )
            off = piece.get("offset", 0)
            for lateral in [-off, off] if off else [0]:
                obj = self.profile(parent, piece["name"], piece["path"], color, lateral)
                if piece["name"] == panel:
                    mark(obj)
        if s.get("cage"):
            a, b = (self.pt(*point) for point in s["cage"])
            along_tube = (b - a).normalized()
            normal = along_tube.cross(X)
            tree = BVHTree.FromPolygons(
                [v.co for v in body.data.vertices],
                [p.vertices[:] for p in body.data.polygons],
            )

            def foot(point):
                hit = tree.ray_cast(point + normal * 0.025, -normal, 0.10)[0]
                if hit is None:
                    raise ValueError("Missing bottle mount")
                return hit + normal * 0.004

            a, b = foot(a), foot(b)
            rod("Bottle bracket", a, b, 0.008, self.black, root)
            for side in (-X, X):
                hose(
                    "Cage",
                    [
                        a,
                        a + normal * 0.06,
                        a + side * 0.028 + normal * 0.054,
                        b + side * 0.034 + normal * 0.04,
                        b + side * 0.019 + normal * 0.016,
                        b,
                    ],
                    0.004,
                    self.black,
                    root,
                )
        if s.get("shock"):
            self.damper(link)

    def damper(self, link):
        s = self.s
        a, b = [self.pt(*q) for q in s["shock"]]
        mount = pivot("ShockMount_A", self.root, a, X)
        eye = pivot("ShockMount_B", link, b, X)
        self.pin(mount, a, 0.034)
        self.pin(eye, b, 0.039)
        axis = (b - a).normalized()
        n = (b - a).length * 1000
        rod("Shock shaft", a, b, 0.010, self.steel, mount, 24)
        sleeve(
            mount,
            "Damper",
            a,
            axis,
            [(10, 14), (0.15 * n, 21), (0.52 * n, 21), (0.54 * n, 17)],
            self.black,
        )
        if s.get("coil"):
            enamel = finish("Coil enamel", s.get("spring", "#222222"), 0.25, 0.35, 0.3)
            stations = []
            for j in range(145):
                t = j / 144
                angle = t * math.tau * 7.5
                v = math.cos(angle) * X + math.sin(angle) * axis.cross(X)
                stations.append((a.lerp(b, 0.2 + t * 0.64) + v * 0.026, 0.004))
            round_tube("Coil", stations, enamel, mount, 10)
            for t in (0.19, 0.85):
                sleeve(
                    mount,
                    "Preload collar",
                    a.lerp(b, t),
                    axis,
                    [(-4, 29), (3, 29)],
                    self.dark,
                )
        else:
            sleeve(
                mount,
                "Air can",
                a,
                axis,
                [(0.15 * n, 23), (0.23 * n, 28), (0.64 * n, 28), (0.69 * n, 23)],
                self.dark,
            )
            sleeve(mount, "Seal", a, axis, [(0.68 * n, 24), (0.71 * n, 24)], self.black)

    def tread(self, node, r, w, tire):
        vertices, faces = [], []
        count = 72 if self.s["dual"] else 84
        for i in range(count):
            for outer in (False, True):
                angle = math.tau * (i + 0.46 * outer) / count
                normal = math.sin(angle) * Y + math.cos(angle) * Z
                tangent = math.cos(angle) * Y - math.sin(angle) * Z
                for sign in (-1, 1):
                    offset = w * (0.79 if outer else 0.23 + 0.10 * (i % 2))
                    center = X * sign * offset + normal * (
                        r - (0.010 if outer else 0.004)
                    )
                    add_box(
                        vertices,
                        faces,
                        center,
                        X * w * 0.18 + tangent * sign * 0.0018,
                        tangent * (0.008 if outer else 0.006),
                        normal * 0.004,
                    )
        obj = mesh("Split tread", vertices, faces, tire, node, False)
        bevel = obj.modifiers.new("Shoulders", "BEVEL")
        bevel.width, bevel.segments = 0.00085, 1

    def wheels(self):
        s = self.s
        tire = finish("Tread rubber", "121114", 0.77, 0)
        sidewall = (
            finish("Sidewall", s["sidewall"], 0.75, 0) if s.get("sidewall") else tire
        )
        ink = finish("Sidewall ink", s.get("tireInk", "#dddddd"), 0.64, 0)
        for front in (True, False):
            center = self.front if front else self.rear
            parent = self.lower if front else self.swing
            half = self.half if front else self.back
            r = center.z
            bead = (
                0.292
                if s["tire"] > 90
                else min(
                    (0.311, 0.292, 0.2795), key=lambda n: abs(r - n - s["tire"] * 0.001)
                )
            )
            disc = (0.11 if front else 0.10) if s["dual"] else (0.10 if front else 0.09)
            name = "FrontAxle" if front else "RearAxle"
            node = wheel(
                name,
                Vector(),
                r - 0.0002,
                bead,
                half,
                disc,
                (self.dark, self.steel, self.black, tire),
                parent,
                deep_tread=True,
            )
            ORIGINS[node] = center
            node["axis_blender"] = list(X)
            node.empty_display_size = 0.015
            for obj in list(node.children):
                if obj.name.startswith(("Tubeless", "Staggered")):
                    bpy.data.objects.remove(obj, do_unlink=True)
                    continue
                if obj.name.startswith(("Disc", "Rotor")):
                    obj.data.transform(Matrix.Rotation(math.pi, 4, "Z"))
                if obj.name.startswith("Butted spoke"):
                    obj.data.materials[0] = self.dark
                if s["tire"] > 90 and obj.name.startswith(("Double-wall", "Bead wall")):
                    obj.data.transform(Matrix.Diagonal((2.1, 1, 1, 1)))
            w = s["tire"] * 0.0005
            self.tread(node, r, w, tire)
            for sign in (-1, 1):
                for radius, side in ((r - 0.034, w), (r - 0.024, w)):
                    ring(
                        "Mould rib",
                        [
                            (sign * (side + x), radius + h)
                            for x, h in [
                                (-0.0007, -0.00065),
                                (0.0003, -0.00046),
                                (0.0004, 0.00046),
                                (-0.0007, 0.00065),
                            ]
                        ],
                        sidewall,
                        node,
                        160,
                    )
            section = [
                (w * 0.58, bead),
                (0.89 * w, bead + 0.01),
                (w, r - 0.034),
                (w, r - 0.024),
                (0.92 * w, r - 0.014),
                (0.68 * w, r - 0.008),
                (0.35 * w, r - 0.005),
            ]
            casing = ring(
                "Casing",
                [(-x, z) for x, z in section] + list(reversed(section)),
                sidewall,
                node,
                160,
            )
            if sidewall != tire:
                casing.data.materials.append(tire)
                for face in casing.data.polygons:
                    if face.center.y**2 + face.center.z**2 > (r - 0.014) ** 2:
                        face.material_index = 1
            label = s.get("tireBrand")
            if label:
                radius = r - 0.029
                for theta in (0.16, 0.16 + math.pi):

                    def arc(t, h, theta=theta, radius=radius):
                        a = theta + (0.5 - t) * 0.136 / radius
                        return (math.sin(a) * Y + math.cos(a) * Z) * (radius + h)

                    if not print_mark(node, casing, label, 0.136, 0.016, arc, ink):
                        raise ValueError("Check tyre profile")
            for obj in node.children:
                obj.data.transform(Matrix.Translation(center))
            brake = (
                center
                + X * (half - 0.005)
                + (Y if front else -Y) * 0.052
                + Z * (disc - 0.023)
            )
            box(
                "Four piston caliper",
                brake,
                (0.015, 0.027, 0.017),
                self.dark,
                parent,
                0.006,
            )
            rod(
                "Brake adapter",
                brake,
                center + X * half + Z * 0.034,
                0.008,
                self.black,
                parent,
            )
            if front:
                self.caliper = brake
            else:
                hose(
                    "Rear hose",
                    [
                        brake,
                        center + X * self.back + Z * 0.05,
                        self.pt(*s["upper"]) - Y * 0.025 + X * 0.051,
                        self.seat + X * 0.023,
                    ],
                    0.0027,
                    self.rubber,
                    parent,
                )
                self.rear_node = node

    def cockpit(self):
        s = self.s
        fork = finish("Fork lowers", s["fork"], 0.25, 0.29, 0.52)
        hard = finish("Stanchions", s["stanchion"], 0.19, 0.74)
        steer = self.steer
        lower = self.lower
        lower["travel_mm"] = s["travel"][0]
        bar = self.pt(*s["bar"])
        steer_top = self.head + self.axis * 0.026
        rod("Stem", steer_top, bar, 0.021, self.black, steer, 24)
        rod("Clamp", bar - X * 0.025, bar + X * 0.025, 0.022, self.dark, steer, 28)
        axle = self.front
        line = self.bottom - self.axis * (self.bottom - axle).dot(self.axis)
        rake = (axle - line) * 0.78
        line += rake
        end = self.bottom + rake - self.axis * (s["travel"][0] * 0.001 + 0.036)
        bridge = line + self.axis * (axle.z + 0.042)
        width = self.half + 0.009
        for side in (-X, X):
            off = side * width
            foot = axle + off
            rod("Dropout", foot, line + off + self.axis * 0.029, 0.021, fork, lower, 24)
            sleeve(
                lower, "Axle clamp", foot, side, [(-11, 17), (10, 17), (12, 14)], fork
            )
            sleeve(lower, "Axle plug", foot, side, [(12, 10), (14, 10)], self.dark, 8)
            casting = rod(
                "Cast lower",
                line + off + self.axis * 0.022,
                end + off,
                0.0235,
                fork,
                lower,
                32,
            )
            if side.x < 0 and s.get("forkLabel"):
                ink = finish(
                    "Fork transfer", s.get("forkInk", "#dddddd"), 0.32, 0.18, 0.4
                )

                def layout(t, h):
                    return line.lerp(end, 0.19 + 0.50 * t) + self.axis.cross(X) * h

                print_mark(lower, casting, s["forkLabel"], 0.16, 0.028, layout, ink)
            sleeve(
                lower,
                "Dust seal",
                end + off,
                self.axis,
                [(-20, 24), (-4, 25), (1, 25), (3, 22)],
                self.black,
            )
            rod(
                "Stanchion",
                end + off,
                (steer_top if s["dual"] else self.bottom) + off + rake,
                0.020 if s["dual"] else 0.018,
                hard,
                steer,
                32,
            )
            for crown in (
                [self.bottom - self.axis * 0.02, steer_top]
                if s["dual"]
                else [self.bottom - self.axis * 0.02]
            ):
                rod("Crown", crown, crown + off + rake, 0.019, self.black, steer, 24)
                crown = crown + rake
                sleeve(
                    steer,
                    "Crown clamp",
                    crown + off,
                    self.axis,
                    [(-14, 24), (12, 24)],
                    self.black,
                )
                sleeve(
                    steer,
                    "Compression dial",
                    crown + off,
                    self.axis,
                    [(12, 13), (18, 13)],
                    self.dark,
                    12,
                )
            tip = bar + side * s["barWidth"] * 0.0005 + Y * 0.04 + Z * 0.027
            grip = tip - side * 0.065
            round_tube(
                "Riser bar",
                [
                    (bar, 0.0175),
                    (bar + side * 0.085, 0.017),
                    (bar + side * 0.15 + Z * 0.023 + Y * 0.012, 0.014),
                    (tip - side * 0.145, 0.0112),
                    (tip, 0.0112),
                ],
                self.black,
                steer,
            )
            contact = pivot("Grip_R" if side.x < 0 else "Grip_L", steer, grip, side)
            sleeve(
                contact,
                "Lock-on",
                tip,
                side,
                [(-132, 14), (-128, 16), (-6, 16), (0, 17)],
                self.rubber,
            )
            for t in range(-125, 0, 5):
                sleeve(
                    contact,
                    "Grip rib",
                    tip,
                    side,
                    [(t, 16.3), (t + 1, 16.3)],
                    self.rubber,
                    16,
                )
            sleeve(
                contact, "Grip clamp", tip, side, [(-135, 17), (-127, 17)], self.dark
            )
            lever = tip - side * 0.155
            box(
                "Master cylinder",
                lever - Y * 0.019,
                (0.016, 0.033, 0.013),
                self.dark,
                steer,
                0.005,
            )
            hose(
                "Brake lever",
                [
                    lever,
                    lever - Y * 0.06 - Z * 0.036,
                    lever + side * 0.065 - Y * 0.052 - Z * 0.029,
                    lever + side * 0.083 - Y * 0.058 - Z * 0.031,
                ],
                0.005,
                self.black,
                steer,
            )
            line_end = self.bottom + side * 0.067
            hose(
                "Hydraulic brake",
                [
                    lever - Y * 0.041,
                    bar + side * 0.087 - Y * 0.1 - Z * 0.069,
                    self.head - Y * 0.112 - Z * 0.115,
                    line_end,
                    self.caliper if side.x > 0 else self.head - self.axis * 0.058,
                ],
                0.0026,
                self.rubber,
                steer,
            )
        # Arch offset from the stanchions, measured along the fork rather than vertically.
        crown = bridge - Y * 0.051
        hose(
            "Fork arch",
            [
                bridge - X * width - self.axis * 0.065,
                crown - X * 0.048 - self.axis * 0.02,
                crown,
                crown + X * 0.048 - self.axis * 0.02,
                bridge + X * width - self.axis * 0.065,
            ],
            0.012,
            fork,
            lower,
        )

    def saddle(self):
        face = self.pt(*self.s["saddle"])
        foot = face - Z * 0.048
        axis = (foot - self.seat).normalized()
        post = pivot("SeatpostAxis", self.root, self.seat, axis)
        pivot("SaddleContact", post, face, Z)
        sleeve(self.root, "Binder", self.seat, axis, [(-14, 22), (2, 22)], self.dark)
        rod("Seatpost", self.seat - axis * 0.02, foot, 0.0157, self.black, post, 32)
        if self.s.get("dropper"):
            sleeve(
                post,
                "Dropper",
                foot,
                axis,
                [(-162, 16), (-16, 16)],
                finish("Dropper coating", self.s["dropper"], 0.22, 0.7),
            )
        rod(
            "Rail clamp", foot - X * 0.024, foot + X * 0.024, 0.013, self.dark, post, 24
        )
        for side in (-X, X):
            start = foot + side * 0.019
            hose(
                "Rail",
                [
                    face
                    + Y * 0.091
                    - Z * (0.026 if self.s["dual"] else 0.013)
                    + side * 0.019,
                    start + Y * 0.041,
                    start - Y * 0.045,
                    face
                    - Y * 0.087
                    - Z * (0.001 if self.s["dual"] else 0.014)
                    + side * 0.009,
                ],
                0.0037,
                self.dark,
                post,
            )
        slope = 0.16 if self.s["dual"] else 0.01
        sweep(
            "Saddle",
            [
                (
                    face + Y * y * 0.001 - Z * (h + slope * y) * 0.001,
                    w * 0.001,
                    d * 0.001,
                )
                for y, h, w, d in [
                    (126, 5, 42, 7),
                    (110, 9, 65, 14),
                    (74, 12, 70, 16),
                    (25, 15, 51, 15),
                    (-41, 14, 24, 13),
                    (-112, 13, 18, 12),
                    (-132, 16, 13, 8),
                    (-137, 18, 7, 4),
                ]
            ],
            self.rubber,
            post,
            32,
            0.76,
        )

    def idler(self):
        width = self.back - 0.018
        q = self.pt(*self.s["idler"]) - X * width
        pulley = pivot("Idler", self.root, q, X)
        gear("High pivot idler", q, 0.038, 0.003, 19, self.black, pulley)
        rod("Idler spindle", q - X * 0.009, q + X * width, 0.011, self.steel, pulley)

    def drive(self):
        s = self.s
        crank = pivot("CrankPivot", self.root, self.bb, X)
        width = self.back - 0.018
        front = self.bb - X * width
        rear = self.rear - X * width
        radius = 0.073 if s["dual"] else 0.064
        if s.get("twinChain"):
            front -= X * 0.011
            radius = 0.054
        sprocket(
            "Narrow wide",
            front,
            radius,
            0.002,
            round(radius / 0.00203),
            self.dark,
            crank,
        )
        for i in range(4):
            a = i * math.pi / 2 + 0.6
            q = front + (0.046 * math.cos(a)) * Y + (0.046 * math.sin(a)) * Z
            rod("Chainring bolt", q, q - X * 0.005, 0.005, self.steel, crank, 8)
        for sign in (-1, 1):
            side = X * sign
            at = self.bb + side * (width + 0.018)
            tip = at - Y * (s["crank"] * 0.001 * -sign)
            sweep(
                "Crank arm",
                [
                    (at + Y * 0.014 * -sign, 0.01, 0.016),
                    (at, 0.012, 0.023),
                    (tip, 0.009, 0.016),
                    (tip - Y * 0.012 * -sign, 0.007, 0.011),
                ],
                self.black,
                crank,
                16,
                0.58,
            )
            rod("Spindle", self.bb, at, 0.014, self.dark, crank)
            foot = tip + side * 0.071
            pedal = pivot("Pedal_R" if sign < 0 else "Pedal_L", crank, tip, X)
            pivot(
                "PedalContact_R" if sign < 0 else "PedalContact_L",
                pedal,
                foot + Z * 0.01,
                Z,
            )
            rod(
                "Pedal axle",
                tip - side * 0.009,
                foot + side * 0.047,
                0.008,
                self.steel,
                pedal,
            )
            for d in (-1, 1):
                box(
                    "Platform",
                    foot + Y * 0.045 * d,
                    (0.052, 0.006, 0.007),
                    self.dark,
                    pedal,
                    0.003,
                )
                box(
                    "Rail",
                    foot + X * 0.046 * d,
                    (0.006, 0.045, 0.007),
                    self.dark,
                    pedal,
                    0.003,
                )
                for j in range(-2, 3):
                    q = foot + Y * 0.045 * d + X * 0.02 * j
                    rod(
                        "Traction pin",
                        q - Z * 0.01,
                        q + Z * 0.01,
                        0.0017,
                        self.steel,
                        pedal,
                        6,
                    )
        cassette = pivot("Freehub", self.swing, rear, X)
        count = 7 if s["dual"] else 12
        teeth = (
            [25, 21, 19, 17, 15, 13, 11]
            if count == 7
            else [52, 42, 36, 32, 28, 24, 21, 18, 16, 14, 12, 10]
        )
        for i, n in enumerate(teeth):
            sprocket(
                "Sprocket",
                rear + X * ((count - 2 - i) * 0.0036),
                n * 0.00203,
                0.00085,
                n,
                self.dark if i % 2 else self.steel,
                cassette,
            )
        derailleur = pivot("Derailleur", self.swing, rear, X)
        guide = rear + Y * 0.018 - Z * 0.056
        tension = guide - Y * 0.06 - Z * (0.056 if count == 7 else 0.084)
        for q in (guide, tension):
            gear("Jockey", q, 0.023, 0.002, 12, self.black, derailleur)
        rod(
            "Knuckle", rear - X * 0.012, guide - X * 0.012, 0.015, self.dark, derailleur
        )
        rod(
            "Cage", guide - X * 0.006, tension - X * 0.006, 0.009, self.dark, derailleur
        )
        path = [rear + Y * 0.026, rear + Z * 0.026]
        if s.get("twinChain"):
            q = self.pt(*s["idler"]) - X * width
            pinion = bpy.data.objects["Idler"]
            gear("Countershaft", q - X * 0.011, 0.045, 0.002, 22, self.dark, pinion)
            axis = (q - self.bb + X * width).normalized()
            radial = axis.cross(X)
            primary = []
            for center, r, sign in [(q - X * 0.011, 0.045, 1), (front, radius, -1)]:
                for i in range(13):
                    a = i * math.pi / 12
                    primary.append(
                        center + r * sign * (math.cos(a) * radial + math.sin(a) * axis)
                    )
            chain("Primary chain", primary, self.steel, self.dark, self.root)
            path.extend(
                q
                + 0.038
                * (Z * math.cos(i * math.pi / 10) - Y * math.sin(i * math.pi / 10))
                for i in range(11)
            )
        elif s.get("idler"):
            q = self.pt(*s["idler"]) - X * width
            path.extend(
                [q + Y * 0.02 + Z * 0.032, q + Z * 0.038, q - Y * 0.027 + Z * 0.027]
            )
        if not s.get("twinChain"):
            path.extend(
                front
                + radius
                * (Z * math.cos(i * math.pi / 10) - Y * math.sin(i * math.pi / 10))
                for i in range(11)
            )
        path.extend(
            [
                tension - Z * 0.023,
                tension + Y * 0.023,
                guide - Y * 0.022,
                guide - Z * 0.022,
                guide + Y * 0.022,
            ]
        )
        chain("Chain", path, self.steel, self.dark, self.root)

    def assemble(self):
        self.frame()
        if self.s.get("idler"):
            self.idler()
        if not self.s.get("frameset"):
            self.steer = pivot("SteerPivot", self.root, self.head, self.axis)
            self.lower = pivot("ForkSlider", self.steer, self.front, self.axis)
            self.wheels()
            self.cockpit()
            self.saddle()
            self.drive()
        number = int(self.root.name[-2:])
        if number > 2:
            if number <= 15:
                from bike_dh_detail import refine
            elif number <= 28:
                from bike_trail_detail import refine
            else:
                from bike_xc_detail import refine
            refine(self)
        hardware(self)
        enamel(self, self.textures)
        set_origins()
        bpy.context.view_layer.update()


def build(name, directory):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    ORIGINS.clear()
    spec = json.loads(
        (BIKES / name / "Source/spec.json").read_text(encoding="utf-8-sig")
    )
    assert (ROOT / "Research/Bikes" / spec["reference"]).is_file(), spec["reference"]
    if name == "Bike02":
        from bike02_rebuild import V10

        bike = V10(name, spec)
    else:
        bike = Bike(name, spec)
    bike.textures = directory / name / "Textures"
    bike.assemble()
    if name == "Bike02":
        bike.cycle()
    for area in bpy.context.screen.areas:
        if area.type == "VIEW_3D":
            space = area.spaces.active
            space.overlay.show_overlays = False
            space.shading.color_type = "MATERIAL"
            space.shading.type = "MATERIAL"
            space.region_3d.view_location = (0, 0, 0.54)
            space.region_3d.view_distance = 2.2
            space.region_3d.view_rotation = Vector((1, 0.52, -0.18)).to_track_quat(
                "-Z", "Y"
            )
    source = directory / name / "Source" / (name + ".blend")
    export = directory / name / "Export" / (name + ".glb")
    for dest in (source, export):
        dest.parent.mkdir(parents=True, exist_ok=True)
    bpy.context.preferences.filepaths.save_version = 0
    bpy.ops.wm.save_as_mainfile(filepath=str(source), compress=True)
    batch_export_meshes()
    for obj in bpy.context.scene.objects:
        if obj.type == "MESH" and any(len(f.vertices) > 4 for f in obj.data.polygons):
            modifier = obj.modifiers.new("Export tangents", "TRIANGULATE")
            modifier.min_vertices = 5
    if "FINISHED" not in bpy.ops.export_scene.gltf(
        filepath=str(export),
        export_format="GLB",
        export_apply=True,
        export_extras=True,
        export_tangents=True,
        export_animations=name == "Bike02",
        export_animation_mode="SCENE",
        export_anim_scene_split_object=False,
        export_frame_range=True,
        export_force_sampling=True,
    ):
        raise RuntimeError("Export failed")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bikes", nargs="+")
    parser.add_argument("--output", type=Path, default=BIKES)
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1 :])
    for name in args.bikes:
        build(name, args.output.resolve())
