"""P00-G16. Record the real local input path, replay in fresh processes and reject corrupt streams."""
import argparse
from copy import deepcopy
import csv
import json
import math
from pathlib import Path
import re
import shutil
import struct
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_world_baseline import check_build, read_table, require, write_table
from perf_windows import Monitor
from Input.ride_pb2 import Recording

END = 480
RATES = (0, 30, 60, 144)
NEGATIVES = (
    "version", "build", "content", "initial", "seat", "session", "count", "truncated", "missing_tail",
    "zero_sequence", "duplicate", "equal_time_order", "logical_order", "step_order", "zero_step",
    "early_step", "negative_time", "nan_time", "negative_capture", "infinite_capture", "action",
    "infinite_value", "nan_value", "invalid_axis", "nonbinary", "wrong_speed", "p2_initial",
)


def get_text(path):
    return path.read_text(encoding="utf-8-sig")


def reports(dest):
    return dest / "Saved/Reports/Tests"


def trace(dest, seat):
    files = list((reports(dest) / "Ride").glob(f"*-P{seat}-*"))
    require(len(files) == 1, f"trace P{seat} in {dest}: {files}")
    return files[0]


def launch(pkg, dest, seats, cap, replay=None, negative=""):
    dest.mkdir(parents=True)
    args = [str(pkg / "RidgeRide.exe"), "--scene", "CollisionLab", "--mode", "free", "--quick_start",
            str(seats), "--p1_rider", "Rider01", "--vehicle", "bike", "--initial_speed",
            "26" if negative == "wrong_speed" else "25", "--spawn_xyz", "0,0,0", "--spawn_yaw", "0",
            "--enable_debug_hud", "1", "--fps_limit", str(cap), "-unattended", "-nosound", "-nosplash",
            f"-UserDir={dest}", f"-abslog={dest/'game.log'}"]
    if seats == 2:
        args.extend(["--p2_rider", "Rider01"])
    if replay:
        args.extend(["--replay", str(replay)])
    else:
        args.extend(["--record", "1"])
    if negative:
        args.extend(["-nullrhi", "-forcelogflush", "-seconds=5"])
    else:
        marker = dest / "Saved/Temp/RideInputFixture.enable"
        marker.parent.mkdir(parents=True)
        marker.touch(exist_ok=False)
        args.extend(["-LogCmds=LogRideInputFixture Verbose,LogRideBaseline Verbose", "-seconds=5",
                     "-RenderOffscreen", "-windowed", "-ResX=1600", "-ResY=900"])
    (dest / "command.txt").write_text(subprocess.list2cmdline(args), encoding="utf8")
    Monitor(dest)(args, cwd=pkg, timeout=90, creationflags=subprocess.CREATE_NO_WINDOW)


def read_pb(file):
    rec = Recording.FromString(file.read_bytes())
    require(rec.IsInitialized(), f"incomplete protobuf {rec.FindInitializationErrors()} in {file}")
    return rec


def mutate(baseline, name, other):
    rec = deepcopy(baseline)
    h, e = rec.header, rec.events
    if name == "p2_initial":
        name = "initial"
    if name in ("build", "content", "initial"):
        value = getattr(h, name)
        setattr(h, name, ("0" if value[0] != "0" else "1") + value[1:])
    elif name == "session":
        h.session = other
    elif name == "seat":
        h.seat = 2
    elif name == "version":
        h.version += 1
    elif name == "count":
        rec.count += 1
    elif name in ("truncated", "missing_tail"):
        return rec.SerializeToString()[:(-1 if name == "truncated" else -9)]
    elif name == "zero_sequence":
        e[0].sequence = 0
    elif name == "duplicate":
        e[3].sequence = e[2].sequence
    elif name in ("equal_time_order", "logical_order", "step_order"):
        a, b = {"equal_time_order": (3, 4), "logical_order": (0, 1), "step_order": (6, 10)}[name]
        saved = deepcopy(e[a])
        e[a].CopyFrom(e[b])
        e[b].CopyFrom(saved)
    elif name == "zero_step":
        e[0].consumed_step = 0
    elif name == "early_step":
        e[11].consumed_step = 15
    elif name in ("negative_time", "nan_time"):
        e[0].logical = -1. if name == "negative_time" else math.nan
    elif name in ("negative_capture", "infinite_capture"):
        e[0].captured = -1. if name == "negative_capture" else math.inf
    elif name == "action":
        e[0].action = 0xffff
    elif name in ("infinite_value", "nan_value", "invalid_axis"):
        e[1].value = {"infinite_value": math.inf, "nan_value": math.nan, "invalid_axis": 1.125}[name]
    elif name == "nonbinary":
        e[4].value = .5
    elif name != "wrong_speed":
        raise ValueError(name)
    return rec.SerializeToString(deterministic=True)


