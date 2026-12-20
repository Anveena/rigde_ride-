"""P00-G16. Same-build recorder cost with G12 monitoring and G13 controls."""
import argparse
import math
from pathlib import Path
import re
import shutil
import subprocess
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import test_world_baseline as base
from test_input_replay import read_pb, validate_inputs
from perf_checks import checks
from perf_environment import exclusive, freeze
from perf_windows import Monitor
from perf_judge import POLICY, judge, stats, verdict
from perf_matrix import PHASES, METRICS, compare_rows, cpu, sequence
from perf_rules import read, save
from test_world_baseline import require, read_table, write_table

LOADS = ("real-1", "real-2")


def schedule():
    # G13's R path. N always records, O records only during A/A.
    for phase in PHASES:
        for name in sequence(phase):
            if name.startswith("real-") and name.endswith("R"):
                yield f"{phase}/{name}", phase.startswith("AA") or name.endswith("NR")


def options(seats, record):
    args = base.options(Path(), seats)
    require(args[-2] == "--replay", "unexpected baseline arguments")
    args[args.index("--initial_speed")+1] = "25"
    return args[:-2] + ["--record", str(int(record)),
                        "-LogCmds=LogRideInputFixture Verbose,LogRideBaseline Verbose", "-seconds=5"]


def collect(root, package):
    config = freeze(root)
    with exclusive(config["mutex_timeout_s"]):
        save(root/"checks.json", checks())
        base.snapshot(root)
        with (root/"power.txt").open("wb") as f:
            subprocess.run(["powercfg", "/getactivescheme"], stdout=f, check=True)
        tools = root/"Tools"
        tools.mkdir()
        for p in [*HERE.glob("perf_*.*"), *HERE.glob("test_world*.py"), HERE/"test_input_replay.py"]:
            shutil.copyfile(p, tools/p.name)
        info = base.check_build(package, root, "before")
        save(root/"setup.json", dict(package=str(package), version=info["Version"], policy=POLICY,
             cache="fresh UserDir, OS and driver caches unmanaged", window=[121,480], order=dict(schedule())))
        for index, (name, record) in enumerate(schedule(), 1):
            seat = int(name.split("-")[1])
            dest = root/name
            print(index, name, "record", int(record), flush=True)
            try:
                def launch(*args, **kwargs):
                    marker = dest/"Saved/Temp/RideInputFixture.enable"
                    marker.parent.mkdir(parents=True)
                    marker.touch(exist_ok=False)
                    return Monitor(dest, config)(*args, **kwargs)
                base.run(package, dest, options(seat, record), runner=launch)
            except Exception as exc:
                save(dest/"error.json", dict(error=repr(exc)))
                if not (dest/"run.json").exists() or read(dest/"run.json").get("survivors"):
                    raise
        require(base.check_build(package, root, "after") == info, "build changed")


def timeline(log, seats):
    events = [line for line, n in re.findall(r"(RidgeEvent P\d+ #(\d+) [^\r\n]+)", log)
              if int(n) <= base.END]
    require(f"RidgeInputFixture injected seats={seats} events_per_seat=52" in log and events
            and log.count("RidgeReady scene=CollisionLab") == seats and
            all(log.count(f"RidgeReady scene=CollisionLab seat={s} ") == 1 for s in range(1, seats+1)),
            "missing seat or event")
    return "\n".join(events)


def inspect(dest, record, out):
    _, count, rep, _ = dest.name.split("-")
    seats = int(count)
    log = (dest/"game.log").read_text(encoding="utf-8-sig")
    require(subprocess.list2cmdline(options(seats, record)) in (dest/"command.txt").read_text(encoding="utf8")
            and f" record={int(record)} replay= speed=25.00 km/h fps=0 " in log, "launch options")
    levels = dict(re.findall(r"Section \[(\w+Quality)@(\w+)\] File \[Scalability\]", log))
    require(len(levels) >= 10 and set(levels.values()) == {"3"}, "offscreen quality")
    row, data = base.measure(dest, "real", seats, int(rep), 29, log, events_dir=out, event_reader=timeline)
    groups = dest/"Saved/Reports/Tests"
    states = read_table(groups/"WorldData/states.csv")[:base.END*seats]
    steps = read_table(groups/"WorldData/steps.csv")[:base.END]
    queries = [{k:v for k,v in s.items() if k not in ("us","malloc","realloc","free")} for s in steps]
    require(all(int(s["cache_hits"])+int(s["cache_misses"]) == int(s["support"]) for s in steps), "support total")
    inputs, detail = [], []
    for seat in range(1, seats+1):
        source, = (groups/"Ride").glob(f"CollisionLab-P{seat}-*/consumed.csv")
        rows = read_table(source.with_name("detail.csv"))[:base.END]
        require(len(rows) == base.END, f"P{seat} contact trace")
        detail.extend(rows)
        pb = source.with_name("inputs.pb")
        require(pb.stat().st_size > 0 if record else not pb.exists(), f"P{seat} record mismatch")
        events = [s for s in read_table(source) if int(s["step"]) <= base.END]
        if record:
            validate_inputs(read_pb(pb), events, seat)
        expected = {"step","sequence","capture","time","action","value","held","commit"}
        require(all(expected <= e.keys() and all(math.isfinite(float(e[k])) for k in expected) for e in events)
                and len(events) == 52 and sum(int(e["step"]) > base.WARMUP for e in events) >= 40,
                f"P{seat} missing hot input")
        inputs.extend(dict(seat=seat, **{k:v for k,v in e.items() if k != "commit"}) for e in events)
    counts = [int(s["step"]) for s in steps[base.WARMUP:] if int(s["malloc"])+int(s["realloc"])]
    row.update(record=int(record), inputs=len(inputs), allocations=int(sum(data["alloc_calls"])),
               first_hot_alloc=next(iter(counts), None), quality=str(sorted(levels.items())), cpu=cpu(dest))
    tails = []
    for metric, values in data.items():
        dist = stats(values)
        tails.append(dict(run=dest.name, metric=metric, **dist))
        if metric in ("us", "frame_ms"):
            row[metric+"_p95"] = dist["p95"]
    traces = dict(inputs=inputs, detail=detail, states=states, queries=queries, events=timeline(log, seats).splitlines())
    return row, tails, traces


