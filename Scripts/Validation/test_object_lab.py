"""Exercise registered world objects on disposable CollisionLab layouts through the production PB reader."""
import argparse
from copy import deepcopy
import math
from pathlib import Path
import re
import shutil
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parent))
import test_world_baseline as base
from test_world_baseline import ROOT, read_table, write_table, read_json, require, wire, world_objects
from verify_maps import compile_world

ASSETS = ROOT/"Assets"
LAB = "CollisionLab"
LIBRARY = read_json(ASSETS/"WorldObjects/Definitions.json")
VIEWS = read_json(ASSETS/"Environment/Catalog/Visuals.json")
MODELS = [key for key,item in LIBRARY.items() if "mesh" in VIEWS.get(item["visual"],{})]
GRADES = (0.,-.04,-.25)


def inventory(report):
    assets = read_json(ASSETS/"Environment/Catalog/Assets.json")
    far = {"J07","J08","K07","K08","K09"}
    active = {VIEWS[LIBRARY[key]["visual"]]["mesh"]:key for key in MODELS if LIBRARY[key]["parts"]}
    require(len(active)>=6 and set(active)<=assets.keys() and not far.intersection(active),"library")
    rows = []
    for key,item in assets.items():
        if key in active:
            group = "可交互"
        elif item["status"]=="reference":
            group = "参考"
        elif key in far:
            group = "远景"
        elif item["status"]=="mesh" and item["contact"]=="visual":
            group = "纯装饰"
        else:
            group = "未接入"
        rows.append(dict(id=key,name=item["name"],category=group,definition=active.get(key,""),
                         source=item["status"],usage=item["contact"]))
    write_table(report/"library.csv",rows)
    print("Library",len(rows),len(active),flush=True)


def generate(source,folder,key,grade=0.,variant="original",wall=False):
    # Source changes are local to compilation of one isolated test. No project data is written.
    def load(path):
        obj=read_json(path)
        if path.name=="Definitions.json" and key=="ProbePatch":
            obj[key]=dict(visual="meadow",parts=[dict(id="Patch",shape="grass",role="volume",material="TallGrass")])
        if variant=="visual" and path.name=="Visuals.json":
            obj["meadow"]["mesh"]=obj["brush"]["mesh"]
        if variant=="shape" and path.name=="Shapes.json":
            obj["grass"]["box"][0]=3.5
        if variant=="physical" and path.name=="Materials.json":
            obj["TallGrass"]["dragPerM"]=.09
        return obj

    with patch.object(world_objects,"read_json",load):
        item=dict(id="Target",object=key,positionM=[0,0,0],yaw=90 if wall else 0)
        local=world_objects.profiles()
        world_objects.compile_rows([item],local)
        points=[p for body in local["bodies"] for p in body["vertices"]]
        lead=max([0.]+[-p[0] for p in points])+300.
        if key=="ProbePatch":
            lead=500.  # Identical authored approach even when the local box changes length.
        spacing=max([3000.]+[abs(p[1])*2+600. for p in points])
        plane=dict(minX=-max(20000.,lead+1000.),endX=30000.,halfWidth=spacing*3,surface="Natural",grade=grade)
        plane["heightCm"]=plane["minX"]*grade
        points={}
        rows=[]
        if wall:
            rows.append(item)
        else:
            for i,label in enumerate(("First","Second","Overlap","Clear")):
                y=(i-1)*spacing
                points[label]=dict(xCm=-lead,yCm=y,yaw=0)
                if label!="Clear":
                    rows.append(dict(item,id=label,positionM=[0,y/100,0]))
                if label=="Overlap" and key=="ProbePatch":
                    rows.append(dict(rows[-1],id="Duplicate"))
        world=dict(profile=plane,spawn=dict(xCm=-lead,yCm=0,yaw=0))
        if points:
            world["spawns"]=points
        compile_world(world,False)
        obj=world_objects.profiles()
        world_objects.compile_rows(rows,obj)
        obj["placements"]=rows
        catalog=wire.read_catalog(source)
        scene=next(s for s in catalog["scenes"] if s["id"]==LAB)
        scene["world"]=world
        for k in wire.STREAMS:
            if k in scene:
                catalog["files"].remove(scene.pop(k))
        files=wire.object_files(scene,obj)
        catalog["files"].extend(files)
        files[wire.PHYSICS]=wire.physics_bytes(obj)
        files[wire.CATALOG]=wire.catalog_bytes(source,catalog,overrides=files)
    folder.mkdir(parents=True)
    for name,content in files.items():
        (folder/name).write_bytes(content)
    return files


def decoded(files):
    obj=wire.pb.ObjectDirectory.FromString(files[LAB+".objects.pb"])
    return dict(visual=wire.pb.VisualBindings.FromString(files[LAB+".visuals.pb"]),
                shape=obj,physical=wire.pb.Physics.FromString(files[wire.PHYSICS]))


