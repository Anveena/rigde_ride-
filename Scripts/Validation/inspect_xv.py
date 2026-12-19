"""Reimport the XV study or a --catalog snowboard and measure the actual deck, stance and sole gauges."""

import argparse
import hashlib
import json
import sys
from math import atan2, degrees
from pathlib import Path

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree

sys.path.insert(0, str(Path(__file__).resolve().parent))
from render_model_review import add_light


def tree(obj):
    return BVHTree.FromPolygons(
        [obj.matrix_world @ v.co for v in obj.data.vertices],
        [p.vertices[:] for p in obj.data.polygons],
    )


def ue(point):
    return [round(value * 100, 5) for value in (-point.y, -point.x, point.z)]


def measure(deck):
    points = np.array([v.co[:] for v in deck.data.vertices]) * 1000
    # A cutout shifts the centre vertices forward. A row of equal Y coordinates
    # may cover only the gap, so slice the two outer edges at the same Y.
    outline = np.array([e.vertices[:] for e in deck.data.edges])
    a, b = points[outline].transpose((1, 0, 2))
    active = np.abs(b[:, 1] - a[:, 1]) > 1e-6
    a, b = a[active], b[active]
    y0 = np.minimum(a[:, 1], b[:, 1])
    y1 = np.maximum(a[:, 1], b[:, 1])

    def slice_at(y, start_points=a, end_points=b):
        sel = (y0 <= y + 1e-6) & (y1 >= y - 1e-6)
        start = start_points[sel]
        step = end_points[sel] - start
        return start + step * np.clip((y - start[:, 1:2]) / step[:, 1:2], 0, 1)

    sections = []
    for y in np.unique(points[:, 1]):
        row = slice_at(y)
        if not len(row):
            continue
        sections.append(
            [
                float(y),
                float(np.ptp(row[:, 0])),
                float(row[:, 2].min()),
                float(row[:, 2].max()),
                float(row[:, 0].min()),
                float(row[:, 0].max()),
            ]
        )
    a = np.array(sections)
    nose, tail = [a[sel][a[sel, 1].argmax()] for sel in (a[:, 0] < 0, a[:, 0] > 0)]
    mid = a[(a[:, 0] > nose[0]) & (a[:, 0] < tail[0])]
    waist = mid[mid[:, 1].argmin()]
    result = {
        "length_mm": float(np.ptp(points[:, 1])),
        "widths_mm": [nose[1], waist[1], tail[1]],
        "width_y_mm": [nose[0], waist[0], tail[0]],
        "tip_z_mm": [
            float(points[points[:, 1] == points[:, 1].min(), 2].min()),
            float(points[points[:, 1] == points[:, 1].max(), 2].min()),
        ],
        "sections_y_width_minZ_maxZ_mm": a[:, :4].tolist(),
        "edge_left_right_mm": a[:, 4:].tolist(),
        "profile_arc_mm": float(
            np.linalg.norm(np.diff(a[:, [0, 2]], axis=0), axis=1).sum()
        ),
    }
    # Lower steel edge, isolated on each side in world coordinates.
    edges = []
    for side in (-1, 1):
        path = []
        for y in a[(a[:, 0] >= nose[0]) & (a[:, 0] <= tail[0]), 0]:
            row = slice_at(y)
            face = row[row[:, 0] * side >= (row[:, 0] * side).max() - 0.001]
            path.append(face[face[:, 2].argmin()])
        edges.append(float(np.linalg.norm(np.diff(path, axis=0), axis=1).sum()))
    result["edge_arcs_mm"] = edges
    return result


def gauge(parent, length, width):
    # Rounded heel and toe. Flat 10 mm slab only, no boot upper.
    shape = [
        (-0.50, -0.075),
        (-0.47, -0.33),
        (-0.38, -0.44),
        (-0.2, -0.46),
        (0.17, -0.5),
        (0.39, -0.48),
        (0.47, -0.35),
        (0.5, -0.13),
    ]
    shape += [(x, -y) for x, y in reversed(shape)]
    pts = [
        (x * length * 0.001, y * width * 0.001, z) for z in (0, 0.010) for x, y in shape
    ]
    n = len(shape)
    faces = [tuple(reversed(range(n))), tuple(range(n, n * 2))]
    faces.extend((i, (i + 1) % n, n + (i + 1) % n, n + i) for i in range(n))
    data = bpy.data.meshes.new("Sole")
    data.from_pydata(pts, [], faces)
    ob = bpy.data.objects.new("Gauge", data)
    bpy.context.collection.objects.link(ob)
    ob.parent = parent
    mat = bpy.data.materials.new("GaugeOrange")
    mat.use_nodes = True
    mat.node_tree.nodes.get("Principled BSDF").inputs["Base Color"].default_value = (
        0.86,
        0.22,
        0.035,
        1,
    )
    mat.diffuse_color = (0.86, 0.22, 0.035, 1)
    data.materials.append(mat)
    bpy.context.view_layer.update()
    return ob


