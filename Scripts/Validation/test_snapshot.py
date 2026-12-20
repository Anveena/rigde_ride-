"""G17. Validate multi-seat checkpoints in fresh processes and the G13 interrupted route."""
import argparse
import csv
from itertools import zip_longest
import json
import math
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_world_baseline as base
import perf_live
from perf_archive import sha
from perf_matrix import cpu
from perf_rules import read, save
from perf_windows import Monitor, Reader
from test_world_baseline import read_table, require, write_table

TESTS = {"capture": ("Capture", "Bridges"), "restore": ("Restore",)}
CASES = {f"{kind}{n}": n for kind in ("air", "contact", "toss", "rewind") for n in (1, 2, 16)}
CASES.update(wrapped1=1, wait2=2)
DATA = "Saved/Reports/Tests/Snapshot"
END = 3000


def closed(dest):
    # The timeout monitor records its last sample *before* the Windows job is closed.
    # Verify termination separately, matching PID and birth time.
    roots = set(read(dest/"run.json")["game_tree"])
    reader = Reader()
    for _ in range(50):
        live = roots.intersection(p[0] for p in reader.snapshot()["processes"].values())
        if not live:
            break
        time.sleep(.1)
    save(dest/"closed.json", dict(survivors=sorted(live)))
    require(not live, f"remaining game processes {live}")


def automation(pkg, root, phase):
    dest = root/phase
    data = dest/DATA
    data.mkdir(parents=True)
    if phase == "restore":
        for name in ["capture.csv", *(key+".pb" for key in CASES)]:
            shutil.copyfile(root/"capture"/DATA/name, data/name)
    names = "+".join("RidgeSnapshot."+t for t in TESTS[phase])
    args = [str(pkg/"RidgeRide.exe"), "--scene", "CollisionLab", "--mode", "free",
            "--quick_start", "1", "--p1_rider", "Rider01", "--vehicle", "bike",
            "-RenderOffscreen", "-windowed", "-ResX=1600", "-ResY=900", "-unattended", "-nosound",
            "-NoSplash", "-NoP4", f"-UserDir={dest}", f"-abslog={dest/'game.log'}",
            "-ExecCmds=Automation RunTests "+names+";Quit", "-TestExit=Automation Test Queue Empty"]
    (dest/"command.txt").write_text(subprocess.list2cmdline(args), encoding="utf8")
    Monitor(dest)(args, cwd=pkg, timeout=180, creationflags=subprocess.CREATE_NO_WINDOW, check=True)
    closed(dest)


def stream_runs(pkg, root, seats):
    """Exercise actual sealed G16 streams in single and split-screen, including events after the checkpoint."""
    import test_input_replay as live
    record = root/"record"
    live.launch(pkg, record, seats, 0)
    closed(record)
    for seat in range(1, seats+1):
        shutil.copyfile(live.trace(record, seat)/"inputs.pb", root/f"seat{seat}.pb")
    for phase in ("stream", "continue"):
        dest = root/phase
        scratch = dest/"Saved/Temp"
        scratch.mkdir(parents=True)
        (scratch/"SnapshotProbe.enable").touch()
        opts = base.options(root, seats)
        opts[opts.index("--initial_speed")+1] = "25"
        opts[-1] = str(root/("seat{seat}.pb" if seats == 2 else "seat1.pb"))
        if phase == "continue":
            shutil.copyfile(root/"stream"/DATA/"safe-60.pb", scratch/"resume.pb")
        else:
            opts.append("-forcelogflush")
        args = [str(pkg/"RidgeRide.exe"), *opts, "-LogCmds=LogRideSnapshotProbe Verbose", "-seconds=5",
                "-RenderOffscreen", "-windowed", "-ResX=1600", "-ResY=900", "-unattended", "-nosound",
                "-NoSplash", "-NoP4", f"-UserDir={dest}", f"-abslog={dest/'game.log'}"]
        (dest/"command.txt").write_text(subprocess.list2cmdline(args), encoding="utf8")
        Monitor(dest)(args, cwd=pkg, timeout=90, creationflags=subprocess.CREATE_NO_WINDOW, check=True)
        closed(dest)


def streams(root, diffs, seats):
    import test_input_replay as live
    from Snapshot.ride_snapshot_pb2 import Snapshot
    source = root/"stream"/DATA
    checkpoint = source/"safe-60.pb"
    require(sha(checkpoint) == sha(root/"continue/Saved/Temp/resume.pb"), "different stream checkpoint")
    snapshot = Snapshot.FromString(checkpoint.read_bytes())
    frame = snapshot.frame
    require(snapshot.IsInitialized() and frame.version == 1 and frame.step == 60 and len(frame.riders) == seats,
            "unreadable G17 snapshot")
    for seat, rider in enumerate(frame.riders, 1):
        flow = live.read_pb(root/f"seat{seat}.pb")
        recorded = live.trace(root/"record", seat)
        live.validate_inputs(flow, read_table(recorded/"consumed.csv"), seat)
        require(rider.seat == seat and rider.replay_input and rider.next_sequence == 53 and
                rider.consumed_count == 12 and list(rider.pending) == list(flow.events[12:]) and
                not rider.state.motion.b_grounded, f"unexpected P{seat} input cursor or flight")
    suffix = root/"continue"/DATA
    diff = difference(f"G16-{seats}", read_table(source/"steps.csv")[60:480], read_table(suffix/"steps.csv")[:420], 61, 480)
    if diff:
        diffs.append(diff)
    require(len(read_table(suffix/"input.csv")) == 40*seats and len(read_table(source/"input.csv")) == 52*seats,
            "incorrect G16 delivery count")
    return dict(step=60, end=480, seats=seats, consumed=12*seats, pending=40*seats)


