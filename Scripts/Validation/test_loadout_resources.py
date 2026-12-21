"""Packaged G25 loadout menu, start, swap, process memory and read counters."""
import argparse
import ctypes as c
from datetime import datetime, timezone
from pathlib import Path
import re
import shutil
import sys
import threading
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_world_baseline import check_build, read_table, require, run, write_table
from perf_rules import read, save
import test_loadout_replay as swaps
from perf_windows import Monitor, Reader, checked, kernel, ptr
from perf_judge import judge, paired, stats

CASES = {
    "Solo": ("RidgeLoadout.Solo.Skis", [("Rider01", "Bike01", "Ski04")]),
    "Split": ("RidgeSnow.Selection.Local", [("Rider01", "Bike02", "Snowboard14"), ("Rider11", "Bike01", "Ski02")]),
}
MIB = 1 << 20


class GPUValue(c.Structure):
    _fields_ = [("name", c.c_wchar_p), ("status", c.c_ulong), ("value", c.c_int64)]


def gpu_usage(query, counter, pid):
    pdh = c.windll.pdh
    checked(pdh.PdhCollectQueryData(query))
    size, count = c.c_ulong(), c.c_ulong()

    def fetch(buf):
        return pdh.PdhGetFormattedCounterArrayW(counter, 0x400, c.byref(size), c.byref(count), buf)

    status = fetch(None)
    if status & 0xffffffff != 0x800007d2:  # PDH_MORE_DATA
        checked(status)
    buf = c.create_string_buffer(size.value)
    checked(fetch(buf))
    values = c.cast(buf, c.POINTER(GPUValue))
    samples = [values[n].value for n in range(count.value)
               if values[n].name.startswith(f"pid_{pid}_") and values[n].status in (0, 1)]
    return sum(samples) if samples else None


def sample(done, rows, errors):
    reader = Reader()
    kernel.OpenProcess.restype = ptr
    query, counter = ptr(), ptr()
    pdh = c.windll.pdh
    try:
        checked(pdh.PdhOpenQueryW(None, 0, c.byref(query)))
        checked(pdh.PdhAddEnglishCounterW(query, r"\GPU Process Memory(*)\Local Usage", 0, c.byref(counter)))
        while not done.wait(.05):
            for pid, (identity, _, name, _) in reader.processes().items():
                if name.casefold() != "ridgeride.exe":
                    continue
                handle = ptr(kernel.OpenProcess(0x410, False, pid))
                if not handle:
                    continue
                try:
                    io = (c.c_uint64*6)()
                    mem = (c.c_uint64*10)()
                    if not (kernel.GetProcessIoCounters(handle, c.byref(io)) and
                            kernel.K32GetProcessMemoryInfo(handle, c.byref(mem), c.sizeof(mem))):
                        continue
                    try:
                        gpu = gpu_usage(query, counter, pid)
                    except OSError as ex:
                        errors.append(str(ex))
                        gpu = None
                    rows.append(dict(utc=time.time(), identity=identity, read_ops=io[0], read_bytes=io[3],
                                     peak_bytes=mem[1], working_bytes=mem[2], local_gpu_bytes=gpu))
                finally:
                    kernel.CloseHandle(handle)
    except Exception as ex:
        errors.append(str(ex))
    finally:
        if query:
            pdh.PdhCloseQuery(query)


def launch(pkg, path, case, flush_menu_log):

    def runner(*args, **kwargs):
        done, rows, errors = threading.Event(), [], []
        thread = threading.Thread(target=sample, args=(done, rows, errors))
        thread.start()
        try:
            if case == "Swap":
                marker = path/"Saved/Temp/RideInputFixture.enable"
                marker.parent.mkdir(parents=True)
                marker.touch(exist_ok=False)
            Monitor(path)(*args, **kwargs)
        finally:
            done.set()
            thread.join()
            tree = read(path/"run.json")["game_tree"]
            samples = [r for r in rows if r["identity"] in tree]
            save(path/"counter-errors.json", errors)
            require(samples, "No process samples")
            write_table(path/"process.csv", samples)
    if case == "Swap":
        path = path/"swap"
        case_root = path.parent
        case_root.mkdir(parents=True)
        for seat in (1, 2):
            text = "".join(f"{s},{a},{v}\n" for s, a, v in swaps.buttons("swap", seat))
            (case_root/f"swap{seat}.csv").write_text("step,action,value\n"+text, encoding="ascii")
        opts = ["--scene", "CollisionLab", "--mode", "free", "--quick_start", "2",
                "--p1_rider", "Rider11", "--p2_rider", "Rider01", "--p1_vehicle", "Snowboard02", "--p2_vehicle", "Ski02",
                "--initial_speed", "25", "--spawn_xyz", "-8,0,0", "--spawn_yaw", "0",
                "--enable_debug_hud", "1", "--fps_limit", "0", "--replay", str(case_root/"swap{seat}.csv"),
                "-seconds=6", "-LogCmds=LogRideInputFixture Verbose,LogRideBaseline Verbose"]
        run(pkg, path, opts, runner=runner)
        return
    selector = CASES[case][0]
    # UE automation can terminate before its buffered final status reaches
    # the log. Keep diagnostic rounds separate and require the same exit marker.
    extra = ["-forcelogflush"] if flush_menu_log else []
    run(pkg, path, ["--scene", "RideLab", "--mode", "free", *extra, "-LogCmds=LogRideBaseline Verbose",
                    f"-ExecCmds=Automation RunTests {selector};Quit", "-TestExit=Automation Test Queue Empty"], runner=runner)