def component_centers(objects):
    """Recover individual fastener centres even after batching and glTF normal splits."""
    centers = []
    for obj in objects:
        mesh = bmesh.new()
        mesh.from_mesh(obj.data)
        bmesh.ops.remove_doubles(mesh, verts=list(mesh.verts), dist=1e-6)
        pending = set(mesh.verts)
        while pending:
            stack = [pending.pop()]
            coords = []
            while stack:
                v = stack.pop()
                coords.append(v.co[:])
                for edge in v.link_edges:
                    neighbor = edge.other_vert(v)
                    if neighbor in pending:
                        pending.remove(neighbor)
                        stack.append(neighbor)
            mid = (np.min(coords, axis=0) + np.max(coords, axis=0)) / 2
            centers.append(obj.matrix_world @ Vector(mid))
        mesh.free()
    return sorted(centers, key=lambda v: (v.y, v.x))


def fit(scene, end, profile, edges, channel=False):
    pivot = scene.objects["Binding_" + end]
    sole = scene.objects["BootSole_" + end]
    toe = pivot.matrix_world.to_3x3() @ Vector((1, 0, 0))
    info = {
        "foot": pivot["foot"],
        "axis_ue": ue(toe * 0.01),
        "boot_sole_cm": ue(sole.matrix_world.translation),
        "binding_cm": ue(pivot.matrix_world.translation),
        "yaw_ue": degrees(atan2(-toe.x, -toe.y)),
    }
    inserts = component_centers(
        o for o in scene.objects if o.name.startswith("Insert_Rim")
    )
    bolts = component_centers(o for o in pivot.children if o.name.startswith("M6_Bolt"))
    info["insert_count"] = len(inserts)
    if channel:
        rails = []
        for o in scene.objects:
            if o.name.startswith("Channel_Rail") and o.type == "MESH":
                ys = [(o.matrix_world @ v.co).y for v in o.data.vertices]
                rails.append((min(ys), max(ys)))
        assert len(bolts) == 2 and rails
        info["channel_axis_gap_mm"] = [abs(b.x) * 1000 for b in bolts]
        assert max(info["channel_axis_gap_mm"]) < 0.01
        assert all(any(lo < b.y < hi for lo, hi in rails) for b in bolts)
        assert abs(abs(bolts[0].y - bolts[1].y) * 1000 - 40) < 0.01
    else:
        assert len(inserts) >= 8 and len(bolts) == 4
        matches = [
            min(range(len(inserts)), key=lambda i, b=b: (b - inserts[i]).xy.length)
            for b in bolts
        ]
        assert len(set(matches)) == 4
        info["bolt_to_insert_xy_mm"] = [
            1000 * (b - inserts[i]).xy.length
            for b, i in zip(bolts, matches, strict=True)
        ]
        assert max(info["bolt_to_insert_xy_mm"]) < 0.01
    parts = {o.name: tree(o) for o in pivot.children if o.type == "MESH"}
    pads = [t for name, t in parts.items() if name.startswith("EVA")]
    info["pad_gap_mm"] = []
    for x in (-0.10, -0.06, 0.06, 0.10):
        for y in (-0.026, 0.026):
            origin = sole.matrix_world @ Vector((x, y, 0.004))
            hit = min(
                d
                for t in pads
                if (d := t.ray_cast(origin, Vector((0, 0, -1)))[3]) is not None
            )
            info["pad_gap_mm"].append(1000 * hit - 4)
    for length, width in [(270, 92), (290, 100)]:
        ob = gauge(sole, length, width)
        # Lift by 0.01 mm for intersection checks to exclude coplanar tread.
        ob.location.z = 0.00001
        bpy.context.view_layer.update()
        slab = tree(ob)
        hits = [name for name, t in parts.items() if t.overlap(slab)]
        rows = np.array(profile)
        v = [ob.matrix_world @ vert.co * 1000 for vert in ob.data.vertices[:16]]
        info[str(length)] = {
            "intersections": hits,
            "toe_heel_overhang_mm": [
                max(
                    abs(p.x)
                    - abs(np.interp(p.y, rows[:, 0], np.array(edges)[:, int(p.x > 0)]))
                    for p in v
                    if sign * p.x * toe.x > 0
                )
                for sign in (1, -1)
            ],
        }
        ob.location.z = 0
        ob.hide_render = length != 270
    return info


