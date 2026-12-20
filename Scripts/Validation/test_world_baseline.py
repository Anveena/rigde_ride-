"""P0. Run from the project root with UE Python. No changes to the source maps or installed builds."""
import argparse
import csv
from hashlib import file_digest, sha256
import json
import math
from pathlib import Path
import random
import re
import shutil
from statistics import median
import subprocess
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(ROOT / "Scripts/Build"))
import world_objects
import world_messages as wire
from environment import read_json, require

STREAMS = (wire.CATALOG,wire.PHYSICS,*("CollisionLab."+suffix for suffix in wire.STREAMS.values()))
SEED = 20261213
END = 480
WARMUP = 120
CASES = ("empty", "real", "uniform", "dense")
INPUT = "step,action,value\n1,6,1\n260,14,1\n300,14,0\n400,6,0\n"


def digest(data):
    return sha256(data).hexdigest()


def write_table(path, rows):
    with path.open("w", newline="", encoding="utf8") as f:
        writer = csv.DictWriter(f, fieldnames=rows[0])
        writer.writeheader()
        writer.writerows(rows)


def read_table(path):
    with path.open(encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def placement(case):
    if case == "empty":
        return []
    if case == "real":
        return read_json(ROOT / "Assets/Maps/CollisionLab/Placement/Objects.json")
    # Matched IDs, models, yaw, material and geometry. Only spatial density changes.
    rng = random.Random(SEED)
    dx, dy = (1.4, 1.6) if case == "uniform" else (.24, .28)
    return [dict(id=f"Item{i:05d}", object="slab" if i % 10 == 0 else "meadow",
                 positionM=[round(5+(i//50+.5)*dx, 4), round((i%50-24.5)*dy, 4), 0],
                 yaw=rng.choice((0, 90, 180, 270))) for i in range(10000)]


def batch_count(records):
    return len({v["mesh"] for v in records if "mesh" in v})+sum("mesh" not in v for v in records)


def fixture(case, source, temp):
    rows = placement(case)
    path = temp / "Objects.json"
    path.write_text(json.dumps(rows, allow_nan=False), encoding="utf8")
    data = world_objects.profiles()
    world_objects.compile_objects(temp, path.name, data)
    catalog = wire.read_catalog(source,True)
    scene = next(s for s in catalog["scenes"] if s["id"] == "CollisionLab")
    for key in wire.STREAMS:
        if key in scene:
            catalog["files"].remove(scene.pop(key))
    installed = wire.pb.ObjectDirectory.FromString((source/"CollisionLab.objects.pb").read_bytes())
    files = wire.object_files(scene,data,legacy=not installed.HasField("identity_version"))
    catalog["files"].extend(files)
    files[wire.PHYSICS] = (source/wire.PHYSICS).read_bytes()
    files[wire.CATALOG] = wire.catalog_bytes(source,catalog,overrides=files)
    if case == "real":
        for name, content in files.items():
            require(content==(source/name).read_bytes(),f"Real {name} changed")
    meta = dict(case=case, seed=SEED, instances=len(rows), bodies=len(data["bodies"]),
                visuals=len(data["visuals"]), actors=batch_count(data["visuals"]), placement_sha=digest(path.read_bytes()),
                bytes=sum(map(len, files.values())))
    return files, meta


def check_build(package, report, label):
    info = read_json(package / "BuildInfo.json")
    require(info["Configuration"] == "Development" and info["Engine"].startswith("5.9."), label)
    shutil.copyfile(package / "BuildInfo.json", report / f"{label}-BuildInfo.json")
    inventory = []
    for name, expected in info["Files"].items():
        path = package / name
        with path.open("rb") as f:
            actual = file_digest(f, "sha256").hexdigest().upper()
        require(actual == expected, name)
        inventory.append(dict(path=name, bytes=path.stat().st_size, sha256=actual))
    write_table(report / f"{label}-files.csv", inventory)
    return info


def run(package, dest, options, trial=None, *, runner=None):
    dest.mkdir(parents=True)
    if trial:
        folder = dest / "Saved/Temp/ObjectTrial"
        folder.mkdir(parents=True)
        for name, data in trial.items():
            (folder / name).write_bytes(data)
    args = [str(package / "RidgeRide.exe"), *options, "-RenderOffscreen", "-windowed", "-ResX=1600",
            "-ResY=900", "-unattended", "-nosound", "-NoSplash", "-NoP4",
            f"-UserDir={dest}", f"-abslog={dest/'game.log'}"]
    (dest / "command.txt").write_text(subprocess.list2cmdline(args), encoding="utf8")
    if runner is None:
        from perf_windows import Monitor
        runner = Monitor(dest)
    runner(args, cwd=package, timeout=150, check=True, creationflags=subprocess.CREATE_NO_WINDOW)
    log = (dest / "game.log").read_text(encoding="utf-8-sig")
    require("Creating D3D12 RHI with Max Feature Level SM6" in log and "PCD3D_SM6" in log and
            not re.search(r"Fatal error:|Ensure condition failed|LogTemp: Error:|Result=\{Fail|"
                          r"Failed to compile Material|missing usage flag Nanite|Failed to find package", log),
            str(dest))
    return log


def distribution(values):
    values = sorted(values)
    require(values and all(math.isfinite(x) for x in values), "Bad samples")
    return dict(n=len(values), p50=median(values), p95=values[math.ceil(.95*len(values))-1],
                p99=values[math.ceil(.99*len(values))-1], maximum=values[-1], mean=sum(values)/len(values))


def options(report, seats):
    replay = report / ("input-{seat}.csv" if seats == 2 else "input-1.csv")
    return ("--scene CollisionLab --mode free --quick_start {0} --p1_rider Rider01 --vehicle bike "
            "--initial_speed 55 --spawn_xyz 0,0,0 --spawn_yaw 0 --enable_debug_hud 1 --fps_limit 0"
            .format(seats).split() + (["--p2_rider", "Rider01"] if seats == 2 else []) + ["--replay", str(replay)])


def events(log, seats):
    result = [line for line, index in re.findall(r"(RidgeEvent P\d+ #(\d+) [^\r\n]+)", log) if int(index) <= END]
    require(log.count("RidgeReplay 4 events") == seats and log.count("RidgeReady scene=CollisionLab") == seats
            and result, "Missing input/seat/events")
    return "\n".join(result)


def measure(dest, case, seats, rep, visuals, log, *, events_dir=None, event_reader=events):
    root = dest / "Saved/Reports/Tests/WorldData"
    load, = read_table(root / "load.csv")
    actors = {"real":12, "empty":0, "uniform":2, "dense":2}[case]
    if "visuals" in load:
        require(int(load["visuals"])==visuals,f"Missing rendered instances {load}")
    else:
        actors = visuals  # Historical builds used exactly one actor per visual.
    require((int(load["width"]), int(load["height"]), int(load["actors"]), int(load["hook"])) ==
            (1600, 900, actors, 1), f"Viewport, display count or allocation hook: {load}")
    frames = read_table(root / "frames.csv")
    steps = read_table(root / "steps.csv")[:END]
    states = read_table(root / "states.csv")[:END*seats]
    require([int(s["step"]) for s in steps] == list(range(1, END+1)) and len(states) == END*seats, str(dest))
    for i, state in enumerate(states):
        require(int(state["step"]) == int(state["index"]) == 1+i//seats and
                int(state["seat"]) == 1+i%seats and all(math.isfinite(float(v)) for v in state.values()), str(dest))
    timeline = event_reader(log, seats)
    ((events_dir or dest) / "events.txt").write_text(timeline, encoding="utf8")
    ticks = [int(f["steps"]) for f in frames]
    require(ticks == sorted(ticks) and ticks[-1] >= END, "Incomplete viewport samples")
    times = [float(f["draw_ms"]) for f in frames]
    memory = [int(f["working_set_bytes"]) for f in frames
              if 300 <= int(f["steps"]) <= 500 and int(f["working_set_bytes"])]
    require(len(memory) >= 3 and max(memory) <= int(load["peak_bytes"]), "Check process memory samples")
    phases = {k: float(v) for k, v in load.items() if k.endswith("_ms")}
    require(all(math.isfinite(v) and v >= 0 for v in phases.values()) and phases["read_ms"] > 0
            and phases["parse_ms"] > 0 and times[0] >= phases["ready_ms"] > 0, str(phases))
    phases.update(draw_ms=times[0], peak_mib=int(load["peak_bytes"])/2**20, steady_mib=median(memory)/2**20)
    phases["messages_ms"] = sum(phases[k+"_ms"] for k in ("read", "parse", "reference", "convert", "index"))
    identity = dict(case=case, seats=seats, iteration=rep, cache="ordinary" if rep == 0 else "warm")
    row = dict(**identity, **phases, states_sha=digest(json.dumps(states).encode()), events_sha=digest(timeline.encode()))
    data = {"frame_ms": [b-a for a,b,x,y in zip(times,times[1:],ticks,ticks[1:]) if WARMUP <= x and y <= END]}
    for key in ("us", "support", "candidates", "triangles", "malloc", "realloc", "free"):
        data[key] = [float(s[key]) for s in steps[WARMUP:]]
    data["alloc_calls"] = [m+r for m,r in zip(data["malloc"], data["realloc"])]
    require(min(data["frame_ms"]) > 0 and min(data["us"]) > 0, "Invalid clock")
    return row, data


REFERENCE = Path(__file__).resolve().parent / "Fixtures/World"


def reference_build():
    # Immutable exports of P7Baseline704/replay0014 and Gate704/P3, without binaries.
    checks = (REFERENCE / "SHA256SUMS").read_text(encoding="ascii").splitlines()
    require(len(checks) == 9, "Incomplete reference manifest")
    for line in checks:
        expected, name = line.split("  ")
        require(digest((REFERENCE / name).read_bytes()) == expected, name)
    info = read_json(REFERENCE / "0014-BuildInfo.json")
    require(info["Version"] == "Contacts02", "Wrong map reference")
    for name, sha in info["Files"].items():
        if name.endswith(".json") and name.startswith("RidgeRide/Maps/"):
            require(digest((REFERENCE / Path(name).name).read_bytes()).upper() == sha, name)
    return info


def compare_replay(report, expected, *, source=None, output=None):
    recorded = (REFERENCE / "0014-events.txt").read_text(encoding="utf8")
    require(digest(recorded.encode()) == expected["events_sha"], "0014 replay events")
    path = REFERENCE / "0014-smoke.csv"
    original = {int(s["step"]): s for s in read_table(path)}
    current = read_table((source or report / "real-1-1") / "Saved/Reports/Tests/WorldData/states.csv")
    for i in range(WARMUP+1, END+1):
        a, b = original[i], current[i-1]
        for name, key, scale, decimals in (("x_m","x_cm",.01,4), ("y_m","y_cm",.01,4), ("z_m","z_cm",.01,4),
                                           ("speed_kmh","speed_cm_s",.036,4), ("vz_mps","vz_cm_s",.01,4),
                                           ("yaw_deg","yaw_deg",1,3), ("grounded","grounded",1,0)):
            require(abs(float(a[name])-float(b[key])*scale) <= .500001*10**(-decimals), f"0014 step {i} {key}")
    ((output or report) / "0014-parity.txt").write_text(f"PASS steps {WARMUP+1}..{END} at trace precision\n" + recorded)


def paired_render(old, new, report, labels=("reference", "candidate")):
    # Keep the original automation clock and frame sampler for an uninstrumented comparison.
    rows = []
    for rep in range(6):
        for label, package in ([(labels[0], old), (labels[1], new)][::1 if rep%2 == 0 else -1]):
            dest = report / f"render-{label}-{rep}"
            log = run(package, dest, ["--scene", "CollisionLab", "--spawn", "Grass", "--quick_start", "1",
                                      "--enable_debug_hud", "1", "--debug_page", "contact",
                                      f"-RidgeRenderReport={dest/'render'}", "-forcelogflush",
                                      "-ExecCmds=Automation RunTests RidgeRide.World.RenderRide;Quit",
                                      "-TestExit=Automation Test Queue Empty"])
            match = re.search(r"Render frames=(\d+).* steps=(\d+) step_us=([\d.]+)", log)
            values = [float(f["frame_ms"]) for f in read_table(dest / "render.csv")]
            require(match and "Result={Success} Name={RenderRide}" in log and int(match[1]) == len(values), str(dest))
            rows.append(dict(build=label, iteration=rep, steps=int(match[2]), mean_step_us=float(match[3]),
                             **distribution(values)))
            write_table(report / "paired.csv", rows)
            print(dest.name, rows[-1], flush=True)


def snapshot(report):
    for name, args in (("status", ["status","--short","-uall"]), ("diff", ["diff","HEAD","--stat"])):
        with (report / f"{name}.txt").open("wb") as f:
            subprocess.run(["git","-c","core.quotePath=false",*args], cwd=ROOT, stdout=f, check=True)
    files = [p for folder in ("Source","Config","Scripts/Build","Scripts/Validation","Assets/WorldObjects",
                              "Assets/Collision","Assets/Physics","Assets/Maps/CollisionLab","Assets/Roads/Shoulders")
             for p in sorted((ROOT / folder).rglob("*")) if p.is_file() and "__pycache__" not in p.parts]
    files += [ROOT / "Assets/Environment/Catalog" / name for name in ("Visuals.json", "Assets.json")]
    write_table(report / "sources.csv", [dict(path=str(p.relative_to(ROOT)), sha256=digest(p.read_bytes())) for p in files])
    command = """
    Get-Date -Format o
    git rev-parse HEAD
    Get-CimInstance Win32_Processor | Format-List Name,NumberOfCores,NumberOfLogicalProcessors
    Get-CimInstance Win32_VideoController | Format-List Name,DriverVersion
    Get-CimInstance Win32_OperatingSystem | Format-List Caption,BuildNumber,TotalVisibleMemorySize
    """
    with (report / "machine.txt").open("wb") as f:
        subprocess.run(["pwsh","-NoProfile","-Command",command], cwd=ROOT, stdout=f, check=True)


def compare_maps(package,before,after):
    sys.path.insert(0,str(Path(__file__).resolve().parent))
    from test_world_objects import object_records
    source = REFERENCE
    maps = package/"RidgeRide/Maps"
    prior = read_json(source/"Scenes.json")
    current = wire.read_catalog(maps,True)
    old_lab = next(s for s in prior["scenes"] if s["id"]=="CollisionLab")
    lab = next(s for s in current["scenes"] if s["id"]=="CollisionLab")
    bodies,views = object_records(maps,lab)
    require(bodies==read_json(source/old_lab["bodies"])["bodies"],"0014 bodies")
    require(views==read_json(source/old_lab["visuals"])["visuals"],"0014 visuals")
    require(wire.read_physics(maps)==read_json(source/"Physics.json"),"0014 physics")
    prior["files"].remove("Physics.json")
    current["files"].remove(wire.PHYSICS)
    for scene,keys,config in ((old_lab,("bodies","visuals"),prior),(lab,("objects","visuals"),current)):
        for key in keys:
            config["files"].remove(scene.pop(key))
    require(prior==current and len(prior["files"])==7,"0014 catalog")
    for file in prior["files"]:
        name = "RidgeRide/Maps/"+file
        require(after["Files"][name]==before["Files"][name],f"Changed map data: {name}")
    print("PASS 0014 seven exact payloads, catalog, physics, bodies, visuals",flush=True)


def main(package, old, batch):
    require(re.fullmatch(r"[A-Za-z0-9_-]+", batch), batch)
    report = ROOT / "Saved/Reports/Tests/WorldData/P0" / batch
    report.mkdir(parents=True)
    snapshot(report)
    for seat in (1, 2):
        (report / f"input-{seat}.csv").write_text(INPUT, encoding="ascii")
    before = reference_build()
    live = check_build(old, report, "reference")
    after = check_build(package, report, "P0")
    require(live["Version"] != after["Version"], "Choose a different retained build for live rendering")
    compare_maps(old,before,live)
    compare_maps(package,before,after)
    work = ROOT / "Saved/Temp/Tests"
    work.mkdir(parents=True, exist_ok=True)
    fixtures, runs, tails, pooled, summary = [], [], [], [], []
    with TemporaryDirectory(dir=work) as tmp:
        temp = Path(tmp)
        install = temp / "Probe"
        shutil.copytree(package, install, ignore=shutil.ignore_patterns("Profile", "Saved"))
        source = package / "RidgeRide/Maps"
        maps = install / "RidgeRide/Maps"
        for case in CASES:
            files, meta = fixture(case, source, temp)
            require((files, meta) == fixture(case, source, temp), "Nondeterministic " + case)
            expected = {"empty": (0,0,0), "real": (26,30,29)}.get(case, (10000,10000,10000))
            require((meta["instances"], meta["bodies"], meta["visuals"]) == expected, str(meta))
            meta["generations"] = 2
            print(case, meta, flush=True)
            for name in STREAMS:
                if name in files:
                    (maps / name).write_bytes(files[name])
                else:
                    (maps / name).unlink(missing_ok=True)
                fixtures.append(dict(**meta, file=name, size=len(files.get(name,b"")),
                                     sha256=digest(files[name]) if name in files else "absent"))
            write_table(report / "fixtures.csv", fixtures)
            for seats in ((1,2) if case == "real" else (1,)):
                samples, rows = {}, []
                for rep in range(6):
                    dest = report / f"{case}-{seats}-{rep}"
                    log = run(install, dest, options(report, seats) + ["-LogCmds=LogRideBaseline Verbose", "-seconds=5"])
                    row, data = measure(dest, case, seats, rep, meta["visuals"], log)
                    rows.append(row)
                    runs.append(row)
                    write_table(report / "runs.csv", runs)
                    for metric, values in data.items():
                        stats = distribution(values)
                        tails.append(dict(case=case, seats=seats, iteration=rep, metric=metric, **stats))
                        if rep:
                            samples.setdefault(metric, []).extend(values)
                    write_table(report / "per-run.csv", tails)
                    require(all(row[k] == rows[0][k] for k in ("states_sha","events_sha")), f"Replay divergence {dest}")
                    print(dest.name, row["ready_ms"], distribution(data["us"]), flush=True)
                for metric, values in samples.items():
                    pooled.append(dict(case=case, seats=seats, metric=metric, **distribution(values)))
                write_table(report / "pooled.csv", pooled)
                for key in [k for k in row if k.endswith(("_ms", "_mib"))] + ["us", "frame_ms"]:
                    if key in samples:
                        values = [t["p95"] for t in tails if t["case"] == case and t["seats"] == seats
                                  and t["metric"] == key and t["iteration"] > 0]
                        key += "_p95"
                    else:
                        values = [r[key] for r in rows[1:]]
                    summary.append(dict(case=case, seats=seats, metric=key, n=len(values),
                                        low=min(values), median=median(values), high=max(values)))
                write_table(report / "warm.csv", summary)
                if case == "real" and seats == 1:
                    compare_replay(report, row)
    paired_render(old, package, report)
    print("PASS", report)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("package", type=Path)
    parser.add_argument("old", type=Path, help="Retained full build for live alternating render runs")
    parser.add_argument("batch")
    args = parser.parse_args()
    main(args.package.resolve(), args.old.resolve(), args.batch)
