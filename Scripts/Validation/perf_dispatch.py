"""Diagnose L1 wall-time tails with an isolated Windows thread and DPC probe."""
import argparse
import ctypes
import shutil
import statistics
import struct
import subprocess
import sys
import time
from collections import defaultdict
from pathlib import Path
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parent))
import perf_probe
import perf_placement
import perf_dispatch_windows as windows
import perf_stress as stress
import test_world_scale as scale
from perf_archive import sha
from perf_environment import exclusive, freeze
from perf_focus import VIEWS, check_command, dense_case
from perf_judge import verdict
from perf_matrix import cpu
from perf_rules import read, save
from test_world_baseline import ROOT, check_build, digest, read_table, require, snapshot, write_table

HEADER = Path(__file__).with_suffix(".inl")
EXE = "RidgeRide/Binaries/Win64/RidgeRide.exe"
ORDER = [f"{i:02d}-{side}" for i in range(32) for side in
         (("probe","control") if i % 2 else ("control","probe"))]


def queued():
    # Local Windows ABI. Reject unknown layouts and verify every processor
    # against raw PerfOS counts before enabling this diagnostic.
    count = ctypes.windll.kernel32.GetActiveProcessorCount(0xffff)
    require(0 < count <= 64 and ctypes.windll.kernel32.GetActiveProcessorGroupCount() == 1, "processor groups")
    buf = ctypes.create_string_buffer(24*count)
    size = ctypes.c_ulong()
    require(ctypes.windll.ntdll.NtQuerySystemInformation(23, buf, len(buf), ctypes.byref(size)) == 0
            and size.value == len(buf), "interrupt data layout")
    return [struct.unpack_from("<I", buf.raw, i*24+4)[0] for i in range(count)]


def calibration():
    before = queued()
    time.sleep(2)
    command = ("Get-CimInstance Win32_PerfRawData_PerfOS_Processor | "
               "Where-Object Name -ne '_Total' | Sort-Object {[int]$_.Name} | "
               "ForEach-Object { [long]$_.DPCsQueuedPersec }")
    data = subprocess.check_output(["pwsh","-NoProfile","-Command",command], text=True)
    return dict(before=before, perfos=list(map(int, data.splitlines())), after=queued())


def check_counters(c, interrupts=False):
    n = len(c["before"])
    require(0 < n <= 64 and len(c["perfos"]) == len(c["after"]) == n, "cpu count")
    require(all(lo <= val <= hi for lo,val,hi in zip(c["before"], c["perfos"], c["after"]))
            and sum(c["after"]) > sum(c["before"]), "DPC calibration")
    require(("interrupts" in c) == interrupts, "counter version")
    if interrupts:
        irq = c["interrupts"]
        require(all(len(irq[k]) == n for k in ("before","perfos","after")) and
                all(0 <= lo <= val <= hi < 2**32 for lo,val,hi in zip(irq["before"],irq["perfos"],irq["after"]))
                and sum(irq["after"]) > sum(irq["before"]), "interrupt calibration")
    return n


def build(package, temp):
    info = perf_probe.prepare(package, temp)
    source = ROOT/"Source/RidgeRide/Tests/World/WorldScaleTests.cpp"
    body = source.read_text(encoding="utf8")
    for marker, prefix, suffix in [
        ("                RideBaseline::Current=&Q;", "                ScheduleProbe::BeginStep(Index);\n", ""),
        ("                RideBaseline::Current=nullptr;", "", "\n                ScheduleProbe::EndStep(Index);"),
        ('            Save(TEXT("scale-steps.csv"),Steps);', "            ScheduleProbe::SaveCycles();\n", "")]:
        require(body.count(marker) == 1, marker)
        body = body.replace(marker, prefix+marker+suffix)
    body = body.replace('"WorldScaleTests.h"', '"'+source.with_suffix('.h').as_posix()+'"')
    body = f'#include "{HEADER.as_posix()}"\n#line 1 "{source.as_posix()}"\n'+body
    perf_probe.relink(package, temp, info, {source:body}, [HEADER,Path(__file__)])


def fixtures(repeat):
    return {r["file"]:r["sha256"] for r in read_table(repeat/"fixtures.csv")
            if r["n"] == "1000" and r["case"] == "dense"}


