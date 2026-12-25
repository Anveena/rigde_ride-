"""Fixed and representation controls. Mirrors G11 order, with pre-registered A/A and review."""
import json
import math
import re
import shutil
import time
from pathlib import Path
from tempfile import TemporaryDirectory
from collections import Counter

import test_world_baseline as base
import test_world_trial as trial
from test_contact_index import check_live_clock
from test_index_build import ORIGINAL
from test_world_migration import REPORTS, read_table, write_table, require
from test_world_optimization import parity
from perf_rules import save, read, replay
from perf_judge import paired, judge, verdict, stats

G11 = REPORTS/"G11/Run01"
CLOCKS = REPORTS/"G10/Run01/StepG1001/Clock"
LOADS = ("empty-1","real-1","real-2","uniform-1","dense-1")
PHASES = ("AA","AAReview","AB","ABReview")
METRICS = "read_ms parse_ms reference_ms convert_ms index_ms mesh_ms create_ms ready_ms draw_ms peak_mib steady_mib messages_ms frame_ms_p95 us_p95".split()


def sequence(phase, *, runtime=False):
    for load in LOADS:
        for n in range(6):
            order=[tag+v for v in ("R" if runtime else "ABCDR") for tag in "NO"]
            if bool(n%2) != phase.endswith("Review"):
                order.reverse()
            for label in order:
                yield f"{load}-{n}-{label}"


def compare_rows(runs, load, pair, metric):
    def samples(tag):
        return [float(runs[f"{load}-{n}-{tag}"][metric]) for n in range(1,6)]
    return paired(*(samples(tag) for tag in pair.split("-")),metric)


def historical():
    def lookup(path):
        rows=read_table(path/"runs.csv")
        keys=[f"{r['case']}-{r['seats']}-{r['iteration']}-{r['variant']}" for r in rows]
        require(keys==list(sequence("AB")),str(path))
        return dict(zip(keys,rows))
    old=lookup(ORIGINAL)
    original=read_table(ORIGINAL/"outliers.csv")
    for item in original:
        cmp=compare_rows(old,item["load"],item["pair"],item["metric"])["legacy"]
        require(all(str(v)==item[k] for k,v in cmp.items()),item)
    require(len(original)==68 and sum(int(i["over"]) for i in original)==18,"P7 history")
    items=read_table(G11/"all.csv")
    require(len(items)==700,"G11 count")
    for phase in ("Pairs","Confirm"):
        data=lookup(G11/phase)
        for item in items:
            cmp=compare_rows(data,item["load"],item["pair"],item["metric"])["legacy"]
            require(all(str(v)==item[phase.lower()+"_"+k] for k,v in cmp.items() if k!="metric"),item)
    require(sum(int(i["both_over"]) for i in items)==7 and sum(int(i["both_within"]) for i in items)==666,"G11 failures")
    return "P7 68/18, G11 700/7+27"


def controls():
    return {(group,r["case"],int(r["seats"])):r for group in ("P6Matrix601","P7Matrix704")
            for r in read_table(REPORTS/"P2"/group/"runs.csv")}


def reference_group(info):
    # Only the two archived inventories have a verified fixture and query control.
    if info==base.read_json(ORIGINAL/"old-BuildInfo.json"):
        return "P6Matrix601"
    if info==base.read_json(G11/"Pairs/N-BuildInfo.json"):
        return "P7Matrix704"
    raise ValueError("unverified reference inventory")


def inspect(dest, refs, group, output):
    case,seat,rep,label=dest.name.split("-")
    seats=int(seat)
    run=read(dest/"run.json")
    require(run["returncode"]==0 and not run.get("survivors"),"game exit")
    log=(dest/"game.log").read_text(encoding="utf-8-sig")
    require("Creating D3D12 RHI with Max Feature Level SM6" in log and "PCD3D_SM6" in log and
            not any(s in log for s in ("Fatal error:", "Ensure condition failed", "LogTemp: Error:", "Result={Fail",
                                        "Failed to compile Material","missing usage flag Nanite","Failed to find package")),"log")
    row,data=base.measure(dest,case,seats,int(rep),{"empty":0,"real":29}.get(case,10000),log,events_dir=output)
    folder=dest/"Saved/Reports/Tests/WorldData"
    levels=dict(re.findall(r"Section \[(\w+Quality)@(\w+)\] File \[Scalability\]",log))
    require(len(levels)>=10 and all(v=="3" for v in levels.values()),"offscreen quality mismatch")
    row["quality"]=str(sorted(levels.items()))
    row["pso_misses"]=log.count("PSOPrecacheState: Missed")
    for seat in range(1,seats+1):
        require((dest.parent/f"input-{seat}.csv").read_text("ascii")==base.INPUT,"replay changed")
    if label[1]!="R":
        require((folder/"native.txt").read_bytes().split(b"\n",1)[0].decode()==label[1],"reader")
        records=read_table(ORIGINAL/f"{case}-inputs.csv")
        expected=next(r for r in records if r["variant"]==label[1])
        for blob in expected["digests"].split():
            name,sha=blob.split("=")
            require(base.digest((dest/"Saved/Temp/ObjectTrial"/name).read_bytes())==sha,name)
    origin,sha=check_live_clock(dest,CLOCKS,case,seats,run["launch"],run["exit"])
    ref=dict(refs[group,case,seats],states_sha=sha)
    queries=parity(dest,row,ref,False)
    require(queries==ref["queries_sha"],"queries")
    row.update(variant=label,native_sha=ref["native_sha"],queries_sha=queries,clock=origin,
               qpc_start=run["launch"],qpc_end=run["exit"],allocations=int(sum(data["alloc_calls"])))
    if case=="real" and seats==1 and label=="NR" and rep=="1":
        base.compare_replay(dest.parent,row,source=dest,output=output)
    tails=[]
    for key,values in data.items():
        d=stats(values)
        tails.append(dict(run=dest.name,metric=key,**d))
        if key in ("us","frame_ms","alloc_calls"):
            row[key+"_p95"]=d["p95"]
    return row,tails


