"""P5 strategies. Replay the P0 dense workload on an isolated copy, no package edits."""
import json
from pathlib import Path
import shutil
from statistics import median
import sys
from tempfile import TemporaryDirectory

sys.path.insert(0,str(Path(__file__).resolve().parent))
import test_world_baseline as base
from test_world_migration import REPORTS, require, read_table, write_table, digest, compare, table

BASE = REPORTS/"P0/P4Baseline407"
CONTROLS = REPORTS/"P2/P4Matrix407"


def parity(folder, row, ref, exact):
    case,seats = row["case"],row["seats"]
    data = folder/"Saved/Reports/Tests/WorldData"
    native = digest((data/"native.txt").read_bytes().split(b"\n",1)[1])
    require(native==ref["native_sha"],f"geometry, cell membership or support mismatch {folder}")
    for key in ("states_sha","events_sha"):
        require(row[key]==ref[key],f"{folder} {key}")
    old = read_table(BASE/f"{case}-{seats}-0/Saved/Reports/Tests/WorldData/steps.csv")[:480]
    steps = read_table(data/"steps.csv")[:480]
    require(len(steps)==len(old)==480,str(folder))
    for a,b in zip(old,steps,strict=True):
        require(a["step"]==b["step"] and a["support"]==b["support"],f"support count {folder}")
        for metric in ("candidates","triangles"):
            # The broad phase may reject work. It must never add work on this corpus.
            require(a[metric]==b[metric] if exact else int(b[metric])<=int(a[metric]),f"{folder} {a} {b}")
    query = [{k:r[k] for k in ("step","support","candidates","triangles")} for r in steps]
    return digest(json.dumps(query).encode())


def strategy(package,report,exact):
    report.mkdir(parents=True)
    base.check_build(package,report,"package")
    (report/"input-1.csv").write_text(base.INPUT,encoding="ascii")
    ref = next(r for r in read_table(CONTROLS/"runs.csv") if r["case"]=="dense")
    # Old and new executables must be compared at the same clock precision.
    original = []
    for n in range(2):
        file = REPORTS/f"P5/Control407/dense-1-{n}/Saved/Reports/Tests/WorldData/states.csv"
        original.append(digest(json.dumps(read_table(file)[:480]).encode()))
    require(original[0]==original[1],"0023 replay changed")
    ref["states_sha"] = original[0]
    rows = []
    scratch = base.ROOT / "Saved/Temp/Tests"
    scratch.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=scratch) as temp:
        install = Path(temp)/"Probe"
        shutil.copytree(package,install,ignore=shutil.ignore_patterns("Profile","Saved"))
        files,meta = base.fixture("dense",package/"RidgeRide/Maps",Path(temp))
        require(meta["visuals"]==meta["bodies"]==meta["instances"]==10000 and meta["actors"]==2,str(meta))
        for name,content in files.items():
            (install/"RidgeRide/Maps"/name).write_bytes(content)
        for n in range(6):
            dest = report/f"dense-1-{n}"
            log = base.run(install,dest,base.options(report,1)+["-LogCmds=LogRideBaseline Verbose","-seconds=5"])
            row,data = base.measure(dest,"dense",1,n,meta["visuals"],log)
            row["queries_sha"] = parity(dest,row,ref,exact)
            if rows:
                require(row["queries_sha"]==rows[0]["queries_sha"],str(dest))
            for k,values in data.items():
                stats = base.distribution(values)
                for m in ("p95","p99","maximum"):
                    row[k+"_"+m] = stats[m]
            rows.append(row)
            write_table(report/"runs.csv",rows)
            print("PASS",n,row["create_ms"],row["us_p95"],row["alloc_calls_p95"],flush=True)
    warm = []
    for k in rows[0]:
        if k.endswith(("_ms","_mib","_p95","_p99","_maximum")):
            values = [r[k] for r in rows[1:]]
            warm.append(dict(case="dense",seats=1,metric=k,n=5,low=min(values),median=median(values),high=max(values)))
    write_table(report/"warm.csv",warm)


