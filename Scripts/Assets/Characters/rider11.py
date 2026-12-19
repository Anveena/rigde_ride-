"""尽墨for车, Rider11. Unrigged likeness study, with meters and a -Y forward axis.

Reference: Research/Characters/Promoters/尽墨for车/01-user-promoter-portrait.png.
Surface colors and geometry are authored here. The reference is not a texture.
Height, occluded jaw, body depth, back and footwear are provisional.
"""

import argparse
from array import array
import math
from pathlib import Path
import random
import sys

import bpy
from mathutils import Vector


NAME = "尽墨for车"
TAU = math.tau
RNG = random.Random(11)


def create_material(name, color, roughness, *, texture=0.0, scale=100.0, skin=0.0):
    mat = bpy.data.materials.new(name)
    mat.diffuse_color = (*color, 1)
    mat.use_nodes = True
    tree = mat.node_tree
    shader = next((node for node in tree.nodes if node.type == "BSDF_PRINCIPLED"), None)
    if shader is None:
        shader = tree.nodes.new("ShaderNodeBsdfPrincipled")
        output = next((node for node in tree.nodes if node.type == "OUTPUT_MATERIAL"), None)
        if output is None:
            output = tree.nodes.new("ShaderNodeOutputMaterial")
        tree.links.new(shader.outputs["BSDF"], output.inputs["Surface"])
    shader.inputs["Base Color"].default_value = (*color, 1)
    shader.inputs["Roughness"].default_value = roughness
    if skin:
        shader.inputs["Subsurface Weight"].default_value = skin
        shader.inputs["Subsurface Radius"].default_value = (1.0, 0.46, 0.29)
        shader.inputs["Subsurface Scale"].default_value = 0.008
    if texture:
        noise = tree.nodes.new("ShaderNodeTexNoise")
        noise.inputs["Scale"].default_value = scale
        noise.inputs["Detail"].default_value = 2
        coord = tree.nodes.new("ShaderNodeTexCoord")
        tree.links.new(coord.outputs["Object"], noise.inputs["Vector"])
        bump = tree.nodes.new("ShaderNodeBump")
        bump.inputs["Strength"].default_value = 0.19
        bump.inputs["Distance"].default_value = texture
        tree.links.new(noise.outputs["Fac"], bump.inputs["Height"])
        tree.links.new(bump.outputs["Normal"], shader.inputs["Normal"])
    return mat


def make_mesh(name, points, faces, mat, root):
    data = bpy.data.meshes.new(name)
    data.from_pydata(points, [], faces)
    data.update()
    obj = bpy.data.objects.new(name, data)
    bpy.context.collection.objects.link(obj)
    obj.parent = root
    obj.data.materials.append(mat)
    for face in data.polygons:
        face.use_smooth = True
    return obj


def add_curves(name, paths, mat, root, radius=0.001, resolution=2):
    data = bpy.data.curves.new(name, "CURVE")
    data.dimensions = "3D"
    data.resolution_u = 1
    data.bevel_depth = radius
    data.bevel_resolution = resolution
    for path in paths:
        spline = data.splines.new("POLY")
        spline.points.add(len(path) - 1)
        for control, coordinates in zip(spline.points, path):
            x, y, z, width = coordinates
            control.co = (x, y, z, 1.0)
            control.radius = width
    obj = bpy.data.objects.new(name, data)
    bpy.context.collection.objects.link(obj)
    obj.parent = root
    obj.data.materials.append(mat)
    return obj


def interpolate(stations, at):
    """Cubic smooth interpolation between measured or provisional stations."""
    if at <= stations[0][0]:
        return stations[0][1:]
    if at >= stations[-1][0]:
        return stations[-1][1:]
    for j, (end, *_) in enumerate(stations[1:], start=1):
        if at <= end:
            break
    previous, start = stations[max(0, j - 2)], stations[j - 1]
    finish, following = stations[j], stations[min(j + 1, len(stations) - 1)]
    dt = finish[0] - start[0]
    t = (at - start[0]) / dt
    blend = 3 * t * t - 2 * t ** 3
    result = []
    for i in range(1, len(start)):
        a = (finish[i] - previous[i]) / (finish[0] - previous[0]) * dt
        b = (following[i] - start[i]) / (following[0] - start[0]) * dt
        result.append((1 - blend) * start[i] + blend * finish[i]
                      + (t ** 3 - 2 * t * t + t) * a + (t ** 3 - t * t) * b)
    return result


def loft(name, zmin, zmax, position, mat, root, *, steps=48, sides=64, closed=True, ends=True):
    points = [
        position(zmin + (zmax - zmin) * row / steps, col / (sides if closed else sides - 1))
        for row in range(steps + 1)
        for col in range(sides)
    ]
    quads = [(r * sides + c, r * sides + (c + 1) % sides,
              (r + 1) * sides + (c + 1) % sides, (r + 1) * sides + c)
             for r in range(steps) for c in range(sides if closed else sides - 1)]
    if closed and ends:
        quads += [tuple(reversed(range(sides))), tuple(range(steps * sides, (steps + 1) * sides))]
    return make_mesh(name, points, quads, mat, root)