def collect(package, temp, repeat, raw, view="low1"):
    name, _ = dense_case(view)
    config = freeze(raw)
    with exclusive(config["mutex_timeout_s"]), TemporaryDirectory(dir=ROOT/"Saved/Temp/Tests") as scratch:
        snapshot(raw)
        counts = calibration()
        save(raw/"calibration.json", counts)
        check_counters(counts)
        info = check_build(package, raw, "source")
        meta = read(temp/"probe.json")
        require(meta["version"] == info["Version"] and meta["original"] == info["Files"][EXE]
                and meta["changed"] == [EXE] and meta["instrumentation"][HEADER.name] == sha(HEADER)
                and meta["instrumentation"][Path(__file__).name] == sha(Path(__file__)), "probe mismatch")
        require(info == read(repeat/"before-BuildInfo.json") == read(repeat/"after-BuildInfo.json"), "repeat version")
        blobs = scale.fixture(package/"RidgeRide/Maps", 1000, "dense", legacy=None)
        require({k:digest(v) for k,v in blobs.items()} == fixtures(repeat), "fixtures")
        save(raw/"plan.json", dict(order=ORDER, view=view, hashes=fixtures(repeat), probe=meta,
                                   machine=perf_placement.capture()))
        for label, folder in (("control", package), ("probe", temp/"Probe")):
            install = shutil.copytree(folder, Path(scratch)/label, ignore=shutil.ignore_patterns("Profile","Saved"))
            for file, expected in info["Files"].items():
                if label == "probe" and file == EXE:
                    expected = meta["probe"]
                require(sha(install/file).lower() == expected.lower(), file)
            for file, blob in blobs.items():
                (install/"RidgeRide/Maps"/file).write_bytes(blob)
        for key in ORDER:
            label = key.split("-")[1]
            root = raw/key
            root.mkdir()
            for seat in (1, 2):
                file = f"input-{seat}.csv"
                shutil.copyfile(repeat/file, root/file)
            save(root/"start.json", dict(qpc=time.perf_counter(), exe=sha(Path(scratch)/label/EXE)))
            _, elapsed = scale.launch(Path(scratch)/label, root/name, "Solo", view)
            print(key, round(elapsed,3), flush=True)
        require(info == check_build(package,raw,"after"), "build changed")
        save(raw/"machine-after.json", perf_placement.capture())


def bucket(row, count):
    start, end = int(row["cpu"]), int(row["end_cpu"])
    require(0 <= start < count and 0 <= end < count and int(row["thread_cycles"]) > 0
            and float(row["outer_us"]) >= float(row["qpc_us"]) >= float(row["us"])-.2
            and int(row["dpc_queued"]) >= 0 and int(row["switches"]) >= 0, "counter window")
    if int(row["switches"]) or start != end:
        return "switch_or_move"
    return "queued" if int(row["dpc_queued"]) else "neither"


def summarize(rows):
    # Keep every row. Same-step controls are descriptive only.
    controls = defaultdict(list)
    for r in rows:
        if r["bucket"] == "neither":
            controls[r["step"]].append(float(r["us"]))
    for r in rows:
        group = controls[r["step"]]
        r.update(peer_count=len(group), peer_median_us=statistics.median(group) if group else "")
    result = {}
    for key in ("neither", "queued", "switch_or_move"):
        group = [r for r in rows if r["bucket"] == key]
        slow = [r for r in group if r["slow"]]
        result[key] = dict(count=len(group), slow=len(slow), empty_slow=sum(int(r["candidates"]) == 0 for r in slow),
                           slow_cpu0=sum(int(r["cpu"]) == 0 for r in slow))
    return result


