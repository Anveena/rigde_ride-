"""Build the Salomon Highpath 159 board for asset review.

The L45434200 size chart specifies 159 cm, 304/257/301 mm nose/waist/tail,
and a quadratic sidecut listed at 7.2 m. The local studio photo informs the
plan-view stations and the insert groups. Thickness and Rock Out Camber
heights are visual estimates. The board is shown with empty 4x2 inserts, as
in the matching product photo.

All geometry and surface fields are authored here. Small masks sampled
from the matching local image preserve the placement of visible product
markings. The studio image is not included in the output.
"""

import argparse
from bisect import bisect_right
from math import cos, pi, sin, sqrt, tau
from pathlib import Path
import sys

import bpy
import numpy as np


LENGTH = 1.59
NOSE_WIDTH = 0.304
WAIST_WIDTH = 0.257
TAIL_WIDTH = 0.301
REFERENCE = "https://www.salomon.com/en-us/product/highpath-li1557/L45434200"
REFERENCE_IMAGE = (
    Path(__file__).resolve().parents[3]
    / "Research/Snowboards"
    / "Salomon/Highpath"
    / "02-topsheet-and-base.png"
)

# Project coordinates are meters. The nose is -Y, with Z up.
OUTLINE = (
    (0.000, 0.0000), (0.007, 0.1110), (0.020, 0.1790),
    (0.043, 0.2400), (0.067, 0.2750), (0.098, 0.2970),
    (0.126, NOSE_WIDTH), (0.148, 0.3030), (0.200, 0.2915),
    (0.272, 0.2760), (0.346, 0.2665), (0.441, 0.2590),
    (0.510, WAIST_WIDTH), (0.570, 0.2580), (0.660, 0.2625),
    (0.735, 0.2700), (0.820, 0.2855), (0.879, TAIL_WIDTH),
    (0.900, 0.2995), (0.920, 0.2925), (0.939, 0.2765),
    (0.958, 0.2365), (0.975, 0.1910), (0.988, 0.1280),
    (0.996, 0.0680), (1.000, 0.0000),
)
BASELINE = (
    (0.000, .0560), (0.035, .0370), (0.075, .0130), (0.122, .0018),
    (0.166, .0000), (0.229, .0033), (0.308, .0086), (0.392, .0061),
    (0.493, .0061), (0.570, .0061), (0.654, .0082), (0.718, .0073),
    (0.799, .0022), (0.849, .0000), (0.888, .0028), (0.930, .0126),
    (0.970, .0261), (1.000, .0375),
)
THICKNESS = (
    (0.000, .0053), (0.140, .0067), (0.245, .0086), (0.369, .0110),
    (0.510, .0101), (0.668, .0112), (0.795, .0087), (0.888, .0066),
    (1.000, .0051),
)


def monotone_curve(samples):
    """Cubic interpolation with tangents bounded by adjacent secants."""
    xs, ys = zip(*samples)
    widths = [b - a for a, b in zip(xs, xs[1:])]
    slopes = [(b - a) / width for a, b, width in zip(ys, ys[1:], widths)]
    tangents = [slopes[0]]
    for i, (left, right) in enumerate(zip(slopes, slopes[1:])):
        if left * right <= 0:
            tangents.append(0)
        else:
            a, b = widths[i], widths[i + 1]
            w1, w2 = 2 * b + a, b + 2 * a
            tangents.append((w1 + w2) / (w1 / left + w2 / right))
    tangents.append(slopes[-1])

    def evaluate(x):
        i = min(len(xs) - 2, max(0, bisect_right(xs, x) - 1))
        step = widths[i]
        t = (x - xs[i]) / step
        t2, t3 = t * t, t * t * t
        return (
            (2 * t3 - 3 * t2 + 1) * ys[i]
            + (t3 - 2 * t2 + t) * step * tangents[i]
            + (-2 * t3 + 3 * t2) * ys[i + 1]
            + (t3 - t2) * step * tangents[i + 1]
        )

    return evaluate