def swell(x, z, cx, cz, sx, sz):
    return math.exp(-((x - cx) / sx) ** 2 - ((z - cz) / sz) ** 2)


# z, half width, front, back. The back, jaw tip and lower-neck stations are approximate.
HEAD = (
    (1.490, .015, -.032, .033), (1.498, .038, -.053, .051),
    (1.510, .057, -.061, .062), (1.532, .070, -.063, .071),
    (1.554, .076, -.069, .080), (1.580, .083, -.071, .088),
    (1.604, .081, -.070, .092), (1.631, .081, -.071, .094),
    (1.658, .079, -.068, .091), (1.687, .074, -.059, .084),
    (1.713, .060, -.042, .069), (1.729, .034, -.012, .045),
    (1.738, .004, .014, .020),
)


def sculpt_offset(x, z):
    """Facial relief in depth. Positive values recess, negative values protrude."""
    displacement = 0.0
    for side in (-1, 1):
        displacement += .0085 * swell(x, z, side * .036, 1.604, .020, .011)
        displacement -= .0038 * swell(x, z, side * .038, 1.622, .023, .007)
        displacement -= .0064 * swell(x, z, side * .046, 1.585, .019, .014)
        displacement -= .0095 * swell(x, z, side * .014, 1.5725, .008, .006)
        displacement += .0018 * swell(x, z, side * .031, 1.558, .007, .015)
    displacement -= .014 * swell(x, z, 0, 1.599, .012, .023)
    displacement -= .022 * swell(x, z, 0, 1.577, .012, .008)
    displacement -= .012 * swell(x, z, 0, 1.570, .006, .007)
    displacement -= .0045 * swell(x, z, 0, 1.546, .022, .011)
    displacement -= .0042 * swell(x, z, 0, 1.512, .029, .011)
    return displacement


def front_of_face(x, z):
    radius, front, back = interpolate(HEAD, z)
    cos = math.sqrt(max(0.0, 1.0 - (x / radius) ** 2))
    return (front + back) * .5 + (front - back) * .5 * cos + sculpt_offset(x, z) * cos ** 5


def face_position(z, turn):
    radius, front, back = interpolate(HEAD, z)
    a = TAU * turn
    x = radius * math.sin(a)
    cos = math.cos(a)
    y = (front + back) * .5 + (front - back) * .5 * cos + sculpt_offset(x, z) * max(0.0, cos) ** 5
    return (x, y, z)


def add_skin_variation(head):
    mat = head.data.materials[0].copy()
    mat.name = "脸部自然色差"
    head.data.materials[0] = mat
    tint = head.data.color_attributes.new(name="SkinColor", type="FLOAT_COLOR", domain="POINT")
    base = mat.diffuse_color
    for vert in head.data.vertices:
        x, y, z = vert.co
        front = min(1, max(0, -y / .061))
        cheek = front * (swell(x, z, -.046, 1.576, .025, .020) + swell(x, z, .046, 1.576, .025, .020))
        lower_eye = front * (swell(x, z, -.038, 1.593, .020, .005) + swell(x, z, .038, 1.593, .020, .005))
        nose = front * swell(x, z, 0, 1.572, .019, .011)
        jaw = front * swell(x, z, 0, 1.527, .029, .023)
        soft = .012 * math.sin(z * 237 + x * 111) * math.sin(x * 164 - z * 122)
        tint.data[vert.index].color = (
            max(0, base[0] * (1 + .078 * cheek + .033 * nose - .071 * lower_eye - .069 * jaw + soft)),
            max(0, base[1] * (1 - .050 * cheek - .065 * nose - .095 * lower_eye - .039 * jaw + soft)),
            max(0, base[2] * (1 - .022 * cheek - .041 * nose - .077 * lower_eye - .011 * jaw + soft)),
            1.0,
        )
    shader = next(node for node in mat.node_tree.nodes if node.type == "BSDF_PRINCIPLED")
    attribute = mat.node_tree.nodes.new("ShaderNodeVertexColor")
    attribute.layer_name = tint.name
    mat.node_tree.links.new(attribute.outputs["Color"], shader.inputs["Base Color"])


def patch_on_face(name, perimeter, middle, mat, root, *, bulge=0.0007, steps=10):
    """Closed contour in the XZ plane, with depth following the underlying face."""
    cx, cz = middle
    vertices = [(cx, front_of_face(cx, cz) - bulge - 0.00032, cz)]
    faces = []
    sides = len(perimeter)
    for row in range(1, steps + 1):
        r = row / steps
        for x, z in perimeter:
            x = cx + (x - cx) * r
            z = cz + (z - cz) * r
            y = front_of_face(x, z) - .00032 - bulge * (1 - r * r)
            vertices.append((x, y, z))
    for i in range(sides):
        after = (i + 1) % sides
        faces.append((0, 1 + i, 1 + after))
        for r in range(steps - 1):
            a = 1 + r * sides
            b = a + sides
            faces.append((a + i, b + i, b + after, a + after))
    return make_mesh(name, vertices, faces, mat, root)