def stamp(log, label):
    line = next(line for line in log.splitlines() if label in line and line.startswith("["))
    return datetime.strptime(line[1:24], "%Y.%m.%d-%H.%M.%S:%f").replace(tzinfo=timezone.utc).timestamp()


def menu_metrics(log, case):
    selector, chosen = CASES[case]
    require(log.count("Test Completed. Result={Success}") == 1 and "EXIT CODE: 0" in log and
            re.search(r"Test Completed\. Result=\{Success\} .*?Path=\{" + re.escape(selector) + r"\}", log), case)
    start = stamp(log, "Test Started.")
    joined = "/split/" if case == "Split" else "/"
    proxies = []
    for seat, (body, cycle, gear) in enumerate(chosen, 1):
        require(log.count(f"RidgeLoadout seat={seat} rider={body} bike={cycle} equipment={gear} ") == 1, case)
        proxies.append(stamp(log, f"Ridge preview {body}{joined}{gear}: Nanite enabled="))
    ready = stamp(log, f"RidgeReady scene=RideLab seat={len(chosen)} ")
    require(start <= min(proxies) <= max(proxies) <= ready and
            log.count("RidgeReady scene=RideLab ") == len(chosen), case)
    return dict(preview_ms=round((max(proxies)-start)*1000), ready_ms=round((ready-start)*1000)), start, ready


def ride_metrics(path, log):
    actual, _ = swaps.evidence(path.parent, "swap", swaps.BASE["swap"], {})
    swaps.judge("swap", actual)
    world = path/"Saved/Reports/Tests/WorldData"
    load, = read_table(world/"load.csv")
    require((load["width"], load["height"], load["hook"]) == ("1600", "900", "1"), str(path))
    frames = read_table(world/"frames.csv")
    gaps = [(int(a["steps"]), int(b["steps"]), float(b["draw_ms"])-float(a["draw_ms"]))
            for a,b in zip(frames, frames[1:])]
    require(gaps and gaps[-1][1] >= swaps.END and all(a <= b and dt > 0 for a,b,dt in gaps), "draw coverage")
    hot = stats([dt for a,b,dt in gaps if b >= 121 and a < swaps.END])
    steps = read_table(world/"steps.csv")[120:swaps.END]
    result = dict(ready_ms=float(load["ready_ms"]), draw_ms=float(frames[0]["draw_ms"]),
                  frame_ms_p95=hot["p95"], frame_ms_p99=hot["p99"], frame_ms_max=hot["maximum"],
                  us_p95=stats([float(x["us"]) for x in steps])["p95"],
                  malloc=sum(int(x["malloc"]) for x in steps), realloc=sum(int(x["realloc"]) for x in steps))
    for when in (290, 350, 430):
        # Include intervals straddling each boundary even if a slow frame covers the entire window.
        result[f"max_{when}_ms"] = max(dt for a,b,dt in gaps if b >= when-12 and a < when+12)
    return result, stamp(log, "RidgeCatalog protocol="), stamp(log, "RidgeReady scene=CollisionLab seat=2 ")


