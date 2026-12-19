"""Inspect the rebuilt Bike01 GLB after Blender reimport. Units in report are cm."""

import hashlib
import json
import math
import struct
import sys
from pathlib import Path

import bpy
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree

sys.path.insert(0, str(Path(__file__).resolve().parent))
from render_model_review import add_light


def ue(v, scale=100):
    return [round(-v.y * scale, 5), round(-v.x * scale, 5), round(v.z * scale, 5)]


def pos(node):
    return node.matrix_world.translation


def axis(node):
    return Vector(node["axis_blender"])


def update():
    bpy.context.view_layer.update()


def bvh(*objects):
    points, faces = [], []
    for obj in objects:
        base = len(points)
        points.extend(obj.matrix_world @ v.co for v in obj.data.vertices)
        faces.extend(tuple(base + i for i in poly.vertices) for poly in obj.data.polygons)
    return BVHTree.FromPolygons(points, faces)


def meshes(parent):
    return [obj for obj in parent.children if obj.type == "MESH"]


def read_cycle(scene, frame, low_seat):
    objects = scene.objects

    def center(name):
        return pos(objects[name])

    cycle = []
    for i in range(49):
        scene.frame_set(i + 1)
        axle = center("RearAxle")
        a, b = center("ShockMount_A"), center("ShockMount_B")
        span = b - a
        spring = objects["Spring"]
        spring_end = spring.matrix_world @ Vector((0, 0, 0.192))
        errors = [
            (center("UpperJoint") - center("StayJoint")).length,
            (center("LinkJoint") - center("RockerJoint")).length,
            (spring_end - (b - span.normalized() * 0.029)).length,
            (
                objects["ShockMount_B"].matrix_world.to_3x3() @ axis(objects["ShockMount_B"])
                + span.normalized()
            ).length
            * 0.250,
        ]
        row = {
            "frame": i + 1,
            "axle": ue(axle),
            "shock_mm": span.length * 1000,
            "closure_mm": max(errors) * 1000,
            "centers_mm": (center("HighGearOutput") - center("Freehub")).length * 1000,
        }
        if i <= 24:
            wheel = bvh(objects["RearAxle - T9"])
            row.update(
                tire_frame=len(frame.overlap(wheel)),
                tire_low_seat=len(low_seat.overlap(wheel)),
                coil_frame=len(frame.overlap(bvh(objects["Spring - Enamel"]))),
                upper_frame=len(frame.overlap(bvh(objects["Rocker - Graphite"]))),
            )
        cycle.append(row)
    scene.frame_set(1)
    return cycle


def check_paint(asset):
    """Check actual GLB bindings before Blender rebuilds its shader nodes."""
    with asset.open("rb") as file:
        magic, version, _, length, kind = struct.unpack("<4sIII4s", file.read(20))
        assert (magic, version, kind) == (b"glTF", 2, b"JSON")
        doc = json.loads(file.read(length))
        _, kind = struct.unpack("<I4s", file.read(8))
        assert kind == b"BIN\x00"
        origin = file.tell()
        mats = {m["name"]: m for m in doc["materials"]}
        paint = mats["Mottled carbon"]
        coat = paint["extensions"]["KHR_materials_clearcoat"]
        for name in ("Head badge", "S-WORKS enamel", "Specialized"):
            assert mats[name]["extensions"]["KHR_materials_clearcoat"] == coat, name
        pbr = paint["pbrMetallicRoughness"]
        textures = {}
        for channel, slot in (
            ("BaseColor", pbr["baseColorTexture"]),
            ("MetallicRoughness", pbr["metallicRoughnessTexture"]),
            ("Normal", paint["normalTexture"]),
        ):
            image = doc["images"][doc["textures"][slot["index"]]["source"]]
            view = doc["bufferViews"][image["bufferView"]]
            file.seek(origin + view.get("byteOffset", 0))
            blob = file.read(view["byteLength"])
            assert image["name"] == "Bike01-Charcoal-" + channel
            assert image["mimeType"] == "image/png" and struct.unpack(">II", blob[16:24]) == (2048, 2048)
            textures[channel] = hashlib.sha256(blob).hexdigest()
    groups = []
    for mesh in doc["meshes"]:
        for primitive in mesh["primitives"]:
            if doc["materials"][primitive["material"]] == paint:
                assert {"TEXCOORD_0", "TANGENT", "NORMAL"} <= primitive["attributes"].keys()
                groups.append(mesh["name"])
    assert len(groups) == 3
    return {"groups": groups, "clearcoat": coat, "embedded_png_sha256": textures}


