"""Single offline codec for staged world data. Authoring JSON never goes to the game."""
from pathlib import Path
from io import BytesIO
from math import sin, cos, radians
import re
import sys
from zlib import crc32

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent))

from environment import ROOT, require
import world_objects
from world_objects import FEATURES, INT32_MAX, MAX_CM, stable_id, legacy_part_id, valid_name

sys.path.insert(0, str(ROOT/"Scripts/Protocol"))
import generate
generate.python_runtime()
sys.path.insert(0, str(generate.GENERATED))
from World import runtime_pb2 as pb

PHYSICS = "Physics.pb"


def serialize(message):
    return message.SerializeToString(deterministic=True)


def physics_bytes(data):
    msg = pb.Physics(major=1)
    for m in data["materials"]:
        msg.materials.add(name=m["name"], resistance=m["resistance"], grip=m["grip"],
                          hardness=m["hardness"], drag_per_m=m["dragPerM"])
    for name, f in zip(FEATURES, data["features"], strict=True):
        msg.features.add(id=name, mode=f["mode"], radius_cm=f["radiusCm"], height_scale=f["heightScale"],
                         taper=f["taper"], posts=f["posts"], continuous=f["continuous"], retention=f["retention"])
    return serialize(msg)


def read_physics(folder):
    msg = pb.Physics.FromString((folder/PHYSICS).read_bytes())
    require(msg.major==1 and [f.id for f in msg.features]==FEATURES,"Physics version or feature IDs")
    return dict(materials=[dict(name=m.name,resistance=m.resistance,grip=m.grip,hardness=m.hardness,
                                dragPerM=m.drag_per_m) for m in msg.materials],
                features=[dict(mode=f.mode,radiusCm=f.radius_cm,heightScale=f.height_scale,taper=f.taper,
                               posts=f.posts,continuous=f.continuous,retention=f.retention) for f in msg.features])

BLOCK = 256
MAX_BLOCK_BYTES = 1 << 20
STREAMS = {"objects":"objects.pb","instances":"instances.pb","visuals":"visuals.pb"}


def geometry(out, row):
    out.xyz_cm.extend(n for point in row["vertices"] for n in point)
    out.indices.extend(row["indices"])


def message_bytes(message):
    require(message.ByteSize() <= INT32_MAX, f"{message.DESCRIPTOR.name} exceeds protobuf int32 length")
    return serialize(message)


def part_key(part):
    return legacy_part_id(part.role, part.geometry.xyz_cm, part.geometry.indices)


def register(seen, number, label):
    require(number and number not in seen, f"Duplicate or conflicting ID {label}")
    seen.add(number)


def meshes_by_definition(directory, views):
    # The triangle inequality makes the common case constant time per placement.
    result = {d.id: [part.geometry for part in d.parts] for d in directory.definitions}
    for binding in views.bindings:
        if binding.HasField("panel"):
            result[binding.definition_id].append(binding.panel)
    for key, meshes in result.items():
        extent = max((abs(n) for g in meshes for n in g.xyz_cm), default=0)
        result[key] = (2 * extent, meshes)
    return result


def check_transform(bounds, origin, yaw):
    margin, meshes = bounds
    if max(map(abs, origin)) + margin <= MAX_CM:
        return
    c, s = cos(radians(yaw)), sin(radians(yaw))
    x, y, z = origin
    for mesh in meshes:
        values = iter(mesh.xyz_cm)
        for u, v, w in zip(values, values, values, strict=True):
            require(all(abs(round(t, 6)) <= MAX_CM for t in (x+c*u-s*v, y+s*u+c*v, z+w)),
                    "Transformed coordinates outside world domain")


