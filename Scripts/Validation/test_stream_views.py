"""G22. Directional stream readiness and per-seat sight with a delayed key panel."""
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_world_partition as pages
import test_world_baseline as base
from environment import require


def source():
    pb = pages.pb
    src = pb.PartitionSource(major=1, scene_id=pages.LAB)
    src.assets.add(id="SharedContact", kind="contact", size_bytes=8192)
    stable = pages.capacity.stable

    def shape(key, vertices, indices):
        solid = key == "Wall"
        s = src.shapes.add(id=key, layer=pb.OBJECT if solid else pb.ROAD, assets=["SharedContact"])
        s.part.CopyFrom(pb.Part(role="solid" if solid else "support", material_id="Wood" if solid else "Fast",
                                part_id=key, stable_id=stable(key)))
        base.wire.geometry(s.part.geometry, dict(vertices=vertices, indices=indices))
        for prefix, x, y, yaw in (("Left", 0, -5000, 0), ("Right", 38000, 5000, 180)):
            name = prefix + key
            src.items.add(id=name, stable_id=stable(name), definition_id=key, position_cm=[x, y, 0], yaw_deg=yaw)

    # The landing flares beyond the lip. Rays to its shoulders can clear
    # the takeoff while the centreline is still geometrically occluded.
    shape("Ramp", [(x,y,z) for x,z in ((13000,0),(14200,174),(14400,174)) for y in (-440,440)],
          [0,2,1,1,2,3,2,4,3,3,4,5])
    shape("Landing", [(x,y,z) for x,z in ((14500,18),(15300,135),(20000,135)) for y in (-1150,1150)],
          [0,2,1,1,2,3,2,4,3,3,4,5])
    shape("Wall", [(x,y,z) for z in (135,635) for y in (-480,480) for x in (19000,19040)],
          [0,2,1,2,3,1,4,5,6,6,5,7,0,1,4,4,1,5,2,6,3,6,7,3,0,4,2,4,6,2,1,3,5,5,3,7])
    return src


def audit(dest, case, fps, rows):
    log = (dest/"game.log").read_text(encoding="utf-8-sig")
    require(log.count("Result={Success} Name={"+case+"}") == 1 and "StreamView PASS" in log, case)
    for file in ("Held", "Road", "Flight", "Barrier"):
        data = (dest/"Saved"/(file+".png")).read_bytes()
        require(data.startswith(b"\x89PNG\r\n\x1a\n") and len(data)>10000, str(dest/file))
    start = int(re.search(r"StreamView start=(\d+)", log)[1])
    refs = base.read_table(dest/"Saved/view-reference.csv")
    views = base.read_table(dest/"Saved/view-first.csv")
    require(len(views) == len(refs) == 6, str(dest))
    result = {}
    for view in views:
        seat = int(view["seat"])
        label = view["id"]
        actual = re.findall(rf"StreamView event seat={seat} #(\d+) @ [^\r\n]*?m {label} ", log)
        ref, = [r for r in refs if r["id"]==label and int(r["seat"])==seat]
        require(len(actual)==1 and int(actual[0])-start==int(ref["contact"]), f"{dest}: {label} {actual} {ref}")
        lead = int(ref["contact"])-int(view["first"])
        require(lead>=90 and float(view["distance_cm"])>=float(view["sight_cm"]) and
                float(view["width"])>=12 and float(view["height"])>=3, f"{dest}: late {view}")
        result[label] = ref["contact"]
        rows.append(dict(case=case, fps=fps, contact=ref["contact"], lead_steps=lead, **view))
    require(len(result)==6, "missing seat")
    return result


def run(pkg, out):
    out.mkdir(parents=True)
    old = pages.plain.CURRENT.read_bytes()
    before = base.check_build(pkg, out, "base")
    workspace = base.ROOT/"Saved/Temp/WorldData"/out.name
    workspace.mkdir(parents=True)
    plane = pages.plain.PLAIN
    world = dict(plane, profile=dict(plane["profile"], endX=41000, halfWidth=7500))
    pages.plain.fixture(workspace, world, pages.LAB, None, None)
    data = base.wire.serialize(source())
    (out/"reference.pb").write_bytes(data)
    (workspace/"Assets/Maps"/pages.LAB/"Partition.pb").write_bytes(data)
    trial, _ = pages.plain.publish(pkg, workspace, out, "Sight")
    installed = base.check_build(trial, out, "sight")
    require(installed["BaseVersion"]==before["Version"], "base mismatch")
    contacts = None
    rows = []
    for fps in (30,60,144,0):
        for case in ("LateLeft","LateRight"):
            dest = out/(case+str(fps))
            base.run(trial,dest,["--scene",pages.LAB,"--mode","free","--quick_start","2","--vehicle","bike",
                                 "--fps_limit",str(fps),"-ExecCmds=Automation RunTests RidgeStreaming.Views."+case+";Quit",
                                 "-TestExit=Automation Test Queue Empty","-forcelogflush"])
            got = audit(dest,case,fps,rows)
            if contacts is None:
                contacts = got
            require(got==contacts, str(dest))
            print("PASS",dest,got,flush=True)
    base.write_table(out/"views.csv",rows)
    require(installed==base.check_build(trial,out,"sight-after") and
            before==base.check_build(pkg,out,"base-after") and pages.plain.CURRENT.read_bytes()==old, "package changed")


if __name__=="__main__":
    run(*(Path(arg).resolve() for arg in sys.argv[1:]))
