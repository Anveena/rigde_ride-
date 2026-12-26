"""Audit the balanced G28 L1 display-alignment experiment separately from scale acceptance."""
import argparse
from collections import defaultdict
from pathlib import Path
from statistics import median
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import perf_dispatch as dispatch
import perf_placement as placement
import perf_stress as stress
import test_world_scale as scale
from perf_archive import sha
from perf_focus import VIEWS, check_command, dense_case
from perf_judge import verdict
from perf_rules import read, save
from test_world_baseline import read_table, require, write_table

# Isolated test binaries only, each with the same timer and step inputs.
LABELS = "C0123"
CAPTURE = "6ba31ab2bb5d26a665ae384bff9f470446af2f351fa45fc1aa759ee05c19c2d1"
ORIGINAL = "98ac34a587cfb7de69fc210354b8642d0a1bfb192d7aa0828b445dae5224cf81"
PROBES = (
    "f7f67dc93ca3b0cb8d2dd344b5862cf31719ea55b99bb0e900fc2cbedb6223dc",
    "2264bc3fd43007735f877a633c01c35505c6269ad4c28fc825b8d80a893b98bf",
    "7f62dbd83fb1c066a460698d2535a580fee048e4213308d94b779c9c62d0c9ea",
    "6df348447c41ecae369dffe54ca54250baa70c2bb9a5789218448d99ef61d823",
)


def schedule(view):
    require(view in VIEWS, "view")
    forward = [[LABELS[(j+i) % 5] for i in (0, 1, 4, 2, 3)] for j in range(5)]
    order = forward + [row[::-1] for row in forward]
    return order if view == "low1" else order[::-1]


def frame_slots(frames, label):
    """Only the first group after warmup and the final partial group can be shorter."""
    require(label in tuple(LABELS), "unknown shift")
    shift = 0 if label == "C" else int(label)
    starts = [int(r["step"]) for r in frames]
    require(starts == list(range(0, 121, 4)) + list(range(124-shift, 480, 4)), "frame alignment")
    require(all(float(a["draw_ms"]) < float(b["draw_ms"]) for a,b in zip(frames, frames[1:])), "draw clock")
    return [i+1 for a,b in zip(starts, starts[1:]+[480]) for i in range(b-a)]


def validate_plan(raw, repeat, view):
    plan = read(raw/"plan.json")
    info = read(raw/"source-BuildInfo.json")
    require(info == read(raw/"after-BuildInfo.json") == read(repeat/"before-BuildInfo.json")
            == read(repeat/"after-BuildInfo.json") and info["Files"][dispatch.EXE].lower() == ORIGINAL,
            "control identity")
    for stage in ("source", "after"):
        files = read_table(raw/(stage+"-files.csv"))
        require(len(files) == len(info["Files"]) == 21 and
                {r["path"]:r["sha256"] for r in files} == info["Files"], "package files")
    require(plan["view"] == view and plan["order"] == schedule(view)
            and plan["hashes"] == dispatch.fixtures(repeat) and len(plan["hashes"]) == 4, "experiment plan")
    machine = plan["machine"]
    require(machine == read(raw/"machine-after.json") and machine["frequency"] > 0 and
            dispatch.check_counters(plan["calibration"]) == len(machine["processors"]), "machine")
    require(set(plan["variants"]) == set(LABELS[1:]), "probe set")
    for i, expected in enumerate(PROBES):
        meta = plan["variants"][str(i)]
        require(meta["version"] == info["Version"] and meta["original"].lower() == ORIGINAL
                and meta["probe"] == expected and meta["changed"] == [dispatch.EXE]
                and meta["instrumentation"]["launch_phase.py"] == CAPTURE, "probe identity")
        require(dispatch.windows.topology(dict(probe=meta, machine=machine), raw,
                len(machine["processors"]), sha(dispatch.HEADER)) == machine, "probe topology")
    return machine


def check_arguments(command, expected, root, repeat):
    # Both archived launchers live under the same unquoted project path.
    # The executable and isolated input/output directories are the only permitted differences.
    prefix, sep, args = command.partition(" ")
    ref, sep2, base = expected.partition(" ")
    require(sep and sep2 and prefix.endswith(r"\Probe\RidgeRide.exe") and
            ref.endswith(r"\Scale\RidgeRide.exe") and args == base.replace(str(repeat), str(root)), "arguments")


def validate_run(dest, spec, label, machine, anchor, display, base):
    check_command(dest, "Probe", spec[-1])
    saved = dest/"Saved"
    run = read(dest/"run.json")
    log = (dest/"game.log").read_text(encoding="utf-8-sig")
    require(run["returncode"] == 0 and not run["survivors"] and log.count("Result={Success}") == 1, "launch")
    frames = read_table(saved/"scale-frames.csv")
    slots = frame_slots(frames, label)
    # Shifted probes have a separate exact draw schedule. Never alter the formal verifier.
    if label in ("C", "0"):
        row = stress.verify_row(dest, spec)[0]
    else:
        row = scale.measure(dest, *spec, 0, log, run["exit"]-run["launch"])[0]
    require(all(row[k] == anchor[k] for k in ("states_sha", "queries_sha", "native_sha", "contacts",
            "blocks", "quality", "nanite", "budget_us")) and stress.check_display(dest, spec[-1]) == display,
            "replay or live view drift")
    data = read_table(saved/"scale-steps.csv")
    require(len(base) == len(data) == 480 and all(a.keys() == b.keys() and
            all(a[k] == b[k] for k in a if k != "us") and int(a["hits"])+int(a["misses"]) == int(a["support"])
            for a,b in zip(data, base)), "work mismatch")
    steps = list(placement.join(data, read_table(saved/"scale-cores.csv"), machine))
    timed = list(placement.windows(dest, machine, steps))
    paths = [saved/"dispatch.csv", saved/"dispatch-windows.csv"]
    require(all(f.exists() == (label != "C") for f in paths), "probe records")
    measured, empty = [], []
    if label != "C":
        measured, empty = dispatch.windows.verify(dest.parent.name, run, machine, steps,
                                                  read_table(paths[0]), read_table(paths[1]))
    rows = []
    for i, s in enumerate(timed):
        w = measured[i] if measured else {}
        rows.append(dict(**s, key=dest.parent.name, label=label, slot=slots[i], hot=int(i>=120),
                         slow=int(float(s["us"]) > float(row["budget_us"])),
                         cycles=w.get("thread_cycles",""), group=w.get("group",""),
                         switches=w.get("switches",""), dpc_queued=w.get("dpc_queued","")))
    return row, rows, empty