def object_files(entry, objects, workspace=ROOT, *, output=None, legacy=False):
    """Production writes blocks directly into staging. Tests can request in-memory bytes."""
    name = entry["id"]
    require(valid_name(name), "Invalid object scene ID")
    files = {}

    def emit(key, content):
        filename = name+"."+STREAMS[key]
        entry[key] = filename
        if output is None:
            files[filename] = content
        else:
            files[filename] = output/filename
            with files[filename].open("xb") as target:
                target.write(content)

    rows = objects.get("placements", [])
    if not rows:
        require(not objects["visuals"] and not objects["bodies"], "Missing placements")
        return files
    require(len(rows) <= INT32_MAX, f"{name}: instance count exceeds native int32 index")
    templates = world_objects.templates(rows)
    if "part_ids" in objects:
        local = objects
    else:
        local = world_objects.profiles()
        local["part_ids"] = []
        world_objects.compile_rows(templates, local, workspace, part_ids=local["part_ids"])
    views = pb.VisualBindings(major=1, scene_id=name)
    for v in local["visuals"]:
        view = views.bindings.add(definition_id=v["id"])
        if "mesh" in v:
            require(len(v["mesh"]) <= 512, "Mesh path too long")
            view.mesh = v["mesh"]
            view.size_cm.extend(v["size"])
        else:
            geometry(view.panel,v)
            view.color.extend(v["color"])
    if views.bindings:
        emit("visuals", message_bytes(views))
    directory = pb.ObjectDirectory(major=1, scene_id=name, units="cm_deg", total=len(rows))
    if not legacy:
        directory.identity_version = 1
    defs = {r["id"]: directory.definitions.add(id=r["id"]) for r in templates}
    part_numbers = {k: set() for k in defs}
    labels = {}
    for b, authored in zip(local["bodies"], local["part_ids"], strict=True):
        part = defs[b["id"]].parts.add(role=b["role"], material_id=b["material"])
        geometry(part.geometry,b)
        key = authored or part_key(part)
        number = stable_id(key)
        register(part_numbers[b["id"]], number, f"{b['id']}.{key}")
        require(labels.setdefault(number, key.lower()) == key.lower(), "Conflicting part ID")
        if legacy:
            require(key == part_key(part), "Cannot drop explicit part identity in legacy comparison")
        else:
            part.part_id, part.stable_id = key, number

    bounds = meshes_by_definition(directory, views)
    seen = set()
    external = len(rows) > BLOCK
    disk = output is not None and external
    if disk:
        filename = name+"."+STREAMS["instances"]
        entry["instances"] = filename
        files[filename] = output/filename
    with ((output/filename).open("xb") if disk else BytesIO()) as stream:
        for start in range(0,len(rows),BLOCK):
            chunk = pb.InstanceChunk(major=1,ordinal=len(directory.blocks))
            for row in rows[start:start+BLOCK]:
                number = world_objects.placement(row)
                register(seen, number, row["id"])
                position = [v*100 for v in row["positionM"]]
                check_transform(bounds[row["object"]], position, row["yaw"])
                item = chunk.items.add(id=row["id"], definition_id=row["object"],
                                       position_cm=position, yaw_deg=row["yaw"])
                if not legacy:
                    item.stable_id = number
            data = serialize(chunk)
            require(len(data) <= MAX_BLOCK_BYTES, f"{name}: oversized block {chunk.ordinal}")
            directory.blocks.add(offset=stream.tell(), length=len(data), count=len(chunk.items), crc32=crc32(data))
            stream.write(data)
        if not external:
            directory.inline_block = stream.getvalue()
        elif not disk:
            emit("instances", stream.getvalue())
    emit("objects", message_bytes(directory))
    return files


PARTITION = {"partition":"partition.pb", "pages":"pages.pb"}
CATALOG = "Scenes.pb"
KINDS = {".partition.pb":"partition", ".pages.pb":"pages", "Physics.pb":"physics", ".objects.pb":"objects", ".instances.pb":"instances",
         ".visuals.pb":"visuals", ".bin":"terrain", ".trails":"trails", ".field":"field", ".contact":"contact"}
WORLD_FIELDS = {"light":"light","altitudeMeters":"altitude_meters","snowFromY":"snow_from_y_cm",
                "tileMaterials":"tile_materials","finishX":"finish_x_cm","route":"route"}
