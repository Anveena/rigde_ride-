"""Build one original, evergreen Norway spruce in meter-scale Blender space.

Botanical reference: https://research.fs.usda.gov/feis/species-reviews/picabi
Single leader, tiered lateral wood and hanging secondary shoots. All surfaces,
needle patterns and wood textures are generated from seed. No external media.
"""

import argparse
import math
import random
import sys
from pathlib import Path

import bpy
import numpy as np
from mathutils import Vector


HEIGHT = 18.8
SEED = 47289
UP = Vector((0, 0, 1))
TAU = 2.0 * math.pi


def make_image(name, pixels):
    height, width, _ = pixels.shape
    image = bpy.data.images.new(name, width=width, height=height, alpha=True)
    image.colorspace_settings.name = "sRGB"
    image.alpha_mode = "STRAIGHT"
    image.pixels.foreach_set(pixels.astype(np.float32, copy=False).ravel())
    image.pack()
    return image


def paint_line(image, start, end, width, rgb):
    ax, ay = start
    bx, by = end
    lo_x = max(0, int(min(ax, bx) - width - 1))
    hi_x = min(image.shape[1], int(max(ax, bx) + width + 2))
    lo_y = max(0, int(min(ay, by) - width - 1))
    hi_y = min(image.shape[0], int(max(ay, by) + width + 2))
    if lo_x >= hi_x or lo_y >= hi_y:
        return
    yy, xx = np.ogrid[lo_y:hi_y, lo_x:hi_x]
    dx, dy = bx - ax, by - ay
    u = np.clip(((xx - ax) * dx + (yy - ay) * dy) / max(dx * dx + dy * dy, 0.001), 0.0, 1.0)
    distance = np.sqrt((xx - ax - dx * u) ** 2 + (yy - ay - dy * u) ** 2)
    opacity = np.clip(width * (1.0 - .60 * u) + .65 - distance, 0.0, 1.0)
    patch = image[lo_y:hi_y, lo_x:hi_x]
    replace = opacity >= patch[:, :, 3]
    visible = (opacity > 0.005) & replace
    patch[visible, :3] = rgb
    patch[visible, 3] = opacity[visible]


def needle_tile(rng, variant):
    tile = np.zeros((256, 512, 4), dtype=np.float32)
    tile[..., :3] = (.19, .29, .17)
    wood = (.23, .179, .102)
    stem = [(16 + 473 * u, 128 + (12 if variant % 2 == 0 else -9) * math.sin(math.pi * u))
            for u in [i / 20 for i in range(21)]]
    stems = [(stem[i], stem[i + 1], 1.65 - i * .035) for i in range(20)]
    shoots = []
    for i in range(4, 19, 2):
        ax, ay = stem[i]
        u = i / 20
        for side in (-1, 1):
            span = math.sin(math.pi * u) ** .57
            bx = ax + (100 - 33 * u) * rng.uniform(.73, 1.2)
            by = ay + side * (82 - 34 * u) * span * rng.uniform(.70, 1.40)
            elbow = (ax * .56 + bx * .44, ay * .61 + by * .39)
            shoots.extend(((stem[i], elbow, 1.15), (elbow, (bx, by), .8)))
            for offset in (-1.0, 1.0):
                ax2 = elbow[0] + .19 * (bx - elbow[0])
                ay2 = elbow[1] + .19 * (by - elbow[1])
                shoots.append(((ax2, ay2), (ax2 + rng.uniform(17, 30),
                                              ay2 + side * rng.uniform(12, 18) + offset * 14), .65))

    for a, b, width in stems + shoots:
        paint_line(tile, a, b, width, wood)
    for a, b, width in stems + shoots:
        dx, dy = b[0] - a[0], b[1] - a[1]
        length = math.hypot(dx, dy)
        ux, uy = dx / length, dy / length
        needle_count = max(2, int(length / 2.05))
        for index in range(needle_count):
            u = (index + rng.uniform(.1, .9)) / needle_count
            px, py = a[0] + dx * u, a[1] + dy * u
            for side in (-1, 1):
                angle = side * rng.uniform(.50, 1.43)
                span = rng.uniform(7.0, 18.0) * (1.0 - u * .28)
                tx = px + span * (ux * math.cos(angle) - uy * math.sin(angle))
                ty = py + span * (uy * math.cos(angle) + ux * math.sin(angle))
                green = rng.uniform(.275, .447) + variant * .009
                green += .030 if u > .78 else 0.0
                color = (green * rng.uniform(.54, .70), green, green * rng.uniform(.49, .61))
                paint_line(tile, (px, py), (tx, ty), rng.uniform(.64, 1.19), color)
    return tile


