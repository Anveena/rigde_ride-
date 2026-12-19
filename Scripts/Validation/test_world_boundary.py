"""Exercise the same installed executable against an isolated, renamed course."""
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "Scripts/Build"))
import world_messages as wire
from verify_maps import check_scene, compile_world, require, verify_pair, verify_field


def check_sources():
    source = ROOT / "Source/RidgeRide"
    config = json.loads((ROOT / "Config/RidgeScenes.json").read_text(encoding="utf8"))
    names = {scene["id"] for scene in config["scenes"]}
    for path in source.rglob("*"):
        if path.suffix not in (".h", ".cpp") or set(path.parts) & {"Tests", "Baking"}:
            continue
        text = path.read_text(encoding="utf-8-sig")
        for name in names:
            require(name not in text and f'"{name.lower()}"' not in text.lower(), f"Scene literal {name} in {path}")
        if path.relative_to(source).parts[0] in {"Simulation", "Gameplay", "World"}:
            require('#include "Launch/' not in text, f"Launch dependency in {path}")
    print("PASS runtime scene names and lower-layer launch dependencies")
    for scene in config["scenes"]:
        check_scene(scene)
    return config


def reject(title, operation, *args):
    try:
        operation(*args)
    except ValueError:
        print("PASS rejected", title)
        return
    raise RuntimeError(f"Unexpectedly accepted {title}")


def exercise(package, report):
    config = check_sources()
    reject("per-map gravity", compile_world, {"gravity": 10}, True)
    reject("overlapping stations", compile_world, dict(fog=[0]*5, stations=[[0, 8], [5, 9]],
                                                       laneCenters=[-1, 1], finishX=15), True)
    maps = package / "RidgeRide/Maps"
    entries = wire.read_catalog(maps,True)["scenes"]
    course = deepcopy(next(e for e in entries if e["world"].get("stations")))
    other = next(e for e in entries if e.get("field") and e["id"] != course["id"])
    pair = verify_pair(maps, course)
    reject("cross-map field", verify_field, maps / other["field"], pair)
    for entry in entries:
        if "field" in entry:
            verify_field(maps / entry["field"], verify_pair(maps, entry))
        require(entry["world"] == next(e["world"] for e in config["scenes"] if e["id"] == entry["id"]),
                "Package out of sync with authoring data")
    work = (ROOT / "Saved/Temp/Tests").resolve()
    require(work.is_relative_to(ROOT), "Invalid test directory")
    work.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=work) as temporary:
        target = Path(temporary) / "Probe"
        shutil.copytree(package, target, ignore=shutil.ignore_patterns("Profile", "Saved"))
        stage = target / "RidgeRide/Maps"
        binary = Path("RidgeRide/Binaries/Win64/RidgeRide.exe")
        digest = sha256((target / binary).read_bytes()).hexdigest()
        require(digest == sha256((package / binary).read_bytes()).hexdigest(), "Different executable")
        alias = "StationProbe"
        files = [wire.PHYSICS]
        for suffix in (".bin", ".trails", ".field"):
            name = alias + suffix
            shutil.copyfile(stage / (course["id"] + suffix), stage / name)
            files.append(name)
        course.update(id=alias, field=alias + ".field")
        world = course["world"]
        world["stations"] = world["stations"][:1]
        for enabled in (1, 0):
            if not enabled:
                for key in ("stations", "laneCenters", "finishX"):
                    del world[key]
            catalog = dict(default=alias, scenes=[course], files=files)
            (stage/wire.CATALOG).write_bytes(wire.catalog_bytes(stage,catalog))
            log = report / f"Station{enabled}.log"
            tests = ["RidgeRide.Launch.CurrentScene", "RidgeRide.Shared.Physics"]
            args = [target / "RidgeRide.exe", "--scene", alias, "--mode", "trick_practice",
                    "--quick_start", "2", "-nullrhi", "-unattended", "-nosound", "-forcelogflush",
                    f"-UserDir={report / str(enabled)}", f"-abslog={log}",
                    "-ExecCmds=Automation RunTests " + "+".join(tests) + ";Quit",
                    "-TestExit=Automation Test Queue Empty"]
            subprocess.run(args, cwd=target, check=True, timeout=120,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            text = log.read_text(encoding="utf-8-sig")
            require(f"RideMode trick_practice lanes=0 stations={enabled}" in text, str(log))
            for test in tests:
                require(re.search(r"Result=\{Success\}.*Path=\{" + re.escape(test) + r"\}", text), str(log))
            print("PASS", alias, "stations", enabled, "sha256", digest)

        # Exercise the installed reader separately from the build-time CRC check.
        shutil.copyfile(maps / other["field"], stage / course["field"])
        (stage/wire.CATALOG).write_bytes(wire.catalog_bytes(stage,catalog))
        log = report / "WrongField.log"
        subprocess.run([target / "RidgeRide.exe", "--scene", alias, "--quick_start", "2",
                        "-nullrhi", "-unattended", "-nosound", "-forcelogflush", "-seconds=4",
                        f"-UserDir={report / 'WrongField'}", f"-abslog={log}"], cwd=target,
                       timeout=60, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        text = log.read_text(encoding="utf-8-sig")
        require("Invalid terrain, route or field file" in text and "RidgeReady scene=" not in text
                and "Fatal error:" not in text, str(log))
        print("PASS installed game rejected the mismatched field before rider startup")


if __name__ == "__main__":
    destination = Path(sys.argv[2]).resolve()
    destination.mkdir(parents=True, exist_ok=True)
    exercise(Path(sys.argv[1]).resolve(), destination)
