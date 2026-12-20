"""Additional PERF-05 probes for read-only requests, file recovery and INT-04."""
from pathlib import Path
import re
import sys
import threading
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_world_baseline as base
import test_world_partition as pages
from environment import require
from perf_windows import Monitor


def prepare(package, out, independent=False):
    out.mkdir(parents=True)
    before = base.check_build(package, out, "base")
    current = pages.plain.CURRENT.read_bytes()
    folder = base.ROOT/"Saved/Temp/WorldData"/out.name
    folder.mkdir(parents=True)
    pages.plain.fixture(folder, pages.plain.PLAIN, pages.LAB, None, None)
    data = pages.fixture.source()
    if independent:
        # Retain the full load. The normal 250 km/h braking windows share
        # every near page. Put an extra cold page in each opposing approach.
        x = {"FarBrush_0000": -32000., "FarBrush_0001": 58000.}
        for item in data.items:
            if item.id in x:
                item.position_cm[:] = (x.pop(item.id), 0., 0.)
        require(not x, "split fixture")
    source = base.wire.serialize(data)
    (out/"reference.pb").write_bytes(source)
    (folder/"Assets/Maps"/pages.LAB/"Partition.pb").write_bytes(source)
    trial, _ = pages.plain.publish(package, folder, out, "Stream")
    require(base.check_build(trial, out, "stream")["BaseVersion"] == before["Version"] and
            base.check_build(package, out, "after") == before and current == pages.plain.CURRENT.read_bytes(),
            "stream package changed")


def demands(package, out):
    out.mkdir(parents=True)
    before = base.check_build(package, out, "stream")
    maps = package/"RidgeRide/Maps"
    index = pages.pb.PartitionIndex.FromString((maps/pages.INDEX).read_bytes())
    # Remote terrain never needed by either seat. Keep the actual data locked
    # until the first camera request fails. The AI precursor is cancelled.
    block = next(p.block for p in index.pages if p.layer == pages.pb.SURFACE and
                 p.bounds.hi[0] > 3900000)
    rows = []
    for fail in (False, True):
        dest = out/("Recovery" if fail else "Disk")

        def launch(*args, **kwargs):
            if not fail:
                return Monitor(dest)(*args, **kwargs)
            ready = threading.Event()
            path = dest/"game.log"

            def release():
                while not ready.wait(.01):
                    if path.exists() and re.search(r"StreamQueue defer .*offset %d length %d " %
                                                  (block.offset, block.length),
                                                  path.read_text(encoding="utf-8-sig", errors="replace")):
                        stream.close()
                        (dest/"unlocked.txt").write_text(f"{block.offset} {block.length} {time.time()}")
                        return

            with (maps/pages.PAGES).open("rb", buffering=0) as stream:
                pages.deny(stream, block.offset, block.length)
                watch = threading.Thread(target=release)
                watch.start()
                try:
                    return Monitor(dest)(*args, **kwargs)
                finally:
                    ready.set()
                    watch.join()

        log = base.run(package, dest, ["--scene", pages.LAB, "--quick_start", "2", "--mode", "free",
            "-ExecCmds=Automation RunTests RidgeStreaming.Demand;Quit", "-forcelogflush",
            "-TestExit=Automation Test Queue Empty"], runner=launch)
        result = re.search(r"StreamDemand PASS (.*)", log)
        require(result and "Result={Success}" in log and (dest/"unlocked.txt").exists() == fail, str(dest))
        require(all(int(v) == 0 for v in re.findall(r"StreamQueue publish .*safe=[1-9]\d* .*frames=(\d+)", log)),
                "speculation stopped the session")
        rows.append(dict(mode=dest.name, **dict(re.findall(r"(\w+)=(\d+)", result[1]))))
    base.write_table(out/"demand.csv", rows)
    require(before == base.check_build(package, out, "after"), "changed package")
    print("PASS shared leases, delayed review, cancelled AI, real range unlock")


def travel(root, out):
    out.mkdir(parents=True)
    rows = []
    for case in ("CycleSingle", "CycleSplit"):
        data = root/case
        log = (data/"game.log").read_text(encoding="utf-8-sig")
        events = re.findall(r"StreamQueue (\w+) world=(\d+) safe=(\d+)(.*)", log)
        visits = [r for r in base.read_table(data/"Saved/Reports/Tests/Lifecycle/resources.csv")
                  if r["visit"] in ("A", "A2")]
        require(len(visits) == 44, case)
        for visit in visits:
            history = [(e, int(s), f) for e, w, s, f in events if w == visit["world"]]
            require(history and history[-1][0] == "close" and any(e == "publish" for e, _, _ in history),
                    str(visit))
            cancelled = [re.search(r"ticket=(\d+)", f)[1] for e, _, f in history if e == "cancel"]
            require(cancelled and not any(e == "publish" and re.search(r"ticket=(\d+)", f)[1] in cancelled
                                          for e, _, f in history), "stale ticket")
            rows.append(dict(case=case, loop=visit["loop"], world=visit["world"], safe=history[-1][1],
                             cancelled=cancelled[-1], **dict(re.findall(r"(peakWorld|peakGpu)=(\d+)", history[-1][2]))))
    base.write_table(out/"cancel.csv", rows)
    from perf_rules import read
    curve = []
    for case in ("CycleSingle", "CycleSplit"):
        data = root/case
        timing = read(data/"run.json")
        visits = base.read_table(data/"Saved/Reports/Tests/Lifecycle/resources.csv")
        require(len(visits) == 202 and timing["returncode"] == 0, case)
        for i in range(22):
            samples = visits[i*9:i*9+9]
            menu = samples[-1]
            require(menu["visit"] == "menu" and menu["loop"] == str(i+1), case+" visit order")
            row = dict(case=case, loop=i+1, warmup=int(i<2), process_s=timing["exit"]-timing["launch"])
            for field in ("rss", "commit", "vram", "heap", "objects", "actors", "components", "names", "mapBytes"):
                row["menu_"+field] = menu[field]
                row["peak_"+field] = max(int(r[field]) for r in samples)
            curve.append(row)
    base.write_table(out/"curve.csv", curve)
    print("PASS 88 active streams retired with pending work")


