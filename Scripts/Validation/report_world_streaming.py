"""PERF-05. Recompute resource gates, then isolate optional I/O and G13 interruption."""
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_world_streaming as stream
from test_world_streaming import base, pages, require
import partition_cost
import perf_live
from perf_rules import save, read


def calibrate(batch, report):
    src = pages.fixture.source()
    assets, paths = partition_cost.dependencies(src)
    shapes = {shape.id: shape for shape in src.shapes}
    rows = {r["case"]: r for r in base.read_table(batch/"assembly.csv")}
    costs = []
    for key, radius in (("Full", 4000000), ("Local", 3400), ("Repeat", 3400), ("Return", 3400)):
        area = pages.pb.Extent(lo=[-radius, -radius, -4000000], hi=[radius, radius, 4000000])
        hits = pages.fixture.expected(src, [area])
        geometry = 0
        unique = set()
        for item in hits:
            part = shapes[item.definition_id].part.geometry
            geometry += 8*len(part.xyz_cm) + 4*len(part.indices)
            unique.update(paths[item.definition_id])
        predicted = geometry + sum(assets[k].size_bytes for k in unique)
        row = rows[key]
        require(len(hits) == int(row["samples"])+int(row["visuals"]), key)
        native = int(row["bytes"])
        charge = native + 2*int(row["panel"])
        costs.append(dict(case=key, components=len(hits), unique_assets=len(unique),
                          geometry_B=geometry, g19_B=predicted, read_B=row["read"], native_B=native,
                          cpu_charge_B=charge, gpu_estimate_B=row["graphics"],
                          native_minus_g19_B=native-predicted, charge_minus_g19_B=charge-predicted))
    require(rows["Repeat"]["read"] == "0" and rows["Repeat"]["hits"] == rows["Local"]["pages"]
            and int(rows["Full"]["read"]) > int(rows["Local"]["read"]) > 0, "read reuse")
    for field in ("bytes", "panel", "graphics", "pages", "labels", "bodies"):
        require(rows["Local"][field] == rows["Return"][field] == rows["Repeat"][field], field)
    base.write_table(report/"calibration.csv", costs)


