"""Reimport Ski02 or another ski pair with --catalog. Measure loaded geometry in mm and run offline pose sweeps.
Run in Blender with python-fcl on the embedded interpreter's search path.
"""

import argparse
import hashlib
import json
import sys
from math import cos, radians, sin
from pathlib import Path

import bpy
import fcl
import numpy as np
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree

sys.path.insert(0, str(Path(__file__).resolve().parent))
from render_model_review import add_light


def coords(obj, root):
    m = root.matrix_world.inverted() @ obj.matrix_world
    return np.array([tuple(m @ v.co) for v in obj.data.vertices]) * 1000


def ue(v):
    return [round(float(-v[1]) * 0.1, 5), round(float(-v[0]) * 0.1, 5), round(float(v[2]) * 0.1, 5)]


def soup(root, objects):
    points, triangles = [], []
    for obj in objects:
        offset = len(points)
        points.extend(coords(obj, root))
        triangles.extend([tuple(i + offset for i in tri.vertices) for tri in obj.data.loop_triangles])
    return np.array(points, dtype=np.float64), np.array(triangles, dtype=np.int32)


def collision(mesh):
    v, t = mesh
    shape = fcl.BVHModel()
    shape.beginModel(len(t), len(v))
    shape.addSubModel(v, t)
    shape.endModel()
    return fcl.CollisionObject(shape)


def gap(a, b):
    result = fcl.DistanceResult()
    distance = fcl.distance(a, b, fcl.DistanceRequest(enable_nearest_points=True), result)
    return float(distance)


def gauge(parent):
    # A sole-shaped test volume only. No certified boot or release dimensions.
    rows = [
        (-157.5, 15, 14),
        (-154, 22, 14),
        (-143, 31, 14),
        (-118, 34, 14),
        (-84, 34, 15),
        (-62, 30, 15),
        (66, 28, 17),
        (98, 32, 19),
        (139, 31, 19),
        (151, 27, 19),
        (157.5, 17, 19),
    ]
    points = [
        (x * 0.001, y * 0.001, h * 0.001) for y, w, z in rows for x, h in [(-w, 0), (-w, z), (w, z), (w, 0)]
    ]
    faces = [(3, 2, 1, 0)]
    for i in range(0, len(points) - 4, 4):
        faces.extend([(i + j, i + (j + 1) % 4, i + (j + 1) % 4 + 4, i + j + 4) for j in range(4)])
    faces.append(tuple(range(len(points) - 4, len(points))))
    mesh = bpy.data.meshes.new("Sole315")
    mesh.from_pydata(points, [], faces)
    obj = bpy.data.objects.new("SoleGauge_" + parent.name[-1], mesh)
    bpy.context.collection.objects.link(obj)
    obj.parent = parent
    mat = bpy.data.materials.new("Gauge_Orange")
    mat.use_nodes = True
    mat.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.94, 0.28, 0.016, 1)
    mesh.materials.append(mat)
    bpy.context.view_layer.update()
    return obj


def deck_metrics(points, catalog=False):
    profile = []
    for y in np.unique(np.round(points[:, 1], 3)):
        row = points[abs(points[:, 1] - y) < 0.001]
        profile.append([float(y), float(np.ptp(row[:, 0])), float(row[:, 2].min()), float(row[:, 2].max())])
    rows = np.array(profile)
    nx = rows[rows[:, 0] < 0, 1].argmax()
    tx = rows[:, 1].size - 1 - rows[rows[:, 0] > 0, 1][::-1].argmax()
    wx = nx + rows[nx:tx, 1].argmin()
    w = rows[[nx, wx, tx], 1]
    if not catalog:
        assert np.max(abs(w - [101, 65, 82])) < 0.01 and abs(np.ptp(points[:, 1]) - 1880) < 0.01
    contacts = rows[rows[:, 2] < rows[:, 2].min() + 0.001]
    arcs = []
    for k in (-1, 1):
        line = []
        for y in rows[nx : tx + 1, 0]:
            row = points[abs(points[:, 1] - y) < 0.001]
            edge = row[row[:, 0] * k >= max(row[:, 0] * k) - 0.001]
            line.append(edge[edge[:, 2].argmin()])
        arcs.append(float(np.linalg.norm(np.diff(line, axis=0), axis=1).sum()))
    return {
        "length_mm": float(np.ptp(points[:, 1])),
        "widths_mm": w.tolist(),
        "profile_arc_mm": float(np.linalg.norm(np.diff(rows[:, [0, 2]], axis=0), axis=1).sum()),
        "stations_from_nose_mm": (rows[[nx, wx, tx], 0] - rows[0, 0]).tolist(),
        "rise_mm": rows[[0, -1], 2].tolist(),
        "contact_y_mm": contacts[[0, -1], 0].tolist(),
        "edge_arcs_mm": arcs,
        "profile_y_width_base_top_mm": profile,
    }


