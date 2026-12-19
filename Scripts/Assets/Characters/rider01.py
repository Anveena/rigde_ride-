"""Loïc Bruni — static helmeted race-gear study, in meters and facing Blender -Y.

Sources for visual reference only:
https://www.specialized.com/gb/en/loic-bruni
https://www.redbull.com/us-en/athlete/lo%C3%AFc-bruni
https://www.redbull.com/fr-fr/loic-bruni-myriam-nicole-coupe-monde-vtt-dh-carnet-route-2
https://mbaction.com/meet-the-riders-and-their-rides-uci-downhill-world-champion-loic-bruni/
All meshes and material textures are built in this script.
"""
import argparse
from array import array
import math
from pathlib import Path
import sys

import bpy
from mathutils import Vector


def material(name, color, roughness, metallic=0.0, woven=False, opacity=1.0):
    result = bpy.data.materials.new(name)
    result.diffuse_color = (*color, opacity)
    result.use_nodes = True
    tree = result.node_tree
    shader = tree.nodes.get("Principled BSDF")
    shader.inputs["Base Color"].default_value = (*color, 1)
    shader.inputs["Roughness"].default_value = roughness
    shader.inputs["Metallic"].default_value = metallic
    if opacity < 1:
        result.surface_render_method = "BLENDED"
        shader.inputs["Alpha"].default_value = opacity
    if woven:
        size = 64
        texture = bpy.data.images.new(name + " • woven albedo", size, size, alpha=False)
        pixels = array("f")
        for y in range(size):
            for x in range(size):
                warp = math.sin(math.pi * x / 2)
                weft = math.sin(math.pi * y / 2)
                weave = 0.96 + 0.03 * warp * weft + 0.01 * math.sin(1.51 * x + 1.87 * y)
                pixels.extend(tuple(pow(min(1.0, c * weave), 1 / 2.2) for c in color) + (1.0,))
        texture.pixels.foreach_set(pixels)
        texture.pack()
        node = tree.nodes.new("ShaderNodeTexImage")
        node.image = texture
        tree.links.new(node.outputs["Color"], shader.inputs["Base Color"])
    return result


def mesh(name, vertices, faces, mat, uvs=None):
    data = bpy.data.meshes.new(name)
    data.from_pydata(vertices, [], faces)
    data.update()
    obj = bpy.data.objects.new(name, data)
    bpy.context.collection.objects.link(obj)
    data.materials.append(mat)
    for polygon in data.polygons:
        polygon.use_smooth = True
    if uvs is not None:
        uv_layer = data.uv_layers.new(name="UVMap")
        for polygon, corners in zip(data.polygons, uvs):
            for loop, uv in zip(polygon.loop_indices, corners):
                uv_layer.uv[loop].vector = uv
    obj.parent = root
    return obj


def sleeve(name, rings, mat, sides=28, axis=(1, 0, 0), closed=False):
    """Swept elliptical sections, each defined by a center and two radii."""
    vertices = []
    for index, (center, width, depth) in enumerate(rings):
        before = Vector(rings[(index - 1) % len(rings) if closed else max(index - 1, 0)][0])
        after = Vector(rings[(index + 1) % len(rings) if closed else min(index + 1, len(rings) - 1)][0])
        forward = (after - before).normalized()
        across = Vector(axis)
        across = (across - forward * forward.dot(across)).normalized()
        normal = forward.cross(across)
        for side in range(sides):
            angle = math.tau * side / sides
            vertices.append(Vector(center) + across * (width * math.cos(angle)) + normal * (depth * math.sin(angle)))
    faces = []
    uvs = []
    length = len(rings) if closed else len(rings) - 1
    for ring in range(length):
        next_ring = (ring + 1) % len(rings)
        for side in range(sides):
            other = (side + 1) % sides
            faces.append((ring * sides + side, ring * sides + other,
                          next_ring * sides + other, next_ring * sides + side))
            u, next_u = side / sides, (side + 1) / sides
            v, next_v = ring / length, (ring + 1) / length
            uvs.append(((u, v), (next_u, v), (next_u, next_v), (u, next_v)))
    if not closed:
        faces.append(tuple(reversed(range(sides))))
        faces.append(tuple(length * sides + i for i in range(sides)))
        uvs.extend([tuple((0.5 + .5 * math.cos(math.tau * i / sides),
                           0.5 + .5 * math.sin(math.tau * i / sides)) for i in items)
                    for items in (reversed(range(sides)), range(sides))])
    return mesh(name, vertices, faces, mat, uvs)


