"""Original scale matrix. Never replace a failing comparator with diagnostic parity."""
from contextlib import redirect_stdout
import math
from types import SimpleNamespace
import shutil
import traceback

import report_world_scale as legacy
import test_world_scale as scale
from test_world_baseline import require, read_table, write_table, ROOT, digest, events
from perf_judge import verdict
from perf_matrix import cpu, G11
from perf_rules import read, save


def matrix():
    for level,n in scale.LEVELS.items():
        for case in scale.CASES:
            for mode in scale.MODES:
                for group in {1:["Solo"],2:["Duo"],3:["Duo"]}.get(level,["Cluster","Spread"]):
                    yield f"L{level}-{case}-{group}-{mode}-0",(n,case,group,mode)


def collect(root,pkg,rollback):
    require(read(rollback/"BuildInfo.json")==read(G11/"Base/before-BuildInfo.json"),"0026 required")
    save(root/"scale-order.json",dict(batches=["Base","Candidate","Repeat"],order=list(dict(matrix()))))
    for tag,p in (("Base",rollback),("Candidate",pkg),("Repeat",pkg)):
        path=root/tag
        try:
            scale.exercise(SimpleNamespace(package=p,report=path,level=list(scale.LEVELS),
                                          case=scale.CASES,mode=scale.MODES,repeats=1,legacy=None))
            with (root/(tag+"Report.log")).open("x",encoding="utf8") as f,redirect_stdout(f):
                legacy.summarize(path)
                if tag!="Base":
                    legacy.compare_live(root/("Base" if tag=="Candidate" else "Candidate"),path)
        except Exception:
            (root/(tag+"Failure.txt")).write_text(traceback.format_exc(),encoding="utf8")
            if any(read(file).get("survivors") for file in path.glob("*/run.json")):
                raise


def validate_frame_steps(frames,mode):
    require([int(r["step"]) for r in frames]==([] if mode=="null" else list(range(0,480,4))),"frame gap")


def verify_row(dest,spec):
    n,case,group,mode=spec
    run=read(dest/"run.json")
    log=(dest/"game.log").read_text(encoding="utf-8-sig")
    require(run["returncode"]==0 and not run.get("survivors") and log.count("Result={Success}")==1,"game failure")
    row,tails,boundaries=scale.measure(dest,n,case,group,mode,0,log,run["exit"]-run["launch"])
    steps=read_table(dest/"Saved/scale-steps.csv")
    validate_frame_steps(read_table(dest/"Saved/scale-frames.csv"),mode)
    require(all(int(s["hits"])+int(s["misses"])==int(s["support"]) for s in steps),"cache accounting")
    require(mode=="null" or "'1', '1'" in row["nanite"],"Nanite proxy")
    return row,tails,boundaries


def flags(row):
    issues=set()
    if float(row["p95_us"])>float(row["budget_us"]):
        issues.add("over_budget")
    if any(float(row[k]) for k in ("allocations","parses","mesh_loads")):
        issues.add("functional")
    return issues


def check_display(dest,mode):
    """Repeat the live checks even beyond the first strict counter difference."""
    count=2 if mode in ("split","low2") else 1
    raw=dest/"Saved/Reports/Tests/WorldData"
    players=read_table(raw/"states.csv")[:480*count]
    require(len(players)==480*count and all(int(s["step"])==int(s["index"])==i//count+1
            and int(s["seat"])==i%count+1 for i,s in enumerate(players)),dest.name)
    trace=events((dest/"game.log").read_text(encoding="utf-8-sig"),count)
    steps=read_table(raw/"steps.csv")[:480]
    require(len(steps)==480 and all(int(r["malloc"])+int(r["realloc"])==0 for r in steps[120:]),dest.name)
    shot=dest/"Saved/Scale.png"
    require(shot.stat().st_size>10000 and shot.read_bytes()[16:24]==bytes.fromhex("0000064000000384"),str(shot))
    counts=[{k:v for k,v in s.items() if k!="us"} for s in steps]
    return count,tuple(digest(str(v).encode()) for v in (players,trace,counts))


def display_difference(reference,dest):
    def samples(folder):
        return read_table(folder/"Saved/Reports/Tests/WorldData/states.csv")
    rows=[]
    for x,y in zip(samples(reference),samples(dest)):
        if int(x["step"])>480:
            break
        for k in x:
            if x[k]!=y[k]:
                rows.append((int(x["step"]),k,x[k],y[k]))
    if not rows:
        return {}
    step,field,a,b=rows[0]
    return dict(first=step,field=field,before=a,after=b,fields=" ".join(sorted({r[1] for r in rows})),
                differences=len(rows))


