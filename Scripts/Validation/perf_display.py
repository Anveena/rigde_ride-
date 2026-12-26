"""P00-G28. Diagnose render-unit costs independently of the official timing suites."""
import argparse
from bisect import bisect_right
import math
from pathlib import Path
import shutil
import sys
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_world_baseline as base
from test_world_baseline import ROOT, digest, read_table, require, wire, write_table
from perf_matrix import cpu, G11
from perf_rules import read, save

CONTROL = ("Complete", "PhysicsOnly")
SINGLES = ("FirstBinding", "SecondBinding")
VISUAL = "CollisionLab.visuals.pb"
INPUT = G11 / "Pairs/input-1.csv"


GPU_FRAMES = 2048
GPU_OPTIONS = ["-csvGpuStats", f"-csvCaptureFrames={GPU_FRAMES}", "-csvCompression=0",
               "-csvNoProcessingThread", "-seconds=25"]


def options(root, gpu_csv, seats=1):
    # The normal diagnostic keeps its original timing and instrumentation.
    require(seats in (1, 2), "seats")
    return base.options(root, seats) + ["-LogCmds=LogRideBaseline Verbose",
        "-ExecCmds=Automation Now;RunTests RidgeRide.Performance.DisplayUnits",
        *(GPU_OPTIONS if gpu_csv else ["-seconds=5"])]


def isolate(stage, case):
    catalog = wire.read_catalog(stage, True)
    scene = next(s for s in catalog["scenes"] if s["id"] == "CollisionLab")
    require(scene["visuals"] == VISUAL, "unexpected binding path")
    path = stage / VISUAL
    views = wire.pb.VisualBindings.FromString(path.read_bytes())
    require(len(views.bindings) == 2 and len({b.mesh for b in views.bindings if b.mesh}) == 2, "two meshes required")
    if case in SINGLES:
        del views.bindings[1 - SINGLES.index(case)]
        path.write_bytes(wire.serialize(views))
    elif case == "PhysicsOnly":
        del scene["visuals"]
        catalog["files"].remove(VISUAL)
        path.unlink()
    else:
        require(case == "Complete", case)
    (stage / wire.CATALOG).write_bytes(wire.catalog_bytes(stage, catalog))
    require(wire.read_catalog(stage, True) == catalog, "invalid fixture")
    return {k:digest((stage/k).read_bytes()) for k in base.STREAMS if (stage/k).is_file()}


def capture(package, root, cases, *, gpu_csv=False, commands=(), seats=1):
    root.mkdir(parents=True)
    before = base.check_build(package, root, "before")
    for seat in range(1, seats+1):
        name = f"input-{seat}.csv"
        shutil.copyfile(INPUT.parent/name, root/name)
    with TemporaryDirectory(dir=ROOT/"Saved/Temp/Tests") as temp:
        target = Path(temp)/"Probe"
        files, _ = base.fixture("dense", package/"RidgeRide/Maps", Path(temp))
        for case in cases:
            print(case, flush=True)
            # Each run gets an independent copy, including the unmodified physics streams.
            install = target/case
            shutil.copytree(package, install, ignore=shutil.ignore_patterns("Saved", "Profile"))
            stage = install/"RidgeRide/Maps"
            for k, blob in files.items():
                (stage/k).write_bytes(blob)
            save(root/(case+".json"), isolate(stage, case))
            shutil.copyfile(stage/wire.CATALOG, root/(case+".pb"))
            # Let EndPlay save the regular step files. Automation Quit can bypass it.
            base.run(install, root/case, [*options(root, gpu_csv, seats), *commands])
    require(before == base.check_build(package, root, "after"), "package changed")


