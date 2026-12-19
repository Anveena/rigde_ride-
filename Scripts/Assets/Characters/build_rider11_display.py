"""Rebuild the promoter's selection mesh, material detail and two in-place actions."""

import argparse
import math
from pathlib import Path
import sys

import bpy
import numpy as np
from mathutils import Quaternion, Vector

SOURCE = Path(__file__).resolve().parents[3] / "Assets/Characters/Rider11/Source"
sys.path.insert(0, str(Path(__file__).resolve().parent))
import rider11 as draft


def refine_surfaces():
    original_material = draft.create_material
    original_relief = draft.sculpt_offset
    original_paint_eye = draft.paint_eyeball

    def material(name, color, roughness, **details):
        if name == "暖中性色皮肤":
            color = (.255, .124, .082)
            roughness = .56
            details["skin"] = .048
        if name == "眼白自然象牙色":
            color = (.24, .214, .19)
            roughness = .34
        if name == "暂定唇色":
            color = (.277, .120, .101)
            roughness = .56
        if name.startswith(("自然黑短发", "发束温和")):
            roughness = .62
        if name == "深炭色连帽外套":
            color = (.0125, .012, .011)
        if name == "黑色无标打底":
            color = (.006, .006, .0056)
        return original_material(name, color, roughness, **details)

    def sculpt(x, z):
        swell = draft.swell
        profile = .89 * original_relief(x, z)
        profile += .0034 * swell(x, z, .041, 1.606, .017, .006)
        profile += .0031 * swell(x, z, -.045, 1.606, .017, .006)
        profile -= .0052 * swell(x, z, .050, 1.572, .027, .023)
        profile -= .0041 * swell(x, z, -.049, 1.571, .027, .021)
        profile -= .0041 * swell(x, z, 0, 1.505, .027, .012)
        return profile

    def sculpt_fabric(name, stations, mat, root, folds=0.0, sides=64):
        def position(z, turn):
            cx, cy, rx, ry = draft.interpolate(stations, z)
            angle = math.tau * turn
            tension = .28 * math.sin(3 * angle + z * 13) + .28 * math.cos(z * 33 + math.sin(angle) * 2)
            if "裤腿" in name:
                tension += math.exp(-((z - .15) / .14) ** 2) * math.cos(z * 117 + angle * 1.6) * .60
                tension += math.exp(-((z - .41) / .094) ** 2) * math.cos(z * 89 - angle * 1.8) * .36
            if "袖身" in name:
                tension += math.exp(-((z - .81) / .08) ** 2) * math.cos(z * 105 - angle * 2) * .74
                tension += math.exp(-((z - 1.055) / .1) ** 2) * math.cos(z * 81 + angle * 2) * .45
            radius = 1 + folds * tension
            return cx + rx * radius * math.sin(angle), cy - ry * radius * math.cos(angle), z

        span = stations[-1][0] - stations[0][0]
        return draft.loft(name, stations[0][0], stations[-1][0], position, mat, root,
                          steps=max(18, min(72, round(span * 112))), sides=max(sides, 28))

    def paint_eye(obj, middle, zmid, length, side, sclera):
        original_paint_eye(obj, middle, zmid, length, side, sclera)
        mat = obj.data.materials[0]
        tex = next(node for node in mat.node_tree.nodes if node.type == "TEX_IMAGE")
        width, height = 1024, 256
        image = bpy.data.images.new(f"Rider11 Iris {side}", width=width, height=height, alpha=False)
        x, z = np.meshgrid(np.linspace(-length, length, width), np.linspace(-.006, .006, height))
        dx, dz = x - .00028 * side, z - .00045
        radius = np.hypot(dx, dz)
        theta = np.arctan2(dz, dx)
        iris = np.clip((.00665 - radius) / .00035, 0, 1)
        pupil = np.clip((.00334 - radius) / .00037, 0, 1)
        pigment = np.exp(-((radius - .0045) / .0017) ** 2) * (.8 + .12 * np.cos(theta * 61 + radius * 1247))
        eyelid = np.clip(.82 - .37 * np.abs(z / .005) ** 1.3 - .22 * np.abs(x / length) ** 3, .28, 1)
        cols = []
        for base, color, highlight in zip((.278, .213, .182), (.0065, .0042, .0029), (.031, .018, .009)):
            white = base * eyelid
            brown = (color + highlight * pigment) * (1 - pupil) + .0018 * pupil
            cols.append((white * (1 - iris) + brown * iris) ** (1 / 2.2))
        image.pixels.foreach_set(np.ascontiguousarray(np.stack([*cols, np.ones_like(x)], axis=-1), dtype=np.float32).ravel())
        image.update()
        image.pack()
        tex.image = image
        shader = next(node for node in mat.node_tree.nodes if node.type == "BSDF_PRINCIPLED")
        shader.inputs["Roughness"].default_value = .39
        shader.inputs["Specular IOR Level"].default_value = .31

    draft.create_material = material
    draft.sculpt_offset = sculpt
    draft.round_cloth = sculpt_fabric
    draft.paint_eyeball = paint_eye
    draft.HEAD = tuple((z, width * (1 + .035 * math.exp(-((z - 1.577) / .04) ** 2)), front, back)
                       for z, width, front, back in draft.HEAD)