def report(root,out):
    errors=[]
    issues=set()
    results={}
    cpu_rows=[]
    controls,display,diffs={},[],[]
    for tag in ("Base","Candidate","Repeat"):
        batch=root/tag
        signatures={}
        expected=list(dict(matrix()))
        runs,tails,boundaries=[],[],[]
        results[tag]={}
        if (root/(tag+"Failure.txt")).exists():
            issues.add("functional")
            errors.append([tag,"original failure",str(root/(tag+"Failure.txt"))])
        try:
            require(read_table(batch/"fixtures.csv")==read_table(G11/"Candidate/fixtures.csv"),"scale fixtures")
            require(read(batch/"before-BuildInfo.json")==read(batch/"after-BuildInfo.json"),"build changed")
            control=G11/"Base" if tag=="Base" else root/"Candidate"
            require(read(batch/"before-BuildInfo.json")==read(control/"before-BuildInfo.json"),"wrong build")
            for seat in (1,2):
                require((batch/f"input-{seat}.csv").read_text("ascii")==scale.base.INPUT,"input changed")
            original=read_table(batch/"runs.csv")
            require(len(original)==len(expected),"scale count")
        except Exception as exc:
            errors.append([tag,"manifest",repr(exc)])
            issues.add("missing")
            original=[]
        for i,(name,spec) in enumerate(matrix()):
            dest=batch/name
            try:
                row,samples,bounds=verify_row(dest,spec)
                cpu_rows.append(dict(batch=tag,run=name,**cpu(dest)))
                row_flags=flags(row)
                issues.update(row_flags)
                if row_flags:
                    errors.append([tag,name,sorted(row_flags)])
                if original:
                    require(all(str(row[k])==original[i][k] for k in row),"raw result mismatch")
                signature=tuple(row[k] for k in ("states_sha","native_sha","queries_sha"))
                require(signatures.setdefault(spec[:3],signature)==signature,"mode drift")
                runs.append(dict(**row,over=int("over_budget" in row_flags)))
                tails.extend(samples)
                boundaries.extend(bounds)
                results[tag][name]=signature
                if spec[-1]!="null":
                    seats,identity=check_display(dest,spec[-1])
                    run=read(dest/"run.json")
                    start,end=(2**(math.frexp(run[k])[1]-1) for k in ("launch","exit"))
                    display.append(dict(batch=tag,run=name,seats=seats,states=identity[0],events=identity[1],
                                        counts=identity[2],qpc_bin=start,qpc_end_bin=end))
                    anchor,prior=controls.setdefault((*spec[:2],seats),(dest,identity))
                    if identity!=prior:
                        diffs.append(dict(batch=tag,run=name,reference=str(anchor.relative_to(root)),
                            states=identity[0]==prior[0],events=identity[1]==prior[1],counts=identity[2]==prior[2],
                            qpc_bin=start,qpc_end_bin=end,**display_difference(anchor,dest)))
                        issues.add("functional")
                        errors.append([tag,name,"local replay changed"])
                    if start!=end:
                        issues.add("pending")
            except Exception as exc:
                errors.append([tag,name,repr(exc)])
                issues.add("missing" if isinstance(exc,(OSError,IndexError,KeyError)) else "functional")
        if runs:
            write_table(out/(tag+"-runs.csv"),runs)
            write_table(out/(tag+"-tails.csv"),tails)
        if boundaries:
            write_table(out/(tag+"-boundaries.csv"),boundaries)
    changes=[]
    for before,after in (("Base","Candidate"),("Candidate","Repeat")):
        for name in dict(matrix()):
            a,b=results[before].get(name),results[after].get(name)
            if not a or not b:
                issues.add("missing")
                continue
            if a!=b:
                issues.add("functional")
                errors.append([after,name,"state or geometry" if a[:2]!=b[:2] else "strict counters"])
                left,right=(read_table(root/tag/name/"Saved/scale-steps.csv") for tag in (before,after))
                for x,y in zip(left,right,strict=True):
                    keys=[k for k in x if k!="us" and x[k]!=y[k]]
                    if keys:
                        changes.append(dict(batch=after,run=name,step=x["step"],fields=" ".join(keys),
                                            before=" ".join(x[k] for k in keys),after=" ".join(y[k] for k in keys)))
    if changes:
        write_table(out/"strict.csv",changes)
    if cpu_rows:
        write_table(out/"cpu.csv",cpu_rows)
    if display:
        write_table(out/"display.csv",display)
    save(out/"display-differences.json",diffs)
    if len(display)!=252 or len(controls)!=30:
        issues.add("missing")
    return dict(**verdict(issues),errors=errors,strict_steps=len(changes),
                cpu_missing=sum(r["missing"] for r in cpu_rows),runs={k:len(v) for k,v in results.items()})


