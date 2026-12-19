"""S-Works Demo 11 S3, with the carbon/red finish in the supplied reference.

Reference dimensions and equipment:
https://www.specialized.com/ae/en/s-works-demo-11/p/4293955
https://www.specialized.com/is/en/demo-11-creator-story
https://support.specialized.com/kb/sp_en-us/content/ECV3-9462/Demo-11-Manuals-Weight-Limits-Torque-Specs

Mesh surfaces, tread and materials are constructed in Blender. Tire outer
radii and unpublished exterior section shapes are visual estimates. Coordinates
are in meters with -Y forward, X across the bike, and the ground at Z=0.
"""

import argparse
import math
from pathlib import Path
import sys

import bpy
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree


TEXTURE_ROOT = Path(__file__).resolve().parents[3] / "Assets/Vehicles/Bikes/Bike01/Textures"


def material(name, rgb, roughness, metallic=0.0):
    mat = bpy.data.materials.new(name)
    mat.diffuse_color = (*rgb, 1.0)
    nodes = mat.node_tree.nodes
    surface = next((node for node in nodes if node.type == "BSDF_PRINCIPLED"), None)
    if surface is None:
        surface = nodes.new("ShaderNodeBsdfPrincipled")
    output = next((node for node in nodes if node.type == "OUTPUT_MATERIAL"), None)
    if output is None:
        output = nodes.new("ShaderNodeOutputMaterial")
    mat.node_tree.links.new(surface.outputs["BSDF"], output.inputs["Surface"])
    surface.inputs["Base Color"].default_value = mat.diffuse_color
    surface.inputs["Roughness"].default_value = roughness
    surface.inputs["Metallic"].default_value = metallic
    return mat


def mesh(name, vertices, faces, mat, parent, smooth=True):
    data = bpy.data.meshes.new(name)
    data.from_pydata(vertices, [], faces)
    data.update()
    obj = bpy.data.objects.new(name, data)
    bpy.context.collection.objects.link(obj)
    obj.parent = parent
    data.materials.append(mat)
    for polygon in data.polygons:
        polygon.use_smooth = smooth
    return obj


def carbon_finish(name):
    mat = material(name, (.070, .063, .055), .36, .18)
    texture = mat.node_tree.nodes.new("ShaderNodeTexImage")
    texture.image = bpy.data.images.load(str(TEXTURE_ROOT / "Bike01-Carbon.png"), check_existing=True)
    surface = next(node for node in mat.node_tree.nodes if node.type == "BSDF_PRINCIPLED")
    mat.node_tree.links.new(texture.outputs["Color"], surface.inputs["Base Color"])
    surface.inputs["Coat Weight"].default_value = .26
    surface.inputs["Coat Roughness"].default_value = .25
    return mat


def bake_carbon_uv():
    for obj in bpy.context.scene.objects:
        if obj.type != "MESH" or not obj.data.materials[0].name.startswith("Mottled carbon"):
            continue
        uv = obj.data.uv_layers.new(name="Carbon fiber")
        for loop in obj.data.loops:
            co = obj.data.vertices[loop.vertex_index].co
            uv.data[loop.index].uv = (co.y * 1.45 + co.x * .47 + .5, co.z * 1.6)


def orient_drive_side():
    """Place the chain, derailleur and ring on rider right with forward at -Y."""
    reflect = Matrix.Diagonal(Vector((-1, 1, 1, 1)))
    for obj in bpy.context.scene.objects:
        obj.location.x = -obj.location.x
        if obj.type == "MESH":
            obj.data.transform(reflect)
            obj.data.flip_normals()


