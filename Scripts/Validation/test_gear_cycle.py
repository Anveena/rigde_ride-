"""G25. Run isolated viewport requests, swaps and real-screen loadout probes."""
import argparse
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from perf_rules import read, save
from test_world_baseline import check_build, read_table, require, run, write_table
from perf_live import launch, quality
from test_loadout_replay import buttons

CASES = {
    "Requests": ("RidgeGear.Requests", "--scene RideLab --mode free --quick_start 0"),
    "Display": ("RidgeDisplay.Loadout", "--scene CollisionLab --mode free --quick_start 2 --p1_vehicle Snowboard01 "
                "--p2_vehicle Ski02 --p2_rider Rider11 --start_gate 1"),
    "Solo": ("RidgeLoadout.Solo.Skis", "--scene RideLab --mode free"),
    "Split": ("RidgeSnow.Selection.Local", "--scene RideLab --mode free"),
}


def audit_case(path, name):
    log = (path/"game.log").read_text(encoding="utf-8-sig")
    require(read(path/"run.json")["returncode"] == 0 and "Creating D3D12 RHI with Max Feature Level SM6" in log and
            not re.search(r"Fatal error:|Ensure condition failed|LogTemp: Error:|Result=\{Fail|Failed to compile Material|"
                          r"missing usage flag Nanite|Failed to find package", log), name)
    require(re.findall(r"Result=\{Success\} Name=\{[^}]+\} Path=\{([^}]+)\}", log) == [CASES[name][0]], name)
    if name == "Requests":
        rows = read_table(path/"Saved/gear-cycle.csv")
        require([(int(r["round"]), int(r["stage"])) for r in rows] ==
                [(0, 0)] + [(i, j) for i in range(5) for j in (2, 3, 4, 5, 6)], "missing menu samples")
        for r in rows:
            if r["stage"] in ("0", "6"):
                require(r["roots"] == "1" and r["meshes"] == "0", "unreleased meshes")
            if r["stage"] == "3":
                require(r["meshes"] == "3", "unexpected mesh set")
        require("denied=1" in log and "GearRelease world=2 cancelled=1" in log, "negative controls")
        return dict(cycles=5, samples=len(rows))
    if name == "Display":
        rows = read_table(path/"Saved/ride-display.csv")
        for i in range(1, 5):
            require((path/f"Saved/Gear{i}.png").stat().st_size > 0, "missing late-frame capture")
            frames = []
            for seat in (1, 2):
                subset = [r for r in rows if int(r["round"]) == i and int(r["seat"]) == seat]
                require(len(subset) >= 12 and any(r["rendered"] == "1" for r in subset) and
                        all(r["swap"] == r["target"] and float(r["height_px"]) >= 12 and
                            float(r["contact_error_cm"]) <= .05 for r in subset), "swap or proxy")
                require(subset[-1]["detail"] == "1" and subset[-1]["held"] == "8", "late detail")
                frames.append([(r["frame"], r["step"]) for r in subset])
            require(frames[0] == frames[1], "different seat frames")
        return dict(samples=len(rows), maxErrorCm=max(float(r["contact_error_cm"]) for r in rows),
                    minHeightPx=min(float(r["height_px"]) for r in rows))
    return dict(seats=log.count("RidgeReady scene=RideLab"))


def options(dest, seats):
    for seat in range(1, seats+1):
        records = "".join(f"{step},{action},{value}\n" for step, action, value in buttons("swap", seat))
        (dest/f"swap{seat}.csv").write_text("step,action,value\n"+records, encoding="ascii")
    opts = ["--scene", "CollisionLab", "--mode", "free", "--quick_start", str(seats),
            "--p1_rider", "Rider11", "--p1_vehicle", "Snowboard02", "--initial_speed", "25",
            "--spawn_xyz", "-8,0,0", "--spawn_yaw", "0", "--replay", str(dest/("swap{seat}.csv" if seats == 2 else "swap1.csv"))]
    if seats == 2:
        opts.extend(["--p2_vehicle", "Ski02"])
    return opts