width_squared = monotone_curve([(at, width * width) for at, width in OUTLINE])
base_at = monotone_curve(BASELINE)
thickness_at = monotone_curve(THICKNESS)


def pbr(name, color, roughness, metallic=0, coat=0):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    mat.diffuse_color = (*color, 1.0)
    principled = mat.node_tree.nodes["Principled BSDF"]
    principled.inputs["Base Color"].default_value = (*color, 1.0)
    principled.inputs["Roughness"].default_value = roughness
    principled.inputs["Metallic"].default_value = metallic
    principled.inputs["Coat Weight"].default_value = coat
    return mat


def texture_image(name, rgb):
    height, width, _ = rgb.shape
    rgba = np.ones((height, width, 4), dtype=np.float32)
    rgba[:, :, :3] = np.clip(rgb, 0, 1)
    image = bpy.data.images.new(name, width, height, alpha=False)
    image.colorspace_settings.name = "sRGB"
    image.pixels.foreach_set(rgba.ravel())
    image.pack()
    return image


def apply_color_texture(mat, image):
    nodes = mat.node_tree.nodes
    sampler = nodes.new("ShaderNodeTexImage")
    sampler.image = image
    sampler.extension = "EXTEND"
    mat.node_tree.links.new(sampler.outputs["Color"], nodes["Principled BSDF"].inputs["Base Color"])


def read_marks():
    source = bpy.data.images.load(str(REFERENCE_IMAGE))
    width, height = source.size
    if (width, height) != (2000, 2000):
        raise ValueError("The mark coordinates require the archived Highpath 2000px studio photo.")
    raw = np.empty(width * height * 4, dtype=np.float32)
    source.pixels.foreach_get(raw)
    bpy.data.images.remove(source)
    return raw.reshape(height, width, 4)[::-1]


def blend(rgb, color, coverage):
    return rgb * (1 - coverage[..., None]) + np.asarray(color) * coverage[..., None]