def compare_runs(target,baseline,matrix):
    current = REPORTS/"P0"/baseline
    controls = REPORTS/"P0/P5Control407"
    results = REPORTS/"P2"/matrix
    references = {(r["case"],r["seats"]):r for r in read_table(CONTROLS/"runs.csv")}
    expected = {(case,seats,str(n)) for case,seats in references for n in range(6)}
    require(len(expected)==30,"missing workloads")
    old_keys = expected.copy()
    old_states = {}
    for row in read_table(controls/"runs.csv"):
        key = row["case"],row["seats"]
        old_keys.remove((*key,row["iteration"]))
        require(row["states_sha"]==old_states.setdefault(key,row["states_sha"]),"inconsistent control states")
        ref = references[row["case"],row["seats"]]
        ref["states_sha"] = row["states_sha"]
        folder = controls/f'{row["case"]}-{row["seats"]}-{row["iteration"]}'
        require(parity(folder,row,ref,True)==ref["queries_sha"],str(folder))
    require(not old_keys,"missing control")
    keys = set()
    cache = []
    for row in read_table(current/"runs.csv"):
        case,seats,n = row["case"],row["seats"],row["iteration"]
        ref = references[case,seats]
        folder = current/f"{case}-{seats}-{n}"
        query = parity(folder,row,ref,False)
        require(query==ref.setdefault("optimized_queries",query),str(folder))
        keys.add((case,seats,n))
        steps = read_table(folder/"Saved/Reports/Tests/WorldData/steps.csv")[120:480]
        hits,misses = [sum(int(s[k]) for s in steps) for k in ("cache_hits","cache_misses")]
        require(all(int(s["cache_hits"])+int(s["cache_misses"])==
                    (0 if case=="empty" else int(s["support"])) for s in steps),str(folder))
        calls = sum(int(s["malloc"])+int(s["realloc"]) for s in steps)
        cache.append(dict(case=case,seats=seats,n=n,hits=hits,misses=misses,allocations=calls))
    require(keys==expected and len(cache)==30,"incomplete replay")
    write_table(target/"cache.csv",cache)
    print("PASS 30 original and 30 optimized replays, exact native/state/events/support, candidate and triangle upper bounds")
    before,after = table(controls),table(current)
    require(before.keys()==after.keys() and len(after)==70,"metrics")
    metrics = [dict(load=k[0],**compare(before[k],after[k],k[2])) for k in after]
    write_table(target/"runtime.csv",metrics)
    print("runtime over",sum(r["over"] for r in metrics),"/ 70")
    remaining = {(c,s,n,v) for c,s,n in keys for v in "ABCD"}
    controls = read_table(results/"omission.csv")
    require(len(controls)==6 and {(r["case"],r["seats"],r["iteration"],r["variant"]) for r in controls}==
            {("empty","1",str(i),"no object stream") for i in range(6)},"empty controls")
    for row in read_table(results/"runs.csv")+controls:
        ref = references[row["case"],row["seats"]]
        for k in ("states_sha","events_sha","native_sha"):
            require(row[k]==ref[k],str((k,row)))
        require(row["queries_sha"]==ref["optimized_queries"],str(row))
        if row["variant"]!="no object stream":
            remaining.remove((row["case"],row["seats"],row["iteration"],row["variant"]))
    require(not remaining,"incomplete matrix")
    before,after = table(CONTROLS),table(results)
    require(before.keys()==after.keys() and len(after)==280,"matrix metrics")
    metrics = [dict(load=k[0],variant=k[1],**compare(before[k],after[k],k[2])) for k in after]
    write_table(target/"matrix.csv",metrics)
    print("PASS 120 + 6 exact compared with optimized runtime, historical matrix over",
          sum(r["over"] for r in metrics),"/ 280")
    cross = []
    for prior in read_table(REPORTS/"P4/Run01/P4Matrix407-cross.csv"):
        load,pair,m = prior["load"],prior["pair"],prior["metric"]
        a,b = [after[load,v,m] for v in pair]
        cross.append(dict(load=load,pair=pair,**compare(a,b,m),over0023=prior["over"]))
    require(len(cross)==350,"cross controls")
    write_table(target/"cross.csv",cross)
    print("cross over",sum(r["over"] for r in cross),"/ 350, repeated",
          sum(r["over"]*int(r["over0023"]) for r in cross))


if __name__=="__main__":
    if sys.argv[1]=="compare":
        compare_runs(Path(sys.argv[2]),sys.argv[3],sys.argv[4])
    else:
        require(sys.argv[3] in ("display","index","scratch"),"strategy")
        strategy(Path(sys.argv[1]).resolve(),REPORTS/"P5"/sys.argv[2],sys.argv[3]=="display")