def measure(path, case, versions):
    if case == "Swap":
        path = path/"swap"
    log = (path/"game.log").read_text(encoding="utf-8-sig")
    identity = " ".join(f"{k}={versions[k]}" for k in ("protocol", "rules", "equipment", "appearance"))
    require(log.count("RidgeCatalog " + identity + " items=") == 1, f"wrong catalog: {path}")
    data = read(path/"run.json")
    require(data["returncode"] == 0 and not data["survivors"] and "Creating D3D12 RHI" in log and
            not re.search(r"Fatal error:|Ensure condition failed|LogTemp: Error:|Result=\{Fail|"
                          r"Failed to compile Material|missing usage flag Nanite|Failed to find package", log), str(path))
    pid, = re.findall(r"RideSession pid=(\d+) ", log)
    samples = [row for row in read_table(path/"process.csv")
               if row["identity"] in data["game_tree"] and row["identity"].split("@")[0] == pid]
    require(samples and not read(path/"counter-errors.json"), f"counters: {path}")
    metrics, start, ready = ride_metrics(path,log) if case == "Swap" else menu_metrics(log,case)
    # UE wall-clock log resolution is 1 ms. Use the most recent observation at/before a boundary.
    first, last = [next(x for x in reversed(samples) if float(x["utc"]) <= t) for t in (start, ready)]
    metrics.update(read_mib=int(samples[-1]["read_bytes"])/MIB,
                   read_to_ready_mib=(int(last["read_bytes"])-int(first["read_bytes"]))/MIB,
                   peak_mib=max(int(x["peak_bytes"]) for x in samples)/MIB,
                   gpu_mib=max(int(x["local_gpu_bytes"]) for x in samples if x["local_gpu_bytes"])/MIB)
    curve = [dict(ms=round((float(x["utc"])-ready)*1000, 3), **x) for x in samples]
    cpu = read(path/"cpu.json")["external"]
    return metrics, curve, dict(cpu_mean=cpu["mean_pct"], cpu_peak=cpu["peak_pct"], cpu_errors=len(data["errors"]))


# Only the established G13 budgets are judged. No new threshold for process reads or video memory.
METRICS = dict(preview_ms="draw_ms", ready_ms="ready_ms", peak_mib="peak_mib",
               draw_ms="draw_ms", frame_ms_p95="frame_ms_p95", us_p95="us_p95")
BATCHES = ("AA", "AAReview", "AB", "ABReview")


def runs(cases, mode):
    for case in cases:
        if mode == "baseline":
            for i in range(6):
                yield case, "", "Base", i, Path(case)/str(i)
            continue
        for batch in (BATCHES if mode == "full" else ("AB",)):
            for i in range(6):
                sides = ["A", "B"]
                if (i + int(batch.endswith("Review"))) % 2:
                    sides.reverse()
                for side in sides:
                    yield case, batch, side, i, Path(case)/batch/f"{i}{side}"


def previous_inputs(base, previous):
    require(all(base[k] == previous[k] for k in ("Versions", "Engine", "Configuration")), "different environments")
    changed = {k for k in set(base["Files"]) | set(previous["Files"])
               if base["Files"].get(k) != previous["Files"].get(k)}
    binary = "RidgeRide/Binaries/Win64/RidgeRide.exe"
    require(binary in changed and changed <= {binary, "DataContract.pb", "RidgeRide/Content/Paks/RidgeRide-Windows.pak"},
            "cross-version inputs or IoStore changed")


def collect(out, config, package, expanded, previous):
    save(out/"plan.json", config)
    base = check_build(package, out, "Base")
    if expanded:
        extra = check_build(expanded, out, "Expanded")
        require(base["Version"] == extra["BaseVersion"] and
                base["Files"][swaps.CATALOG] != extra["Files"][swaps.CATALOG], "expansion")
        require(base["Files"].keys() == extra["Files"].keys() and
                {f for f, digest in base["Files"].items() if digest != extra["Files"][f]} == {swaps.CATALOG},
                "expansion must change only Loadouts.pb")
    if previous:
        previous_inputs(base, check_build(previous, out, "Previous"))
    failures = []
    for case, batch, side, i, path in runs(config["cases"], config["mode"]):
        active = package
        if batch.startswith("AB"):
            if expanded and side == "B":
                active = expanded
            if previous and side == "A":
                active = previous
        print(active.name, path, flush=True)
        try:
            launch(active, out/path, case, config["flush_menu_log"])
        except Exception as ex:
            failures.append(dict(path=str(path), error=str(ex)))
    if failures:
        save(out/"failures.json", failures)


