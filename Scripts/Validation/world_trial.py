"""Offline P2 inputs. Only the A/C controls use JSON; never write into an installation."""
from pathlib import Path
import json
import sys
from zlib import crc32

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "Protocol"))
from generate import GENERATED, python_runtime, require
python_runtime()
sys.path.insert(0, str(GENERATED))
from World import object_trial_pb2 as pb


def geometry(out, row):
    out.xyz_cm.extend(n for p in row["vertices"] for n in p)
    out.indices.extend(row["indices"])


def encode(rows, target, shared):
    for b in rows["bodies"]:
        dst = target.parts if shared else target.bodies
        part = dst.add(id=b["id"], role=b["role"], material_id=b["material"])
        geometry(part.geometry, b)
    for v in rows["visuals"]:
        visual = target.visuals.add(id=v["id"])
        if "mesh" in v:
            visual.mesh = v["mesh"]
            visual.size_cm.extend(v["size"])
            visual.origin_cm.extend(v["origin"])
            visual.yaw_deg = v["yaw"]
        else:
            visual.color.extend(v["color"])
            geometry(visual.panel, v)


def packed(definitions, items, limit):
    index = pb.Directory(major=1, units="cm_deg", total=len(items))
    for row in definitions:
        encode(row, index.definitions.add(id=row["id"]), True)
    payload = bytearray()
    for start in range(0, len(items), limit):
        chunk = pb.InstanceChunk(major=1, ordinal=len(index.blocks))
        for i in items[start:start+limit]:
            chunk.items.add(id=i["id"], definition_id=i["object"], position_cm=i["cm"], yaw_deg=i["yaw"])
        data = chunk.SerializeToString()
        index.blocks.add(offset=len(payload), length=len(data), count=len(chunk.items), crc32=crc32(data))
        payload.extend(data)
    return index.SerializeToString(), bytes(payload)


def shared_files(index, stream, compact, omit_empty=False):
    directory = pb.Directory.FromString(index)
    if (omit_empty and directory.major == 1 and directory.units == "cm_deg" and directory.HasField("total")
            and not directory.total and not directory.definitions and not directory.blocks and not stream
            and not directory.HasField("inline_block")):
        return {}
    if compact and len(directory.blocks) <= 1 and directory.total <= 256 and len(stream) <= 1048576:
        directory.inline_block = stream
        return {"directory.pb": directory.SerializeToString()}
    return {"directory.pb": index, "instances.pb": stream}


def fixtures(case, source, temp, limit, compact=False):
    import test_world_baseline as base
    files, meta = base.fixture(case, source, temp)
    expanded = pb.Expanded(major=1)
    rows = base.placement(case)
    converted = base.world_objects.profiles()
    base.world_objects.compile_rows(rows,converted)
    full = {k:converted[k] for k in ("bodies","visuals")}
    encode(full, expanded, False)
    ids = sorted({r["object"] for r in rows})
    local = [dict(id=k, object=k, positionM=[0, 0, 0], yaw=0) for k in ids]
    (temp/"local.json").write_text(json.dumps(local), encoding="utf8")
    templates = base.world_objects.profiles()
    base.world_objects.compile_objects(temp, "local.json", templates)
    defs = [dict(id=k, **{name: [r for r in templates[name] if r["id"] == k]
                          for name in ("bodies", "visuals")}) for k in ids]
    items = [dict(id=r["id"], object=r["object"], cm=[v*100 for v in r["positionM"]], yaw=r["yaw"]) for r in rows]
    shared = dict(major=1, units="cm_deg", total=len(items), definitions=defs, items=items)
    index, stream = packed(defs, items, limit)
    return files, meta, {
        "A": {"expanded.json":json.dumps(full,separators=(",",":"),allow_nan=False).encode()},
        "B": {"expanded.pb": expanded.SerializeToString()},
        "C": {"shared.json": json.dumps(shared, separators=(",", ":"), allow_nan=False).encode()},
        "D": shared_files(index, stream, compact),
    }
