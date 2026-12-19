"""P4. Compare complete packaged runs against the retained P3 measurements."""
from pathlib import Path
import json
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
from test_world_baseline import ROOT, read_table, write_table, digest, require

REPORTS = ROOT/"Saved/Reports/Tests/WorldData"
ABSOLUTE = {"mesh_ms":.1,"create_ms":.1,"ready_ms":50,"draw_ms":50,"peak_mib":16,
            "steady_mib":16,"frame_ms_p95":.3,"us_p95":2}


def compare(a,b,metric):
    require(a["n"]==b["n"]=="5",metric)
    x,y = float(a["median"]),float(b["median"])
    limit = max(.05*x,ABSOLUTE.get(metric,.05))
    return dict(metric=metric,before=x,after=y,delta=round(y-x,6),tolerance=round(limit,6),
                over=int(y-x>limit),noisy=int(any(float(z["high"])-float(z["low"])>limit for z in (a,b))))


def table(root):
    rows = read_table(root/"warm.csv")
    return {(r["case"]+"-"+r["seats"],r.get("variant","runtime"),r["metric"]):r for r in rows}


def check(path,target):
    matrix = path.parent.name=="P2"
    old = REPORTS/("P2/P3Matrix304" if matrix else "P0/P3Baseline304")
    ref = {(r["case"],r["seats"]):r for r in read_table(REPORTS/"P2/P3Matrix304/runs.csv")}
    variants = "ABCD" if matrix else ["runtime"]
    remaining = {(c,s,str(n),v) for c,s in ref for n in range(6) for v in variants}
    rows = read_table(path/"runs.csv")
    for row in rows:
        case,seats,n,v = row["case"],row["seats"],row["iteration"],row.get("variant","runtime")
        remaining.remove((case,seats,n,v))
        if not matrix:
            folder = path/f"{case}-{seats}-{n}"/"Saved/Reports/Tests/WorldData"
            row["native_sha"] = digest((folder/"native.txt").read_bytes().split(b"\n",1)[1])
            queries = [{k:r[k] for k in ("step","support","candidates","triangles")}
                       for r in read_table(folder/"steps.csv")[:480]]
            require(len(queries)==480,str(folder))
            row["queries_sha"] = digest(json.dumps(queries).encode())
        for key in ("states_sha","events_sha","native_sha","queries_sha"):
            require(row[key]==ref[case,seats][key],f"{case}-{seats}-{n}-{v} {key}")
    require(not remaining and len(rows)==(120 if matrix else 30),"incomplete runs")
    if matrix:
        extra = read_table(path/"omission.csv")
        require(len(extra)==6,"empty controls")
        for row in extra:
            for key in ("states_sha","events_sha","native_sha","queries_sha"):
                require(row[key]==ref["empty","1"][key],f"empty {key}")
    print(path.name,len(rows),"native, queries, states and events match")
    before,after = table(old),table(path)
    require(before.keys()==after.keys() and len(after)==(280 if matrix else 70),"metrics")
    results = [dict(load=k[0],variant=k[1],**compare(before[k],after[k],k[2])) for k in after]
    write_table(target/(path.name+"-vs-0022.csv"),results)
    print("over",sum(r["over"] for r in results),"/",len(results))
    if matrix:
        cross = []
        for prior in read_table(REPORTS/"P3/Run01/cross304.csv"):
            load,pair,m = prior["load"],prior["pair"],prior["metric"]
            a,b = [after[load,v,m] for v in pair]
            cross.append(dict(load=load,pair=pair,**compare(a,b,m),over0022=prior["over"]))
        require(len(cross)==350,"cross controls")
        write_table(target/(path.name+"-cross.csv"),cross)
        print("cross over",sum(r["over"] for r in cross),"repeated",
              sum(r["over"]*int(r["over0022"]) for r in cross))


if __name__=="__main__":
    for arg in sys.argv[2:]:
        check(REPORTS/arg,Path(sys.argv[1]))