def decal(name, file_name, bounds, source, axes, stretch, target_parent, part_prefix,
          *, from_front=False, sidewall_registration=None):
    """Project a photographed mark onto one selected physical component."""
    left, top, right, bottom = bounds
    p0, p1 = (Vector((x, -y)) for x, y in source)
    anchor_yz, end_yz = map(Vector, axes)
    photo_axis = (p1 - p0).normalized()
    photo_across = Vector((-photo_axis.y, photo_axis.x))
    model_axis = (end_yz - anchor_yz).normalized()
    model_across = Vector((model_axis.y, -model_axis.x)) * (-1 if from_front else 1)
    align_scale = (end_yz - anchor_yz).length / (p1 - p0).length

    parts = [obj for obj in target_parent.children
             if obj.type == "MESH" and obj.name.startswith(part_prefix)]
    trees = []
    for part in parts:
        vertices = [part.location + v.co for v in part.data.vertices]
        trees.append(BVHTree.FromPolygons(vertices, [p.vertices[:] for p in part.data.polygons]))

    positions, uv_points, samples = [], [], {}
    columns = max(3, math.ceil((right - left) * align_scale / .004))
    rows = max(3, math.ceil((bottom - top) * align_scale / .004))
    direction = Vector((0, 1, 0) if from_front else (1, 0, 0))
    for row in range(rows + 1):
        v = row / rows
        for column in range(columns + 1):
            u = column / columns
            px, py = left + (right - left) * u, top + (bottom - top) * v
            if sidewall_registration is None:
                offset = Vector((px, -py)) - p0
                yz = (anchor_yz + model_axis * (offset.dot(photo_axis) * align_scale)
                      + model_across * (offset.dot(photo_across) * align_scale * stretch))
            else:
                # Register the photographed letters to the wheel's polar
                # coordinates so the ends stay clear of the rim shoulder.
                cx, cy, radius_px, radius_m, rotation, scale_radial = sidewall_registration
                photo_x, photo_z = px - cx, cy - py
                angle = math.atan2(photo_x, photo_z) + rotation
                radius = radius_m + (math.hypot(photo_x, photo_z) - radius_px) * scale_radial
                yz = Vector((-math.sin(angle) * radius, math.cos(angle) * radius))
            start = Vector((yz.x, -.65, yz.y) if from_front else (-.65, yz.x, yz.y))
            hits = [tree.ray_cast(start, direction, .65) for tree in trees]
            hits = [(coord, distance) for coord, normal, _, distance in hits if coord is not None
                    and normal.dot(direction) < -.18]
            if hits:
                pos = min(hits, key=lambda entry: entry[1])[0]
                samples[column, row] = len(positions)
                positions.append(pos - direction * .0007)
                uv_points.append((u, 1 - v))
    faces = []
    for row in range(rows):
        for column in range(columns):
            cell = ((column, row), (column + 1, row), (column + 1, row + 1), (column, row + 1))
            for ids in ((0, 1, 2), (0, 2, 3)):
                keys = [cell[i] for i in ids]
                if all(k in samples for k in keys):
                    faces.append(tuple(samples[k] for k in reversed(keys)))
    if not faces:
        raise RuntimeError(f"No visible surface for {name}")
    print(f"{name}: {len(faces)} decal triangles")
    mat = material(name, (.85, .85, .81), .41)
    mat.surface_render_method = "DITHERED"
    mat.use_backface_culling = False
    tex = mat.node_tree.nodes.new("ShaderNodeTexImage")
    tex.extension = "CLIP"
    tex.image = bpy.data.images.load(str(TEXTURE_ROOT / file_name), check_existing=True)
    shader = next(node for node in mat.node_tree.nodes if node.type == "BSDF_PRINCIPLED")
    mat.node_tree.links.new(tex.outputs["Color"], shader.inputs["Base Color"])
    mat.node_tree.links.new(tex.outputs["Alpha"], shader.inputs["Alpha"])
    obj = mesh(name, positions, faces, mat, target_parent, False)
    layer = obj.data.uv_layers.new(name="Reference mark")
    for loop in obj.data.loops:
        layer.data[loop.index].uv = uv_points[loop.vertex_index]


def add_photo_marks(frame, swingarm, fork, drivetrain, rear, front):
    decal("S-WORKS down tube", "Bike01-S-WORKS-1298.png", (1298, 351, 1587, 720),
          ((1336, 665), (1543, 392)), ((-.065, .601), (-.252, .841)), .86,
          frame, "Downtube with molded")
    decal("Specialized chainstay", "Bike01-SPECIALIZED-634.png", (634, 908, 782, 964),
          ((657, 942), (765, 927)), ((.545, .350), (.450, .354)), .89,
          swingarm, "Chainstay")
    decal("RockShox fork lower", "Bike01-ROCKSHOX-1882.png", (1882, 805, 1957, 899),
          ((1908, 835), (1930, 880)), ((-.580, .477), (-.599, .441)), .94,
          fork, "Cast lower fork leg")
    decal("HighGear cover", "Bike01-HIGHGEAR-1004.png", (1004, 875, 1065, 901),
          ((1016, 885), (1057, 885)), ((.192, .408), (.155, .408)), .85,
          drivetrain, "Sealed HighGear")
    decal("Rear CANNIBAL", "Bike01-Rear-389.png", (389, 557, 715, 639),
          ((545, 928), (645, 928)), ((0, 0), (-.0916, 0)), 1.0, rear, "Tubeless gravity tire")
    decal("Front CANNIBAL", "Bike01-Front-1831.png", (1831, 528, 2158, 597),
          ((1982, 910), (2082, 910)), ((0, 0), (-.092, 0)), 1.0, front, "Tubeless gravity tire",
          sidewall_registration=(1982, 910, 355, .341, .10, .00062))
    decal("Specialized head badge", "Bike01-HeadBadge.png", (1617, 554, 1757, 843),
          ((1685, 812), (1685, 575)), ((.001, .916), (.001, .975)), 1.0,
          frame, "Tapered head tube", from_front=True)


def anchor(name, parent=None, position=(0, 0, 0)):
    obj = bpy.data.objects.new(name, None)
    bpy.context.collection.objects.link(obj)
    obj.parent = parent
    obj.location = position
    return obj