def bead(name, points, radius, mat, closed=False):
    return sleeve(name, [(point, radius, radius) for point in points], mat, 8, (0.13, .51, .85), closed)


def ellipsoid(name, center, scale, mat):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=24, ring_count=16, location=center)
    obj = bpy.context.object
    obj.name = name
    obj.data.name = name
    obj.scale = scale
    obj.data.materials.append(mat)
    for polygon in obj.data.polygons:
        polygon.use_smooth = True
    obj.parent = root
    return obj


def jersey():
    sleeve("Race jersey • fitted body", [
        ((0, .062, .934), .136, .086), ((0, .049, .974), .164, .104),
        ((0, .038, 1.044), .168, .101), ((0, .007, 1.143), .163, .102),
        ((0, -.044, 1.252), .181, .116), ((0, -.082, 1.349), .202, .111),
        ((0, -.088, 1.402), .175, .087), ((0, -.095, 1.432), .093, .067),
        ((0, -.096, 1.446), .062, .057),
    ], white)
    # Inset made as narrow conforming bands through actual tailored torso stations.
    stripe_colors = (royal, red, coal, gold, green)
    for i, mat in enumerate(stripe_colors):
        z = 1.255 + i * .010
        width = .184 + i * .002
        y = -.045 - i * .004
        sleeve("Champion band " + str(i + 1),
               [((0, y, z), width, .119), ((0, y - .002, z + .007), width + .001, .119)],
               mat, 56)
    sleeve("Standing collar • navy knit",
           [((0, -.101, 1.422), .078, .073), ((0, -.106, 1.469), .065, .058)],
           navy)
    ellipsoid("Neck • in race position", (0, -.124, 1.492), (.062, .063, .094), skin)
    bead("Stitched hem", [(.15 * math.cos(t), .059 + .096 * math.sin(t), .959)
                          for t in (i * math.tau / 40 for i in range(40))], .0024, navy, True)


def leggings():
    sleeve("Trousers • reinforced seat", [
        ((0, .081, .790), .133, .091), ((0, .103, .838), .185, .125),
        ((0, .096, .915), .168, .113), ((0, .074, .975), .150, .096),
    ], navy)
    for side, stagger in ((1, -.055), (-1, .045)):
        suffix = " • left" if side > 0 else " • right"
        x = side * .107
        sleeve("Trousers • articulated tapered leg" + suffix, [
            ((x, .080, .938), .085, .102), ((x * 1.07, .089, .806), .096, .106),
            ((x * 1.17, .057 + stagger * .25, .688), .079, .088),
            ((x * 1.23, -.044 + stagger * .65, .546), .065, .067),
            ((x * 1.27, -.093 + stagger, .458), .063, .069),
            ((x * 1.27, -.071 + stagger, .385), .059, .066),
            ((x * 1.24, -.013 + stagger, .312), .061, .062),
            ((x * 1.26, .037 + stagger, .225), .056, .054),
            ((x * 1.30, .048 + stagger, .124), .045, .043),
            ((x * 1.32, .055 + stagger, .077), .041, .041),
        ], navy)
        sleeve("Knee protection • molded fabric cover" + suffix, [
            ((x * 1.26, -.137 + stagger, .384), .032, .012),
            ((x * 1.28, -.143 + stagger, .407), .058, .015),
            ((x * 1.28, -.158 + stagger, .458), .069, .025),
            ((x * 1.24, -.149 + stagger, .506), .061, .019),
            ((x * 1.20, -.118 + stagger, .536), .040, .012),
        ], coal)
        bead("Abrasion panel piping" + suffix, [
            (x * 1.68, .01, .866), (x * 1.79, -.013 + stagger / 3, .762),
            (x * 1.77, -.059 + stagger / 2, .660), (x * 1.75, -.1 + stagger, .560),
        ], .003, pale_blue)
        footwear(x * 1.30, stagger, suffix)