def audit(raw, repeat, out, view="low1"):
    name, spec = dense_case(view)
    out.mkdir(parents=True)
    plan = read(raw/"plan.json")
    interrupts = plan["probe"]["instrumentation"][HEADER.name] == windows.INTERRUPT_HEADER
    n = check_counters(read(raw/"calibration.json"), interrupts)
    require(plan.get("view", view) == view and plan["order"] == ORDER and plan["hashes"] == fixtures(repeat), "plan")
    info = read(raw/"source-BuildInfo.json")
    require(info == read(raw/"after-BuildInfo.json") == read(repeat/"before-BuildInfo.json")
            == read(repeat/"after-BuildInfo.json"), "repeat version")
    meta = plan["probe"]
    machine = windows.topology(plan, raw, n, sha(HEADER))
    intervals, empty = [], []
    require(meta["original"] == info["Files"][EXE] and meta["version"] == info["Version"]
            and meta["changed"] == [EXE] and meta["probe"].upper() != meta["original"].upper(), "probe")
    anchor = stress.verify_row(repeat/name, spec)[0]
    display = stress.check_display(repeat/name, view)
    base = read_table(repeat/name/"Saved/scale-steps.csv")
    issues, samples, steps = set(), [], []
    last = 0
    for key in ORDER:
        label = key.split("-")[1]
        dest = raw/key/name
        start, run = read(dest.parent/"start.json"), read(dest/"run.json")
        exe = meta["probe" if label == "probe" else "original"]
        check_command(dest, label, view)
        require(last < start["qpc"] <= run["launch"] < run["exit"]
                and start["exe"].upper() == exe.upper(), f"order {key}")
        last = run["exit"]
        for seat in (1, 2):
            f = f"input-{seat}.csv"
            require((dest.parent/f).read_bytes() == (repeat/f).read_bytes(), f"input {key}")
        row = stress.verify_row(dest, spec)[0]
        require(all(row[k] == anchor[k] for k in ("native_sha","queries_sha","states_sha","contacts","blocks","quality","nanite"))
                and stress.check_display(dest, view) == display, f"drift {key}")
        data = read_table(dest/"Saved/scale-steps.csv")
        require(len(data) == len(base) == 480 and all(a[k] == b[k] for a,b in zip(data,base)
                for k in b if k != "us"), f"steps {key}")
        flags = stress.flags(row)
        monitor = cpu(dest)
        if monitor["missing"]:
            flags.add("missing")
        issues.update(flags)
        samples.append(dict(key=key, label=label, p95_us=row["p95_us"], budget_us=row["budget_us"],
                            over=int("over_budget" in flags), cpu=monitor))
        path = dest/"Saved/dispatch.csv"
        require(path.exists() == (label == "probe"), f"instrumentation {key}")
        detail = dest/"Saved/dispatch-windows.csv"
        require(detail.exists() == (machine is not None and label == "probe"), f"counter evidence {key}")
        if label == "control":
            continue
        dispatch = read_table(path)
        require(len(dispatch) == 480 and len({r["thread"] for r in dispatch}) == 1, f"thread {key}")
        if machine:
            placement = list(perf_placement.join(data, read_table(dest/"Saved/scale-cores.csv"), machine))
            measured, blanks = windows.verify(key, run, machine, placement, dispatch, read_table(detail), interrupts)
            intervals.extend(measured)
            empty.extend(blanks)
        for index, (a,b) in enumerate(zip(data,dispatch)):
            require(a["step"] == b["step"] and set(a).intersection(b) == {"step"}, f"alignment {key}")
            s = a | b
            group = bucket(s,n)
            if machine:
                # A CPU change at either pair of endpoints must remain visible.
                s["probe_bucket"] = group
                group = measured[index]["group"]
            if int(s["step"]) > 120:
                steps.append(dict(key=key, **s, bucket=group, slow=int(float(s["us"]) > float(row["budget_us"]))))
    require(len(steps) == 32*360, "coverage")
    groups = summarize(steps)
    if machine:
        windows.report(intervals, empty, out)
    write_table(out/"runs.csv", samples)
    write_table(out/"steps.csv", steps)
    result = dict(**verdict(issues), diagnostic_only=True, version=info["Version"], groups=groups,
                  over={k:sum(r["over"] for r in samples if r["label"] == k) for k in ("probe","control")})
    if machine:
        result["endpoint_changes"] = sum(r["bucket"] != r["probe_bucket"] for r in steps)
    save(out/"result.json", result)
    print(result)
    return result["code"]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_subparsers(dest="mode", required=True)
    for mode, names in [("build","package temp"), ("run","package temp repeat out"), ("audit","raw repeat out"),
                        ("impact","raw repeat out")]:
        sub = modes.add_parser(mode)
        if mode != "build":
            sub.add_argument("--view", choices=VIEWS, default="low1")
        for name in names.split():
            sub.add_argument(name, type=lambda value: Path(value).resolve())
    args = parser.parse_args()
    if args.mode == "build":
        build(args.package, args.temp)
    elif args.mode == "run":
        collect(args.package, args.temp, args.repeat, args.out, args.view)
        sys.exit(audit(args.out,args.repeat,args.out/"Report",args.view))
    elif args.mode == "impact":
        from perf_dispatch_impact import report
        args.out.mkdir(parents=True)
        code = audit(args.raw, args.repeat, args.out/"Audit", args.view)
        report(args.raw, args.out/"Audit", args.out, dense_case(args.view)[0])
        sys.exit(code)
    else:
        sys.exit(audit(args.raw,args.repeat,args.out,args.view))
