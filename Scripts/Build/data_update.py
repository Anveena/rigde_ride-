"""Offline compatibility gate and isolated publication for a profile scene or the loadout catalog."""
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
import loadouts

CONTRACT = "DataContract.pb"
MAPS = "RidgeRide/Maps"
LOADOUTS = "RidgeRide/Loadouts.pb"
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
    return DataContract(major=2, engine=ue, python_runtime=generate.PY_VERSION,
                        compiler=subprocess.check_output([generate.PROTOC, "--version"], text=True).strip(),
                        schema_sha256=fingerprint((ROOT/"Protocol").rglob("*.proto")),
                        source_sha256=fingerprint([ROOT/"RidgeRide.uproject", *(ROOT/"Source").rglob("*"),
                                                   *(ROOT/"Scripts/Build").glob("*.py"),
                                                   ROOT/"Scripts/Build/Get-CookDirectories.ps1",
                                                   ROOT/"Scripts/Build"/("Build-Mac.ps1" if generate.MAC else "Build-Win64.ps1"),
                                                   *(ROOT/"Scripts/Protocol").glob("*.py")]),
                        cook_settings_sha256=sha256(digest(engine/"Build/Build.version") +
                                                     fingerprint((ROOT/"Config").rglob("*.ini"))).digest(),
                        shared_sources_sha256=fingerprint([ROOT/"Config/RidgeScenes.json",
                                                            *(ROOT/"Assets/Physics").glob("*.json")]))


def prepare(output):
    payload = loadouts.compile_catalog(ROOT)
    inventory = loadouts.inspect_catalog(payload)
    with TemporaryDirectory(dir=output) as stage:
        pending = Path(stage)/"Loadouts.pb"
        pending.write_bytes(payload)
        pending.replace(output/pending.name)
    print(f"Prepared {len(inventory['items'])} loadouts, {len(payload)} bytes")


def versions(info, inventory):
    keys = ("protocol", "rules", "equipment", "appearance")
    return dict(map=info["Files"][f"{MAPS}/{wire.CATALOG}"], **{k: inventory[k] for k in keys})


def check_loadouts(package, contract):
    inventory = loadouts.inspect_catalog((package/LOADOUTS).read_bytes())
    check_assets(contract, inventory["resources"])
    return inventory


def complete(package, info, contract):
    # Both the public launcher and the game require a committed manifest.
    for rel, value in info["Files"].items():
        require(digest(package/rel).hex().upper() == value.upper(), f"copy mismatch: {rel}")
    inventory = check_loadouts(package, contract)
    info["Versions"] = versions(info, inventory)
    report = ROOT/"Saved/Reports/Tests/Loadout"/info["Version"]
    report.mkdir(parents=True, exist_ok=True)
    with (report/"inventory.json").open("x", encoding="utf8") as output:
        json.dump(dict(inventory, versions=info["Versions"], changes=info.get("Changes", {})),
                  output, allow_nan=False, ensure_ascii=False, indent=2)
    pending = package/"BuildInfo.json.partial"
    write_json(pending, info, True)
    pending.rename(package/"BuildInfo.json")


def record(engine, package):
    info = read_json(package/"BuildInfo.json.partial")
    contract = dependencies(engine)
    contract.base_version = info["Version"]
    require(contract.engine == info["Engine"], "engine mismatch")
    for name, value in info["Files"].items():
        contract.runtime_files[name] = bytes.fromhex(value)
    cooked = ROOT/"Saved/Cooked"/("Mac" if generate.MAC else "Windows")/"RidgeRide/Content"
    # Include materials and textures as well as the meshes and atlases named by the catalog.
    for folder in ("Environment", "Characters", "Vehicles", "UI"):
        before = len(contract.cooked_packages)
        for asset in (cooked/"RidgeRide"/folder).rglob("*.uasset"):
            rel = asset.relative_to(cooked)
            key = "/Game/"+rel.with_suffix("").as_posix()
            contract.cooked_packages[key] = digest(ROOT/"Content"/rel)
        require(len(contract.cooked_packages) > before, f"no cooked {folder} assets")
    for file in package.joinpath(MAPS).glob("*.visuals.pb"):
        views = wire.pb.VisualBindings.FromString(file.read_bytes())
        check_assets(contract, (v.mesh for v in views.bindings if v.mesh))
    (package/CONTRACT).write_bytes(contract.SerializeToString(deterministic=True))
    info["Files"][CONTRACT] = digest(package/CONTRACT).hex().upper()
    complete(package, info, contract)
    print(f"Recorded {len(contract.cooked_packages)} cooked packages in {CONTRACT}")