def collect(pkg, raw):
    check_build(pkg, raw, "Package")
    for seats in (1, 2):
        root = raw / f"local{seats}"
        print("Recording", seats, flush=True)
        launch(pkg, root / "record", seats, 0)
        for seat in range(1, seats + 1):
            shutil.copyfile(trace(root/"record", seat) / "inputs.pb", root / f"seat{seat}.pb")
        for fps in RATES:
            print("Replaying", seats, fps, flush=True)
            launch(pkg, root / f"fps{fps}", seats, fps, root / "seat{seat}.pb")
    legacy = raw / "legacy.csv"
    legacy.write_text("step,action,value\n1,14,1\n1,14,0\n", encoding="ascii")
    for fps in RATES:
        print("Legacy CSV", fps, flush=True)
        launch(pkg, raw / f"legacy{fps}", 1, fps, legacy)
    for name in NEGATIVES:
        print("Reject", name, flush=True)
        dest = raw / "reject" / name
        src = raw / ("local2" if name in ("session", "p2_initial") else "local1")
        seat = 2 if name in ("session", "p2_initial") else 1
        data = mutate(read_pb(src / f"seat{seat}.pb"), name, read_pb(raw/"local1/seat1.pb").header.session)
        case = dest / "input"
        case.mkdir(parents=True)
        (case / f"seat{seat}.pb").write_bytes(data)
        if seat == 2:
            shutil.copyfile(src / "seat1.pb", case / "seat1.pb")
        launch(pkg, dest / "run", seat, 0, case / "seat{seat}.pb", name)


def log_result(dest):
    code = json.loads(get_text(dest / "run.json"))["returncode"]
    log = get_text(dest / "game.log")
    require(not re.search(r"Ensure condition failed|Fatal error:|Unhandled Exception", log), "abnormal exit")
    return code, log


def rejection(raw, name):
    dest = raw / "reject" / name
    code, log = log_result(dest / "run")
    late = name in ("initial", "wrong_speed", "p2_initial")
    expected, marker = (5, "Invalid replay") if late else (2, "LogTemp: Error: RidgeLaunch:")
    require(code in (0, expected) and marker in log and "Invalid replay" in log and f"RequestExitWithStatus(0, {expected}," in log
            and "RidgeReady scene=" not in log and (late or "RidgeReplay PB P" not in log)
            and set(re.findall(r"RequestExitWithStatus\(0, (\d+),", log)) == {str(expected)},
            f"{name} status={code}, expected {expected}")
    seats = 2 if name in ("session", "p2_initial") else 1
    for seat in range(1, seats + 1):
        src = raw / f"local{seats}/seat{seat}.pb"
        expected_data = (src.read_bytes() if seat != seats else
                         mutate(read_pb(src), name, read_pb(raw / "local1/seat1.pb").header.session))
        require((dest / f"input/seat{seat}.pb").read_bytes() == expected_data, f"fixture {name} P{seat}")
    return expected


