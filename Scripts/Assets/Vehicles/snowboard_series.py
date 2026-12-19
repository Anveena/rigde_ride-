"""Blender 5.3, unpacked assembly first, then batch static meshes by moving parent.

Project units in mm until xv.part converts to m. Reference photographs remain
unchanged. Coordinates sample their measured silhouettes and mounting pattern.
"""

import argparse
import math
import sys
from pathlib import Path
from urllib.parse import quote

import bpy
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import snowboard01 as xv
from snowboard_specs import BOARDS

ROOT = Path(__file__).resolve().parents[3]
LIBRARY = ROOT / "Assets/Vehicles/Snowboards"
PHOTOS = ROOT / "Research/Snowboards"


def curve(knots):
    """Monotone cubic spline, including horizontal tangents at extrema."""
    x, y = np.asarray(knots, float).T
    h = np.diff(x)
    d = np.diff(y) / h
    m = np.zeros_like(x)
    m[0], m[-1] = d[0], d[-1]
    for i in range(1, len(x) - 1):
        a, b = d[i - 1], d[i]
        if a * b > 0:
            m[i] = 3 * (h[i - 1] + h[i]) / ((h[i - 1] + 2 * h[i]) / a + (h[i] + 2 * h[i - 1]) / b)

    def evaluate(t):
        i = max(0, min(len(h) - 1, int(np.searchsorted(x, t) - 1)))
        f = min(1, max(0, (t - x[i]) / h[i]))
        return (
            y[i]
            + (3 - 2 * f) * f * f * (y[i + 1] - y[i])
            + h[i] * f * (1 - f) * ((1 - f) * m[i] - f * m[i + 1])
        )

    return evaluate


class Shape:
    def __init__(self, spec):
        self.spec = spec
        self.length = spec.length
        self.first, tail, waist = spec.cut
        self.last = spec.length - tail
        self.mid = spec.length / 2 + waist
        self.height = curve(spec.profile)
        self.notch = curve(spec.notch) if spec.notch else lambda _: 0

        def end_curve(values, extent):
            # Interpolate squared span at the tips to avoid a sharp point.
            return curve(
                [(x, f * f) for x, f in zip((0, 8, 20, 40, 65, 100, 140), values) if x < extent]
                + [(extent, 1), (extent + 10, 1)]
            )

        self.nose = end_curve(spec.nose, self.first)
        self.tail = end_curve(spec.tail, tail)
        stance, setback, count, shift = spec.mounting
        self.centers = [self.length / 2 + setback + k * stance / 2 for k in (-1, 1)]
        shifts = shift if isinstance(shift, tuple) else (shift, shift)
        self.rows = [
            [c + delta + 20 * j - 10 * (count - 1) for j in range(count)]
            for c, delta in zip(self.centers, shifts)
        ]
        if spec.float_pack:
            for group in self.rows:
                group.append(group[-1] + 40)
        knots = {0, self.first, self.mid, self.last, spec.length, *self.centers}
        knots.update(s for group in self.rows for s in group)
        knots.update(round(spec.length * r, 5) for r, _ in spec.profile)
        knots.update(range(0, spec.length, 5))
        knots.update(p for d in (1, 2, 3, 7, 8, 12) for p in (d, spec.length - d))
        self.stations = sorted(knots)
        self.correction = 0
        if spec.grip or spec.serration:
            # A lobe can move the minimum away from the centreline station.
            # Find the correction for this sampled mesh with zero value and
            # zero slope at the shoulders.
            self.correction = min(
                (self.section(s)[0] * 2 - spec.widths[1]) / self.envelope(s)
                for s in self.stations
                if self.first < s < self.last
            )

    def envelope(self, s):
        t = (s - self.mid) / ((self.first if s < self.mid else self.last) - self.mid)
        return (1 - t * t) ** 2

    def section(self, s):
        nose, waist, tail = self.spec.widths
        if s < self.first:
            width = nose * math.sqrt(self.nose(s))
        elif s > self.last:
            width = tail * math.sqrt(self.tail(self.length - s))
        else:
            front = s < self.mid
            t = abs((s - self.mid) / ((self.first if front else self.last) - self.mid))
            power = self.spec.bend[int(not front)]
            width = waist + ((nose if front else tail) - waist) * t**power * (1 + power * (1 - t**12) / 12)
            # Seven small contact lobes across the running length.
            q = (s - self.first) / (self.last - self.first)
            width += 2 * self.spec.serration * math.sin(math.pi * q) ** 0.8 * math.sin(math.pi * 7 * q) ** 4
            width += 2 * self.spec.grip * math.exp(-(((s - self.mid) / 42) ** 2))
            width -= self.correction * self.envelope(s)
        z = self.height(s / self.length)
        thickness = (
            10.3
            - 5.3 * abs(2 * s / self.length - 1) ** 2.8
            + 0.65 * math.exp(-((min(abs(s - c) for c in self.centers) / 110) ** 2))
        )
        return width / 2, z, thickness

    def offset(self, s):
        # Deeper heel sidecut. Keep the physical deck unchanged on stance swaps.
        if s < self.first or s > self.last:
            return 0
        return -self.spec.asymmetry * math.sin(math.pi * (s - self.first) / (self.last - self.first)) ** 2

    def roll(self, s):
        return (
            self.spec.lift
            * max(0, 1 - s / self.first, 1 - (self.length - s) / (self.length - self.last)) ** 1.6
        )

    def recession(self, s, u):
        if self.spec.nose_dip and s < 80:
            return -self.spec.nose_dip * (1 - u * u) ** 2 * (1 - s / 80) ** 2
        return (
            self.notch(abs(u)) * max(0, 1 - (self.length - s) / max(195, self.spec.notch[0][1] * 3)) ** 2
            if self.spec.notch
            else 0
        )


