"""Validate and stage the single scene catalog for the editor and packaged game."""
import json
import environment
import world_objects
import world_messages as wire
from math import isfinite
from pathlib import Path
import re
from shutil import copyfile
from struct import unpack_from
import subprocess
import sys
from tempfile import TemporaryDirectory
from zlib import crc32, decompress

ROOT = Path(__file__).resolve().parents[2]
MODES = {"free", "physics_lab", "trick_practice", "speed_test", "contact_practice"}
IDENTIFIER = re.compile(r"[A-Za-z][A-Za-z0-9_]*")


def require(ok, message):
    if not ok:
        raise ValueError(message)


def source_path(value, allowed):
    path = (ROOT / value).resolve(strict=True)
    require(any(path.is_relative_to((ROOT / folder).resolve()) for folder in allowed),
            f"Outside map sources: {value}")
    return path


def check_scene(entry, workspace=ROOT):
    name = entry["id"]
    require(IDENTIFIER.fullmatch(name) and not re.fullmatch(r"start|aux|nul|prn|con|(?:com|lpt)[1-9]", name, re.I),
            f"Invalid scene id: {name}")
    extra = set(entry) - {"id", "variant", "level", "mode", "terrain", "contact", "world", "bake", "library", "environment"}
    require(not extra, f"{name}: unknown fields {extra}")
    level = entry["level"]
    require(level == "/Engine/Maps/Entry" or
            (re.fullmatch(r"/Game/RidgeRide/Maps/[A-Za-z0-9_/]+", level)
             and (ROOT / "Content" / (level[6:] + ".umap")).is_file()), f"Invalid level: {level}")
    require(entry["mode"] in MODES, name)
    grid = "terrain" in entry
    require((grid and entry.get("bake") in ("layered", "woodland")) or
            (not grid and "bake" not in entry and "contact" not in entry), f"{name}: bad terrain inputs")
    require(("environment" in entry) == (entry.get("bake") == "layered"), f"{name}: missing or unexpected placement plan")
    if grid:
        library = entry["library"]
        require(re.fullmatch(r"/Game/RidgeRide/[A-Za-z0-9_/]+", library), "Invalid asset library")
        folder = source_path("Content/" + library[6:], ("Content/RidgeRide",))
        require((folder / "Materials/M_Relief.uasset").is_file(), f"{name}: missing terrain material")
    else:
        require("library" not in entry, "Unexpected asset library")
    path = (workspace / entry["world"]).resolve(strict=True)
    require(path.is_relative_to((workspace / "Assets/Maps").resolve()), f"Outside map sources: {path}")
    world = json.loads(path.read_text(encoding="utf8"))
    compile_world(world, grid)
    contacts = world_objects.profiles()
    if "objects" in world:
        world_objects.compile_objects(path.parent, world.pop("objects"), contacts, workspace)
    entry["world"] = world
    return contacts


# Keep the wire order in sync with RideSurface::ESurface.
GROUND = world_objects.GROUND


def compile_profile(profile):
    # A plain longitudinal grade starts at minX. No facility coordinates are synthesized.
    if "heightCm" in profile:
        fields = {"minX", "endX", "halfWidth", "heightCm", "surface"}
        require(set(profile) in (fields, fields | {"grade"}), "Invalid plane fields")
        grade = profile.pop("grade", 0)
        require(all(type(x) in (float, int) and isfinite(x) for x in
                    (profile["minX"], profile["endX"], profile["halfWidth"], profile["heightCm"], grade)),
                "Nonfinite plane dimensions")
        left, right = profile["minX"], profile.pop("endX")
        require(-4000000 <= left < right <= 4000000 and 0 < profile["halfWidth"] <= 4000000
                and -590000 < profile["heightCm"] <= 4000000 and
                -590000 < profile["heightCm"] + (right-left)*grade <= 4000000, "Invalid plane bounds")
        require(profile["surface"] in GROUND, "Unknown plane surface")
        profile["surface"] = GROUND.index(profile["surface"])
        profile["sections"] = [[right, grade]]
        return
    require(set(profile) == {"minX", "halfWidth", "endX", "approach", "ramps", "straights",
                             "timedLength", "snowBands"}, "Invalid profile fields")
    rows = profile.pop("approach")
    ramps = profile["ramps"]
    straights = profile["straights"]
    require(straights and profile["timedLength"] > 0 and profile["halfWidth"] > 0, "Invalid training bounds")
    for i, (start, lip, up) in enumerate(ramps):
        stop = ramps[i+1][0] if i+1 < len(ramps) else straights[0][0]
        require(start < lip < stop, "Invalid ramp")
        rows += [[start-200, 0], [lip-1400, -.10]]
        # Sample the transition at interval midpoints, preserving the authored lip grade.
        for j in range(1, 11):
            rows.append([lip-1400+100*j, -.10+(up+.10)*((j-.5)/10.)])
        rows += [[lip, up], [stop-1000, -up]]
    profile["ramps"] = [r[:2] for r in ramps]
    for start, grade in straights:
        rows += [[start-200, 0], [start+profile["timedLength"], grade]]
    rows.append([profile.pop("endX"), 0])
    previous = profile["minX"]
    for x, grade in rows:
        require(previous < x and isfinite(x) and isfinite(grade), "Invalid grade sequence")
        previous = x
    previous = profile["minX"]
    for left, right in profile["snowBands"]:
        require(previous <= left < right <= rows[-1][0], "Invalid snow band")
        previous = right
    profile["sections"] = rows


