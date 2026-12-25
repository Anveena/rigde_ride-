"""P4 packaged reader probes. Corrupt isolated copies only, and check the UE exit request."""
from pathlib import Path
import re
import sys
import subprocess
from tempfile import TemporaryDirectory
import shutil
from zlib import crc32

sys.path.insert(0,str(Path(__file__).resolve().parent))
import test_world_baseline as base
from environment import ROOT, require
import world_messages as wire
from world_messages import pb, serialize

LAB = "CollisionLab"


def launch(folder, report, case, error=None):
    log = report/(case+".log")
    args = [folder/"RidgeRide.exe","--scene",LAB,"--quick_start","1","-nullrhi","-unattended",
            "-nosound","-forcelogflush",f"-abslog={log}",f"-UserDir={report/case}"]
    if error:
        args.append("-seconds=4")
    else:
        args += ["-ExecCmds=Automation RunTests RidgeRide.Objects.Motion+RidgeRide.Objects.Queries+RidgeRide.Shared.Physics;Quit",
                 "-TestExit=Automation Test Queue Empty"]
    p = subprocess.run(args,cwd=folder,timeout=100,creationflags=subprocess.CREATE_NO_WINDOW)
    text = log.read_text(encoding="utf-8-sig")
    require("Fatal error:" not in text and "Ensure condition failed" not in text,str(log))
    if error:
        require(p.returncode in (0,2) and "RequestExitWithStatus(0, 2," in text and
                "LogTemp: Error: RidgeLaunch:" in text and "RidgeReady" not in text and
                error in text and LAB in text, f"Expected {error} in {log}")
        print("PASS rejected",case,error,flush=True)
        return
    motions = re.findall(r"Motion from X=.*",text)
    require(p.returncode==0 and text.count("Result={Success}")==3 and "Result={Fail" not in text
            and len(motions)==11 and "RidgeReady scene=CollisionLab" in text,str(log))
    print("PASS",case,len(motions),"motions",flush=True)
    return motions


def blocks(trial,report):
    folder = trial/"RidgeRide/Maps"
    catalog = wire.read_catalog(folder,True)
    entry = next(e for e in catalog["scenes"] if e["id"]==LAB)
    rows = base.placement("uniform")[:257]
    objects = base.world_objects.profiles()
    objects["placements"] = rows
    base.world_objects.compile_rows(rows,objects)
    for name,content in wire.object_files(entry,objects).items():
        (folder/name).write_bytes(content)
        if name not in catalog["files"]:
            catalog["files"].append(name)
    (folder/wire.CATALOG).write_bytes(wire.catalog_bytes(folder,catalog))
    path = folder/entry["instances"]
    log = report/"TwoBlocks.log"
    args = [trial/"RidgeRide.exe","--scene",LAB,"--quick_start","1","-nullrhi","-unattended",
            "-nosound","-forcelogflush",f"-abslog={log}",f"-UserDir={report/'TwoBlocks'}",
            "-ExecCmds=Automation RunTests RidgeRide.Launch.CurrentScene;Quit","-TestExit=Automation Test Queue Empty"]
    subprocess.run(args,cwd=trial,timeout=90,check=True,creationflags=subprocess.CREATE_NO_WINDOW)
    text = log.read_text(encoding="utf-8-sig")
    require("RidgeReady scene=CollisionLab" in text and "Result={Success} Name={CurrentScene}" in text,str(log))
    print("PASS two blocks 256+1",flush=True)
    manifest = folder/wire.CATALOG
    # Repair both CRC layers so a case change on a repeated definition
    # across blocks reaches the actual reference check.
    directory = folder/entry["objects"]
    normal = directory.read_bytes()
    content = path.read_bytes()
    data = pb.ObjectDirectory.FromString(normal)
    block = data.blocks[1]
    first = pb.InstanceChunk.FromString(content[:block.offset])
    last = pb.InstanceChunk.FromString(content[block.offset:])
    key = last.items[0].definition_id
    require(first.items[-1].definition_id == key and key.swapcase() != key, "repeated definition across blocks")
    last.items[0].definition_id = key.swapcase()
    changed = serialize(last)
    require(len(changed) == block.length, "case changed block length")
    block.crc32 = crc32(changed)
    path.write_bytes(content[:block.offset]+changed)
    directory.write_bytes(serialize(data))
    manifest.write_bytes(wire.catalog_bytes(folder,catalog))
    launch(trial,report,"cross-block-case","block 1 major/ordinal/items.id/stable_id/definition_id")
    path.write_bytes(content)
    directory.write_bytes(normal)
    manifest.write_bytes(wire.catalog_bytes(folder,catalog))
    index = wire.unpack(manifest.read_bytes())
    next(f for f in index.files if f.name==path.name).crc32 ^= 1
    manifest.write_bytes(wire.wrap(index))
    launch(trial,report,"bad-stream-digest","instances.pb length/crc32")
    manifest.write_bytes(wire.catalog_bytes(folder,catalog))
    # Keep a valid external manifest and a matching block count. Neither a forged
    # large total nor a short stream may trigger a full-world allocation.
    for count,case,marker in ((1000001,"over-million","total"),(10001,"short-large-stream","block 0 file")):
        data = pb.ObjectDirectory.FromString(normal)
        data.total = count
        while len(data.blocks)<(count+255)//256:
            data.blocks.add().CopyFrom(data.blocks[0])
        directory.write_bytes(serialize(data))
        manifest.write_bytes(wire.catalog_bytes(folder,catalog))
        launch(trial,report,case,marker)
    directory.write_bytes(normal)
    manifest.write_bytes(wire.catalog_bytes(folder,catalog))
    path.write_bytes(content[:-1])
    launch(trial,report,"raw-cut","block 1")
    path.write_bytes(content[:-1]+bytes([content[-1]^1]))
    launch(trial,report,"raw-bitflip","block 1")
    path.write_bytes(content[:-1])
    (folder/wire.CATALOG).write_bytes(wire.catalog_bytes(folder,catalog))
    launch(trial,report,"cut-chunk","block 1")
    path.unlink()
    launch(trial,report,"missing-stream","instances.pb")


