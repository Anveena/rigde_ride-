"""Render matching bike colour plates from QA camera records, preserving the originals.

Blender -b -P Scripts/Validation/render_bike_color.py -- [Bike04 ...]
Without IDs the script reads the entire local BikeSeries gallery.
"""

import hashlib
import json
import sys
from pathlib import Path

import bpy
from mathutils import Vector

ROOT = Path(__file__).resolve().parents[2]
REPORTS = ROOT / "Saved/Reports/Assets"

# Position in metres, emitting dimensions in metres, and power in watts.
# The bike is centred on the axle midpoint in plan, front wheel towards -Y.
STRIPS = (
    ((-1.6, 0.75, 2.2), (2.35, 0.48), 110),
    ((-1.25, -1.65, 1.05), (0.35, 1.85), 64),
    ((0.7, 1.45, 1.3), (0.42, 1.8), 97),
    ((1.3, -0.7, 2.25), (2.75, 0.4), 155),
    ((-0.7, 0.1, 2.75), (3.1, 0.75), 85),
)


def render_color(scene, report, meta, measurements, previous=False):
    """Use the already imported assembly. Run after all geometry captures."""
    if meta["forward_in_blender"] != "-Y" or meta["preset"] != "bike":
        raise ValueError(f"Unexpected bike coordinates in {report}")
    output = report / "Color"
    output.mkdir(exist_ok=True)
    for obj in scene.objects:
        if obj.type == "LIGHT":
            obj.hide_render = True
    scene.world = bpy.data.worlds.new("Bike colour")
    background = scene.world.node_tree.nodes["Background"]
    background.inputs["Color"].default_value = (0.075, 0.075, 0.075, 1)
    for pos, dims, power in STRIPS:
        light = bpy.data.lights.new("Strip", "AREA")
        light.shape = "RECTANGLE"
        light.size, light.size_y = dims
        light.energy = power
        obj = bpy.data.objects.new(light.name, light)
        scene.collection.objects.link(obj)
        obj.location = pos
        direction = Vector((0, 0, 0.55)) - obj.location
        obj.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()

    scene.render.engine = "BLENDER_EEVEE"
    scene.eevee.taa_render_samples = 24
    scene.render.film_transparent = True
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGBA"
    scene.render.resolution_percentage = 100
    width, height = meta["dimensions_px"]
    scene.render.resolution_x = 1920
    scene.render.resolution_y = round(1920 * height / width)
    color = scene.view_settings
    color.view_transform = "AgX"
    color.look = "AgX - Medium High Contrast"
    color.exposure = -0.45
    views = {
        k: [meta["center_in_blender"], direction, meta["orthographic_scale"]]
        for k, direction in meta["camera_directions"].items()
        if not previous or k == "right"
    }
    views.update(measurements.get("detail_views", {}))
    camera = scene.camera
    camera.data.type = "ORTHO"
    for key, (center, axis, scale) in views.items():
        direction = Vector(axis).normalized()
        camera.data.ortho_scale = scale
        camera.location = Vector(center) + 3 * direction
        camera.rotation_euler = (-direction).to_track_quat("-Z", "Y").to_euler()
        scene.render.filepath = str(output / (key + ".png"))
        bpy.ops.render.render(write_still=True)
    record = {
        "source_sha256": meta["source_sha256"],
        "blender": bpy.app.version_string,
        "engine": scene.render.engine,
        "dimensions_px": [scene.render.resolution_x, scene.render.resolution_y],
        "view_transform": color.view_transform,
        "look": color.look,
        "exposure": color.exposure,
        "world_rgba": list(background.inputs["Color"].default_value),
        "lights": STRIPS,
        "views": views,
    }
    (output / "render.json").write_text(json.dumps(record, indent=2), encoding="utf-8")


def render_gallery(ids):
    entries = json.loads((REPORTS / "BikeSeries/index.json").read_bytes())
    by_id = {row["id"]: row for row in entries}
    for name in ids or by_id:
        row = by_id[name]
        for key in ("report", "previous"):
            if not row.get(key):
                continue
            report = REPORTS / name / row[key]
            previous = key == "previous"
            folder = (
                report if previous else ROOT / "Assets/Vehicles/Bikes" / name / "Export"
            )
            asset = folder / (name + ".glb")
            meta = json.loads((report / "render.json").read_bytes())
            measures = json.loads((report / "measurements.json").read_bytes())
            if hashlib.sha256(asset.read_bytes()).hexdigest() != meta["source_sha256"]:
                raise ValueError(f"GLB changed since QA, recapture {report} first")
            bpy.ops.wm.read_factory_settings(use_empty=True)
            bpy.ops.import_scene.gltf(filepath=str(asset))
            scene = bpy.context.scene
            scene.camera = bpy.data.objects.new(
                "Colour camera", bpy.data.cameras.new("Colour camera")
            )
            scene.collection.objects.link(scene.camera)
            render_color(scene, report, meta, measures, previous)
            print("COLOR", name, key, flush=True)


if __name__ == "__main__":
    render_gallery(sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else [])