def extras(root,pkg,ref):
    """G11's standalone render and empty-stream controls outside the timed matrix."""
    from tempfile import TemporaryDirectory
    import test_world_trial as trial
    b=scale.base
    target=root/"Legacy"
    target.mkdir()
    for seat in (1,2):
        (target/f"input-{seat}.csv").write_text(b.INPUT,encoding="ascii")
    for tag,path in (("reference",ref),("candidate",pkg)):
        b.compare_maps(path,b.reference_build(),b.check_build(path,target,tag))
    with TemporaryDirectory(dir=ROOT/"Saved/Temp/Tests") as tmp:
        from pathlib import Path
        scratch=Path(tmp)
        install=shutil.copytree(pkg,scratch/"Empty",ignore=shutil.ignore_patterns("Profile","Saved"))
        meta,_=trial.inventory(target,install,"empty",scratch,pkg/"RidgeRide/Maps",True)
        rows=[]
        for i in range(6):
            name=f"absent-{i}"
            row,data=trial.capture(install,target/name,target,"empty",1,i,"A",meta,{})
            rows.append(dict(row,us_p95=scale.distribution(data["us"])["p95"],
                             frame_ms_p95=scale.distribution(data["frame_ms"])["p95"]))
            write_table(target/"omission.csv",rows)
    b.paired_render(ref,pkg,target)


def extra_report(root,out):
    from test_contact_index import check_live_clock
    from perf_matrix import CLOCKS
    from perf_matrix import controls
    from test_world_optimization import parity
    from perf_judge import paired
    import re
    b=scale.base
    target=root/"Legacy"
    reference=controls()["P7Matrix704","empty",1]
    rows=[]
    issues=set()
    for i in range(6):
        dest=target/f"absent-{i}"
        r=read(dest/"run.json")
        _,expected=check_live_clock(dest,CLOCKS,"empty",1,r["launch"],r["exit"])
        events=out/dest.name
        events.mkdir()
        row,data=b.measure(dest,"empty",1,i,0,(dest/"game.log").read_text(encoding="utf-8-sig"),events_dir=events)
        require(row["states_sha"]==expected and r["returncode"]==0,"empty controls")
        require(parity(dest,row,dict(reference,states_sha=expected),False)==reference["queries_sha"],"empty queries")
        if sum(data["alloc_calls"]):
            issues.add("functional")
        native=(dest/"Saved/Reports/Tests/WorldData/native.txt").read_bytes()
        require(native==b"A\n","empty representation")
        rows.append(dict(run=dest.name,p95_ms=scale.distribution(data["frame_ms"])["p95"],**cpu(dest)))
    values={"reference":[],"candidate":[]}
    for i in range(6):
        for tag in values:
            dest=target/f"render-{tag}-{i}"
            log=(dest/"game.log").read_text(encoding="utf-8-sig")
            frames=[float(r["frame_ms"]) for r in read_table(dest/"render.csv")]
            match=re.search(r"Render frames=(\d+).* steps=(\d+) step_us=([\d.]+)",log)
            require(read(dest/"run.json")["returncode"]==0 and match and int(match[1])==len(frames)
                    and "Result={Success} Name={RenderRide}" in log,"render frames")
            d=scale.distribution(frames)
            rows.append(dict(run=dest.name,p95_ms=d["p95"],**cpu(dest)))
            if i:
                values[tag].append(d["p95"])
    write_table(out/"launches.csv",rows)
    live=paired(*values.values(),"frame_ms_p95")
    if live["legacy"]["over"]:
        issues.add("over_budget")
    return dict(**verdict(issues),render=live,scope="independent historical control only, no A/A inference",
                cpu_missing=sum(r["missing"] for r in rows))