def cpu(dest):
    try:
        actual=replay(dest)
        run=read(dest/"run.json")
        errors=list(run["errors"])
        if actual!=read(dest/"cpu.json"):
            errors.append("CPU replay mismatch")
        return dict(**actual["external"],errors=errors,missing=bool(errors or not actual["intervals"]))
    except (OSError,ValueError,KeyError,TypeError,AttributeError,IndexError,ZeroDivisionError) as exc:
        return dict(mean_pct=None,peak_pct=None,missing=True,errors=[str(exc)])


def collect(root, candidate, reference, phases=PHASES, *, frozen=None, runtime=False):
    scratch=base.ROOT/"Saved/Temp/Tests"
    scratch.mkdir(exist_ok=True,parents=True)
    source=(frozen or candidate)/"RidgeRide/Maps"
    require(not runtime or frozen, "runtime migration requires the frozen control")
    inventory=read_table(REPORTS/"P0/P7Baseline704/fixtures.csv")
    with TemporaryDirectory(dir=scratch) as tmp:
        temp=Path(tmp)
        copies={key:shutil.copytree(pkg,temp/key,ignore=shutil.ignore_patterns("Profile","Saved"))
                for key,pkg in (("N",candidate),("O",reference))}
        empty,_=base.fixture("empty",source,temp)
        for phase in phases:
            report=root/phase
            report.mkdir()
            for i in (1,2):
                f=report/f"input-{i}.csv"
                f.write_text(base.INPUT,encoding="ascii")
                require(f.read_bytes()==(ORIGINAL/f.name).read_bytes(),"input")
            previous=None
            for index,name in enumerate(sequence(phase,runtime=runtime),1):
                case,seat,rep,label=name.split("-")
                tag,v=label
                if case!=previous:
                    meta,variants=trial.inventory(report,copies["N"],case,temp,source,True)
                    file=f"{case}-inputs.csv"
                    require(read_table(report/file)==read_table(ORIGINAL/file),file)
                    files,_=base.fixture(case,source,temp)
                    hashes={r["file"]:r["sha256"] for r in inventory if r["case"]==case}
                    require({k:base.digest(files[k]) if k in files else "absent" for k in base.STREAMS}==hashes,case)
                    if runtime:
                        migrated,_=base.fixture(case,candidate/"RidgeRide/Maps",temp)
                    previous=case
                side="N" if phase.startswith("AA") else tag
                target=copies[side]
                payload=files if v=="R" else empty
                if runtime and side=="N":
                    payload=migrated
                for filename in base.STREAMS:
                    path=target/"RidgeRide/Maps"/filename
                    if filename in payload:
                        path.write_bytes(payload[filename])
                    else:
                        path.unlink(missing_ok=True)
                dest=report/name
                now=time.perf_counter()
                boundary=2**math.frexp(now)[1]
                if boundary-now<30:
                    time.sleep(boundary-now+1)
                opts=base.options(report,int(seat))+["-LogCmds=LogRideBaseline Verbose","-seconds=5"]
                print(phase,index,name,time.time(),flush=True)
                save(report/(name+".json"),dict(utc=time.time(),qpc=time.perf_counter(),order=index,
                     version=base.read_json(target/"BuildInfo.json")["Version"],fixture={k:base.digest(d) for k,d in payload.items()}))
                try:
                    base.run(target,dest,opts,variants.get(v))
                except Exception as exc:
                    save(report/(name+".error.json"),dict(error=repr(exc)))
                    if not (dest/"run.json").exists() or read(dest/"run.json").get("survivors"):
                        raise