def paint_eyeball(obj, middle, zmid, length, side, sclera):
    """Generate pigment on a single eye surface, avoiding intersecting iris shells."""
    width, height = 192, 72
    uv = obj.data.uv_layers.new(name="UVMap")
    z_span = .012
    for loop in obj.data.loops:
        x, _, z = obj.data.vertices[loop.vertex_index].co
        uv.data[loop.index].uv = ((x - middle) / (2 * length) + .5, (z - zmid) / z_span + .5)
    image = bpy.data.images.new("自然棕色眼部纹理 " + str(side), width=width, height=height, alpha=False)
    pixels = array("f")
    for j in range(height):
        z = (j / (height - 1) - .5) * z_span
        for i in range(width):
            x = (i / (width - 1) - .5) * 2 * length
            dx, dz = x + side * .0011, z - .00005
            radius = math.hypot(dx, dz)
            angle = math.atan2(dz, dx)
            shade = .70 + .24 * math.exp(-((z + .0005) / .0048) ** 2) - .16 * (abs(x) / length) ** 4
            white = (shade * .58, shade * .497, shade * .437)
            detail = .80 + .10 * math.sin(angle * 41 + radius * 583) + .10 * math.cos(angle * 59 - radius * 304)
            amber = math.exp(-((radius - .0038) / .0015) ** 2) * detail
            pigment = (.015 + .048 * amber, .008 + .030 * amber, .0044 + .021 * amber)
            iris = min(1.0, max(0.0, (.00615 - radius) / .00045))
            pupil = min(1.0, max(0.0, (.00301 - radius) / .00027))
            pigment = tuple(c * (1 - pupil) + .005 * pupil for c in pigment)
            pixels.extend((*((white[k] * (1 - iris) + pigment[k] * iris) ** (1 / 2.2) for k in range(3)), 1.0))
    image.pixels.foreach_set(pixels)
    image.pack()
    mat = sclera.copy()
    mat.name = "眼部生成色素 " + str(side)
    shader = next(node for node in mat.node_tree.nodes if node.type == "BSDF_PRINCIPLED")
    texture = mat.node_tree.nodes.new("ShaderNodeTexImage")
    texture.image = image
    mat.node_tree.links.new(texture.outputs["Color"], shader.inputs["Base Color"])
    obj.data.materials[0] = mat


def face_paint(root, materials):
    base, sclera, lid, brows, lips, crease = materials
    for side in (-1, 1):
        middle = side * .0355
        zmid = 1.6048 - (0.00045 if side < 0 else 0)
        length = .0149

        upper_height = .00435
        lower_height = .00305

        def eye_centerline(u):
            return zmid + u * side * .00062

        def eye_depth(x, z, offset=0.0):
            u = (x - middle) / length
            delta = z - eye_centerline(u)
            h = delta / (upper_height if delta >= 0 else lower_height)
            bulge = .0036 * max(0, 1 - u * u - h * h)
            return front_of_face(x, z) - .00055 - bulge - offset

        def eye_contour(a):
            h = math.sin(a)
            u = math.cos(a)
            return middle + length * u, eye_centerline(u) + (upper_height if h > 0 else lower_height) * h

        eye = patch_on_face("眼白", [eye_contour(TAU * i / 64) for i in range(64)], (middle, zmid),
                            sclera, root, steps=13)
        for vertex in eye.data.vertices:
            vertex.co.y = eye_depth(vertex.co.x, vertex.co.z)
        eye.data.update()
        paint_eyeball(eye, middle, zmid, length, side, sclera)

        for upper in (True, False):
            outline = []
            for i in range(37):
                a = math.pi * i / 36 * (1 if upper else -1)
                x, z = eye_contour(a)
                outline.append((x, eye_depth(x, z, .00037), z,
                                .31 + (.83 if upper else .49) * math.sin(math.pi * i / 36)))
            add_curves("上睑" if upper else "下睑", [outline], lid if upper else base, root,
                       radius=.00083 if upper else .00095)

        trace = []
        for i in range(26):
            u = i / 25
            x = side * (.0168 + u * .0342)
            z = 1.623 + .0029 * math.sin(u * math.pi * .99) - .0033 * u
            trace.append((x, front_of_face(x, z) - .0010, z, .19 + .81 * math.sin(math.pi * u) ** .7))
        add_curves("眉形", [trace], brows, root, radius=.00184)
        threads = []
        for i in range(51):
            u = i / 50
            x = side * (.0168 + u * .0342)
            z = 1.6227 + .0029 * math.sin(u * math.pi * .99) - .0033 * u
            path = []
            for j in range(4):
                h = j / 3
                xx = x + side * .0016 * h
                zz = z - .00135 + (.0025 - .0015 * u) * h
                path.append((xx, front_of_face(xx, zz) - .00165, zz, 1 - h * .8))
            threads.append(path)
        add_curves("眉毛细丝", threads, brows, root, radius=.00013, resolution=1)

        cx, cz = side * .012, 1.568
        perimeter = [(cx + math.cos(a * TAU / 32) * .0040,
                      cz + math.sin(a * TAU / 32) * .00168 + side * math.cos(a * TAU / 32) * .0008)
                     for a in range(32)]
        patch_on_face("鼻孔阴影", perimeter, (cx, cz), crease, root, bulge=.00046)

    def mouth_edge(u, upper):
        width = .0215
        base_z = 1.5390 - .00038 * abs(u) - .0008 * abs(u) ** 2
        arch = max(0, 1 - abs(u) ** 2) ** .8
        if upper:
            amount = .0031 + .00116 * math.exp(-((abs(u) - .27) / .19) ** 2)
        else:
            amount = -.00458 + .00095 * u ** 2
        return width * u, base_z + arch * amount

    contours = [mouth_edge(math.cos(TAU * i / 72), i < 36) for i in range(72)]
    patch_on_face("暂定嘴唇", contours, (0.0, 1.539), lips, root, bulge=.00125)
    split = []
    for i in range(47):
        u = -1 + 2 * i / 46
        x = .0208 * u
        z = 1.5390 - .00038 * abs(u) - .0008 * abs(u) ** 2 - .00073 * math.exp(-(u / .22) ** 2)
        split.append((x, front_of_face(x, z) - .00162, z, .1 + .85 * (1 - abs(u))))
    add_curves("闭合唇线", [split], crease, root, radius=.0006)


