"""G16. Four scheduled-input G13 latency controls, not a route acceptance run."""
import argparse
import math
from pathlib import Path
import shutil
import struct
import subprocess
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import perf_live as live
import test_input_replay as replay
from perf_archive import sha
from perf_checks import checks
from perf_environment import freeze, exclusive
from perf_judge import POLICY, verdict
from perf_rules import read, save
from test_world_baseline import options, snapshot, require, read_table, write_table

RUNS = {f"input-{int(pressure)}-{seats}": dict(pressure=pressure, seats=seats, seconds=104, control=True)
        for pressure in (False, True) for seats in (1, 2)}


def fixture_options(dest, seats):
    marker = dest/"Saved/Temp/RideInputFixture.enable"
    marker.parent.mkdir(parents=True)
    marker.touch(exist_ok=False)
    args = options(dest, seats)
    require(args[-2] == "--replay", "unexpected baseline arguments")
    args[args.index("--initial_speed")+1] = "25"
    return args[:-2] + ["--record", "1", "-LogCmds=LogRideInputFixture Verbose"]


def collect(root, package, probe):
    config = freeze(root)
    with exclusive(config["mutex_timeout_s"]):
        save(root/"checks.json", checks())
        snapshot(root)
        with (root/"power.txt").open("wb") as f:
            subprocess.run(["powercfg", "/getactivescheme"], stdout=f, check=True)
        tools = root/"Tools"
        tools.mkdir()
        for p in [*HERE.glob("perf_*.*"), HERE/"test_input_replay.py", HERE/"test_world_baseline.py"]:
            shutil.copyfile(p, tools/p.name)
        save(root/"setup.json", dict(policy=POLICY, package=str(package), probe=str(probe),
             cache="fresh UserDir, unmanaged OS and driver", seconds=104, start_s=12.501, interval_s=2))
        live.collect(root, package, probe, runs=RUNS, fixture_options=fixture_options)


def audit(dest, seat, origin, probes, draws):
    folder = replay.trace(dest, seat)
    rec = replay.read_pb(folder/"inputs.pb")
    rows = read_table(folder/"consumed.csv")
    require(rec.count == len(rec.events) == len(rows) == len(probes) == 92, f"P{seat} event count")
    # Reuse the exact checks for the first 52 short-test events. Validate all 40 extra edges below.
    prefix = replay.Recording(header=rec.header, events=rec.events[:52], count=52)
    replay.validate_inputs(prefix, rows[:52], seat)
    for i, (e, row, p) in enumerate(zip(rec.events, rows, probes, strict=True)):
        where = f"P{seat} input {i+1}"
        if i >= 52:
            k = i-52
            pedal, down = (6, 1.) if seat == 1 else (19, .6875)
            require((e.sequence, e.action, e.value, e.consumed_step) ==
                    (53+k, pedal, down if k%2 else 0., 1501+240*k) and
                    abs(e.captured-(12.501+2*k)) < 1e-12 and e.captured == e.logical, where+" stimulus")
            require((e.sequence, e.captured, e.logical, e.consumed_step, e.action, e.value, -1.) ==
                    (int(row["sequence"]), float(row["capture"]), float(row["time"]), int(row["step"]),
                     int(row["action"]), float(row["value"]), float(row["held"])), where+" audit")
        require((int(p["step"]), int(p["action"]), struct.pack("f",float(p["value"]))) ==
                (e.consumed_step, e.action, struct.pack("f",e.value)), where+" probe input")
        require(float(p["event"]) == origin+e.captured, where+" wrong capture clock")
        # Sample is called just before AuditStep, both precede the associated draw.
        # Their independent QPC conversions can differ by a few binary64 ulps.
        eps = 4*math.ulp(origin+float(row["commit"]))
        commit = origin+float(row["commit"])
        # Applying the initial window size can draw twice under one frame ID.
        # Match the first draw including this committed step, never the preceding resize draw.
        draw = next(r for r in draws[int(p["frame"])]
                    if int(r["seat"]) == seat and int(r["step"]) >= e.consumed_step)
        require(float(p["time"]) <= commit+eps and commit <= float(draw["time"])+eps, where+" commit clock")
    return rec.header


