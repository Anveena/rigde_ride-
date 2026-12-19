"""Blender 5.3. Paired photo UVs for local review only. Run with -- 6 [7 ...]."""

import sys
from itertools import pairwise
from math import hypot, pi, sin
from pathlib import Path
from urllib.parse import quote

import bpy
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ski02 as fixture
from ski02 import band, empty, fastener, finish, loft, part, slab
from ski_freeride_spec import SKIS

ROOT = Path(__file__).resolve().parents[3]
SOLE = 40


def linear(code):
    return tuple(((int(code[i : i + 2], 16) / 255 + 0.055) / 1.055) ** 2.4 for i in (0, 2, 4))


def smooth_edge(v, rows, start, end):
    values = np.interp(np.arange(start, end + 1), rows, v[rows])
    med = np.median(np.lib.stride_tricks.sliding_window_view(np.pad(values, 2, "edge"), 5), 1)
    return np.convolve(np.pad(med, 2, "edge"), [0.1, 0.2, 0.4, 0.2, 0.1], "valid")


class Print:
    """Measure each photographed outline in scanlines. Pack the original unchanged."""

    def __init__(self, folder, face):
        path = next(folder.glob(("01" if face == "Top" else "02") + "-*"))
        self.mat = finish(
            "Freeride_" + face,
            (0.12, 0.14, 0.16),
            0.36 if face == "Top" else 0.52,
            texture=str(path.resolve()),
        )
        im = next(n.image for n in self.mat.node_tree.nodes if n.type == "TEX_IMAGE")
        self.w, self.h = im.size
        buf = np.empty(self.w * self.h * 4, dtype="f")
        im.pixels.foreach_get(buf)
        pixels = buf.reshape(self.h, self.w, 4)[::-1]
        mask = pixels[:, :, 3] > 0.81 if path.suffix != ".jpg" else pixels[:, :, :3].min(2) < 0.72
        # Some bright graphics cross both edges. Follow departures from the
        # studio background, excluding the diffuse shadow near the floor.
        if folder.name in ("Mindbender 101", "Bacon 108", "M7 Mantra", "Revolt 104"):
            rgb = pixels[:, :, :3]
            mask[150:-155] = np.abs(rgb[150:-155] - rgb[0, 0]).max(2) > 0.045
        if path.name.endswith("-faction.jpg"):
            rgb = pixels[:, :, :3]
            mask = np.abs(rgb - rgb[0, 0]).max(2) > 0.045
        self.lines = []
        for crop, x0 in [(mask[:, : self.w // 2], 0), (mask[:, self.w // 2 :], self.w // 2)]:
            rows = np.flatnonzero(crop.sum(axis=1) >= 6)
            if folder.name == "Revolt 104":
                # Ignore the detached line just above the right base.
                rows = max(np.split(rows, np.flatnonzero(np.diff(rows) > 1) + 1), key=len)
            a = crop.argmax(1) + x0
            b = x0 + crop.shape[1] - crop[:, ::-1].argmax(1)
            # Trim alpha feather and specular bevel, then average slight pixel aliasing.
            start, end = rows[0] + 2, rows[-1] - 2
            if folder.name == "Ripstick 96":
                end -= 5  # The separate, notched tail guard carries no print.
            pad = max(1.35, (end - start) * 0.0015)

            left = smooth_edge(a, rows, start, end) + pad
            right = smooth_edge(b, rows, start, end) - pad
            assert (right > left).all(), (path, start, end)
            self.lines.append((start, left, right))

    def uv(self, index, u, v):
        start, left, right = self.lines[index]
        i = v * (len(left) - 1)
        j = min(int(i), len(left) - 2)
        x1 = left[j] * (1 - u) + right[j] * u
        x2 = left[j + 1] * (1 - u) + right[j + 1] * u
        return ((x1 + (i - j) * (x2 - x1)) / self.w, 1 - (i + start + 0.5) / self.h)


class Shape:
    def __init__(self, spec):
        self.spec = spec
        self.half = spec.length / 2
        self.front, self.back, self.tip, self.tail, self.camber, self.core = spec.profile
        tail = [(1814, 70), (1820, 55)] if spec == SKIS[8] else [(spec.length, 3)]
        knots = sorted([(0, 3), *spec.outline, *zip(spec.stations, spec.widths), *tail])
        # Monotonic Hermite tangents. Preserve both shoulders and the waist exactly.
        self.x, self.y = np.asarray(knots).T
        d = np.diff(self.y) / np.diff(self.x)
        self.m = [d[0], *(2 * a * b / (a + b) if a * b > 0 else 0 for a, b in pairwise(d)), d[-1]]
        self.rows = sorted(
            set(range(0, spec.length, 5))
            | set(range(90))
            | set(range(spec.length - 90, spec.length + 1))
            | set(self.x)
            | {
                self.front,
                spec.length - self.back,
                self.half,
                self.half + spec.mount,
                self.half - 660,
                self.half + 620,
                self.front + 42,
                spec.length - self.back - 30,
            }
        )

    def width(self, s):
        k = min(np.searchsorted(self.x, s, side="right") - 1, len(self.x) - 2)
        h = self.x[k + 1] - self.x[k]
        u = (s - self.x[k]) / h
        return float(
            self.y[k]
            + (self.y[k + 1] - self.y[k]) * u * u * (3 - 2 * u)
            + h * u * (1 - u) * ((1 - u) * self.m[k] - u * self.m[k + 1])
        )

    def profile(self, s, out=0):
        a = self.front + out * 42
        b = self.spec.length - self.back - out * 30
        if s < a:
            z = self.tip * (1 - s / a) ** self.spec.rocker_powers[0]
        elif s > b:
            z = self.tail * ((s - b) / (self.spec.length - b)) ** self.spec.rocker_powers[1]
        else:
            z = self.camber * sin(pi * (s - a) / (b - a)) ** 2
        t0 = 4.9 if self.spec == SKIS.get(11) else 5.8
        t = (
            t0
            + (self.core - t0)
            * max(0, 1 - ((s - self.half - self.spec.mount) / (self.half - self.spec.mount)) ** 2) ** 1.65
        )
        return z, t


def body(root, side, shape, prints, wall):
    spec = shape.spec
    hand = 1 if side == "L" else -1
    split = int(spec == SKIS[8])
    slots = [0, 1, 1, 2, 3, 4, 5, 4, 3, 2, 1, 1]
    if spec.frame:
        frame_s, panel, depth = np.asarray(spec.frame).T
        slots[6:7] = [5] * 5
    n = len(slots)
    verts, faces, mats, coords = [], [], [], []
    # Base is seen looking upwards with tip still towards the top of the image.
    # The left half of the base photograph therefore belongs to the right ski.
    cutoff = spec.length - 6 * split
    ew, eh = spec.steel
    for s in shape.rows:
        if s > cutoff:
            break
        y = s - shape.half
        w = shape.width(s) / 2
        q = min(1, w / 5)
        z0, t = shape.profile(s)
        z1, _ = shape.profile(s, split)
        ring = [
            (-w + ew * q, 0),
            (w - ew * q, 0),
            (w, 0),
            (w, eh),
            (w - 0.26 * q, t - 1.58),
            (w - 0.35 * q, t - 1.02),
            (w - 1.38 * q, t),
            (-w + 1.38 * q, t),
            (-w + 0.35 * q, t - 1.02),
            (-w + 0.26 * q, t - 1.58),
            (-w, eh),
            (-w, 0),
        ]
        if spec.frame:
            # Close both frame steps in the same watertight cross-section.
            width = w - 1.38 * q
            f = width * np.interp(s, frame_s, panel)
            z = t - np.interp(s, frame_s, depth)
            d = 0.52 * q
            ring[7:7] = [(f + d, t), (f - d, z), (-f + d, z), (-f - d, t)]
        i = len(verts)
        for x, h in ring:
            z = z0 + (z1 - z0) * (0.5 + 0.5 * hand * x / w)
            verts.append((x, y, z + h))
            coords.append((x, s / cutoff, w, q))
        if i:
            faces.extend(band(i - n, i, n))
            mats.extend(slots)
    faces.extend([tuple(range(n)), tuple(range(len(verts) - n, len(verts)))])
    mats.extend([4, 4])
    ob = part(
        root,
        "SkiBody_" + side,
        verts,
        faces,
        [prints[1].mat, fixture.steel, wall, fixture.alloy, fixture.black, prints[0].mat],
        slots=mats,
    )
    mesh = ob.data
    layer = mesh.uv_layers.new(name="Photo")
    for f in mesh.polygons:
        if f.material_index not in (0, 5):
            continue
        f.use_smooth = True
        base = int(f.material_index == 0)
        for k in f.loop_indices:
            x, v, w, q = coords[mesh.loops[k].vertex_index]
            u = 0.5 + 0.5 * x * (1 if base else -1) / (w - q * (ew if base else 1.38))
            layer.data[k].uv = prints[base].uv((side == "R") ^ base, u, v)
    for label, y in [("Tip", -660), ("Tail", 620), ("Waist", 0)]:
        s = y + shape.half
        for edge, k in [("Inside", -1), ("Outside", 1)]:
            z, t = shape.profile(s, split * int(k == 1))
            empty(f"Grab_{side}_{label}_{edge}", root, (k * hand * shape.width(s) / 2, y, z + t / 2))
    if split:
        # Chamfered ABS protector with a central skin-clip recess.
        rings = []
        for x, d in [
            (-34.6, 0.32),
            (-32, 3.1),
            (-28, 6),
            (-20, 6),
            (-16, 0.7),
            (16, 0.7),
            (20, 6),
            (28, 6),
            (32, 3.1),
            (34.6, 0.32),
        ]:
            rings.append(
                [
                    (
                        x,
                        cutoff - shape.half + ds,
                        sum(shape.profile(cutoff + ds, 0.5 + 0.5 * hand * x / 35)[:count]),
                    )
                    for ds, count in [(-0.24, 1), (d, 1), (d, 2), (-0.24, 2)]
                ]
            )
        # Keep each protector in the ski body rather than the binding batch.
        cap = loft(root, "Tail_Guard_" + side, rings, fixture.black, 0.19)
        bpy.ops.object.select_all(action="DESELECT")
        cap.select_set(True)
        ob.select_set(True)
        bpy.context.view_layer.objects.active = cap
        bpy.ops.object.convert(target="MESH")
        bpy.context.view_layer.objects.active = ob
        bpy.ops.object.join()
    for label, s in [("Shovel", shape.front), ("Rear", spec.length - shape.back)]:
        for k in (-1, 1):
            a = s + split * int(k == hand) * (42 if label == "Shovel" else -30)
            empty(
                f"Edge_{side}_{label}_" + ("R" if k == -1 else "L"),
                root,
                (k * shape.width(a) / 2, a - shape.half, 0),
            )


def hardware(parent, shape):
    # Two short contoured bases on the deck. Keep the calibrated jaws and pads.
    spec = shape.spec
    for name, start, end in [("Toe", -321, -65), ("Heel", 82, 327)]:
        rings = []
        for y in np.linspace(start, end, 48):
            s = y + shape.half + spec.mount
            z = sum(shape.profile(s)) - 0.12
            w = 31 - max(0, 1 - min(y - start, end - y) / 13) * 8
            rings.append(
                [
                    (w * x, y, h)
                    for x, h in [
                        (-0.97, z),
                        (0.97, z),
                        (1, z + 0.8),
                        (0.99, 23),
                        (0.94, 24),
                        (-0.94, 24),
                        (-0.99, 23),
                        (-1, z + 0.8),
                    ]
                ]
            )
        loft(parent, name + "_Foot", rings, fixture.graphite, 0.55)
        for k in (-1, 1):
            for y in [start + 22, end - 20]:
                fastener(parent, 26 * k, y, 24, 2.8)
            slab(
                parent,
                name + "_Gasket",
                29 * k,
                (end + start) / 2,
                23.65,
                2.9,
                end - start - 64,
                1.2,
                fixture.red,
                0.38,
            )
    fixture.toe(parent)
    fixture.heel(parent)
    # Adapt the stowed wires to their individual ski widths. Outside the
    # sidewall the rubber pedal must clear the floor even when edged.
    end_x = max(shape.width(shape.half + spec.mount + y) / 2 for y in range(160, 270, 5)) + 9
    for ob in parent.children:
        if ob.type != "MESH" or ob.name.startswith(("Toe_Foot", "Heel_Foot", "Toe_Gasket", "Heel_Gasket")):
            continue
        if ob.name.startswith("Socket_") and max(v.co.z for v in ob.data.vertices) < 0.030:
            continue
        ob.location.z += (SOLE - fixture.SOLE) * 0.001
        if ob.name.startswith("Brake_"):
            for v in ob.data.vertices:
                x, y, z = v.co * 1000
                d = min(1, max(0, (y - 136) / 26))
                u = min(1, max(0, (y - 146) / 52))
                v.co.x += (0.001 if x > 0 else -0.001) * d * (end_x - 45)
                v.co.z += 0.013 * u


def build(number):
    spec = SKIS[number]
    shape = Shape(spec)
    code = f"Ski{number:02d}"
    folder = ROOT / "Research/Skis" / spec.directory
    asset = ROOT / "Assets/Vehicles/Skis" / code
    bpy.ops.wm.read_factory_settings(use_empty=True)
    photo_dir = asset / "Textures" if number == 9 else folder
    prints = [Print(photo_dir, f) for f in ("Top", "Base")]
    wall = finish("Sidewall", linear(spec.wall), 0.45)
    fixture.white = finish("AFD", (0.86, 0.88, 0.9))
    fixture.black = finish("Black", (0.008, 0.009, 0.013), 0.29, 0.24)
    fixture.graphite = finish("Graphite", (0.027, 0.032, 0.037), 0.48)
    fixture.rubber = finish("Elastomer", (0.013, 0.014, 0.017), 0.7)
    fixture.steel = finish("Steel", (0.38, 0.41, 0.43), 0.24, 0.82)
    fixture.alloy = finish("Titanium", (0.22, 0.24, 0.26), 0.32, 0.62)
    fixture.red = finish("Enamel", linear(spec.accent), 0.33, 0.12)
    for side, x in (("L", 190), ("R", -190)):
        root = empty("Ski_" + side, xyz=(x, 0, 0))
        root["model"] = spec.directory + " " + spec.edition
        root["side"] = side
        body(root, side, shape, prints, wall)
        b = empty("Binding_" + side, root, (0, spec.mount, 0))
        b["boot_length_mm"] = fixture.BSL
        b["toe_axis"] = "-Y"
        for label, y in (("Toe", -fixture.BSL / 2), ("Heel", fixture.BSL / 2), ("BootSole", 0)):
            empty(label + "_" + side, b, (0, y, SOLE))
        hardware(b, shape)
    for sub in ("Source", "Export"):
        (asset / sub).mkdir(exist_ok=True, parents=True)
    bpy.context.preferences.filepaths.save_version = 0
    bpy.ops.file.pack_all()
    bpy.ops.wm.save_as_mainfile(filepath=str(asset / "Source" / (code + ".blend")))
    fixture.batch()
    bpy.ops.export_scene.gltf(
        filepath=str(asset / "Export" / (code + ".glb")),
        export_format="GLB",
        export_apply=True,
        export_extras=True,
    )
    document(asset, code, shape, folder, number)


def document(asset, code, shape, folder, number):
    spec = shape.spec
    url = (folder / "README.md").read_text(encoding="utf-8-sig").split("[发布页](")[1].split(")")[0]
    extra = spec.reference
    if not extra.startswith("https:"):
        extra = "https://blisterreview.com/gear-reviews/" + extra
    profile = [shape.profile(s)[0] for s in shape.rows]
    arc = sum(hypot(b - a, y - x) for a, b, x, y in zip(shape.rows, shape.rows[1:], profile, profile[1:]))
    text = f"""# {code} · {spec.directory.replace("/", " ")}

{spec.edition}。内部静态试配。按[原厂规格]({url})取 {spec.length / 10:g} cm，头、腰、尾宽 {" / ".join(map(str, spec.widths))} mm。以[项目图库](../../../../Research/Skis/{quote(spec.directory)}/README.md)的 01、02 两张正投影参考分别映射顶底。左右分图，板底视角交换板序。原图、图案与标识未核实发行授权，两个模型文件均含参考贴图，禁止随游戏打包。

[Blender 分件](Source/{code}.blend) · [GLB](Export/{code}.glb) · [补充参考]({extra})

{spec.note}

## 放样与装配

- 按图像逐行测边，剔除阴影和倒角，以选定宽度校准平滑截面。距头 {" / ".join(map(str, spec.stations))} mm 设前肩、腰、后肩。以标称长度作投影，板底内刃侧纵向轮廓弧长约 {arc:.2f} mm，不计横向侧切。转弯半径未作物理标定。
- 头尾起翘长各 {shape.front} / {shape.back} mm，端点高 {shape.tip} / {shape.tail} mm，拱高 {shape.camber} mm，最大总厚 {shape.core} mm。侧形、支承区和安装位置为模型选值，测评中压平中拱时的端高仅供造型参考，缺同货号裸板无载实测。
- Blender 米制，板头 −Y，骑手右侧 −X。左右根位于支承平面，X 为 +190 / −190 mm。各板 Binding 后移 {spec.mount} mm，BootSole 高 {SOLE} mm。315 mm 靴底，前后趾跟锚点距靴底中心各 157.5 mm。按 [Ski02](../Ski02/README.md) 的卡头分件改为分体平装座、按刹车所在处板宽外扩收臂。固定器配色为示意，未验证真实穿戴、释放、UE 或赛事表现。不得作为实物安装依据。

## 再生成

在仓库根目录设置 BLENDER_EXE 为 Blender 5.3 可执行文件后运行。使用 Blender 自带 NumPy，依赖对应的本地图和[参数表](../../../../Scripts/Assets/Vehicles/ski_freeride_spec.py)。生成器会覆盖本款源场景、GLB 和说明。

~~~powershell
& $env:BLENDER_EXE -b --factory-startup --python-exit-code 1 -P Scripts/Assets/Vehicles/ski_freeride.py -- {number}
~~~
"""
    (asset / "README.md").write_text(text, encoding="utf-8")


if __name__ == "__main__":
    for arg in sys.argv[sys.argv.index("--") + 1 :]:
        build(int(arg))