def inspect(side, catalog=False):
    objs = bpy.context.scene.objects
    root = objs["Ski_" + side]
    body = objs["SkiBody_" + side]
    binding = objs["Binding_" + side]
    sole = objs["BootSole_" + side]
    assert body.parent == binding.parent == root and sole.parent == binding
    meshes = [o for o in root.children_recursive if o.type == "MESH"]
    gauge_obj = gauge(sole)
    ski = soup(root, [body])
    kit = soup(root, [o for o in meshes if o != body])
    test = soup(root, [gauge_obj])
    data = deck_metrics(ski[0], catalog)
    data["root_ue_cm"] = ue(root.matrix_world.translation * 1000)
    local = root.matrix_world.inverted()
    data["anchors_ue_cm"] = {
        o.name: ue((local @ o.matrix_world).translation * 1000)
        for o in root.children_recursive
        if o.type == "EMPTY"
    }
    assert abs(data["root_ue_cm"][1] - (-19 if side == "L" else 19)) < 0.001
    assert (
        abs(
            (
                objs["Toe_" + side].matrix_world.translation - objs["Heel_" + side].matrix_world.translation
            ).length
            * 1000
            - 315
        )
        < 0.01
    )
    pads = []
    for name in ("Toe", "Heel"):
        v, t = soup(root, [objs[name + "_Contact_" + side]])
        pad = BVHTree.FromPolygons(v, t, all_triangles=True)
        for x in [-16, 0, 16]:
            for delta in [-7, 7]:
                y = (v[:, 1].min() + v[:, 1].max()) / 2 + delta
                hit = pad.ray_cast((x, y, 120), (0, 0, -1))[0]
                assert hit is not None
                pads.append(float(test[0][:, 2].min() - hit.z))
    data["sole_pad_mm"] = pads
    assert max(map(abs, pads)) < 0.01
    fixture = collision(soup(root, [objs["Hardware_" + side]]))
    data["sole_other_gap_mm"] = gap(collision(test), fixture)
    data["roll_clearance_mm"] = {}
    for angle in range(-34, 35):
        a = radians(angle)
        normal = np.array([sin(a), 0, cos(a)])
        z = min(ski[0] @ normal)
        data["roll_clearance_mm"][angle] = [float(min(group[0] @ normal) - z) for group in (kit, test)]
    data["roll_min_mm"] = np.min(list(data["roll_clearance_mm"].values()), axis=0).tolist()
    data["lowest_section_mid_mm"] = float(
        min(ski[0][abs(ski[0][:, 1]) <= abs(ski[0][:, 1]).min() + 0.001, 2])
    )
    data["triangles"] = len(ski[1]) + len(kit[1])
    return data, [collision(mesh) for mesh in (ski, kit, test)], gauge_obj


def smooth(v):
    t = max(0, min(1, v))
    return t * t * (3 - 2 * t)


def pose(action, side, t):
    # Map FSnowPose centimetres to Blender mm. Individual rig origin is the ski centre.
    k = -1 if side == "L" else 1
    x, y, z, rx, ry, rz = -k * 190, 0, 0, 0, 0, 0
    if action in ("Cross", "DoubleMute"):
        z = (40 if k < 0 else 170) * smooth(t / 0.36)
        rz = k * 37 * smooth((t - 0.36) / 0.64)
        if action == "DoubleMute":
            z += 140 * t
    if action == "Spread":
        x -= k * 380 * t
        z = 170 * t
        ry = k * 19 * t
    if action == "Daffy":
        y = -k * 460 * t
        z = 180 * t
        rx = -k * 55 * t
    matrix = (
        Matrix.Rotation(radians(rz), 3, "Z")
        @ Matrix.Rotation(radians(ry), 3, "Y")
        @ Matrix.Rotation(radians(rx), 3, "X")
    )
    return np.array(matrix, dtype=float), np.array([x, y, z], dtype=float)