def report(root, out):
    out.mkdir(parents=True)
    setup = read(root/"setup.json")
    require(setup["policy"] == POLICY and list(setup["order"].items()) == list(schedule()), "schedule/policy")
    require(read(root/"before-BuildInfo.json") == read(root/"after-BuildInfo.json"), "build changed")
    raw, anchors, errors, issues = {}, {}, [], set()
    last = 0.
    for phase in PHASES:
        table = raw[phase] = {}
        tails = []
        for key, record in schedule():
            if not key.startswith(phase+"/"):
                continue
            dest = root/key
            try:
                run = read(dest/"run.json")
                require(run["launch"] > last and run["exit"] > run["launch"], "launch chronology")
                last = run["exit"]
                require(run.get("returncode") == 0 and not run.get("survivors") and not (dest/"error.json").exists(),
                        "launch failure")
                (out/key).mkdir(parents=True)
                row, tail, traces = inspect(dest, record, out/key)
                row.update(name=key, start=run["launch"], end=run["exit"])
                table[dest.name] = row
                tails.extend(tail)
                if row["allocations"]:
                    errors.append([key, "hot allocation", row["first_hot_alloc"], row["allocations"]])
                    issues.add("functional")
                prior, baseline = anchors.setdefault(row["seats"], (key, traces))
                for label, current in traces.items():
                    expected = baseline[label]
                    if current != expected:
                        i = next((n for n,(x,y) in enumerate(zip(expected,current)) if x != y),
                                 min(len(expected),len(current)))
                        errors.append([key, prior, label, i+1, expected[i:i+1], current[i:i+1]])
                        issues.add("functional")
            except (OSError, KeyError, TypeError, ValueError, IndexError) as exc:
                errors.append([key, repr(exc)])
                issues.add("missing" if isinstance(exc, OSError) else "functional")
        if table:
            write_table(out/phase/"runs.csv", list(table.values()))
            write_table(out/phase/"tails.csv", tails)
    details, decisions = [], []
    for load in LOADS:
        for metric in METRICS:
            try:
                samples = [compare_rows(raw[p], load, "OR-NR", metric) for p in PHASES]
                decision = judge(samples[:2], samples[2:])
                details.append(dict(load=load, metric=metric, **decision, **dict(zip(PHASES,samples))))
                decisions.append(dict(load=load, metric=metric, **decision, **{
                    phase:s["delta"] for phase,s in zip(PHASES,samples)}))
                issues.update(set(decision["status"])-{"pass"})
            except KeyError:
                issues.add("missing")
                details.append(dict(load=load, metric=metric, **verdict(["missing"])))
    save(out/"comparisons.json", details)
    if decisions:
        write_table(out/"decisions.csv", decisions)
    rows = [r for group in raw.values() for r in group.values()]
    if len(rows) != 96:
        issues.add("missing")
    result = dict(**verdict(issues), errors=errors, launches=len(rows), version=setup["version"],
                  cpu_missing=sum(row["cpu"]["missing"] for row in rows),
                  hot_allocations=sum(row["allocations"] for row in rows))
    save(out/"result.json", result)
    print(result["version"], result["status"], len(rows), out)
    return result["code"]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--package", type=Path)
    source.add_argument("--from-raw", type=Path)
    args = parser.parse_args()
    output = args.out.resolve()
    if args.package:
        collect(output, args.package.resolve())
        raise SystemExit(report(output, output/"Report"))
    raise SystemExit(report(args.from_raw.resolve(), output))