def details(scene, dest, product, root, length):
    front = scene.objects["Binding_Front"].matrix_world.translation.y
    rear = scene.objects["Binding_Rear"].matrix_world.translation.y
    scene.render.engine = "BLENDER_EEVEE"
    scene.eevee.taa_render_samples = 32
    scene.render.resolution_x = 3840
    scene.render.resolution_y = 2160
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.world = bpy.data.worlds.new("Studio")
    scene.world.node_tree.nodes["Background"].inputs["Color"].default_value = (
        0.24,
        0.24,
        0.24,
        1,
    )
    scene.view_settings.view_transform = "AgX"
    scene.view_settings.exposure = -0.85
    for delta, power in [
        ((-1, -1, 2), 110),
        ((1, 1, 1), 64),
        ((1, -1, 0.2), 45),
        ((-1, 1, -1), 52),
    ]:
        add_light(scene, "Softbox", Vector(), Vector(delta), 1.55, power)
    cam = bpy.data.objects.new("Details", bpy.data.cameras.new("Lens"))
    scene.collection.objects.link(cam)
    scene.camera = cam
    cam.data.type = "ORTHO"

    def shot(name, center, direction, scale):
        if root.name != "Snowboard01":
            center = Vector(center)
            if name in {"sole", "binding", "stitch", "inserts"}:
                center.y += front + 0.24
            if name in {"highback", "ladder"}:
                center.y += rear - 0.30
            if name in {"bare", "studio", "product"}:
                scale *= length / 1560
        cam.data.ortho_scale = scale
        cam.location = Vector(center) + Vector(direction).normalized() * 2
        out = Vector(direction).normalized()
        up = (
            Vector((0, -1, 0))
            if name == "size"
            else Vector((1, 0, 0))
            if name == "bare"
            else Vector((0, 0, 1))
        )
        right = up.cross(out).normalized()
        cam.rotation_euler = (
            Matrix((right, out.cross(right), out)).transposed().to_euler()
        )
        scene.render.filepath = str(dest / (name + ".png"))
        bpy.ops.render.render(write_still=True)

    shot("sole", (0, -0.24, 0.125), (-0.32, -1, 0.40), 0.78)
    for obj in scene.objects:
        if obj.name.startswith("Gauge"):
            obj.hide_render = True
    shot("binding", (0, -0.24, 0.147), (0, -1, 0.22), 0.700)
    shot("highback", (0.07, 0.30, 0.14), (1, 0.19, 0.16), 0.60)
    shot("studio", (0, 0, 0.075), (-1, -0.42, 1.55), 1.66)
    sign = 1 if root["stance"] == "Regular" else -1
    shot("stitch", (-0.032 * sign, -0.247, 0.144), (-0.86 * sign, -1, 0.8), 0.361)
    shot("ladder", (0, 0.30, 0.142), (-0.14 * sign, -1, 0.31), 0.64)
    for obj in scene.objects:
        if obj.parent and obj.parent.name.startswith("Binding_"):
            obj.hide_render = True
    shot("inserts", (0, -0.242, 0.01), (-0.45, -0.15, 1), 0.385)
    if root.name == "Snowboard01":
        shot("size", (0.080, 0.444, 0.01), (0, 0, 1), 0.160)
    else:
        shot("tail", (0, length / 2000 - 0.125, 0.02), (0.25, 0.5, 1), 0.64)
    shot("bare", (0, 0, 0), (0, 0, 1), 1.72)
    if not product:
        return
    for obj in scene.objects:
        if obj.parent and obj.parent.name.startswith("Binding_"):
            obj.hide_render = False

    # Supplement the neutral inspection set with a grounded, shadowed product view.
    bpy.ops.mesh.primitive_plane_add(size=20, location=(0, 0, -0.0001))
    floor = bpy.data.materials.new("StudioGrey")
    floor.use_nodes = True
    bsdf = floor.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = (0.29, 0.324, 0.36, 1)
    bsdf.inputs["Roughness"].default_value = 0.84
    bpy.context.object.data.materials.append(floor)
    scene.render.engine = "CYCLES"
    prefs = bpy.context.preferences.addons["cycles"].preferences
    if any(item[0] == "OPTIX" for item in prefs.get_device_types(bpy.context)):
        prefs.compute_device_type = "OPTIX"
        prefs.refresh_devices()
        if any(device.type == "OPTIX" for device in prefs.devices):
            for device in prefs.devices:
                device.use = device.type == "OPTIX"
            scene.cycles.device = "GPU"
    scene.cycles.samples = 32
    scene.cycles.use_denoising = True
    scene.cycles.max_bounces = 5
    scene.view_settings.look = "AgX - Medium High Contrast"
    scene.view_settings.exposure = -0.45
    shot("product", (0, 0, 0.076), (-1, -0.52, 1.25), 1.63)


