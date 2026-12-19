"""Compare the complete paired P2 matrix against the predeclared P0 tolerances."""
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_world_baseline import digest, read_table, require, write_table

ABS = dict(messages_ms=.05, read_ms=.05, parse_ms=.05, reference_ms=.05, convert_ms=.05,
           index_ms=.05, mesh_ms=.10, create_ms=.10, ready_ms=50, draw_ms=50,
           peak_mib=16, steady_mib=16, frame_ms_p95=.30, us_p95=2)
PAIRS = ("AB", "CD", "AC", "BD", "AD")


def main(root, p0):
    metrics = read_table(root/"warm.csv")
    rows = read_table(root/"runs.csv")
    require(len(rows)==120 and len(metrics)==5*4*len(ABS), "incomplete comparison")
    diffs, parity, peaks, concurrent = [], [], [], []
    loads = [("empty","1"), ("real","1"), ("real","2"), ("uniform","1"), ("dense","1")]
    for case,seats in loads:
        label = f"{case}-{seats}"
        old = next(r for r in read_table(p0/"runs.csv") if (r["case"],r["seats"])==(case,seats))
        steps = read_table(p0/f"{label}-0/Saved/Reports/Tests/WorldData/steps.csv")[:480]
        queries = [{k: r[k] for k in ("step","support","candidates","triangles")} for r in steps]
        group = [r for r in rows if (r["case"],r["seats"])==(case,seats)]
        expected = dict(states_sha=old["states_sha"], events_sha=old["events_sha"],
                        queries_sha=digest(json.dumps(queries).encode()), native_sha=group[0]["native_sha"])
        require(sorted((int(r["iteration"]),r["variant"]) for r in group)==
                [(i,v) for i in range(6) for v in "ABCD"], label)
        for r in group:
            name = f"{label}-{r['iteration']}-{r['variant']}"
            require(all(r[k]==value for k,value in expected.items()), f"{name} parity")
            path = root/name
            proc = (path/"processes.csv").read_bytes().lower()
            concurrent.append(dict(run=name, other=" ".join(exe for exe in (
                "unrealeditor.exe","unrealeditor-cmd.exe","ridgeride.exe","cl.exe","link.exe","shadercompileworker.exe")
                if f'"{exe}"'.encode() in proc)))
            raw = path/"Saved/Reports/Tests/WorldData"
            f = read_table(raw/"frames.csv")
            values = [(float(b["draw_ms"])-float(a["draw_ms"]),i,b["steps"])
                      for i,(a,b) in enumerate(zip(f,f[1:]),1) if 120<=int(a["steps"]) and int(b["steps"])<=480]
            duration, frame, step = max(values)
            slow = max(read_table(raw/"steps.csv")[120:480], key=lambda s: float(s["us"]))
            peaks.append(dict(run=name,frame=frame,frame_ms=round(duration,6),end_step=step,**slow))
        parity.append(dict(load=label,runs=len(group),**expected))
        lookup = {(r["variant"],r["metric"]):r for r in metrics if (r["case"],r["seats"])==(case,seats)}
        for pair in PAIRS:
            for metric, floor in ABS.items():
                a,b = (lookup[(v,metric)] for v in pair)
                x,y = float(a["median"]),float(b["median"])
                tolerance = max(x*.05, floor)
                spread = max(float(r["high"])-float(r["low"]) for r in (a,b))
                diffs.append(dict(load=label, pair=pair, metric=metric, before=x, after=y, delta=round(y-x,6),
                                  tolerance=round(tolerance,6), over=int(y-x>tolerance), noisy=int(spread>tolerance)))
    for name, data in (("comparison",diffs), ("parity",parity), ("peaks",peaks), ("concurrency",concurrent)):
        write_table(root/(name+".csv"), data)
    print("PASS native records, P0 queries, states and events", len(rows))
    print("Above tolerance (retain for review)", sum(d["over"] for d in diffs), "of", len(diffs))
    print("Concurrent process snapshots", sum(bool(c["other"]) for c in concurrent))


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))
