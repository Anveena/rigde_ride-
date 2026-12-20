"""P00-G21 packaged single-seat streaming, full-reference comparison and faults."""
from pathlib import Path
import re
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_world_partition as pages
import test_world_baseline as base
from perf_windows import Monitor
from perf_live import partition_queue
from environment import require


def automated(package, dest, scene, *names):
    args = ["--scene", scene, "--mode", "free", "--quick_start", "1",
            "-ExecCmds=Automation RunTests " + "+".join(names) + ";Quit",
            "-TestExit=Automation Test Queue Empty", "-forcelogflush"]
    log = base.run(package, dest, args)
    for name in names:
        require(len(re.findall(r"Result=\{Success\}.*Path=\{" + re.escape(name) + r"\}", log)) == 1, name)
    print("PASS", *names, flush=True)
    return log


def rejected(trial, dest, corrupt=False, budget=False):
    dest.mkdir()
    maps = trial/"RidgeRide/Maps"
    args = [str(trial/"RidgeRide.exe"), "--scene", pages.LAB, "--quick_start", "1",
            "-unattended", "-nullrhi", "-nosound", "-forcelogflush", "-seconds=20",
            f"-abslog={dest/'game.log'}", f"-UserDir={dest}"]
    (dest/"command.txt").write_text(subprocess.list2cmdline(args), encoding="utf8")
    with (maps/pages.PAGES).open("r+b" if corrupt else "rb", buffering=0) as stream:
        if corrupt:
            directory = pages.pb.PartitionIndex.FromString((maps/pages.INDEX).read_bytes())
            page = next(p for p in directory.pages if p.shape_id=="overpassDeck")
            stream.seek(page.block.offset)
            value = stream.read(1)[0]
            stream.seek(page.block.offset)
            stream.write(bytes([value ^ 1]))
            # UE opens a read-only handle denying concurrent writers on Windows.
            stream.close()
            (dest/"fault.txt").write_text(f"overpassDeck {page.block.offset} {value} {value ^ 1}\n")
        elif not budget:
            pages.deny(stream, 0, (maps/pages.PAGES).stat().st_size)
        result = Monitor(dest)(args, cwd=trial, timeout=60, creationflags=subprocess.CREATE_NO_WINDOW)
    log = (dest/"game.log").read_text(encoding="utf-8-sig")
    require(result.returncode in (0, 3) and "RequestExitWithStatus(0, 3," in log and
            re.search(r"StreamQueue failed world=\d+ safe=0 .*" + ("budget" if budget else r"page \d+ .*read"), log) and
            (not corrupt or f"offset {page.block.offset} length {page.block.length} budget/read/crc32" in log) and
            not re.search(r"Fatal error:|Ensure condition failed|RidgeReady|StreamQueue publish", log), str(dest))
    print("PASS required page rejected before step one", dest.name, flush=True)


def pressure(package, report, workspace, path):
    # Same single page and definition, over 400 MiB of expanded road panels.
    # Every instance overlaps even the minimum footprint at the spawn.
    src = pages.fixture.source()
    for i in range(56):
        key = f"Stack_{i}"
        src.items.add(id=key, stable_id=pages.capacity.stable(key), definition_id="LongRoad",
                      position_cm=[0, 0, i*10], yaw_deg=0)
    path.write_bytes(base.wire.serialize(src))
    trial, _ = pages.plain.publish(package, workspace, report, "Pressure")
    rejected(trial, report/"Budget", budget=True)