def workload(r):
    if int(r["triangles"]) >= 4000:
        return "dense"
    return "empty" if int(r["candidates"]) == 0 else "other"


def matched(all_rows):
    by_step = defaultdict(dict)
    for r in all_rows:
        # All observations remain in steps.csv and in the original budget verdict.
        # Steps 121..123 precede complete rotation through all four positions.
        if r["label"] == "C" or int(r["step"]) < 124:
            continue
        group = by_step[r["key"][:2], int(r["step"])]
        require(r["slot"] not in group, "duplicate position")
        group[r["slot"]] = r
    require(len(by_step) == 10*357, "matched coverage")
    pairs = []
    for (rep, step), group in sorted(by_step.items()):
        require(set(group) == {1,2,3,4} and {r["label"] for r in group.values()} == set(LABELS[1:]),
                "incomplete rotation")
        first = group[1]
        entry = dict(rep=rep, step=step, workload=workload(first), candidates=first["candidates"],
                     triangles=first["triangles"], first_label=first["label"],
                     steady=int(all(r["group"] == "neither" for r in group.values())),
                     same_class=int(len({r["placement"] for r in group.values()}) == 1 and
                                    first["placement"] != "changed"))
        for name in ("us", "cycles"):
            v = [float(group[i][name]) for i in range(1,5)]
            entry.update({name+str(j+1):value for j,value in enumerate(v)})
            entry[name+"_delta"] = v[0]-median(v[1:])
        pairs.append(entry)
    return pairs


def audit(raw, repeat, out, view):
    machine = validate_plan(raw, repeat, view)
    name, spec = dense_case(view)
    anchor = stress.verify_row(repeat/name, spec)[0]
    display = stress.check_display(repeat/name, view)
    command = (repeat/name/"command.txt").read_text(encoding="utf-8-sig")
    base = read_table(repeat/name/"Saved/scale-steps.csv")
    issues, runs, steps, empty = set(), [], [], []
    last = 0
    order_rows = schedule(view)
    require({d.name for d in raw.iterdir() if d.is_dir()} ==
            {f"{i:02d}-{label}" for i,order in enumerate(order_rows) for label in order}, "launch coverage")
    for i, order in enumerate(order_rows):
        for label in order:
            folder = raw/f"{i:02d}-{label}"
            start, run = read(folder/"launch.json"), read(folder/name/"run.json")
            expected = ORIGINAL if label == "C" else PROBES[int(label)]
            require(start["label"] == label and start["exe"] == expected
                    and last < start["qpc"] <= run["launch"] < run["exit"], "launch order")
            last = run["exit"]
            for seat in (1,2):
                f = f"input-{seat}.csv"
                require((folder/f).read_bytes() == (repeat/f).read_bytes(), "replay input")
            check_arguments((folder/name/"command.txt").read_text(encoding="utf-8-sig"), command, folder, repeat)
            row, part, blanks = validate_run(folder/name, spec, label, machine, anchor, display, base)
            flags = stress.flags(row)
            issues.update(flags)
            runs.append(dict(key=folder.name, label=label, p95_us=row["p95_us"], budget_us=row["budget_us"],
                             over=int("over_budget" in flags), slow=sum(t["slow"] for t in part[120:]),
                             peak_us=row["maximum_us"], states_sha=row["states_sha"], queries_sha=row["queries_sha"]))
            steps.extend(part)
            empty.extend(blanks)
    require(len(steps) == 50*480 and len(empty) == 40*128, "incomplete data")
    pairs = matched(steps)
    summary = []
    for kind in ("dense", "empty", "other", "all"):
        subset = [p for p in pairs if p["workload"] == kind or kind == "all"]
        for condition in ("all", "steady_same_class"):
            g = [p for p in subset if condition == "all" or (p["steady"] and p["same_class"])]
            summary.append(dict(workload=kind, condition=condition, pairs=len(g),
                                first_slower=sum(p["us_delta"] > 0 for p in g),
                                median_us_delta=median(p["us_delta"] for p in g) if g else "",
                                median_cycles_delta=median(p["cycles_delta"] for p in g) if g else ""))
    result = dict(**verdict(issues), view=view, diagnostic_only=True,
                  over={k:sum(r["over"] for r in runs if r["label"] == k) for k in LABELS})
    out.mkdir(parents=True)
    for stem, rows in (("runs",runs), ("steps",steps), ("empty",empty), ("matched",pairs), ("summary",summary)):
        write_table(out/(stem+".csv"), rows)
    save(out/"result.json", result)
    print(result)
    return result["code"]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("raw","repeat","out"):
        parser.add_argument(key, type=lambda f: Path(f).resolve())
    parser.add_argument("--view", choices=VIEWS, required=True)
    a = parser.parse_args()
    sys.exit(audit(a.raw, a.repeat, a.out, a.view))