def audit(raw, out, reference):
    config = read(raw/"plan.json")
    require(config["mode"] in ("baseline", "paired", "full") and config["cases"], "unknown plan")
    packages = [read(raw/"Base-BuildInfo.json")]
    previous = read(raw/"Previous-BuildInfo.json") if config.get("cross_version") else None
    if previous:
        require(config["mode"] == "full" and config["cases"] == ["Swap"] and
                reference and previous == read(reference/"Base-BuildInfo.json"), "previous package differs from reference")
        previous_inputs(packages[0], previous)
    elif config["mode"] != "baseline":
        packages.append(read(raw/"Expanded-BuildInfo.json"))
    base = packages[0]["Version"]
    extra = packages[1]["Version"] if len(packages) > 1 else None
    rows, samples, curve, errors, differences = [], {}, [], [], []
    target = None
    code = 0
    if reference and "Swap" in config["cases"]:
        target, _ = swaps.evidence(reference/"Swap/0", "swap", swaps.BASE["swap"], {})
        swaps.judge("swap", target)
    for case, batch, side, i, path in runs(config["cases"], config["mode"]):
        info = packages[0]
        if batch.startswith("AB"):
            if previous and side == "A":
                info = previous
            elif extra and side == "B":
                info = packages[1]
        version = info["Version"]
        key = dict(case=case, batch=batch, side=side, run=i, version=version, folder=str(path))
        try:
            metrics, process, cpu = measure(raw/path, case, info["Versions"])
            if case == "Swap":
                current, _ = swaps.evidence(raw/path, "swap", swaps.BASE["swap"], {})
                if target is None:
                    target = current
                diff = swaps.first_difference(target, current)
                if diff:
                    differences.append(dict(**key, **diff))
                    code |= 1
                if metrics["malloc"] or metrics["realloc"]:
                    code |= 1
            rows.append(dict(**key, **cpu, **metrics))
            curve.extend(dict(**key, **point) for point in process)
            if i:
                for metric, value in metrics.items():
                    samples.setdefault((case, metric, batch, side), []).append(value)
        except Exception as ex:
            code |= 1 if isinstance(ex, ValueError) else 4
            errors.append(dict(**key, error=str(ex)))
    if rows:
        fields = dict.fromkeys(k for row in rows for k in row)
        write_table(out/"runs.csv", [fields | row for row in rows])
        write_table(out/"curve.csv", curve)
    if differences:
        write_table(out/"first.csv", differences)
    summary, decisions, evidence = [], [], {}
    for (case, metric, batch, side), values in samples.items():
        if len(values) != 5:
            code |= 4
            continue
        summary.append(dict(case=case, metric=metric, batch=batch, side=side, **stats(values)))
        if side != "A" or batch != "AB" or metric not in METRICS:
            continue
        pairs = {}
        for label in BATCHES:
            a,b = (samples.get((case, metric, label, k), []) for k in "AB")
            if len(a) == len(b) == 5:
                pairs[label] = paired(a, b, METRICS[metric])
        evidence[f"{case}.{metric}"] = pairs
        if config["mode"] == "full":
            result = judge([pairs[k] for k in BATCHES[:2] if k in pairs],
                           [pairs[k] for k in BATCHES[2:] if k in pairs])
            decisions.append(dict(case=case, metric=metric, **result))
            code |= result["code"]
    if summary:
        write_table(out/"summary.csv", summary)
    if decisions:
        save(out/"decisions.json", decisions)
    if evidence:
        save(out/"pairs.json", evidence)
    if (raw/"failures.json").exists():
        errors.extend(read(raw/"failures.json"))
        code |= 1
    result = dict(**config, base=base, expanded=extra, raw=str(raw), reference=str(reference or ""),
                  judged=config["mode"] == "full", count=len(rows), errors=errors, differences=len(differences), code=code)
    if previous:
        result["previous"] = previous["Version"]
    save(out/"result.json", result)
    print(result, flush=True)
    return code


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--package", type=Path)
    source.add_argument("--from-raw", type=Path)
    parser.add_argument("--previous", type=Path, help="cross-version Swap only, previous A against current B")
    parser.add_argument("--expanded", type=Path, help="paired inventory, using the same Cook")
    parser.add_argument("--full", action="store_true", help="AA, AAReview, AB and ABReview with G13 decisions")
    parser.add_argument("--reference", type=Path, help="original single-package G25 run for step parity")
    parser.add_argument("--flush-menu-log", action="store_true", help="separate cohort with UE -forcelogflush on menu tests")
    parser.add_argument("--cases", nargs="+", choices=[*CASES, "Swap"])
    args = parser.parse_args()
    if args.from_raw and (args.previous or args.expanded or args.cases or args.full or args.flush_menu_log):
        parser.error("raw plan fixes cases, packages and rounds")
    if args.previous and (args.expanded or not args.full or args.cases != ["Swap"] or not args.reference):
        parser.error("--previous needs --full --cases Swap --reference and excludes --expanded")
    if args.full and not (args.expanded or args.previous):
        parser.error("--full requires --expanded")
    out = args.out.resolve()
    out.mkdir(parents=True)
    if args.package:
        cfg = dict(mode="full" if args.full else "paired" if args.expanded else "baseline",
                   cases=args.cases or [*CASES, "Swap"], flush_menu_log=args.flush_menu_log)
        if args.previous:
            cfg["cross_version"] = True
        shutil.copy2(__file__, out/"runner.py")
        collect(out, cfg, args.package.resolve(), args.expanded.resolve() if args.expanded else None,
                args.previous.resolve() if args.previous else None)
    return audit(args.from_raw or out, out, args.reference)


if __name__ == "__main__":
    sys.exit(main())