PROFILE_FIELDS = {"minX":"min_x_cm","halfWidth":"half_width_cm","timedLength":"timed_length_cm",
                  "heightCm":"height_cm","surface":"surface"}
PROFILE_PAIRS = {"sections":"sections","ramps":"ramps","snowBands":"snow_bands","straights":"straights"}
ENTRY_FIELDS = ("id","level","mode","variant","field","contact","objects","instances","visuals",*PARTITION)


def write_point(out, point):
    out.x_cm, out.y_cm, out.yaw_deg = point["xCm"],point["yCm"],point["yaw"]


def read_point(point):
    return dict(xCm=point.x_cm,yCm=point.y_cm,yaw=point.yaw_deg)


def encode_world(dst, src):
    require(set(src)<=set(WORLD_FIELDS)|{"fog","ground","stations","laneCenters","profile","spawn","spawns"},
            f"Unexpected compiled fields: {set(src)}")
    dst.fog.extend(src["fog"])
    for key,attr in WORLD_FIELDS.items():
        if key in src:
            setattr(dst,attr,src[key])
    for key in ("ground","stations"):
        for x,y in src.get(key,[]):
            getattr(dst,key).add(first=x,second=y)
    dst.lane_centers_cm.extend(src.get("laneCenters",[]))
    if "profile" in src:
        p = src["profile"]
        require(set(p)<=set(PROFILE_FIELDS)|set(PROFILE_PAIRS),"Unexpected compiled profile fields")
        for key,attr in PROFILE_FIELDS.items():
            if key in p:
                setattr(dst.profile,attr,p[key])
        for key,attr in PROFILE_PAIRS.items():
            for x,y in p.get(key,[]):
                getattr(dst.profile,attr).add(first=x,second=y)
    if "spawn" in src:
        write_point(dst.start,src["spawn"])
    for name,point in src.get("spawns",{}).items():
        entry = dst.spawns.add(name=name)
        if "guide" in point:
            entry.guide = point["guide"]
        else:
            write_point(entry.point,point)


def decode_world(src):
    out = {k:getattr(src,v) for k,v in WORLD_FIELDS.items() if src.HasField(v)}
    out["fog"] = list(src.fog)
    if src.HasField("profile"):
        p = src.profile
        profile = {k:getattr(p,v) for k,v in PROFILE_FIELDS.items() if p.HasField(v)}
        for key,attr in PROFILE_PAIRS.items():
            if getattr(p,attr) or not p.HasField("height_cm"):
                profile[key] = [[v.first,v.second] for v in getattr(p,attr)]
        out["profile"] = profile
    else:
        out["ground"] = [[v.first,v.second] for v in src.ground]
    if src.stations:
        out["stations"] = [[v.first,v.second] for v in src.stations]
        out["laneCenters"] = list(src.lane_centers_cm)
    if src.HasField("start"):
        out["spawn"] = read_point(src.start)
    if src.spawns:
        out["spawns"] = {s.name:dict(guide=s.guide) if s.HasField("guide") else read_point(s.point) for s in src.spawns}
    return out


def wrap(catalog):
    raw = serialize(catalog)
    return serialize(pb.SceneManifest(catalog=raw,crc32=crc32(raw)))


def unpack(content):
    msg = pb.SceneManifest.FromString(content)
    require(msg.HasField("crc32") and msg.crc32==crc32(msg.catalog),"Scenes.pb catalog CRC")
    data = pb.Catalog.FromString(msg.catalog)
    require(data.major==1 and not data.baking,"Unsupported or provisional Scenes.pb")
    return data


def payload(name):
    from pathlib import Path
    require(Path(name).name==name and ".." not in name,f"Bad payload name {name}")
    kind = next((v for k,v in KINDS.items() if name.endswith(k)),None)
    require(kind,f"Unknown payload {name}")
    return pb.Payload(name=name,kind=kind,major=1)


