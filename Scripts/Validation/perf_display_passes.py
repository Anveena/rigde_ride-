"""P00-G28. UE 5.9 graphics-queue diagnostics. Never a replacement for EndDraw acceptance."""
import argparse
import csv
import math
from pathlib import Path
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import perf_display as display
from test_world_baseline import distribution, require, write_table, WARMUP, END

STAGES = ("GPU/ShadowDepths", "GPU/Prepass", "GPU/Basepass")
COUNTS = ("RHI/DrawCalls", "RHI/PrimitivesDrawn", "GPUSceneInstanceCount",
          "DrawCall/ShadowDepths", "DrawCall/Prepass", "DrawCall/Basepass")
THREADS = ("GameThreadTime", "RenderThreadTime")
REQUIRED = (*THREADS, "GPUTime", *STAGES, *COUNTS)
RADIUS = 4


def capture_rows(dest, commands, seats=1):
    paths = list((dest/"Saved/Profiling/CSV").glob("*.csv"))
    require(len(paths) == 1, f"expected one engine CSV in {dest}")
    cmd = (dest/"command.txt").read_text(encoding="utf-8-sig")
    opts = subprocess.list2cmdline([*display.options(dest.parent, True, seats), *commands, "-RenderOffscreen", "-windowed",
                                    "-ResX=1600", "-ResY=900", "-unattended", "-nosound", "-NoSplash", "-NoP4",
                                    f"-UserDir={dest}", f"-abslog={dest/'game.log'}"])
    require(cmd.endswith(" "+opts) and cmd.count("--scene ") == 1, "changed replay or profiling options")
    # Startup PSO events can exceed Python's default single-field limit.
    limit = csv.field_size_limit(8*1024*1024)
    try:
        with paths[0].open(encoding="utf-8-sig", newline="") as f:
            first, *rows, header, footer = csv.reader(f)
    finally:
        csv.field_size_limit(limit)
    require(len(rows) == display.GPU_FRAMES and first == header[:len(first)]
            and footer[:2] == ["[HasHeaderRowAtEnd]", "1"], "incomplete CSV")
    # UE embeds quoted exec commands in the final CSV field without escaping
    # nested quotes. Recover exactly the commas from the known schedule.
    require(footer.count("[commandline]") == 1, "missing command metadata")
    pos = footer.index("[commandline]")+1
    args = ",".join(footer[pos:pos+1+sum(c.count(",") for c in commands)])
    for command in commands:
        require(command.split("=",1)[1] in args, "unexpected CSV schedule")
    require(" ".join(display.GPU_OPTIONS) in args and str(dest) in args, "wrong CSV source")
    load, = display.read_table(dest/"Saved/Reports/Tests/WorldData/load.csv")
    require((load["width"], load["height"], load["hook"]) == ("1600", "900", "1"), "viewport")
    # UE appends late categories to the header. Never invent a missing counter.
    require(all(len(first) <= len(row) <= len(header) for row in rows), "ragged CSV")
    return header, rows


def profile(dest, *, commands=(), counters=(), seats=1):
    header, rows = capture_rows(dest, commands, seats)
    names = [k for k in header if k.startswith("GPU/") or k in REQUIRED or k in counters or k == "NumInstanceTransformUpdates"]
    require(set(REQUIRED).union(counters) <= set(names) and len(names) == len(set(names)), "missing or duplicate GPU counter")
    indices = [(k, header.index(k)) for k in names]
    return [{k:float(row[j]) for k,j in indices if j < len(row)} for row in rows]


def align(rows, window):
    # Boot capture and viewport indices have the same origin in this workload.
    # Require both independent CPU counters for every draw. No best-fit shifts.
    require(window, "no draws")
    start = window[0]["draw"]
    stop = start+len(window)
    require(start >= RADIUS and stop+RADIUS <= len(rows), "partial profile")
    for i, unit in enumerate(window, start):
        require(set(THREADS) <= rows[i].keys() and float(unit["gpu_ms"]) > 0, "missing unit sample")
        require(i == unit["draw"] and all(math.isclose(rows[i][k], float(unit[u]), abs_tol=.000051, rel_tol=0)
                for k,u in zip(THREADS, ("game_ms", "render_ms"))), f"CPU mismatch at {i}")
    keys = set(rows[start])
    for row in rows[start-RADIUS:stop+RADIUS]:
        require(keys == set(row) and set(REQUIRED) <= keys, "missing pass data")
        require(all(math.isfinite(v) and v >= 0 for v in row.values()) and row["GPUTime"] > 0
                and all(row[k] > 0 for k in STAGES), "invalid GPU sample")
        require(all(row[k].is_integer() for k in COUNTS), "invalid count")
    return rows[start:stop]


def audit(package, controls, singles, output):
    intervals = display.audit(package, controls, singles, output)
    detail, totals, regions, shifts = [], [], [], []
    for case in display.CONTROL + display.SINGLES:
        window = [r for r in intervals if r["case"] == case]
        raw = profile((controls if case in display.CONTROL else singles)/case)
        samples = align(raw, window)
        for r, sample in zip(window, samples):
            detail.append(dict(case=case, draw=r["draw"], steps=r["steps"], interval_ms=r["interval_ms"], **sample))
        for k in samples[0]:
            values = [r[k] for r in samples]
            totals.append(dict(case=case, stat=k, zeros=values.count(0), **distribution(values)))
        for lo in range(WARMUP, END, 60):
            hi = min(lo+60, END)
            # Include every interval once, even if its two step indices coincide.
            part = [s for r,s in zip(window, samples) if lo <= int(r["steps"]) < hi
                    or (hi == END and int(r["steps"]) == END)]
            for k in ("GPUTime", *STAGES):
                regions.append(dict(case=case, start=lo, end=hi, stat=k, **distribution([r[k] for r in part])))
        # EOP counters and the consumer's GPU time need not refer to the
        # same submission. Report all offsets separately, including the unshifted result.
        for shift in range(-RADIUS, RADIUS+1):
            for k in STAGES:
                values = [raw[r["draw"]+shift][k] for r in window]
                shifts.append(dict(case=case, shift=shift, stat=k, **distribution(values)))
    keys = dict.fromkeys(k for r in detail for k in r)
    # A missing category (e.g. Nanite with no Nanite instance) stays blank.
    write_table(output/"passes.csv", [keys | r for r in detail])
    write_table(output/"totals.csv", totals)
    write_table(output/"regions.csv", regions)
    write_table(output/"shifts.csv", shifts)
    print(f"PASS {len(detail)} draws matched by game and render thread times")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("package", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--from-raw", type=Path, nargs=2, metavar=("CONTROLS", "SINGLES"))
    args = parser.parse_args()
    out = args.output.resolve()
    pkg = args.package.resolve()
    if out.exists():
        parser.error("Use a fresh output path.")
    if args.from_raw:
        controls, singles = (p.resolve() for p in args.from_raw)
    else:
        controls, singles = out/"Controls", out/"Singles"
        display.capture(pkg, controls, display.CONTROL, gpu_csv=True)
        display.capture(pkg, singles, display.SINGLES, gpu_csv=True)
    audit(pkg, controls, singles, out/"Audit")