def roll_clearance(scene, deck):
    # Rigid planar tilt, measured from the lowest deck vertex, no flex or snow compliance.
    groups = {"deck": [], "deck_details": [], "hardware": [], "270": [], "290": []}
    for obj in scene.objects:
        if obj.type != "MESH":
            continue
        if obj.name.startswith("Gauge"):
            group = "290" if obj.hide_render else "270"
        elif obj == deck:
            group = "deck"
        elif obj.parent and obj.parent.name.startswith("Binding_"):
            group = "hardware"
        else:
            # The offset tail label stays on the same side for both stances.
            group = "deck_details"
        groups[group].extend(
            [(v.x, v.z) for v in (obj.matrix_world @ p.co for p in obj.data.vertices)]
        )
    arrays = {key: np.array(points) * 1000 for key, points in groups.items() if points}
    result = {}
    for angle in range(-34, 35):
        a = np.radians(angle)
        normal = np.array([np.sin(a), np.cos(a)])
        lowest = {key: float((points @ normal).min()) for key, points in arrays.items()}
        result[str(angle)] = {
            key: value - lowest["deck"]
            for key, value in lowest.items()
            if key != "deck"
        }
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--asset", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument(
        "--catalog",
        action="store_true",
        help="Use the Deck node and its actual mounting geometry.",
    )
    parser.add_argument("--details", action="store_true")
    parser.add_argument(
        "--product",
        action="store_true",
        help="Add a Cycles studio view to the details.",
    )
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1 :])
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=str(args.asset.resolve()))
    scene = bpy.context.scene
    bpy.context.view_layer.update()
    deck = scene.objects["Deck" if args.catalog else "XV_Deck"]
    root = deck.parent
    data = measure(deck)
    data["stance"] = root["stance"]
    data["mount"] = root.get("mount", "2x4")
    data["sha256"] = hashlib.sha256(args.asset.read_bytes()).hexdigest()
    data["triangles"] = sum(
        len(o.data.loop_triangles) for o in scene.objects if o.type == "MESH"
    )
    data["mesh_count"] = sum(o.type == "MESH" for o in scene.objects)
    data["anchors_cm"] = {
        o.name: ue(o.matrix_world.translation)
        for o in scene.objects
        if o.type == "EMPTY"
    }
    for end in ["Front", "Rear"]:
        data[end] = fit(
            scene,
            end,
            data["sections_y_width_minZ_maxZ_mm"],
            data["edge_left_right_mm"],
            data["mount"] == "Channel",
        )
        face = 1 if root["stance"] == "Regular" else -1
        assert data[end]["foot"] == ("L" if (end == "Front") == (face == 1) else "R")
        if not args.catalog:
            assert data[end]["insert_count"] == 24
            assert (
                abs(data[end]["yaw_ue"] - face * (76 if end == "Front" else 104))
                < 0.001
            )
        assert data[end]["axis_ue"][1] * face > 0
        assert max(map(abs, data[end]["pad_gap_mm"])) < 0.01
        assert not any(data[end][size]["intersections"] for size in ("270", "290"))
    bpy.context.view_layer.update()
    data["roll_clearance_mm"] = roll_clearance(scene, deck)
    assert all(
        min(sample.values()) > 0 for sample in data["roll_clearance_mm"].values()
    )
    if not args.catalog:
        assert abs(data["length_mm"] - 1560) < 0.01
        assert np.max(np.abs(np.array(data["widths_mm"]) - [300, 255, 290])) < 0.01
    data["stance_cm"] = data["Front"]["binding_cm"][0] - data["Rear"]["binding_cm"][0]
    assert abs(data["stance_cm"] - (root["stance_cm"] if args.catalog else 54)) < 0.001
    args.output.mkdir(parents=True, exist_ok=False)
    (args.output / "measure.json").write_text(
        json.dumps(data, indent=2), encoding="utf8"
    )
    if args.details or args.product:
        details(scene, args.output.resolve(), args.product, root, data["length_mm"])


if __name__ == "__main__":
    main()
