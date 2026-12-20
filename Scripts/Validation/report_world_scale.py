"""Summarize finished P7 measurements without dropping outliers or pooling different workloads."""
import sys
import re
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parent))
from test_world_scale import LEVELS, CASES, GROUPS, MODES, base, read_table, write_table, require, distribution


def summarize(folder):
    runs=read_table(folder/"runs.csv")
    expected={(str(n),case,group,mode) for level,n in LEVELS.items() for case in CASES for mode in MODES
              for group in {1:["Solo"],2:["Duo"],3:["Duo"]}.get(level,["Cluster","Spread"])}
    actual=set()
    same={}
    summary=[]
    for r in runs:
        n,case,group,mode=key=tuple(r[k] for k in ("instances","case","group","mode"))
        actual.add(key)
        require(key in expected and int(r["seats"])==GROUPS[group],str(key))
        level=next(i for i,count in LEVELS.items() if str(count)==n)
        path=folder/f"L{level}-{case}-{group}-{mode}-{r['iteration']}"/"Saved"
        steps=read_table(path/"scale-steps.csv")
        states=read_table(path/"scale-states.csv")
        require(len(steps)==480 and len(states)==480*GROUPS[group],str(path))
        require(float(r["allocations"])==float(r["parses"])==float(r["mesh_loads"])==0,str(path))
        require(all(int(s["hits"])+int(s["misses"])==int(s["support"]) for s in steps),str(path))
        signature=(r["states_sha"],r["queries_sha"],r["native_sha"])
        require(signature==same.setdefault(key[:3],signature),str(path))
        require(r["states_sha"]==base.digest((path/"scale-states.csv").read_bytes()),str(path))
        if mode!="null":
            require("'1', '1'" in r["nanite"],"no active Nanite proxy")
        views=read_table(path/"scale-frames.csv")
        draws=[float(f["draw_ms"]) for f in views if int(f["step"])>=120]
        times=[b-a for a,b in zip(draws,draws[1:])]
        warm=steps[120:]
        samples=distribution([float(s["us"]) for s in warm])
        require(samples["p95"]==float(r["p95_us"]),str(path))
        row=dict(level=level,**{k:r[k] for k in ("case","instances","seats","group","mode","iteration","contacts",
                 "ready_ms","first_draw_ms","max_block_us","switches","switch_max_us","budget_us")})
        row.update(peak_mib=round(int(r["peak_bytes"])/2**20,2),end_mib=round(int(r["end_bytes"])/2**20,2),
                   candidates_p95=distribution([int(s["candidates"]) for s in warm])["p95"],
                   over=int(samples["p95"]>float(r["budget_us"])))
        for unit,values in (("us",samples),("frame_ms",distribution(times) if times else {})):
            for field in ("n","p50","p95","p99","maximum"):
                row[unit+"_"+field]=round(values[field],4) if values else ""
        summary.append(row)
    require(actual==expected and len(runs) in (len(expected),6*len(expected)),"incomplete P7")
    require(len({tuple(r[k] for k in ("case","instances","group","mode","iteration")) for r in runs})==len(runs),"duplicate")
    write_table(folder/"summary.csv",summary)
    for level in LEVELS:
        for mode in MODES:
            batch=[r for r in summary if r["level"]==level and r["mode"]==mode]
            print(level,mode,"worst P95",max(r["us_p95"] for r in batch),"over",sum(r["over"] for r in batch),
                  "peak MiB",max(r["peak_mib"] for r in batch),"frame P95",max(r["frame_ms_p95"] for r in batch))
    print("Correctness PASS",len(runs),"runs",len(same),"matched groups")
    print("Timing over budget",sum(r["over"] for r in summary))


def compare_live(before,after):
    require(read_table(before/"fixtures.csv")==read_table(after/"fixtures.csv"),"different PB fixtures")
    compare_traces(before,after)


def compare_traces(before,after):
    """Run only after the caller has verified fixture equality or a lossless format migration."""
    def rows(folder):
        return {(r["level"],r["case"],r["group"],r["mode"],r["iteration"]):r
                for r in read_table(folder/"summary.csv")}
    old,new=rows(before),rows(after)
    require(old.keys()==new.keys() and len(new)==105,"incomplete before/after")
    controls={}
    comparison=[]
    for key,row in new.items():
        level,case,group,mode,rep=key
        name=f"L{level}-{case}-{group}-{mode}-{rep}"
        path=after/name
        for file in ("scale-states.csv", "Reports/Tests/WorldData/"+("native.txt" if int(level)<3 else "scale-native.csv")):
            require((before/name/"Saved"/file).read_bytes()==(path/"Saved"/file).read_bytes(),str(path/file))
        a,b=(read_table(d/name/"Saved/scale-steps.csv") for d in (before,after))
        require(all(all(x[k]==y[k] for k in x if k!="us") for x,y in zip(a,b,strict=True)),name)
        if mode=="null":
            continue
        seats=2 if mode in ("split","low2") else 1
        raw=path/"Saved/Reports/Tests/WorldData"
        players=read_table(raw/"states.csv")[:480*seats]
        require(len(players)==480*seats and all(int(s["step"])==int(s["index"])==i//seats+1 and
                int(s["seat"])==i%seats+1 for i,s in enumerate(players)),name)
        log=(path/"game.log").read_text(encoding="utf-8-sig")
        events=base.events(log,seats)
        counters=read_table(raw/"steps.csv")[:480]
        require(len(counters)==480 and all(int(r["malloc"])+int(r["realloc"])==0 for r in counters[120:]),name)
        ref=(base.digest(str(players).encode()),base.digest(events.encode()),
             base.digest(str([{k:v for k,v in s.items() if k!="us"} for s in counters]).encode()))
        require(controls.setdefault((level,case,seats),ref)==ref,"live replay changed "+name)
        distances=set(re.findall(r"ScaleDistance (\w+) start_cm=(\d+) end_cm=(\d+)",log))
        require(len(distances)==2,"missing distances "+name)
        shot=path/"Saved/Scale.png"
        require(shot.stat().st_size>10000 and shot.read_bytes()[16:24]==bytes.fromhex("0000064000000384"),str(shot))
        comparison.append(dict(run=name,views=seats,steps=480,states=ref[0],events=ref[1],queries=ref[2],
                               distances=str(sorted(distances)),before_ms=old[key]["frame_ms_p95"],
                               after_ms=row["frame_ms_p95"],screenshot=str(shot.relative_to(after))))
        write_table(after/"display.csv",comparison)
    require(len(comparison)==84 and len(controls)==30,"missing quality controls")
    print("PASS all 105 matched stress traces, 84 live local replays and captures")


if __name__=="__main__":
    summarize(Path(sys.argv[1]))
    if len(sys.argv)==3:
        compare_live(Path(sys.argv[2]),Path(sys.argv[1]))