def foliage_atlas():
    rng = random.Random(SEED + 1)
    atlas = np.empty((512, 1024, 4), dtype=np.float32)
    for variant in range(4):
        x, y = 512 * (variant % 2), 256 * (variant // 2)
        atlas[y:y + 256, x:x + 512] = needle_tile(rng, variant)
    return make_image("Spruce needle sprays – cutout atlas", atlas)


def bark_texture():
    rng = np.random.default_rng(SEED + 2)
    yy, xx = np.mgrid[:512, :512].astype(np.float32) / 512.0
    cell_x, cell_y = xx * 32.0, yy * 21.0
    cell_x += .22 * np.sin(yy * TAU * 9 + xx * TAU * 6)
    cell_y += .24 * np.sin(xx * TAU * 6 - yy * TAU * 13)
    ix, iy = np.floor(cell_x).astype(int), np.floor(cell_y).astype(int)
    grain = rng.uniform(.1, .9, (21, 32, 3)).astype(np.float32)
    first = np.full(xx.shape, 10, dtype=np.float32)
    second = first.copy()
    plate = np.zeros(xx.shape, dtype=np.float32)
    for dy in (-1, 0, 1):
        for dx in (-1, 0, 1):
            sample = grain[(iy + dy) % 21, (ix + dx) % 32]
            dist = (ix + dx + sample[:, :, 0] - cell_x) ** 2
            dist += .89 * (iy + dy + sample[:, :, 1] - cell_y) ** 2
            wins = dist < first
            second = np.where(wins, first, np.minimum(second, dist))
            first = np.minimum(first, dist)
            plate = np.where(wins, sample[:, :, 2], plate)
    crack = np.clip((second - first) * 3.5, 0, 1)
    bark = .204 + crack * (.17 + plate * .09) - first * .043
    bark += .025 * np.sin(xx * TAU * 64.0 + .9 * np.sin(yy * TAU * 18.0))
    bark += .014 * rng.normal(0.0, 1.0, size=xx.shape)
    result = np.ones((512, 512, 4), dtype=np.float32)
    result[..., 0] = bark * 1.12
    result[..., 1] = bark * .92
    result[..., 2] = bark * .81
    return make_image("Spruce plated bark – base color", np.clip(result, 0.0, 1.0))


def material(name, color, roughness, image=None, cutout=False):
    mat = bpy.data.materials.new(name)
    mat.diffuse_color = (*color, 1.0)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = (*color, 1.0)
    bsdf.inputs["Roughness"].default_value = roughness
    if image:
        texture = mat.node_tree.nodes.new("ShaderNodeTexImage")
        texture.image = image
        mat.node_tree.links.new(texture.outputs["Color"], bsdf.inputs["Base Color"])
        if cutout:
            texture.extension = "EXTEND"
            threshold = mat.node_tree.nodes.new("ShaderNodeMath")
            threshold.operation = "GREATER_THAN"
            threshold.inputs[1].default_value = 0.38
            mat.node_tree.links.new(texture.outputs["Alpha"], threshold.inputs[0])
            mat.node_tree.links.new(threshold.outputs[0], bsdf.inputs["Alpha"])
    return mat


class Geometry:
    def __init__(self):
        self.vertices = []
        self.faces = []
        self.uvs = []
        self.material_indices = []

    def face(self, indices, uvs, material_index=0):
        self.faces.append(indices)
        self.uvs.extend(uvs)
        self.material_indices.append(material_index)

    def tube(self, points, radii, sides, bark_uv=True, material_index=0):
        offset = len(self.vertices)
        travel = [0.0]
        for a, b in zip(points, points[1:]):
            travel.append(travel[-1] + (b - a).length)
        for index, (center, radius) in enumerate(zip(points, radii)):
            axis = (points[min(index + 1, len(points) - 1)] - points[max(0, index - 1)]).normalized()
            reference = UP if abs(axis.z) < .9 else Vector((0, 1, 0))
            east = axis.cross(reference).normalized()
            north = axis.cross(east).normalized()
            for j in range(sides):
                theta = j * TAU / sides
                r = radius * (1 + .068 * math.cos(3 * theta) + .037 * math.sin(5 * theta + index * .34))
                self.vertices.append(center + r * (east * math.cos(theta) + north * math.sin(theta)))

        repeats = max(1, round(max(radii) * TAU / .49))
        for ring in range(len(points) - 1):
            base = offset + ring * sides
            v0 = travel[ring] / 1.3 if bark_uv else ring / len(points)
            v1 = travel[ring + 1] / 1.3 if bark_uv else (ring + 1) / len(points)
            for j in range(sides):
                right = (j + 1) % sides
                u0, u1 = repeats * j / sides, repeats * (j + 1) / sides
                self.face((base + j, base + right, base + right + sides, base + j + sides),
                          ((u0, v0), (u1, v0), (u1, v1), (u0, v1)), material_index)
        self.face(tuple(reversed(range(offset, offset + sides))), ((0, 0),) * sides, material_index)
        last = offset + (len(points) - 1) * sides
        self.face(tuple(range(last, last + sides)), ((0, 0),) * sides, material_index)

    def card(self, root, end, across, half_width, variant, dip=0.0, flip=False):
        offset = len(self.vertices)
        x, y = variant % 2, variant // 2
        uv = []
        for t, width in ((0.0, .46), (.32, 1.0), (.65, .89), (1.0, .51)):
            center = root.lerp(end, t) - UP * (dip * math.sin(math.pi * t))
            self.vertices.append(center - across * (half_width * width))
            self.vertices.append(center + across * (half_width * width))
            u = (x + .012 + .976 * t) / 2.0
            v0, v1 = (y + .015) / 2.0, (y + .985) / 2.0
            uv.extend(((u, v1), (u, v0)) if flip else ((u, v0), (u, v1)))
        for i in range(0, 6, 2):
            inds = (i, i + 2, i + 3, i + 1)
            self.face(tuple(offset + j for j in inds), tuple(uv[j] for j in inds))

    def build(self, name, materials, smooth):
        mesh = bpy.data.meshes.new(name)
        mesh.from_pydata(self.vertices, [], self.faces)
        mesh.update()
        uv = mesh.uv_layers.new(name="UVMap")
        uv.data.foreach_set("uv", [component for coords in self.uvs for component in coords])
        for poly, index in zip(mesh.polygons, self.material_indices):
            poly.material_index = index
            poly.use_smooth = smooth
        obj = bpy.data.objects.new(name, mesh)
        bpy.context.collection.objects.link(obj)
        for mat in materials:
            obj.data.materials.append(mat)
        return obj


def trunk_center(z):
    t = z / HEIGHT
    return Vector((.11 * math.sin(t * 4.25), -.22 * t * t + .09 * math.sin(t * 5.4), z))


def branch_point(origin, heading, length, rise, t):
    point = origin + heading * (length * t)
    point.z += rise * t - length * .36 * t * (1.0 - t)
    return point


def needle_spray(cards, rng, root, aim, length, width, droop):
    direction = aim.normalized()
    side = direction.cross(UP).normalized()
    lift = side.cross(direction).normalized()
    if side.length < .1:
        side = Vector((1, 0, 0))
        lift = Vector((0, 1, 0))
    end = root + direction * length - UP * droop
    angle = rng.uniform(-.46, .46)
    for turn in (angle, angle + 1.05):
        across = side * math.cos(turn) + lift * math.sin(turn)
        cards.card(root, end, across, width, rng.randrange(4), .12 * droop, rng.random() < .5)


def build_spruce():
    rng = random.Random(SEED)
    bark = material("Norway spruce bark", (.23, .183, .147), .95, bark_texture())
    needles = material("Norway spruce needles", (.10, .20, .065), .84, foliage_atlas(), cutout=True)
    cone_shell = material("Mature spruce cone scales", (.218, .120, .065), .89)
    cone_dark = material("Cone scale shade", (.109, .072, .045), .92)

    wood, leaves, cones = Geometry(), Geometry(), Geometry()
    points = [trunk_center(HEIGHT * index / 47) for index in range(48)]
    radii = [.029 + .257 * (1.0 - index / 47) ** 1.29 for index in range(48)]
    radii[0] *= 1.78
    radii[1] *= 1.22
    radii[-1] = .004
    wood.tube(points, radii, 17)

    for i in range(6):
        angle = i * TAU / 6 + rng.uniform(-.22, .22)
        heading = Vector((math.cos(angle), math.sin(angle), 0))
        length = rng.uniform(.39, .73)
        base = heading * length
        base.z = .026
        mid = heading * (length * .57)
        mid.z = .10
        wood.tube([Vector((0, 0, .32)), mid, base], [.15, .075, .021], 9)

    cone_places = []
    for tier in range(24):
        z = 2.1 + tier * .69 + rng.uniform(-.17, .18)
        height_fraction = (z - 2.1) / (HEIGHT - 2.1)
        radius = 3.62 * (1 - height_fraction) ** .83
        radius *= .82 + .20 * math.sin(math.pi * min(1, height_fraction + .27))
        count = 5 if tier < 20 else 4
        twist = tier * 2.39996
        for i in range(count):
            theta = twist + (i + rng.uniform(-.19, .19)) * TAU / count
            heading = Vector((math.cos(theta), math.sin(theta), 0))
            transverse = Vector((-math.sin(theta), math.cos(theta), 0))
            origin = trunk_center(z + rng.uniform(-.18, .18))
            length = radius * rng.uniform(.72, 1.19)
            rise = length * rng.uniform(-.10, .25) + tier * .004
            branch_nodes = [branch_point(origin, heading, length, rise, j / 5) for j in range(6)]
            base_thickness = min(.082, .019 * length)
            wood.tube(branch_nodes, [base_thickness * max(.15, (1.0 - k / 6)) for k in range(6)], 7)

            n = max(3, min(7, round(length * 2.15)))
            for j in range(1, n + 1):
                t = .11 + .84 * j / (n + 1)
                for side in (-1, 1):
                    tt = t + rng.uniform(-.049, .05)
                    root = branch_point(origin, heading, length, rise, tt)
                    aim = (.61 * heading + side * transverse * rng.uniform(.67, 1.34)
                           + UP * rng.uniform(-.03, .16))
                    scale = min(1.24, .35 + .29 * length) * (1 - .41 * tt)
                    spread = scale * rng.uniform(.69, 1.31)
                    needle_spray(leaves, rng, root, aim, spread, spread * .29, spread * rng.uniform(.22, .56))
                    if tier < 21:
                        needle_spray(leaves, rng, root + heading * .045, aim + heading * .42,
                                     spread * .84, spread * .22, spread * rng.uniform(.42, .76))
                    if (tier in (9, 11, 13, 15, 17, 19) and .45 < tt < .71
                            and rng.random() < .065):
                        cone_places.append(root + aim.normalized() * (spread * .43))

            tip_start = branch_point(origin, heading, length, rise, .63)
            needle_spray(leaves, rng, tip_start, heading + UP * .14, max(.18, length * .43),
                         max(.06, min(.34, length * .124)), min(.31, length * .10))

    for i in range(33):
        z = 10.6 + i * .24 + rng.uniform(-.11, .11)
        for j in range(3):
            angle = j * TAU / 3 + i * 2.39996 + rng.uniform(-.40, .40)
            aim = Vector((math.cos(angle), math.sin(angle), rng.uniform(.30, .65)))
            span = max(.19, (.16 if z < 16.8 else .30) * (HEIGHT - z)) * rng.uniform(.56, 1.07)
            needle_spray(leaves, rng, trunk_center(z), aim, span, .25 * span, .12 * span)

    for root in cone_places[::2][:12]:
        height = rng.uniform(.12, .168)
        width = rng.uniform(.016, .025)
        cones.tube([root - UP * height * t for t in (0.0, .13, .34, .59, .81, 1.0)],
                   [width * u for u in (.16, .63, .84, .81, .59, .13)], 10, bark_uv=False, material_index=1)
        for row in range(2, 9):
            t = row / 10
            radius = width * (math.sin(math.pi * t) ** .7)
            for j in range(9):
                angle = (j + .49 * row) * TAU / 9
                out = Vector((math.cos(angle), math.sin(angle), 0))
                side = Vector((-out.y, out.x, 0))
                base = root - UP * (height * t)
                index = len(cones.vertices)
                cones.vertices.extend((base + out * (radius * .91) + UP * (height * .074),
                                       base + out * radius * 1.06 + side * (width * .31),
                                       base + out * radius * 1.22 - UP * (height * .032),
                                       base + out * radius * 1.06 - side * (width * .31)))
                cones.face((index, index + 1, index + 2, index + 3), ((0, 0),) * 4, 0)

    for point in wood.vertices:
        point.z = max(point.z, 0.0)
    parent = bpy.data.objects.new("Foliage01 – Picea abies", None)
    bpy.context.collection.objects.link(parent)
    parent["species"] = "Picea abies"
    parent["height_m"] = HEIGHT
    for child in (wood.build("Spruce trunk and lateral wood", [bark], True),
                  leaves.build("Spruce hanging needle sprays", [needles], False),
                  cones.build("Spruce pendant cones", [cone_shell, cone_dark], True)):
        child.parent = parent


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=Path(__file__).resolve().parents[3] / "Assets/Environment/Vegetation/Foliage01/Export/Foliage01.glb")
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else [])
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.context.scene.unit_settings.system = "METRIC"
    build_spruce()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.export_scene.gltf(filepath=str(args.output.resolve()), export_format="GLB", export_extras=True)


if __name__ == "__main__":
    main()