def sweep(name, stations, mat, parent, sides=16, shape=1.0):
    """Sweep sections of independent lateral and in-plane radii."""
    centers = [Vector(station[0]) for station in stations]
    vertices = []
    for i, (_, width, thickness) in enumerate(stations):
        tangent = (centers[min(i + 1, len(centers) - 1)] - centers[max(i - 1, 0)]).normalized()
        lateral = tangent.cross(Vector((0, 0, 1))) if abs(tangent.x) > .95 else Vector((1, 0, 0))
        lateral = (lateral - tangent * lateral.dot(tangent)).normalized()
        vertical = tangent.cross(lateral)
        for j in range(sides):
            angle = math.tau * j / sides
            c, s = math.cos(angle), math.sin(angle)
            vertices.append(centers[i] + lateral * width * math.copysign(abs(c) ** shape, c)
                            + vertical * thickness * math.copysign(abs(s) ** shape, s))
    faces = [tuple(reversed(range(sides)))]
    for i in range(len(centers) - 1):
        for j in range(sides):
            a, b = i * sides + j, i * sides + (j + 1) % sides
            faces.append((a, b, b + sides, a + sides))
    faces.append(tuple(range(len(vertices) - sides, len(vertices))))
    obj = mesh(name, vertices, faces, mat, parent)
    obj.data.polygons[0].use_smooth = False
    obj.data.polygons[-1].use_smooth = False
    return obj


def rod(name, start, end, radius, mat, parent, sides=12):
    return sweep(name, [(start, radius, radius), (end, radius, radius)], mat, parent, sides)


def hose(name, coordinates, radius, mat, parent):
    points = [Vector(position) for position in coordinates]
    stations = []
    for i, (b, c) in enumerate(zip(points, points[1:])):
        a = points[max(0, i - 1)]
        d = points[min(len(points) - 1, i + 2)]
        for sample in range(8):
            t = sample / 8.0
            center = (2 * b + (-a + c) * t + (2 * a - 5 * b + 4 * c - d) * t * t
                      + (-a + 3 * b - 3 * c + d) * t * t * t) * .5
            stations.append((center, radius, radius))
    stations.append((points[-1], radius, radius))
    return sweep(name, stations, mat, parent, 8)


def radial(x, angle, radius):
    return (x, math.sin(angle) * radius, math.cos(angle) * radius)


def ring(name, profile, mat, parent, steps=96):
    vertices = [radial(x, math.tau * j / steps, radius) for x, radius in profile for j in range(steps)]
    faces = []
    for i in range(len(profile)):
        for j in range(steps):
            following = (j + 1) % steps
            outer = ((i + 1) % len(profile)) * steps
            faces.append((i * steps + following, i * steps + j, outer + j, outer + following))
    return mesh(name, vertices, faces, mat, parent)


def add_box(vertices, faces, center, half_x, half_y, half_z):
    c, x, y, z = (Vector(value) for value in (center, half_x, half_y, half_z))
    base = len(vertices)
    vertices.extend(c + x * i + y * j + z * k for k in (-1, 1) for j in (-1, 1) for i in (-1, 1))
    faces.extend(tuple(base + item for item in face) for face in
                 ((0, 2, 3, 1), (4, 5, 7, 6), (0, 1, 5, 4),
                  (1, 3, 7, 5), (3, 2, 6, 7), (2, 0, 4, 6)))


def box(name, center, radii, mat, parent, rounding=0.0):
    vertices, faces = [], []
    x, y, z = radii
    add_box(vertices, faces, center, (x, 0, 0), (0, y, 0), (0, 0, z))
    obj = mesh(name, vertices, faces, mat, parent, smooth=False)
    if rounding:
        bevel = obj.modifiers.new("Manufactured edge radius", "BEVEL")
        bevel.width = rounding
        bevel.segments = 2
    return obj