def sample(root, case, seats=1):
    dest = root/case
    raw = dest/"Saved/Reports/Tests/WorldData"
    log = (dest/"game.log").read_text(encoding="utf-8-sig")
    run = read(dest/"run.json")
    require(run["returncode"] == 0 and not run["survivors"] and not cpu(dest)["missing"], "process")
    require(log.count("Result={Success} Name={DisplayUnits}") == 1, "automation failed")
    states = read_table(raw/"states.csv")[:base.END*seats]
    steps = read_table(raw/"steps.csv")[:base.END]
    require(len(states) == base.END*seats and len(steps) == base.END, "missing steps")
    for i, state in enumerate(states):
        require(int(state["index"]) == int(state["step"]) == 1+i//seats and
                int(state["seat"]) == 1+i%seats, "state sequence")
    for i, row in enumerate(steps, 1):
        require(int(row["step"]) == i, "step sequence")
        require(int(row["cache_hits"]) + int(row["cache_misses"]) == int(row["support"]), "cache count")
        if i > base.WARMUP:
            require(int(row["malloc"]) == int(row["realloc"]) == 0, "hot allocation")
    signature = states, base.events(log, seats), [{k:v for k,v in r.items() if k != "us"} for r in steps]
    rows = read_table(dest/"Saved/display-units.csv")
    require(int(rows[0]["steps"]) < base.WARMUP and int(rows[-1]["steps"]) > base.END, "partial capture")
    for a,b in zip(rows, rows[1:]):
        require(int(a["steps"]) <= int(b["steps"]) and float(a["time_ms"]) < float(b["time_ms"]), "unit ordering")
    window = [b for a,b in zip(rows, rows[1:]) if base.WARMUP <= int(a["steps"]) and int(b["steps"]) <= base.END]
    require(window, "empty window")
    # The engine sample follows EndDraw. Keep every gap in the acceptance
    # window, including duplicate step indices. GPU readings may be pipelined.
    draws = read_table(raw/"frames.csv")
    times = [float(f["draw_ms"]) for f in draws]
    require(all(a < b for a,b in zip(times, times[1:])), "draw order")
    indices = [bisect_right(times, float(r["time_ms"])) - 1 for r in window]
    expected = [i for i in range(1, len(draws))
                if base.WARMUP <= int(draws[i-1]["steps"]) and int(draws[i]["steps"]) <= base.END]
    require(indices == expected, "unmatched draw")
    joined = []
    for i, r in zip(indices, window):
        step = int(draws[i]["steps"])
        require(step == int(r["steps"]), "step mismatch")
        entry = dict(case=case, draw=i, x_cm=states[(step-1)*seats]["x_cm"],
                     interval_ms=times[i]-times[i-1], **r)
        joined.append(entry)
    load, = read_table(raw/"load.csv")
    require(int(load["actors"]) == (2 if case == "Complete" else 0 if case == "PhysicsOnly" else 1), "mesh groups")
    item = dict(case=case, n=len(window), visuals=int(load["visuals"]))
    for k in ("flushes","sync_loads","queued"):
        item[k] = sum(int(r[k]) for r in window)
    for k in ("delta_ms","game_ms","render_ms","rhi_ms","gpu_ms","idle_ms"):
        values = [float(r[k]) for r in window]
        require(all(math.isfinite(x) and x >= 0 for x in values), "bad unit sample")
        for stat,v in base.distribution(values).items():
            if stat != "n":
                item[k+"_"+stat] = v
    item["draw_p95_ms"] = base.distribution([r["interval_ms"] for r in joined])["p95"]
    item["gpu_nonzero"] = sum(float(r["gpu_ms"]) > 0 for r in joined)
    return item, signature, joined


def audit(package, controls, singles, output):
    result, intervals = [], []
    manifest = read(package/"BuildInfo.json")
    for root in (controls, singles):
        require(read(root/"before-BuildInfo.json") == manifest == read(root/"after-BuildInfo.json"), "version")
        require((root/"input-1.csv").read_bytes() == INPUT.read_bytes(), "replay changed")
    with TemporaryDirectory(dir=ROOT/"Saved/Temp/Tests") as temp:
        stage = Path(temp)/"Maps"
        shutil.copytree(package/"RidgeRide/Maps", stage)
        files, _ = base.fixture("dense", stage, Path(temp))
        for case in CONTROL + SINGLES:
            root = controls if case in CONTROL else singles
            for k, blob in files.items():
                (stage/k).write_bytes(blob)
            require(read(root/(case+".json")) == isolate(stage, case), "unexpected payload")
            require((root/(case+".pb")).read_bytes() == (stage/wire.CATALOG).read_bytes(), "catalog")
            row, sig, joined = sample(root, case)
            intervals.extend(joined)
            if case == "Complete":
                anchor = sig
            require(sig == anchor, "states, events or counters changed")
            result.append(row)
    require(result[0]["visuals"] == result[2]["visuals"] + result[3]["visuals"] == 10000
            and not result[1]["visuals"], "instance coverage")
    output.mkdir(parents=True)
    write_table(output/"units.csv", result)
    write_table(output/"intervals.csv", intervals)
    print("PASS four diagnostic windows, identical replay states, events and counters")
    return intervals


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("package", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--controls", type=Path, help="Existing paired Complete and PhysicsOnly diagnostic")
    parser.add_argument("--singles", type=Path, help="Existing two single-binding captures for offline audit")
    args = parser.parse_args()
    if args.output.exists() or (args.singles and not args.controls):
        parser.error("Use a fresh output path. Offline audit needs both input directories.")
    pkg = args.package.resolve()
    controls = args.controls or args.output/"Controls"
    singles = args.singles or args.output/"Singles"
    if not args.controls:
        capture(pkg, controls.resolve(), CONTROL)
    if not args.singles:
        capture(pkg, singles.resolve(), SINGLES)
    audit(pkg, controls, singles, args.output/"Audit")