def compile_world(world, grid):
    allowed = {"fog", "light", "altitudeMeters", "objects", "spawns"}
    allowed |= ({"tileMaterials", "groundByHeightCm", "stations", "stationGrades", "laneCenters", "finishX",
                 "spawns", "route", "snowFromY"} if grid else {"profile", "spawn"})
    require(not set(world) - allowed, f"Unknown world fields: {set(world) - allowed}")
    plain = not grid and "heightCm" in world.get("profile", {})
    if plain:
        world.setdefault("fog", [0, 0, 1, 1, 1])
    require("fog" in world and len(world["fog"]) == 5 and all(isfinite(v) and v >= 0 for v in world["fog"]), "Invalid fog")
    require(world.get("light") in (None, "daylight") and isfinite(world.get("altitudeMeters", 0)), "Invalid sky")
    if not grid:
        compile_profile(world["profile"])
        check_spawns(world, 0)
        if plain:
            require("spawn" in world, "Missing default spawn")
            p = world["profile"]
            check_spawns({"spawns": {"Default": world["spawn"]}}, 0)
            for point in [world["spawn"], *world.get("spawns", {}).values()]:
                require(p["minX"] <= point["xCm"] <= p["sections"][0][0]
                        and abs(point["yCm"]) <= p["halfWidth"], "Spawn outside plane")
        else:
            require("spawn" not in world, "Unexpected spawn outside plain profile")
        return
    require(isfinite(world.get("snowFromY", 0)) and all(type(world.get(k, False)) is bool
            for k in ("route", "tileMaterials")), "Invalid grid options")
    bands = []
    for material, height in world.pop("groundByHeightCm", []):
        require(isfinite(height) and (not bands or height > bands[-1][0]), "Invalid height bands")
        bands.append([height, GROUND.index(material)])
    world["ground"] = bands
    if "stationGrades" in world:
        grades = world.pop("stationGrades")
        require(len(grades) == len(world["stations"]) and
                all(isfinite(up) and isfinite(down) for up, down in grades), "Invalid station grades")
    if world.get("stations"):
        left, right = world["laneCenters"]
        require(isfinite(left) and isfinite(right) and left < right and isfinite(world["finishX"]), "Invalid lanes")
        previous = 0
        for start, lip in world["stations"]:
            require(previous <= start < lip < world["finishX"], "Invalid station")
            previous = lip
    else:
        require("laneCenters" not in world and "finishX" not in world, "Missing stations")


def check_spawns(entry, count):
    names = {"start"}
    for name, point in entry.get("spawns", {}).items():
        require(IDENTIFIER.fullmatch(name) and name.lower() not in names, f"Invalid spawn: {name}")
        names.add(name.lower())
        if set(point) == {"guide"}:
            index = point["guide"]
            require(type(index) is int and 0 <= index < count - 6, f"Invalid guide: {name}")
        else:
            require(set(point) == {"xCm", "yCm", "yaw"} and
                    all(type(v) in (float, int) and isfinite(v) for v in point.values())
                    and abs(point["xCm"]) <= 705600 and abs(point["yCm"]) <= 529200
                    and abs(point["yaw"]) <= 360, f"Invalid off-guide spawn: {name}")


def verify_pair(folder, entry):
    scene = entry["id"]
    mountain = (folder / (scene + ".bin")).read_bytes()
    trails = (folder / (scene + ".trails")).read_bytes()
    magic, count, trees, checksum = unpack_from("<4sIII", mountain)
    kind, parent, tiles, objects, forks, body = unpack_from("<4s5I", trails)
    require(magic == b"ALP1" and 100 <= count <= 10000 and trees <= 150000
            and len(mountain) == 16 + 8*(1009*757 + 513*769 + count + trees)
            and checksum == crc32(mountain[16:]) and parent == checksum, f"{scene}: bad terrain pair")
    stride = {b"TRL2": 9, b"TRLB": 23}.get(kind)
    require(stride and 0 < tiles <= 15000 and objects <= 10000 and forks <= 256
            and len(trails) == 24 + (4 + 289*stride)*tiles + 24*objects + 8*forks
            and crc32(trails[24:]) == body, f"{scene}: bad trail data {kind!r}")
    if entry.get("bake") == "layered":
        require(kind == b"TRLB", f"{scene}: missing layered scenery inputs")
        plan = environment.read_json(source_path(entry["environment"], ("Assets/Maps",)))
        resolved = environment.resolve(plan, count, entry["library"])
        staged_plan = folder / (scene + ".field.json")
        staged_plan.write_text(json.dumps(resolved), encoding="utf8")
    check_spawns(entry["world"], count)
    digest = 0
    if "contact" in entry:
        data = (folder / entry["contact"]).read_bytes()
        tag, match, n, digest = unpack_from("<4sIII", data)
        require(tag == b"RCL1" and match == body and 0 < n <= 100000
                and len(data) == 16 + n*492 and digest == crc32(data[16:]),
                f"{scene}: contact layer does not match trails")
    print(f"{scene} {kind.decode()} paired CRC {checksum:08x}")


    return body, digest


