"""Join the scale timer to its own endpoint CPUs. Never adjust timings or select launches."""
import argparse
import ctypes
import json
from pathlib import Path
import struct
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import perf_focus
from perf_rules import read, save, summarize
from perf_stress import matrix
from test_world_baseline import read_table, require, write_table


def capture():
    kernel = ctypes.windll.kernel32
    count = kernel.GetActiveProcessorCount(0xffff)
    require(count > 0 and kernel.GetActiveProcessorGroupCount() == 1, "need a single processor group")
    frequency = ctypes.c_longlong()
    require(kernel.QueryPerformanceFrequency(ctypes.byref(frequency)) and frequency.value > 0, "QPC")
    size = ctypes.c_ulong()
    query = kernel.GetSystemCpuSetInformation
    query(None, 0, ctypes.byref(size), None, 0)
    buf = ctypes.create_string_buffer(size.value)
    require(query(buf, len(buf), ctypes.byref(size), None, 0), "CPU sets")
    offset, cpus = 0, {}
    while offset < size.value:
        length, kind, _, group, cpu, core, _, _, level = struct.unpack_from("<IIIHBBBBB", buf, offset)
        require(19 <= length <= size.value-offset and kind == group == 0 and cpu not in cpus, "CPU layout")
        cpus[cpu] = dict(core=core, efficiency_class=level)
        offset += length
    require(set(cpus) == set(range(count)), "CPU coverage")
    return dict(frequency=frequency.value, processors=[cpus[i] for i in range(count)])


def join(steps, records, machine):
    require(len(steps) == len(records) == 480, "step coverage")
    cpus, hz = machine["processors"], machine["frequency"]
    end = 0
    for i, (s, r) in enumerate(zip(steps, records), 1):
        first, last = int(r["first_cpu"]), int(r["last_cpu"])
        begin, ticks = int(r["begin_ticks"]), int(r["duration_ticks"])
        require(0 <= first < len(cpus) and 0 <= last < len(cpus), "CPU range")
        require(s["step"] == r["step"] == str(i) and s["us"] == r["us"] and
                begin >= end and ticks > 0 and abs(ticks*1e6/hz-float(s["us"])) <= .000051, "timer alignment")
        end = begin + ticks
        yield dict(**s, first_cpu=first, last_cpu=last, begin_ticks=begin, duration_ticks=ticks,
                   placement=str(cpus[first]["efficiency_class"]) if first == last else "changed")


def windows(dest, machine, steps):
    """Report whole collector intervals overlapping each step, never prorate CPU to a step."""
    run = read(dest/"run.json")
    count = len(machine["processors"])
    require(run["logical_processors"] == count and not run["errors"] and run["returncode"] == 0,
            f"collector {dest}")
    with (dest/"trace.jsonl").open(encoding="utf8") as f:
        rows = [json.loads(line) for line in f]
    require(rows and summarize(rows, count) == read(dest/"cpu.json"), f"CPU replay {dest}")
    previous = rows[0]["start"]
    for row in rows:
        require(previous == row["start"] < row["end"] and not row.get("error")
                and all(ticks >= 0 for _, _, _, ticks in row["cpu"]), f"CPU interval {dest}")
        previous = row["end"]
    hz = machine["frequency"]
    first = 0
    for step in steps:
        start = step["begin_ticks"]/hz
        stop = (step["begin_ticks"]+step["duration_ticks"])/hz
        require(run["launch"] <= start < stop <= run["exit"] and rows[0]["start"] <= start
                and stop <= previous, f"CPU coverage {dest} {step['step']}")
        while rows[first]["end"] <= start:
            first += 1
        last = first
        while rows[last]["end"] < stop:
            last += 1
        window = rows[first:last+1]
        elapsed = window[-1]["end"]-window[0]["start"]
        ticks = sum(t for row in window for _, role, _, t in row["cpu"] if role == "external")
        yield dict(**step, first_interval=first, last_interval=last, window_s=elapsed,
                   external_ticks=ticks, window_external_pct=round(ticks/1e7/elapsed/count*100, 4))


def cases(scale, focus, dispatch, view, order):
    for batch in ("Legacy", "Candidate", "Repeat"):
        for name, _ in matrix():
            yield batch, name, scale/batch/name
    for phase, i, side, tag, dest in perf_focus.runs(focus, view):
        if tag == "N":
            perf_focus.check_command(dest, tag, view)
            yield "Focus", f"{phase}/{i}{side}", dest
    name, _ = perf_focus.dense_case(view)
    for key in order:
        label = key.split("-")[1]
        perf_focus.check_command(dispatch/key/name, label, view)
        yield label, key, dispatch/key/name


def audit(before, after, scale, focus, dispatch, out, view="low1"):
    from perf_dispatch import ORDER
    # Both collectors record absolute replay paths even when the CLI uses relative roots.
    focus, dispatch = focus.resolve(), dispatch.resolve()
    machine = read(before)
    require(machine == read(after), "processor layout changed")
    info = read(scale/"Repeat/before-BuildInfo.json")
    require(info == read(focus/"N-BuildInfo.json") == read(dispatch/"source-BuildInfo.json"), "build")
    plan = read(dispatch/"plan.json")
    require(plan["order"] == ORDER, "dispatch order")
    require(plan.get("view", view) == read(focus/"plan.json").get("view", view) == view, "viewport")
    name, _ = perf_focus.dense_case(view)
    base = read_table(scale/"Repeat"/name/"Saved/scale-steps.csv")
    reports, detail = [], []
    for batch, key, dest in cases(scale, focus, dispatch, view, ORDER):
        saved = dest/"Saved"
        steps = read_table(saved/"scale-steps.csv")
        data = list(join(steps, read_table(saved/"scale-cores.csv"), machine))
        hot = data[120:]
        p95 = sorted(float(r["us"]) for r in hot)[341]
        reports.append(dict(batch=batch, key=key, p95_us=p95,
                            changed=sum(r["placement"] == "changed" for r in hot)))
        if dest.name == name:
            require(all(s[k] == ref[k] for s, ref in zip(steps, base, strict=True)
                        for k in ref if k != "us"), f"step drift {key}")
            detail.extend(dict(batch=batch, key=key, **r, slow=int(float(r["us"]) > 100))
                          for r in windows(dest, machine, hot))
    require(len(reports) == 415 and len(detail) == 103*360, "incomplete placement audit")
    out.mkdir(parents=True)
    write_table(out/"runs.csv", reports)
    write_table(out/"dense.csv", detail)
    save(out/"result.json", dict(version=info["Version"], view=view, diagnostic_only=True, launches=len(reports),
                                 steps=480*len(reports), dense_hot=len(detail)))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_subparsers(dest="mode", required=True)
    modes.add_parser("capture").add_argument("file", type=Path)
    review = modes.add_parser("audit")
    review.add_argument("--view", choices=perf_focus.VIEWS, default="low1")
    for field in ("before", "after", "scale", "focus", "dispatch", "out"):
        review.add_argument(field, type=Path)
    args = parser.parse_args()
    if args.mode == "capture":
        save(args.file, capture())
    else:
        audit(args.before, args.after, args.scale, args.focus, args.dispatch, args.out, args.view)
