"""G10 Cutbank trajectory, allocation stacks and exact G14 regression gates."""
import argparse
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_world_baseline as base
from perf_archive import G10, sha
from perf_environment import exclusive, freeze
from perf_matrix import cpu
from perf_rules import read, save
from test_world_baseline import require, read_table, write_table

CAPS = (30, 60, 144, 0)
OPTIONS = ("--scene Alpes --quick_start 1 --mode free --spawn_xyz 4204.10,-1963.24,-790 "
           "--spawn_yaw 0 --initial_speed 72 --record 1 --enable_debug_hud 1 --fps_limit").split()
EXE = "RidgeRide/Binaries/Win64/RidgeRide.exe"


def collect(package, out, probe, contacts):
    config = freeze(out)
    with exclusive(config["mutex_timeout_s"]):
        base.snapshot(out)
        info = base.check_build(package, out, "source")
        if probe:
            meta = read(probe.parent/"probe.json")
            require(meta["version"] == info["Version"] and meta["changed"] == [EXE]
                    and meta["original"] == info["Files"][EXE], "probe source")
            for name, expected in info["Files"].items():
                require(sha(probe/name).upper() == (meta["probe"].upper() if name == EXE else expected), name)
            save(out/"probe.json", meta)
        for cap in CAPS:
            # Extra wheel trace ends before the 600-row ring wraps. Keep the full G10 run separately.
            opts = OPTIONS+[str(cap), "-LogCmds=LogRideBaseline Verbose", "-seconds=4" if contacts else "-seconds=5"]
            base.run(probe or package, out/str(cap), opts)
            print(info["Version"], cap, flush=True)


def load(dest, cap, contacts=False):
    data = dest/"Saved/Reports/Tests/WorldData"
    log = (dest/"game.log").read_text(encoding="utf-8-sig")
    run = read(dest/"run.json")
    require(run["returncode"] == 0 and not run.get("survivors"), str(dest))
    command = (dest/"command.txt").read_text(encoding="utf8")
    require(" ".join(OPTIONS+[str(cap)])+" " in command and
            ("-seconds=4 " if contacts else "-seconds=5 ") in command and
            "RidgeLaunch scene=Alpes " in log and f" fps={cap} " in log and
            log.count("RidgeReady scene=Alpes seat=1") == 1, str(dest))
    metrics, = read_table(data/"load.csv")
    require((metrics["width"],metrics["height"],metrics["hook"]) == ("1600","900","1"), str(dest))
    frames = read_table(data/"frames.csv")
    require(int(frames[-1]["steps"]) >= 480, str(dest))
    steps = read_table(data/"steps.csv")[:480]
    states = read_table(data/"states.csv")[:480]
    require(len(steps) == len(states) == 480 and all(int(s["step"]) == int(s["index"]) == int(q["step"]) == i
            for i,(s,q) in enumerate(zip(states,steps),1)), str(dest))
    events = [line for line,n in re.findall(r"(RidgeEvent P1 #(\d+) [^\r\n]+)",log) if int(n) <= 480]
    require(len(events) == 11 and sum(s["grounded"] == "0" for s in states) == 391 and
            sum(int(s["support"]) for s in steps) == 102565, str(dest))
    ride = data.parent/"Ride"
    inputs, = [*ride.glob("*/inputs.csv"), *ride.glob("*/inputs.pb")]
    trace, = ride.glob("*/*-end.csv")
    if inputs.suffix == ".pb":
        from Input.ride_pb2 import Recording
        stream = Recording.FromString(inputs.read_bytes())
        require(stream.IsInitialized() and stream.header.version == stream.header.seat == 1
                and stream.count == len(stream.events) == 0, "unexpected PB input")
    else:
        require(inputs.read_text(encoding="utf-8-sig").strip() == "step,action,value", "unexpected input")
    wheels = {int(s["step"]):s for s in read_table(trace) if int(s["step"]) <= 480}
    require(set(range(1 if contacts else 121,481)) <= wheels.keys(), "contact coverage")
    return states, steps, events, wheels, metrics, frames


def exact(a, b, label):
    for i,(x,y) in enumerate(zip(a,b,strict=True),1):
        require(x == y, f"{label} #{i} {x} != {y}")


def parity(control, sample, label):
    def queries(steps):
        return [{k:v for k,v in s.items() if k not in ("us","malloc","realloc","free")} for s in steps]
    exact(control[0], sample[0], label+" states")
    exact(queries(control[1]), queries(sample[1]), label+" queries")
    exact(control[2], sample[2], label+" events")
    for step in sorted(control[3].keys() & sample[3].keys()):
        require(control[3][step] == sample[3][step], f"{label} contact #{step}")


def counters(rows):
    warm = [r for r in rows if 120 < int(r["step"]) <= 480]
    require(warm, "missing hot window")
    def first(seq):
        return next((int(s["step"]) for s in seq if int(s["malloc"])+int(s["realloc"])), None)
    return dict(samples=len(warm), first=first(rows), first_hot=first(warm),
                **{k:sum(int(r[k]) for r in warm) for k in ("malloc","realloc","free")})


