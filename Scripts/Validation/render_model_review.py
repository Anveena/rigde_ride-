"""Render consistent, separate reference views of a GLB/glTF asset in Blender."""

import argparse
import hashlib
import json
from pathlib import Path
import sys

import bpy
from mathutils import Matrix, Vector


ORBIT_VIEWS = {
    "front": (1, 0, 0),
    "front-left": (1, -1, 0.30),
    "left": (0, -1, 0),
    "rear-left": (-1, -1, 0.30),
    "rear": (-1, 0, 0),
    "rear-right": (-1, 1, 0.30),
    "right": (0, 1, 0),
    "front-right": (1, 1, 0.30),
}
SNOW_VIEWS = {
    "top": (0, 0, 1),
    "base": (0, 0, -1),
    "left": (0, -1, 0),
    "right": (0, 1, 0),
    "nose": (1, 0, 0),
    "tail": (-1, 0, 0),
    "nose-left": (1, -1, 1),
    "nose-right": (1, 1, 1),
    "tail-left": (-1, -1, 1),
    "tail-right": (-1, 1, 1),
}
FORWARD_AXES = {"+X": (1, 0, 0), "-X": (-1, 0, 0), "+Y": (0, 1, 0), "-Y": (0, -1, 0)}
QUICK_VIEWS = {
    "rider": ("front", "right", "rear", "front-left"),
    "bike": ("left", "right", "front-right", "rear-left"),
    "snow": ("top", "base", "left", "nose-right"),
}


def parse_options():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--asset", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--preset", choices=("rider", "bike", "snow"), required=True)
    parser.add_argument("--forward", choices=FORWARD_AXES, required=True)
    parser.add_argument("--width", type=int, default=3840)
    parser.add_argument("--height", type=int, default=2160)
    coverage = parser.add_mutually_exclusive_group()
    coverage.add_argument("--quick", action="store_true", help="Render four triage views at the requested resolution.")
    coverage.add_argument("--view", action="append", help="Render only this view. Repeat for additional views.")
    parser.add_argument("--measure-node", action="append", default=[], help="Record an imported object's position and dimensions by name.")
    options = parser.parse_args(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else [])
    options.asset = options.asset.resolve()
    options.output = options.output.resolve()
    if options.asset.suffix.lower() not in (".glb", ".gltf") or not options.asset.is_file():
        parser.error("--asset must point to an existing GLB or glTF file")
    if min(options.width, options.height) < 64:
        parser.error("--width and --height must each be at least 64")
    views = SNOW_VIEWS if options.preset == "snow" else ORBIT_VIEWS
    if options.view and (unknown := set(options.view) - views.keys()):
        parser.error(f"unknown views {', '.join(sorted(unknown))}; choose from {', '.join(views)}")
    if options.quick:
        options.view = QUICK_VIEWS[options.preset]
    return options, views


def view_basis(direction, forward, right, up):
    along, across, vertical = direction
    outward = (along * forward + across * right + vertical * up).normalized()
    up_hint = -vertical * right if along == across == 0 else up
    screen_right = up_hint.cross(outward).normalized()
    screen_up = outward.cross(screen_right)
    return screen_right, screen_up, outward


def add_light(scene, name, center, offset, extent, power):
    light = bpy.data.lights.new(name, "AREA")
    light.energy = power * extent ** 2
    light.shape = "DISK"
    light.size = 1.65 * extent
    obj = bpy.data.objects.new(name, light)
    scene.collection.objects.link(obj)
    obj.location = center + 1.5 * extent * offset.normalized()
    obj.rotation_euler = (center - obj.location).to_track_quat("-Z", "Y").to_euler()


def renderable_meshes(layer_collection):
    collection = layer_collection.collection
    if layer_collection.exclude or collection.hide_render:
        return
    yield from (obj for obj in collection.objects if obj.type == "MESH" and not obj.hide_render)
    for child in layer_collection.children:
        yield from renderable_meshes(child)


