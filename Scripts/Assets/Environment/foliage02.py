"""Generate one alpine fescue tussock with Blender 5.3.

Run Blender in background mode with this script and pass -- --output <file.glb>.
Geometry is in meters with the pivot at the center of the basal crown.
"""

import argparse
import math
import random
import sys
from pathlib import Path

import bpy
from mathutils import Vector


SOURCE_PATH = Path(__file__).resolve()
DEFAULT_OUTPUT = Path(__file__).resolve().parents[3] / "Assets/Environment/Vegetation/Foliage02/Export/Foliage02.glb"
UP = Vector((0.0, 0.0, 1.0))


class TussockMesh:
    def __init__(self):
        self.vertices = []
        self.colors = []
        self.faces = []

    def add_vertex(self, position, color):
        index = len(self.vertices)
        self.vertices.append(tuple(position))
        self.colors.append((*color, 1.0))
        return index

    def bridge(self, first, second, closed=False):
        count = len(first) if closed else len(first) - 1
        for index in range(count):
            next_index = (index + 1) % len(first)
            self.faces.append((first[index], first[next_index], second[next_index], second[index]))

    def make_object(self):
        mesh = bpy.data.meshes.new("Alpine fescue leaf and seed head geometry")
        mesh.from_pydata(self.vertices, [], self.faces)
        mesh.update()
        color_layer = mesh.color_attributes.new(name="Foliage Tint", type="BYTE_COLOR", domain="POINT")
        for point, color in zip(color_layer.data, self.colors):
            point.color = color

        material = bpy.data.materials.new("Alpine fescue | leaves and seed heads")
        material.use_nodes = True
        material.use_backface_culling = False
        material.diffuse_color = (0.15, 0.205, 0.063, 1.0)
        shader = material.node_tree.nodes.get("Principled BSDF")
        shader.inputs["Base Color"].default_value = material.diffuse_color
        shader.inputs["Roughness"].default_value = 0.82
        shader.inputs["Specular IOR Level"].default_value = 0.28
        tint = material.node_tree.nodes.new("ShaderNodeVertexColor")
        tint.layer_name = color_layer.name
        material.node_tree.links.new(tint.outputs["Color"], shader.inputs["Base Color"])
        mesh.materials.append(material)
        for polygon in mesh.polygons:
            polygon.use_smooth = True
        obj = bpy.data.objects.new("Foliage02 | Alpine fescue tussock", mesh)
        bpy.context.scene.collection.objects.link(obj)
        return obj


def blend(a, b, weight):
    return tuple((1.0 - weight) * x + weight * y for x, y in zip(a, b))


def direction(angle):
    return Vector((math.cos(angle), math.sin(angle), 0.0))


def add_leaf(mesh, rng, base, angle, length, spread, dryness):
    outward = direction(angle)
    side = Vector((-outward.y, outward.x, 0.0))
    bend = rng.uniform(-0.065, 0.065)
    variation = rng.uniform(0.82, 1.26)
    width = rng.uniform(0.0015, 0.0043)
    twist = rng.uniform(-1.35, 1.35)
    droop = min(rng.uniform(0.15, 0.74) * spread, length * 0.76)
    base_color = blend((0.09, 0.119, 0.031), (0.143, 0.084, 0.030), dryness)
    mid_color = blend((0.107, 0.169, 0.059), (0.29, 0.19, 0.075), dryness)
    tip_color = blend((0.195, 0.218, 0.079), (0.40, 0.29, 0.141), dryness)
    stations = (0.0, 0.14, 0.32, 0.52, 0.73, 0.89, 1.0)
    section_width = (0.67, 1.0, 0.98, 0.82, 0.56, 0.30)
    previous = None

    def curve(t):
        radial_distance = spread * (0.11 * t + 0.89 * t ** 1.85)
        rise = length * (1.67 * t - 0.67 * t * t) - droop * t ** 4
        sweep = bend * math.sin(math.pi * t / 2) ** 2
        return base + outward * radial_distance + side * sweep + UP * rise

    for index, t in enumerate(stations):
        center = curve(t)
        tint = blend(base_color, mid_color, t * 3.0) if t < 1.0 / 3.0 else blend(
            mid_color, tip_color, (t - 1.0 / 3.0) * 1.5
        )
        tint = tuple(channel * variation for channel in tint)
        if index == len(stations) - 1:
            tip = mesh.add_vertex(center, tint)
            mesh.faces.extend(((previous[0], previous[1], tip), (previous[1], previous[2], tip)))
            return

        tangent = (curve(min(1.0, t + 0.01)) - curve(max(0.0, t - 0.01))).normalized()
        crosswise = (side - tangent * side.dot(tangent)).normalized()
        transverse_up = tangent.cross(crosswise)
        rotation = twist * t
        crosswise = crosswise * math.cos(rotation) + transverse_up * math.sin(rotation)
        if index == 0:
            crosswise = side
        fold_direction = tangent.cross(crosswise)
        half_width = width * section_width[index] * 0.5
        fold = 0.0 if index == 0 else half_width * (0.3 + 0.3 * t)
        section = (
            mesh.add_vertex(center - crosswise * half_width, tint),
            mesh.add_vertex(center + fold_direction * fold, tuple(channel * 1.12 for channel in tint)),
            mesh.add_vertex(center + crosswise * half_width, tint),
        )
        if previous:
            mesh.bridge(previous, section)
        previous = section


