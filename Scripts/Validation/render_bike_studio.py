"""Supplement the matched orthographic QA plates with an oblique strip-light studio."""

import sys
from pathlib import Path

import bpy
from mathutils import Vector


def studio(asset, dest):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=str(asset))
    scene = bpy.context.scene
    scene.frame_set(1)
    scene.render.engine = "CYCLES"
    prefs = bpy.context.preferences.addons["cycles"].preferences
    if "OPTIX" in {e[0] for e in prefs.get_device_types(bpy.context)}:
        prefs.compute_device_type = "OPTIX"
        prefs.refresh_devices()
        for device in prefs.devices:
            device.use = device.type == "OPTIX"
        if any(d.use for d in prefs.devices):
            scene.cycles.device = "GPU"
    scene.cycles.samples = 12
    scene.cycles.use_denoising = True
    scene.cycles.max_bounces = 5
    scene.render.resolution_x, scene.render.resolution_y = 2400, 1440
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.view_settings.view_transform = "AgX"
    scene.view_settings.look = "AgX - Medium High Contrast"
    scene.world = bpy.data.worlds.new("Studio")
    scene.world.node_tree.nodes["Background"].inputs["Color"].default_value = (
        0.14,
        0.155,
        0.17,
        1,
    )
    scene.world.node_tree.nodes["Background"].inputs["Strength"].default_value = 0.34

    def aim(obj, pos, target):
        obj.location = pos
        obj.rotation_euler = (
            (Vector(target) - Vector(pos)).to_track_quat("-Z", "Y").to_euler()
        )

    def strip(pos, dims, power, color, target=(0, 0, 0.54)):
        light = bpy.data.lights.new("Softbox", "AREA")
        light.shape = "RECTANGLE"
        light.size, light.size_y = dims
        light.energy, light.color = power, color
        obj = bpy.data.objects.new(light.name, light)
        scene.collection.objects.link(obj)
        aim(obj, pos, target)

    strip((-1.6, 0.75, 2.2), (2.35, 0.48), 110, (1, 0.97, 0.93))
    strip((-1.25, -1.65, 1.05), (0.24, 1.85), 64, (0.86, 0.92, 1))
    strip((0.7, 1.45, 1.3), (0.42, 1.8), 97, (1, 0.98, 0.96))
    strip((1.3, -0.7, 2.25), (2.75, 0.4), 155, (0.94, 0.97, 1))
    strip((-0.7, 0.1, 2.75), (3.1, 0.75), 85, (1, 1, 1))
    bpy.ops.mesh.primitive_plane_add(size=120, location=(0, 0, -0.00015))
    ground = bpy.context.object
    material = bpy.data.materials.new("Clay floor")
    material.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (
        0.22,
        0.235,
        0.25,
        1,
    )
    material.node_tree.nodes["Principled BSDF"].inputs["Roughness"].default_value = 0.57
    ground.data.materials.append(material)
    lens = bpy.data.cameras.new("Studio")
    lens.lens = 80
    scene.camera = bpy.data.objects.new("Studio", lens)
    scene.collection.objects.link(scene.camera)
    aim(scene.camera, (-4.21, -2.35, 1.33), (0, 0, 0.555))
    dest.parent.mkdir(parents=True, exist_ok=True)
    scene.render.filepath = str(dest)
    bpy.ops.render.render(write_still=True)


if __name__ == "__main__":
    for name in sys.argv[sys.argv.index("--") + 1 :]:
        directory = Path("Assets/Vehicles/Bikes").resolve() / name
        studio(directory / "Export" / (name + ".glb"), directory / "Review/Studio.png")