def report_matrix(root,out, *, runtime=False):
    refs=controls()
    reference=reference_group(read(root/"O-BuildInfo.json"))
    raw,errors,issues={},[],set()
    counts,changes={},[]
    for tag in "NO":
        require(read(root/f"{tag}-BuildInfo.json")==read(root/f"{tag}-after-BuildInfo.json"),"program changed")
    for phase in PHASES:
        target=out/phase
        target.mkdir(parents=True)
        table=raw[phase]={}
        tails=[]
        last=0
        for i,name in enumerate(sequence(phase,runtime=runtime),1):
            dest=root/phase/name
            try:
                header=read(root/phase/(name+".json"))
                require(header["order"]==i and header["qpc"]>last,"order")
                old=phase.startswith("AB") and name.split("-")[-1][0]=="O"
                require(header["version"]==read(root/("O-BuildInfo.json" if old else "N-BuildInfo.json"))["Version"],"version")
                folder=target/name
                folder.mkdir()
                row,tail=inspect(dest,refs,reference if old else "P7Matrix704",folder)
                steps=read_table(dest/"Saved/Reports/Tests/WorldData/steps.csv")[:480]
                require(all(int(s["cache_hits"])+int(s["cache_misses"])==
                            (0 if row["case"]=="empty" else int(s["support"])) for s in steps),"cache totals")
                key=old,row["case"],row["seats"]
                counters=base.digest(str([{k:v for k,v in s.items() if k!="us"} for s in steps]).encode())
                row["step_counters"]=counters
                prior,anchor,trace=counts.setdefault(key,(counters,phase+"/"+name,steps))
                if prior!=counters:
                    errors.append([phase,name,"non-time counters changed"])
                    issues.add("functional")
                    for x,y in zip(trace,steps,strict=True):
                        fields=[k for k in x if k!="us" and x[k]!=y[k]]
                        if fields:
                            changes.append(dict(reference=anchor,run=phase+"/"+name,step=x["step"],
                                fields=" ".join(fields),before=" ".join(x[k] for k in fields),
                                after=" ".join(y[k] for k in fields)))
                last=row["qpc_end"]
                row["cpu"]=cpu(dest)
                if row["allocations"] or (dest.parent/(name+".error.json")).exists():
                    issues.add("functional")
                    errors.append([phase,name,"allocation or launch failure"])
                table[name]=row
                tails.extend(tail)
            except Exception as exc:
                issues.add("missing" if isinstance(exc,(OSError,KeyError)) else "functional")
                errors.append([phase,name,repr(exc)])
        if table:
            write_table(target/"runs.csv",list(table.values()))
            write_table(target/"tails.csv",tails)
    if changes:
        write_table(out/"counter-differences.csv",changes)
    details=[]
    pairs=["O"+v+"-N"+v for v in "RABCD"]+["NA-NB","NA-NC","NA-ND","NB-ND","NC-ND"]
    for load in LOADS:
        for p in (["OR-NR"] if runtime else pairs):
            for metric in METRICS:
                def pair(phase,labels):
                    return compare_rows(raw[phase],load,labels,metric)
                try:
                    # Cross-representation noise is the sum of the two same-format envelopes.
                    aa=[]
                    for phase in PHASES[:2]:
                        a,b=p.split("-")
                        sample=pair(phase,"O"+a[1]+"-N"+a[1])
                        if a[1]!=b[1]:
                            other=pair(phase,"O"+b[1]+"-N"+b[1])
                            sample["second_control"]=other
                            sample["envelope"]+=other["envelope"]
                        aa.append(sample)
                    ab=[pair(phase,p) for phase in PHASES[2:]]
                    result=judge(aa,ab)
                    issues.update(set(result["status"])-{"pass"})
                    details.append(dict(load=load,pair=p,metric=metric,aa=aa,ab=ab,**result))
                except KeyError:
                    issues.add("missing")
                    details.append(dict(load=load,pair=p,metric=metric,**verdict(["missing"])))
    save(out/"comparisons.json",details)
    legacy={(r["load"],r["pair"],r["metric"]):r for r in read_table(G11/"open.csv")}
    links=[]
    for item in details:
        key=tuple(item[k] for k in ("load","pair","metric"))
        if key in legacy or "over_budget" in item["status"]:
            row=legacy.get(key,{})
            links.append(dict(load=key[0],pair=key[1],metric=key[2],history=row.get("result",""),
                evidence=row.get("evidence",""),status=item["status"],noise=item.get("noise"),
                review=item.get("observed_over"),code=item["code"]))
    write_table(out/"followup.csv",links)
    write_table(out/"decisions.csv",[{k:v for k,v in r.items() if k not in ("aa","ab")} |
                  {phase:sample["delta"] for phase,sample in zip(PHASES,r.get("aa",[])+r.get("ab",[]))}
                  for r in details] if all("aa" in r for r in details) else
                [{k:r[k] for k in ("load","pair","metric","status","code")} for r in details])
    return dict(**verdict(issues),errors=errors,launches={k:len(v) for k,v in raw.items()},
                cpu_missing=sum(r["cpu"]["missing"] for group in raw.values() for r in group.values()),
                counts=Counter(x for r in details for x in r["status"]))