def add_culm(mesh, rng, base, angle, height):
    outward = direction(angle)
    crosswise = Vector((-outward.y, outward.x, 0.0))
    lean = rng.uniform(0.025, 0.105)
    last_ring = None
    for fraction in (0.0, 0.26, 0.51, 0.75, 1.0):
        center = base + outward * (lean * fraction ** 1.8) + UP * (height * fraction)
        radius = 0.0009 - 0.00045 * fraction
        tint = blend((0.116, 0.144, 0.052), (0.27, 0.184, 0.072), fraction)
        ring = [
            mesh.add_vertex(center + direction(angle + index * math.tau / 3.0) * radius, tint)
            for index in range(3)
        ]
        if last_ring:
            mesh.bridge(last_ring, ring, closed=True)
        last_ring = ring

    for level in range(6):
        fraction = 0.77 + 0.043 * level
        on_stem = base + outward * (lean * fraction ** 1.8) + UP * (height * fraction)
        side = crosswise * (-1.0 if level % 2 else 1.0)
        length = rng.uniform(0.013, 0.025) * (1.0 - 0.085 * level)
        tip_base = on_stem + side * length + UP * rng.uniform(0.005, 0.014)
        # The fine panicle branch carries two tapered spikelet husks.
        branch_direction = (tip_base - on_stem).normalized()
        branch_normal = UP.cross(branch_direction).normalized() * 0.00035
        from_ring = (
            mesh.add_vertex(on_stem - branch_normal, (0.21, 0.15, 0.061)),
            mesh.add_vertex(on_stem + branch_normal, (0.21, 0.15, 0.061)),
        )
        to_ring = (
            mesh.add_vertex(tip_base - branch_normal * 0.4, (0.28, 0.199, 0.088)),
            mesh.add_vertex(tip_base + branch_normal * 0.4, (0.28, 0.199, 0.088)),
        )
        mesh.bridge(from_ring, to_ring)
        for offset in (0.55, 1.0):
            root = on_stem.lerp(tip_base, offset)
            length = rng.uniform(0.004, 0.008)
            hull_axis = (side * 0.35 + UP).normalized()
            shell_center = root + hull_axis * (length * 0.45)
            shell_tint = blend((0.264, 0.17, 0.063), (0.40, 0.307, 0.143), rng.random())
            a = mesh.add_vertex(root, shell_tint)
            b = mesh.add_vertex(shell_center + outward * 0.001, shell_tint)
            c = mesh.add_vertex(shell_center + side * 0.0009, shell_tint)
            d = mesh.add_vertex(shell_center - outward * 0.001, shell_tint)
            tip = mesh.add_vertex(root + hull_axis * length, shell_tint)
            mesh.faces.extend(((a, b, c), (a, c, d), (a, d, b), (b, tip, c), (c, tip, d), (d, tip, b)))


def generate_tussock():
    rng = random.Random(45292)
    mesh = TussockMesh()
    clusters = [rng.uniform(0.0, math.tau) for _ in range(7)]
    length_scale = [rng.uniform(0.82, 1.10) for _ in clusters]
    for index in range(268):
        cluster = index % len(clusters)
        angle = clusters[cluster] + rng.gauss(0.0, 0.38)
        outer = rng.random()
        root_direction = direction(angle + rng.uniform(-0.44, 0.44))
        base = root_direction * (0.008 + 0.052 * outer ** 0.7)
        base.z = 0.0 if index == 0 else rng.uniform(0.0, 0.006)
        height = rng.uniform(0.13, 0.31) * length_scale[cluster] * (1.0 - 0.40 * outer)
        spread = rng.uniform(0.016, 0.104) + 0.115 * outer
        aged = rng.random() < (0.12 + 0.36 * outer)
        dryness = rng.uniform(0.65, 1.0) if aged else rng.uniform(0.0, 0.28)
        add_leaf(mesh, rng, base, angle, height, spread, dryness)

    for index in range(7):
        angle = clusters[index] + rng.uniform(-0.2, 0.2)
        add_culm(mesh, rng, direction(angle) * rng.uniform(0.008, 0.027), angle, rng.uniform(0.25, 0.37))
    return mesh.make_object()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else [])
    output = args.output.resolve()
    if output.suffix.lower() != ".glb":
        parser.error("--output must end in .glb")

    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.context.scene.unit_settings.system = "METRIC"
    tuft = generate_tussock()
    tuft["habitat"] = "Open rocky alpine grassland"
    tuft["design_reference"] = "Festuca-like fine-leaved alpine bunchgrass"
    bpy.context.view_layer.objects.active = tuft
    tuft.select_set(True)
    tuft.data.calc_loop_triangles()
    assert len(tuft.data.loop_triangles) < 8000
    assert min(vertex.co.z for vertex in tuft.data.vertices) == 0.0

    output.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.export_scene.gltf(
        filepath=str(output),
        export_format="GLB",
        export_extras=True,
        use_selection=True,
    )
    print(f"Exported {output} with {len(tuft.data.loop_triangles)} triangles")


if __name__ == "__main__":
    main()
