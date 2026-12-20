"""Offline compatibility gate and isolated publication for one registered profile scene."""
from copy import deepcopy
from hashlib import file_digest, sha256
import json
import re
from pathlib import Path
import shutil
import subprocess
import sys
from time import perf_counter
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT/"Scripts/Protocol"), str(ROOT/"Scripts/Build")]
import generate
import verify_maps
import world_messages as wire
from environment import read_json, require

generate.python_runtime()
sys.path.insert(0, str(generate.GENERATED))
from Build.data_contract_pb2 import DataContract

CONTRACT = "DataContract.pb"
MAPS = "RidgeRide/Maps"
BINARY = "RidgeRide/Binaries/Win64/RidgeRide.exe"
REBUILD = "full code rebuild required"
COOK = "UE Cook required"


def digest(path):
    with path.open("rb") as stream:
        return file_digest(stream, "sha256").digest()


def fingerprint(files):
    result = sha256()
    for path in sorted(files):
        if path.is_file() and "__pycache__" not in path.parts:
            result.update(path.relative_to(ROOT).as_posix().encode()+b"\0"+digest(path))
    return result.digest()


def dependencies(engine):
    version = read_json(engine/"Build/Build.version")
    ue = ".".join(str(version[k+"Version"]) for k in ("Major", "Minor", "Patch"))
    return DataContract(major=1, engine=ue, python_runtime=generate.PY_VERSION,
                        compiler=subprocess.check_output([generate.PROTOC, "--version"], text=True).strip(),
                        schema_sha256=fingerprint((ROOT/"Protocol").rglob("*.proto")),
                        source_sha256=fingerprint([ROOT/"RidgeRide.uproject", *(ROOT/"Source").rglob("*"),
                                                   *(ROOT/"Scripts/Build").glob("*.py"),
                                                   ROOT/"Scripts/Build/Build-Win64.ps1",
                                                   ROOT/"Scripts/Protocol/generate.py"]),
                        cook_settings_sha256=sha256(digest(engine/"Build/Build.version") +
                                                     fingerprint((ROOT/"Config").rglob("*.ini"))).digest(),
                        shared_sources_sha256=fingerprint([ROOT/"Config/RidgeScenes.json",
                                                            *(ROOT/"Assets/Physics").glob("*.json")]))


def record(engine, package):
    info = read_json(package/"BuildInfo.json")
    contract = dependencies(engine)
    contract.base_version = info["Version"]
    require(contract.engine == info["Engine"], "engine mismatch")
    for name, value in info["Files"].items():
        contract.runtime_files[name] = bytes.fromhex(value)
    cooked = ROOT/"Saved/Cooked/Windows/RidgeRide/Content"
    for asset in (cooked/"RidgeRide/Environment").rglob("*.uasset"):
        rel = asset.relative_to(cooked)
        key = "/Game/"+rel.with_suffix("").as_posix()
        contract.cooked_packages[key] = digest(ROOT/"Content"/rel)
    require(contract.cooked_packages, "no cooked environment assets")
    for file in package.joinpath(MAPS).glob("*.visuals.pb"):
        views = wire.pb.VisualBindings.FromString(file.read_bytes())
        check_assets(contract, (dict(mesh=v.mesh) for v in views.bindings if v.mesh))
    (package/CONTRACT).write_bytes(contract.SerializeToString(deterministic=True))
    print(f"Recorded {len(contract.cooked_packages)} cooked packages in {CONTRACT}")


def check_assets(contract, visuals):
    for visual in visuals:
        if "mesh" in visual:
            key = visual["mesh"].split(".")[0]
            require(key in contract.cooked_packages, f"{COOK}: asset not installed: {key}")


def compatible(saved, current):
    for key in ("major","engine","compiler","python_runtime","schema_sha256","source_sha256"):
        require(getattr(saved,key) == getattr(current,key), f"{REBUILD}: incompatible {key}")
    require(saved.cook_settings_sha256 == current.cook_settings_sha256, f"{COOK}: changed settings")
    require(saved.shared_sources_sha256 == current.shared_sources_sha256,
            "shared registration or physics changed: rebuild unified data")