def checksum(path):
    crc = 0
    with path.open("rb") as stream:
        while block:=stream.read(1024*1024):
            crc = crc32(block,crc)
    return path.stat().st_size,crc


def catalog_bytes(folder, data, *, baking=False, overrides=None):
    out = pb.Catalog(major=1,default_scene=data["default"],baking=baking)
    for entry in data["scenes"]:
        require(set(entry)<=set(ENTRY_FIELDS)|{"world"},f"Unexpected fields in {entry['id']}")
        scene = out.scenes.add(**{k:entry[k] for k in ENTRY_FIELDS if k in entry})
        encode_world(scene.world,entry["world"])
        require(decode_world(scene.world)==entry["world"],"Lossy scene conversion "+entry["id"])
    require(len(set(data["files"]))==len(data["files"]),"Duplicate map payload")
    for name in data["files"]:
        record = payload(name)
        if overrides and name in overrides:
            record.length,record.crc32 = len(overrides[name]),crc32(overrides[name])
        elif not (baking and record.kind=="field"):
            record.length,record.crc32 = checksum(folder/name)
        out.files.append(record)
    return wrap(out)


def verify_geometry(g):
    size = len(g.xyz_cm)
    require(size and size % 3 == 0 and all(abs(x) <= MAX_CM for x in g.xyz_cm),
            "Invalid geometry coordinates")
    require(g.indices and len(g.indices) % 3 == 0 and max(g.indices) < size // 3,
            "Invalid geometry indices")


def verify_identity(record, modern, number):
    require(record.HasField("stable_id") == modern and (not modern or record.stable_id == number),
            "Missing, mixed or inconsistent stable_id")


def verify_objects(folder, entry, materials):
    """Read back staged or historical objects independently, one instance block at a time."""
    scene = entry["id"]

    def load(key, message):
        path = folder/entry[key]
        require(0 < path.stat().st_size <= INT32_MAX, f"{path}: protobuf length")
        return message.FromString(path.read_bytes())

    d = load("objects", pb.ObjectDirectory)
    modern = d.HasField("identity_version")
    require(d.major == 1 and d.scene_id == scene and d.units == "cm_deg" and
            (not modern or d.identity_version == 1) and 0 < d.total <= INT32_MAX and
            len(d.blocks) == (d.total + BLOCK - 1) // BLOCK and
            d.HasField("inline_block") == (d.total <= BLOCK) == ("instances" not in entry),
            f"{scene}: invalid directory header or total")
    definitions = set()
    labels = {}
    for definition in d.definitions:
        require(valid_name(definition.id) and definition.id.lower() not in definitions,
                "Invalid or duplicate definition")
        definitions.add(definition.id.lower())
        numbers = set()
        for part in definition.parts:
            require(part.role in ("solid","support","volume") and part.material_id in materials and
                    (part.role != "volume" or len(part.geometry.xyz_cm) == 24), "Invalid role or material_id")
            verify_geometry(part.geometry)
            require(part.HasField("part_id") == modern, "Missing or mixed part_id")
            key = part.part_id if modern else part_key(part)
            number = stable_id(key)
            verify_identity(part, modern, number)
            register(numbers, number, key)
            require(labels.setdefault(number, key.lower()) == key.lower(), "Conflicting part ID")
    views = pb.VisualBindings()
    if "visuals" in entry:
        views = load("visuals", pb.VisualBindings)
        require(views.major == 1 and views.scene_id == scene and views.bindings, "Invalid visual header")
        keys = {definition.id for definition in d.definitions}
        for view in views.bindings:
            require(view.definition_id in keys, "Invalid visual reference")
            if view.HasField("panel"):
                require(not view.mesh and not view.size_cm and len(view.color) == 3 and
                        all(0 <= value <= MAX_CM for value in view.color), "Invalid panel")
                verify_geometry(view.panel)
            else:
                require(not view.color and len(view.size_cm) == 3 and
                        all(0 < value <= MAX_CM for value in view.size_cm) and len(view.mesh) <= 512 and
                        re.fullmatch(r"/Game/RidgeRide/Environment/(?:[A-Za-z0-9_]+/)*([A-Za-z0-9_]+)\.\1", view.mesh),
                        "Invalid mesh or dimensions")

    bounds = meshes_by_definition(d, views)
    seen = set()
    with (BytesIO(d.inline_block) if d.HasField("inline_block") else (folder/entry["instances"]).open("rb")) as stream:
        for i, block in enumerate(d.blocks):
            require(block.HasField("offset") and block.offset == stream.tell() and
                    block.count == min(BLOCK, d.total - i*BLOCK) and 0 < block.length <= MAX_BLOCK_BYTES and
                    block.HasField("crc32"), f"{scene}: invalid block {i} extent")
            data = stream.read(block.length)
            require(len(data) == block.length and crc32(data) == block.crc32, f"{scene}: block {i} length or CRC")
            chunk = pb.InstanceChunk.FromString(data)
            require(chunk.major == 1 and chunk.HasField("ordinal") and chunk.ordinal == i and
                    len(chunk.items) == block.count, f"{scene}: invalid block {i} header")
            for item in chunk.items:
                number = stable_id(item.id)
                verify_identity(item, modern, number)
                register(seen, number, item.id)
                require(item.definition_id in bounds and item.HasField("yaw_deg") and abs(item.yaw_deg) <= 360 and
                        len(item.position_cm) == 3 and all(abs(x) <= MAX_CM for x in item.position_cm),
                        f"Invalid placement {item.id}")
                check_transform(bounds[item.definition_id], item.position_cm, item.yaw_deg)
        require(not stream.read(1) and len(seen) == d.total, f"{scene}: trailing data or count mismatch")


