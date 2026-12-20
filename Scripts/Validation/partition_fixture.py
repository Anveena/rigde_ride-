"""Frozen G19 source and exhaustive oracle. No calls to the partition compiler or reader."""
from collections import defaultdict
from math import cos, radians, sin

from test_world_capacity import LAB, pb, require, stable, wire
import world_objects

FAR = (3_980_000.125, -3_610_000.25, 231.125)


def source():
    src = pb.PartitionSource(major=1, scene_id=LAB)
    for prefix, length in (("Ground", 2 << 20), ("Summit", 96 << 20)):
        for suffix, kind, size, refs in (("Mesh", "mesh", 262144, [prefix+"Mat"]),
                                          ("Mat", "material", 4096, [prefix+"Tex"]),
                                          ("Tex", "texture", length, [])):
            asset = src.assets.add(id=prefix+suffix, kind=kind, size_bytes=size, hard=refs)
            if prefix == "Summit":
                asset.region.lo.extend([3_900_000, -3_700_000, 0])
                asset.region.hi.extend([4_000_000, -3_500_000, 10_000])
    src.assets.add(id="SharedContact", kind="contact", size_bytes=8192)

    def define(key, layer, name, vertices, indices, material, role="support", asset="SharedContact"):
        shape = src.shapes.add(id=key, layer=layer, assets=[asset])
        shape.part.CopyFrom(pb.Part(role=role, material_id=material, part_id=name, stable_id=stable(name)))
        wire.geometry(shape.part.geometry, dict(vertices=vertices, indices=indices))

    def put(name, key, pos, yaw=0):
        src.items.add(id=name, definition_id=key, position_cm=pos, yaw_deg=yaw, stable_id=stable(name))

    # A saddle with matching seam heights along the two tile edges.
    grid = [(x, y, 0.125+(y+500)*0.01+(12 if x == 500 else 0)) for y in (-500, 500) for x in (0, 500, 1000)]
    faces = [0,1,3, 1,4,3, 1,2,4, 2,5,4]
    define("Land", pb.DISPLAY, "TerrainMesh", grid, faces, "Packed", asset="GroundMesh")
    define("Elev", pb.HEIGHT, "Elevation", grid, [], "Packed")
    define("Cover", pb.SURFACE, "Surface", grid, faces, "Gravel", asset="GroundMat")
    for prefix, (x, y, z) in (("Origin", (0, 0, 0)), ("Remote", FAR)):
        for side, dx in (("Left", -1000), ("Right", 0)):
            for key in ("Elev", "Cover", "Land"):
                put(prefix+side, key, [x+dx, y, z])
    define("Trail", pb.ROUTE, "Line", [(-2500,0,2), (0,50,3), (2000,0,5)], [], "Trail")
    put("TrailSegment", "Trail", (0, 0, 0))

    def strip(key, layer, name, length, width, segments, role, material):
        # Ordered station pairs give 2 triangles per span.
        points, indices = [], []
        for i in range(segments+1):
            x = (i/segments - 0.5)*length
            points.extend([(x, -width/2, 0), (x, width/2, 4)])
            k = i*2
            if i:
                indices.extend([k-2,k,k-1, k-1,k,k+1])
        define(key, layer, name, points, indices, material, role)

    strip("LongRoad", pb.ROAD, "Pavement", 65536, 400, 2048, "support", "Fast")
    put("RoadCurve", "LongRoad", (0, 1550, 0.125))
    strip("LongRail", pb.OBJECT, "Guard", 62000, 15, 64, "solid", "Wood")
    put("GuardRail", "LongRail", (0, 1800, 90))

    # Reuse actual local part geometry including the two independently offset piers.
    templates = world_objects.profiles()
    world_objects.compile_rows(world_objects.templates([{"object": k} for k in
                               ("spruce", "lowShoulder", "overpass", "block", "brush")]), templates)
    groups = defaultdict(list)
    for body in templates["bodies"]:
        groups[body["id"]].append(body)
    for model, layer, names in (("overpass", pb.OBJECT, ("Deck", "Girder", "WestPier", "EastPier")),
                                ("spruce", pb.VEGETATION, ("Trunk", "Crown")),
                                ("brush", pb.VEGETATION, ("Shrub",)), ("block", pb.OBJECT, ("Rock",)),
                                ("lowShoulder", pb.ROAD, ("LowLip",))):
        for body, name in zip(groups[model], names, strict=True):
            define(model+name, layer, name, body["vertices"], body["indices"], body["material"], body["role"])

    for name in ("Deck", "Girder", "WestPier", "EastPier"):
        put("BridgeA", "overpass"+name, (0, 0, 0))
    for name in ("Trunk", "Crown"):
        put("Conifer", "spruce"+name, (-1300.25, -1234.125, 0), -17.5)
    put("Shoulder", "lowShoulderLowLip", (-300, 1750, 0), 90)
    put("Below", "blockRock", (700, -1100, -700))
    put("Above", "blockRock", (700, -1100, 700))
    for i in range(300):
        put(f"Dense_{i:03d}", "brushShrub", (10 + i%20*50, 2010 + i//20*60, 0))
    for i in range(2048):
        put(f"FarBrush_{i:04d}", "brushShrub", (FAR[0]+i%64*250, FAR[1]+2000+i//64*250, FAR[2]), i%4*90)
    define("Summit", pb.DISTANT, "Horizon", [(0,0,0), (1000,0,20), (500,500,1500)],
           [0,1,2], "Granite", asset="SummitMesh")
    put("SummitProxy", "Summit", (FAR[0], FAR[1]-4000, FAR[2]))
    return src


def legacy(src, folder):
    """One original instance per name. The old reader needs mesh proxies for sample arrays."""
    shapes = {s.id: s for s in src.shapes}
    rows = defaultdict(list)
    for item in src.items:
        rows[item.id].append(item)
    data = dict(placements=[], bodies=[], visuals=[], part_ids=[])
    emitted = set()
    for name, parts in rows.items():
        item = parts[0]
        key = "_".join(sorted(p.definition_id for p in parts))
        data["placements"].append(dict(id=name, object=key, positionM=[x/100 for x in item.position_cm],
                                       yaw=item.yaw_deg))
        if key in emitted:
            continue
        emitted.add(key)
        for p in parts:
            shape = shapes[p.definition_id]
            part, geometry = shape.part, shape.part.geometry
            xyz = iter(geometry.xyz_cm)
            points = list(zip(xyz, xyz, xyz, strict=True))
            indices = list(geometry.indices)
            if shape.layer == pb.HEIGHT:
                indices = [0,1,3, 1,4,3, 1,2,4, 2,5,4]
            elif shape.layer == pb.ROUTE:
                indices = [0,1,2]
            data["part_ids"].append(part.part_id)
            data["bodies"].append(dict(id=key, role=part.role, material=part.material_id,
                                       vertices=points, indices=indices))
    entry = {"id": src.scene_id}
    wire.object_files(entry, data, output=folder)
    return entry


def queries():
    def box(lo, hi=None):
        return pb.Extent(lo=lo, hi=lo if hi is None else hi)

    x, y, z = FAR
    west = box((-31000,-2000,-1000), (0,2000,1000))
    east = box((0,-2000,-1000), (31000,2000,1000))
    middle = box((-1500,-100,-1), (1500,1900,600))
    return {
        "near": [box((-1500,-1600,-800), (1500,1900,1000))],
        "empty": [box((-99500,-99500,0))],
        "negative": [box((-1300.25,-1234.125,500))],
        "boundary": [box((-1000,0,5.125))],
        "seam": [box((0,0,5.125))],
        "far_seam": [box((x,y,z+5.125))],
        "far_left": [box((x-0.000001,y,z+5.125))],
        "far_right": [box((x+0.000001,y,z+5.125))],
        "far": [box((x-2000,y-5000,z), (x+16000,y+11000,z+1600))],
        "summit": [box((x+500,y-3500,z+1500))],
        "upper": [box((700,-1100,800))],
        "lower": [box((700,-1100,-600))],
        "bridge": [box((-1100,0,100), (1100,0,350))],
        "complex": [box((0,1550,1), (1,1551,2))],
        "rail_west": [box((-31000,1800,90))],
        "rail_east": [box((31000,1800,94))],
        "dense": [box((0,2000,0), (1000,3000,300))],
        "overlap": [west, middle, east, middle],
        "reverse": [middle, east, middle, west],
    }


def expected(src, boxes):
    """World-space AABB intersections from source vertices, independent of directory/page layout."""
    shapes = {shape.id: shape for shape in src.shapes}
    hits = {}
    for item in src.items:
        part = shapes[item.definition_id].part
        key = stable(item.id), stable(part.part_id)
        require(key == (item.stable_id, part.stable_id), f"bad identity {item.id}/{part.part_id}")
        angle = radians(item.yaw_deg)
        c, s = cos(angle), sin(angle)
        x, y, z = item.position_cm
        coords = iter(part.geometry.xyz_cm)
        points = [(x+u*c-v*s, y+v*c+u*s, z+w) for u,v,w in zip(coords, coords, coords, strict=True)]
        spans = [(round(min(axis), 6), round(max(axis), 6)) for axis in zip(*points, strict=True)]
        if any(all(box.lo[i] <= hi and box.hi[i] >= lo for i,(lo,hi) in enumerate(spans)) for box in boxes):
            require(key not in hits, f"duplicate source identity {key}")
            hits[key] = item
    return [hits[key] for key in sorted(hits)]