def wheel(name, center, radius, rim_radius, hub_half, rotor_radius, mats, parent, *, deep_tread=False):
    alloy, steel, carbon, rubber = mats
    node = anchor(name, parent, center)
    ring("Tubeless gravity tire", [(-.018, rim_radius), (-.025, radius - .032),
         (-.033, radius - .017), (-.028, radius - .008), (-.016, radius - .006),
         (.016, radius - .006), (.028, radius - .008), (.033, radius - .017),
         (.025, radius - .032), (.018, rim_radius), (0, rim_radius - .002)], rubber, node)
    ring("Double-wall rim", [(-.019, rim_radius - .012), (-.019, rim_radius + .002),
         (.019, rim_radius + .002), (.019, rim_radius - .012), (.013, rim_radius - .022),
         (-.013, rim_radius - .022)], carbon, node)
    for sign in (-1, 1):
        x = sign * .0192
        ring("Bead wall highlight", [(x - .0002, rim_radius - .009), (x - .0002, rim_radius - .0065),
             (x + .0002, rim_radius - .0065), (x + .0002, rim_radius - .009)], alloy, node)

    vertices, faces = [], []
    tread_long, tread_high = (.0078, .0034) if deep_tread else (.006, .003)
    for i in range(64):
        for row in (-1, 0, 1):
            angle = (i + (0.47 if row else 0.0)) * math.tau / 64
            outer = radius - (.007 if row else (.0032 if deep_tread else .0028))
            xpos = row * .026 + (.004 if i % 2 == 0 and not row else 0.0)
            add_box(vertices, faces, radial(xpos, angle, outer),
                    (.006 if row else .010, math.sin(angle) * -.0015 * row, math.cos(angle) * -.0015 * row),
                    (0, math.cos(angle) * tread_long, -math.sin(angle) * tread_long),
                    (0, math.sin(angle) * tread_high, math.cos(angle) * tread_high))
    mesh("Staggered downhill tread blocks", vertices, faces, rubber, node, smooth=False)
    rod("Hub body", (-hub_half, 0, 0), (hub_half, 0, 0), .019, carbon, node, 20)
    rod("Through-axle", (-hub_half - .012, 0, 0), (hub_half + .012, 0, 0), .008, steel, node, 18)
    for sign in (-1, 1):
        flange_x = sign * (hub_half * .61)
        rod("Spoke flange", (flange_x - .003, 0, 0), (flange_x + .003, 0, 0), .030, alloy, node, 24)
        for i in range(16):
            outer_angle = (i + (.50 if sign > 0 else 0)) * math.tau / 16
            inner_angle = outer_angle + (.18 if i % 2 else -.18)
            inside = radial(flange_x, inner_angle, .027)
            outside = radial(sign * .007, outer_angle, rim_radius - .016)
            rod("Butted spoke", inside, outside, .001, steel, node, 6)
            nipple_end = radial(sign * .007, outer_angle, rim_radius - .023)
            rod("Spoke nipple", nipple_end, outside, .0018, alloy, node, 8)
    rod("Presta valve", (0, 0, -rim_radius + .007), (0, 0, -rim_radius + .037), .0027, steel, node)
    rotor_x = -hub_half + .005
    rotor_inner = rotor_radius - .016
    ring("Disc outer braking track", [(rotor_x - .001, rotor_radius - .006), (rotor_x - .001, rotor_radius),
         (rotor_x + .001, rotor_radius), (rotor_x + .001, rotor_radius - .006)], steel, node)
    ring("Disc inner braking track", [(rotor_x - .001, rotor_inner), (rotor_x - .001, rotor_inner + .005),
         (rotor_x + .001, rotor_inner + .005), (rotor_x + .001, rotor_inner)], steel, node)
    vertices, faces = [], []
    for i in range(24):
        angle = (i + .16) * math.tau / 24
        add_box(vertices, faces, radial(rotor_x, angle, rotor_inner + .008),
                (.001, 0, 0), (0, math.cos(angle) * .004, -math.sin(angle) * .004),
                (0, math.sin(angle) * .006, math.cos(angle) * .006))
    mesh("Rotor slot bridges", vertices, faces, steel, node, smooth=False)
    for i in range(6):
        angle = math.tau * i / 6
        rod("Rotor spider", radial(rotor_x, angle - .16, .023),
            radial(rotor_x, angle, rotor_inner + .001), .0045, alloy, node)
        rod("Rotor fixing", radial(rotor_x - .002, angle - .16, .025),
            radial(rotor_x + .002, angle - .16, .025), .0031, steel, node, 6)
    return node


def gear(name, center, radius, thickness, teeth, mat, parent):
    x, y, z = center
    vertices = []
    for side in (-1, 1):
        for i in range(teeth * 4):
            edge = radius if i % 4 in (1, 2) else radius - .0048
            px, py, pz = radial(x + side * thickness, math.tau * i / (teeth * 4), edge)
            vertices.append((px, y + py, z + pz))
    count = teeth * 4
    faces = [tuple(range(count)), tuple(reversed(range(count, count * 2)))]
    faces.extend(((i + 1) % count, i, i + count, (i + 1) % count + count) for i in range(count))
    mesh(name, vertices, faces, mat, parent, smooth=False)


def spring(name, bottom, top, radius, mat, parent):
    a, b = Vector(bottom), Vector(top)
    axis = (b - a).normalized()
    lateral = Vector((1, 0, 0))
    across = axis.cross(lateral).normalized()
    stations = []
    for j in range(121):
        t = j / 120
        angle = math.tau * 6.5 * t
        offset = radius * (math.cos(angle) * lateral + math.sin(angle) * across)
        stations.append((a.lerp(b, t) + offset, .0044, .0044))
    sweep(name, stations, mat, parent, sides=9)


def highgear_ring(center, dark, alloy, parent):
    """Build the open five-arm output sprocket from a toothed annulus and web."""
    x, y, z = center
    teeth, step = 28, 4
    radii = (.049, .053, .053, .049)
    vertices = []
    for axle, outside in ((x - .0025, True), (x + .0025, True),
                          (x + .0025, False), (x - .0025, False)):
        for i in range(teeth * step):
            angle = i * math.tau / (teeth * step)
            p = radial(axle, angle, radii[i % step] if outside else .0415)
            vertices.append((p[0], p[1] + y, p[2] + z))
    count = teeth * step
    faces = []
    for j in range(4):
        for i in range(count):
            next_i = (i + 1) % count
            first, second = j * count, ((j + 1) % 4) * count
            faces.append((first + i, second + i, second + next_i, first + next_i))
    mesh("HighGear teeth and carrier annulus", vertices, faces, dark, parent, False)
    rod("HighGear carrier hub", (x - .008, y, z), (x + .005, y, z), .023, dark, parent, 24)
    for i in range(5):
        angle = i * math.tau / 5
        _, dy, dz = radial(x, angle, .030)
        _, sy, sz = radial(x, angle - .17, .019)
        _, oy, oz = radial(x, angle + .14, .045)
        sweep("HighGear open spider arm", [
            ((x, y + sy, z + sz), .0024, .008),
            ((x, y + dy, z + dz), .0024, .0048),
            ((x, y + oy, z + oz), .0024, .0062),
        ], dark, parent, 8, .75)
    rod("HighGear center retaining collar", (x + .005, y, z), (x + .0078, y, z),
        .009, alloy, parent, 16)


