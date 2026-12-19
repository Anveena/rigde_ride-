"""Bake the charcoal metallic finish onto the assembled Bike01 frame in Blender.

Evaluate millimetre-scale pigment in 3D, before separating the moving parts.
Only standard image nodes, metallic/roughness, tangent normal and clearcoat
are needed in the exported model.
"""

import math
from pathlib import Path

import bpy
import numpy as np
from mathutils.bvhtree import BVHTree
from mathutils.geometry import barycentric_transform

SIZE = 2048
PREFIX = "Bike01-Charcoal"


def clearcoat(surface):
    surface.inputs["Coat Weight"].default_value = 0.93
    surface.inputs["Coat Roughness"].default_value = 0.113


def lacquer_mark(parent, name, substrate):
    """Match decal shading to the tube so a strip light continues across the lettering."""
    mark = next(obj for obj in parent.children if obj.name == name)
    # Ivory print is shared later with parts outside the painted assembly.
    if mark.active_material.name == "Ivory print" or mark.active_material.users > 1:
        mark.active_material = mark.active_material.copy()
        mark.active_material.name = name + " enamel"
    shader = next(n for n in mark.active_material.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    clearcoat(shader)
    data = substrate.data
    data.calc_loop_triangles()
    vertices = data.vertices
    faces = [tuple(t.vertices) for t in data.loop_triangles]
    tree = BVHTree.FromPolygons([v.co for v in vertices], faces, all_triangles=True)
    normals = []
    for v in mark.data.vertices:
        hit, _, idx, _ = tree.find_nearest(v.co)
        tri = [vertices[i] for i in faces[idx]]
        normals.append(
            barycentric_transform(hit, *(p.co for p in tri), *(p.normal for p in tri)).normalized()
        )
    for face in mark.data.polygons:
        face.use_smooth = True
    mark.data.normals_split_custom_set_from_vertices(normals)


def unwrap(parts):
    bpy.ops.object.select_all(action="DESELECT")
    for part in parts:
        part.select_set(True)
        part.data.uv_layers.new(name="Paint")
    bpy.context.view_layer.objects.active = parts[0]
    bpy.ops.object.mode_set(mode="EDIT")
    try:
        bpy.ops.mesh.select_all(action="SELECT")
        bpy.ops.uv.smart_project(
            angle_limit=math.radians(57),
            margin_method="FRACTION",
            island_margin=6 / SIZE,
            correct_aspect=False,
        )
        bpy.ops.uv.select_all(action="SELECT")
        bpy.ops.uv.pack_islands(rotate=True, margin_method="FRACTION", margin=6 / SIZE, shape_method="CONVEX")
    finally:
        bpy.ops.object.mode_set(mode="OBJECT")
        bpy.ops.object.select_all(action="DESELECT")


def positions(parts):
    """Rasterize triangle positions into the common UV atlas. Pad chart edges for mipmaps."""
    atlas = np.zeros((SIZE, SIZE, 3), dtype=np.float32)
    valid = np.zeros((SIZE, SIZE), dtype=bool)
    for part in parts:
        data = part.data
        uv = np.array([e.uv[:] for e in data.uv_layers.active.data]) * SIZE - 0.5
        xyz = np.array([v.co[:] for v in data.vertices], dtype=np.float32) * 1000
        data.calc_loop_triangles()
        for tri in data.loop_triangles:
            a, b, c = uv[list(tri.loops)]
            u, v = b - a, c - a
            det = u[0] * v[1] - u[1] * v[0]
            if abs(det) < 1e-9:
                continue
            lo = np.maximum(np.ceil(np.minimum(np.minimum(a, b), c)).astype(int), 0)
            hi = np.minimum(np.floor(np.maximum(np.maximum(a, b), c)).astype(int) + 1, SIZE)
            if np.any(lo >= hi):
                continue
            x = np.arange(lo[0], hi[0]) - a[0]
            y = np.arange(lo[1], hi[1])[:, None] - a[1]
            s, t = (x * v[1] - y * v[0]) / det, (y * u[0] - x * u[1]) / det
            inside = (s >= -1e-7) & (t >= -1e-7) & (s + t <= 1.0000001)
            rows, cols = np.nonzero(inside)
            if not rows.size:
                continue
            dst = rows + lo[1], cols + lo[0]
            p, q, r = xyz[list(tri.vertices)]
            atlas[dst] = p + (q - p) * s[inside, None] + (r - p) * t[inside, None]
            valid[dst] = True
    print(f"Paint UV occupancy {valid.mean():.2%}")
    if valid.mean() < 0.20:
        raise RuntimeError("Insufficient UV coverage")
    for _ in range(8):
        expanded = valid.copy()
        for axis in range(2):
            for shift in (-1, 1):
                edge = np.nonzero(np.roll(valid, shift, axis) & ~expanded)
                source = list(edge)
                source[axis] = (source[axis] - shift) % SIZE
                atlas[edge] = atlas[tuple(source)]
                expanded[edge] = True
        valid = expanded
    return atlas, valid


def pigment(points, rng, field):
    """Return linear base RGB, green roughness / blue metalness, and encoded flake normals."""

    def noise(coords, mm, seed):
        grid = coords / mm + seed
        base = np.floor(grid).astype(np.int32)
        t = grid - base.astype(np.float32)
        x, y, z = (t * t * (3 - 2 * t)).T
        key = base @ np.array([1, 317, 103297], dtype=np.int32)

        def sample(offset):
            return field[(key + offset) & (len(field) - 1)]

        def plane(offset):
            low = sample(offset) * (1 - x) + sample(offset + 1) * x
            high = sample(offset + 317) * (1 - x) + sample(offset + 318) * x
            return low * (1 - y) + high * y

        return plane(0) * (1 - z) + plane(103297) * z

    # Broken dark streaks and small inclusions below a continuous lacquer.
    bent = points.copy()
    for i in range(3):
        bent[:, i] += 4.7 * noise(points, 8, 13 * i) + 1.45 * noise(points, 2.6, 13 * i + 7)
    body = noise(bent, 14, 9) * 0.52 + noise(bent, 5.7, 11) * 0.31 + noise(bent, 2.1, 31) * 0.17
    grain = noise(points, 0.85, 34)
    veins = np.exp(-np.square((body + 0.055 * grain) / 0.070))
    black = np.clip((noise(bent, 7, 14) + 0.32) * 1.4, 0, 1) * veins
    dust = rng.standard_normal(len(points), dtype=np.float32)
    sparkle = np.maximum(0, dust - 1.65)
    shade = np.clip(
        0.033 + 0.026 * body - 0.026 * black + 0.006 * grain + 0.004 * dust + 0.035 * sparkle, 0.003, 0.17
    )
    color = shade[:, None] * np.array([1, 0.927, 0.855], dtype=np.float32)
    rough = np.clip(0.34 + 0.04 * body + 0.036 * black + 0.02 * grain - 0.075 * sparkle, 0.19, 0.47)
    metal = np.clip(0.43 + 0.12 * body + 0.06 * grain - 0.17 * black + 0.34 * sparkle, 0.13, 0.95)
    packed = np.column_stack((np.ones_like(rough), rough, metal))
    xy = rng.standard_normal((len(points), 2), dtype=np.float32) * (0.029 + 0.065 * sparkle[:, None])
    normal = np.column_stack((xy, np.ones_like(rough)))
    normal /= np.linalg.norm(normal, axis=1, keepdims=True)
    return color, packed, normal * 0.5 + 0.5


def bake(parts, folder):
    unwrap(parts)
    atlas, valid = positions(parts)
    rng = np.random.default_rng(9452701)
    field = rng.uniform(-1, 1, 1 << 20).astype(np.float32)
    maps = {}
    for channel, neutral in zip(
        ("BaseColor", "MetallicRoughness", "Normal"),
        ((0.032, 0.03, 0.028), (1, 0.34, 0.43), (0.5, 0.5, 1)),
        strict=True,
    ):
        data = np.ones((SIZE, SIZE, 4), dtype=np.float32)
        data[:, :, :3] = neutral
        maps[channel] = data
    for row in range(0, SIZE, 96):
        sl = slice(row, row + 96)
        mask = valid[sl]
        values = pigment(atlas[sl][mask], rng, field)
        for data, samples in zip(maps.values(), values, strict=True):
            data[sl][mask, :3] = samples
    folder.mkdir(exist_ok=True, parents=True)
    for channel, data in maps.items():
        name = f"{PREFIX}-{channel}"
        image = bpy.data.images.new(name, width=SIZE, height=SIZE, alpha=False, float_buffer=False)
        if channel != "BaseColor":
            image.colorspace_settings.name = "Non-Color"
        else:
            # Byte image buffers expect display-encoded RGB, not linear reflectance.
            rgb = data[:, :, :3]
            rgb[:] = np.where(rgb <= 0.0031308, 12.92 * rgb, 1.055 * rgb ** (1 / 2.4) - 0.055)
        image.pixels.foreach_set(data.ravel())
        image.update()
        image.file_format = "PNG"
        image.save(filepath=str(folder / (name + ".png")))
        bpy.data.images.remove(image)


def finish(frame, folder):
    parts = [obj for obj in bpy.context.scene.objects if obj.type == "MESH" and obj.active_material == frame]
    bake(parts, Path(folder))
    # Explicit triangles preserve the UV basis when the exporter computes tangents.
    for obj in parts:
        modifier = obj.modifiers.new("Paint tangents", "TRIANGULATE")
        modifier.min_vertices = 5
        bpy.context.view_layer.objects.active = obj
        bpy.ops.object.modifier_apply(modifier=modifier.name)
    nodes = frame.node_tree.nodes
    link = frame.node_tree.links.new
    surface = next(node for node in nodes if node.type == "BSDF_PRINCIPLED")
    surface.location = (30, 350)

    def texture(suffix, y):
        tex = nodes.new("ShaderNodeTexImage")
        tex.location = (-660, y)
        tex.image = bpy.data.images.load(str(folder / f"{PREFIX}-{suffix}.png"))
        if suffix != "BaseColor":
            tex.image.colorspace_settings.name = "Non-Color"
        return tex.outputs["Color"]

    link(texture("BaseColor", 410), surface.inputs["Base Color"])
    split = nodes.new("ShaderNodeSeparateColor")
    split.location = (-265, 90)
    link(texture("MetallicRoughness", 90), split.inputs[0])
    link(split.outputs[1], surface.inputs["Roughness"])
    link(split.outputs[2], surface.inputs["Metallic"])
    normal = nodes.new("ShaderNodeNormalMap")
    normal.location = (-265, -235)
    link(texture("Normal", -235), normal.inputs["Color"])
    link(normal.outputs[0], surface.inputs["Normal"])
    clearcoat(surface)