def buffers(dest, steps):
    rows = read_table(dest/"Saved/buffers.csv")
    fixed, views = ([r for r in rows if r["camera"] == flag and int(r["step"]) <= 480] for flag in ("0","1"))
    exact([int(r["step"]) for r in fixed], range(1,481), "fixed coverage")
    for group in (fixed, views):
        require(max(int(r["count"]) for r in group) >= 6, "incomplete capsule query")
        require(all(0 <= int(r["count"]) <= int(r["capacity"]) for r in group), "invalid capacity")
    frames = [int(r["frame"]) for r in views if int(r["step"]) > 120]
    exact(frames, range(frames[0],frames[-1]+1), "view coverage")
    require({r["frame"] for r in fixed[:-1]} - {r["frame"] for r in views} <= {fixed[-1]["frame"]},
            "unobserved view")
    require(len({r["frame"] for r in views}) == len(views), "duplicate view")
    for f,s in zip(fixed, steps, strict=True):
        require(all(int(f[k]) <= int(s[k]) for k in ("malloc","realloc")), str(f))
    stacks = (dest/"Saved/stacks.txt").read_text(encoding="utf-8-sig")
    for name, group in (("AdvanceRiders",fixed), ("ClearCamera",views)):
        if counters(group)["first_hot"]:
            require("FMemory::Realloc" in stacks and name in stacks, f"missing stack {name}")
    return fixed, views


def verify_builds(args):
    baseline = read(args.before/"source-BuildInfo.json")
    candidate = read(args.after/"source-BuildInfo.json")
    require(baseline["Version"] != candidate["Version"], "expected independent builds")
    for name, expected in baseline["Files"].items():
        if name.startswith("RidgeRide/Maps/"):
            require(candidate["Files"][name] == expected, name)
    for info, probe, wheels in ((baseline,args.before_probe,args.before_wheels),
                                (candidate,args.after_probe,args.after_wheels)):
        meta = read(probe/"probe.json")
        require(meta["original"] == info["Files"][EXE] and meta["version"] == info["Version"]
                and meta["changed"] == [EXE], "incorrect stack sample")
        require(read(wheels/"source-BuildInfo.json") == info, "incorrect wheel trace")


def controls(sample):
    from copy import deepcopy
    passed = []
    for i, key in enumerate(("z_cm","cache_hits",None,"ground_m")):
        changed = deepcopy(sample)
        if key is None:
            changed[i].pop()
        else:
            changed[i][121][key] += "1"
        try:
            parity(sample, changed, "control")
        except ValueError:
            passed.append(key or "missing event")
        else:
            raise AssertionError(key)
    for key in ("malloc","realloc"):
        for step in (120,121,480,481):
            rows = [dict(step=n,malloc=0,realloc=0,free=0) for n in range(120,482)]
            rows[step-120][key] = 1
            require(counters(rows)[key] == int(120 < step <= 480), key)
            passed.append(f"{key} {step}")
    return passed


def check(out, batches):
    out.mkdir(parents=True)
    summary = []
    errors = []
    control = None
    original = G10/"AlpesFrames/candidate-144/Saved/Reports/Tests/WorldData"
    history = (read_table(original/"states.csv")[:480],read_table(original/"steps.csv")[:480],
               next(r["events"].split("|") for r in read_table(G10/"AlpesFrames/summary.csv")
                    if r["build"] == "candidate" and r["cap"] == "144"), {})
    for tag, root in batches:
        probe = tag.endswith("Probe") or tag == "intermediate"
        require(probe == (root/"probe.json").is_file(), "incorrect instrumentation")
        contacts = tag.endswith("Wheels")
        for cap in CAPS:
            dest = root/str(cap)
            sample = load(dest, cap, contacts)
            label = f"{tag}-{cap}"
            parity(history, sample, label)
            if control is None:
                control = sample
                save(out/"controls.json", controls(sample))
            parity(control, sample, label)
            _, steps, _, wheels, metrics, frames = sample
            groups = {"step": steps}
            if probe:
                groups["nearby"], groups["camera"] = buffers(dest, steps)
            background = cpu(dest)
            for scope, rows in groups.items():
                counts = counters(rows)
                expected = tag.startswith("before") or (tag == "intermediate" and scope != "camera")
                if (expected and not counts["realloc"]) or (not expected and (counts["malloc"] or counts["realloc"])):
                    errors.append([label,scope,counts])
                summary.append(dict(tag=tag,cap=cap,scope=scope,frames=len(frames),contacts=len(wheels),
                                    peak_bytes=metrics["peak_bytes"],max_count=max(int(r.get("count",0)) for r in rows),
                                    max_capacity=max(int(r.get("capacity",0)) for r in rows),
                                    cpu_missing=background["missing"],**counts))
            write_table(out/"summary.csv",summary)
    save(out/"result.json", dict(code=int(bool(errors)),errors=errors,rows=len(summary)))
    require(not errors, str(errors))
    print("PASS", len(summary), out)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_subparsers(dest="mode",required=True)
    launch = modes.add_parser("run")
    launch.add_argument("out",type=Path)
    launch.add_argument("--package",required=True,type=Path)
    opts = launch.add_mutually_exclusive_group()
    opts.add_argument("--probe",type=Path)
    opts.add_argument("--wheels",action="store_true")
    judge = modes.add_parser("check")
    judge.add_argument("out",type=Path)
    for name in ("before","after","before-probe","after-probe","before-wheels","after-wheels"):
        judge.add_argument("--"+name,type=Path,required=True)
    judge.add_argument("--intermediate",type=Path)
    args = parser.parse_args()
    if args.mode == "run":
        collect(args.package.resolve(),args.out.resolve(),args.probe.resolve() if args.probe else None,args.wheels)
    else:
        verify_builds(args)
        batches = [("beforeWheels",args.before_wheels),("afterWheels",args.after_wheels),
                   ("before",args.before),("beforeProbe",args.before_probe),("after",args.after),("afterProbe",args.after_probe)]
        if args.intermediate:
            batches.append(("intermediate",args.intermediate))
        check(args.out,batches)