def audit(batch, report):
    report.mkdir(parents=True)
    calibrate(batch, report)
    crossing = []
    reference = base.read_table(batch/"Live/Saved/whole.csv")
    require(len(reference) == 480, "whole")
    for label in ("Ride30", "Ride60", "Ride144", "Ride0", "SmallRide"):
        folder = batch/label
        data = folder/"Saved/Reports/Tests/WorldData"
        require(base.read_table(data/"states.csv")[:480] == reference, label)
        steps = base.read_table(data/"steps.csv")[:480]
        require(len(steps) == 480 and all(r["malloc"] == r["realloc"] == "0" for r in steps[120:]),
                "allocation "+label)
        lines = (folder/"game.log").read_text(encoding="utf-8-sig").splitlines()
        rows = [dict(re.findall(r"(\w+)=([\w.]+)", line)) for line in lines if "StreamQueue publish " in line]
        speed = 95/0.036
        require(len(rows) > 1 and rows[0]["safe"] == "0" and
                abs(float(rows[0]["view1"]) - (1200 + .75*speed + speed*speed/800)) <= .005,
                "birth visibility "+label)
        require(all(r["bodies"] == r["visible"] for r in rows) and
                all(r["frames"] == "0" for r in rows[1:]), "late proxy or unexpected wait "+label)
        crossing.extend(dict(run=label, **r) for r in rows)
    base.write_table(report/"crossing.csv", crossing)
    commit = (batch/"Commit/game.log").read_text(encoding="utf-8-sig").splitlines()
    inputs = [dict(re.findall(r"(\w+)=([\d.e+-]+)", line)) for line in commit if "RidgeStreamingWait step=" in line]
    require([int(r["seq"]) for r in inputs] == list(range(1,18)) and
            len({r["step"] for r in inputs}) == 5 and
            all(abs(float(r["logical"])*120-int(r["step"])) < 1e-10 for r in inputs) and
            all(float(a["capture"]) < float(b["capture"]) for a,b in zip(inputs, inputs[1:])),
            "raw event ordering and logical steps")
    base.write_table(report/"inputs.csv", inputs)
    log = (batch/"Live/game.log").read_text(encoding="utf-8-sig")

    def collect(tag):
        rows = [dict(re.findall(r"(\w+)=([^\s]+)", line)) for line in log.splitlines()
                if "LogTemp: Display: Stream"+tag+" " in line]
        require(rows, tag)
        base.write_table(report/(tag.replace(" ", "-")+".csv"), rows)
        return rows

    budget, = collect("Budget")
    collect("Release")
    collect("Queue release")
    layers = collect("Layer")
    ready = {r["ticket"]: r for r in collect("Ready")}
    display = collect("Display")
    resources = collect("Resource")
    totals = collect("Totals")
    published = collect("Queue publish")
    cancelled = {r["ticket"] for r in collect("Queue cancel")}
    discarded = {r["ticket"] for r in collect("Queue discard")}
    require(cancelled <= discarded and not cancelled.intersection(ready), "stale publication")
    require(all(int(r[k]) <= int(budget["quota"]) for r in display for k in ("submitted","released"))
            and any(int(r["queued"]) > 0 for r in display), "per-frame quota")
    for ticket, row in ready.items():
        group = [r for r in layers if r["ticket"] == ticket]
        require(sorted(int(r["layer"]) for r in group) == list(range(9)) and
                sum(int(r["resident"]) for r in group) == int(row["bytes"]), ticket)
        require(int(row["worldBytes"]) <= int(budget["cpu"]) and
                int(row["graphics"]) <= int(budget["gpu"])*3//8, "residency")
    require(len(totals) == 6 and len(resources) == 4*len(totals), "resource samples")
    for sample in totals:
        group = [r for r in resources if r["safe"] == sample["safe"]]
        require(sorted(r["category"] for r in group) == list("0123"), "category")
        for k in ("cpu", "gpu"):
            require(int(sample[k]) == int(sample["residual"+k.title()])+sum(int(r[k]) for r in group),
                    "exclusive resource reconciliation")
    require(all(r["visible"] == r["bodies"] and float(r["view1"]) >= 1200 for r in published),
            "missing critical proxy")
    returns = [r for r in published if r["frames"] == "0" and r["labels"] == published[0]["labels"]]
    require(len(returns) == 5 and len({r["names"] for r in returns}) == 1 and
            len({ready[r["ticket"]]["bytes"] for r in returns}) == 1, "five stable returns")
    print("PASS per-layer totals, five returns, estimates, release and display quotas")


def collection(trial, batch, report):
    # Repeat in a fresh process with the stock UE GC stress control. The normal
    # run above retains its own pending-kill counts and process high water marks.
    report.mkdir(parents=True)
    require(base.check_build(trial, report, "Package") == read(batch/"stream-BuildInfo.json"),
            "experiment mismatch")
    log = base.run(trial, report/"Purge", ["--scene", pages.LAB, "--mode", "free", "--quick_start", "1",
                   "-ExecCmds=gc.CollectGarbageEveryFrame 1,Automation RunTests RidgeStreaming.Cycle;Quit",
                   "-TestExit=Automation Test Queue Empty", "-forcelogflush"])
    require('gc.CollectGarbageEveryFrame = "1"' in log and "StreamCycle PASS visits=5" in log and
            "Result={Success} Name={Cycle}" in log,
            "GC stress did not finish")
    rows = [dict(re.findall(r"(\w+)=(\d+)", line)) for line in log.splitlines()
            if "LogTemp: Display: StreamResource " in line]
    base.write_table(report/"purge.csv", rows)
    counts = [int(r["objects"]) for r in rows if r["category"] == "0"]
    require(len(counts) == 6 and max(counts) == min(counts), f"uncollected proxies {counts}")
    print("PASS GC after reentry", counts)


def faults(trial, batch, report):
    report.mkdir(parents=True)
    info = base.check_build(trial, report, "Package")
    require(info == read(batch/"stream-BuildInfo.json"), "experiment mismatch")
    maps = trial/"RidgeRide/Maps"
    index = pages.pb.PartitionIndex.FromString((maps/pages.INDEX).read_bytes())
    block = next(p.block for p in index.pages if p.shape_id == "Land")
    with (maps/pages.PAGES).open("rb", buffering=0) as source:
        pages.deny(source, block.offset, block.length)
        states = stream.trajectory(trial, report, "LateDetail", 60)
    log = (report/"LateDetail/game.log").read_text(encoding="utf-8-sig")
    require(re.search(fr"StreamQueue defer .*offset {block.offset} length {block.length} .*read", log)
            and states == base.read_table(batch/"Live/Saved/whole.csv"), "detail changed motion")
    dest = report/"Interrupted"
    perf_live.launch(trial, dest, 1, False, 120, interrupt=True, snapshot=True)
    result = perf_live.recover(dest)
    save(report/"interrupted.json", result)
    queue = result["partitions"]
    require(queue and any(r["event"] == "publish" for r in queue)
            and max(r["safe"] for r in queue) <= result["safe_step"], "queue recovery")
    require(info == base.check_build(trial, report, "after"), "modified trial")
    print("PASS optional denial and interrupted queue at", result["safe_step"])


def resume(trial, faults, report):
    """Repeat only the phase after durable publication, plus a continuous reference."""
    from test_snapshot import difference, DATA, END
    report.mkdir(parents=True)
    require(base.check_build(trial, report, "Package") == read(faults/"Package-BuildInfo.json"),
            "wrong experiment")
    source = faults/"Interrupted"
    cut = perf_live.recover(source)
    step = cut["safe_step"]
    for name, saved in (("resumed", source/cut["snapshot"]["path"]), ("continuous", None)):
        dest = report/name
        perf_live.launch(trial, dest, 1, False, 120, snapshot=True, resume=saved)
        log = (dest/"game.log").read_text(encoding="utf-8-sig")
        require(not re.search(r"Fatal error:|Ensure condition failed|LogTemp: Error:|Snapshot diagnostic failed", log)
                and re.findall(r"RidgeSnapshotStart step=(\d+)", log) == [str(step if saved else 0)]
                and log.count("RidgeReady scene=CollisionLab") == 1
                and (dest/"input-1.csv").read_text(encoding="ascii") == perf_live.RECOVERY, name)
        if saved:
            require(perf_live.sha(dest/"Saved/Temp/resume.pb") == cut["snapshot"]["sha256"], "wrong snapshot")
    old, new, full = source/DATA, report/"resumed"/DATA, report/"continuous"/DATA
    history = base.read_table(old/"steps.csv")[:step] + base.read_table(new/"steps.csv")
    diff = difference("region", base.read_table(full/"steps.csv"), history, 1, END)
    if diff:
        save(report/"difference.json", diff)
        raise ValueError(str(diff))
    for table, fields in (("input", "step seat sequence action value"), ("safe", "step seat x y z")):
        def rows(root):
            return [tuple(row[k] for k in fields.split()) for row in base.read_table(root/(table+".csv"))
                    if root != old or (row["step"] and int(row["step"]) <= step)]
        actual = rows(old) + rows(new)
        require(actual == rows(full), table)
        if table == "input":
            require(actual == [(r["step"], "1", str(i), r["action"], r["value"]) for i, r in
                               enumerate(base.read_table(report/"continuous/input-1.csv"), 1)], "input order")
        else:
            require([int(r[0]) for r in actual] == list(range(60, END+1, 60)), "missing checkpoint")
    print("PASS streamed snapshot", step, "of", END, "steps including events, contacts and inputs")


if __name__ == "__main__":
    op, *args = sys.argv[1:]
    {"audit": audit, "faults": faults, "collection": collection, "resume": resume}[op](*(Path(x).resolve() for x in args))