def footwear(x, stagger, suffix):
    for name, sections, mat in (
        ("Shoe • tread sole", [
            (-.142, .024, .012, .007), (-.119, .026, .053, .016),
            (-.061, .027, .058, .027), (.021, .026, .052, .026),
            (.098, .024, .044, .022), (.119, .026, .029, .012)], rubber),
        ("Shoe • welded upper", [
            (-.138, .033, .019, .007), (-.109, .042, .051, .026),
            (-.060, .051, .053, .035), (.002, .067, .049, .051),
            (.059, .083, .043, .069), (.113, .053, .038, .030)], coal),
    ):
        sleeve(name + suffix,
               [((x, y + stagger, z), width, height) for y, z, width, height in sections],
               mat, 24)
    for i in range(5):
        y = -.069 + .017 * i
        z = .080 + .0082 * i
        bead("Lace cross" + suffix, [(x - .027, y + stagger, z),
                                     (x, y + stagger + .009, z + .009),
                                     (x + .027, y + stagger, z)], .0018, white)
    bead("Sole rand" + suffix, [(x + .049, -.092 + stagger, .034),
                                 (x + .055, -.042 + stagger, .036),
                                 (x + .045, .067 + stagger, .040)], .0028, pale_blue)


def arms():
    for side, dx in ((1, 0.014), (-1, -.010)):
        suffix = " • left" if side > 0 else " • right"
        def at(x, y, z):
            return (side * x, y + dx, z)
        sleeve("Jersey sleeve • bent elbow" + suffix, [
            (at(.155, -.085, 1.381), .073, .076),
            (at(.199, -.086, 1.367), .077, .078),
            (at(.232, -.097, 1.332), .070, .070),
            (at(.256, -.122, 1.29), .064, .060),
            (at(.277, -.171, 1.232), .060, .057),
            (at(.293, -.208, 1.190), .053, .052),
            (at(.300, -.246, 1.169), .055, .052),
            (at(.301, -.287, 1.161), .054, .046),
            (at(.300, -.336, 1.154), .046, .040),
            (at(.298, -.386, 1.149), .036, .033),
            (at(.296, -.435, 1.151), .028, .027),
        ], white)
        sleeve("Elbow guard" + suffix, [
            (at(.302, -.170, 1.232), .026, .018), (at(.329, -.200, 1.202), .039, .027),
            (at(.337, -.241, 1.173), .039, .022), (at(.334, -.279, 1.161), .021, .012),
        ], navy)
        sleeve("Elastic cuff" + suffix, [
            (at(.298, -.415, 1.150), .032, .031),
            (at(.296, -.444, 1.150), .029, .027),
        ], navy)
        sleeve("Glove • palm and knuckles" + suffix, [
            (at(.296, -.434, 1.151), .028, .027), (at(.300, -.469, 1.152), .043, .029),
            (at(.302, -.501, 1.148), .045, .027), (at(.304, -.526, 1.135), .036, .021),
        ], coal)
        for finger in range(4):
            f = .267 + .020 * finger
            sleeve("Glove • articulated finger" + suffix, [
                (at(f, -.500, 1.159), .012, .012),
                (at(f, -.532, 1.145), .0105, .011),
                (at(f, -.540, 1.121), .010, .010),
                (at(f, -.520, 1.115), .006, .006),
            ], coal, 12)
        sleeve("Glove • thumb" + suffix, [
            (at(.269, -.459, 1.143), .014, .015),
            (at(.251, -.485, 1.126), .013, .013),
            (at(.258, -.508, 1.113), .008, .009),
        ], rubber, 12, (0, 0, 1))
        for i in range(3):
            bead("Glove • stitched rib" + suffix, [
                at(.275 + .018 * i, -.466, 1.176), at(.275 + .018 * i, -.496, 1.176),
            ], .0019, red)


