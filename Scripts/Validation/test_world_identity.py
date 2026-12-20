"""Compile the same two-pier bridge in multiple orders and compare the installed numeric contacts."""
from copy import deepcopy
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_world_capacity import LAB, ROOT, check_build, install, pb, require, stable, wire, write_table, Monitor
import world_objects as objects


def compile_bridge(work, definition, rows, legacy=False):
    path = work/"Assets/WorldObjects/Definitions.json"
    path.parent.mkdir(exist_ok=True, parents=True)
    path.write_text(json.dumps({"Viaduct": definition}), encoding="utf8")
    src = work/"Placement.json"
    src.write_text(json.dumps(rows), encoding="utf8")
    data = objects.profiles()
    objects.compile_objects(work, src.name, data, work, compact=True)
    entry = {"id": LAB}
    with TemporaryDirectory(dir=work) as tmp:
        wire.object_files(entry, data, work, output=Path(tmp), legacy=legacy)
        wire.verify_objects(Path(tmp), entry, {m["name"] for m in data["materials"]})
        return {k: (Path(tmp)/entry[k]).read_bytes() for k in wire.STREAMS if k in entry}


def mapping(files):
    directory = pb.ObjectDirectory.FromString(files["objects"])
    modern = directory.HasField("identity_version")
    stream = files.get("instances", directory.inline_block)
    result = {}
    for block in directory.blocks:
        chunk = pb.InstanceChunk.FromString(stream[block.offset:block.offset+block.length])
        for item in chunk.items:
            require(not modern or item.stable_id == stable(item.id), "writer instance ID")
            for part in directory.definitions[0].parts:
                key = part.part_id if modern else wire.part_key(part)
                require(not modern or part.stable_id == stable(key), "writer part ID")
                xs = part.geometry.xyz_cm[::3]
                identity = (item.id, key)
                require(identity not in result, "duplicate contact")
                result[identity] = (stable(item.id), stable(key), item.position_cm[0]+(min(xs)+max(xs))/2)
    return result


def check_native(trial, dest, manifest, files, expected):
    install(trial/"RidgeRide/Maps", manifest, files)
    dest.mkdir()
    args = [str(trial/"RidgeRide.exe"), "--scene", LAB, "--quick_start", "1", "-nullrhi",
            "-nosound", "-unattended", "-forcelogflush", f"-UserDir={dest}", f"-abslog={dest/'game.log'}",
            "-ExecCmds=Automation Now;RunTests RidgeRide.Capacity.Identity;Quit",
            "-TestExit=Automation Test Queue Empty"]
    (dest/"command.txt").write_text(subprocess.list2cmdline(args), encoding="utf8")
    proc = Monitor(dest)(args, cwd=trial, timeout=120, creationflags=subprocess.CREATE_NO_WINDOW)
    text = (dest/"game.log").read_text(encoding="utf-8-sig")
    require(proc.returncode == 0 and "Result={Success} Name={Identity}" in text and
            not re.search(r"Result=\{Fail|Fatal error:|Ensure condition failed|LogTemp: Error:", text), str(dest))
    rows = re.findall(r"ContactKey (\w+) (\d+) (\w+) (\d+) ([-\d.]+)", text)
    actual = {(i,p): (int(x),int(y),float(z)) for i,x,p,y,z in rows}
    require(len(rows) == len(actual) and actual == expected, f"{dest} native contact mismatch")


def exercise(report, package=None):
    report.mkdir(parents=True)
    source = objects.read_json(ROOT/"Assets/WorldObjects/Definitions.json")["overpass"]
    require([p["shape"] for p in source["parts"]].count("pier") == 2, "Need two same-type piers")
    bridge = deepcopy(source)
    for part, key in zip(bridge["parts"], ("Deck", "Girder", "WestPier", "EastPier"), strict=True):
        part["id"] = key
    original = [dict(id="BridgeA", object="Viaduct", positionM=[0,0,0], yaw=0)]
    expanded = [dict(original[0], id=f"Other_{i}", positionM=[(i+1)*40,0,0]) for i in range(256)] + original
    scratch = ROOT/"Saved/Temp/Tests"
    scratch.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=scratch) as root:
        work = Path(root)
        if package:
            before = check_build(package, report, "before")
            trial = Path(shutil.copytree(package, work/"Probe", ignore=shutil.ignore_patterns("Profile","Saved")))
            manifest = wire.unpack((package/"RidgeRide/Maps"/wire.CATALOG).read_bytes())
        inserted = dict(bridge, parts=[dict(bridge["parts"][2], id="OtherPier", offsetM=[35,0,0]),
                                       *reversed(bridge["parts"])])
        rows = []
        for name, definition, placements, legacy in (
            ("explicit", bridge, original, False), ("reorder", dict(bridge, parts=bridge["parts"][::-1]), original, False),
            ("insert", inserted, expanded, False), ("appearance", dict(bridge, visual="slab"), original, False),
            ("legacy", source, original, True), ("migrated", source, original, False),
            ("legacyReorder", dict(source, parts=source["parts"][::-1]), original, True)):
            files = compile_bridge(work, definition, placements, legacy)
            keys = mapping(files)
            if name == "explicit":
                baseline = keys
                require(keys["BridgeA","WestPier"][2] == -1050 and keys["BridgeA","EastPier"][2] == 1050,
                        "Pier identities reversed")
            elif name == "legacy":
                migrated = keys
            elif name in ("migrated","legacyReorder"):
                require(keys == migrated, name)
            else:
                require(all(keys[k] == v for k,v in baseline.items()), name)
            if package:
                check_native(trial, report/name, manifest, files, keys)
            rows.extend(dict(case=name, instance=i, part=p, instance_id=x, part_id=y, center_cm=z)
                        for (i,p),(x,y,z) in keys.items())
            write_table(report/"contacts.csv", rows)
            print("PASS", name, len(keys), flush=True)
        for name, definition, placements in (
            ("duplicate part", dict(bridge,parts=[*bridge["parts"],dict(bridge["parts"][0],id="deck")]), original),
            ("ambiguous legacy", dict(source, parts=source["parts"]*2), original),
            ("duplicate instance", bridge, expanded+[dict(original[0],id="bridgea")]),
            ("conflicting hash", bridge, original)):
            with patch.object(objects, "stable_id", (lambda k: 1) if name=="conflicting hash" else objects.stable_id):
                try:
                    compile_bridge(work, definition, placements)
                except ValueError as exc:
                    require("duplicate" in str(exc).lower(), str(exc))
                    print("PASS rejected", name, exc, flush=True)
                else:
                    raise AssertionError(name)
        if package:
            require(before == check_build(package, report, "after"), "Base changed")


if __name__ == "__main__":
    exercise(*(Path(x).resolve() for x in sys.argv[1:]))