def collect(pkg, root):
    base.check_build(pkg, root, "Package")
    base.snapshot(root)
    for phase in TESTS:
        print("Automation", phase, flush=True)
        automation(pkg, root, phase)
    for seats in (1, 2):
        print("G16 replay", seats, flush=True)
        stream_runs(pkg, root/f"g16-{seats}", seats)
    for phase in ("interrupted", "continuous", "resumed"):
        print("G13", phase, flush=True)
        resume = None
        if phase == "resumed":
            dest = root/"interrupted"
            resume = dest/perf_live.recover(dest)["snapshot"]["path"]
        perf_live.launch(pkg, root/phase, 2, False, 120, interrupt=phase=="interrupted", snapshot=True, resume=resume)
        closed(root/phase)


def process(dest, start=0, seats=2):
    run = read(dest/"run.json")
    require(not read(dest/"closed.json")["survivors"], "game process still running")
    if dest.name == "interrupted":
        require("returncode" not in run and run["exit"]-run["launch"] >= 20, "missing controlled timeout")
    else:
        require(run["returncode"] == 0, f"exit {dest}")
    log = (dest/"game.log").read_text(encoding="utf-8-sig", errors="replace")
    require(not re.search(r"Fatal error:|Ensure condition failed|LogTemp: Error:|Result=\{Fail|"
                          r"Snapshot diagnostic failed|Failed to compile Material|Failed to find package", log), str(dest))
    if dest.name in TESTS:
        expected = sorted("RidgeSnapshot."+t for t in TESTS[dest.name])
        totals = re.findall(r"LogAutomationCommandLine: Display: Found (\d+) automation tests? based on", log)
        names = re.findall(r"LogAutomationCommandLine: Display: [ \t]*\t[ \t]*([^\r\n]+)", log)
        require(totals == [str(len(expected))] and sorted(names) == expected, f"discovery {totals}, {names}")
        found = re.findall(r"Result=\{Success\} Name=\{[^}]+\} Path=\{([^}]+)\}", log)
        require(sorted(found) == expected,
                f"missing or unexpected cases {dest.name}: {found}")
    elif dest.name in ("stream", "continue", "record"):
        if dest.name != "record":
            expected = 60 if dest.name == "continue" else 0
            require(log.count("RidgeReplay PB P") == seats and
                    re.findall(r"RidgeSnapshotStart step=(\d+)", log) == [str(expected)], "G16 start")
    else:
        require(re.findall(r"RidgeSnapshotStart step=(\d+)", log) == [str(start)] and
                log.count("RidgeReady scene=CollisionLab") == 2, f"invalid start {dest}")
        for seat in (1, 2):
            require((dest/f"input-{seat}.csv").read_text(encoding="ascii") == perf_live.RECOVERY,
                    f"input changed: {dest} P{seat}")
    return cpu(dest)


def difference(case, expected, actual, first, last):
    for row, (left, right) in enumerate(zip_longest(expected, actual), first):
        for field in ("step", "state", "events", "contacts"):
            a, b = (item.get(field) if item else None for item in (left, right))
            if not a or a != b or row > last or (field == "step" and a != str(row)):
                return dict(case=case, step=row, field=field, expected=a, actual=b)
    if len(expected) != last-first+1:
        return dict(case=case, step=first+len(expected), field="missing", expected=last, actual=None)


def group(data, key):
    by_case = {name: [] for name in CASES}
    for row in read_table(data/key):
        by_case[row["case"]].append(row)
    return by_case


def samples(root, out, diffs):
    source, target = (root/key/DATA for key in TESTS)
    capture = read_table(source/"capture.csv")
    restore = read_table(target/"restore.csv")
    for rows in (capture, restore):
        require(sorted(r["case"] for r in rows) == sorted(CASES), "missing or duplicate checkpoint")
    restored = {r["case"]: r for r in restore}
    reference, replay = group(source, "reference.csv"), group(target, "replay.csv")
    costs, peers = [], []
    for item in capture:
        key = item["case"]
        point, end = int(item["step"]), int(item["end"])
        result = restored[key]
        require(int(item["seats"]) == CASES[key] and point == int(result["step"]) and 0 < point < end, key)
        first = difference(key, reference[key], replay[key], point+1, end)
        if first:
            diffs.append(first)
        file = source/(key+".pb")
        require(file.stat().st_size == int(item["bytes"]) > 0 and sha(file) == sha(target/file.name), key)
        for elapsed in (item["capture_us"], result["restore_us"]):
            require(math.isfinite(float(elapsed)) and float(elapsed) > 0, f"invalid duration {key}")
        costs.append(dict(**item, restore_us=result["restore_us"], sha256=sha(file), compared=end-point))
        peers.extend(dict(seats=item["seats"], **row) for row in reference[key])
    write_table(out/"samples.csv", costs)
    write_table(out/"p08.csv", peers)
    return len(peers)


