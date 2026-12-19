"""Single offline codec for staged world data. Authoring JSON never goes to the game."""
from pathlib import Path
import sys

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent))

from environment import ROOT, require
from world_objects import FEATURES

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
MAX_INSTANCES = 1_000_000
STREAMS = {"objects":"objects.pb","instances":"instances.pb","visuals":"visuals.pb"}


def geometry(out, row):
    out.xyz_cm.extend(n for point in row["vertices"] for n in point)
    out.indices.extend(row["indices"])


def object_files(entry, objects, workspace=ROOT):
    """Compile each referenced template once. Placement order is the native contact order."""
    from zlib import crc32
    import world_objects
    name = entry["id"]
    files = {}

    def emit(key, content):
        filename = name+"."+STREAMS[key]
        entry[key] = filename
        files[filename] = content

    if not objects["visuals"] and not objects["bodies"]:
        return files
    rows = objects["placements"]
    keys = sorted({r["object"] for r in rows})
    require(len(keys)<=1024 and 0<len(rows)<=MAX_INSTANCES, f"{name}: definition/instance count")
    local = world_objects.profiles()
    world_objects.compile_rows([dict(id=k,object=k,positionM=[0,0,0],yaw=0) for k in keys],local,workspace)
    if local["visuals"]:
        views = pb.VisualBindings(major=1,scene_id=name)
        for v in local["visuals"]:
            view = views.bindings.add(definition_id=v["id"])
            if "mesh" in v:
                view.mesh = v["mesh"]
                view.size_cm.extend(v["size"])
            else:
                geometry(view.panel,v)
                view.color.extend(v["color"])
        emit("visuals",serialize(views))
    directory = pb.ObjectDirectory(major=1,scene_id=name,units="cm_deg",total=len(rows))
    defs = {k:directory.definitions.add(id=k) for k in keys}
    for b in local["bodies"]:
        part = defs[b["id"]].parts.add(role=b["role"],material_id=b["material"])
        geometry(part.geometry,b)
    stream = bytearray()
    for start in range(0,len(rows),BLOCK):
        chunk = pb.InstanceChunk(major=1,ordinal=len(directory.blocks))
        for row in rows[start:start+BLOCK]:
            chunk.items.add(id=row["id"],definition_id=row["object"],
                            position_cm=[v*100 for v in row["positionM"]],yaw_deg=row["yaw"])
        data = serialize(chunk)
        require(len(data)<=1048576, f"{name}: oversized block {chunk.ordinal}")
        directory.blocks.add(offset=len(stream),length=len(data),count=len(chunk.items),crc32=crc32(data))
        stream.extend(data)
    if len(rows)<=BLOCK:
        directory.inline_block = bytes(stream)
    else:
        require(len(stream)<=192*1024*1024, f"{name}: instance stream too large")
        emit("instances",bytes(stream))
    emit("objects",serialize(directory))
    return files

CATALOG = "Scenes.pb"
KINDS = {"Physics.pb":"physics", ".objects.pb":"objects", ".instances.pb":"instances",
         ".visuals.pb":"visuals", ".bin":"terrain", ".trails":"trails", ".field":"field", ".contact":"contact"}
WORLD_FIELDS = {"light":"light","altitudeMeters":"altitude_meters","snowFromY":"snow_from_y_cm",
                "tileMaterials":"tile_materials","finishX":"finish_x_cm","route":"route"}
PROFILE_FIELDS = {"minX":"min_x_cm","halfWidth":"half_width_cm","timedLength":"timed_length_cm",
                  "heightCm":"height_cm","surface":"surface"}
PROFILE_PAIRS = {"sections":"sections","ramps":"ramps","snowBands":"snow_bands","straights":"straights"}
ENTRY_FIELDS = ("id","level","mode","variant","field","contact","objects","instances","visuals")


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
    from zlib import crc32
    raw = serialize(catalog)
    return serialize(pb.SceneManifest(catalog=raw,crc32=crc32(raw)))


def unpack(content):
    from zlib import crc32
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
    from zlib import crc32
    crc = 0
    with path.open("rb") as stream:
        while block:=stream.read(1024*1024):
            crc = crc32(block,crc)
    return path.stat().st_size,crc


def catalog_bytes(folder, data, *, baking=False, overrides=None):
    from zlib import crc32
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
    return dict(default=catalog.default_scene,scenes=scenes,files=files)


if __name__=="__main__":
    import json
    # Only transient PowerShell pipeline output. No second on-disk catalog.
    print(json.dumps(read_catalog(Path(sys.argv[1]),verify="--verify" in sys.argv[2:]),allow_nan=False))