class Registration:
    def __init__(self, spec, shape, top):
        photo = spec.top if top else spec.base
        self.photo, self.top, self.shape = photo, top, shape
        path = next((PHOTOS / spec.ref).glob(f"{photo.image:02}-*"))
        img = bpy.data.images.load(str(path), check_existing=True)
        self.mat = xv.finish(
            "Topsheet" if top else "Running_Base", (0.15, 0.16, 0.18), 0.5 if top else 0.53
        )
        tree = self.mat.node_tree
        node = tree.nodes.new("ShaderNodeTexImage")
        node.image = img
        node.location = (-380, 300)
        bsdf = tree.nodes.get("Principled BSDF")
        bsdf.inputs["Specular IOR Level"].default_value = 0.095
        tree.links.new(node.outputs["Color"], bsdf.inputs["Base Color"])
        w, h = self.size = img.size[:]
        data = np.empty(w * h * 4, dtype=np.float32)
        img.pixels.foreach_get(data)
        data = data.reshape(h, w, 4)[::-1]
        radius = min(photo.x, w - photo.x, int((photo.end - photo.start) * 0.121))
        if spec.top.image == spec.base.image:
            radius = min(radius, abs(photo.x - w // 2))
        left = photo.x - radius
        block = data[:, left : photo.x + radius]
        if data[0, 0, 3] < 0.5:
            mask = block[:, :, 3] > 0.90
        else:
            rgb = (np.maximum(0, block[:, :, :3]) ** (1 / 2.4) * 1.055 - 0.055) * 255
            # The Mercury catalogue shot casts a grey shadow on a white floor.
            if photo.chroma:
                mask = np.ptp(rgb, axis=2) > photo.threshold
            else:
                mask = np.abs(rgb - rgb[0, 0]).max(2) > photo.threshold
        bounds = np.stack(
            (left + mask.argmax(axis=1), left + mask.shape[1] - 1 - mask[:, ::-1].argmax(axis=1)), axis=1
        ).astype(float)
        # Median across 5 rows rejects isolated bright printed strokes.
        self.edge = np.median(
            np.lib.stride_tricks.sliding_window_view(
                np.pad(bounds, ((2, 2), (0, 0)), mode="edge"), 5, axis=0
            ),
            axis=-1,
        )
        points = [(0, photo.start + 3 + 2 * spec.nose_dip)]
        for rows, (x, y, pitch, dx) in zip(shape.rows, photo.marks):
            points.extend((s, y + (s - rows[0]) * pitch / 20) for s in rows)
        if spec.channel and top:
            # Register both centre arrows first. Slot ends and plugs are
            # independent of the M6 pattern.
            for c, y in zip(shape.centers, (868, 1640)):
                points.append((c, y))
        points.append((shape.length, photo.end - 3))
        self.s, self.y = zip(*points)

    def uv(self, s, u):
        shape = self.shape
        w, h = self.size
        v = -u if self.top else u
        row = np.interp(s, self.s, self.y)
        d = self.photo.end - row
        if shape.spec.notch and d < 85:
            # Each prong terminates at its own row. Map the bottom independently
            # to accommodate foreshortening on the upturned tail.
            left, right = self.edge[
                round(self.photo.end - max(d, 26 if shape.spec.code == "330035" else 17))
            ]
            if shape.spec.code == "330035":
                left, right = (156, 293) if self.top else (377, 523)
                tip = 859 if self.top else 858
                gap = 809 if self.top else 824
                stop = min(tip, gap + max(0, abs(v) * 69 - 11) * (2.45 if self.top else 1.6))
                stop -= max(0, abs(v) - 0.63) * 44
            else:
                # K2 bottom shots have shallower apparent cutouts. Register
                # their inboard terminal points separately from the top.
                stop = (
                    self.photo.end
                    - 6
                    - shape.notch(abs(u)) * (self.photo.end - self.photo.start) / shape.length
                )
                fraction = max(0, 1 - (d - 3) / 82)
                tip_half = (
                    shape.section(shape.length)[0] * (self.photo.end - self.photo.start) / shape.length
                )
                left += (self.photo.x - tip_half - left) * fraction
                right += (self.photo.x + tip_half - right) * fraction
            row += ((1 - (d - 3) / 82) ** 2) * (stop - self.photo.end + 3)
        else:
            left, right = self.edge[round(row)]
        if self.top and shape.spec.code == "330516" and d < 95:
            left, right = self.edge[round(self.photo.start + d)]
        center = (left + right) * 0.5
        half = max(1, (right - left) * 0.5 - max(2, h * 0.0016))
        if shape.spec.code == "KB262025" and self.top:
            # Silver interrupted highlights on the left edge shift the
            # measured centre several pixels near the small K2 type.
            axis = np.interp(row, [105, 750, 1397, 1895], [749.5, 749.7, 747.6, 747.5])
            blend = min(1, s / 160, (shape.length - s) / 125)
            smooth = np.median(self.edge[round(row) - 13 : round(row) + 14], axis=0)
            center += (axis - center) * blend
            half += ((smooth[1] - smooth[0]) / 2 - max(2, h * 0.0016) - half) * blend
        if self.photo.chroma and self.top:
            # The ice-white varnish at the two tips loses chroma completely.
            # Use the measured silhouette and local scale just at the ends.
            distance = min(s, shape.length - s)
            if distance < 70:
                blend = min(1, (70 - distance) / 30)
                center += ((1546 if s < shape.mid else 1542) - center) * blend
                half += (shape.section(s)[0] * 2.04 - half) * blend
        px = center + v * half
        for rows, (x, y, pitch, dx) in zip(shape.rows, self.photo.marks):
            influence = min(1, max(0, 1 - max(rows[0] - s, 0, s - rows[-1]) / 100))
            if influence:
                half_mm = shape.section(s)[0] - 1.5
                inner = x + (v * half_mm - shape.offset(s)) / 20 * dx
                px += (inner - px) * influence * max(0, min(1, (1 - abs(v)) / 0.7))
        return ((px + 0.5) / w, 1 - (row + 0.5) / h)


def body(root, shape):
    base, top = [Registration(shape.spec, shape, t) for t in (False, True)]
    verts, coords, faces, slots = [], [], [], []
    steps = 40 if shape.spec.notch else 16
    n = steps + 1
    for upper, mapping in enumerate((base, top)):
        for s in shape.stations:
            w, z, t = shape.section(s)
            for j in range(n):
                u = 2 * j / steps - 1
                recession = shape.recession(s, u)
                # The final cross section bends into the cutout, including the
                # underside. There is no end cap between the two prongs.
                x = shape.offset(s) + u * (w - 1.5)
                y = (
                    s
                    - shape.length / 2
                    - recession
                    + 1.5 * max(0, 1 - s / 16)
                    - 1.5 * max(0, 1 - (shape.length - s) / 16)
                )
                alt = shape.section(s - recession)[1] if recession else z
                verts.append((x, y, alt + t * upper + shape.roll(s) * u**4))
                coords.append(mapping.uv(s, u))
                if j and s:
                    k = len(verts) - 1
                    faces.append((k - n - 1, k - n, k, k - 1))
                    slots.append(upper)
    count = len(verts) // 2
    rim = [
        *range(steps),
        *range(steps, count - steps - 1, n),
        *range(count - 1, count - steps - 1, -1),
        *range(count - steps - 1, 0, -n),
    ]
    layers = [rim]
    for offset, dz in ((1.5, 0), (1.5, 1.45), (1.1, -1.7), (0.85, -0.7)):
        layer = []
        for j, i in enumerate(rim):
            x, y, z = verts[i]
            if i <= steps or i >= count - n:
                y += offset * (-1 if i <= steps else 1)
            else:
                x += math.copysign(offset, x)
            layer.append(len(verts))
            verts.append((x, y, (verts[i + count][2] if dz < 0 else z) + dz))
        layers.append(layer)
    layers.append([i + count for i in rim])
    for a, b, m in zip(layers, layers[1:], (2, 2, 3, 4, 3)):
        for j in range(len(rim)):
            faces.append((a[j - 1], a[j], b[j], b[j - 1]))
            slots.append(m)
    deck = xv.part(root, "Deck", verts, faces, [base.mat, top.mat, xv.steel, xv.wall, xv.flax], slots=slots)
    mesh = deck.data
    channel = mesh.uv_layers.new(name="Registered")
    for f in mesh.polygons:
        if f.material_index < 2:
            f.use_smooth = True
            for k in f.loop_indices:
                channel.data[k].uv = coords[mesh.loops[k].vertex_index]
    return deck


def channels(root, shape):
    for c, sign in zip(shape.centers, (-1, 1)):
        # Folded metal lips over a dark insert track, following camber.
        def rail(name, profile, start, end, material):
            sections = []
            for s in np.linspace(start, end, max(2, int(abs(end - start) / 6) + 1)):
                _, z, h = shape.section(s)
                sections.append([(x, s - shape.length / 2, z + h + dz) for x, dz in profile])
            xv.loft(root, name, sections, material, 0.15)

        lo, hi = sorted((c + 149 * sign, c - 116 * sign))
        rail("Channel_Rail", [(-4, -0.3), (4, -0.3), (4, 0.13), (-4, 0.13)], lo, hi, xv.black)
        for k in (-1, 1):
            rail(
                "Channel_Lip",
                [
                    (k * x, z)
                    for x, z in ((3.2, 0.08), (3.2, 0.48), (4.4, 0.48), (4.9, 0.16), (4.9, -0.4), (4, -0.4))
                ],
                lo,
                hi,
                xv.steel,
            )
        plug = c - 124 * sign
        rail(
            "Channel_Plug",
            [(-8, -0.25), (8, -0.25), (8, 0.6), (6, 1.1), (-6, 1.1), (-8, 0.6)],
            plug - 11,
            plug + 11,
            xv.rubber,
        )
        for pos in (c - 20, c + 20):
            rail("Channel_Slider", [(-3, -0.4), (3, -0.4), (3, 0.3), (-3, 0.3)], pos - 7, pos + 7, xv.alloy)


def mounts(root, shape):
    if shape.spec.channel:
        return channels(root, shape)
    for rows in shape.rows:
        for s in rows:
            _, z, h = shape.section(s)
            for x in (-20, 20):
                y = s - shape.length / 2
                profile = ((5.2, -0.35), (5.2, 0.38), (4.85, 0.62), (3.6, 0.62), (2.9, 0.24), (2.9, -0.35))
                xv.loft(
                    root,
                    "Insert_Rim",
                    [
                        [
                            (
                                x + r * math.cos(i * math.tau / 24),
                                y + r * math.sin(i * math.tau / 24),
                                z + h + dz,
                            )
                            for r, dz in profile
                        ]
                        for i in range(24)
                    ],
                    xv.steel,
                    loop=True,
                )
                xv.disc(root, "Insert_Recess", (x, y, z + h + 0.05), 3.05, 0.29, xv.black, count=24)


def bind(root, shape, face):
    # Reuse the complete XV assembly in its original local coordinate system.
    # Translate its sampling station as well as the parent to follow the camber.
    for front, s in zip((True, False), shape.centers):
        original_s = 540 if front else 1080
        xv.section = lambda p, s=s, original_s=original_s: shape.section(s + p - original_s)
        xv.binding(root, front, face)
        part = bpy.data.objects["Binding_" + ("Front" if front else "Rear")]
        part.location.y = (s - shape.length / 2) * 0.001
        if shape.spec.channel:
            for item in part.children:
                if item.name.startswith("M6_"):
                    bpy.data.objects.remove(item, do_unlink=True)
            angle = part.rotation_euler.z
            for b in (-20, 20):
                x, y = b * math.sin(angle), b * math.cos(angle)
                xv.disc(part, "M6_Bolt", (x, y, 11), 3, 30, xv.steel)
                xv.disc(part, "M6_Washer", (x, y, 25.6), 6.1, 1.5, xv.alloy)
                xv.disc(part, "M6_Head", (x, y, 26.7), 4.8, 1.6, xv.steel)
                xv.disc(part, "M6_Socket", (x, y, 27.5), 2.45, 0.3, xv.rubber, 2, 6)
    for label, s in zip(("Nose", "Waist", "Tail"), (50, shape.mid, shape.length - 50)):
        w, z, t = shape.section(s)
        for edge, sign in (("Toe", -face), ("Heel", face)):
            xv.empty(
                "Grab_" + label + "_" + edge,
                root,
                (face * shape.offset(s) + sign * w, s - shape.length / 2, z + t / 2 + shape.roll(s)),
            )


def paint(spec):
    xv.steel = xv.finish("Ground_Steel", (0.33, 0.37, 0.40), 0.26, 0.79)
    xv.alloy = xv.finish("Brushed_Aluminium", (0.67, 0.65, 0.61), 0.31, 0.58)
    xv.wall = xv.finish("ABS", spec.wall, 0.48)
    xv.flax = xv.finish("Core_Ply", (0.38, 0.25, 0.14), 0.49)
    xv.nylon = xv.finish("Graphite_PA", (0.019, 0.020, 0.023), 0.39)
    xv.rubber = xv.finish("Rubber", (0.009, 0.010, 0.012), 0.58)
    xv.foam = xv.finish("Microcell_EVA", (0.032, 0.033, 0.036), 0.8)
    xv.trim = xv.finish("Emboss", (0.063, 0.065, 0.068), 0.55)
    xv.black = xv.finish("Recess", (0.002, 0.002, 0.002), 0.75)


def generate(number, goofy):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    spec = BOARDS[number]
    shape = Shape(spec)
    paint(spec)
    name = f"Snowboard{number:02}"
    root = xv.empty(name)
    root["model"] = (
        spec.ref.replace("/", " ")
        + f" {spec.length / 10:g}{spec.size_suffix} | {spec.code} | internal fit study"
    )
    root["stance"] = "Goofy" if goofy else "Regular"
    root["stance_cm"] = spec.mounting[0] / 10
    root["setback_cm"] = spec.mounting[1] / 10
    root["mount"] = "Channel" if spec.channel else "2x4"
    deck = body(root, shape)
    if spec.asymmetry and goofy:
        # Symmetric insert layouts and twin camber let both bindings retain
        # their stations. Rotate the actual deck with its UVs about Z.
        assert np.allclose(shape.rows[0], spec.length - np.array(shape.rows[1][::-1]))
        for vertex in deck.data.vertices:
            vertex.co.x *= -1
            vertex.co.y *= -1
        deck.data.update()
    mounts(root, shape)
    bind(root, shape, -1 if goofy else 1)
    folder = LIBRARY / name
    if not goofy:
        (folder / "Source").mkdir(parents=True, exist_ok=True)
        bpy.context.preferences.filepaths.save_version = 0
        bpy.ops.file.pack_all()
        bpy.ops.wm.save_as_mainfile(filepath=str(folder / "Source" / (name + ".blend")))
        document(name, number, spec, shape)
    out = ROOT / "Saved/Temp/Assets/boards/goofy" if goofy else folder / "Export"
    out.mkdir(parents=True, exist_ok=True)
    # Preserve the registered UV deck independently of the hardware batches.
    deck.name = "XV_Deck"
    xv.batch_export_meshes()
    deck.name = "Deck"
    if spec.channel:
        rail = bpy.data.objects["XV_Decals_" + name]
        rail.name = rail.data.name = "Channel_Rail_" + name
    bpy.ops.export_scene.gltf(
        filepath=str(out / (name + ".glb")),
        export_format="GLB",
        export_apply=True,
        export_extras=True,
        export_image_format="JPEG" if number in (4, 5) else "AUTO",
        export_jpeg_quality=100,
    )


def document(name, number, spec, shape):
    stance, back, count, shift = spec.mounting
    label = spec.ref.replace("/", " ")

    def photo(p):
        path = next((PHOTOS / spec.ref).glob(f"{p.image:02}-*"))
        return (
            f"[{path.name}](../../../../{quote(path.relative_to(ROOT).as_posix())}) 第 {p.start}–{p.end} 行"
        )

    mounting = f"每脚 2×{count} 孔，横向 40、纵向 20 mm，孔组中心相对固定盘向尾偏 {shift} mm。"
    if isinstance(shift, tuple):
        mounting = f"每脚 2×{count} 孔，横向 40、纵向 20 mm，前后孔组中心相对各自固定盘偏 {shift[0]} / {shift[1]} mm，向尾为正。"
    if spec.channel:
        mounting = "两段 Channel 滑槽，每脚两枚 M6 中线螺栓，间距 40 mm 为试配选值。"
    if spec.float_pack:
        mounting += "每组末排向尾 40 mm 另有一对 Float Pack 孔。"
    if spec.asymmetry:
        mounting += "左前脚跟刃沿 +X，右前脚将整块板体连同涂装绕 Z 旋转 180°，同一物理跟刃移至 −X。"
    if shape.correction:
        mounting += f"按加入波刃或反弧后的采样最窄处校准腰宽，中心修正量 −{shape.correction:.3f} mm，至两肩衰减为零。"
    rows = []
    for s in sorted(
        {
            0,
            shape.first,
            shape.mid,
            shape.last,
            spec.length,
            *shape.centers,
            *[spec.length * f for f, _ in spec.profile],
        }
    ):
        w, z, t = shape.section(s)
        dx = shape.offset(s)
        rows.append(f"| {s:g} | {dx - w:.2f} | {dx + w:.2f} | {z:.2f} | {t:.2f} |")
    table = "\n".join(rows)
    note = f"""# {name} · {label} {spec.length / 10:g}{spec.size_suffix}

[可编辑场景](Source/{name}.blend) · [左前脚 GLB](Export/{name}.glb) · [型号、年款和原图](../../../../Research/Snowboards/{quote(spec.ref)}/README.md)

2026/27 · {spec.code}。内嵌商品图只供内部外观与静态配装评审。未确认再发行授权，勿加入游戏或发布包。无骑手、碰撞或动作数据。

## 尺码与配准

- 平面投影长 {spec.length} mm，头、腰、尾宽 {" / ".join(map(str, spec.widths))} mm。[尺码依据]({spec.spec_url})。{spec.spec_note}
- {spec.details}
- 顶面采用 {photo(spec.top)}，底面采用 {photo(spec.base)}。按各行轮廓内缩取样，板头朝上看，底图相对顶图反向取横坐标。按原图孔位对齐顶面。图像分辨率、棚拍反光及示例尺码限制近看精度。
- {mounting}试配站距 {stance} mm，固定器中点位于几何中心后 {back} mm。共用 [XV M/L 试配件](../Snowboard01/README.md)，未验证原厂兼容性。前后脚各外转 14°，鞋尖沿固定器局部 +X，靴底基准高 29 mm。

下表为无载设计站位，单位 mm，沿板头至板尾测量。纵向高度、厚度、端部形状和安装件为估算。两处最宽点的投影间距为 {shape.last - shape.first} mm，和目录有效刃或带载接雪长的口径有别。端部站位以外轮廓为准，局部抬刃另计。

| 距板头 | −X 刃 | +X 刃 | 底高 | 厚度 |
| ---: | ---: | ---: | ---: | ---: |
{table}

## 复现

Blender 5.3，工程根目录运行。默认写入可编辑源和左前 GLB，第二行写入 Saved/Temp/Assets/boards/goofy。导出单位米，板头 −Y，UE 厘米按 (−Y, −X, Z) × 100 转换。

```powershell
& $env:BLENDER_EXE -b --factory-startup --python-exit-code 1 -P Scripts/Assets/Vehicles/snowboard_series.py -- {number}
& $env:BLENDER_EXE -b --factory-startup --python-exit-code 1 -P Scripts/Assets/Vehicles/snowboard_series.py -- {number} --goofy
```
"""
    (LIBRARY / name / "README.md").write_text(note, encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("boards", type=int, nargs="+", choices=BOARDS)
    parser.add_argument("--goofy", action="store_true")
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1 :])
    for number in args.boards:
        generate(number, args.goofy)