def ear_model(root, base, hollow, crease):
    for side in (-1, 1):
        points = []
        for ring in range(15):
            r = ring / 14
            for col in range(48):
                angle = TAU * col / 48
                vertical = math.sin(angle)
                horizontal = math.cos(angle)
                x = (.081 + .0119 * r * horizontal + .0045 * r * vertical)
                y = -.002 + .015 * (r ** 2) + .006 * r * vertical
                z = 1.582 + .0252 * vertical * r
                points.append((side * x, y, z))
        faces = [(r * 48 + c, r * 48 + (c + 1) % 48,
                  (r + 1) * 48 + (c + 1) % 48, (r + 1) * 48 + c)
                 for r in range(14) for c in range(48)]
        ear = make_mesh("耳廓", points, faces, base, root)
        ear.data.materials.append(hollow)
        for face in ear.data.polygons:
            if face.index < 8 * 48:
                face.material_index = 1
        rim = [(x, y - .0010, z, .77 + .23 * math.sin(TAU * i / 48))
               for i, (x, y, z) in enumerate(points[-48:] + points[-48:-47])]
        add_curves("耳轮", [rim], base, root, radius=.002)
        inner = [(side * x, y, z, r) for x, y, z, r in
                 ((.083, .004, 1.565, .4), (.086, -.001, 1.573, .9), (.089, -.001, 1.580, 1),
                  (.087, .003, 1.588, 1), (.085, .007, 1.595, .45), (.084, .009, 1.597, .1))]
        add_curves("对耳轮", [inner], base, root, radius=.0020)
        add_curves("耳甲阴影", [[(side * .081, -.005, 1.574, .8),
                                 (side * .084, -.005, 1.578, 1),
                                 (side * .084, -.003, 1.582, .35)]], crease, root, radius=.0027)


def hair_position(turn, elevation, lift=0.0):
    theta = TAU * turn
    front = max(0, math.cos(theta))
    back = max(0, -math.cos(theta))
    side = abs(math.sin(theta))
    forehead = min(1, max(0, (front - .39) / .52))
    forehead = forehead * forehead * (3 - 2 * forehead)
    hairline = 1.624 + .0475 * forehead - .021 * back ** 2
    hairline += .009 * math.sin(theta * 1.2) * front ** 2 - .008 * side ** 5
    hairline += (.00175 * math.sin(theta * 13) + .00138 * math.sin(theta * 23)) * (front + .12)
    z0 = hairline + (1.737 - hairline) * elevation
    radius, yfront, yback = interpolate(HEAD, z0)
    thickness = math.sin(elevation * math.pi) ** .43
    width = radius + .0060 * thickness
    z = z0 + .020 * elevation ** .95 * (1 - .20 * front * math.sin(theta))
    x = math.sin(theta) * width - .014 * elevation ** 2
    y = (yfront + yback) * .5 + ((yfront - yback) * .5 - .0069 * thickness) * math.cos(theta)
    y -= .0061 * front * math.sin(elevation * math.pi) ** 2
    offset = .00086 * math.sin(19 * theta + elevation * 7) * math.sin(math.pi * elevation)
    x += math.sin(theta) * (offset + lift) * (1 - elevation)
    y -= math.cos(theta) * (offset + lift) * (1 - elevation)
    return (x, y, z + lift * math.sqrt(elevation))