def chain(name, waypoints, mat, pins, parent):
    """Pair of staggered dark link plates with visible steel pin heads."""
    vertices, faces, pin_vertices, pin_faces = [], [], [], []
    path = [Vector(point) for point in waypoints]
    for i, (start, end) in enumerate(zip(path, path[1:] + path[:1])):
        count = max(1, round((end - start).length / .0105))
        direction = (end - start).normalized()
        cross_section = direction.cross(Vector((1, 0, 0)))
        for j in range(count):
            center = start.lerp(end, (j + .5) / count)
            width = .0036 if (i + j) % 2 else .0043
            add_box(vertices, faces, center, (width, 0, 0), direction * .0047, cross_section * .0029)
            for side in (-1, 1):
                add_box(pin_vertices, pin_faces, center + Vector((side * width, 0, 0)),
                        (.0006, 0, 0), direction * .0012, cross_section * .0015)
    mesh(name, vertices, faces, mat, parent, smooth=False)
    mesh("Chain pin heads", pin_vertices, pin_faces, pins, parent, smooth=False)


def create_bike():
    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.object.delete(use_global=False)
    bpy.context.scene.unit_settings.system = "METRIC"

    paint = carbon_finish("Mottled carbon chassis")
    carbon = material("Black composite", (.014, .013, .020), .35, .10)
    satin = material("Anodized aluminum", (.085, .092, .110), .30, .73)
    steel = material("Brushed stainless steel", (.42, .46, .5), .26, .86)
    rubber = material("Gravity tire compound", (.0088, .0081, .0092), .69)
    grip = material("Soft touch black elastomer", (.012, .013, .014), .72)
    spring_red = material("Red coil enamel", (.52, .009, .014), .19, .45)
    red = material("Damping adjuster anodized red", (.43, .014, .022), .3, .55)
    fork_red = material("BoXXer gloss red lower casting", (.47, .0031, .0060), .23, .22)
    stanchion = material("Black-coated stanchions", (.021, .023, .027), .22, .62)
    rotor_mats = satin, steel, carbon, rubber

    bike = anchor("Specialized S-Works Demo 11 S3")
    bike["reference"] = "https://www.specialized.com/ae/en/s-works-demo-11/p/4293955"
    bike["colorway"] = "94527-01 CHAR-DLMMET-WHT"
    bike["wheelbase_m"] = 1.260
    bike["head_angle_deg"] = 62.5
    bike["bb_height_m"] = .355
    frame = anchor("FACT carbon chassis and Over Bottom Bracket linkage", bike)
    front = (-.630, .376)
    rear = (.630, .355)
    bb = (0, .195, .355)
    head_top = (0, -.250, .995)
    head_bottom = (0, -.3008, .8974)
    tube = lambda name, stations, mat=paint, shape=.82: sweep(name, stations, mat, frame, 20, shape)

    tube("Tapered head tube", [(head_bottom, .039, .040), ((0, -.282, .933), .033, .040),
         (head_top, .036, .034)])
    tube("Downtube with molded underbelly", [
        ((0, -.298, .909), .037, .039), ((0, -.252, .829), .043, .042),
        ((0, -.174, .741), .045, .044), ((0, -.087, .633), .045, .048),
        ((0, -.006, .532), .049, .049), ((0, .061, .469), .057, .053),
        ((0, .125, .425), .055, .057), ((0, .170, .385), .051, .050),
        (bb, .051, .037)], shape=.54)
    tube("Molded downtube impact protector", [
        ((0, -.004, .477), .030, .009), ((0, .049, .426), .035, .009),
        ((0, .113, .370), .041, .010), ((0, .166, .337), .044, .009),
        ((0, .205, .321), .032, .008)], grip, .66)
    tube("Sloping top tube", [
        ((0, -.253, .958), .035, .027), ((0, -.180, .908), .030, .018),
        ((0, -.071, .824), .024, .014), ((0, .044, .733), .024, .012),
        ((0, .120, .681), .026, .014), ((0, .172, .665), .029, .017),
        ((0, .207, .677), .032, .019), ((0, .231, .718), .027, .019)])
    tube("Seat tube and upper rocker gusset", [
        ((0, .181, .400), .035, .035), ((0, .193, .492), .038, .031),
        ((0, .162, .564), .041, .031), ((0, .168, .620), .042, .035),
        ((0, .208, .680), .034, .027), ((0, .246, .749), .026, .022),
        ((0, .258, .782), .023, .024)])
    rod("Exposed black alloy seatpost", (0, .253, .772), (0, .314, .906), .0155, stanchion, frame, 20)
    rod("Seat binder", (0, .253, .768), (0, .261, .789), .022, carbon, frame, 20)
    tube("130mm descending saddle", [
        ((0, .405, .912), .025, .011), ((0, .382, .913), .064, .014),
        ((0, .341, .920), .063, .015), ((0, .296, .933), .036, .014),
        ((0, .250, .949), .023, .013), ((0, .198, .966), .016, .011),
        ((0, .162, .969), .010, .006)], grip)
    for side in (-1, 1):
        tube("Hollow saddle rail", [((side * .028, .384, .899), .003, .003),
             ((side * .022, .323, .889), .003, .003), ((side * .018, .250, .908), .003, .003),
             ((side * .013, .178, .955), .003, .003)], steel)

    swingarm = anchor("Rear carbon stays and floating link", frame)
    for side in (-1, 1):
        sweep("Chainstay", [
            ((side * .060, .194, .475), .025, .031), ((side * .078, .250, .433), .022, .034),
            ((side * .089, .350, .372), .019, .027), ((side * .078, .515, .352), .015, .020),
            ((side * .076, .630, .355), .014, .024)], paint, swingarm, 16, .72)
        sweep("Seatstay", [
            ((side * .045, .235, .634), .016, .025), ((side * .058, .317, .608), .016, .026),
            ((side * .076, .431, .539), .015, .023), ((side * .080, .574, .433), .013, .019),
            ((side * .076, .629, .351), .017, .028)], paint, swingarm, 16, .73)
        sweep("Over-BB rocker plate", [((side * .049, .142, .449), .011, .022),
              ((side * .049, .191, .501), .012, .026), ((side * .047, .244, .509), .010, .018)],
              satin, frame, 14, .58)
        sweep("Upper compact rocker", [((side * .043, .180, .644), .010, .014),
              ((side * .045, .226, .657), .010, .020), ((side * .045, .268, .633), .010, .016)],
              carbon, frame, 14, .65)
        for y, z in ((.143, .449), (.195, .492), (.244, .509), (.182, .645), (.262, .634), (.611, .381)):
            stem = .082 if y > .6 else .058
            rod("Link bearing cap", (side * (stem - .003), y, z),
                (side * (stem + .004), y, z), .010, steel, frame, 16)
            rod("Pivot bolt center", (side * (stem + .004), y, z),
                (side * (stem + .0043), y, z), .0042, satin, frame, 6)
    sweep("Ribbed chainstay armor", [((.079, .264, .459), .016, .010),
          ((.092, .355, .400), .016, .010), ((.082, .513, .371), .014, .008),
          ((.079, .573, .366), .010, .006)], grip, swingarm, 14, .65)

    shock_low, shock_high = Vector((0, .165, .499)), Vector((0, -.044, .657))
    for side in (-1, 1):
        sweep("Molded forward shock clevis", [((side * .025, -.102, .651), .015, .020),
              ((side * .028, -.073, .649), .011, .017), ((side * .024, -.044, .657), .009, .017)],
              paint, frame, 18, .72)
    rod("Forward shock eyelet bolt", (-.039, shock_high.y, shock_high.z),
        (.039, shock_high.y, shock_high.z), .007, steel, frame, 12)
    rod("Shock link eyelet bolt", (-.060, shock_low.y, shock_low.z),
        (.060, shock_low.y, shock_low.z), .007, steel, frame, 12)
    rod("Coil shock 250mm eye-to-eye shaft", shock_low, shock_high, .0095, steel, frame, 18)
    rod("Damper body", shock_low.lerp(shock_high, .40), shock_high, .019, satin, frame, 20)
    rod("Preload collar lower", shock_low.lerp(shock_high, .12), shock_low.lerp(shock_high, .17),
        .026, carbon, frame, 24)
    rod("Preload collar upper", shock_low.lerp(shock_high, .83), shock_low.lerp(shock_high, .90),
        .026, carbon, frame, 24)
    spring("Coil spring", shock_low.lerp(shock_high, .16), shock_low.lerp(shock_high, .85),
           .027, spring_red, frame)
    rod("Damper reservoir", (.035, .016, .640), (.034, -.057, .697), .016, stanchion, frame, 20)
    rod("Low-speed compression dial", (.034, -.057, .697), (.033, -.066, .703), .013, stanchion, frame, 16)

    front_wheel = wheel("29in front wheel", (0, *front), .376, .311, .055, .110, rotor_mats, bike, deep_tread=True)
    rear_wheel = wheel("27.5in rear wheel", (0, *rear), .355, .292, .074, .100, rotor_mats, bike, deep_tread=True)

    fork = anchor("200mm dual crown fork and 800mm cockpit", bike)
    for side in (-1, 1):
        x = side * .087
        sweep("Cast lower fork leg", [
            ((side * .062, front[0], front[1] - .004), .026, .023),
            ((side * .079, -.615, .412), .023, .026), ((x, -.594, .451), .021, .023),
            ((x, -.559, .521), .020, .022), ((x, -.522, .591), .020, .022),
            ((x, -.488, .655), .022, .023), ((x, -.477, .677), .024, .024),
            ((x, -.466, .698), .024, .024)], fork_red, fork, 24, .67)
        rod("Cast dropout boss", (side * .055, *front), (side * .091, *front), .021, fork_red, fork, 24)
        rod("Through axle end", (side * .090, *front), (side * .094, *front), .010, stanchion, fork, 16)
        rod("Black-coated stanchion", (x, -.467, .695), (x, -.300, 1.015), .019, stanchion, fork, 24)
        rod("Lower dust seal", (x, -.469, .692), (x, -.462, .705), .021, grip, fork, 24)
        rod("Top cap", (x, -.302, 1.011), (x, -.294, 1.029), .020,
            red if side > 0 else satin, fork, 24)
    for y, z in ((-.369, .890), (-.307, 1.005)):
        sweep("Machined crown", [((-.110, y, z), .015, .016), ((-.065, y + .009, z), .024, .016),
              ((0, y + .058, z), .027, .021), ((.065, y + .009, z), .024, .016),
              ((.110, y, z), .015, .016)], satin, fork, 16, .68)
    # The bridge grows from the seal collars and rises just above the rear
    # shoulder of the tire. A short swept casting keeps the sidewall clear.
    bridge_half = [
        ((.089, -.479, .683), .013, .019),
        ((.079, -.500, .707), .013, .017),
        ((.063, -.507, .731), .012, .015),
        ((.043, -.507, .749), .011, .013),
        ((.021, -.506, .753), .013, .009),
    ]
    bridge_stations = [
        ((-x, y, z), width, depth) for (x, y, z), width, depth in bridge_half
    ] + [((0, -.505, .753), .014, .009)] + list(reversed(bridge_half))
    sweep("Cast fork bridge arch", bridge_stations, fork_red, fork, 20, .60)

    # The mudguard follows the tire arc, tapering to thin, rolled ends.
    guard_profile = ((.215, .031, .0018), (.265, .039, .0026), (.350, .043, .0031),
                     (.445, .043, .0032), (.550, .042, .0031), (.650, .0395, .0029),
                     (.745, .037, .0025), (.835, .033, .0024), (.885, .026, .0018))
    guard_radius = .395
    guard_stations = [
        ((0, front[0] + guard_radius * math.sin(angle), front[1] + guard_radius * math.cos(angle)),
         width, half_thickness)
        for angle, width, half_thickness in guard_profile
    ]
    sweep("Black front fender", guard_stations, carbon, fork, 24, .38)
    box("Direct-mount stem", (0, -.300, 1.038), (.026, .043, .017), satin, fork, .006)
    bar = [(.000, -.322, 1.046, .0175), (.077, -.321, 1.046, .0175),
           (.150, -.316, 1.055, .014), (.236, -.304, 1.072, .0113),
           (.334, -.287, 1.077, .0113), (.397, -.278, 1.079, .0113)]
    bar = [(-x, y, z, r) for x, y, z, r in reversed(bar[1:])] + bar
    sweep("800mm 30mm rise handlebar", [((x, y, z), r, r) for x, y, z, r in bar],
          carbon, fork, 18)
    for side in (-1, 1):
        rod("133mm lock-on handlebar grip", (side * .266, -.299, 1.075),
            (side * .399, -.278, 1.079), .017, grip, fork, 22)
        rod("Grip lock collar", (side * .266, -.299, 1.075),
            (side * .275, -.297, 1.075), .0182, satin, fork, 24)
        box("Four-piston brake lever reservoir", (side * .235, -.326, 1.084),
            (.023, .017, .009), satin, fork, .004)
        sweep("Forged reach-adjust brake lever", [
            ((side * .225, -.341, 1.076), .008, .006), ((side * .245, -.365, 1.071), .006, .005),
            ((side * .283, -.362, 1.069), .004, .005), ((side * .307, -.351, 1.068), .006, .006)],
            satin, fork)
        for i in range(8):
            x = .284 + i * .013
            rod("Grip molded ridge", (side * x, -.296 + i * .002, 1.076),
                (side * (x + .0015), -.296 + i * .002, 1.076), .0174, carbon, fork, 18)

    hose("Front brake hose loop", [(-.23, -.339, 1.085), (-.15, -.408, 1.048), (-.078, -.418, .963),
         (-.089, -.386, .871), (-.095, -.47, .727), (-.080, -.565, .514), (-.060, -.566, .465)],
         .002, grip, fork)
    hose("Rear brake hose loop", [(.23, -.340, 1.085), (.14, -.406, 1.051),
         (.042, -.368, .942), (.039, -.244, .840)], .002, grip, frame)
    box("Front four-piston brake caliper", (-.056, -.570, .465), (.016, .024, .019), satin, fork, .005)
    box("Rear four-piston brake caliper", (-.071, .562, .430), (.014, .024, .016), satin, frame, .005)

    drivetrain = anchor("HighGear elevated final drive and XX DH", bike)
    drive_y, drive_z = .123, .455
    sweep("Sealed HighGear jackshaft cover", [
        ((.048, .196, .323), .021, .027), ((.061, .193, .353), .025, .044),
        ((.068, .158, .397), .023, .042), ((.066, .124, .444), .021, .037),
        ((.057, .118, .481), .018, .019)], carbon, drivetrain, 20, .68)
    rod("Output bearing collar", (.065, drive_y, drive_z), (.089, drive_y, drive_z), .025, satin, drivetrain, 22)
    highgear_ring((.092, drive_y, drive_z), carbon, satin, drivetrain)
    rod("Crank spindle", (-.102, .195, .355), (.109, .195, .355), .016, steel, drivetrain, 22)
    for y, z in ((.161, .466), (.193, .407), (.213, .331), (.144, .388)):
        rod("HighGear service cover fixing", (.077, y, z), (.085, y, z), .004, satin, drivetrain, 8)
    for i, radius in enumerate((.052, .046, .040, .034, .028, .024)):
        gear("Rear DH cassette cog", (.055 + i * .0047, .630, .355), radius, .0017,
             24 - i * 2, satin, drivetrain)
    x = .087
    final_wrap = [(x, drive_y - .050 * math.sin(t), drive_z + .050 * math.cos(t))
                  for t in (math.pi, 2.75, 2.36, 1.96, 1.57, 1.18, .79, .39, 0)]
    chain("Elevated final ring to rear cassette and tense side", final_wrap + [
        (x, .631, .387), (x, .649, .378), (x, .659, .358), (x, .657, .327),
        (x, .625, .281), (x, .591, .255), (x, .567, .249), (x, .548, .275),
        (x, .575, .307)], carbon, steel, drivetrain)
    sweep("Rear derailleur cage", [
        ((.096, .640, .348), .011, .017), ((.097, .618, .301), .011, .019),
        ((.095, .575, .258), .008, .013)], satin, drivetrain, 14, .6)
    box("Wireless rear derailleur housing", (.106, .642, .309), (.017, .026, .019), carbon, drivetrain, .004)
    for y, z, r in ((.616, .293, .016), (.575, .258, .017)):
        gear("Derailleur jockey wheel", (.088, y, z), r, .0025, 12, carbon, drivetrain)
    for side in (-1, 1):
        end = Vector((side * .117, .195 - side * .159, .355 - side * .044))
        start = Vector((side * .105, .195, .355))
        sweep("165mm carbon crankarm", [(start, .013, .020),
              (start.lerp(end, .27), .013, .017), (start.lerp(end, .76), .010, .014),
              (end, .012, .015)], carbon, drivetrain, 18, .7)
        rod("Pedal spindle", end, end + Vector((side * .108, 0, 0)), .006, steel, drivetrain, 14)
        platform = end + Vector((side * .058, 0, 0))
        for offset in (-.042, .042):
            box("Flat platform pedal edge rail", platform + Vector((0, offset, 0)),
                (.049, .005, .008), satin, drivetrain, .002)
            for j in range(5):
                p = platform + Vector((-.044 + j * .022, offset, .009))
                rod("Replaceable pedal traction pin", p, p + Vector((0, 0, .0038)),
                    .0018, steel, drivetrain, 6)
        for offset in (-.045, .045):
            box("Flat platform pedal side rail", platform + Vector((offset, 0, 0)),
                (.005, .040, .008), satin, drivetrain, .002)
    assert abs(front[0] - rear[0] + 1.260) < 1e-7
    orient_drive_side()
    bake_carbon_uv()
    add_photo_marks(frame, swingarm, fork, drivetrain, rear_wheel, front_wheel)
    return bike


def batch_export_meshes():
    """Keep wheel and assembly pivots while avoiding one draw per spoke or bolt."""
    groups = {}
    for obj in bpy.context.scene.objects:
        if obj.type == "MESH":
            groups.setdefault((obj.parent, obj.data.materials[0]), []).append(obj)
    bpy.ops.object.select_all(action="DESELECT")
    for (parent, mat), parts in groups.items():
        for obj in parts:
            bpy.context.view_layer.objects.active = obj
            for modifier in list(obj.modifiers):
                bpy.ops.object.modifier_apply(modifier=modifier.name)
            obj.select_set(True)
        combined = parts[0]
        bpy.context.view_layer.objects.active = combined
        if len(parts) > 1:
            bpy.ops.object.join()
        combined.name = f"{parent.name} - {mat.name}"
        combined.data.name = combined.name
        combined.select_set(False)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else [])
    create_bike()
    batch_export_meshes()
    output = args.output.resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    result = bpy.ops.export_scene.gltf(filepath=str(output), export_format="GLB",
                                       export_apply=True, export_extras=True)
    if "FINISHED" not in result or not output.is_file():
        raise RuntimeError(f"GLB export did not finish: {output}")


if __name__ == "__main__":
    main()