def recovery(root, out, diffs):
    data = perf_live.recover(root/"interrupted")
    save(out/"interrupted.json", data)
    step = data["safe_step"]
    require(sha(root/"resumed/Saved/Temp/resume.pb") == data["snapshot"]["sha256"], "wrong recovery file")
    interrupted, control, resumed = (root/key/DATA for key in ("interrupted", "continuous", "resumed"))
    expected = read_table(control/"steps.csv")
    for name, records, first, last in (
            ("prefix", read_table(interrupted/"steps.csv")[:step], 1, step),
            ("suffix", read_table(resumed/"steps.csv"), step+1, END)):
        diff = difference("G13-"+name, expected[first-1:last], records, first, last)
        if diff:
            diffs.append(diff)
    require(len(expected) == END, "unexpected continuous route length")
    for table, fields in (("input", "step seat sequence action value"), ("safe", "step seat x y z")):
        def read_rows(folder):
            return [tuple(row[key] for key in fields.split()) for row in read_table(folder/(table+".csv"))
                    if folder != interrupted or (row["step"] and int(row["step"]) <= step)]
        joined = read_rows(interrupted) + read_rows(resumed)
        require(joined == read_rows(control), f"interruption parity: {table}")
        if table == "input":
            require(joined == [(r["step"], str(s), str(i), r["action"], r["value"])
                               for i, r in enumerate(read_table(root/"continuous/input-1.csv"), 1)
                               for s in (1, 2)], "missing or duplicate input")
        else:
            require([(int(r[0]), int(r[1])) for r in joined] ==
                    [(i, s) for i in range(60, END+1, 60) for s in (1, 2)], "missing safe steps")
    return step


def judge(root, out):
    diffs, errors, launches = [], [], {}
    result = dict(build=read(root/"Package-BuildInfo.json")["Version"], errors=errors, cpu=launches)
    # Inject differences only in memory. Keep raw reference and replay immutable.
    baseline = [dict(step=str(i), state="a", events="b", contacts="c") for i in range(2, 6)]
    for key in ("step", "state", "events", "contacts"):
        broken = [dict(row) for row in baseline]
        broken[2][key] = "d"
        diff = difference("control", baseline, broken, 2, 5)
        require(diff and diff["field"] == key and diff["step"] == 4, "first difference control")
    require(difference("control", baseline, baseline[:-1], 2, 5)["step"] == 5, "missing suffix control")
    for key in (*TESTS, "interrupted", "continuous", "resumed"):
        try:
            start = perf_live.recover(root/"interrupted")["safe_step"] if key == "resumed" else 0
            launches[key] = process(root/key, start)
        except Exception as exc:
            errors.append(f"{key}: {exc!r}")
    try:
        result.update(cases=len(CASES), compared=samples(root, out, diffs))
    except Exception as exc:
        errors.append(f"checkpoints: {exc!r}")
    for seats in (1, 2):
        name = f"g16-{seats}"
        try:
            for key in ("record", "stream", "continue"):
                launches[f"{name}/{key}"] = process(root/name/key, seats=seats)
            result[name] = streams(root/name, diffs, seats)
        except Exception as exc:
            errors.append(f"{name}: {exc!r}")
    try:
        step = recovery(root, out, diffs)
        result.update(safe_step=step, suffix=END-step, end=END)
    except Exception as exc:
        errors.append(f"G13: {exc!r}")
    with (out/"first.csv").open("x", newline="", encoding="utf8") as f:
        writer = csv.DictWriter(f, fieldnames="case step field expected actual".split())
        writer.writeheader()
        writer.writerows(diffs)
    if diffs:
        errors.append(f"first differences in {len(diffs)} cases, see first.csv")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--package", type=Path)
    mode.add_argument("--from-raw", type=Path)
    args = parser.parse_args()
    out = args.out.resolve()
    out.mkdir(parents=True)
    shutil.copyfile(__file__, out/"test_snapshot.py")
    shutil.copyfile(perf_live.__file__, out/"perf_live.py")
    root = args.from_raw.resolve() if args.from_raw else out
    try:
        if args.package:
            collect(args.package.resolve(), root)
        result = judge(root, out)
    except Exception as exc:
        result = dict(errors=[repr(exc)])
    save(out/"result.json", result)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return int(bool(result["errors"]))


if __name__ == "__main__":
    sys.exit(main())
