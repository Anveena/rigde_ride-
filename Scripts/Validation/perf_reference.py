"""Paired dense-1 production PB on adjacent complete builds, independent of the frozen 700."""
import argparse
from pathlib import Path
import shutil
import sys
import time
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parent))
import perf_matrix as m
import perf_suite
from perf_rules import read, save
from perf_judge import POLICY, judge, verdict
from test_world_baseline import ROOT, check_build, require, write_table, digest

LOAD = "dense-1"
ORDER = {phase:[n for n in m.sequence(phase, runtime=True) if n.startswith(LOAD+"-")]
         for phase in m.PHASES}


def payload(build, folder):
    blobs, _ = m.base.fixture("dense", build/"RidgeRide/Maps", folder)
    return {k:digest(v) for k,v in blobs.items()}, blobs


def collect(args):
    root = args.out
    settings = perf_suite.freeze(root,args,order=ORDER)
    with perf_suite.env.exclusive(settings["mutex_timeout_s"]), TemporaryDirectory(
            dir=ROOT/"Saved/Temp/Tests") as tmp:
        copies = {}
        for label, program in (("O",args.reference),("N",args.package)):
            check_build(program,root,label)
            copies[label] = shutil.copytree(program, Path(tmp)/label, ignore=shutil.ignore_patterns("Profile","Saved"))
            folder = root/("Inputs"+label)
            folder.mkdir()
            hashes, blobs = payload(program,folder)
            target = copies[label]/"RidgeRide/Maps"
            for k,v in blobs.items():
                (target/k).write_bytes(v)
                (folder/k).write_bytes(v)
            require(set(blobs)==set(m.base.STREAMS), "incomplete payload")
        save(root/"plan.json",dict(order=ORDER,fixture=hashes,policy=POLICY))
        for phase, names in ORDER.items():
            path = root/phase
            path.mkdir()
            (path/"input-1.csv").write_bytes((m.G11/"Pairs/input-1.csv").read_bytes())
            for n in names:
                label = n[-2] if phase.startswith("AB") else "N"
                print(phase,n,label,flush=True)
                save(path/(n+".json"),dict(qpc=time.perf_counter(),program=label))
                m.base.run(copies[label],path/n,m.base.options(path,1)+["-LogCmds=LogRideBaseline Verbose","-seconds=5"])
        for label, program in (("O",args.reference),("N",args.package)):
            check_build(program,root,label+"-after")


def audit(raw, out):
    out.mkdir(parents=True)
    plan = read(raw/"plan.json")
    require(plan["policy"]==POLICY and plan["order"]==ORDER==read(raw/"setup.json")["order"], "wrong plan")
    refs = m.controls()
    versions = {}
    for label in "ON":
        info = read(raw/f"{label}-BuildInfo.json")
        require(info==read(raw/f"{label}-after-BuildInfo.json"),"build changed")
        versions[label] = info["Version"]
        require({k:digest((raw/("Inputs"+label)/k).read_bytes()) for k in m.base.STREAMS}==plan["fixture"],
                "input mismatch")
    require(versions["O"]!=versions["N"],"expected adjacent versions")
    runs, details, issues, changes = {}, [], set(), []
    end, anchor = 0, None
    for phase,names in ORDER.items():
        group = runs[phase] = {}
        tails = []
        for n in names:
            dest = raw/phase/n
            header = read(raw/phase/(n+".json"))
            label = n[-2] if phase.startswith("AB") else "N"
            require(header["program"]==label and header["qpc"]>end,"execution order")
            folder = out/phase/n
            folder.mkdir(parents=True)
            row, tail = m.inspect(dest,refs,"P7Matrix704",folder)
            require(header["qpc"]<=row["qpc_start"],"process start")
            end = row["qpc_end"]
            row.update(cpu=m.cpu(dest),version=versions[label])
            if row["cpu"]["missing"]:
                issues.add("missing")
            traces = m.read_table(dest/"Saved/Reports/Tests/WorldData/steps.csv")[:480]
            counters = [{k:v for k,v in r.items() if k!="us"} for r in traces]
            require(len(counters)==480 and all(int(r["cache_hits"])+int(r["cache_misses"])==
                    int(r["support"]) for r in counters),"counter totals")
            anchor = anchor or counters
            for a,b in zip(anchor,counters,strict=True):
                if a!=b:
                    changes.append(dict(run=phase+"/"+n,step=b["step"],before=a,after=b))
            if changes or row["allocations"]:
                issues.add("functional")
            group[n] = row
            tails.extend(tail)
        write_table(out/phase/"runs.csv",list(group.values()))
        write_table(out/phase/"tails.csv",tails)
    if changes:
        save(out/"differences.json",changes)
    for metric in m.METRICS:
        aa,review,ab,confirm = [m.compare_rows(runs[p],LOAD,"OR-NR",metric) for p in m.PHASES]
        result = judge([aa,review],[ab,confirm])
        details.append(dict(metric=metric,aa=[aa,review],ab=[ab,confirm],**result))
        issues.update(set(result["status"])-{"pass"})
    save(out/"comparisons.json",details)
    return dict(**verdict(issues),versions=versions,launches=sum(map(len,runs.values())),changes=len(changes),
                reference=next(r for r in details if r["metric"]=="reference_ms"),
                regressions=[r["metric"] for r in details if r["regression"]])


if __name__=="__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out",type=Path)
    parser.add_argument("--reference",type=Path)
    parser.add_argument("--package",type=Path)
    parser.add_argument("--from-raw",type=Path)
    args = parser.parse_args()
    for k,v in vars(args).items():
        if isinstance(v,Path):
            setattr(args,k,v.resolve())
    if args.out.exists():
        parser.error("use new output")
    if not args.from_raw:
        if not args.reference or not args.package:
            parser.error("need two complete builds")
        args.mode,args.modules,args.rollback,args.probe = "reference",["reference"],None,None
        collect(args)
    result = audit(args.from_raw or args.out,args.out if args.from_raw else args.out/"Report")
    save(args.out/"result.json",result)
    print(result["status"],result["reference"]["status"],result["regressions"])
    sys.exit(result["code"])
