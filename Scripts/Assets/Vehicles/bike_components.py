"""Open-web gearing, machined hardware and coated surfaces for the assembled bikes."""

import math

import bpy
import numpy as np
from bike01 import box, gear, mesh, rod, sweep
from bike01_rebuild import X, Y, Z, hose, sleeve


def sprocket(name, center, radius, thickness, teeth, mat, parent):
    if radius < 0.034:
        return gear(name, center, radius, thickness, teeth, mat, parent)
    n = teeth * 4
    vertices, faces = [], []
    inside = radius - 0.012
    for i in range(n):
        a = math.tau * i / n
        direction = Y * math.sin(a) + Z * math.cos(a)
        peak = radius if i % 4 in (1, 2) else radius - 0.0046
        vertices.extend(
            center + direction * r + X * x
            for x, r in [
                (-thickness, inside),
                (-thickness, peak),
                (thickness, peak),
                (thickness, inside),
            ]
        )
        for j in range(4):
            a0, b0 = i * 4 + j, i * 4 + (j + 1) % 4
            faces.append((a0, (a0 + 4) % (4 * n), (b0 + 4) % (4 * n), b0))
    obj = mesh(name, vertices, faces, mat, parent, False)
    bevel = obj.modifiers.new("Cut edges", "BEVEL")
    bevel.width = 0.00032
    main = name == "Narrow wide"
    arms = 4 if main else 6
    for i in range(arms):
        a = math.tau * i / arms + (0.6 if main else 0)
        points = []
        for dist, angle, width in [
            (0.014, a - 0.13, 0.013),
            (0.56 * inside, a - 0.05, 0.009),
            (inside * 0.86, a + 0.04, 0.0065),
            (inside + 0.003, a + 0.18, 0.009),
        ]:
            points.append(
                (
                    center + dist * (Y * math.cos(angle) + Z * math.sin(angle)),
                    thickness,
                    width if main else width * 0.57,
                )
            )
        sweep("Spider", points, mat, parent, 10, 0.46)
    rod(
        "Carrier", center - X * thickness, center + X * thickness, 0.02, mat, parent, 32
    )


def hardware(b):
    if b.s.get("frameset"):
        return
    side = -X
    offset = b.back - 0.018
    crank = bpy.data.objects["CrankPivot"]
    outer = b.bb - X * (offset + 0.029)
    sleeve(crank, "Crank extractor", outer, side, [(-3, 15), (1, 15), (2, 13)], b.dark)
    sleeve(crank, "Crank socket", outer, side, [(2, 7), (2.4, 7)], b.black, 6)
    hanger = bpy.data.objects["Derailleur"]
    rear = b.rear - X * offset
    guide = rear + Y * 0.018 - Z * 0.056
    tip = guide - Y * 0.06 - Z * (0.056 if b.s["dual"] else 0.084)
    for i, pos in enumerate([rear, guide, tip]):
        base = pos - X * (0.014 if i == 2 else 0.028)
        sleeve(
            hanger,
            "Clutch cover",
            base,
            X,
            [(0, 13 if i else 16), (2, 15), (9, 15)],
            b.black,
        )
        sleeve(hanger, "Pivot ring", base, -X, [(0, 10), (1, 10), (2, 9)], b.dark)
        sleeve(hanger, "Pulley screw", base, -X, [(2, 4), (2.3, 4)], b.steel, 6)
    for d in (-1, 1):
        a = rear - X * 0.022 + d * Y * 0.013 - Z * 0.004
        z = guide - X * 0.022 + d * Y * 0.012 + Z * 0.008
        sweep(
            "Parallelogram",
            [(a, 0.006, 0.007), (z, 0.005, 0.006)],
            b.black,
            hanger,
            10,
            0.6,
        )
        for pin in (a, z):
            rod("Bushing", pin - X * 0.007, pin + X * 0.007, 0.004, b.steel, hanger)
    hose(
        "Shift loop",
        [
            rear + X * 0.003 - Y * 0.065 + Z * 0.024,
            rear + Y * 0.03 + Z * 0.038,
            rear - X * 0.024 + Y * 0.049 - Z * 0.017,
            guide - X * 0.022 + Y * 0.01 + Z * 0.016,
        ],
        0.0023,
        b.rubber,
        hanger,
    )
    for sign in (-1, 1):
        g = bpy.data.objects["Grip_L" if sign > 0 else "Grip_R"]
        from bike01_rebuild import ORIGINS

        p = ORIGINS[g] - X * sign * 0.095
        for t in (-0.014, 0.012):
            sleeve(b.steer, "Brake band", p + X * t, X, [(-3, 15), (3, 15)], b.dark)
        if sign < 0:
            box(
                "Shifter pod",
                p - Z * 0.034,
                (0.021, 0.026, 0.016),
                b.black,
                b.steer,
                0.009,
            )
            for j in range(2):
                tip = p - Z * (0.046 + j * 0.014) + Y * (0.035 - j * 0.018) - X * 0.016
                rod("Trigger", p - Z * 0.032, tip, 0.005, b.dark, b.steer)
                box("Thumb tab", tip, (0.015, 0.009, 0.003), b.black, b.steer, 0.002)
        crown = b.head + b.axis * 0.026
        point = crown + sign * X * 0.017
        for y in [-0.012, 0.012]:
            q = point + Y * y
            sleeve(b.steer, "Stem screw", q, Z, [(11, 4), (19, 4)], b.steel, 12)
            sleeve(b.steer, "Hex", q, Z, [(19, 2), (19.3, 2)], b.black, 6)