def hair_model(root, cap_mat, strand_mat, soft_mat):
    loft("侧分短发主形", 0.0, 1.0, lambda z, u: hair_position(u, z), cap_mat, root, steps=43, sides=112)
    dark_paths, soft_paths = [], []
    for i in range(719):
        origin = i / 719 + RNG.uniform(-.00045, .00045)
        theta = TAU * origin
        face = max(0.0, math.cos(theta))
        start = RNG.uniform(.006, .24) if i % 5 else RNG.uniform(.19, .61)
        finish = RNG.uniform(.75, .978)
        path = []
        for j in range(16):
            t = j / 15
            v = start + (finish - start) * t
            u = origin + (.06 + .06 * face) * math.sin(t * math.pi / 2)
            x, y, z = hair_position(u, v, .00056 + .00047 * face)
            weight = .59 + .39 * math.sin(math.pi * t)
            path.append((x, y, z, weight * (1 - .75 * t ** 4)))
        (soft_paths if i % 5 == 0 else dark_paths).append(path)
    add_curves("短发梳理方向", dark_paths, strand_mat, root, radius=.00023, resolution=1)
    add_curves("发束掠射高光", soft_paths, soft_mat, root, radius=.00015, resolution=1)
    fringe = []
    for i in range(35):
        bias = i / 35
        path = []
        for j in range(12):
            t = j / 11
            x = -.007 + .017 * bias - (.016 + .006 * bias) * t ** 1.28
            z = 1.683 - t * (.024 + .009 * bias)
            y = front_of_face(x, z) - .0015 - .0042 * (1 - t)
            path.append((x, y, z, .9 - .82 * t ** 2))
        fringe.append(path)
    add_curves("额前短碎发", fringe, strand_mat, root, radius=.00031, resolution=2)


def round_cloth(name, stations, mat, root, folds=0.0, sides=56):
    def position(z, turn):
        cx, cy, rx, ry = interpolate(stations, z)
        a = TAU * turn
        fit = 1 + folds * (0.49 * math.sin(z * 103 + a * 5) * math.sin(a * 5 - z * 17)
                           + .31 * math.sin(z * 173 + a * 9) + .27 * math.sin(a * 7 + z * 39))
        return cx + rx * fit * math.sin(a), cy - ry * fit * math.cos(a), z
    return loft(name, stations[0][0], stations[-1][0], position, mat, root, steps=53, sides=sides)