def finish_garments(root):
    collar_parts = [obj for obj in root.children if obj.name.startswith("落于领后的连帽折叠")]
    mat = collar_parts[0].data.materials[0]
    for obj in collar_parts:
        bpy.data.objects.remove(obj, do_unlink=True)
    rows, columns = 36, 72
    controls = []
    faces = []
    for row in range(rows + 1):
        r = row / rows
        for column in range(columns + 1):
            turn = .26 + (math.tau - .52) * column / columns
            weight = math.sin(math.pi * column / columns) ** 2
            radius = .068 + (.058 + .041 * weight) * r - .010 * math.sin(r * math.pi)
            x = math.sin(turn) * radius
            y = .034 - math.cos(turn) * radius + .067 * weight * r
            z = 1.442 - .215 * r * weight + .026 * math.sin(math.pi * r) * weight
            controls.append((x, y, z))
            if row and column:
                end = len(controls) - 1
                faces.append((end - columns - 2, end - columns - 1, end, end - 1))
    hood = draft.make_mesh("落于背上的连帽布料", controls, faces, mat, root)
    hood.modifiers.new("帽布厚度", "SOLIDIFY").thickness = .0031
    edge = [(*xyz, 1.0) for xyz in controls[-columns-1:]]
    draft.add_curves("连帽包边", [edge], mat, root, radius=.0034)

    trousers = [obj for obj in root.children if obj.name.startswith(("暂定裤腰", "暂定深色直筒裤腿"))]
    bpy.ops.object.select_all(action="DESELECT")
    for obj in trousers:
        obj.select_set(True)
    bpy.context.view_layer.objects.active = trousers[0]
    bpy.ops.object.join()
    joined = bpy.context.object
    joined.name = "深色连体直筒裤腿"
    joined.data.remesh_voxel_size = .0045
    bpy.ops.object.voxel_remesh()
    for polygon in joined.data.polygons:
        polygon.use_smooth = True
    smooth = joined.modifiers.new("清理裤裆拼接", "SMOOTH")
    smooth.factor = 1.0
    smooth.iterations = 5
    bpy.ops.object.modifier_apply(modifier=smooth.name)


