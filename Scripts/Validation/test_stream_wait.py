"""G22 split-seat transaction, input remapping and six independent restore points."""
from pathlib import Path
import math
import re
import shutil
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_world_baseline as base
from environment import require
from perf_windows import Monitor

DATA = "Saved/Reports/Tests/StreamWait"
STEPS = (2, 32, 120, 963, 975, 981)
DELAYS = (.004, .5, 1.5) * 2


def launch(pkg, root, case):
    dest = root/case
    name = "RidgeStreaming.Dual" + case

    def invoke(*args, **kwargs):
        if case == "Restore":
            folder = dest/DATA
            folder.mkdir(parents=True)
            for step in STEPS:
                src = root/"Capture"/DATA/f"safe-{step-1}.pb"
                shutil.copyfile(src, folder/src.name)
        return Monitor(dest)(*args, **kwargs)

    args = ["--scene", "CollisionLab", "--quick_start", "2", "--mode", "free", "--vehicle", "bike",
            "-ExecCmds=Automation RunTests " + name + ";Quit",
            "-TestExit=Automation Test Queue Empty", "-forcelogflush"]
    log = base.run(pkg, dest, args, runner=invoke)
    require(len(re.findall(r"Result=\{Success\}.*Path=\{" + re.escape(name) + r"\}", log)) == 1 and
            log.count("RidgeReady scene=CollisionLab") == 2, name)
    print("PASS", name, flush=True)


def checkpoints(root, out):
    out.mkdir(parents=True)
    a, b = root/"Capture"/DATA, root/"Restore"/DATA
    waits = base.read_table(a/"waits.csv")
    require([int(r["step"]) for r in waits] == list(STEPS), "missing wait")
    for step, delay, row in zip(STEPS, DELAYS, waits, strict=True):
        file = f"safe-{step-1}.pb"
        require((a/file).stat().st_size == int(row["snapshot_bytes"]) > 0 and
                (a/file).read_bytes() == (b/file).read_bytes(), file)
        require(int(row["rejected"]) == 3 and row["backlog"] == "0" and
                math.isclose(float(row["end"])-float(row["begin"]), delay, abs_tol=1e-12) and
                float(row["logical"]) == step*(1/120), row)
    reference = base.read_table(a/"reference.csv")
    inputs = base.read_table(a/"inputs.csv")
    require([int(r["step"]) for r in reference] == list(range(1, 1081)) and
            all(int(reference[i-1]["interactions"]) == 1 for i in (2, 32)), "control or toss events")
    for label, expected, result in (("trial", reference, a/"actual.csv"), ("replay", reference, b/"replay.csv"),
                                    ("inputs", inputs, b/"restored_inputs.csv")):
        actual = base.read_table(result)
        require(len(expected) == len(actual), f"{label} row count")
        for x, y in zip(expected, actual, strict=True):
            if x != y:
                base.write_table(out/"first.csv", [dict(side="expected", **x), dict(side=label, **y)])
                raise ValueError(f"{label} step {x['step']} differed")
    require(len(inputs) == 64, "incomplete edge stream")
    for seat, extras in ((1, (2, 981)), (2, (963, 975))):
        events = [row for row in inputs if int(row["seat"]) == seat]
        require([int(e["sequence"]) for e in events] == list(range(1, 33)), f"P{seat} sequence")
        for step in STEPS:
            due = [e for e in events if int(e["step"]) == step]
            require(len(due) == 5+int(step in extras) and
                    [float(e["value"]) for e in due[:5]] == [1, 0, 0, 1, 0] and
                    all(float(e["logical"]) == step*(1/120) for e in due) and
                    all(float(x["capture"]) < float(y["capture"]) for x, y in zip(due, due[1:])), f"P{seat} {step}")

def audit(root, out):
    checkpoints(root, out)
    checkpoints(root/"Partition", out/"Partition")
    log = (root/"Live/game.log").read_text(encoding="utf-8-sig")
    live = [dict(re.findall(r"(\w+)=([\d.]+)", s)) for s in log.splitlines() if "LogTemp: Display: StreamDualLive case=" in s]
    require(len(live) == 6, "incomplete live waits")
    base.write_table(out/"live.csv", live)
    for i, row in enumerate(live):
        require(int(row["case"]) == i and int(row["seats"]) == 1+int(i >= 3) and
                float(row["delay"]) == DELAYS[i] and float(row["wall"]) >= DELAYS[i] and
                int(row["safe"])+1 == int(row["committed"]) and int(row["bytes"]) > 0 and
                int(row["rejected"]) == int(i < 3) and int(row["discarded"]) >= int(i >= 3), row)
    print("PASS per scene 1080 dual steps, 64 edges, 18 rejected trials, 6 checkpoints plus 6 live waits")


def run(pkg, trial, root):
    root.mkdir(parents=True)
    info = base.check_build(pkg, root, "base")
    derived = base.check_build(trial, root, "trial")
    require(derived["BaseVersion"] == info["Version"], "stream trial base mismatch")
    launch(pkg, root, "Capture")
    launch(pkg, root, "Restore")
    launch(trial, root/"Partition", "Capture")
    launch(trial, root/"Partition", "Restore")
    launch(trial, root, "Live")
    audit(root, root/"Audit")


if __name__ == "__main__":
    {"run": run, "audit": audit}[sys.argv[1]](*(Path(x).resolve() for x in sys.argv[2:]))