def body_model(root, mats):
    skin, shirt, jacket, stitch, lining, knit, pants, footwear, rubber = mats
    round_cloth("颈部", ((1.375, 0, .026, .047, .048), (1.411, 0, .024, .052, .047),
                       (1.463, 0, .024, .042, .047), (1.513, 0, .031, .048, .045)), skin, root)
    round_cloth("黑色圆领打底", (
        (.867, 0, .022, .164, .104), (1.00, 0, .024, .163, .107),
        (1.15, 0, .022, .174, .114), (1.30, 0, .025, .199, .117),
        (1.374, 0, .027, .202, .099), (1.408, 0, .030, .133, .075),
        (1.435, 0, .022, .052, .055)), shirt, root, folds=.037)
    paths = []
    for height in (0, .0024, .0047):
        paths.append([(.055 * math.sin(TAU * i / 82), .024 - .054 * math.cos(TAU * i / 82),
                       1.431 + height - .012 * max(0, math.cos(TAU * i / 82)), 1.0) for i in range(83)])
    add_curves("打底圆领罗纹", paths, knit, root, radius=.0015)
    jacket_stations = (
        (.839, .022, .179, .122, .66), (.875, .024, .196, .132, .64),
        (.984, .026, .189, .130, .56), (1.113, .024, .204, .125, .51),
        (1.252, .024, .225, .131, .47), (1.348, .025, .232, .123, .34),
        (1.395, .024, .204, .101, .39), (1.437, .029, .128, .078, .41),
        (1.471, .028, .069, .058, .63),
    )

    def jacket_position(z, u):
        cy, rx, ry, open_angle = interpolate(jacket_stations, z)
        a = open_angle + (TAU - 2 * open_angle) * u + .014 * math.sin(z * 32) * math.cos(math.pi * u)
        ripples = .017 * math.sin(a * 13 + z * 55) + .013 * math.sin(a * 8 - z * 100)
        ripples += .031 * math.sin(a * 3 + 28 * z) * max(0, math.cos(a)) * (1 - (z - .84) / .68)
        ripples *= (.64 + .36 * math.sin(math.pi * u))
        return (rx * (1 + ripples) * math.sin(a), cy - ry * (1 + ripples) * math.cos(a), z)

    shell = loft("敞开式深炭色连帽外套", .839, 1.471, jacket_position, jacket, root,
                 steps=84, sides=90, closed=False)
    wall = shell.modifiers.new("外套布料厚度", "SOLIDIFY")
    wall.thickness = .0034
    paths = []
    opening = []
    for side, u in ((1, 0.014), (-1, 0.986)):
        for offset in (0.0, 0.0028):
            trace = []
            for i in range(77):
                z = .842 + .624 * i / 76
                x, y, _ = jacket_position(z, u)
                trace.append((x - side * offset, y - .0018, z, 1.0))
            opening.append(trace)
        for h in (0, .0055, .011, .0165):
            trace = []
            for i in range(90):
                x, y, z = jacket_position(.846 + h, i / 89)
                trace.append((x * 1.005, .025 + (y - .025) * 1.007, z, 1))
            paths.append(trace)
        for pocket in (0.119, .145):
            trace = []
            for i in range(23):
                t = i / 22
                z = .967 + .109 * t
                x = side * (pocket + .047 * t)
                cy, rx, ry, _ = interpolate(jacket_stations, z)
                y = cy - ry * math.sqrt(max(0, 1 - (x / rx) ** 2)) - .005
                trace.append((x, y, z, .47 + .53 * math.sin(t * math.pi)))
            paths.append(trace)
    add_curves("外套下摆与斜插袋窄缝", paths, stitch, root, radius=.00145)
    add_curves("开合襟边厚缝", opening, lining, root, radius=.00155)
    for side in (-1, 1):
        trail = []
        for i in range(57):
            u = i / 56
            a = .20 + 2.88 * u
            x = side * (.085 + .039 * (1 - u)) * math.sin(a)
            y = .040 - (.081 if side > 0 else .076) * math.cos(a) + .046 * math.sin(math.pi * u) ** 2
            z = 1.421 + .053 * math.sin(math.pi * u) - .014 * u
            trail.append((x, y, z, .19 + .79 * math.sin(math.pi * u)))
        add_curves("落于领后的连帽折叠", [trail], lining, root, radius=.0107, resolution=4)
        round_cloth("连帽外套袖身", (
            (.805, side * .284, -.018, .045, .045), (.849, side * .287, -.008, .053, .056),
            (.924, side * .278, .030, .067, .071), (1.025, side * .272, .040, .077, .079),
            (1.146, side * .253, .030, .079, .087), (1.268, side * .226, .029, .084, .085),
            (1.341, side * .204, .026, .075, .077), (1.389, side * .193, .026, .039, .053)),
            jacket, root, folds=.065)
        round_cloth("罗纹束口", (
            (.782, side * .283, -.024, .037, .036), (.809, side * .284, -.018, .043, .047),
            (.833, side * .287, -.014, .048, .047)), knit, root, folds=.035, sides=44)

        round_cloth("暂定自然垂手", (
            (.697, side * .280, -.046, .024, .019), (.727, side * .280, -.053, .034, .022),
            (.769, side * .282, -.042, .029, .023), (.796, side * .283, -.026, .026, .022)),
            skin, root, sides=42)
        for digit in range(4):
            x = side * (.262 + .0135 * digit)
            z = .691 - .008 * math.sin(digit / 3 * math.pi) + (.008 if digit == 3 else 0)
            round_cloth("自然弯曲指尖", (
                (z - .018, x + side * .002, -.060, .004, .006),
                (z - .01, x + side * .003, -.069, .009, .008),
                (z + .008, x + side * .002, -.068, .008, .010),
                (.729, x, -.052, .0083, .009)), skin, root, sides=22)
        round_cloth("自然弯曲拇指", ((.711, side * .242, -.068, .007, .007),
                                  (.737, side * .246, -.078, .010, .012),
                                  (.767, side * .259, -.053, .011, .012)), skin, root, sides=22)

    round_cloth("暂定裤腰和臀部", ((.751, 0, .047, .166, .113), (.800, 0, .040, .182, .113),
                                  (.867, 0, .030, .180, .114), (.931, 0, .023, .167, .106)),
                pants, root, folds=.06)
    for side in (-1, 1):
        round_cloth("暂定深色直筒裤腿", (
            (.072, side * .124, .034, .052, .055), (.13, side * .123, .033, .058, .062),
            (.243, side * .114, .038, .057, .066), (.361, side * .112, .026, .067, .071),
            (.470, side * .107, .020, .068, .078), (.583, side * .099, .025, .079, .085),
            (.728, side * .092, .041, .088, .096), (.799, side * .087, .041, .088, .091)),
            pants, root, folds=.06)
        for ox in (-.035, .038):
            trace = []
            for i in range(50):
                u = i / 49
                z = .102 + .641 * u
                x = side * (.124 - .028 * u + ox * (1 + .2 * u))
                y = -.013 - .011 * math.sin(math.pi * u)
                trace.append((x, y, z, .55))
            add_curves("裤腿外侧缝", [trace], pants, root, radius=.0013)
        round_cloth("中性鞋面替代", (
            (.025, side * .126, -.036, .060, .139), (.043, side * .126, -.032, .059, .136),
            (.063, side * .127, -.010, .056, .111), (.088, side * .128, .033, .051, .071),
            (.119, side * .126, .042, .047, .047)), footwear, root)
        round_cloth("中性鞋底替代", (
            (.000, side * .126, -.032, .055, .132), (.006, side * .126, -.036, .062, .138),
            (.021, side * .126, -.036, .064, .143), (.033, side * .126, -.036, .060, .139)),
            rubber, root)
        paths = []
        for i in range(5):
            y = -.084 + i * .016
            z = .065 + i * .0071
            x = side * .126
            paths.append([(x - .024, y, z, 1), (x, y + .004, z + .007, .91),
                          (x + .024, y - .003, z, 1)])
        add_curves("中性鞋带替代", paths, lining, root, radius=.00175)