def screen(pkg, path, seats, pressure):
    if pkg:
        launch(pkg, path, seats, pressure, 8, fixture_options=options, overhead=True)
    log = (path/"game.log").read_text(encoding="utf-8-sig")
    require(read(path/"launch.json")["settings"] == quality(pressure) and
            read(path/"run.json")["returncode"] == 0 and 'r.SetRes = "3840x2160f"' in log and
            "Creating D3D12 RHI with Max Feature Level SM6" in log and log.count("RidgeReady scene=") == seats and
            not re.search(r"Fatal error:|Ensure condition failed|LogTemp: Error:|GearFailed|denied=1", log), str(path))
    root = path/"Saved/Reports/Tests/WorldData"
    frames = read_table(root/"frames.csv")
    steps = read_table(root/"steps.csv")
    require(int(frames[-1]["steps"]) >= 620 and len(steps) >= 620, "short run")
    load, = read_table(root/"load.csv")
    # Load.csv captures the very first draw, before UE applies the fullscreen
    # request. Keep that measurement, and verify each actual change on screen.
    require(load["hook"] == "1", "allocation hook")
    for seat in range(1, seats+1):
        delivered = [(int(step), k) for step, k in re.findall(rf"RideDisplay seat={seat} step=(\d+) id=(\w+)", log)]
        expected = "Snowboard02" if seat == 1 else "Ski02"
        switches = [(290, "Bike01")] if seat == 1 else [(350, "Bike01"), (430, "Ski02")]
        require(delivered and 0 <= delivered[0][0] < 290 and delivered[0][1] == expected and
                len(delivered) == len(switches)+1, f"seat {seat} initial display")
        for (start, kind), (step, actual) in zip(switches, delivered[1:]):
            require(start <= step < start+8 and actual == kind and
                    f"GearView seat={seat} step={step} width=3840 height=2160" in log,
                    f"seat {seat} swap or 4K at step {step}")
    require(not any(int(r[k]) for k in ("malloc", "realloc") for r in steps[120:620]), "hot allocations")
    return dict(firstWidth=load["width"], firstHeight=load["height"], swapWidth=3840, swapHeight=2160,
                seats=seats, shadow=4 if pressure else 3, frames=len(frames), steps=len(steps),
                hotMalloc=sum(int(r["malloc"]) for r in steps[120:620]),
                hotRealloc=sum(int(r["realloc"]) for r in steps[120:620]))


def main():
    p = argparse.ArgumentParser()
    p.add_argument("out", type=Path)
    source = p.add_mutually_exclusive_group(required=True)
    source.add_argument("--package", type=Path)
    source.add_argument("--from-raw", type=Path)
    p.add_argument("--screen", action="store_true")
    args = p.parse_args()
    out = args.out.resolve()
    out.mkdir(parents=True)
    pkg = args.package.resolve(strict=True) if args.package else None
    raw = args.from_raw.resolve(strict=True) if args.from_raw else out
    info = check_build(pkg, out, "base") if pkg else read(raw/"base-BuildInfo.json")
    results, errors = {}, {}
    for name, (selector, flags) in CASES.items():
        if args.screen:
            break
        try:
            if pkg:
                run(pkg, out/name, flags.split()+[f"-ExecCmds=Automation RunTests {selector};Quit",
                                                "-TestExit=Automation Test Queue Empty"])
            results[name] = audit_case(raw/name, name)
        except Exception as exc:
            errors[name] = repr(exc)
        print(name, results.get(name, errors.get(name)), flush=True)
    if args.screen:
        for seats in (1, 2):
            for pressure in (False, True):
                name = f"Seats{seats}Shadow{4 if pressure else 3}"
                try:
                    results[name] = screen(pkg, raw/name, seats, pressure)
                except Exception as exc:
                    errors[name] = repr(exc)
                print(name, results.get(name, errors.get(name)), flush=True)
        if results:
            write_table(out/"screen.csv", list(results.values()))
    save(out/"result.json", dict(version=info["Version"], results=results, errors=errors))
    return int(bool(errors))


if __name__ == "__main__":
    sys.exit(main())