def execute(install,folder,kind,files=None):
    if files:
        maps=install/"RidgeRide/Maps"
        for name in base.STREAMS:
            if name in files:
                (maps/name).write_bytes(files[name])
            else:
                (maps/name).unlink(missing_ok=True)
        wire.read_catalog(maps,True)
    path="RidgeRide.ObjectLab."+kind
    args="--scene CollisionLab --quick_start 1 --mode free --enable_debug_hud 1 --debug_page contact".split()
    log=base.run(install,folder,args+["-ExecCmds=Automation RunTests "+path+";Quit",
                                     "-TestExit=Automation Test Queue Empty"])
    require(re.search(r"Result=\{Success\}.*Path=\{"+re.escape(path)+r"\}",log),path)
    data=read_table(folder/"Saved"/(kind.lower()+".csv"))
    print("Captured",folder.name,len(data),flush=True)
    return data,log


def exercise(package,report,keys):
    report.mkdir(parents=True)
    inventory(report)
    info=base.check_build(package,report,"before")
    source=package/"RidgeRide/Maps"
    scratch = ROOT / "Saved/Temp/Tests"
    scratch.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=scratch) as tmp:
        install=Path(shutil.copytree(package,Path(tmp)/"Probe",ignore=shutil.ignore_patterns("Saved","Profile")))
        execute(install,report/"stations","Stations")
        for key in keys:
            execute(install,report/("model-"+key),"Lanes",generate(source,report/"fixtures"/key,key))
        for variant in ("original","visual","shape","physical"):
            files=generate(source,report/"fixtures"/variant,"ProbePatch",variant=variant)
            data=decoded(files)
            if variant=="original":
                ref=data
                world=wire.unpack(files[wire.CATALOG]).scenes
            else:
                require(wire.unpack(files[wire.CATALOG]).scenes==world,"scene or starts changed")
                require([k for k in ref if ref[k]!=data[k]]==[variant],"PB isolation "+variant)
                copy=deepcopy(data)
                if variant=="shape":
                    copy["shape"].definitions[0].parts[0].geometry.CopyFrom(ref["shape"].definitions[0].parts[0].geometry)
                elif variant=="visual":
                    copy["visual"].bindings[0].mesh=ref["visual"].bindings[0].mesh
                else:
                    for m in copy["physical"].materials:
                        if m.name=="TallGrass":
                            m.drag_per_m=next(x.drag_per_m for x in ref["physical"].materials if x.name==m.name)
                require(copy==ref,"secondary mutation "+variant)
                print("Isolated PB",variant,flush=True)
            execute(install,report/variant,"Lanes",files)
        for i,grade in enumerate(GRADES):
            name="grade"+str(i)
            files=generate(source,report/"fixtures"/name,"rail",grade,wall=True)
            execute(install,report/name,"Angles",files)
    require(info==base.check_build(package,report,"after"),"package changed")
    validate(report,keys)