def create_rider():
    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.object.delete(use_global=False)
    scene = bpy.context.scene
    scene.unit_settings.system = "METRIC"
    root = bpy.data.objects.new("Rider11 | " + NAME, None)
    bpy.context.collection.objects.link(root)
    root.empty_display_type = "PLAIN_AXES"
    root["character_id"] = "Rider11"
    root["character_name"] = NAME
    root["role"] = "推广员 · EX"
    root["review"] = "单张镜像参考。头形侧背、下巴、下装、全身比例和鞋为暂定。静态、未绑定。"
    root["reference"] = "Research/Characters/Promoters/尽墨for车/01-user-promoter-portrait.png"

    skin = create_material("暖中性色皮肤", (.343, .176, .104), .49, texture=.00030, scale=913, skin=.087)
    ear = create_material("耳内较暖肤色", (.294, .142, .083), .53, skin=.081)
    sclera = create_material("眼白自然象牙色", (.60, .539, .462), .26)
    eyelid = create_material("上眼睑边缘", (.195, .085, .047), .58, skin=.05)
    brow = create_material("眉毛自然黑", (.025, .015, .010), .66)
    lip = create_material("暂定唇色", (.355, .142, .112), .48, texture=.00023, scale=320, skin=.10)
    crease = create_material("面部凹陷暖阴影", (.101, .046, .031), .72)
    cap = create_material("自然黑短发主形", (.0092, .0067, .0049), .49, texture=.00047, scale=310)
    hair = create_material("自然黑短发发束", (.012, .0088, .0061), .48)
    reflection = create_material("发束温和高光", (.0192, .014, .010), .49)
    for hair_surface in (cap, hair, reflection):
        shader = next(node for node in hair_surface.node_tree.nodes if node.type == "BSDF_PRINCIPLED")
        shader.inputs["Specular IOR Level"].default_value = .22
    shirt = create_material("黑色无标打底", (.011, .011, .010), .87, texture=.00023, scale=362)
    jacket = create_material("深炭色连帽外套", (.019, .019, .017), .82, texture=.00036, scale=371)
    stitch = create_material("衣缝", (.024, .023, .020), .83)
    lining = create_material("内衬及襟边", (.018, .017, .015), .84, texture=.00028, scale=310)
    knit = create_material("耐磨罗纹", (.016, .016, .014), .86, texture=.00025, scale=399)
    pants = create_material("暂定深色长裤", (.032, .031, .028), .83, texture=.00026, scale=313)
    shoe = create_material("暂定鞋面", (.030, .030, .029), .77, texture=.00036, scale=352)
    rubber = create_material("暂定鞋底", (.017, .017, .016), .69)

    head = loft("头脸 · 单视图解读", HEAD[0][0], HEAD[-1][0], face_position, skin, root,
                steps=149, sides=172)
    add_skin_variation(head)
    face_paint(root, (skin, sclera, eyelid, brow, lip, crease))
    ear_model(root, skin, ear, crease)
    hair_model(root, cap, hair, reflection)
    body_model(root, (skin, shirt, jacket, stitch, lining, knit, pants, shoe, rubber))

    for obj in root.children:
        if obj.type != "MESH":
            continue
        bpy.ops.object.select_all(action="DESELECT")
        obj.select_set(True)
        bpy.context.view_layer.objects.active = obj
        bpy.ops.object.mode_set(mode="EDIT")
        bpy.ops.mesh.select_all(action="SELECT")
        bpy.ops.mesh.normals_make_consistent(inside=False)
        bpy.ops.object.mode_set(mode="OBJECT")
    bpy.ops.object.select_all(action="DESELECT")
    bpy.context.view_layer.objects.active = root
    return root


def camera(scene, name, location, target, lens):
    data = bpy.data.cameras.new(name)
    obj = bpy.data.objects.new(name, data)
    scene.collection.objects.link(obj)
    obj.location = location
    obj.rotation_euler = (Vector(target) - obj.location).to_track_quat("-Z", "Y").to_euler()
    data.lens = lens
    return obj