def sweep(groups):
    results = {}
    body = bpy.context.scene.objects["SkiBody_L"]
    v, tri = soup(body.parent, [body])
    surface = BVHTree.FromPolygons(v, tri, all_triangles=True)
    other = bpy.context.scene.objects["SkiBody_R"]
    vr, tr = soup(other.parent, [other])
    upper = BVHTree.FromPolygons(vr, tr, all_triangles=True)
    reach = min(-v[:, 1].min(), -vr[:, 1].min())
    for action in ["Cross", "DoubleMute", "Spread", "Daffy"]:
        samples = []
        projection = []
        # 0 -> peak -> 0 over 120 synthetic steps. No recorded runtime or animation timing.
        for i in range(121):
            t = 1 - abs(i - 60) / 60
            for side in ["L", "R"]:
                rot, loc = pose(action, side, t)
                for obj in groups[side]:
                    obj.setTransform(fcl.Transform(rot, loc))
            gaps = [gap(a, b) for a in groups["L"] for b in groups["R"]]
            samples.append(gaps)
            if action in ("Cross", "DoubleMute") and rot[1, 0] > 190 / reach:
                # Where the projected centre lines cross, both skis have the
                # same longitudinal station. Sample the actual top and base.
                y = -190 / rot[1, 0]
                high = surface.ray_cast((0, y, 150), (0, 0, -1))[0]
                low = upper.ray_cast((0, y, -150), (0, 0, 1))[0]
                if high is None or low is None:
                    continue  # A notched tip can leave empty space on the centre line.
                dz = loc[2] - pose(action, "L", t)[1][2]
                projection.append([i, float(y), float(dz), float(dz + low.z - high.z)])
        a = np.array(samples)
        results[action] = {
            "minimum_mm": float(a.min()),
            "at_step": int(a.min(axis=1).argmin()),
            "min_by_pair_mm": a.min(axis=0).reshape(3, 3).tolist(),
            "first_overlap": next((i for i, g in enumerate(samples) if min(g) <= 0), None),
            "cross_step_station_height_clearance_mm": projection,
            "samples_mm": samples,
        }
    return results


def slope_probe(scene, catalog=False):
    """Lower a level pair onto a planar cross-slope, then settle each ski separately."""
    result = {}
    for degrees in [-8, 8]:
        slope = np.tan(radians(degrees))
        support = []
        for side in "LR":
            root = scene.objects["Ski_" + side]
            points = coords(scene.objects["SkiBody_" + side], root)
            x = points[:, 0] + root.location.x * 1000
            support.append(float(max(x * slope - points[:, 2])))
        row = {
            "root_z_mm": support,
            "first_touch": "LR"[int(np.argmax(support))],
            "other_ski_gap_mm": abs(support[0] - support[1]),
        }
        assert row["first_touch"] == ("L" if degrees > 0 else "R")
        if not catalog:
            assert abs(row["other_ski_gap_mm"] - 380 * abs(slope)) < 0.01
        result[degrees] = row
    return result