def trajectory(trial, report, label, fps):
    dest = report/label
    opts = ["--scene", pages.LAB, "--quick_start", "1", "--mode", "free",
            "--spawn_xyz", "0,15.5,0", "--initial_speed", "95", "--fps_limit", str(fps),
            "-LogCmds=LogRideBaseline Verbose", "-seconds=8", "-forcelogflush"]
    log = base.run(trial, dest, opts)
    path = dest/"Saved/Reports/Tests/WorldData"
    steps = base.read_table(path/"steps.csv")[:480]
    states = base.read_table(path/"states.csv")[:480]
    require(len(states) == len(steps) == 480 and
            base.read_table(path/"load.csv")[0]["hook"] == "1", str(dest))
    require(all(int(row["step"]) == i+1 and (i < 120 or row["malloc"] == row["realloc"] == "0")
                for i, row in enumerate(steps)), f"hot step {dest}")
    queue = partition_queue(log, 480)
    require(sum(r["event"] == "publish" for r in queue) >= 2 and
            any(r["event"] == "release" for r in queue), f"no region crossing {dest}")
    require(all(r["safe"] <= 120 for r in partition_queue(log, 120)), "unsafe interrupted tail")
    base.write_table(dest/"queue.csv", [dict(event=r["event"], world=r["world"], safe=r["safe"],
                                             ticket=r["ticket"], fields=str(r["fields"])) for r in queue])
    print("PASS", label, "steps", len(states), "last", states[-1], flush=True)
    return states


def exercise(package, report):
    report.mkdir(parents=True)
    pointer = pages.plain.CURRENT.read_bytes()
    before = base.check_build(package, report, "base")
    workspace = base.ROOT/"Saved/Temp/WorldData"/report.name
    workspace.mkdir(parents=True)
    pages.plain.fixture(workspace, pages.plain.PLAIN, pages.LAB, None, None)
    path = workspace/"Assets/Maps"/pages.LAB/"Partition.pb"
    src = pages.fixture.source()
    path.write_bytes(base.wire.serialize(src))
    trial, _ = pages.plain.publish(package, workspace, report, "Stream")
    installed = base.check_build(trial, report, "stream")
    require(installed["BaseVersion"] == before["Version"], "Experiment mismatch")
    live = automated(trial, report/"Live", pages.LAB, "RidgeStreaming.Assembly", "RidgeStreaming.Cycle")
    require("StreamExplore unique=2048 names=0" in live and "StreamParity steps=12 pairs=40" in live and
            "StreamCycle PASS" in live, "lifecycle checks")
    rows = []
    for line in live.splitlines():
        if "LogTemp: Display: StreamAssembly case=" in line:
            rows.append(dict(re.findall(r"(\w+)=([\w.]+)", line)))
    base.write_table(report/"assembly.csv", rows)
    commit = automated(package, report/"Commit", "RideLab", "RidgeStreaming.Commit", "RidgeRide.Stream.Display")
    require("RidgeStreamingCommit compared=1000 waits=5 rejected=15 consumed=17" in commit, "commit")
    rejected(trial, report/"Denied")
    with pages.plain.negative_copy(trial, workspace) as copy:
        rejected(copy, report/"Corrupt", True)
    reference = base.read_table(report/"Live/Saved/whole.csv")
    for fps in (30, 60, 144, 0):
        states = trajectory(trial, report, "Ride"+str(fps), fps)
        require(reference == states, f"changed motion at {fps}")
    # Keep all local components and remove only the 2,048 distant instances.
    # The smaller directory and name pages may change, not the installed index.
    kept = [p for p in src.items if not p.id.startswith("FarBrush_")]
    del src.items[:]
    src.items.extend(kept)
    path.write_bytes(base.wire.serialize(src))
    small, _ = pages.plain.publish(package, workspace, report, "Small")
    require(trajectory(small, report, "SmallRide", 60) == reference, "far load changed motion")
    def local_load(label):
        log = (report/label/"game.log").read_text(encoding="utf-8-sig")
        return re.findall(r"StreamQueue publish .*?labels=(\d+) bodies=(\d+) visible=(\d+)", log)[0]
    require(local_load("SmallRide") == local_load("Ride60"), "expanded far region")
    pressure(package, report, workspace, path)
    require(base.check_build(trial, report, "stream-after") == installed, "stream changed")
    require(base.check_build(package, report, "after") == before and
            pages.plain.CURRENT.read_bytes() == pointer, "base or pointer changed")
    print("PASS streaming", before["Version"])


if __name__ == "__main__":
    exercise(*(Path(p).resolve() for p in sys.argv[1:]))