def enable_review_scene():
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.samples = 36
    scene.cycles.use_denoising = True
    scene.render.resolution_x = 840
    scene.render.resolution_y = 960
    scene.render.resolution_percentage = 100
    scene.view_settings.view_transform = "AgX"
    scene.world.use_nodes = True
    world_tree = scene.world.node_tree
    world = next((node for node in world_tree.nodes if node.type == "BACKGROUND"), None)
    if world is None:
        world = world_tree.nodes.new("ShaderNodeBackground")
        output = next((node for node in world_tree.nodes if node.type == "OUTPUT_WORLD"), None)
        if output is None:
            output = world_tree.nodes.new("ShaderNodeOutputWorld")
        world_tree.links.new(world.outputs[0], output.inputs["Surface"])
    world.inputs[0].default_value = (.105, .100, .093, 1)
    world.inputs[1].default_value = .36

    def light(name, position, target, power, size, color):
        data = bpy.data.lights.new(name, "AREA")
        data.shape = "DISK"
        data.energy = power
        data.size = size
        data.color = color
        obj = bpy.data.objects.new(name, data)
        scene.collection.objects.link(obj)
        obj.location = position
        obj.rotation_euler = (Vector(target) - obj.location).to_track_quat("-Z", "Y").to_euler()

    light("柔箱 · 主光", (-1.08, -1.55, 2.29), (0, 0, 1.38), 175, 1.13, (1, .90, .81))
    light("柔箱 · 补光", (.95, -1.06, 1.72), (0, 0, 1.37), 51, 1.02, (.88, .94, 1))
    light("边缘光", (.53, .82, 2.07), (0, 0, 1.40), 146, .84, (.89, .94, 1))
    floor_mat = create_material("评审台中性色", (.076, .080, .083), .87)
    backdrop = [(-15, -.018), (1.4, -.018)]
    for i in range(1, 18):
        angle = i * math.pi / (2 * 17)
        backdrop.append((1.4 + 2.4 * math.sin(angle), -.018 + 2.4 * (1 - math.cos(angle))))
    backdrop.append((3.8, 12.0))
    corners = [(x, y, z) for y, z in backdrop for x in (-12.0, 12.0)]
    faces = [(index + 1, index + 3, index + 2, index) for index in range(0, len(corners) - 2, 2)]
    make_mesh("无缝评审背景（不导出）", corners, faces, floor_mat, None)
    scene.camera = camera(scene, "人像正面评审", (.00, -1.88, 1.627), (0.0, -.005, 1.44), 93)
    camera(scene, "三分之四身形评审", (.93, -3.86, 1.74), (0, 0, .91), 66)
    for screen in bpy.data.screens:
        for area in screen.areas:
            if area.type == "VIEW_3D":
                space = area.spaces.active
                space.overlay.show_overlays = False
                space.shading.color_type = "MATERIAL"
                space.region_3d.view_location = (0, 0, 1.41)
                space.region_3d.view_rotation = scene.camera.rotation_euler.to_quaternion()
                space.region_3d.view_distance = .91
                space.region_3d.view_perspective = "PERSP"
    return scene


def export_gltf(root, path):
    # Save the Blender source before this conversion so hair and seams stay editable.
    names = [obj.name for obj in root.children if obj.type == "CURVE"]
    bpy.ops.object.select_all(action="DESELECT")
    for name in names:
        obj = bpy.data.objects[name]
        obj.select_set(True)
        bpy.context.view_layer.objects.active = obj
    if names:
        bpy.ops.object.convert(target="MESH")
    bpy.ops.object.select_all(action="DESELECT")
    root.select_set(True)
    for obj in root.children:
        obj.select_set(True)
    bpy.ops.export_scene.gltf(filepath=str(path), export_format="GLB", use_selection=True,
                              export_extras=True, export_cameras=False, export_lights=False)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--blend", type=Path)
    parser.add_argument("--review", type=Path)
    parser.add_argument("--body-review", type=Path)
    opts = parser.parse_args(sys.argv[sys.argv.index("--") + 1:])
    root = create_rider()
    scene = enable_review_scene()
    if opts.blend:
        opts.blend.parent.mkdir(parents=True, exist_ok=True)
        bpy.context.preferences.filepaths.save_version = 0
        bpy.ops.wm.save_as_mainfile(filepath=str(opts.blend.resolve()))
    if opts.review:
        opts.review.parent.mkdir(parents=True, exist_ok=True)
        scene.render.image_settings.file_format = "PNG"
        scene.render.filepath = str(opts.review.resolve())
        bpy.ops.render.render(write_still=True)
    if opts.body_review:
        opts.body_review.parent.mkdir(parents=True, exist_ok=True)
        scene.camera = bpy.data.objects["三分之四身形评审"]
        scene.render.image_settings.file_format = "PNG"
        scene.render.filepath = str(opts.body_review.resolve())
        bpy.ops.render.render(write_still=True)
    opts.output.parent.mkdir(parents=True, exist_ok=True)
    export_gltf(root, opts.output.resolve())


if __name__ == "__main__":
    main()