def validate_inputs(rec, consumed, seat):
    h = rec.header
    require(h.version == 1 and h.seat == seat and all((h.build, h.content, h.initial, h.session)), "header")
    require(rec.count == len(rec.events) == len(consumed) == 52, "event count")
    events = rec.events
    order = [1, 2, 3, 4, 5, 6, 51, 52, 8, 9, 10, 7, *range(11, 51)]
    steps = [1]*6 + [9]*2 + [15]*3 + [16] + list(range(121, 481, 9))
    pedal, jump = (6, 14) if seat == 1 else (19, 16)
    actions = [30, 0, 30 if seat == 1 else 0, pedal, jump, jump] + [pedal] * 46
    for i, (e, row) in enumerate(zip(events, consumed, strict=True)):
        require((e.sequence, e.consumed_step, e.action) == (order[i], steps[i], actions[i]), f"order at event {i+1}")
        require((e.consumed_step, e.sequence, e.captured, e.logical, e.action, struct.pack("f", e.value)) ==
                (int(row["step"]), int(row["sequence"]), float(row["capture"]), float(row["time"]),
                 int(row["action"]), struct.pack("f", float(row["value"]))), f"protobuf row {i+1}")
        require(math.isfinite(float(row["commit"])) and e.captured == e.logical, f"clock at event {i+1}")
        require(float(row["held"]) == (events[5].logical - events[4].logical if i == 5 else -1.), f"release {i+1}")
    require(events[3].logical == events[4].logical and abs(events[4].logical - .001) < 1e-15 and
            abs(events[5].logical - .007) < 1e-15 and abs(float(consumed[5]["held"]) - .006) < 1e-15, "1/7 ms")
    require(events[8].logical < events[9].logical == events[10].logical == .125 < events[11].logical, "step edge")
    require(events[6].logical < events[7].logical < 3/120, "late event")
    require((-.33 < events[1].value < -.32) if seat == 1 else (.499 < events[1].value < .501), "axis")
    down = 1. if seat == 1 else .6875
    require([e.value for e in events[3:]] == [down, 1., 0.] + [0., down] * 23, "pedal/jump values")


def tables(dest, seats, cap):
    code, log = log_result(dest)
    require(code == 0 and "LogTemp: Error:" not in log and "Creating D3D12 RHI" in log, f"launch {code}")
    require(log.count("RidgeReady scene=CollisionLab") == seats and f" fps={cap} " in log, "launch settings")
    recorded = dest.name == "record"
    require(log.count("RidgeInputFixture injected") == int(recorded), "unexpected injection count")
    require(log.count("RidgeRecord P" if recorded else "RidgeReplay PB P") == seats, "per-seat traces")
    if recorded:
        require(f"RidgeInputFixture injected seats={seats} events_per_seat=52" in log, "fixture mismatch")
    world = reports(dest) / "WorldData"
    require(int(read_table(world / "frames.csv")[-1]["steps"]) >= END, "frame coverage")
    result = {}
    for seat in range(1, seats + 1):
        folder = trace(dest, seat)
        result[f"P{seat}/consumed"] = [
            {k:v for k,v in row.items() if k != "commit"} for row in read_table(folder / "consumed.csv")]
        result[f"P{seat}/detail"] = read_table(folder / "detail.csv")[:END]
    result["states"] = read_table(world / "states.csv")[:END*seats]
    result["queries"] = [
        {k:v for k,v in row.items() if k not in ("us", "malloc", "realloc", "free")}
        for row in read_table(world / "steps.csv")[:END]]
    return result


def inspect(dest, seats, data):
    states, queries = data["states"], data["queries"]
    require([int(row["step"]) for row in queries] == list(range(1, END+1)), "missing fixed steps")
    require(len(states) == END*seats and all(
        int(s["index"]) == int(s["step"]) == i//seats+1 and int(s["seat"]) == i%seats+1
        and all(math.isfinite(float(v)) for v in s.values()) for i,s in enumerate(states)), "state coverage")
    sessions, result = set(), []
    for seat in range(1, seats+1):
        folder = trace(dest, seat)
        source = dest.parent / f"seat{seat}.pb"
        if dest.name == "record":
            require(source.read_bytes() == (folder / "inputs.pb").read_bytes(), "input copy changed")
        rec = read_pb(source)
        sessions.add(rec.header.session)
        consumed = read_table(folder / "consumed.csv")
        validate_inputs(rec, consumed, seat)
        rows = data[f"P{seat}/detail"]
        require([int(s["step"]) for s in rows] == list(range(1, END+1)), f"P{seat} detail coverage")
        require({"hit", "body", "charge", "x", "y", "z", "grounded", "vz"} <= rows[0].keys(), "detail fields")
        launches = [r for r in rows if int(r["takeoff"]) == int(r["step"])]
        landings = [r for r in rows if int(r["landing"]) == int(r["step"])]
        require(launches and int(launches[0]["step"]) == 1 and float(launches[0]["vz"]) > 0 and
                landings and int(landings[0]["step"]) > 1, f"P{seat} takeoff/landing")
        first = landings[0]
        result.append(dict(mode=seats, case=dest.name, seat=seat, steps=END, events=rec.count,
                           held=consumed[5]["held"], takeoff_vz=launches[0]["vz"], landing=first["step"],
                           x=first["x"], y=first["y"], z=first["z"]))
    require(len(sessions) == 1, "different sessions")
    return result