def check(package, report):
    report.mkdir(parents=True)
    latest = base.check_build(package,report,"new")
    original = base.reference_build()
    terrain = [f for f in original["Files"] if f.endswith((".bin",".trails",".field",".contact"))]
    require(len(terrain)==7 and all(latest["Files"][f]==original["Files"][f] for f in terrain),"terrain")
    print("PASS seven payloads match 0014",flush=True)
    info = base.read_json(base.REFERENCE / "P3-BuildInfo.json")
    reference = (base.REFERENCE / "0022-motion.txt").read_text(encoding="utf8").splitlines()
    require(info["Version"] == "WorldP304" and len(reference) == 11, "Wrong P3 motion reference")
    require(reference==launch(package,report,"Current"),"Changed motion samples")
    scratch = ROOT / "Saved/Temp/Tests"
    scratch.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=scratch) as tmp:
        trial = Path(tmp)/"Package"
        shutil.copytree(package,trial,ignore=shutil.ignore_patterns("Profile","Saved"))
        folder = trial/"RidgeRide/Maps"
        manifest = folder/wire.CATALOG
        require(not (folder/"Scenes.json").exists(),"legacy catalog installed")
        catalog = wire.read_catalog(folder,True)
        require(set(p.name for p in folder.iterdir())==set(catalog["files"])|{wire.CATALOG},"extra payloads")
        saved = manifest.read_bytes()
        def refresh():
            manifest.write_bytes(wire.catalog_bytes(folder,catalog))

        for case,marker in (("catalog-version","major"),("catalog-crc","crc32"),
                            ("duplicate-scene","id"),("provisional","baking"),("bad-profile","profile"),
                            ("bad-path","objects"),("unknown-payload","kind/major")):
            msg = wire.unpack(saved)
            scene = next(e for e in msg.scenes if e.id==LAB)
            if case=="catalog-version":
                msg.major = 2
            if case=="duplicate-scene":
                msg.scenes.append(scene)
            if case=="provisional":
                msg.baking = True
            if case=="bad-profile":
                scene.world.profile.sections[0].first = float("nan")
            if case=="bad-path":
                scene.objects = "../test.objects.pb"
            if case=="unknown-payload":
                msg.files[0].major = 2
            blob = wire.wrap(msg)
            if case=="catalog-crc":
                blob = blob[:-1]+bytes([blob[-1]^1])
            manifest.write_bytes(blob)
            launch(trial,report,case,marker)
        manifest.write_bytes(saved)
        path = folder/wire.PHYSICS
        require(not (folder/"Physics.json").exists(),"legacy physics installed")
        original = path.read_bytes()
        for case in ("reorder","wrong-version","duplicate","missing-zero","nonfinite","truncated"):
            data = pb.Physics.FromString(original)
            if case=="reorder":
                data.materials.reverse()
                data.features.reverse()
            elif case=="wrong-version":
                data.major = 2
            elif case=="duplicate":
                data.materials[1].name = data.materials[0].name
            elif case=="missing-zero":
                data.materials[0].ClearField("resistance")
            elif case=="nonfinite":
                data.features[0].radius_cm = float("nan")
            path.write_bytes(original[:-1] if case=="truncated" else serialize(data))
            if case=="reorder":
                launch(trial,report,"mixed-physics","crc32")
            refresh()
            if case=="reorder":
                require(reference==launch(trial,report,case),"Order changed response")
            else:
                launch(trial,report,case,wire.PHYSICS)
        path.write_bytes(original)
        path = folder/(LAB+".objects.pb")
        require(not (folder/(LAB+".bodies.json")).exists(),"legacy bodies installed")
        original = path.read_bytes()
        for case,marker in (("wrong-scene","scene_id"),("geometry","indices"),("missing-block","block"),
                            ("crc","crc32"),("overflow","offset"),("duplicate-id","definition_id"),
                            ("previous-definition-case","items.id/stable_id/definition_id")):
            data = pb.ObjectDirectory.FromString(original)
            if case=="wrong-scene":
                data.scene_id = "Other"
            if case=="geometry":
                next(d for d in data.definitions if d.parts).parts[0].geometry.indices[0] = 0xffffffff
            if case=="missing-block":
                data.ClearField("inline_block")
            if case=="crc":
                data.blocks[0].crc32 ^= 1
            if case=="overflow":
                data.blocks[0].offset = 0xffffffffffffffff
            if case in ("duplicate-id","previous-definition-case"):
                chunk = pb.InstanceChunk.FromString(data.inline_block)
                if case=="duplicate-id":
                    chunk.items[1].id = chunk.items[0].id
                else:
                    key = chunk.items[0].definition_id
                    chunk.items[1].definition_id = next(d.id for d in data.definitions if d.id != key)
                    require(key.swapcase() != key, "case-sensitive definition fixture")
                    chunk.items[2].definition_id = key.swapcase()
                data.inline_block = serialize(chunk)
                data.blocks[0].crc32 = crc32(data.inline_block)
                data.blocks[0].length = len(data.inline_block)
            path.write_bytes(serialize(data))
            if path.exists():
                refresh()
            launch(trial,report,case,marker)
        path.write_bytes(original)
        path = folder/(LAB+".visuals.pb")
        require(not (folder/(LAB+".visuals.json")).exists(),"legacy visuals installed")
        original = path.read_bytes()
        for case,marker in (("wrong-binding","definition_id"),("missing-mesh","missing Cook asset"),
                            ("negative-size","size_cm"),("missing-views","visuals.pb")):
            data = pb.VisualBindings.FromString(original)
            model = next(v for v in data.bindings if v.mesh)
            if case=="wrong-binding":
                model.definition_id = "Absent"
            if case=="missing-mesh":
                model.mesh = "/Game/RidgeRide/Environment/Missing.Missing"
            if case=="negative-size":
                model.size_cm[0] = -1
            if case=="missing-views":
                path.unlink()
            else:
                path.write_bytes(serialize(data))
            if path.exists():
                refresh()
            launch(trial,report,case,marker)
        path.write_bytes(original)
        refresh()
        blocks(trial,report)
    print("PASS",latest["Version"],flush=True)


if __name__=="__main__":
    check(Path(sys.argv[1]).resolve(),Path(sys.argv[2]).resolve())