def render_review(options, views):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=str(options.asset))
    scene = bpy.context.scene
    view_layer = bpy.context.view_layer
    view_layer.update()
    depsgraph = bpy.context.evaluated_depsgraph_get()
    objects = dict.fromkeys(renderable_meshes(view_layer.layer_collection))
    meshes = (obj.evaluated_get(depsgraph) for obj in objects)
    corners = [obj.matrix_world @ Vector(corner) for obj in meshes for corner in obj.bound_box]
    if not corners:
        raise ValueError("The asset contains no renderable mesh")
    low = Vector(min(point[axis] for point in corners) for axis in range(3))
    high = Vector(max(point[axis] for point in corners) for axis in range(3))
    center = (low + high) * 0.5
    extent = (high - low).length
    if extent <= 0:
        raise ValueError("The asset has empty bounds")

    forward = Vector(FORWARD_AXES[options.forward])
    up = Vector((0, 0, 1))
    right = forward.cross(up)
    bases = {name: view_basis(direction, forward, right, up) for name, direction in views.items()}
    offsets = [point - center for point in corners]
    longest = max(options.width, options.height)
    scale = 2.20 * max(
        max(abs(point.dot(screen_right)) * longest / options.width,
            abs(point.dot(screen_up)) * longest / options.height)
        for screen_right, screen_up, _ in bases.values() for point in offsets
    )

    scene.render.engine = "BLENDER_EEVEE"
    scene.eevee.taa_render_samples = 32
    scene.render.resolution_x = options.width
    scene.render.resolution_y = options.height
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGBA"
    scene.render.film_transparent = True
    scene.view_settings.view_transform = "AgX"
    scene.world = bpy.data.worlds.new("Review Studio")
    scene.world.node_tree.nodes["Background"].inputs["Color"].default_value = (0.28, 0.28, 0.28, 1)
    add_light(scene, "Key", center, forward - right + up, extent, 150)
    add_light(scene, "Fill", center, forward + right + up * 0.6, extent, 100)
    add_light(scene, "Rim", center, -forward - right + up, extent, 115)
    add_light(scene, "Low fill", center, -forward + right - up, extent, 90)

    lens = bpy.data.cameras.new("Review Camera")
    lens.type = "ORTHO"
    lens.ortho_scale = scale
    lens.clip_start = extent * 0.01
    lens.clip_end = extent * 10
    camera = bpy.data.objects.new("Review Camera", lens)
    scene.collection.objects.link(camera)
    scene.camera = camera

    measurements = {}
    for name in dict.fromkeys(options.measure_node):
        obj = scene.objects.get(name)
        if obj is None:
            raise ValueError(f"Imported object not found: {name}")
        obj = obj.evaluated_get(depsgraph)
        measurements[name] = {
            "parent": obj.parent.name if obj.parent else None,
            "position_m": list(obj.matrix_world.translation),
            "dimensions_m": list(obj.dimensions),
        }

    options.output.mkdir(parents=True, exist_ok=False)
    rendered = {}
    for name in dict.fromkeys(options.view or views):
        screen_right, screen_up, outward = bases[name]
        camera.location = center + outward * (extent * 2.0)
        camera.rotation_euler = Matrix((screen_right, screen_up, outward)).transposed().to_euler()
        scene.render.filepath = str(options.output / f"{name}.png")
        bpy.ops.render.render(write_still=True)
        rendered[name] = list(outward)

    manifest = {
        "asset": str(options.asset), "blender": bpy.app.version_string, "preset": options.preset,
        "source_sha256": hashlib.sha256(options.asset.read_bytes()).hexdigest(),
        "capture_set": "quick" if options.quick else "requested" if options.view else "full",
        "bounds_m": {"min": list(low), "max": list(high)}, "measured_nodes": measurements,
        "forward_in_blender": options.forward, "dimensions_px": [options.width, options.height],
        "projection": "orthographic", "orthographic_scale": scale, "center_in_blender": list(center),
        "view_transform": scene.view_settings.view_transform, "camera_directions": rendered,
    }
    (options.output / "render.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    render_review(*parse_options())