def verify_field(path, checksums):
    with path.open("rb") as stream:
        require(unpack_from("<4sII", stream.read(12)) == (b"RWF1", *checksums), f"{path}: mismatched field")
        geometry = False
        while True:
            raw, size, digest = unpack_from("<III", stream.read(12))
            require(0 < size <= raw <= 128*1024*1024, f"{path}: invalid field size")
            data = stream.read(size)
            require(len(data) == size, f"{path}: short field")
            if size != raw:
                data = decompress(data)
            require(len(data) == raw and crc32(data) == digest, f"{path}: bad field CRC")
            kind = stream.read(1)
            if kind == bytes([0]):
                require(geometry and not stream.read(1), f"{path}: invalid field end")
                return
            require(kind in (bytes([1]), bytes([2])), f"{path}: invalid field block")
            geometry |= kind == bytes([1])


def prepare(output, editor):
    catalog = json.loads((ROOT / "Config/RidgeScenes.json").read_text(encoding="utf8"))
    scenes = catalog["scenes"]
    ids = [entry["id"].lower() for entry in scenes]
    require(len(ids) == len(set(ids)) and catalog["default"].lower() in ids, "Invalid scene ids or default")
    output.mkdir(parents=True, exist_ok=True)
    files = []
    jobs = []
    with TemporaryDirectory(dir=output) as temporary:
        stage = Path(temporary).resolve()
        physics = world_objects.profiles()
        (stage/wire.PHYSICS).write_bytes(wire.physics_bytes(physics))
        files.append(wire.PHYSICS)
        for entry in scenes:
            objects = check_scene(entry)
            name = entry["id"]
            for filename, payload in wire.object_files(entry,objects).items():
                require(filename not in files,f"Duplicate runtime file {filename}")
                (stage/filename).write_bytes(payload)
                files.append(filename)
            if "terrain" not in entry:
                continue
            source = entry.pop("terrain")
            pair = [name + ".bin", name + ".trails"]
            if source == "generated":
                generator = ROOT / "Scripts/Maps" / name / "generate.py"
                subprocess.run([sys.executable, "-B", generator, stage], check=True)
            else:
                for filename in pair:
                    copyfile(source_path(Path(source) / filename, ("Assets/Maps", "Saved/Maps")),
                             stage / filename)
            files.extend(pair)
            if "contact" in entry:
                contact = source_path(entry["contact"], ("Assets/Maps",))
                require(contact.suffix == ".contact" and contact.name.lower() not in {f.lower() for f in files}, str(contact))
                entry["contact"] = contact.name
                copyfile(contact, stage / contact.name)
                files.append(contact.name)
            checksums = verify_pair(stage, entry)
            entry["field"] = name + ".field"
            files.append(entry["field"])
            entry.pop("environment", None)
            jobs.append((name, entry.pop("bake"), entry.pop("library"), checksums))
        default = scenes[ids.index(catalog["default"].lower())]
        debug = catalog.pop("debugSpawn", "Start")
        require(debug == "Start" or debug in default["world"].get("spawns", {}), "Invalid debug spawn")
        catalog["files"] = files
        (stage/wire.CATALOG).write_bytes(wire.catalog_bytes(stage,catalog,baking=True))
        for name, recipe, library, checksums in jobs:
            subprocess.run([editor, ROOT / "RidgeRide.uproject", "-run=BakeRideField",
                            f"-RidgeBakeDir={stage}", f"-Recipe={recipe}", f"-Library={library}", "--scene", name,
                            "-nullrhi", "-unattended", "-nop4", "-nosound", "-stdout", "-FullStdOutLogOutput"],
                           check=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            verify_field(stage / (name + ".field"), checksums)
        (stage/wire.CATALOG).write_bytes(wire.catalog_bytes(stage,catalog))
        for name in [*files, wire.CATALOG]:
            (stage / name).replace(output / name)


if __name__ == "__main__":
    directory = Path(sys.argv[1])
    if sys.argv[2:3] == ["--prepare"]:
        prepare(directory, sys.argv[3])
    else:
        for scene in wire.read_catalog(directory,verify=True)["scenes"]:
            if "field" in scene:
                verify_field(directory / scene["field"], verify_pair(directory, scene))