def first_difference(a, b):
    changes = []
    for table, expected in a.items():
        actual = b[table]
        for i in range(max(len(expected), len(actual))):
            x, y = expected[i] if i < len(expected) else {}, actual[i] if i < len(actual) else {}
            if x == y:
                continue
            key = next(k for k in dict.fromkeys([*x, *y]) if x.get(k) != y.get(k))
            step = min(int(row["step"]) for row in (x, y) if row)
            changes.append(dict(step=step, table=table, row=i+1, field=key, live=x.get(key), replay=y.get(key)))
            break
    return min(changes, key=lambda r: r["step"], default=None)


def judge(raw, out):
    summary, failures, diffs, rejected = [], [], [], []
    for seats in (1, 2):
        root = raw / f"local{seats}"
        ref = None
        for case, cap in [("record", 0)] + [(f"fps{n}", n) for n in RATES]:
            dest = root / case
            try:
                data = tables(dest, seats, cap)
                if case == "record":
                    ref = data
                else:
                    require(ref is not None, "missing reference")
                    change = first_difference(ref, data)
                    if change:
                        diffs.append(dict(mode=seats, case=case, **change))
                        raise ValueError(f"first difference {change}")
                summary.extend(inspect(dest, seats, data))
            except Exception as error:
                failures.append(f"local{seats}/{case}: {error}")
    old, previous = [], None
    for fps in RATES:
        try:
            dest = raw / f"legacy{fps}"
            code, log = log_result(dest)
            require(code == 0 and "LogTemp: Error:" not in log and f" fps={fps} " in log and
                    "RidgeReplay 2 events legacy step-only" in log and "RidgeInputFixture injected" not in log,
                    "legacy launch")
            folder = trace(dest, 1)
            edges = read_table(folder / "consumed.csv")
            require(len(edges) == 2 and all(int(e["step"]) == 1 and float(e["capture"]) == -1 and
                    float(e["time"]) == .5/120 and int(e["action"]) == 14 and float(e["value"]) == 1-i
                    for i,e in enumerate(edges)) and float(edges[1]["held"]) == 0., "lost substep must stay lost")
            rows = read_table(folder / "detail.csv")[:END]
            require(len(rows) == END and int(rows[0]["takeoff"]) == 1 and int(rows[-1]["landing"]) > 1, "legacy coverage")
            if previous is not None:
                diff = first_difference({"legacy": previous}, {"legacy": rows})
                require(not diff, f"legacy mismatch {diff}")
            previous = rows
            old.append(dict(fps=fps, events=len(edges), steps=len(rows), held=edges[1]["held"],
                            vz=rows[0]["vz"], landing=rows[-1]["landing"]))
        except Exception as error:
            failures.append(f"legacy{fps}: {error}")
    if old:
        write_table(out / "legacy-results.csv", old)
    for name in NEGATIVES:
        try:
            rejected.append(dict(case=name, expected_exit=rejection(raw, name)))
        except Exception as error:
            failures.append(f"reject/{name}: {error}")
    if summary:
        write_table(out / "parity.csv", summary)
    if rejected:
        write_table(out / "rejections.csv", rejected)
    with (out / "first.csv").open("x", newline="", encoding="utf8") as f:
        writer = csv.DictWriter(f, fieldnames="mode case step table row field live replay".split())
        writer.writeheader()
        writer.writerows(diffs)
    return dict(version=json.loads(get_text(raw / "Package-BuildInfo.json"))["Version"],
                seat_runs=len(summary), legacy_runs=len(old), rejections=len(rejected), errors=failures)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("package", type=Path, nargs="?")
    parser.add_argument("out", type=Path)
    parser.add_argument("--from-raw", type=Path)
    args = parser.parse_args()
    if bool(args.package) == bool(args.from_raw):
        parser.error("supply the package or --from-raw")
    out = args.out.resolve()
    out.mkdir(parents=True)
    raw = args.from_raw.resolve() if args.from_raw else out
    shutil.copyfile(__file__, out / "test_input_replay.py")
    try:
        if args.package:
            collect(args.package.resolve(), raw)
        result = judge(raw, out)
    except Exception as error:
        result = dict(errors=[repr(error)])
    report = json.dumps(result, ensure_ascii=False, indent=2)
    (out / "result.json").write_text(report, encoding="utf8")
    print(report)
    return int(bool(result["errors"]))


if __name__ == "__main__":
    sys.exit(main())