def live(package, out):
    """Wall-clock diagnostics on a normal swapchain. Never used to certify frame rate."""
    import perf_live
    import test_snapshot as snapshots
    from perf_rules import read, save

    def inputs(dest, seats):
        for seat in range(1, seats+1):
            (dest/f"input-{seat}.csv").write_text(perf_live.RECOVERY, encoding="ascii")
        args = base.options(dest, seats)
        args[args.index("--initial_speed")+1] = "250"
        args[args.index("--spawn_xyz")+1] = "0,0,3.6"
        return args

    out.mkdir(parents=True)
    before = base.check_build(package, out, "Package")
    rows, diffs, reference = [], [], {}
    for case, seats, high in (("single", 1, False), ("continuous", 2, False), ("single-shadow", 1, True),
                              ("split-shadow", 2, True), ("interrupted", 2, False), ("resumed", 2, False)):
        dest = out/case
        resume, start = None, 0
        if case == "resumed":
            cut = perf_live.recover(out/"interrupted")
            resume = out/"interrupted"/cut["snapshot"]["path"]
            start = cut["safe_step"]
        print(case, start, flush=True)
        perf_live.launch(package, dest, seats, high, 120, snapshot=True, interrupt=case=="interrupted",
                         resume=resume, fixture_options=inputs)
        snapshots.closed(dest)
        info = read(dest/"run.json")
        text = (dest/"game.log").read_text(encoding="utf-8-sig", errors="replace")
        require(not re.search(r"Fatal error:|Ensure condition failed|LogTemp: Error:|Snapshot diagnostic failed", text)
                and text.count("RidgeReady scene=CollisionLab") == seats and
                re.findall(r"RidgeSnapshotStart step=(\d+)", text) == [str(start)] and
                'r.SetRes = "3840x2160f"' in text and 'speed=250.00 km/h' in text, case)
        for key, value in perf_live.quality(high).items():
            require(f'{key} = "{value}"' in text, case+" "+key)
        if case == "interrupted":
            require("returncode" not in info and info["exit"]-info["launch"] >= 20, "timeout")
        else:
            require(info["returncode"] == 0, case)
        folder = dest/snapshots.DATA
        if case not in ("resumed", "interrupted"):
            actual = base.read_table(folder/"steps.csv")
            diff = snapshots.difference(case, reference.setdefault(seats, actual), actual, 1, snapshots.END)
            if diff:
                diffs.append(diff)
        origin = float(base.read_table(folder/"start.csv")[0]["origin"])
        first = base.read_table(folder/"safe.csv")[0]
        anchor = 0.
        if start:
            resumed, = re.findall(r"SnapshotResume step=(\d+) wall=([\d.]+) target=(\d+)", text)
            require(int(resumed[0]) == start and int(resumed[2]) <= start, "startup debt")
            anchor = float(resumed[1])
        span = float(first["time"])-origin-anchor
        require(int(first["step"]) == start+60 and span >= .5-1e-5, "catch-up "+case)
        waits = [(int(s),float(t)) for s,t in re.findall(r"StreamQueue publish .*? safe=(\d+) .*? wait=([\d.]+)", text)]
        require(waits and waits[0][0] == 0, "missing startup")
        active = [(s,t) for s,t in waits if s and t>0]
        rows.append(dict(case=case, seats=seats, shadow=4 if high else 3, start=start, first60_s=span,
                         wall_s=info["exit"]-info["launch"], startup_s=waits[0][1], waits=len(active),
                         wait_s=sum(t for _,t in active), worst_s=max((t for _,t in active), default=0)))
        base.write_table(out/"wall.csv", rows)
    restored = snapshots.recovery(out, out, diffs)
    if diffs:
        save(out/"difference.json", diffs)
        raise ValueError(str(diffs[0]))
    require(before == base.check_build(package, out, "after"), "live experiment changed")
    print("PASS 4K wall, two-seat recovery", restored, snapshots.END)


if __name__ == "__main__":
    {"live": live, "prepare": prepare, "split": lambda pkg, out: prepare(pkg, out, True), "demands": demands, "travel": travel}[sys.argv[1]](*(Path(v).resolve() for v in sys.argv[2:]))