def head():
    sleeve("Face • angular cheek and jaw", [
        ((0, -.196, 1.467), .025, .032),
        ((0, -.214, 1.492), .055, .055),
        ((0, -.211, 1.535), .072, .072),
        ((0, -.204, 1.579), .076, .083),
        ((0, -.197, 1.613), .076, .080),
        ((0, -.191, 1.655), .073, .077),
        ((0, -.184, 1.691), .057, .061),
        ((0, -.183, 1.708), .023, .031),
    ], skin, 48)
    ellipsoid("Nose bridge", (0, -.280, 1.574), (.017, .022, .034), skin)
    ellipsoid("Nose tip", (0, -.301, 1.549), (.023, .018, .017), skin)
    for side in (-1, 1):
        ellipsoid("Eyes • upper orbit", (side * .033, -.270, 1.584), (.023, .015, .0115), skin)
        ellipsoid("Eyes • sclera", (side * .033, -.283, 1.584), (.018, .0085, .0068), eye_white)
        ellipsoid("Eyes • iris", (side * .032, -.290, 1.584), (.0068, .003, .0066), iris)
        ellipsoid("Eyes • pupil", (side * .032, -.2925, 1.584), (.0034, .0015, .0037), rubber)
        bead("Straight heavy eyebrow", [(side * .013, -.279, 1.602),
                                             (side * .029, -.280, 1.607),
                                             (side * .047, -.271, 1.605),
                                             (side * .058, -.260, 1.601)], .0025, hair)
    bead("Closed mouth", [(-.021, -.265, 1.520), (0, -.271, 1.519), (.021, -.265, 1.520)], .0021, lip)


def protective_helmet():
    sleeve("Helmet • separate impact liner", [
        ((0, -.169, 1.560), .095, .097), ((0, -.170, 1.613), .105, .116),
        ((0, -.171, 1.675), .106, .109), ((0, -.172, 1.747), .053, .060),
    ], rubber, 48)
    sleeve("Helmet • silver upper shell", [
        ((0, -.148, 1.608), .100, .126), ((0, -.154, 1.635), .115, .136),
        ((0, -.151, 1.677), .120, .130), ((0, -.147, 1.720), .105, .115),
        ((0, -.150, 1.750), .079, .088), ((0, -.157, 1.774), .049, .047),
        ((0, -.151, 1.781), .011, .014),
    ], silver, 60)
    for side in (-1, 1):
        sleeve("Helmet • temple and chin bridge", [
            ((side * .094, -.101, 1.661), .027, .059),
            ((side * .103, -.146, 1.615), .028, .075),
            ((side * .100, -.223, 1.568), .018, .043),
            ((side * .086, -.289, 1.518), .023, .034),
            ((side * .059, -.331, 1.499), .025, .028),
        ], royal, 36, (1, 0, 0))
    sleeve("Helmet • jaw guard", [
        ((-.090, -.286, 1.522), .027, .018), ((-.064, -.327, 1.508), .027, .021),
        ((-.039, -.345, 1.502), .029, .022), ((0, -.348, 1.503), .037, .023),
        ((.039, -.345, 1.502), .029, .022), ((.064, -.327, 1.508), .027, .021),
        ((.090, -.286, 1.522), .027, .018),
    ], silver, 28, (0, 0, 1))
    for i in (-2, -1, 0, 1, 2):
        ellipsoid("Jaw guard • perforated intake", (i * .0145, -.371 + abs(i) * .0015, 1.504),
                  (.005, .0028, .0155 - abs(i) * .0014), rubber)
    sleeve("Helmet • visor peak", [
        ((0, -.237, 1.708), .102, .010), ((0, -.287, 1.699), .114, .008),
        ((0, -.337, 1.685), .110, .006), ((0, -.376, 1.669), .088, .004),
        ((0, -.393, 1.664), .063, .0028),
    ], royal, 40)
    for side in (-1, 1):
        bead("Helmet accent • red", [
            (side * .103, -.235, 1.633), (side * .115, -.203, 1.658),
            (side * .119, -.175, 1.688), (side * .098, -.167, 1.731),
        ], .006, red)
        bead("Helmet accent • gold", [
            (side * .107, -.202, 1.629), (side * .118, -.180, 1.655),
            (side * .121, -.149, 1.680), (side * .101, -.131, 1.727),
        ], .0035, gold)
        ellipsoid("Helmet • visor fastening", (side * .112, -.240, 1.667), (.008, .011, .011), rubber)