def details(scene, dest, gauges, product, catalog=False):
    scene.render.engine = "BLENDER_EEVEE"
    scene.eevee.taa_render_samples = 32
    scene.render.resolution_x = 3840
    scene.render.resolution_y = 2160
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.world = bpy.data.worlds.new("Softbox")
    scene.world.node_tree.nodes["Background"].inputs["Color"].default_value = (0.23, 0.24, 0.26, 1)
    scene.view_settings.view_transform = "AgX"
    scene.view_settings.look = "AgX - Medium High Contrast"
    scene.view_settings.exposure = -0.65
    for delta, power in [((1, -1, 2), 88), ((-1, -1, 1), 52), ((-1, 1, 0.5), 40), ((1, 1, -1), 40)]:
        add_light(scene, "Softbox", Vector(), Vector(delta), 1.6, power)
    cam = bpy.data.objects.new("Details", bpy.data.cameras.new("Lens"))
    scene.collection.objects.link(cam)
    scene.camera = cam
    cam.data.type = "ORTHO"

    def shot(name, center, direction, scale):
        if catalog:
            if name in {"sole", "binding", "toe", "heel"}:
                center = (
                    Vector(center)
                    + scene.objects["BootSole_L"].matrix_world.translation
                    - Vector((0.19, 0.093, 0.053))
                )
            if name.endswith(("_top", "_base")):
                scale = length * 1.085
            if name in {"tails", "shovels"}:
                center = Vector(center)
                center.y *= length / 1.88
                scale *= 1.14
            if name == "product":
                scale = length * 1.14
        cam.data.ortho_scale = scale
        out = Vector(direction).normalized()
        cam.location = Vector(center) + out * 2.8
        up = Vector((1, 0, 0)) if not direction[0] and not direction[1] else Vector((0, 0, 1))
        right = up.cross(out).normalized()
        cam.rotation_euler = Matrix((right, out.cross(right), out)).transposed().to_euler()
        scene.render.filepath = str(dest / (name + ".png"))
        bpy.ops.render.render(write_still=True)

    roots = [scene.objects["Ski_" + side] for side in "LR"]
    length = scene.objects["SkiBody_L"].dimensions.y
    for root in roots:
        root.rotation_mode = "XYZ"

    def isolate(selected=None):
        for root in roots:
            for obj in root.children_recursive:
                if obj.type == "MESH" and obj not in gauges:
                    obj.hide_render = selected is not None and root != selected

    gauges[1].hide_render = True
    isolate(roots[0])
    shot("sole", (0.19, 0.095, 0.052), (1, 0.23, 0.6), 0.76)
    for obj in gauges:
        obj.hide_render = True
    shot("binding", (0.19, 0.092, 0.047), (1, 0.43, 1.0), 0.75)
    shot("toe", (0.19, -0.115, 0.056), (-1, 0.53, 1), 0.32)
    shot("heel", (0.19, 0.328, 0.06), (1, 0.48, 0.85), 0.312)
    for o, root in zip(("L", "R"), roots, strict=True):
        isolate(root)
        shot(o + "_top", root.location, (0, 0, 1), 2.04)
        shot(o + "_base", root.location, (0, 0, -1), 2.04)
    isolate()
    # Layout for detail photography. No change to the tested stance or GLB.
    spacing = max(0.066, scene.objects["SkiBody_L"].dimensions.x / 2 + 0.012) if catalog else 0.066
    roots[0].location.x = spacing
    roots[1].location.x = -spacing
    shot("shovels", (0, -0.647, 0.019), (-1, 0.52, 1.4), 0.833)
    shot("tails", (0, 0.777, 0.019), (-1, 0.73, 1.37), 0.544)
    for action, direction, scale in [
        ("Cross", (-1, 0, 0.78), 2.35),
        ("Spread", (-1, 0, 1.3), 2.24),
        ("Daffy", (-1, 0, 0.74), 3.18),
    ]:
        for side, root in zip(("L", "R"), roots, strict=True):
            rot, loc = pose(action, side, 1)
            root.location = Vector(loc) * 0.001
            root.rotation_euler = Matrix(rot).to_euler()
        bpy.context.view_layer.update()
        for side, root in zip(("L", "R"), roots, strict=True):
            assert np.max(abs(np.array(root.matrix_world.to_3x3()) - pose(action, side, 1)[0])) < 1e-5
        shot(action.lower(), (0, 0, 0.15), direction, scale)
    if not product:
        return
    for k, root in zip((1, -1), roots, strict=True):
        root.rotation_euler = (0, 0, 0)
        root.location = (0.088 * k, 0.052 * k, 0)
    bpy.ops.mesh.primitive_plane_add(size=15, location=(0, 0, -0.0001))
    floor = bpy.data.materials.new("StudioGrey")
    floor.use_nodes = True
    bsdf = floor.node_tree.nodes["Principled BSDF"]
    bsdf.inputs["Base Color"].default_value = (0.35, 0.39, 0.44, 1)
    bsdf.inputs["Roughness"].default_value = 0.81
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
    scene.cycles.max_bounces = 5
    scene.cycles.use_denoising = True
    scene.view_settings.look = "None"
    scene.view_settings.view_transform = "Khronos PBR Neutral"
    scene.view_settings.exposure = -0.75
    shot("product", (0, 0, 0.045), (-1, -0.5, 1.15), 2.07)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--asset", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--details", action="store_true")
    parser.add_argument("--product", action="store_true")
    parser.add_argument(
        "--catalog", action="store_true", help="Measure a 315 mm rig without imposing Hero dimensions."
    )
    parser.add_argument("--sweep", action="store_true")
    opt = parser.parse_args(sys.argv[sys.argv.index("--") + 1 :])
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=str(opt.asset.resolve()))
    bpy.context.view_layer.update()
    data = {"sha256": hashlib.sha256(opt.asset.read_bytes()).hexdigest(), "fcl": fcl.__version__}
    data["slope_probe"] = slope_probe(bpy.context.scene, opt.catalog)
    groups = {}
    gauges = []
    for side in "LR":
        data[side], groups[side], obj = inspect(side, opt.catalog)
        gauges.append(obj)
        print(side, data[side]["sole_other_gap_mm"], data[side]["roll_min_mm"], flush=True)
    if opt.sweep:
        data["order"] = ["ski", "hardware", "sole"]
        data["sweep"] = sweep(groups)
    opt.output.mkdir(parents=True, exist_ok=False)
    (opt.output / "measure.json").write_text(json.dumps(data, indent=2), encoding="utf8")
    if opt.details or opt.product:
        details(bpy.context.scene, opt.output.resolve(), gauges, opt.product, opt.catalog)
    for side in "LR":
        assert data[side]["sole_other_gap_mm"] > 0
        assert min(data[side]["roll_min_mm"]) > 0
    if opt.sweep:
        assert all(case["minimum_mm"] > 0 for case in data["sweep"].values())


if __name__ == "__main__":
    main()