def add_zipper(root):
    image = bpy.data.images.load(str(SOURCE / "ZipperTape.png"), check_existing=True)
    image.pack()
    mat = draft.create_material("Recessed zipper tape", (.025, .024, .020), .82)
    tree = mat.node_tree
    shader = next(node for node in tree.nodes if node.type == "BSDF_PRINCIPLED")
    atlas = tree.nodes.new("ShaderNodeTexImage")
    atlas.image = image
    atlas.extension = "CLIP"
    tree.links.new(atlas.outputs["Color"], shader.inputs["Base Color"])
    tracks = next(obj for obj in root.children if obj.name.startswith("开合襟边厚缝"))
    for index, side in ((0, 1), (2, -1)):
        points = []
        faces = []
        for i, point in enumerate(tracks.data.splines[index].points):
            x, y, z, _ = point.co
            points.extend([(x - side * .002, y - .0007, z), (x + side * .006, y + .0001, z)])
            if i:
                faces.append((2 * i - 2, 2 * i - 1, 2 * i + 1, 2 * i))
        strip = draft.make_mesh(f"Zipper tape {side}", points, faces, mat, root)
        uv = strip.data.uv_layers.new(name="UVMap")
        for loop in strip.data.loops:
            row, column = divmod(loop.vertex_index, 2)
            # Crop the transparent borders of the vector raster on the geometry.
            uv.data[loop.index].uv = (.125 + .75 * column, row / (len(points) // 2 - 1))


def generate_fabric_normal():
    """Periodic fine diagonal weave, baked as a glTF normal map."""
    size = 1024
    yy, xx = np.mgrid[0:size, 0:size].astype(np.float32) * (math.tau / size)
    warp = 43 * xx + 3 * yy + .14 * np.sin(9 * yy)
    weft = 38 * yy - 2 * xx + .13 * np.sin(7 * xx)
    height = .38 * np.sin(warp) + .32 * np.sin(weft) + .16 * np.cos(warp + weft)
    dx = (np.roll(height, -1, axis=1) - np.roll(height, 1, axis=1)) * .33
    dy = (np.roll(height, -1, axis=0) - np.roll(height, 1, axis=0)) * .33
    normal = np.sqrt(dx * dx + dy * dy + 1)
    rgba = np.stack((.5 - .5 * dx / normal, .5 - .5 * dy / normal,
                     .5 + .5 / normal, np.ones_like(dx)), axis=-1)
    image = bpy.data.images.new("Rider11 woven textile normal", width=size, height=size, alpha=False)
    image.colorspace_settings.name = "Non-Color"
    image.pixels.foreach_set(np.ascontiguousarray(rgba, dtype=np.float32).ravel())
    image.update()
    image.pack()
    return image


def add_fabric_materials(root):
    normal_map = generate_fabric_normal()
    mats = set()
    for obj in root.children:
        if obj.type != "MESH" or not any(token in obj.name for token in ("打底", "敞开式", "袖身", "束口", "裤")):
            continue
        low = Vector(tuple(min(v.co[axis] for v in obj.data.vertices) for axis in range(3)))
        high = Vector(tuple(max(v.co[axis] for v in obj.data.vertices) for axis in range(3)))
        center = (low + high) * .5
        uv = obj.data.uv_layers.new(name="UVMap")
        for polygon in obj.data.polygons:
            coordinates = []
            for i in polygon.loop_indices:
                x, y, z = obj.data.vertices[obj.data.loops[i].vertex_index].co
                u = (math.atan2(x - center.x, -(y - center.y)) / math.tau) % 1
                coordinates.append((i, u, z))
            seam = max(p[1] for p in coordinates) - min(p[1] for p in coordinates) > .5
            for i, u, z in coordinates:
                u += int(seam and u < .5)
                uv.data[i].uv = (u * 16, z * 11)
        mats.update(obj.data.materials)
    for mat in mats:
        tree = mat.node_tree
        shader = next(node for node in tree.nodes if node.type == "BSDF_PRINCIPLED")
        image = tree.nodes.new("ShaderNodeTexImage")
        image.image = normal_map
        normal = tree.nodes.new("ShaderNodeNormalMap")
        normal.inputs["Strength"].default_value = .52
        tree.links.new(image.outputs["Color"], normal.inputs["Color"])
        tree.links.new(normal.outputs["Normal"], shader.inputs["Normal"])


def create_rig(root):
    bones = bpy.data.armatures.new("Rider11Skeleton")
    rig = bpy.data.objects.new("Rider11Display", bones)
    bpy.context.collection.objects.link(rig)
    rig.parent = root
    rig.show_in_front = True
    bpy.context.view_layer.objects.active = rig
    bpy.ops.object.mode_set(mode="EDIT")

    def add(name, head, tail, parent=None):
        bone = bones.edit_bones.new(name)
        bone.head = head
        bone.tail = tail
        if parent:
            bone.parent = bones.edit_bones[parent]
        return bone

    add("root", (0, 0, 0), (0, 0, .15)).use_deform = False
    add("pelvis", (0, .034, .86), (0, .028, 1.00), "root")
    add("spine_01", (0, .028, 1.00), (0, .026, 1.16), "pelvis")
    add("spine_02", (0, .026, 1.16), (0, .024, 1.405), "spine_01")
    add("neck_01", (0, .024, 1.405), (0, .025, 1.498), "spine_02")
    add("head", (0, .025, 1.498), (0, .026, 1.715), "neck_01")
    for suffix, side in (("_l", 1), ("_r", -1)):
        shoulder = (side * .208, .025, 1.348)
        elbow = (side * .269, .035, 1.048)
        wrist = (side * .282, -.022, .799)
        hand = (side * .281, -.052, .696)
        hip = (side * .088, .038, .80)
        knee = (side * .108, .024, .455)
        ankle = (side * .127, .037, .083)
        toe = (side * .127, -.125, .031)
        add("clavicle" + suffix, (side * .033, .024, 1.38), shoulder, "spine_02")
        add("upperarm" + suffix, shoulder, elbow, "clavicle" + suffix)
        add("lowerarm" + suffix, elbow, wrist, "upperarm" + suffix)
        add("hand" + suffix, wrist, hand, "lowerarm" + suffix)
        add("thigh" + suffix, hip, knee, "pelvis")
        add("calf" + suffix, knee, ankle, "thigh" + suffix)
        add("foot" + suffix, ankle, toe, "calf" + suffix)
    bpy.ops.object.mode_set(mode="OBJECT")
    return rig


def split_weight(z, centers):
    if z <= centers[0][0]:
        return ((centers[0][1], 1.0), )
    for (low, below), (high, above) in zip(centers, centers[1:]):
        if z < high:
            t = (z - low) / (high - low)
            t = t * t * (3 - 2 * t)
            return ((below, 1 - t), (above, t))
    return ((centers[-1][1], 1.0), )


def weight_for(part, position):
    x, _, z = position
    side = "_l" if x >= 0 else "_r"
    if any(token in part for token in ("头脸", "睑", "鼻孔", "嘴唇", "唇线", "耳", "眉", "发", "眼")):
        return (("head", 1.0), )
    if any(token in part for token in ("垂手", "指尖", "拇指")):
        return (("hand" + side, 1.0), )
    if any(token in part for token in ("袖身", "束口")):
        return split_weight(z, ((.77, "hand" + side), (.83, "lowerarm" + side), (.99, "lowerarm" + side),
                                (1.11, "upperarm" + side), (1.32, "upperarm" + side), (1.39, "clavicle" + side)))
    if "鞋" in part:
        return (("foot" + side, 1.0), )
    if "裤腿" in part:
        return split_weight(z, ((.07, "foot" + side), (.15, "calf" + side), (.39, "calf" + side),
                                (.53, "thigh" + side), (.72, "thigh" + side), (.81, "pelvis")))
    if "颈部" in part:
        return split_weight(z, ((1.375, "spine_02"), (1.426, "neck_01"), (1.49, "neck_01"), (1.515, "head")))
    return split_weight(z, ((.87, "pelvis"), (1.04, "spine_01"), (1.29, "spine_02"), (1.46, "spine_02")))


def bind(root, rig):
    curves = [obj for obj in root.children if obj.type == "CURVE"]
    bpy.ops.object.select_all(action="DESELECT")
    for obj in curves:
        obj.select_set(True)
    bpy.context.view_layer.objects.active = curves[-1]
    bpy.ops.object.convert(target="MESH")
    for obj in root.children[:]:
        if obj.type != "MESH":
            continue
        groups = {}
        for vertex in obj.data.vertices:
            for name, weight in weight_for(obj.name, vertex.co):
                if weight > 0:
                    if name not in groups:
                        groups[name] = obj.vertex_groups.new(name=name)
                    groups[name].add([vertex.index], weight, "REPLACE")
        obj.parent = rig
        deform = obj.modifiers.new("Rider11 skinning", "ARMATURE")
        deform.object = rig
        deform.use_deform_preserve_volume = True


def animate(rig):
    scene = bpy.context.scene
    scene.render.fps = 30
    rig.animation_data_create()
    settings = (("Rider11Idle", 121), ("Rider11IdleAccent", 81))
    for action_name, samples in settings:
        action = bpy.data.actions.new(action_name)
        action.use_fake_user = True
        rig.animation_data.action = action
        scene.frame_end = samples
        for frame in range(1, samples + 1, 2):
            phase = (frame - 1) / (samples - 1)
            breath = math.sin(phase * math.tau)
            glance = math.sin(phase * math.pi) ** 4 if action_name.endswith("Accent") else 0

            def ang(name, axis, degrees):
                bone = rig.pose.bones[name]
                frame_axis = bone.bone.matrix_local.to_3x3().transposed() @ Vector(axis)
                bone.rotation_mode = "QUATERNION"
                bone.rotation_quaternion = Quaternion(frame_axis, math.radians(degrees))
                bone.keyframe_insert(data_path="rotation_quaternion", frame=frame, group=name)

            ang("spine_01", (0, 1, 0), -2.7 + .48 * breath + .68 * glance)
            ang("spine_02", (0, 0, 1), 2.7 + .49 * breath + 4.2 * glance)
            ang("neck_01", (1, 0, 0), -1.8 + .51 * breath + 2.5 * glance)
            ang("head", (0, 0, 1), -2.1 - .45 * breath + 20 * glance)
            ang("upperarm_l", (0, 1, 0), -2.0 + .41 * breath)
            ang("upperarm_r", (0, 1, 0), 4.6 - .37 * breath - .8 * glance)
            ang("lowerarm_l", (1, 0, 0), -4.0 + .38 * breath)
            ang("lowerarm_r", (1, 0, 0), -9.5 + .38 * breath - 3 * glance)
            ang("hand_l", (0, 0, 1), -6.5)
            ang("hand_r", (0, 0, 1), 10.0 - 3 * glance)
            ang("foot_l", (0, 0, 1), 6.8)
            ang("foot_r", (0, 0, 1), -10.5)
        if action_name == "Rider11Idle":
            idle = action
    rig.animation_data.action = idle
    scene.frame_end = 121
    scene.frame_set(1)


def render(scene, dest, name, camera, size):
    scene.camera = camera
    scene.render.resolution_x, scene.render.resolution_y = size
    scene.render.image_settings.file_format = "PNG"
    scene.render.filepath = str(dest / name)
    bpy.ops.render.render(write_still=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--render", action="store_true")
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1:])
    dest = args.out.resolve()
    dest.mkdir(parents=True, exist_ok=True)
    refine_surfaces()
    root = draft.create_rider()
    root["review"] = "Rider11 display v2. Single front likeness reference. Posed, weighted and with two actions."
    finish_garments(root)
    add_zipper(root)
    add_fabric_materials(root)
    rig = create_rig(root)
    bind(root, rig)
    animate(rig)

    # Preserve separate themes and expanded static shot layout in Blender. Export action names as asset hints.
    scene = draft.enable_review_scene()
    scene.render.engine = "BLENDER_EEVEE"
    portrait = scene.camera
    side = draft.camera(scene, "Head · three quarter", (.73, -1.42, 1.63), (0, 0, 1.50), 102)
    body = bpy.data.objects["三分之四身形评审"]
    bpy.context.preferences.filepaths.save_version = 0
    bpy.ops.wm.save_as_mainfile(filepath=str(dest / "Rider11Display.blend"))

    bpy.ops.object.select_all(action="DESELECT")
    for obj in [root, rig, *rig.children]:
        obj.select_set(True)
    bpy.context.view_layer.objects.active = rig
    bpy.ops.export_scene.gltf(filepath=str(dest / "Rider11Display.glb"), export_format="GLB", use_selection=True,
                              export_animation_mode="ACTIONS", export_anim_single_armature=True,
                              export_force_sampling=True, export_extras=True)
    bpy.ops.export_scene.fbx(filepath=str(dest / "Rider11Display.fbx"), use_selection=True, add_leaf_bones=False,
                             object_types={"MESH", "ARMATURE"}, bake_anim=True, bake_anim_use_all_actions=True,
                             bake_anim_use_nla_strips=False, bake_anim_simplify_factor=0.0,
                             axis_forward="-Y", axis_up="Z", apply_unit_scale=True)
    if args.render:
        render(scene, dest, "Rider11-Front.png", portrait, (1440, 1620))
        render(scene, dest, "Rider11-FaceThreeQuarter.png", side, (1440, 1620))
        render(scene, dest, "Rider11-Body.png", body, (1480, 1740))


if __name__ == "__main__":
    main()