def goggles():
    lens_points = [
        (-.103, -.280, 1.591, .0005, .014), (-.088, -.303, 1.589, .0035, .036),
        (-.060, -.314, 1.590, .0045, .040), (-.030, -.320, 1.595, .006, .035),
        (0, -.325, 1.604, .0065, .026), (.030, -.320, 1.595, .006, .035),
        (.060, -.314, 1.590, .0045, .040), (.088, -.303, 1.589, .0035, .036),
        (.103, -.280, 1.591, .0005, .014),
    ]
    upper_rim = [(x, y + .005, z + height) for x, y, z, _, height in lens_points]
    lower_rim = [(x, y + .005, z - height) for x, y, z, _, height in reversed(lens_points)]
    bead("Goggles • black TPU gasket", upper_rim + lower_rim, .0058, rubber, True)
    sleeve("Goggles • lightly smoked lens",
           [((x, y, z), depth, height) for x, y, z, depth, height in lens_points],
           amber, 36, (0, 1, 0))
    for side in (-1, 1):
        sleeve("Goggles • elastic band", [
            ((side * .096, -.287, 1.592), .017, .005),
            ((side * .123, -.233, 1.606), .017, .005),
            ((side * .123, -.167, 1.622), .017, .005),
            ((side * .116, -.107, 1.637), .017, .005),
            ((side * .079, -.039, 1.654), .017, .005),
            ((0, -.021, 1.660), .017, .005),
        ], coal, 16, (0, 0, 1))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else [])
    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.object.delete(use_global=False)
    bpy.context.scene.unit_settings.system = "METRIC"

    global root, white, navy, royal, pale_blue, red, green, gold, rubber, coal
    global skin, lip, hair, eye_white, iris, silver, amber
    root = bpy.data.objects.new("Loïc Bruni • Rider01", None)
    root["neutral_stature_m"] = 1.81
    root["asset_status"] = "Static race-kit likeness study"
    root["reference"] = "https://www.redbull.com/us-en/athlete/lo%C3%AFc-bruni"
    bpy.context.collection.objects.link(root)

    white = material("Warm white stretch polyester", (.83, .85, .87), .74, woven=True)
    navy = material("Midnight blue ripstop", (.018, .032, .067), .78, woven=True)
    royal = material("Racing blue", (.026, .139, .379), .56)
    pale_blue = material("Reflective blue trim", (.11, .30, .49), .52)
    red = material("Scarlet laminate", (.67, .023, .025), .48)
    green = material("Jersey • leaf green", (.025, .36, .142), .78)
    gold = material("Helmet • signal yellow", (.94, .49, .035), .47)
    rubber = material("Soft black TPU and rubber", (.014, .016, .018), .72)
    coal = material("Graphite abrasion fabric", (.040, .046, .054), .76, woven=True)
    skin = material("Light peach complexion", (.47, .243, .16), .52)
    lip = material("Mouth • muted rose shadow", (.241, .083, .068), .56)
    hair = material("Warm dark brunette", (.054, .029, .018), .69)
    eye_white = material("Eye • sclera", (.62, .59, .54), .37)
    iris = material("Eye • grey brown hazel", (.122, .105, .074), .35)
    silver = material("Helmet • metallic silver laminate", (.63, .69, .76), .29, metallic=.28)
    amber = material("Goggles • blonde smoke", (.68, .46, .26), .21, opacity=.31)

    jersey()
    leggings()
    arms()
    head()
    protective_helmet()
    goggles()

    # Move the scene root so the lowest sole sits exactly on the meter-grid origin.
    bpy.context.view_layer.update()
    low_z = min((obj.matrix_world @ v.co).z for obj in root.children for v in obj.data.vertices)
    root.location.z = -low_z
    args.output.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.export_scene.gltf(filepath=str(args.output.resolve()), export_format="GLB", export_extras=True)


if __name__ == "__main__":
    main()