def validate(report,keys):
    failures=[]
    results=[]
    def check(ok,reason):
        if not ok:
            failures.append(dict(folder=name,reason=reason,**row))

    for name in ["stations",*("model-"+k for k in keys),"original","visual","shape","physical","grade0","grade1","grade2"]:
        folder=report/name
        kind="stations" if name=="stations" else "angles" if name.startswith("grade") else "lanes"
        rows=read_table(folder/"Saved"/(kind+".csv"))
        require(len(rows)==dict(stations=10,angles=129,lanes=4)[kind],name)
        results.extend(dict(folder=name,**x) for x in rows)
        log=(folder/"game.log").read_text(encoding="utf-8-sig")
        if kind=="angles":
            expected={(r,str(s),a) for r in ("bike","board","skis") for s in (5,15,30,50,70,100) for a in range(0,91,15)}
            require({(x["rig"],x["kmh"],int(float(x["angle"]))) for x in rows if x["case"]=="wall"}==expected,name)
            require({x["rig"] for x in rows if x["case"]=="jump"}=={"bike","board","skis"},name)
        else:
            by_id={x["case"]:x for x in rows}
            if kind=="lanes":
                tracks={}
                for file in (folder/"Saved/Reports/Tests/Ride").glob("*/*-contact.csv"):
                    frames=read_table(file)
                    lane=float(frames[0]["y_m"])
                    require(lane not in tracks and len(frames)>=100,str(file))
                    last=int(file.name.split("-")[0])
                    require([int(x["step"]) for x in frames]==list(range(max(1,last-599),last+1)),str(file))
                    require(last<=600 or len(list(file.parent.glob("*-first.csv")))==1,str(file))
                    tracks[lane]=frames
                require(len(tracks)==4,name+" recorded lanes")
                if name=="original":
                    reference_tracks=tracks
                if name=="visual":
                    require(tracks==reference_tracks,"visual changed recorded motion")
                if name in ("original","visual","shape","physical"):
                    require(all(len(t)==100 for t in tracks.values()),name+" all steps")
                    def normalized(track):
                        return [{k:v for k,v in f.items() if k not in ("y_m","instance")} for f in track]
                    a,b,c,clear=[normalized(tracks[y]) for y in sorted(tracks)]
                    require(a==b==c and clear!=a,name+" exact per-step material response")
            traces=list((folder/"Saved/Reports/Tests/Ride").glob("*/*-first.csv"))
            require(len(traces)==sum(int(x["first"])>0 for x in rows),name+" first traces")
            events=[read_table(f)[-1] for f in traces]
        for row in rows:
            case=row["case"]
            hit=int(row["first"])
            loss=float(row["impact_loss_kmh"])
            fall,recovery=int(row["fall"]),int(row["recovered"])
            launch,land=int(row["launch"]),int(row["landing"])
            check(all(math.isfinite(float(v)) for k,v in row.items() if k not in ("case","rig","instance","part","material")),"nonfinite")
            check(not int(row["penetration"]),"penetration")
            check(not int(row["duplicate"]),"duplicate impact")
            check(not fall or fall<recovery<=1800,"recovery")
            check(float(row["peak_vz_mps"])<=30.,"abnormal vertical launch")
            check(0<=int(row["longest"])<=int(row["contacts"])<=int(row["steps"]),"duration")
            if hit:
                check(all(row[k] for k in ("instance","part","material")) and int(row["contacts"])>0,"contact metadata")
                if kind!="angles":
                    check(any(int(e["step"])==hit and all(e[k]==row[k] for k in ("instance","part","material")) for e in events),"trace")
                    message=" ".join(row[k] for k in ("instance","material","part"))
                    check(any(f"RidgeEvent P1 #{hit} @" in line and message in line for line in log.splitlines()),"event")
            if kind=="angles":
                check(float(row["grade"])==GRADES[int(name[-1])],"grade")
                if case=="jump":
                    check(0<launch<land and float(row["launch_mps"])>0. and not hit,"jump / landing")
                elif float(row["angle"])==90:
                    check(not hit and not launch,"parallel")
                else:
                    check(hit>0 and row["instance"].casefold()=="target" and row["material"]=="Wood","missed wall")
                    check(not launch,"uncommanded launch")
                    if float(row["angle"])==0:
                        check(loss>0. and float(row["end_x"])<0.,"head-on stop")
                        if int(row["kmh"])>=70:
                            check(fall>0,"high speed frontal fall")
            elif kind=="stations":
                p=read_json(ASSETS/"Maps/CollisionLab/World.json")["spawns"][case]
                check([float(row[k]) for k in ("x_cm","y_cm","angle")]==[p["xCm"],p["yCm"],p["yaw"]],"authored start")
                if case=="Underpass":
                    check(not hit and float(row["end_y"])>300. and float(row["apex_m"])<.01,"wrong lower layer")
                elif case=="Bridge":
                    check(row["instance"]=="Bridge" and float(row["end_z"])>=350. and not fall,"wrong upper layer")
                elif case in ("Tree","Boulder","Barrier"):
                    check(hit==fall>0 and row["part"].casefold()=="front","front impact")
                elif case in ("LowEdge","HighEdge","Stone"):
                    check((launch,land)=={"LowEdge":(181,215),"HighEdge":(181,313),"Stone":(155,228)}[case],"flight steps")
                else:
                    check(row["part"].casefold()=="volume" and not fall,"soft contact")
            elif case=="Clear":
                check(not hit and not fall and not launch,"empty lane")
            elif name.startswith("model-"):
                obj=LIBRARY[name[6:]]
                if obj["parts"]:
                    check(hit>0 and row["instance"]==case,"registered contact")
            else:
                check(hit>0 and row["instance"]==case and row["part"].casefold()=="volume" and row["material"]=="TallGrass","shared material")
                check(float(row["end_kmh"])<float(by_id["Clear"]["end_kmh"]),"no drag")
        if kind=="stations":
            require(set(by_id)==set(read_json(ASSETS/"Maps/CollisionLab/World.json")["spawns"]),name)
        if kind=="lanes":
            require(set(by_id)=={"First","Second","Overlap","Clear"},name)
            def dynamics(x):
                return {k:v for k,v in x.items() if k not in ("instance","case","y_cm","end_y","step_us")}
            row=by_id["Overlap"]
            check(dynamics(row)==dynamics(by_id["First"])==dynamics(by_id["Second"]),"inconsistent copies or doubled resistance")
            if name=="original":
                original=by_id
            elif name in ("visual","shape","physical"):
                for case,row in by_id.items():
                    if name=="visual" or case=="Clear":
                        check(dynamics(row)==dynamics(original[case]),"visual or clear motion changed")
                    else:
                        check(float(row["end_kmh"])<float(original[case]["end_kmh"]),"no effect")
                        check((row["first"]==original[case]["first"])==(name=="physical"),"shape / material timing")
    write_table(report/"samples.csv",results)
    if failures:
        write_table(report/"failures.csv",failures)
    require(not failures,f"{len(failures)} failures, see {report}/failures.csv")
    print("PASS",len(results),"samples",flush=True)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("package",type=Path)
    parser.add_argument("report",type=Path)
    parser.add_argument("--object",action="append",choices=sorted(LIBRARY),default=[])
    args=parser.parse_args()
    exercise(args.package.resolve(strict=True),args.report.resolve(),list(dict.fromkeys(MODELS+args.object)))