def read_catalog(folder, verify=False):
    catalog = unpack((folder/CATALOG).read_bytes())
    scenes = []
    for item in catalog.scenes:
        scene = {key:getattr(item,key) for key in ENTRY_FIELDS if getattr(item,key)}
        scene["world"] = decode_world(item.world)
        scenes.append(scene)
    files = []
    for f in catalog.files:
        require(f.name not in files and payload(f.name).kind==f.kind and f.major==1 and
                f.length>0 and f.HasField("crc32"),f"Invalid payload metadata {f.name}")
        files.append(f.name)
        if verify:
            require(checksum(folder/f.name)==(f.length,f.crc32),f"Payload mismatch {f.name}")
    if verify:
        require(PHYSICS in files, "Missing physics payload")
        materials = {m["name"] for m in read_physics(folder)["materials"]}
        expected = set()
        for scene in scenes:
            require(valid_name(scene["id"]), "Invalid scene name")
            for key, suffix in STREAMS.items():
                if key in scene:
                    require("objects" in scene and scene[key] == scene["id"] + "." + suffix and
                            scene[key] in files and scene[key] not in expected, "Invalid object payload reference")
                    expected.add(scene[key])
            if PARTITION.keys() & scene.keys():
                from world_partition import verify_partition
                require("objects" not in scene and "field" not in scene, "Expected isolated partition profile")
                for key, suffix in PARTITION.items():
                    name = scene["id"] + "." + suffix
                    require(scene.get(key) == name and name in files and name not in expected,
                            "Invalid partition payload reference")
                    expected.add(name)
                verify_partition(folder, scene["id"], materials)
            if "objects" in scene:
                verify_objects(folder, scene, materials)
        require(expected == {f for f in files if payload(f).kind in (STREAMS | PARTITION)}, "Unreferenced object payload")
    return dict(default=catalog.default_scene,scenes=scenes,files=files)


if __name__=="__main__":
    import json
    # Only transient PowerShell pipeline output. No second on-disk catalog.
    print(json.dumps(read_catalog(Path(sys.argv[1]),verify="--verify" in sys.argv[2:]),allow_nan=False))
