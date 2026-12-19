"""Exercise stream independence with in-memory asset changes, leaving authoring files alone."""
from pathlib import Path
from unittest.mock import patch
import json
import re
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT/"Scripts/Build"))
import world_objects as library
from environment import read_json, require
from verify_maps import check_scene


def compile_case(filename=None, change=None):
    def load(path):
        data = read_json(path)
        if path.name == filename:
            change(data)
        return data

    with patch.object(library, "read_json", load):
        entry = next(s for s in read_json(ROOT/"Config/RidgeScenes.json")["scenes"] if s["id"] == "CollisionLab")
        return check_scene(entry)


def exercise():
    base = compile_case()
    for file, edit, stream in (
        ("Visuals.json", lambda d: d["meadow"].update(mesh="N11"), "visuals"),
        ("Shapes.json", lambda d: d["trunk"].update(box=[.35,.35,8]), "bodies"),
        ("Materials.json", lambda d: d["Brush"].update(dragPerM=.28), "materials"),
        ("TrailProfiles.json", lambda d: d["Fence"].update(posts=4), "features")
    ):
        case = compile_case(file, edit)
        changed = [k for k in base if case[k] != base[k]]
        require(changed == [stream], f"{file} affected {changed}")
        print("PASS", file, "only changes", stream)
    for name, file, edit in (
        ("map overrides", "Objects.json", lambda d: d[0].update(gravity=10)),
        ("unknown material", "Definitions.json", lambda d: d["block"]["parts"][0].update(material="missing")),
        ("bad density", "Materials.json", lambda d: d["TallGrass"].update(dragPerM=-1)),
        ("folded shoulder", "Sections.json", lambda d: d["lowLip"].update(section=[[0,0],[0,1]])),
        ("empty geometry", "Shapes.json", lambda d: d["rail"].update(box=[0,1,1])),
        ("duplicate id", "Objects.json", lambda d: d.append(d[0])),
    ):
        try:
            compile_case(file, edit)
        except ValueError:
            print("PASS rejected", name)
        else:
            raise AssertionError(name)
    arbitrary = {"vertices":[[0,0,0],[2,0,1],[1,1,1],[1,1,3]],"faces":[[0,1,2],[2,1,3]]}
    require(len(library.mesh(arbitrary)[1]) == 2, "Oblique and vertical mesh")
    print("PASS arbitrary indexed mesh")


def object_records(maps, entry):
    """Independent expansion oracle for the authored, indexed geometry."""
    from math import radians, sin, cos
    import world_messages as wire
    directory = wire.pb.ObjectDirectory.FromString((maps/entry["objects"]).read_bytes())
    data = directory.inline_block if directory.HasField("inline_block") else (maps/entry["instances"]).read_bytes()
    defs = {d.id:d for d in directory.definitions}
    bindings = wire.pb.VisualBindings.FromString((maps/entry["visuals"]).read_bytes())
    visuals = []
    bodies = []
    for block in directory.blocks:
        chunk = wire.pb.InstanceChunk.FromString(data[block.offset:block.offset+block.length])
        for item in chunk.items:
            x,y,z = item.position_cm
            c,s = cos(radians(item.yaw_deg)),sin(radians(item.yaw_deg))
            def mesh(g):
                xyz = iter(g.xyz_cm)
                vertices = [[round(x+c*u-s*v,6),round(y+s*u+c*v,6),round(z+w,6)] for u,v,w in zip(xyz,xyz,xyz,strict=True)]
                return dict(vertices=vertices,indices=list(g.indices))
            for part in defs[item.definition_id].parts:
                bodies.append(dict(id=item.id,role=part.role,material=part.material_id,**mesh(part.geometry)))
            for view in bindings.bindings:
                if view.definition_id!=item.definition_id:
                    continue
                if view.mesh:
                    visuals.append(dict(id=item.id,mesh=view.mesh,origin=list(item.position_cm),size=list(view.size_cm),yaw=item.yaw_deg))
                else:
                    visuals.append(dict(id=item.id,color=list(view.color),**mesh(view.panel)))
    return bodies,visuals


def verify_install(package, report):
    """Run the same simulation with visuals present and physically absent in a disposable copy."""
    report.mkdir(parents=True, exist_ok=True)
    work = ROOT/"Saved/Temp/Tests"
    work.mkdir(parents=True, exist_ok=True)
    maps = package/"RidgeRide/Maps"
    import world_messages as wire
    catalog = wire.read_catalog(maps,True)
    entry = next(s for s in catalog["scenes"] if s["id"] == "CollisionLab")
    expected = compile_case()
    bodies,visuals = object_records(maps,entry)
    require(bodies==expected["bodies"],"Out of sync bodies")
    require(visuals==expected["visuals"],"Out of sync visuals")
    require(wire.read_physics(maps) == {k:expected[k] for k in ("materials","features")},
            "Out of sync physics")
    with TemporaryDirectory(dir=work) as tmp:
        target = Path(tmp)/"Probe"
        shutil.copytree(package, target, ignore=shutil.ignore_patterns("Profile","Saved"))
        stage = target/"RidgeRide/Maps"
        baseline = None
        for case in ("Complete","PhysicsOnly","UnknownMaterial"):
            if case == "PhysicsOnly":
                visual = entry.pop("visuals")
                catalog["files"].remove(visual)
                (stage/visual).unlink()
            if case == "UnknownMaterial":
                path = stage/entry["objects"]
                data = wire.pb.ObjectDirectory.FromString(path.read_bytes())
                next(d for d in data.definitions if d.parts).parts[0].material_id = "invalid"
                path.write_bytes(wire.serialize(data))
            (stage/wire.CATALOG).write_bytes(wire.catalog_bytes(stage,catalog))
            log = report/(case+".log")
            options = [target/"RidgeRide.exe","--scene","CollisionLab","--quick_start","1",
                       "-nullrhi","-unattended","-nosound","-forcelogflush",f"-abslog={log}",
                       f"-UserDir={report/case}",
                       "-ExecCmds=Automation RunTests RidgeRide.Objects.Motion+RidgeRide.Objects.Queries;Quit",
                       "-TestExit=Automation Test Queue Empty"]
            p = subprocess.run(options, cwd=target, timeout=90,
                               creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
            text = log.read_text(encoding="utf-8-sig")
            if case == "UnknownMaterial":
                require("Invalid world definition" in text and "material_id" in text and "RidgeReady" not in text and
                        "Fatal error:" not in text, f"Bad material should prevent startup {log}")
                print("PASS unregistered material rejected before rider startup")
                continue
            require(p.returncode == 0 and text.count("Result={Success}") == 2 and
                    "Result={Fail" not in text, str(log))
            results = re.findall(r"Motion from X=.*", text)
            require(len(results) == 11, f"Missing simulation samples {log}")
            if baseline is None:
                baseline = results
            require(results == baseline, f"Visual dependency in {case}")
            print("PASS",case,len(results),"motion samples")


if __name__ == "__main__":
    exercise()
    if len(sys.argv) == 3:
        verify_install(Path(sys.argv[1]).resolve(),Path(sys.argv[2]).resolve())
