"""Strict fixed-runtime transitions. Do not pool observations from distinct comparison batches."""
import argparse
import csv
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
import perf_matrix as m
from perf_attribution import G13
from perf_archive import sha
from perf_judge import stats, verdict
from perf_rules import read, save
from test_world_baseline import read_table, write_table, digest, require

P0 = m.REPORTS/"P0"
TRANSITIONS = ("AllocG1406Baseline","G1502Baseline","InputG1603Fixed")


def snapshot(path, load):
    case, count = load.split("-")
    seats = int(count)
    run = read(path/"run.json")
    require(run["returncode"]==0 and not run["survivors"], path)
    for n in range(1,seats+1):
        require((path.parent/f"input-{n}.csv").read_bytes()==(m.G11/"Pairs"/f"input-{n}.csv").read_bytes(),path)
    data = path/"Saved/Reports/Tests/WorldData"
    rows = read_table(data/"states.csv")[:480*seats]
    steps = read_table(data/"steps.csv")[:480]
    counters = [{k:v for k,v in r.items() if k!="us"} for r in steps]
    blocks = read_table(data/"blocks.csv") if (data/"blocks.csv").exists() else []
    events = m.base.events((path/"game.log").read_text(encoding="utf-8-sig"),seats)
    clock, state = m.check_live_clock(path,m.CLOCKS,case,seats,run["launch"],run["exit"])
    require(len(counters)==480 and all(int(q["step"])==i and
            int(q["cache_hits"])+int(q["cache_misses"])==(0 if case=="empty" else int(q["support"]))
            for i,q in enumerate(counters,1)), path)
    metrics, = read_table(data/"load.csv")
    require(metrics["hook"]=="1" and metrics["width"]=="1600" and metrics["height"]=="900", path)
    hot = steps[120:]
    return rows,counters,dict(path=str(path), clock=clock, states=state,
        cpu_missing=m.cpu(path)["missing"], events=digest(events.encode()),
        native=digest((data/"native.txt").read_bytes().split(b"\n",1)[1]),
        blocks=len(blocks), layout=digest(str([(b["ordinal"],b["count"]) for b in blocks]).encode()),
        counters=digest(str(counters).encode()), first_realloc=int(steps[0]["realloc"]),
        hot_alloc=sum(int(s["malloc"])+int(s["realloc"]) for s in hot),
        hot_hits=sum(int(s["cache_hits"]) for s in hot),hot_misses=sum(int(s["cache_misses"]) for s in hot),
        hot_us_p95=stats([float(s["us"]) for s in hot])["p95"],
        **{k:v for k,v in metrics.items() if k.endswith("_ms")})


def audit(out, compare, runtime):
    out.mkdir(parents=True)
    errors, observations, pairs = [], [], []
    issues = set()
    def builds():
        yield "G13",G13/"Compare01/AB","-NR","legacy"
        for i, path in enumerate(TRANSITIONS,14):
            yield f"G{i}",P0/path,"","legacy" if i==14 else "current"
        if compare:
            yield "G28Legacy",compare/"AB","-NR","legacy"
            yield "G28Current",runtime/"AB","-NR","current"
    stages = list(builds())
    payloads = {}
    for label,folder,suffix,encoding in stages:
        if suffix:
            info = read(folder.parent/"N-BuildInfo.json")
            require(info==read(folder.parent/"N-after-BuildInfo.json"), label)
        else:
            info = read(folder/"P0-BuildInfo.json")
        for case in m.base.CASES:
            if suffix:
                fixtures = [read(folder/f"{load}-{rep}{suffix}.json") for load in m.LOADS
                            if load.startswith(case+"-") for rep in range(6)]
                require(all(f["version"]==info["Version"] and f["fixture"]==fixtures[0]["fixture"]
                            for f in fixtures), label)
                blobs = fixtures[0]["fixture"]
            else:
                blobs = {r["file"]:r["sha256"] for r in read_table(folder/"fixtures.csv")
                         if r["case"]==case and r["sha256"]!="absent"}
            require(blobs == payloads.setdefault((encoding,case),blobs), (label,case))
        save(out/(label+"-BuildInfo.json"),info)
    if compare:
        require(read(compare/"N-BuildInfo.json")==read(runtime/"N-BuildInfo.json"), "cross-format build")
        for (encoding,case), files in payloads.items():
            for f,h in files.items():
                require(sha(compare/"Inputs"/encoding/case/f)==h, f)
    with (out/"differences.csv").open("x",newline="",encoding="utf8") as output:
        writer = csv.writer(output)
        writer.writerow(["run","from","to","scope","step","seat","field","before","after"])
        for load in m.LOADS:
            for rep in range(6):
                name = f"{load}-{rep}"
                previous = None
                for tag,folder,suffix,_ in stages:
                    path = folder/(name+suffix)
                    try:
                        rows,counters,obs = snapshot(path,load)
                    except (OSError,ValueError,KeyError) as exc:
                        issues.add("missing" if isinstance(exc,OSError) else "functional")
                        errors.append([name,tag,repr(exc)])
                        previous = None
                        continue
                    observations.append(dict(run=name,stage=tag,**obs))
                    if obs["hot_alloc"]:
                        issues.add("functional")
                    if previous:
                        anchor,old,prior,ref = previous
                        row = dict(run=name,source=anchor,target=tag,source_clock=ref["clock"],target_clock=obs["clock"])
                        for field in ("states","events","native","layout","counters"):
                            row[field] = obs[field]==ref[field]
                            if not row[field]:
                                issues.add("functional")
                        for scope,a,b in (("states",old,rows),("counters",prior,counters)):
                            changes = 0
                            first = None
                            for left,right in zip(a,b,strict=True):
                                require(left.keys()==right.keys(), "schema drift")
                                if left == right:
                                    continue
                                for k,x in left.items():
                                    if x!=right[k]:
                                        writer.writerow([name,anchor,tag,scope,left["step"],left.get("seat",""),k,x,right[k]])
                                        first = first or int(left["step"])
                                        changes += 1
                            row[scope+"_first"],row[scope+"_fields"] = first,changes
                        pairs.append(row)
                    previous = tag,rows,counters,obs
    if observations:
        write_table(out/"observations.csv",observations)
    if pairs:
        write_table(out/"pairs.csv",pairs)
    if len(pairs)!=30*(len(stages)-1):
        issues.add("missing")
    result = dict(**verdict(issues),errors=errors,observations=len(observations),pairs=len(pairs),
                  differences={field:sum(not p[field] for p in pairs)
                               for field in ("states","events","native","layout","counters")},
                  hot_allocations=sum(r["hot_alloc"] for r in observations))
    save(out/"result.json",result)
    print(result)
    return result["code"]


if __name__=="__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("out",type=Path)
    p.add_argument("--raw",type=Path,nargs=2,metavar=("COMPARE","RUNTIME"))
    args = p.parse_args()
    sys.exit(audit(args.out.resolve(),*([x.resolve() for x in args.raw] if args.raw else (None,None))))
