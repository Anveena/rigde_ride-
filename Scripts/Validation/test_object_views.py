"""Close and split-screen validation with only the inspection starts moved in a PB test copy."""
from pathlib import Path
import re
import shutil
import sys
from tempfile import TemporaryDirectory

sys.path.insert(0,str(Path(__file__).resolve().parent))
from test_object_lab import base,ROOT,LAB,wire,read_json,MODELS,require,write_table


def check(package,report):
    report.mkdir(parents=True)
    before=base.check_build(package,report,"before")
    source=package/"RidgeRide/Maps"
    catalog=wire.read_catalog(source,True)
    scene=next(s for s in catalog["scenes"] if s["id"]==LAB)
    placed=read_json(ROOT/"Assets/Maps"/LAB/"Placement/Objects.json")
    starts={}
    for key in MODELS:
        candidates=[r for r in placed if r["object"]==key]
        if not candidates:
            continue  # Only the permanent baseline placements are inspected here.
        row=min(candidates,key=lambda r:(abs(r["positionM"][1]),r["positionM"][0]))
        x,y,_=row["positionM"]
        starts["Near"+key]=dict(xCm=round(x*100)-350,yCm=round(y*100),yaw=0)
    require(len(starts)==6,"six permanent views")
    scene["world"]["spawns"]=starts
    content=wire.catalog_bytes(source,catalog)
    (report/wire.CATALOG).write_bytes(content)
    summary=[]
    scratch = ROOT / "Saved/Temp/Tests"
    scratch.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=scratch) as temp:
        install=Path(shutil.copytree(package,Path(temp)/"View",ignore=shutil.ignore_patterns("Profile","Saved")))
        (install/"RidgeRide/Maps"/wire.CATALOG).write_bytes(content)
        require(wire.read_catalog(install/"RidgeRide/Maps",True)==catalog,"view catalog")
        for start in starts:
            for seat in (1,2):
                folder=report/f"{start}-{seat}"
                options=f"--scene {LAB} --spawn {start} --quick_start {seat} --enable_debug_hud 1 --debug_page contact".split()
                log=base.run(install,folder,options+["-ExecCmds=Automation RunTests RidgeRide.Objects.Display;Quit",
                                                  "-TestExit=Automation Test Queue Empty"])
                require("Result={Success} Name={Display}" in log and
                        log.count("RidgeReady scene=CollisionLab")>=seat,str(folder))
                models=set(re.findall(r"Object (\w+) nanite=(\d) cooked=(\d)",log))
                require(len(models)==6 and all(x==y for _,x,y in models),str(folder))
                photo=folder/"Saved/Contacts.png"
                require(photo.stat().st_size>10000 and photo.read_bytes()[16:24]==bytes.fromhex("0000064000000384"),str(photo))
                summary.append(dict(start=start,seats=seat,**starts[start],file=str(photo.relative_to(report)),
                                    sha=base.digest(photo.read_bytes())))
                write_table(report/"views.csv",summary)
                print("PASS",start,seat,flush=True)
    require(before==base.check_build(package,report,"after"),"base changed")


if __name__=="__main__":
    check(*(Path(x).resolve() for x in sys.argv[1:]))