def report(root, out):
    out.mkdir(parents=True)
    require(read(root/"setup.json")["policy"] == POLICY and read(root/"schedule.json") == RUNS, "policy or runs")
    build, probe = read(root/"original-BuildInfo.json"), read(root/"probe.json")
    exe = "RidgeRide/Binaries/Win64/RidgeRide.exe"
    require(build["Version"] == probe["version"] and build["Files"][exe] == probe["original"]
            and probe["changed"] == [exe] and sha(root/"RideTrace.cpp") == probe["instrumented_cpp"], "probe")
    issues, errors, table = set(), {}, []
    last = 0.
    for name, settings in RUNS.items():
        dest = root/name
        try:
            run, launch = read(dest/"run.json"), read(dest/"launch.json")
            require(last < run["launch"] < run["exit"] and not run.get("survivors") and
                    not (root/f"{name}.error.json").exists(), "failed launch or overlap")
            last = run["exit"]
            seats = settings["seats"]
            require(all(launch[k] == v for k,v in settings.items()) and
                    launch["settings"] == live.quality(settings["pressure"]), "launch settings")
            log = replay.get_text(dest/"game.log")
            require(log.count("RidgeRecord P") == seats and " record=1 replay= speed=25.00 km/h fps=0 " in log
                    and "RidgeInputFixture injected" in log and
                    len(read_table(dest/live.DATA/"input.csv")) == 92*seats, "fixture")
            headers = []
            def check_inputs(*args):
                headers.append(audit(*args))
            result = live.analyze(dest, settings, input_audit=check_inputs)
            require(len(headers) == seats and len({(h.build,h.content,h.session) for h in headers}) == 1,
                    "seat identity")
            result["session"] = headers[0].session
            result["probe_sha"] = probe["probe"]
            save(out/f"{name}.json", result)
            issues.update(set(result["status"])-{"pass"})
            if "viewport closed" in result["reasons"]:
                issues.add("functional")
                errors[name] = "viewport closed"
            for seat in range(1, seats+1):
                lat = result.get("latencies", {}).get(seat, {})
                consume, feedback = lat.get("consume", {}), lat.get("feedback", {})
                table.append(dict(run=name, seat=seat, code=result["code"], events=consume.get("n",0),
                    consume_p95_ms=consume.get("p95"), feedback_p95_ms=feedback.get("p95"),
                    frames=result["intervals"]["n"], wall_ms=result["wall_ms"], fps=result["fps"],
                    p95_ms=result["intervals"]["p95"], max_ms=result["intervals"]["maximum"],
                    drift_ms=result["max_drift_ms"], bad_quality=result["bad_quality"],
                    reasons=result["reasons"], **result["cpu"]))
        except Exception as exc:
            errors[name] = repr(exc)
            issues.add("missing" if isinstance(exc, (KeyError, OSError, StopIteration)) else "functional")
    if table:
        write_table(out/"latency.csv", table)
    if len(table) != 6:
        issues.add("missing")
    summary = dict(**verdict(issues), version=build["Version"], errors=errors, seats=len(table),
                   endpoint="scheduled QPC input to post-commit sample and first interpolated D3D12 Present")
    save(out/"result.json", summary)
    print(summary)
    return summary["code"]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    parser.add_argument("--probe", type=Path)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--package", type=Path)
    source.add_argument("--from-raw", type=Path)
    args = parser.parse_args()
    output = args.out.resolve()
    if args.package:
        if not args.probe:
            parser.error("--probe required for capture")
        collect(output, args.package.resolve(), args.probe.resolve())
        raise SystemExit(report(output, output/"Report"))
    raise SystemExit(report(args.from_raw.resolve(), output))