def check_assets(contract, references):
    for ref in references:
        key = ref.partition(".")[0]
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
        require(re.fullmatch(r"/Game/RidgeRide/(Environment|Characters|Vehicles|UI)/[\w/•-]+", key),
                f"Invalid Cook path: {key}")
        source = ROOT/"Content"/(key[6:]+".uasset")
        require(source.is_file() and digest(source)==expected, f"{COOK}: changed or missing asset: {key}")
    require(info["Version"] == saved.base_version and info["Engine"] == saved.engine and
            info["Configuration"] == "Development", "Expected an original full Development package")
    require(set(info["Files"]) == set(saved.runtime_files) | {CONTRACT}
            and {BINARY, LOADOUTS, f"{MAPS}/{wire.CATALOG}"} <= set(saved.runtime_files),
            "Incomplete binary or Cook manifest")
    for name, sha in saved.runtime_files.items():
        file = (package/name).resolve()
        require(file.is_relative_to(package) and file.is_file() and
                digest(file) == sha == bytes.fromhex(info["Files"][name]),
                f"{REBUILD if name.endswith('.exe') else COOK}: package mismatch: {name}")
    actual = {p.relative_to(package).as_posix() for p in (package/"RidgeRide/Content/Paks").glob("*") if p.is_file()}
    require(actual == {n for n in saved.runtime_files if n.startswith("RidgeRide/Content/Paks/")},
            f"{COOK}: package inventory changed")
    require(info.get("Versions") == versions(info, check_loadouts(package, saved)),
            f"{REBUILD}: incompatible catalog versions")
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


def destination(package, workspace, version):
    require(re.fullmatch(r"[\w][\w.-]*", version) and not version.endswith("."), "Invalid version")
    require(workspace.is_relative_to((ROOT/"Saved/Temp").resolve()) and workspace != ROOT/"Saved/Temp",
            "Use an isolated workspace beneath Saved/Temp")
    require(not any(p.is_symlink() or p.is_junction() for p in workspace.rglob("*")), "Linked workspace")
    dest = ROOT/"Saved/Packages/Win64/Experiments"/version
    require(not dest.exists() and dest.parent.resolve().is_relative_to(ROOT/"Saved/Packages") and
            not dest.resolve().is_relative_to(package), "Invalid or existing output")
    return dest


def copy_base(package, dest, skip):
    def exclude(folder, names):
        return [n for n in names if n in ("Profile", "Saved", "BuildInfo.json", "测试说明.md") or
                (Path(folder)/n).relative_to(package).as_posix() in skip]

    # Reserve a new version exclusively. An interrupted copy has no completion marker.
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copytree(package, dest, ignore=exclude)


def update_loadouts(engine, package, workspace, version):
    dest = destination(package, workspace, version)
    info, contract = verify_base(engine, package)
    payload = loadouts.compile_catalog(workspace)
    inventory = loadouts.inspect_catalog(payload)
    check_assets(contract, inventory["resources"])
    changes = loadouts.diff((package/LOADOUTS).read_bytes(), payload)
    info.update(Version=version, BaseVersion=contract.base_version, Changes=changes)
    info["Files"][LOADOUTS] = sha256(payload).hexdigest().upper()
    copy_base(package, dest, {LOADOUTS})
    (dest/LOADOUTS).write_bytes(payload)
    complete(dest, info, contract)
    print(f"DataOnly loadouts={len(inventory['items'])} exe={info['Files'][BINARY]}")
    print("Ready:", dest)


def update(engine, package, workspace, scene, version):
    start = perf_counter()
    dest = destination(package, workspace, version)
    entry = scene_input(workspace, scene)
    info, contract = verify_base(engine, package)
    catalog = wire.read_catalog(package/MAPS,verify=True)
    require(catalog["default"] == read_json(ROOT/"Config/RidgeScenes.json")["default"], "Unexpected default")
    idx = next(i for i,e in enumerate(catalog["scenes"]) if e["id"] == scene)
    old = catalog["scenes"][idx]
    require(old["level"] == entry["level"] and "field" not in old, "Level change requires Cook")
    checked = perf_counter()
    objects = verify_maps.check_scene(entry, workspace, compact=True)
    check_assets(contract, (v["mesh"] for v in objects["visuals"] if "mesh" in v))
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
        copy_base(package, dest, removed | {f"{MAPS}/{wire.CATALOG}", scene+".cmd"})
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
    (dest/(name+".cmd")).write_text('@echo off\ncd /d "%~dp0"\nstart "" "RidgeRide.exe" '
        f'-UserDir="%~dp0Profile" --scene {name} --quick_start 1 %*\n', encoding="ascii")
    complete(dest, info, contract)
    end = perf_counter()
    print(f"DataOnly scene={name} template_bodies={len(objects['bodies'])} template_visuals={len(objects['visuals'])} "
          f"check_ms={(checked-start)*1000:.3f} compile_ms={(compiled-checked)*1000:.3f} "
          f"publish_ms={(end-compiled)*1000:.3f} exe={info['Files'][BINARY]}")
    print("Ready:", dest)


if __name__ == "__main__":
    mode, engine, package, *options = sys.argv[1:]
    subprocess.run(["pwsh","-NoProfile","-File","Scripts/Coordination/Get-CodeLock.ps1","-Heartbeat"],
                   cwd=ROOT, check=True, stdout=subprocess.DEVNULL)
    if mode == "prepare":
        prepare(Path(package))
    elif mode == "record":
        record(Path(engine), Path(package))
    elif mode in ("update", "loadouts"):
        publish = update if mode == "update" else update_loadouts
        publish(Path(engine), Path(package).resolve(strict=True), Path(options[0]).resolve(strict=True), *options[1:])
    else:
        raise ValueError(mode)
