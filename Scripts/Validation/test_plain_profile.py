"""P3. Use the packaged launcher and the public build entry for every experiment."""
from copy import deepcopy
from contextlib import contextmanager
from pathlib import Path
import re
import shutil
import subprocess
import sys
from tempfile import mkdtemp
from time import sleep

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_world_baseline as base
import data_update as data
from environment import require, read_json

ROOT = base.ROOT
LAB = "CollisionLab"
REG = "Config/RidgeScenes.json"
DEFS = "Assets/WorldObjects/Definitions.json"
SOURCE = ROOT/"Assets/Maps"/LAB
PLACEMENT = "Placement/Objects.json"
CAT = data.MAPS+"/"+data.wire.CATALOG
CURRENT = ROOT/"Saved/Packages/Win64/Unified/current.txt"
PLAIN = dict(profile=dict(minX=-1200, endX=29000, halfWidth=4200, heightCm=0, surface="Natural"),
             spawn=dict(xCm=0, yCm=0, yaw=0))
EMPTY = dict(profile=dict(PLAIN["profile"], heightCm=125, surface="Packed"), spawn=dict(xCm=350, yCm=0, yaw=5))
OPTIONS = ["-LogCmds=LogRideBaseline Verbose", "-seconds=5"]


def put(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    data.write_json(path, value, True)


def fixture(root, world, name, rows, layer):
    registry = read_json(ROOT/REG)
    entry = next(s for s in registry["scenes"] if s["id"]==LAB)
    entry.update(id=name, world=f"Assets/Maps/{name}/World.json")
    put(root/REG, registry)
    path = root/entry["world"]
    if rows is not None:
        put(path.parent/PLACEMENT, rows)
        world = dict(world, objects=PLACEMENT)
    put(path, world)
    if layer:
        defs = read_json(ROOT/DEFS)
        for obj in defs.values():
            if layer=="display":
                obj["parts"] = []
            elif layer=="collision":
                obj["visual"] = None
        put(root/DEFS, defs)


def publish(pkg, root, report, label, error=None, output=None):
    version = report.name+"-"+(output or label)
    dest = ROOT/"Saved/Packages/Win64/Experiments"/version
    cmd = ["pwsh","-NoProfile","-File","Scripts/Build/Build-Win64.ps1","-DataOnly","-BasePackage",
           str(pkg),"-Scene",LAB,"-Workspace",str(root),"-Version",version]
    proc = subprocess.run(cmd, cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                          timeout=180, creationflags=subprocess.CREATE_NO_WINDOW)
    log = proc.stdout.decode("utf8", errors="replace")
    (report/(label+".log")).write_text(subprocess.list2cmdline(cmd)+"\n"+log, encoding="utf8")
    if error:
        require(proc.returncode and error in log and (output or not dest.exists()), f"{label}: {log[-1000:]}")
        print("Rejected", label, error, flush=True)
        return
    require(not proc.returncode and "DataOnly scene=" in log, log[-1200:])
    print(label, log.split("DataOnly ")[-1].splitlines()[0], flush=True)
    return dest, dict(re.findall(r"(\w+_ms)=([0-9.]+)",log))


def args(name, seats):
    return (f"--scene {name} --mode free --quick_start {seats} --p1_rider Rider01 --vehicle bike "
            "--enable_debug_hud 1 --debug_page contact --fps_limit 0").split()+(
                ["--p2_rider","Rider01"] if seats==2 else [])


def geometry(dest, report, label, name, world, bodies, visuals):
    tests = ["Profile.Geometry"]
    if bodies==30:
        tests.extend(["Objects.Queries","Objects.Motion"])
        if visuals==29:
            tests.append("Objects.Display")
    selector = "+".join("RidgeRide."+test for test in tests)
    log = base.run(dest, report/(label+"-geometry"), args(name,1)+[
        f"-ExecCmds=Automation RunTests {selector};Quit", "-TestExit=Automation Test Queue Empty"])
    for test in tests:
        require("Result={Success} Name={"+test.split(".")[-1]+"}" in log, label+" "+test)
    p, s = world["profile"], world["spawn"]
    grade = p.get("grade",0)
    z = p["heightCm"]+(s["xCm"]-p["minX"])*grade
    actual = (f"Plane x={s['xCm']:.3f} y={s['yCm']:.3f} z={z:.3f} yaw={s['yaw']:.3f} "
              f"grade={grade:.6f} surface={p['surface']} bodies={bodies} visuals={visuals}")
    require(actual in log, actual)
    print("PASS", label, actual, tests, flush=True)


def replay(dest, report, label, name, seats, visuals, controls):
    folder = report/f"{label}-{seats}"
    path = report/("control-{seat}.csv" if seats==2 else "control-1.csv")
    opts = ["--replay",str(path)] if controls else ["--initial_speed","55"]
    log = base.run(dest,folder,args(name,seats)+opts+OPTIONS)
    require(log.count(f"RidgeReady scene={name}")==seats, label)
    if controls:
        require(log.count("RidgeReplay 9 events")==seats, label+" inputs")
    root = folder/"Saved/Reports/Tests/WorldData"
    load, = base.read_table(root/"load.csv")
    # The extra tree shares the same mesh. Panels have separate actors.
    actors = 12 if visuals else 0
    require(int(load["visuals"])==visuals and int(load["actors"])==actors and (load["width"],load["height"])==("1600","900"),str(load))
    states = base.read_table(root/"states.csv")[:480*seats]
    require(len(states)==480*seats, label)
    for i,row in enumerate(states):
        require(int(row["step"])==int(row["index"])==1+i//seats and int(row["seat"])==1+i%seats, str(row))
    if controls:
        for seat in range(seats):
            first, turn, brake, stop, reset, end = [
                {k:float(v) for k,v in states[(step-1)*seats+seat].items()} for step in (1,150,190,299,341,480)]
            require(turn["x_cm"]>first["x_cm"]+100 and brake["speed_cm_s"]>100 and
                    (turn["yaw_deg"]-first["yaw_deg"])*(1 if seat else -1)>1 and
                    stop["speed_cm_s"]<brake["speed_cm_s"]*.5 and
                    all(abs(reset[k]-first[k])<1 for k in ("x_cm","y_cm","z_cm","yaw_deg")) and
                    reset["speed_cm_s"]<1 and end["speed_cm_s"]>100 and end["grounded"], f"{label} seat {seat+1}")
            print("PASS",label,seats,seat+1,"yaw",turn["yaw_deg"],"speeds",
                  [r["speed_cm_s"] for r in (brake,stop,reset,end)],flush=True)
    return states


@contextmanager
def negative_copy(pkg, workspace):
    # Windows may briefly hold the just-restored executable open. Only retry cleanup
    # of this batch's own disposable copy, without masking a persistent failure.
    folder = Path(mkdtemp(dir=workspace, prefix="negative-base-"))
    try:
        yield Path(shutil.copytree(pkg,folder/"copy",ignore=shutil.ignore_patterns("Profile","Saved")))
    finally:
        for attempt in range(31):
            try:
                shutil.rmtree(folder)
                break
            except PermissionError as exc:
                if attempt==30 or exc.winerror not in (5,32):
                    raise
                print("Cleanup busy", folder, attempt+1, flush=True)
                sleep(1)


def negative(pkg, workspace, report):
    def reject(label, obj, message):
        try:
            data.verify_maps.compile_world(deepcopy(obj),False)
        except ValueError as err:
            require(message in str(err),str(err))
            print("Rejected",label,err)
            return
        raise AssertionError(label)

    for key in ("gravity","mesh","crash"):
        reject(key,dict(EMPTY,**{key:1}),"Unknown world fields")
    reject("spawn",dict(EMPTY,spawn=dict(EMPTY["spawn"],xCm=29001)),"Spawn outside")
    reject("surface",dict(EMPTY,profile=dict(EMPTY["profile"],surface="Bogus")),"Unknown plane")
    reject("grade",dict(EMPTY,profile=dict(EMPTY["profile"],grade=float("inf"))),"Nonfinite")
    reject("width",dict(EMPTY,profile=dict(EMPTY["profile"],halfWidth=0)),"Invalid plane bounds")
    legacy = read_json(SOURCE/"World.json")
    legacy["profile"]["straights"] = []
    reject("training",legacy,"Invalid training bounds")
    root = workspace/"negative"
    fixture(root,PLAIN,LAB,read_json(SOURCE/PLACEMENT),None)
    publish(pkg,root,report,"existing","Invalid or existing output","empty")
    registry = read_json(root/REG)
    put(root/REG,dict(registry,default=LAB))
    publish(pkg,root,report,"default","Only the selected profile")
    put(root/REG,registry)
    with negative_copy(pkg,workspace) as bad:
        info = read_json(bad/"BuildInfo.json")
        pb = bad/data.CONTRACT
        original = pb.read_bytes()
        pb.write_bytes(original[:-1])
        publish(bad,root,report,"truncated","missing or damaged DataContract.pb")
        for key in ("major","engine","compiler","python_runtime","schema_sha256","source_sha256",
                    "cook_settings_sha256","shared_sources_sha256","asset","binary","pak"):
            c = data.DataContract.FromString(original)
            if key=="asset":
                del c.cooked_packages["/Game/RidgeRide/Environment/Field/J01/SM_J01"]
                error = "UE Cook required: asset not installed"
            elif key in ("binary","pak"):
                rel = data.BINARY if key=="binary" else "RidgeRide/Content/Paks/global.utoc"
                with (bad/rel).open("ab") as stream:
                    stream.write(b"!")
                error = ("full code rebuild required" if key=="binary" else "UE Cook required")+": package mismatch"
            else:
                c.ClearField(key)
                error = {"cook_settings_sha256":"UE Cook required: changed settings",
                         "shared_sources_sha256":"shared registration or physics changed"}.get(key,"incompatible "+key)
            pb.write_bytes(c.SerializeToString(deterministic=True))
            info["Files"][data.CONTRACT] = data.digest(pb).hex().upper()
            put(bad/"BuildInfo.json", info)
            publish(bad,root,report,key,error)
            if key in ("binary","pak"):
                # A freshly modified binary can still be held open on Windows.
                # Retry only the restoration, never the rejection or its assertions.
                # Truncating a mapped executable can also return EINVAL on Windows.
                restored = (bad/rel).with_suffix(".restore")
                shutil.copyfile(pkg/rel, restored)
                for attempt in range(31):
                    try:
                        restored.replace(bad/rel)
                        break
                    except PermissionError as exc:
                        if attempt==30 or exc.winerror not in (5,32):
                            raise
                        print("Restore busy",rel,attempt+1,flush=True)
                        sleep(1)
                require(data.digest(pkg/rel)==data.digest(bad/rel),f"Restore mismatch: {rel}")


def matrix(pkg, report):
    workspace = ROOT/"Saved/Temp/WorldData"/report.name
    workspace.mkdir(parents=True)
    current = CURRENT.read_bytes()
    info = base.check_build(pkg,report,"base")
    scene = data.wire.read_catalog(pkg/data.MAPS,True)
    xy = read_json(SOURCE/PLACEMENT)
    full = dict(PLAIN,spawns=read_json(SOURCE/"World.json")["spawns"])
    tree = dict(id="Added",object="spruce",positionM=[8,0,0],yaw=0)
    for seat in (1,2):
        (report/f"control-{seat}.csv").write_text("step,action,value\n1,6,1\n"
            f"100,{seat},1\n132,{seat},0\n190,6,0\n191,7,1\n299,7,0\n340,29,1\n341,29,0\n361,6,1\n",encoding="ascii")
    timings, results = [], {}
    for label, world, rows, bodies, visuals in (
        ("empty",EMPTY,None,0,0), ("slope",dict(EMPTY,profile=dict(EMPTY["profile"],grade=-.04)),[],0,0),
        ("alias",EMPTY,[],0,0), ("display",PLAIN,xy,0,29), ("collision",PLAIN,xy,30,0),
        ("full",full,xy,30,29), ("added",full,xy+[tree],32,30),
        ("moved",full,xy+[dict(tree,positionM=[8,-20,0])],32,30),
        ("left",full,xy+[dict(tree,positionM=[8,-1.9,0])],32,30)):
        name = "PlainProbe" if label=="alias" else LAB
        root = workspace/label
        fixture(root,world,name,rows,label if label in ("display","collision") else None)
        dest, times = publish(pkg,root,report,label)
        updated = base.check_build(dest,report,label)
        after = data.wire.read_catalog(dest/data.MAPS,True)
        require(scene["default"]==after["default"]=="Alpes" and CURRENT.read_bytes()==current and
                [e for e in scene["scenes"] if e["id"]!=LAB]==[e for e in after["scenes"] if e["id"]!=name], label)
        for key,value in info["Files"].items():
            if key!=CAT and not key.startswith(data.MAPS+"/"+LAB+"."):
                require(updated["Files"][key]==value,key)
        entry = next(e for e in after["scenes"] if e["id"]==name)
        require(set(after["files"])=={p.name for p in (dest/data.MAPS).iterdir()}-{data.wire.CATALOG} and
                ("objects" in entry)==bool(bodies or visuals) and ("visuals" in entry)==bool(visuals),label)
        if "objects" in entry:
            directory = data.wire.pb.ObjectDirectory.FromString((dest/data.MAPS/entry["objects"]).read_bytes())
            require(any(d.parts for d in directory.definitions)==bool(bodies),label+" contact stream")
        timings.append(dict(case=label,bodies=bodies,visuals=visuals,**times,exe=updated["Files"][data.BINARY]))
        base.write_table(report/"updates.csv",timings)
        geometry(dest,report,label,name,world,bodies,visuals)
        for seats in ((1,2) if label in ("empty","alias","full","left") else (1,)):
            results[label,seats] = replay(dest,report,label,name,seats,visuals,label in ("empty","alias"))
            if label=="alias":
                require(results[label,seats]==results["empty",seats],"Alias changed replay")
        # The overwrite case needs the empty package. Run all negative checks as
        # soon as it exists so the disposable binary copy need not coexist with nine builds.
        if label=="empty":
            negative(pkg,workspace,report)
            require(info==base.check_build(pkg,report,"after-negative") and CURRENT.read_bytes()==current,
                    "Negative checks modified base")
    require(abs(float(results["empty",1][0]["y_cm"]))<.01,"Solo missed authored start")
    require(float(results["empty",2][0]["y_cm"]) < -180 and
            float(results["empty",2][1]["y_cm"]) > 180,"Paired lanes lost")
    for label in ("display","collision","full","added","moved","left"):
        require(float(results[label,1][0]["y_cm"])==0 and results[label,1][:40]==results["full",1][:40],
                "Spawn or approach depends on object streams: "+label)
    require(results["collision",1]==results["full",1]==results["moved",1],"Visual or displaced tree altered motion")
    require(float(results["added",1][99]["x_cm"])<800<float(results["moved",1][99]["x_cm"]), "Tree did not block")
    # Preserve the original off-axis fixture. At -1.90 m only the left split-screen rider intersects it.
    require(float(results["left",2][198]["x_cm"])<800<float(results["left",2][199]["x_cm"])
            and float(results["left",1][99]["x_cm"])>800, "Left lane isolation")
    require(info==base.check_build(pkg,report,"after") and CURRENT.read_bytes()==current,"Base modified")
    print("PASS P3",report)


if __name__=="__main__":
    package, batch = sys.argv[1:]
    require(re.fullmatch(r"[A-Za-z0-9_-]+",batch),"Invalid batch")
    report = ROOT/"Saved/Reports/Tests/WorldData/P3"/batch
    report.mkdir(parents=True)
    matrix(Path(package).resolve(strict=True),report)
