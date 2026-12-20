"""G20: synchronous world query, page failure and pre/post collision parity."""
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_world_baseline as base
import test_world_partition as pages
from environment import require


def exercise(package, report):
    report.mkdir(parents=True)
    before = base.check_build(package, report, "base")
    pointer = pages.plain.CURRENT.read_bytes()
    rows = []

    def run(pkg, scene, seats, tests, label):
        names = ["RidgeRide.Spatial." + name for name in tests]
        options = f"--scene {scene} --quick_start {seats} --mode free".split()
        if label=="Missing":
            # A live rider needs an empty column while every page is locked.
            # The offline probe still queries the original bridge and empty point.
            options += ["--spawn_xyz", "250,-40,0"]
        log = base.run(pkg, report/label, options + [
            "-ExecCmds=Automation RunTests " + "+".join(names) + ";Quit",
            "-TestExit=Automation Test Queue Empty"])
        require(log.count(f"RidgeReady scene={scene}") >= seats, label)
        for name in names:
            matches = re.findall(r"Result=\{Success\}.*Path=\{" + re.escape(name) + r"\}", log)
            require(len(matches) == 1, name)
            rows.append(dict(run=label, scene=scene, seats=seats, test=name, result="Success"))
        base.write_table(report/"results.csv", rows)
        print("PASS", label, *tests, flush=True)
        return log

    lab = pages.LAB
    log = run(package, lab, 1, ["Query", "Camera"], "Solo")
    for reverse in (0, 1):
        queries = re.findall(fr"LogTemp: Display: SpatialQuery reverse={reverse} row=(\d+) case=(.+?) status=0 hits=(\d+)", log)
        require([int(x[0]) for x in queries] == list(range(75)), "Missing synthetic query")
        require(sum(int(x[2]) for x in queries) == log.count(f"LogTemp: Display: SpatialHit reverse={reverse} "), "Missing contact")
        require(f"Spatial queries reverse={reverse} exhaustivePairs=75 rejected=10" in log, "Missing negative")
    run(package, lab, 2, ["Camera"], "Split")
    run(package, "Alpes", 2, ["Mountain"], "Mountain")

    # Recompile the frozen components with a deliberately different input order.
    # The public data-only builder owns every change to the installed files.
    workspace = base.ROOT/"Saved/Temp/WorldData"/report.name
    workspace.mkdir(parents=True)
    pages.plain.fixture(workspace, pages.plain.PLAIN, lab, None, None)
    path = workspace/"Assets/Maps"/lab/"Partition.pb"
    src = pages.fixture.source()
    src.shapes.reverse()
    src.items.reverse()
    path.write_bytes(base.wire.serialize(src))
    trial, _ = pages.plain.publish(package, workspace, report, "Spatial")
    derived = base.check_build(trial, report, "trial")
    require(derived["BaseVersion"] == before["Version"], "Wrong executable")
    maps = trial/"RidgeRide/Maps"
    with (maps/pages.PAGES).open("rb", buffering=0) as stream:
        pages.deny(stream, 0, (maps/pages.PAGES).stat().st_size)
        run(trial, lab, 1, ["Unavailable"], "Missing")
    run(trial, lab, 1, ["Pages"], "Reload")
    require(base.check_build(package, report, "after") == before and
            pages.plain.CURRENT.read_bytes() == pointer, "Changed base or pointer")


def compare(reference, actual, report):
    report.mkdir(parents=True)
    old = base.read_table(reference/"samples.csv")
    new = base.read_table(actual/"samples.csv")
    require(len(old) == len(new) == 441, "Run test_object_lab with --object highShoulder")
    rows = []
    for i, (a, b) in enumerate(zip(old, new, strict=True)):
        require(a.keys() == b.keys(), "Schema changed")
        for key in a:
            if key != "step_us" and a[key] != b[key]:
                rows.append(dict(row=i, folder=a["folder"], case=a["case"], field=key,
                                 before=a[key], after=b[key]))
    if rows:
        base.write_table(report/"differences.csv", rows)
    require(not rows, f"{len(rows)} changed fields: {report}")
    (report/"parity.txt").write_text(f"{reference}\n{actual}\n441 rows, {len(old[0])-1} non-timing fields equal\n",
                                    encoding="utf8")
    print("PASS 441 samples, all non-timing fields identical")


def shoulders(reference, package, report):
    """Functional replay only. No frame budget or allocation stack sign-off."""
    import perf_shoulder as shoulder

    report.mkdir(parents=True)
    control = None
    rows = []
    for name, build in (("before", reference), ("after", package)):
        dest = report/name
        shoulder.collect(build, dest, None, True)
        for cap in shoulder.CAPS:
            sample = shoulder.load(dest/str(cap), cap, True)
            if control is None:
                control = sample
            shoulder.parity(control, sample, f"{name}-{cap}")
            states, steps, events, wheels, _, _ = sample
            counts = shoulder.counters(steps)
            rows.append(dict(build=build.name, cap=cap, states=len(states), events=len(events),
                             wheel_steps=len(wheels), supports=sum(int(s["support"]) for s in steps),
                             hot_malloc=counts["malloc"], hot_realloc=counts["realloc"]))
            base.write_table(report/"summary.csv", rows)
            require(not counts["malloc"] and not counts["realloc"], f"Hot allocation {name}-{cap}")
    print("PASS two packages, four caps, 480 steps including wheel contacts")


if __name__ == "__main__":
    commands = {"run": exercise, "compare": compare, "shoulders": shoulders}
    commands[sys.argv[1]](*(Path(x).resolve() for x in sys.argv[2:]))