def draw_surfaces():
    """Draw the grain, linework, inlay and sintered-base flecks in UV space."""
    width, height = 512, 2048
    u, v = np.meshgrid(
        (np.arange(width, dtype=np.float32) + .5) / width,
        (np.arange(height, dtype=np.float32) + .5) / height,
    )
    along = 1 - v
    cross = (u - .5) * 2
    rng = np.random.default_rng(45434200)
    fine = rng.normal(0, .003, u.shape)
    grain = (
        .0075 * np.sin(1090 * u + 2.1 * np.sin(8.6 * along + u * 23))
        + .004 * np.cos(1771 * u + .7 * np.sin(15 * along))
        + .005 * np.sin(93 * u + 3.4 * along)
    )

    # Reconstruct the studio image's stepped, nested olive graphic and its center inlay.
    strips = np.floor(np.abs(cross) * 22.5) / 22.5
    first = .113 + .188 * (strips ** 1.35)
    last = .920 - .172 * (strips ** 1.8)
    mid = .241 + .305 * (strips ** 1.2)
    second_end = .806 - .241 * (strips ** 1.62)
    pane = (along > first) & (along < last) & (strips < .93)
    inner = (along > mid) & (along < second_end) & (strips < .69)
    shadow = .027 * pane + .024 * inner
    top = np.stack(
        (.370 + grain + fine - shadow, .390 + grain + fine - shadow, .358 + grain + fine - shadow),
        axis=-1,
    )
    stripe = (np.abs(cross) < .0205) & (along > .242) & (along < .803)
    top = blend(top, (.020, .205, .441), stripe)
    # Small ochre segments run through the middle of the printed blue line.
    inlay = stripe & (along > .433) & (along < .626) & (np.mod(along * 133, 1) < .38)
    top = blend(top, (.612, .524, .337), inlay)

    source = read_marks()
    py = np.clip(np.rint(166 + along * (1831 - 166)).astype(int), 0, 1999)
    top_x = np.clip(np.rint(789.5 + cross * 160).astype(int), 0, 1999)
    top_sample = source[py, top_x]
    brightness = top_sample[:, :, :3].mean(axis=2)
    for x1, y1, x2, y2, threshold, opacity in (
        (753, 544, 826, 561, .490, 1.0),  # white Salomon mark, ahead of the insert pack
        (768, 688, 811, 739, .440, .80),  # legible setup printing
        (769, 1258, 809, 1394, .455, .69),
        (774, 1510, 805, 1546, .475, .96),  # Horizon Series symbol
        (756, 1554, 823, 1581, .505, .94),  # Horizon Series / Highpath typography
    ):
        zone = (top_x >= x1) & (top_x <= x2) & (py >= y1) & (py <= y2)
        ink = np.clip((brightness - threshold) * 5.5, 0, 1) * zone * opacity
        top = blend(top, (.924, .923, .880), ink)

    # Model a textured sintered base. Preserve the negative lettering within the blue print.
    sheen = .015 + .013 * np.sin(along * pi) + rng.normal(0, .005, u.shape)
    base = np.stack((.043 + sheen, .046 + sheen, .050 + sheen), axis=-1)
    flakes = rng.random(u.shape)
    scattered_blue = flakes > .9965
    sapphire = np.logical_or.reduce(
        (scattered_blue, np.roll(scattered_blue, 1, axis=0), np.roll(scattered_blue, 1, axis=1))
    )
    ash = (flakes > .9918) & (flakes <= .9935)
    base = blend(base, (.040, .195, .68), sapphire * rng.uniform(.27, .85, u.shape))
    base = blend(base, (.40, .45, .52), ash * rng.uniform(.12, .58, u.shape))
    base_x = np.clip(np.rint(1210.5 + cross * 160).astype(int), 0, 1999)
    base_sample = source[py, base_x]
    blue = base_sample[:, :, 2] - np.maximum(base_sample[:, :, 0], base_sample[:, :, 1])
    logo_zone = (base_x >= 1187) & (base_x <= 1234) & (py >= 350) & (py <= 1123)
    base = blend(base, (.009, .227, .822), np.clip((blue - .15) * 3.3, 0, 1) * logo_zone)

    top_mat = pbr("Highpath | olive veneer topsheet", (.113, .126, .111), .42, coat=.20)
    base_mat = pbr("Highpath | charcoal and cobalt sintered base", (.008, .009, .011), .50, coat=.02)
    apply_color_texture(top_mat, texture_image("Snowboard02_OliveTopsheet", top))
    apply_color_texture(base_mat, texture_image("Snowboard02_SinteredBase", base))
    steel = pbr("Highpath | ground steel edge and insert lip", (.34, .35, .35), .32, metallic=.88)
    sidewall = pbr("Highpath | graphite ABS sidewall", (.017, .020, .021), .49)
    socket = pbr("Highpath | black insert well", (.008, .011, .013), .61, metallic=.21)
    return top_mat, base_mat, steel, sidewall, socket


def create_mesh(name, points, faces, materials, material_indices, smooth_indices=()):
    data = bpy.data.meshes.new(name)
    data.from_pydata(points, [], faces)
    data.update()
    obj = bpy.data.objects.new(name, data)
    bpy.context.collection.objects.link(obj)
    for mat in materials:
        data.materials.append(mat)
    for poly, slot in zip(data.polygons, material_indices):
        poly.material_index = slot
        poly.use_smooth = slot in smooth_indices
    return obj