def enamel(b, folder):
    """Tile sub-mm metallic flakes at constant physical size, with face-aligned UVs."""
    size = 512
    seed = int(b.root.name[-2:])
    rng = np.random.default_rng(seed)
    noise = rng.standard_normal((size, size), dtype=np.float32)
    speck = rng.random((size, size)) > (0.987 if seed == 2 else 0.997)
    roughness = 0.205 if seed == 2 else 0.285
    metal = 0.45 if seed == 2 else 0.28
    maps = {
        "Grain": np.stack(
            [
                np.ones_like(noise),
                roughness + 0.023 * noise - 0.084 * speck,
                metal + 0.036 * noise + 0.32 * speck,
            ],
            axis=-1,
        ),
        "Normal": np.stack(
            [
                0.5 + 0.017 * noise + 0.092 * speck,
                0.5 + 0.016 * np.roll(noise, 1, 0) - 0.055 * speck,
                np.ones_like(noise),
            ],
            axis=-1,
        ),
    }
    if seed == 2:
        maps["BlackSparkle"] = (
            np.clip(
                np.array([13, 13, 16])
                + noise[:, :, None] * 1.8
                + speck[:, :, None] * 67,
                1,
                255,
            )
            / 255
        )
    mats = [b.paint, b.tail]
    for o in bpy.context.scene.objects:
        if o.type != "MESH" or o.active_material not in mats:
            continue
        data = o.data
        uv = data.uv_layers.new(name="Enamel")
        coords = np.empty(len(data.vertices) * 3, dtype="f")
        data.vertices.foreach_get("co", coords)
        indices = np.empty(len(data.loops), dtype="i")
        data.loops.foreach_get("vertex_index", indices)
        normal = np.empty(len(data.polygons) * 3, dtype="f")
        data.polygons.foreach_get("normal", normal)
        counts = np.empty(len(data.polygons), dtype="i")
        data.polygons.foreach_get("loop_total", counts)
        axes = np.repeat(np.abs(normal.reshape(-1, 3)).argmax(1), counts)
        points = coords.reshape(-1, 3)[indices]
        values = np.stack(
            [points[np.arange(len(indices)), (axes + d) % 3] for d in (1, 2)], 1
        )
        uv.data.foreach_set("uv", np.asarray(values / 0.1792, dtype="f").ravel())
        data.update()
    folder.mkdir(parents=True, exist_ok=True)
    images = {}
    for key, rgb in maps.items():
        name = b.root.name + "-" + key
        im = bpy.data.images.new(name, width=size, height=size, alpha=False)
        if key != "BlackSparkle":
            im.colorspace_settings.name = "Non-Color"
        rgba = np.ones((size, size, 4), dtype="f")
        rgba[:, :, :3] = np.clip(rgb, 0, 1)
        im.pixels.foreach_set(rgba.ravel())
        im.update()
        im.file_format = "PNG"
        im.save(filepath=str(folder / (name + ".png")))
        bpy.data.images.remove(im)
        loaded = bpy.data.images.load(str(folder / (name + ".png")))
        if key != "BlackSparkle":
            loaded.colorspace_settings.name = "Non-Color"
        loaded.pack()
        images[key] = loaded
    for mat in mats:
        tree = mat.node_tree
        shader = next(n for n in tree.nodes if n.type == "BSDF_PRINCIPLED")
        shader.inputs["Coat Weight"].default_value = 0.94 if seed == 2 else 0.68
        shader.inputs["Coat Roughness"].default_value = 0.095 if seed == 2 else 0.15

        def make(kind, x, y, tree=tree):
            node = tree.nodes.new(kind)
            node.location = (x, y)
            return node

        for i, (key, im) in enumerate(images.items()):
            tex = make("ShaderNodeTexImage", -750, 260 - 320 * i)
            tex.image = im
            link = tree.links.new
            if key == "Normal":
                n = make("ShaderNodeNormalMap", -330, -270)
                link(tex.outputs[0], n.inputs["Color"])
                link(n.outputs[0], shader.inputs["Normal"])
            elif key == "Grain":
                n = make("ShaderNodeSeparateColor", -330, 200)
                link(tex.outputs[0], n.inputs[0])
                for j, c in enumerate(("Roughness", "Metallic"), 1):
                    link(n.outputs[j], shader.inputs[c])
            else:
                link(tex.outputs[0], shader.inputs["Base Color"])
