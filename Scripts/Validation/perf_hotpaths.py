"""G28 allocation audit using unmodified G10 and G27 inputs and timing boundaries."""
import argparse
from collections import Counter, defaultdict
from pathlib import Path
import re
import shutil
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import perf_alloc_probe
import perf_shoulder as shoulder
import test_grid as grid
import test_world_baseline as base
from perf_archive import sha
from perf_environment import exclusive, freeze
from perf_rules import read, save
from test_world_baseline import ROOT, require, read_table, write_table

G27 = ROOT/"Saved/Reports/Tests/WorldData/G27"
G14 = ROOT/"Saved/Reports/Tests/Performance/G14"
EXE = shoulder.EXE
CASES = {name:spec for name,spec in grid.cases() if name != "Single"}


def build(package, trial, scratch):
    perf_alloc_probe.build(package, scratch, grid=True)
    stream = base.check_build(trial, scratch, "stream")
    meta = read(scratch/"probe.json")
    require(meta["original"] == stream["Files"][EXE] and meta["changed"] == [EXE], "mismatched stream")
    target = scratch/"Grid"
    shutil.copytree(trial, target, ignore=shutil.ignore_patterns("Profile","Saved"))
    shutil.copyfile(scratch/"Probe"/EXE, target/EXE)


def grid_run(trial, scratch, out):
    config = freeze(out)
    with exclusive(config["mutex_timeout_s"]):
        stream = base.check_build(trial, out, "stream")
        require(stream == read(scratch/"stream-BuildInfo.json"), "stream changed")
        meta = read(scratch/"probe.json")
        save(out/"probe.json", meta)
        target = scratch/"Grid"
        require(read(target/"BuildInfo.json") == stream and meta["original"] == stream["Files"][EXE] and
                meta["changed"] == [EXE], "probe manifest")
        for name, expected in stream["Files"].items():
            require(sha(target/name).upper() == (meta["probe"].upper() if name == EXE else expected), name)
        status = grid_audit(out,out,target)
        require(stream == base.check_build(trial,out,"after"), "changed stream")
        return status


def grid_audit(raw, out, target=None):
    command = read(raw/"manifest.json")["command"]
    only = command[command.index("--only")+1:] if "--only" in command else None
    require(only is None or (only and set(only)<=CASES.keys()), "invalid grid subset")
    stream = read(raw/"stream-BuildInfo.json")
    meta = read(raw/"probe.json")
    require(meta["original"]==stream["Files"][EXE] and meta["changed"]==[EXE],"grid binary")
    for name, old in read(G27/"Run04/stream-BuildInfo.json")["Files"].items():
        if name.startswith("RidgeRide/Maps/") or name.endswith("Loadouts.pb"):
            require(old == stream["Files"][name],f"grid content {name}")
    if target is None:
        require(stream == read(raw/"after-BuildInfo.json"),"changed stream")
    errors, results, summary, reference = {}, {}, [], []
    for name, spec in CASES.items():
        if only and name not in only:
            continue
        try:
            print("START", name, flush=True)
            if target:
                grid.launch(target, raw/name, *spec)
            summary.extend(grid_counts(raw/name,out))
            write_table(out/"summary.csv",summary)
            results[name] = grid.check_run(raw/name, *spec, out, reference)
            require(not results[name]["other_games"], "concurrent game")
            require(not any(r["malloc"] or r["realloc"] or r["parses"] or r["mesh_loads"] for r in summary
                            if r["case"]==name and r["window"]=="hot"), "hot allocation, parse or mesh load")
            print("PASS", name, flush=True)
        except Exception as exc:
            errors[name] = repr(exc)
            print("FAIL", name, repr(exc), flush=True)
    save(out/"result.json", dict(code=int(bool(errors)),complete=not only and not errors,results=results,errors=errors))
    return int(bool(errors))


