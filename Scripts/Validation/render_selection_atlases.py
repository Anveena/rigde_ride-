"""Bake one 24-angle turntable atlas per static model with Blender."""

from math import cos, radians, sin, tau
from pathlib import Path
from tempfile import TemporaryDirectory

import bpy
import numpy as np
from mathutils import Vector


GAME = Path(__file__).resolve().parents[2]
ASSETS = ("Rider01", "Rider11", "Bike01", "Bike02")
WIDTH, HEIGHT = 640, 400
COLUMNS, ROWS = 6, 4


def add_light(name, center, relative_position, power, color, size):
    light = bpy.data.lights.new(name, "AREA")
    light.energy = power
    light.color = color
    light.shape = "DISK"
    light.size = size
    obj = bpy.data.objects.new(name, light)
    bpy.context.collection.objects.link(obj)
    obj.location = center + Vector(relative_position)
    obj.rotation_euler = (center - obj.location).to_track_quat("-Z", "Y").to_euler()


def render_asset(asset, output, temp):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    category = "Characters" if asset.startswith("Rider") else "Vehicles/Bikes"
    source = GAME / "Assets" / category / asset / "Export" / f"{asset}.glb"
    bpy.ops.import_scene.gltf(filepath=str(source))
    bpy.context.view_layer.update()
    corners = [obj.matrix_world @ Vector(corner) for obj in bpy.context.scene.objects
               if obj.type == "MESH" for corner in obj.bound_box]
    low = Vector(min(p[axis] for p in corners) for axis in range(3))
    high = Vector(max(p[axis] for p in corners) for axis in range(3))
    center = (low + high) / 2
    size = high - low

    scene = bpy.context.scene
    scene.render.engine = "BLENDER_EEVEE"
    scene.eevee.taa_render_samples = 8
    scene.render.resolution_x = WIDTH
    scene.render.resolution_y = HEIGHT
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGBA"
    scene.render.film_transparent = True
    scene.view_settings.view_transform = "AgX"
    scene.world = bpy.data.worlds.new("Studio")
    scene.world.use_nodes = True
    scene.world.node_tree.nodes.get("Background").inputs["Strength"].default_value = .35
    add_light("Softbox", center, (-2.0, -1.7, 2.6), 850, (1.0, .91, .80), 2.8)
    add_light("Fill", center, (2.0, -1.2, 1.55), 540, (.75, .87, 1.0), 2.4)
    add_light("Rim", center, (0.3, 1.8, 1.85), 680, (1.0, .95, .90), 2.0)

    camera = bpy.data.cameras.new("Turntable")
    camera.type = "ORTHO"
    camera.ortho_scale = 1.22 * max((size.x**2 + size.y**2)**.5, size.z * WIDTH / HEIGHT)
    obj = bpy.data.objects.new("Turntable", camera)
    bpy.context.collection.objects.link(obj)
    scene.camera = obj
    atlas = np.empty((ROWS * HEIGHT, COLUMNS * WIDTH, 4), np.float32)
    frame = temp / "turntable.png"
    for i in range(COLUMNS * ROWS):
        angle = radians(-145) + i * tau / (COLUMNS * ROWS)
        obj.location = center + Vector((4 * cos(angle), 4 * sin(angle), .9))
        obj.rotation_euler = (center - obj.location).to_track_quat("-Z", "Y").to_euler()
        scene.render.filepath = str(frame)
        bpy.ops.render.render(write_still=True)
        image = bpy.data.images.load(str(frame), check_existing=False)
        pixels = np.empty(WIDTH * HEIGHT * 4, dtype=np.float32)
        image.pixels.foreach_get(pixels)
        bpy.data.images.remove(image)
        row, column = ROWS - 1 - i // COLUMNS, i % COLUMNS
        atlas[row * HEIGHT:(row + 1) * HEIGHT, column * WIDTH:(column + 1) * WIDTH, :] = pixels.reshape(HEIGHT, WIDTH, 4)

    image = bpy.data.images.new(asset + "Turntable", COLUMNS * WIDTH, ROWS * HEIGHT, alpha=True)
    image.pixels.foreach_set(atlas.ravel())
    image.file_format = "PNG"
    image.filepath_raw = str(output / f"{asset}Turntable.png")
    image.save()


if __name__ == "__main__":
    output = GAME / "Saved" / "SelectionAtlases"
    output.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory() as temp:
        for asset in ASSETS:
            render_asset(asset, output, Path(temp))
