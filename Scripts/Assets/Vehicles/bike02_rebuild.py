"""V10.8 MY25. Enter through bike_series.py. Coordinates fitted to the 1280 px studio view."""

import itertools
import math

import bpy
from bike01 import add_box, box, mesh, rod
from bike01_rebuild import ORIGINS, X, Y, Z, fuse, hose, pivot, round_tube, sleeve, turn
from bike_series import Bike, finish, print_mark
from mathutils import Matrix


class V10(Bike):
    def frame(self):
        s = self.s
        root = self.root
        p = self.pt
        self.silver = finish("Cut foil", "#7a7c81", 0.26, 0.68, 0.52)
        self.blue = finish("Compression adjuster", "#107aca", 0.2, 0.68)
        self.orange = finish("Shock orange", "#ed5416", 0.32)
        self.void = finish("Cutout shadow", "#09090b", 0.55, 0)
        self.main = p(*s["pivot"])
        self.fixed = p(*s["upperFixed"])
        self.joint = p(*s["upper"])
        self.k = p(*s["lowerJoint"])
        self.a, self.b = [p(*point) for point in s["shock"]]
        self.swing = pivot("RearTriangle", root, self.k, X)
        self.top = pivot("VPPUpper", root, self.fixed, X)
        self.bottom_link = pivot("VPPLower", root, self.main, X)
        pivot("UpperJournal", self.swing, self.joint, X)
        pivot("UpperBearing", self.top, self.joint, X)
        pivot("LowerBearing", self.bottom_link, self.k, X)
        self.upper_eye = pivot("ShockMount_A", root, self.a, X)
        self.lower_eye = pivot("ShockMount_B", self.bottom_link, self.b, X)
        # A separate, almost horizontal seat bridge leaves the through window open.
        sections = [
            self.profile(root, key, s[key], self.paint)
            for key in ("down", "top", "post")
        ]
        for name, stations in [
            (
                "Seat yoke",
                [
                    (450, 685, 51, 47),
                    (478, 667, 48, 37),
                    (545, 655, 43, 24),
                    (599, 645, 47, 26),
                    (628, 628, 54, 35),
                ],
            ),
            (
                "Shock tower",
                [
                    (627, 514, 66, 51),
                    (620, 565, 60, 51),
                    (618, 626, 46, 38),
                    (620, 674, 45, 38),
                    (639, 709, 47, 36),
                ],
            ),
            (
                "Trunnion ear",
                [(611, 590, 59, 40), (636, 562, 66, 52), (683, 538, 71, 53)],
            ),
            (
                "Lower boss",
                [
                    (451, 355, 76, 53),
                    (469, 387, 64, 52),
                    (484, 405, 63, 39),
                    (503, 390, 65, 30),
                ],
            ),
        ]:
            sections.append(self.profile(root, name, stations, self.paint))
        sections.append(
            sleeve(
                root,
                "Head",
                self.head,
                self.axis,
                [(-110, 36), (-96, 36), (-38, 31), (-6, 33), (0, 33)],
                self.paint,
            )
        )
        sections.append(
            sleeve(root, "BB", self.bb, X, [(-41.5, 29), (41.5, 29)], self.paint)
        )
        body = fuse(sections, "V10 CC monocoque", 0.00195, 24)
        self.pin(root, self.bb, 0.043, 0.021)
        self.pin(root, self.main, 0.041, 0.016)
        for origin, profile in [
            (self.head, [(0, 28), (6, 28), (10, 23), (25, 19)]),
            (self.bottom, [(-12, 28), (4, 28)]),
        ]:
            sleeve(root, "Headset", origin, self.axis, profile, self.black)
        self.profile(
            root,
            "Shuttle pad",
            [
                (557, 357, 42, 10),
                (634, 410, 53, 10),
                (696, 480, 54, 9),
                (721, 527, 44, 8),
            ],
            self.rubber,
        )
        self.profile(
            root,
            "Bash cover",
            [
                (431, 329, 45, 11),
                (462, 322, 76, 11),
                (519, 338, 58, 13),
                (559, 361, 43, 9),
            ],
            self.rubber,
        )
        # The lettering runs up the steep part of the downtube, clear of the shock eye.
        from bike01_paint import lacquer_mark
        from bike01_rebuild import lettering
        from bike_xc_detail import SANTA

        contours = []
        offset = 0
        for char in "SANTA CRUZ":
            if char == " ":
                offset += 22
                continue
            for poly in SANTA[char]:
                contours.append(
                    [((offset + x + 0.25 * (66 - y)) * 760 / 636, y) for x, y in poly]
                )
            offset += 67
        lettering(
            root,
            body,
            "V10 graphite transfer",
            contours,
            p(687, 570),
            p(873, 828),
            0.033,
            finish("Graphite lettering", "494a51", 0.23, 0.6, 0.8),
        )
        lacquer_mark(root, "V10 graphite transfer", body)
        for side in (-1, 1):
            self.profile(
                root,
                "Fork stop",
                [(843, 883, 11, 20), (875, 915, 15, 26), (893, 934, 11, 20)],
                self.black,
                side * 29,
            )
            for x, z in [(851, 890), (883, 923)]:
                sleeve(
                    root,
                    "Stop screw",
                    p(x, z, side * 36),
                    -side * X,
                    [(0, 4), (1, 4)],
                    self.dark,
                    8,
                )
        # Splayed rear legs, joined through the upright in front of the tyre.
        for side in (-1, 1):
            pieces = []
            for key, offsets in [
                ("stay", [79, 77, 62, 52, 47, 44]),
                ("chainstay", [79, 77, 66, 61, 54, 46]),
            ]:
                pieces.append(
                    self.profile(
                        self.swing,
                        key,
                        s[key],
                        self.tail,
                        lambda i, x, z, side=side, offsets=offsets: side * offsets[i],
                    )
                )
            pieces.append(
                self.profile(
                    self.swing,
                    "Upright",
                    [
                        (367, 335, 26, 31),
                        (391, 388, 25, 48),
                        (416, 454, 23, 54),
                        (454, 520, 27, 51),
                        (484, 552, 32, 39),
                    ],
                    self.tail,
                    side * 49,
                )
            )
            leg = fuse(pieces, "V10 rear leg", 0.00185, 14)
            if side == 1:
                print_mark(
                    self.swing,
                    leg,
                    "VPP",
                    0.048,
                    0.011,
                    lambda t, h: p(360 + t * 44, 510 + t * 18 + h * 1000),
                    self.silver,
                )
            chip = self.rear - X * side * 0.09
            box(
                "Adjustable dropout",
                chip,
                (0.006, 0.022, 0.013),
                self.dark,
                self.swing,
                0.006,
            )
            sleeve(
                self.swing,
                "Flip chip",
                chip,
                -side * X,
                [(5, 12), (8, 11)],
                self.black,
                24,
            )
            sleeve(
                self.swing,
                "Axle bolt",
                chip,
                -side * X,
                [(8, 6), (8.5, 6)],
                self.steel,
                6,
            )
            # Twin open side plates around the black shock. Upper rocker carries the relief pocket.
            for offset in (36,):
                self.profile(
                    self.top,
                    "Rocker spine",
                    [
                        (468, 670, 16, 35),
                        (490, 651, 15, 30),
                        (488, 581, 15, 24),
                        (489, 555, 16, 36),
                    ],
                    self.dark,
                    side * offset,
                )
                self.profile(
                    self.top,
                    "Rocker recess",
                    [(486, 641, 2, 13), (489, 624, 3, 14), (489, 582, 2, 11)],
                    self.void,
                    side * 44,
                )
            self.profile(
                self.bottom_link,
                "Lower bellcrank",
                [(426, 377, 12, 36), (451, 383, 12, 42), (483, 403, 13, 36)],
                self.dark,
                side * 35,
            )
            self.profile(
                self.bottom_link,
                "Damper clevis",
                [(416, 432, 12, 29), (433, 399, 12, 31), (463, 393, 12, 27)],
                self.dark,
                side * 35,
            )
        self.pin(self.top, self.fixed, 0.046, 0.015)
        self.pin(self.top, self.joint, 0.058, 0.016)
        self.pin(self.bottom_link, self.k, 0.054, 0.016)
        self.pin(self.swing, self.rear, 0.084, 0.012)
        self.profile(
            self.swing,
            "Stay armour",
            [
                (52, 353, 26, 12),
                (209, 356, 25, 12),
                (309, 354, 28, 16),
                (356, 347, 28, 15),
            ],
            self.rubber,
            68,
        )
        for i in range(11):
            x = 100 + 20 * i
            self.profile(
                self.swing,
                "Rubber rib",
                [(x, 361, 24, 6), (x + 12, 361, 24, 6)],
                self.rubber,
                68,
            )
        self.profile(
            self.swing,
            "Link mudguard",
            [(467, 564, 67, 6), (431, 548, 72, 7), (396, 535, 69, 5)],
            self.black,
        )
        self.shock()

    def shock(self):
        a, b = self.a, self.b
        housing = self.upper_eye
        self.pin(housing, a, 0.034, 0.013)
        self.pin(self.lower_eye, b, 0.041, 0.014)
        axis = (b - a).normalized()
        sleeve(
            housing,
            "DHX2",
            a,
            axis,
            [
                (9, 14),
                (17, 21),
                (46, 21),
                (51, 24),
                (57, 24),
                (59, 18),
                (137, 18),
                (140, 16),
            ],
            self.black,
        )
        sleeve(self.lower_eye, "Damper shaft", b, -axis, [(8, 9), (138, 9)], self.steel)
        sleeve(
            self.lower_eye,
            "Spring perch",
            b,
            -axis,
            [(18, 19), (21, 30), (26, 30)],
            self.dark,
        )
        for i in range(6):
            sleeve(
                housing,
                "Preload thread",
                a,
                axis,
                [(31 + i * 2, 21.4), (32 + i * 2, 21.4)],
                self.dark,
            )
        start = a + axis * 0.055
        self.spring = pivot("Coil", housing, start)
        self.spring_node = self.spring
        helix = []
        for i in range(225):
            t = i / 224
            angle = t * math.tau * 8
            v = X * math.sin(angle) + axis.cross(X) * math.cos(angle)
            helix.append(
                (start + axis * (t * ((b - a).length - 0.081)) + v * 0.025, 0.0043)
            )
        round_tube(
            "Spring steel",
            helix,
            finish("Black coil", "121213", 0.19, 0.46, 0.76),
            self.spring,
            12,
        )
        base = a + axis * 0.02 + axis.cross(X) * (-0.051)
        v = (self.pt(509, 585) - base).normalized()
        rod("Oil bridge", a + axis * 0.029, base, 0.015, self.black, housing, 24)
        can = sleeve(
            housing,
            "Reservoir",
            base,
            v,
            [(-6, 14), (3, 18), (22, 18), (27, 15), (84, 15), (87, 17), (91, 16)],
            self.black,
        )
        sleeve(housing, "Dial", base, v, [(-10, 13), (-6, 13)], self.blue, 24)
        print_mark(
            housing,
            can,
            "FOX",
            0.032,
            0.012,
            lambda t, h: base + v * (0.074 - t * 0.032) - v.cross(X) * h,
            self.orange,
        )
        pivot("ShaftStart", self.lower_eye, b - axis * 0.026)
        pivot("SpringEnd", self.spring, b - axis * 0.026)

    def wheels(self):
        super().wheels()
        ivory = finish("Tyre applique", "cbc8c4", 0.67, 0)
        red = finish("Reserve red", "c7142c", 0.33)
        for name, label in [("RearAxle", "MINION DHR II"), ("FrontAxle", "ASSEGAI")]:
            node = bpy.data.objects[name]
            center = ORIGINS[node]
            casing = next(o for o in node.children if o.name.startswith("Casing"))
            labels = [o for o in node.children if o.name.startswith("Print MAXXIS")]
            for o in labels:
                mean = sum((v.co.z - center.z) for v in o.data.vertices)
                if mean > 0:
                    bpy.data.objects.remove(o, do_unlink=True)
                else:
                    o.data.transform(
                        Matrix.Translation(center)
                        @ Matrix.Rotation(0.16, 4, "X")
                        @ Matrix.Translation(-center)
                    )
            r = center.z - 0.034

            def arc(t, h, r=r, center=center):
                a = 0.20 + (0.5 - t) * 0.155 / r
                return center + (r + h) * (Y * math.sin(a) + Z * math.cos(a))

            print_mark(node, casing, label, 0.155, 0.014, arc, ivory)
            for sign in (-1, 1):
                box(
                    "Reserve tab",
                    center + X * 0.0193 - Z * sign * (r - 0.04),
                    (0.0006, 0.015, 0.009),
                    red,
                    node,
                    0.0003,
                )
                for j in range(-2, 3):
                    box(
                        "Reserve slash",
                        center + X * 0.02 - Z * sign * (r - 0.04) + Y * 0.004 * j,
                        (0.0004, 0.0008, 0.003),
                        ivory,
                        node,
                    )
            for i in range(4):
                angle = -0.095 - i * 0.034
                q = (
                    center
                    - X * 0.0318
                    + r * (math.sin(angle) * Y + math.cos(angle) * Z)
                )
                box(
                    "Compound marking",
                    q,
                    (0.0004, 0.004, 0.002),
                    self.orange if i % 2 else ivory,
                    node,
                )
        hose_obj = bpy.data.objects.get("Rear hose")
        if hose_obj:
            bpy.data.objects.remove(hose_obj, do_unlink=True)
        hose(
            "Rear hydraulic line",
            [
                self.rear + X * 0.073 - Y * 0.052 + Z * 0.077,
                self.pt(109, 411, -76),
                self.pt(269, 472, -69),
                self.pt(453, 547, -58),
            ],
            0.0026,
            self.rubber,
            self.swing,
        )

    def cockpit(self):
        super().cockpit()
        plate = sleeve(
            self.root,
            "Head badge",
            self.head,
            self.axis,
            [(-72, 33.7), (-43, 33.7)],
            self.silver,
            48,
        )
        # A front-facing foil segment between the crowns.
        import bmesh

        bm = bmesh.new()
        bm.from_mesh(plate.data)
        axis = self.axis.cross(X)
        bmesh.ops.delete(
            bm,
            geom=[v for v in bm.verts if (v.co - self.head).dot(axis) > -0.026],
            context="VERTS",
        )
        bm.to_mesh(plate.data)
        bm.free()
        for side in (-1, 1):
            point = self.head + self.axis * 0.026 + X * 0.064 * side
            rake = (
                self.front
                - self.bottom
                - self.axis * (self.front - self.bottom).dot(self.axis)
            )
            sleeve(
                self.steer,
                "Grip X2 adjuster",
                point + 0.78 * rake,
                self.axis,
                [(17, 11), (21, 11)],
                self.blue if side < 0 else self.dark,
                24,
            )
        casting = next(o for o in self.lower.children if o.name == "Cast lower")
        foot = self.front + self.axis * 0.186
        print_mark(
            self.lower,
            casting,
            "40",
            0.032,
            0.014,
            lambda t, h: foot + self.axis * h + (t - 0.5) * 0.032 * self.axis.cross(X),
            finish("Factory gold", "dfab51", 0.35, 0.6),
        )

    def drive(self):
        super().drive()
        for obj in list(self.root.children):
            if obj.name in ("Chain", "Chain pin heads"):
                bpy.data.objects.remove(obj, do_unlink=True)
        front = self.bb - X * 0.0605
        rear = self.rear - X * 0.0605
        self.runs = []
        guide = rear + 0.018 * Y - 0.056 * Z
        tension = guide - 0.06 * Y - 0.056 * Z
        self.links(
            self.root,
            [
                front
                + 0.073
                * (Z * math.cos(i * math.pi / 18) - Y * math.sin(i * math.pi / 18))
                for i in range(19)
            ],
        )
        self.links(
            self.swing,
            [
                rear + 0.026 * Z,
                rear + 0.019 * (Z + Y),
                rear + 0.026 * Y,
                guide + 0.023 * Y,
                guide - Z * 0.022,
                guide - Y * 0.022,
                tension + Y * 0.023,
                tension + 0.016 * (Y - Z),
                tension - 0.023 * Z,
            ],
        )
        for name, base, tip in [
            ("Top chain", front + Z * 0.073, rear + Z * 0.026),
            ("Return chain", front - Z * 0.073, tension - Z * 0.023),
        ]:
            node = pivot(name, self.root, base)
            self.links(node, [base, tip])
            self.runs.append((node, base, tip))
        sleeve(
            self.root,
            "Guide roller",
            front + Z * 0.079,
            X,
            [(-9, 11), (9, 11)],
            self.black,
        )
        self.profile(
            self.root,
            "Upper guide",
            [(403, 417, 17, 9), (440, 436, 18, 15), (471, 433, 19, 18)],
            self.black,
            59,
        )
        self.profile(
            self.root,
            "Chain guide mount",
            [(465, 361, 9, 30), (462, 432, 10, 17)],
            self.dark,
            47,
        )
        arm = bpy.data.objects["Crank arm"]
        print_mark(
            arm.parent,
            arm,
            "X01",
            0.054,
            0.016,
            lambda t, h: self.bb - Y * (0.096 + t * 0.054) + Z * h,
            self.silver,
        )

    def links(self, node, points):
        verts, faces, pins, ends = [], [], [], []
        for a, b in itertools.pairwise(points):
            d = (b - a).normalized()
            n = d.cross(X)
            count = max(1, round((b - a).length / 0.0127))
            step = (b - a).length / count
            for i in range(count):
                q = a.lerp(b, (i + 0.5) / count)
                for sign in (-1, 1):
                    add_box(
                        verts,
                        faces,
                        q + X * sign * (0.0033 if i % 2 else 0.0023),
                        X * 0.0007,
                        d * (step * 0.52),
                        n * 0.0036,
                    )
                add_box(
                    pins,
                    ends,
                    q + d * (step * 0.42),
                    X * 0.0042,
                    d * 0.0017,
                    n * 0.0019,
                )
        mesh("Outer plates", verts, faces, self.steel, node, False)
        mesh("Hollow rivets", pins, ends, self.dark, node, False)

    def solve(self, theta):
        # The lower bearing lies on the crank link and on a circle centred at
        # the fixed upper pivot minus the rotated upright. Pick the rest branch.
        rot = Matrix.Rotation(theta, 3, "X")
        v = self.k - self.main
        line = self.fixed - self.main - rot @ (self.joint - self.k)
        c = (
            v.length_squared
            + line.length_squared
            - (self.joint - self.fixed).length_squared
        ) / (2 * v.length * line.length)
        if abs(c) > 1:
            raise ValueError((theta, c))
        branch = math.copysign(
            1, turn(self.fixed - self.main - (self.joint - self.k), v)
        )
        angle = turn(v, line) + branch * math.acos(c)
        low = Matrix.Rotation(angle, 3, "X")
        q = self.main + low @ v
        upper = turn(
            self.joint - self.fixed, q + rot @ (self.joint - self.k) - self.fixed
        )
        axle = q + rot @ (self.rear - self.k)
        eye = self.main + low @ (self.b - self.main)
        return angle, q, upper, axle, eye

    def cycle(self):
        scene = bpy.context.scene
        scene.frame_start, scene.frame_end = 1, 49
        scene.name = "V10_VPP"
        scene.render.fps = 24

        def axial(node, vector):
            basis = Matrix.Rotation(turn(Z, vector), 4, "X")
            for child in node.children:
                if child.type == "MESH":
                    child.data.transform(basis.inverted())
                else:
                    child.location = basis.inverted().to_3x3() @ child.location

        axial(self.spring, self.b - self.a)
        for node, base, tip in self.runs:
            axial(node, tip - base)
        for frame in range(1, 50):
            lift = 0.104 * (1 - math.cos(math.tau * (frame - 1) / 48))
            lo, hi = 0, 0.34
            for _ in range(22):
                theta = (lo + hi) * 0.5
                angle, q, upper, axle, eye = self.solve(theta)
                if axle.z < self.rear.z + lift:
                    lo = theta
                else:
                    hi = theta
            if frame in (1, 49):
                theta, angle, q, upper, eye = 0, 0, self.k, 0, self.b
            self.swing.location = q
            self.swing.keyframe_insert(data_path="location", frame=frame)
            shock = turn(self.b - self.a, eye - self.a)
            for obj, x in [
                (self.swing, theta),
                (self.top, upper),
                (self.bottom_link, angle),
                (self.upper_eye, shock),
                (self.lower_eye, shock - angle),
            ]:
                obj.rotation_euler.x = x
                obj.keyframe_insert(data_path="rotation_euler", frame=frame)

            def key(node, x, scale, frame=frame):
                node.rotation_euler.x = x
                node.scale.z = scale
                for attr in ("rotation_euler", "scale"):
                    node.keyframe_insert(data_path=attr, frame=frame)

            key(
                self.spring,
                turn(Z, self.b - self.a),
                ((eye - self.a).length - 0.081) / ((self.b - self.a).length - 0.081),
            )
            for node, base, tip in self.runs:
                vec = q + Matrix.Rotation(theta, 3, "X") @ (tip - self.k) - base
                key(
                    node,
                    turn(Z, tip - base) + turn(tip - base, vec),
                    vec.length / (tip - base).length,
                )
        scene.frame_set(1)