def verify_base(engine, package):
    require(not any(p.is_symlink() or p.is_junction() for p in package.rglob("*")), "Linked package")
    info = read_json(package/"BuildInfo.json")
    path = package/CONTRACT
    require(path.is_file() and info["Files"].get(CONTRACT,"").upper() == digest(path).hex().upper(),
            f"{REBUILD}: missing or damaged {CONTRACT}")
    saved = DataContract.FromString(path.read_bytes())
    compatible(saved, dependencies(engine))
    for key, expected in saved.cooked_packages.items():
        require(re.fullmatch(r"/Game/RidgeRide/Environment/[a-zA-Z0-9_/]+", key), "Invalid Cook path")
        source = ROOT/"Content"/(key[6:]+".uasset")
        require(source.is_file() and digest(source)==expected, f"{COOK}: changed or missing asset: {key}")
    require(info["Version"] == saved.base_version and info["Engine"] == saved.engine and
            info["Configuration"] == "Development", "Expected an original full Development package")
    require(set(info["Files"]) == set(saved.runtime_files) | {CONTRACT}
            and BINARY in saved.runtime_files and f"{MAPS}/{wire.CATALOG}" in saved.runtime_files,
            "Incomplete binary or Cook manifest")
    for name, sha in saved.runtime_files.items():
        file = (package/name).resolve()
        require(file.is_relative_to(package) and file.is_file() and
                digest(file) == sha == bytes.fromhex(info["Files"][name]),
                f"{REBUILD if name.endswith('.exe') else COOK}: package mismatch: {name}")
    actual = {p.relative_to(package).as_posix() for p in (package/"RidgeRide/Content/Paks").glob("*") if p.is_file()}
    require(actual == {n for n in saved.runtime_files if n.startswith("RidgeRide/Content/Paks/")},
            f"{COOK}: package inventory changed")
    return info, saved


def scene_input(workspace, scene):
    registry = read_json(ROOT/"Config/RidgeScenes.json")
    inputs = read_json(workspace/"Config/RidgeScenes.json")
    original = next((e for e in registry["scenes"] if e["id"] == scene), None)
    require(original and scene != registry["default"] and "terrain" not in original,
            "Data-only requires a non-default registered profile")
    index = registry["scenes"].index(original)
    entry = inputs["scenes"][index]
    name = entry["id"]
    require(verify_maps.IDENTIFIER.fullmatch(name) and not name.lower().startswith("start") and
            all(e is original or e["id"].lower() != name.lower() for e in registry["scenes"]),
            "Invalid or duplicate profile id")
    expected = dict(original, id=name, world=f"Assets/Maps/{name}/World.json")
    registry["scenes"][index] = expected
    require(inputs == registry, "Only the selected profile and its ID may change; keep default and levels")
    return deepcopy(entry)


def write_json(path, data, pretty=False):
    path.write_text(json.dumps(data, **({"indent":2} if pretty else {"separators":(",",":")}),
                               allow_nan=False)+"\n", encoding="utf8")


