"""RACE-03. The only simulator in these runs is the active game mode."""
import argparse
from collections import defaultdict
import hashlib
import json
import struct
from pathlib import Path
import re
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_world_baseline as base
from environment import require
from course_fixture import sample, point, box, compile_space, serialize
from perf_rules import read, save
from perf_windows import Monitor
from perf_live import quality
import grid_visibility

ROUNDS = (27001, 27002)
FINISH = 27000


def fixture(single):
    space, controls = sample()
    space.revision = 27001
    layout = space.layout
    for field in ("graph", "zones", "recovery"):
        layout.ClearField(field)
    layout.start.CopyFrom(box((-1100, -3500, -50), (100, -1500, 100)))
    layout.finishes[0].center.CopyFrom(point(FINISH, -2750, 150))
    # 4 rows. Rear pair split under braking and steering. Front pairs attack
    # and throw while the middle three converge under opposing steering.
    for i, g in enumerate(layout.grid):
        offset = (-740, -570, -400, -230) if i < 4 else (0, 95, 310, 405)
        g.feet.CopyFrom(point(-900 + 300*(i//4), -2700 + offset[i%4]))
    files = {"space.pb": compile_space(space)}
    if single:
        del controls.controls[1:]
    for race in ROUNDS[:1 if single else 2]:
        controls.race = race
        for c in controls.controls:
            i = c.seat
            if race == ROUNDS[1]:
                c.generation += 1
                if i == 16:
                    c.player += 10000
                    c.equipment += 10000
            actions = [(1, 6, 1), (10, 9, 1), (14, 9, 0)]
            if i == 2:
                # Braking alone leaves the leader in the rear camera at 4K.
                # The turn also exercises prefetch as the heading changes.
                actions.extend([(3, 7, 1), (500, 7, 0), (130, 0, .85), (166, 0, 0)])
            if i in (1, 2, 3, 4):
                actions.extend([(120 + 37*i, 33, 1), (330 + 32*i, 33, 1)])
            if i in (5, 6, 7, 8):
                actions.extend([(5, 0, .8 if i%2 else -.8), (34, 0, 0)])
            if i == 9:
                actions.append((5, 31, 1))
            if i in (13, 14):
                actions.append((3, 27 if i == 13 else 26, 1))
            if i in (15, 16):
                actions.append((3, 28, 1))
            actions.extend([(601, 36, 1), (901, 36, 0), (901, 8, 1)])
            c.ClearField("events")
            for step, action, value in sorted(actions, key=lambda a: a[0]):
                if single and step > 180:
                    continue
                t = (step-.5)/120
                c.events.add(sequence=len(c.events)+1, captured=t, logical=t, consumed_step=step,
                             action=action, value=value)
        files[f"{race}.pb"] = serialize(controls)
    return files


def launch(pkg, dest, order, seats, cap, screen=None):
    files = fixture(order == "Single")
    opts = ["--scene", "CollisionLab", "--mode", "free", "--vehicle", "snowboard",
            "--quick_start", str(seats), "--fps_limit", str(cap), "--p1_rider", "Rider01",
            "-TestExit=Automation Test Queue Empty", "-forcelogflush"]
    if seats == 2:
        opts += ["--p2_rider", "Rider01"]
    run = "Automation RunTests RidgeGrid.Live." + order + ";Quit"
    if screen is None:
        base.run(pkg, dest, opts + ["-ExecCmds="+run], files)
        return
    trial = dest/"Saved/Temp/ObjectTrial"
    trial.mkdir(parents=True)
    for name, data in files.items():
        (trial/name).write_bytes(data)
    settings = quality(screen)
    commands = "r.FullScreenMode 0,r.SetRes 3840x2160f," + ",".join(f"{k} {v}" for k,v in settings.items())
    args = [str(pkg/"RidgeRide.exe"), *opts, "--resolution", "3840x2160", "--window_mode", "fullscreen",
            "-ResX=3840", "-ResY=2160", "-fullscreen", "-ForceRes", "-highdpi", "-unattended", "-NoSplash",
            "-NoP4", "-ExecCmds="+commands+","+run, f"-UserDir={dest}", f"-abslog={dest/'game.log'}"]
    (dest/"command.txt").write_text(subprocess.list2cmdline(args), encoding="utf8")
    Monitor(dest)(args, cwd=pkg, timeout=150, check=True, creationflags=subprocess.CREATE_NO_WINDOW)


def check_run(dest, order, views, cap, screen, report, reference):
    from course_fixture import pb
    where = dest/"Saved/Temp/ObjectTrial"
    log = (dest/"game.log").read_text(encoding="utf-8-sig")
    command = (dest/"command.txt").read_text(encoding="utf8")
    run = read(dest/"run.json")
    cpu = read(dest/"cpu.json")
    with (dest/"trace.jsonl").open(encoding="utf8") as sampling:
        intervals = [json.loads(line) for line in sampling]
    require(len(intervals) == cpu["intervals"] > 0, "incomplete process sampling")
    other_games = {pid for interval in intervals for pid, kind, name, ticks in interval["cpu"]
                   if kind == "external" and ticks and name.lower() == "ridgeride.exe"}
    single = order == "Single"
    require(not run["returncode"] and not run["errors"] and not run["survivors"] and
            "Creating D3D12 RHI with Max Feature Level SM6" in log and "PCD3D_SM6" in log and
            f"--fps_limit {cap} " in command and log.count("Result={Success}") == 1 and
            f"RidgeGrid.Live.{order}" in log and "RidgeRide.Scale" not in log and
            not re.search(r"Fatal error:|Ensure condition failed|LogTemp: Error:|Result=\{Fail|GearFailed|denied=1", log),
            f"launch {dest}")
    count, length = (1, 180) if single else (16, 1800)
    rounds = ROUNDS[:1 if single else 2]
    files = fixture(single)
    require(all((where/name).read_bytes() == data for name, data in files.items()), "different fixture")
    roster = re.findall(r"GridStart race=(\d+) world=(\d+) count=(\d+) views=(\d+) retired=(\d+) reverse=(\d+)", log)
    require(len(roster) == len(rounds) and len({r[1] for r in roster}) == 1 and
            all(tuple(map(int, (r[0], *r[2:]))) == (race, count, views, count-views if j else 0,
                                                    int(order == "Reverse"))
                for j, (race, r) in enumerate(zip(rounds, roster))), "world or replacement")
    sessions = re.findall(r"RideSession pid=(\d+) world=(\d+) round=(\d+)", log)
    require(len(sessions) == len(rounds)+1 and len({s[0] for s in sessions}) == 1 and
            {s[1] for s in sessions} == {roster[0][1]} and len({s[2] for s in sessions}) == len(sessions),
            "world or session lifetime")
    data = {file: base.read_table(where/(file+".csv")) for file in ("inputs", "events", "steps", "tracks")}
    require(len(data["steps"]) == length*len(rounds) and len(data["tracks"]) == count*length*len(rounds),
            "incomplete trace")
    expected = []
    sections = log.split("GridStart race=")[1:]
    for race in rounds:
        driver = pb.Driver.FromString(files[f"{race}.pb"])
        for c in driver.controls:
            for e in c.events:
                expected.append((race, e.consumed_step, c.player, e.sequence, e.logical, e.captured, e.action, e.value))
    actual = [(int(r["race"]), int(r["step"]), int(r["player"]), int(r["sequence"]), float(r["time"]),
               float(r["capture"]), int(r["action"]), float(r["value"])) for r in data["inputs"]]
    require(sorted(expected) == sorted((*a[:-1], struct.unpack("f", struct.pack("f", a[-1]))[0]) for a in actual),
            "consumption, time or sequence")
    trace, results = [], []
    for j, race in enumerate(rounds):
        driver = pb.Driver.FromString(files[f"{race}.pb"])
        steps = data["steps"][j*length:(j+1)*length]
        ready = list(map(int, re.findall(r"RidgeReady scene=\w+ seat=(\d+)", sections[j])))
        require(ready == [c.seat for c in driver.controls][::-1 if order == "Reverse" else 1], "pawn bindings")
        tracks = defaultdict(list)
        events = [r for r in data["events"] if int(r["race"]) == race]
        interactions = defaultdict(list)
        for event in events:
            step = int(event["step"])
            require(1 <= step <= length, "interaction outside round")
            interactions[step].append((event["kind"], event["actor"], event["target"]))
        for i, row in enumerate(steps, 1):
            require((int(row["race"]), int(row["step"])) == (race, i) and int(row["ticket"]) and
                    int(row["attempts"]) == i+int(row["rollbacks"]), f"commit {race}/{i}")
            group = data["tracks"][(j*length+i-1)*count:(j*length+i)*count]
            for k, t in enumerate(group):
                c = driver.controls[count-1-k if order == "Reverse" else k]
                require(tuple(int(t[f]) for f in ("race", "step", "order", "seat", "player", "generation", "equipment"))
                        == (race, i, k+1, c.seat, c.player, c.generation, c.equipment), f"identity {race}/{i}/{k}")
                tracks[c.seat].append(t)
            # Verify the exported per-player evidence as well as the engine hashes.
            ordered = sorted(group, key=lambda t: int(t["player"]))
            records = [[v for key,v in t.items() if key != "order"] for t in ordered]
            trace.append({key: row[key] for key in ("race", "step", "state", "events", "contacts")} |
                         dict(tracks=hashlib.sha256(json.dumps(records).encode()).hexdigest(),
                              interactions=interactions[i]))
        from Snapshot.ride_snapshot_pb2 import Snapshot
        snap = Snapshot.FromString((where/f"snapshot-{race}.pb").read_bytes()).frame
        require(snap.IsInitialized() and (snap.world, snap.session, snap.step) == (int(roster[0][1]),race,55) and
                {b.player for b in snap.riders} == {c.player for c in driver.controls}, "snapshot identity")
        if single:
            continue
        for kind in (1, 2, 3, 4):
            paired = [r for r in events if int(r["kind"]) == kind]
            require(len(paired) == 2 and paired[0]["step"] == paired[1]["step"] and
                    paired[0]["actor"] == paired[1]["target"] and paired[1]["actor"] == paired[0]["target"],
                    f"mutual strike or throw {kind} {paired}")
        contacts = {r[f] for r in events if r["kind"] == "0" for f in ("actor","target")}
        require(len(contacts) >= 3, "multi-contact")
        recovery = tracks[9][:600]
        require({int(t["recovery"]) for t in recovery} == set(range(6)) and
                recovery[4]["down"] == "1" and recovery[-1]["down"] == "0" and
                5 < int(recovery[-1]["mounted"]) <= 600, "preview fall did not recover")
        for seat in (5, 7):
            require(any(t["down"] == "1" and int(t["contact"]) for t in tracks[seat][:600]),
                    f"missing contact and fall {seat}")
        for seat in range(1, 5):
            first, second = 120+37*seat, 330+32*seat
            require(all(int(t["rig"]) == int(first <= step < second) and
                        int(t["swap"]) == (0 if step < first else first if step < second else second)
                        for step, t in enumerate(tracks[seat][:600], 1)), f"equipment timing {seat}")
        finish = {}
        for seat, rows in tracks.items():
            require(all(int(t["rewind"]) == int(601 <= int(t["step"]) <= 900) for t in rows),
                    f"rewind {seat}")
            crosses = [b for a, b in zip(rows, rows[1:]) if float(a["x"]) < FINISH <= float(b["x"])]
            require(len(crosses) == 1 and int(crosses[0]["step"]) > 900 and
                    abs(float(crosses[0]["y"])+2750) <= 800 and -50 <= float(crosses[0]["z"]) <= 350,
                    f"finish {seat} {[r['step'] for r in crosses]}")
            finish[seat] = int(crosses[0]["step"])
        gap = max(abs(float(a["x"])-float(b["x"])) for a, b in zip(tracks[1][:600], tracks[2][:600]))
        lateral = max(abs(float(a["y"])-float(b["y"])) for a, b in zip(tracks[1][319:500], tracks[2][319:500]))
        require(gap > 3000 and lateral > 3000 and max(float(t["x"]) for t in tracks[1][:600]) > 10000 and
                max(float(rows[899]["x"]) for rows in tracks.values()) <= 0, "separation and return")
        misses = re.findall(rf"GridRollback race={race} fault=(\d+) step=(\d+) bytes=(\d+)", log)
        require(len(misses) == (2 if order == "Reverse" else 0), "fault count")
        waits = []
        for safe, frames, duration in re.findall(r"StreamQueue publish .*?safe=(\d+).*?frames=(\d+) wait=([\d.]+)", sections[j]):
            if not int(frames):
                continue
            step = int(safe)+1
            reason = ("prime" if step == 1 else "fault" if any(int(m[1]) == step for m in misses)
                      else "rewind" if 601 <= step <= 901 else "ride")
            waits.append(dict(step=step, frames=int(frames), seconds=float(duration), reason=reason))
        require(sum(w["reason"] == "fault" for w in waits) == len(misses), "retry wait")
        require(not any(w["reason"] == "ride" for w in waits), f"unexpected ride stall {waits}")
        for phase, step, size in misses:
            before = (where/f"{race}-{phase}-before.pb").read_bytes()
            require(len(before) == int(size) and before == (where/f"{race}-{phase}-after.pb").read_bytes() and
                    int(step) == (10 if phase == "1" else int(paired[0]["step"])) and
                    int(steps[int(step)-1]["rollbacks"]) > int(steps[int(step)-2]["rollbacks"]), "rollback")
        results.append(dict(race=race, finish=finish, gap_cm=gap, lateral_cm=lateral, contacts=len(contacts), events=len(events),
                            tickets=len({s["ticket"] for s in steps}), rollbacks=int(steps[-1]["rollbacks"]), waits=waits))
    if not single:
        if reference:
            for i, (a, b) in enumerate(zip(reference, trace, strict=True)):
                if a != b:
                    save(report/(dest.name+"-first.json"), dict(expected=a, actual=b))
                    raise ValueError(f"first difference {dest.name} {i+1}")
        else:
            reference.extend(trace)
        visible = grid_visibility.audit(where, views, log, data["steps"], data["tracks"])
        require(visible["world"] == int(roster[0][1]), "world mismatch")
        settings = {k: float(v) for k,v in re.findall(r"GridSetting (\S+)=([\d.]+)", log)}
        require(settings.get("t.MaxFPS") == cap, "frame cap")
        if screen is not None:
            resolution = 4096 if screen else 2048
            expected = quality(screen) | {"r.Shadow.MaxResolution": resolution, "r.Shadow.MaxCSMResolution": resolution,
                                          "engine.windowMode": 0, "r.ShadowQuality": 5, "r.Shadow.CSM.MaxCascades": 10}
            bad = {k: settings.get(k) for k,v in expected.items() if settings.get(k) != v}
            require(not bad and not any(settings.get(k, 0) for k in
                    ("r.NGX.DLSS.Enable", "r.Streamline.DLSSG.Enable", "r.FidelityFX.FSR3.Enabled")), str(bad))
            require('r.SetRes = "3840x2160f"' in log and "-RenderOffscreen" not in command and
                    all(f"{k} {v}," in command for k, v in quality(screen).items()) and
                    all((r["width"],r["height"]) == ("3840","2160") for r in base.read_table(where/"resources.csv")),
                    "screen configuration")
    return dict(runs=results, inputs=len(actual), steps=len(trace), views=views, fps=cap,
                other_games=sorted(other_games), external_cpu_pct=cpu["external"]["mean_pct"],
                screen=screen, visibility=None if single else visible)


def cases():
    yield "Single", ("Single", 1, 60, None)
    for cap in (60, 30, 144, 0):
        for order in ("Forward", "Reverse"):
            for views in (1, 2):
                yield f"{order}-{views}-{cap}", (order, views, cap, None)
    for pressure in (False, True):
        for views in (1, 2):
            yield f"Screen-{views}-{4 if pressure else 3}", ("Forward", views, 0, pressure)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("out", type=Path)
    source = p.add_mutually_exclusive_group(required=True)
    source.add_argument("--package", type=Path)
    source.add_argument("--from-raw", type=Path)
    p.add_argument("--only", nargs="+", choices=dict(cases()), help="diagnostic subset")
    args = p.parse_args()
    out = args.out.resolve()
    out.mkdir(parents=True)
    raw = args.from_raw.resolve() if args.from_raw else out
    if args.package:
        pkg = args.package.resolve()
        build = base.check_build(pkg, out, "stream")
    else:
        build = read(raw/"stream-BuildInfo.json")
        require(build == read(raw/"after-BuildInfo.json"), "changed package")
    results, errors, reference = {}, {}, []
    for name, spec in cases():
        if args.only and name not in args.only:
            continue
        try:
            if args.package:
                launch(pkg, out/name, *spec)
            results[name] = check_run(raw/name, *spec, out, reference)
            require(not results[name]["other_games"], "concurrent RidgeRide process in CPU trace")
            print("PASS", name, results[name]["steps"], flush=True)
        except Exception as exc:
            errors[name] = repr(exc)
            print("FAIL", name, repr(exc), flush=True)
    if args.package:
        require(build == base.check_build(pkg, out, "after"), "changed package")
    save(out/"result.json", dict(version=build["Version"], complete=not args.only and not errors,
                                 results=results, errors=errors))
    return int(bool(errors))


if __name__ == "__main__":
    sys.exit(main())