def create_deck(materials):
    rows = sorted(
        {i / 256 for i in range(257)}
        | {value for table in (OUTLINE, BASELINE, THICKNESS) for value, _ in table}
    )
    points, faces, slots = [], [], []
    for t in rows:
        width = max(.00014, sqrt(max(0, width_squared(t))) * .5)
        y = (t - .5) * LENGTH
        base = base_at(t)
        top = base + thickness_at(t)
        fade = min(1, width / .009)
        bs, ts = width - .00087 * fade, width - .00160 * fade
        rib = width - .00030 * fade
        points.extend((
            (-bs, y, base), (bs, y, base),
            (width, y, base + .00092), (width, y, base + .00184),
            (rib, y, top - .0010), (ts, y, top),
            (-ts, y, top), (-rib, y, top - .0010),
            (-width, y, base + .00184), (-width, y, base + .00092),
        ))

    ring = 10
    section_slots = (1, 2, 2, 3, 3, 0, 3, 3, 2, 2)
    for row in range(len(rows) - 1):
        for side, slot in enumerate(section_slots):
            a = row * ring + side
            b = row * ring + (side + 1) % ring
            faces.append((a, a + ring, b + ring, b))
            slots.append(slot)
    faces.extend((tuple(range(ring)), tuple(reversed(range(len(points) - ring, len(points))))))
    slots.extend((3, 3))
    deck = create_mesh("Snowboard02_Deck", points, faces, materials[:4], slots, (0, 1))
    uv = deck.data.uv_layers.new(name="Deck UV")
    for poly in deck.data.polygons:
        for index in poly.loop_indices:
            co = deck.data.vertices[deck.data.loops[index].vertex_index].co
            across = co.x / NOSE_WIDTH
            uv.data[index].uv = (
                .5 + across if poly.material_index == 1 else .5 - across,
                .5 - co.y / LENGTH,
            )
    return deck


def create_inserts(steel, black):
    # The photographed 7-row packs are centered on an approximately 550 mm stance.
    points, faces, slots = [], [], []
    slices = 24
    for center in (-.237, .313):
        for row in range(-3, 4):
            y = center + .020 * row
            for x in (-.020, .020):
                start = len(points)
                for radius, height in ((.00395, .00018), (.00271, .00020), (.00250, .00009)):
                    for angle in range(slices):
                        a = tau * angle / slices
                        px, py = x + radius * cos(a), y + radius * sin(a)
                        dr = .5 + py / LENGTH
                        points.append((px, py, base_at(dr) + thickness_at(dr) + height))
                for band in (0, 1):
                    for angle in range(slices):
                        one = start + band * slices + angle
                        two = start + band * slices + (angle + 1) % slices
                        faces.append((one, two, two + slices, one + slices))
                        slots.append(band)
                faces.append(tuple(start + 2 * slices + i for i in range(slices)))
                slots.append(1)
    return create_mesh("Snowboard02_4x2Inserts", points, faces, (steel, black), slots)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else [])
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.context.scene.unit_settings.system = "METRIC"
    materials = draw_surfaces()
    deck = create_deck(materials)
    inserts = create_inserts(materials[2], materials[4])

    root = bpy.data.objects.new("Snowboard02_Salomon_Highpath_159", None)
    bpy.context.collection.objects.link(root)
    root.empty_display_type = "PLAIN_AXES"
    root["asset_id"] = "Snowboard02"
    root["product_ref"] = "L45434200"
    root["geometry_reference"] = REFERENCE
    root["orientation"] = "Nose -Y in Blender; origin centered at nominal contact plane"
    root["dimensions_mm"] = "1590 / 304 nose / 257 waist / 301 tail"
    root["side_profile"] = "Estimated camber, thickness and rocker height"
    root["mark_reference"] = "Local Salomon Highpath 02-topsheet-and-base.png"
    root["binders"] = "Unbound studio configuration, 4x2 insert groups"
    for obj in (deck, inserts):
        obj.parent = root

    args.output.parent.mkdir(exist_ok=True, parents=True)
    bpy.ops.export_scene.gltf(
        filepath=str(args.output.resolve()),
        export_format="GLB",
        export_extras=True,
    )


if __name__ == "__main__":
    main()