def update(engine, package, workspace, scene, version):
    start = perf_counter()
    require(re.fullmatch(r"[\w][\w.-]*", version) and not version.endswith("."), "Invalid version")
    require(workspace.is_relative_to((ROOT/"Saved/Temp").resolve()) and workspace != ROOT/"Saved/Temp",
            "Use an isolated workspace beneath Saved/Temp")
    require(not any(p.is_symlink() or p.is_junction() for p in workspace.rglob("*")), "Linked workspace")
    dest = ROOT/"Saved/Packages/Win64/Experiments"/version
    require(not dest.exists() and dest.parent.resolve().is_relative_to(ROOT/"Saved/Packages") and
            not dest.resolve().is_relative_to(package), "Invalid or existing output")
    entry = scene_input(workspace, scene)
    info, contract = verify_base(engine, package)
    catalog = wire.read_catalog(package/MAPS,verify=True)
    require(catalog["default"] == read_json(ROOT/"Config/RidgeScenes.json")["default"], "Unexpected default")
    idx = next(i for i,e in enumerate(catalog["scenes"]) if e["id"] == scene)
    old = catalog["scenes"][idx]
    require(old["level"] == entry["level"] and "field" not in old, "Level change requires Cook")
    checked = perf_counter()
    objects = verify_maps.check_scene(entry, workspace, compact=True)
    check_assets(contract, objects["visuals"])
    name = entry["id"]
    files = catalog["files"]
    with TemporaryDirectory(dir=workspace) as stage:
        changed = wire.object_files(entry, objects, workspace, output=Path(stage))
        # Opt-in offline partition fixture. Never convert an existing production map.
        source = workspace/"Assets/Maps"/name/"Partition.pb"
        if source.is_file():
            from world_partition import compile_partition
            require(not changed, "Partition profile cannot mix eager objects and pages")
            require(0 < source.stat().st_size <= wire.INT32_MAX, "Partition source length")
            spatial = wire.pb.PartitionSource.FromString(source.read_bytes())
            require(spatial.scene_id == name, "Partition source scene mismatch")
            compile_partition(spatial, Path(stage), report=ROOT/"Saved/Reports/Tests/WorldData/Partitions"/version)
            for key, suffix in wire.PARTITION.items():
                entry[key] = f"{name}.{suffix}"
                changed[entry[key]] = Path(stage)/entry[key]
        removed = set()
        for stream,suffix in (wire.STREAMS | wire.PARTITION).items():
            if stream in old:
                filename = old[stream]
                require(filename == f"{scene}.{suffix}", "unexpected old object stream")
                files.remove(filename)
                removed.add(f"{MAPS}/{filename}")
        for filename in changed:
            require(filename not in files, "duplicate stream")
            files.append(filename)
        catalog["scenes"][idx] = entry
        compiled = perf_counter()
        dest.parent.mkdir(parents=True, exist_ok=True)
        skip = removed | {f"{MAPS}/{wire.CATALOG}", "BuildInfo.json", scene+".cmd", "测试说明.md"}
        def exclude(folder, names):
            return [n for n in names if n in ("Profile","Saved") or
                    (Path(folder)/n).relative_to(package).as_posix() in skip]

        # Reserve a new version exclusively. BuildInfo.json is the completion marker.
        # Leave incomplete copies without that marker for diagnosis if a copy fails.
        shutil.copytree(package, dest, ignore=exclude)
        for rel in removed:
            del info["Files"][rel]
        for filename, path in changed.items():
            shutil.copyfile(path, dest/MAPS/filename)
        (dest/MAPS/wire.CATALOG).write_bytes(wire.catalog_bytes(dest/MAPS, catalog))
        wire.read_catalog(dest/MAPS, verify=True)
        for filename in (*changed, wire.CATALOG):
            rel = f"{MAPS}/{filename}"
            info["Files"][rel] = digest(dest/rel).hex().upper()
    info.update(Version=version, BaseVersion=contract.base_version)
    for rel, value in info["Files"].items():
        require(digest(dest/rel).hex().upper()==value.upper(), f"copy mismatch: {rel}")
    (dest/(name+".cmd")).write_text('@echo off\ncd /d "%~dp0"\nstart "" "RidgeRide.exe" '
        f'-UserDir="%~dp0Profile" --scene {name} --quick_start 1 %*\n', encoding="ascii")
    pending = dest/"BuildInfo.json.partial"
    write_json(pending, info, True)
    pending.rename(dest/"BuildInfo.json")
    end = perf_counter()
    print(f"DataOnly scene={name} template_bodies={len(objects['bodies'])} template_visuals={len(objects['visuals'])} "
          f"check_ms={(checked-start)*1000:.3f} compile_ms={(compiled-checked)*1000:.3f} "
          f"publish_ms={(end-compiled)*1000:.3f} exe={info['Files'][BINARY]}")
    print("Ready:", dest)


if __name__ == "__main__":
    mode, engine, package, *options = sys.argv[1:]
    subprocess.run(["pwsh","-NoProfile","-File","Scripts/Coordination/Get-CodeLock.ps1","-Heartbeat"],
                   cwd=ROOT, check=True, stdout=subprocess.DEVNULL)
    if mode == "record":
        record(Path(engine), Path(package))
    elif mode == "update":
        update(Path(engine), Path(package).resolve(strict=True), Path(options[0]).resolve(strict=True), *options[1:])
    else:
        raise ValueError(mode)