def measure(scene):
    objects = scene.objects
    data = {
        "anchors": {},
        "wheels": {},
        "triangles": sum(len(o.data.polygons) for o in objects if o.type == "MESH"),
    }
    for node in objects:
        if node.type == "EMPTY":
            if node.name in ("CrankPivot", "Pedal_L", "Pedal_R", "SteerPivot"):
                node.rotation_mode = "XYZ"
            data["anchors"][node.name] = {
                "parent": node.parent.name if node.parent else None,
                "local": ue(node.location),
                "world": ue(pos(node)),
                "axis_ue": ue(axis(node), 1) if "axis_blender" in node else None,
            }
    update()
    for name, parent in [("RearAxle", "Swingarm"), ("FrontAxle", "ForkSlider")]:
        node = objects[name]
        assert node.parent.name == parent
        tire = objects[name + " - T9"]
        vertices = [tire.matrix_world @ v.co - pos(node) for v in tire.data.vertices]
        data["wheels"][name] = {
            "radius": 100 * max(math.hypot(v.y, v.z) for v in vertices),
            "width": 100 * (max(v.x for v in vertices) - min(v.x for v in vertices)),
            "floor": 100 * (min(v.z for v in vertices) + pos(node).z),
        }
    steer, slider, front, rear, bb, post, saddle, _arm = [
        objects[k]
        for k in (
            "SteerPivot",
            "ForkSlider",
            "FrontAxle",
            "RearAxle",
            "CrankPivot",
            "SeatpostAxis",
            "SaddleContact",
            "Swingarm",
        )
    ]
    data["base"] = ue(pos(front) - pos(rear))
    data["front_center"] = ue(pos(front) - pos(bb))[0]
    data["rear_center"] = ue(pos(bb) - pos(rear))[0]
    data["head_angle"] = math.degrees(math.asin(axis(steer).z))
    data["shock"] = (pos(objects["ShockMount_A"]) - pos(objects["ShockMount_B"])).length * 100
    assert abs(data["base"][0] - 126) < 0.001 and abs(data["head_angle"] - 62.5) < 0.001
    assert abs(data["shock"] - 25) < 0.001
    data["seat"] = {}
    origin = post.location.copy()
    frame = bvh(objects["Bike01 - Mottled carbon"])
    tube = objects["PostTube - Gunmetal"]
    vertices = [tube.matrix_world @ v.co - pos(post) for v in tube.data.vertices]
    along = [v.dot(axis(post)) for v in vertices]
    data["tube_mm"] = 1000 * (max(along) - min(along))
    data["tube_diameter_mm"] = 2000 * max((v - axis(post) * v.dot(axis(post))).length for v in vertices)
    for offset in (-0.042, 0.043, 0):
        post.location = axis(post) * offset + origin
        update()
        if offset < 0:
            low_seat = bvh(*meshes(post))
        data["seat"][str(round(offset * 100, 1))] = {
            "contact": ue(pos(saddle)),
            "insertion_mm": -1000 * (min(along) + offset),
            "tube_frame": len(frame.overlap(bvh(tube))),
        }
    # Crank and counter-rotated platforms over one complete revolution.
    data["pedals"] = []
    platforms = [objects["Pedal_" + side] for side in "LR"]
    contacts = [objects["PedalContact_" + side] for side in "LR"]
    for deg in range(0, 361, 10):
        angle = math.radians(deg)
        bb.rotation_euler.x = angle
        for pedal in platforms:
            pedal.rotation_euler.x = -angle
        update()
        a, b = [pos(o) - pos(bb) for o in platforms]
        assert (a + b).length < 0.00001 and abs(math.hypot(a.y, a.z) - 0.165) < 0.00001
        assert all((o.matrix_world.to_3x3() @ axis(o)).z > 0.99999 for o in contacts)
        assert abs(a.z - 0.165 * math.sin(angle)) < 0.00001
        data["pedals"].append([deg, *[ue(pos(o)) for o in contacts]])
    bb.rotation_euler.x = 0
    for pedal in platforms:
        pedal.rotation_euler.x = 0
    update()
    data["fork"] = []
    arch = bvh(*meshes(slider))
    data["slider_tire_intersections"] = len(arch.overlap(bvh(objects["FrontAxle - T9"])))
    neutral = slider.location.copy()
    for travel in (0, 0.1, 0.2):
        slider.location = neutral + axis(slider) * travel
        for deg in (-25, 0, 25):
            steer.rotation_euler = Matrix.Rotation(math.radians(deg), 3, axis(steer)).to_euler()
            update()
            wheel = bvh(objects["FrontAxle - T9"])
            upper = bvh(*meshes(steer))
            assert abs(pos(front).x) > 0.01 or deg == 0
            if deg == 0 and travel == 0.2:
                for obj in meshes(steer):
                    hits = bvh(obj).overlap(wheel)
                    if hits:
                        print(
                            obj.name, len(hits), ue(obj.matrix_world @ obj.data.polygons[hits[0][0]].center)
                        )
            data["fork"].append(
                {
                    "deg": deg,
                    "travel": travel * 100,
                    "axle": ue(pos(front)),
                    "grip": ue(pos(objects["Grip_R"])),
                    "tire_frame": len(frame.overlap(wheel)),
                    "tire_upper": len(upper.overlap(wheel)),
                }
            )
    slider.location = neutral
    steer.rotation_euler = (0, 0, 0)
    data["cycle"] = read_cycle(scene, frame, low_seat)
    data["handlebar_width"] = 200 * max(
        abs((obj.matrix_world @ v.co).x) for obj in meshes(steer) for v in obj.data.vertices
    )
    data["saddle_width"] = 200 * max(
        abs((obj.matrix_world @ v.co).x) for obj in meshes(post) for v in obj.data.vertices
    )
    data["chain_overlap"] = len(
        bvh(*meshes(objects["Chain"])).overlap(bvh(objects["Swingarm - Mottled carbon"]))
    )

    obj = objects["Spring - Enamel"]
    hits = bvh(obj).overlap(frame)
    data["coil_overlap"] = len(hits)
    if hits:
        print(
            "COIL",
            [ue(obj.matrix_world @ obj.data.polygons[i].center) for i, j in hits[:: max(1, len(hits) // 8)]],
        )
    return data


def capture(scene, out, movie):
    scene.render.engine = "BLENDER_EEVEE"
    scene.eevee.taa_render_samples = 48
    scene.render.resolution_x, scene.render.resolution_y = 3840, 2160
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.view_settings.view_transform = "AgX"
    scene.world = bpy.data.worlds.new("Softbox")
    scene.world.node_tree.nodes["Background"].inputs["Color"].default_value = (0.125, 0.13, 0.14, 1)
    target = Vector((0, 0, 0.55))
    for name, direction, energy in [
        ("Strip", (-1, 1, 2), 165),
        ("Rim", (1, -0.4, 1), 215),
        ("Front", (-1, -1, 0.3), 67),
        ("Lift", (0, 0.5, -1), 25),
    ]:
        add_light(scene, name, target, Vector(direction), 2, energy)
    lens = bpy.data.cameras.new("Detail")
    lens.type = "ORTHO"
    cam = bpy.data.objects.new("Detail", lens)
    scene.collection.objects.link(cam)
    scene.camera = cam
    views = {}
    for name, center, direction, width in [
        ("fork", (0, -0.52, 0.59), (-1, 0, 0), 0.96),
        ("fork-angle", (0, -0.52, 0.59), (-1, -0.56, 0.21), 0.97),
        ("drive", (-0.04, 0.28, 0.45), (-1, 0, 0.04), 1.1),
        ("compressed", (-0.04, 0.28, 0.45), (-1, 0, 0.04), 1.1),
        ("rim", (0, -0.63, 0.044), (-1, 0, 0.05), 0.31),
        ("downtube", (0, -0.15, 0.735), (-1, 0, 0), 0.65),
        ("cockpit", (0, -0.24, 1), (-0.32, 0.74, 0.45), 0.98),
        ("saddle", (0, 0.29, 0.84), (-1, 0.42, 0.28), 0.59),
        ("front-detail", (0, -0.29, 0.95), (0.18, -1, 0.23), 0.62),
        ("studio", (0, -0.01, 0.544), (-1, -0.58, 0.19), 2.34),
    ]:
        scene.frame_set(25 if name == "compressed" else 1)
        outward = Vector(direction).normalized()
        cam.location = Vector(center) + outward * 3
        cam.rotation_euler = (-outward).to_track_quat("-Z", "Y").to_euler()
        lens.ortho_scale = width
        scene.render.filepath = str(out / (name + ".png"))
        bpy.ops.render.render(write_still=True)
        views[name] = {"center_m": center, "direction": list(outward), "width_m": width}
    if movie:
        cam.location = Vector((-0.04, 0.28, 0.45)) + Vector((-1, 0, 0.04)).normalized() * 3
        cam.rotation_euler = Vector((1, 0, -0.04)).to_track_quat("-Z", "Y").to_euler()
        lens.ortho_scale = 1.21
        scene.eevee.taa_render_samples = 12
        scene.render.resolution_percentage = 50
        scene.render.fps = 24
        scene.frame_start, scene.frame_end = 1, 48
        scene.render.image_settings.media_type = "VIDEO"
        scene.render.image_settings.file_format = "FFMPEG"
        scene.render.ffmpeg.format = "MPEG4"
        scene.render.ffmpeg.codec = "H264"
        scene.render.ffmpeg.constant_rate_factor = "HIGH"
        scene.render.filepath = str(out / "suspension")
        bpy.ops.render.render(animation=True)
        (path,) = out.glob("suspension*.mp4")
        path.replace(out / "suspension.mp4")
    return views


if __name__ == "__main__":
    args = sys.argv[sys.argv.index("--") + 1 :]
    asset, out = [Path(arg).resolve() for arg in args[:2]]
    out.mkdir(parents=True, exist_ok=False)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=str(asset))
    update()
    scene = bpy.context.scene
    result = measure(scene)
    result["paint"] = check_paint(asset)
    errors = [key for key in ("coil_overlap", "chain_overlap", "slider_tire_intersections") if result[key]]
    for section in ("fork", "cycle"):
        for key in ("tire_frame", "tire_upper", "tire_low_seat", "coil_frame", "upper_frame"):
            if any(row.get(key, 0) for row in result[section]):
                errors.append(key)
    cycle = result["cycle"]
    if max(row["closure_mm"] for row in cycle) > 0.05:
        errors.append("joint closure")
    if abs(cycle[24]["axle"][2] - 55.6) > 0.01 or abs(cycle[-1]["axle"][2] - 35.6) > 0.01:
        errors.append("rear travel")
    if abs(cycle[24]["shock_mm"] - 175) > 0.1:
        errors.append("shock travel")
    if abs(result["tube_mm"] - 250) > 0.01 or abs(result["tube_diameter_mm"] - 30.9) > 0.01:
        errors.append("seatpost dimensions")
    if any(
        abs(row["insertion_mm"] - expected) > 0.01
        for row, expected in zip(result["seat"].values(), [160, 75, 118])
    ):
        errors.append("post insertion")
    if max(abs(row["centers_mm"] - cycle[0]["centers_mm"]) for row in cycle) > 0.01:
        errors.append("sprocket spacing")
    if any(row["tube_frame"] for row in result["seat"].values()):
        errors.append("seatpost")
    result["failed_intersection_checks"] = errors
    result["sha256"] = hashlib.sha256(asset.read_bytes()).hexdigest()
    if "--measure" not in args:
        result["views"] = capture(scene, out, "--movie" in args)
    (out / "rig.json").write_text(json.dumps(result, indent=2), encoding="utf8")
    if errors:
        raise RuntimeError(f"Bike checks failed: {errors}")