def grid_overlap(dest, report, raw, calls):
    """Keep publications and every allocation. Repeated attempts share the same committed prefix."""
    logs = (dest/"game.log").read_text(encoding="utf-8-sig").split("GridStart race=")[1:]
    require(len(logs)==len(grid.ROUNDS), "race sections")
    publications = defaultdict(list)
    for race, segment in zip(grid.ROUNDS, logs, strict=True):
        for safe, ticket, bodies in re.findall(r"StreamQueue publish .*?safe=(\d+) ticket=(\d+) .*?bodies=(\d+)",segment):
            publications[race,int(safe)+1].append((ticket,bodies))
    details = defaultdict(list)
    for call in calls:
        details[call["row"]].append(call)
    rows = []
    for attempt in raw:
        race = grid.ROUNDS[(int(attempt["index"])-1)//1800]
        step = int(attempt["step"])
        notices = publications.get((race,step),[])
        groups = details.get(attempt["row"],[])
        if not notices and not groups:
            continue
        for group in groups or [dict(phase="",malloc=0,realloc=0,free=0)]:
            rows.append(dict(race=race,step=step,row=attempt["row"],committed=attempt["committed"],hot=int(step>120),
                             ticket=" ".join(t for t,_ in notices),bodies=" ".join(b for _,b in notices),
                             phase=group["phase"],malloc=group["malloc"],realloc=group["realloc"],free=group["free"]))
    require(all((race,1) in publications for race in grid.ROUNDS),"missing initial publication")
    write_table(report/(dest.name+"-allocations.csv"),rows)



def grid_counts(dest, report):
    saved = dest/"Saved"
    data = saved/"Reports/Tests/WorldData"
    load, = read_table(data/"load.csv")
    require(load["hook"]=="1", "allocation hook")
    raw = read_table(saved/"attempts.csv")
    steps = read_table(data/"steps.csv")
    calls = read_table(saved/"allocations.csv")
    track = saved/"Temp/ObjectTrial"
    control = G27/"Run04"/dest.name/"Saved/Temp/ObjectTrial"
    for f in ("space.pb","27001.pb","27002.pb","tracks.csv","inputs.csv","events.csv"):
        require(sha(track/f)==sha(control/f), f)
    committed = [r for r in raw if r["committed"]=="1"]
    require(len(committed)==3600, "incomplete probe")
    for i,(r,actual,old) in enumerate(zip(committed,read_table(track/"steps.csv"),read_table(control/"steps.csv"),strict=True),1):
        require(r["frame"]==actual["frame"] and r["step"]==actual["step"] and int(r["index"])==i, f"alignment {i}")
        require(all(actual[k]==old[k] for k in ("race","step","state","events","contacts")), f"state {i}")
        require(all(steps[i-1][k]==v for k,v in r.items() if k in steps[i-1] and k!="step"), f"counter {i}")
    rejected = [int(r["step"]) for r in raw if r["committed"]=="0"]
    require(rejected==([10,78,10,78] if dest.name.startswith("Reverse") else []), "attempts")
    keys = ("malloc","realloc","free")
    by_step = defaultdict(Counter)
    first = {}
    for r in calls:
        by_step[r["row"]].update({k:int(r[k]) for k in keys})
        for kind in (0,1):
            if int(r[keys[kind]]):
                phase = r["phase"]
                hot = int(raw[int(r["row"])-1]["step"])>120
                first.setdefault((phase,kind,hot),r["row"])
    for i,row in enumerate(raw,1):
        require(int(row["row"])==i and all(by_step[str(i)][k]==int(row[k]) for k in keys), f"step totals {i}")
    stacks = (saved/"grid-stacks.txt").read_text(encoding="utf-8-sig")
    actual = set(re.findall(r"^row=(\d+) phase=(\w+) kind=(\d+)$",stacks,re.M))
    require("AdvanceRiders" in stacks and actual=={(row,p,str(k)) for (p,k,_),row in first.items()},"missing stack")
    grid_overlap(dest,report,raw,calls)
    summary = []
    for window in ("warmup","hot"):
        rows = [r for r in raw if (int(r["step"])>120)==(window=="hot")]
        require(len(rows)==(3360 if window=="hot" else len(raw)-3360), window)
        summary.append(dict(case=dest.name,window=window,attempts=len(rows),
                            first=next((r["step"] for r in rows if int(r["malloc"])+int(r["realloc"])),None),
                            **{k:sum(int(r[k]) for r in rows) for k in (*keys,"parses","mesh_loads","support",
                                                                    "candidates","triangles","cache_hits","cache_misses")}))
    return summary



def map_parity(package, history, report):
    ref = read(G14/"Before/source-BuildInfo.json")
    candidate = read(report/"After/source-BuildInfo.json")
    require(ref == read(history/"BuildInfo.json") and candidate == read(package/"BuildInfo.json"),"manifest mismatch")
    a, b = history/"RidgeRide/Maps", package/"RidgeRide/Maps"
    left, right = (base.wire.read_catalog(p,True) for p in (a,b))
    require(left == right, "decoded scene catalog mismatch")
    payloads = []
    for file, old in ref["Files"].items():
        if not file.startswith("RidgeRide/Maps/"):
            continue
        new = candidate["Files"][file]
        require(sha(history/file).upper()==old and sha(package/file).upper()==new, file)
        payloads.append(dict(file=file,original=old,candidate=new,strict=int(old==new)))
    write_table(report/"maps.csv",payloads)
    changed = {Path(r["file"]).name for r in payloads if not r["strict"]}
    require(changed <= {"Scenes.pb","CollisionLab.objects.pb"},"changed ride content")
    old, new = (base.wire.unpack((p/"Scenes.pb").read_bytes()) for p in (a,b))
    require(len(old.files)==len(new.files),"payload count")
    for x,y in zip(old.files,new.files,strict=True):
        if x.name == y.name == "CollisionLab.objects.pb":
            x.length,x.crc32 = y.length,y.crc32
    require(old==new,"catalog difference outside CollisionLab object payload")


def shoulder_audit(report, dest):
    controls = argparse.Namespace(before=G14/"Before",before_wheels=G14/"BeforeWheels",
                                  before_probe=G14/"StackBefore",after=G14/"After",
                                  after_probe=G14/"StackAllocG1406",after_wheels=G14/"AfterWheels")
    shoulder.verify_builds(controls)
    candidate = read(report/"After/source-BuildInfo.json")
    meta = read(report/"AfterProbe/probe.json")
    require(meta["version"]==candidate["Version"] and meta["original"]==candidate["Files"][EXE]
            and meta["changed"]==[EXE], "probe mismatch")
    for tag in ("AfterProbe","AfterWheels"):
        require(candidate == read(report/tag/"source-BuildInfo.json"), "mismatched builds")
    maps = read_table(report/"maps.csv")
    original = read(G14/"Before/source-BuildInfo.json")
    require(len(maps)==11 and len({r["file"] for r in maps})==11 and all(candidate["Files"][r["file"]]==r["candidate"] and
            original["Files"][r["file"]]==r["original"] for r in maps), "map audit")
    require((report/"AfterProbe/30/Saved/stacks.txt").is_file(),"missing stacks")
    batches = [("beforeWheels",controls.before_wheels),("before",controls.before),("beforeProbe",controls.before_probe),
               ("intermediate",G14/"StackAllocG1405"),("fixed",controls.after),("fixedWheels",controls.after_wheels),
               ("fixedProbe",controls.after_probe),("after",report/"After"),("afterWheels",report/"AfterWheels"),
               ("afterProbe",report/"AfterProbe")]
    dest.mkdir(parents=True)
    shoulder.check(dest/"Parity", batches)
    rows, differences = [], []
    for cap in shoulder.CAPS:
        for label, path in batches[-3:]:
            sample = shoulder.load(path/str(cap),cap,label.endswith("Wheels"))
            for ref, folder in (("StepG1002",controls.before),("AllocG1406",controls.after)):
                historical = shoulder.load(folder/str(cap),cap)
                changed = 0
                for old, new in zip(historical[1],sample[1],strict=True):
                    require(old.keys()==new.keys(),"step schema")
                    for k in old:
                        if k=="us" or old[k]==new[k]:
                            continue
                        differences.append(dict(reference=ref,tag=label,cap=cap,step=new["step"],field=k,old=old[k],new=new[k]))
                        changed += 1
                rows.append(dict(reference=ref,tag=label,cap=cap,states=len(sample[0]),contacts=len(sample[3]),
                                 events=len(sample[2]),changed=changed,strict=int(changed==0)))
            if label=="afterProbe":
                stacks = (path/str(cap)/"Saved/stacks.txt").read_text(encoding="utf-8-sig")
                require("AdvanceRiders" in stacks and "FMemory::Realloc" in stacks, "missing warmup stack")
    write_table(dest/"strict.csv", rows)
    if differences:
        write_table(dest/"changes.csv", differences)
    ok = all(bool(r["strict"])==(r["reference"]=="AllocG1406") for r in rows)
    save(dest/"result.json",dict(code=int(not ok),candidate=candidate["Version"],differences=len(differences)))
    require(ok,
            "expected old negative control and zero non-timing divergence from G14 repair")


def shoulder_run(package,scratch,out,history):
    out.mkdir(parents=True)
    base.check_build(package,out,"before")
    shoulder.collect(package,out/"After",None,False)
    shoulder.collect(package,out/"AfterWheels",None,True)
    shoulder.collect(package,out/"AfterProbe",scratch/"Probe",False)
    require(base.check_build(package,out,"after")==read(out/"before-BuildInfo.json"),"changed package")
    map_parity(package,history,out)
    shoulder_audit(out,out/"Audit")



if __name__=="__main__":
    p = argparse.ArgumentParser()
    s = p.add_subparsers(dest="mode",required=True)
    paths = {"build": ("package","trial","scratch"),"grid": ("trial","scratch","out"),
             "grid-audit": ("raw","out"),"shoulder": ("package","scratch","out","history"),
             "shoulder-audit": ("raw","out")}
    for mode, names in paths.items():
        q = s.add_parser(mode)
        for name in names:
            q.add_argument(name,type=Path)
        if mode=="grid":
            q.add_argument("--only",nargs="+",choices=CASES)
    a = p.parse_args()
    args = [getattr(a,name).resolve() for name in paths[a.mode]]
    if a.mode=="build":
        build(*args)
    elif a.mode=="grid":
        sys.exit(grid_run(*args))
    elif a.mode=="grid-audit":
        raw,out = args
        out.mkdir(parents=True)
        sys.exit(grid_audit(raw,out))
    elif a.mode=="shoulder":
        shoulder_run(*args)
    else:
        shoulder_audit(*args)

