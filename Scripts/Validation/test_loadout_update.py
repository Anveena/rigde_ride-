"""G23. Exercise the public loadout update gate against one verified Development package."""
from copy import deepcopy
from pathlib import Path
import re
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_world_baseline as base
from test_plain_profile import negative_copy
import data_update as data
from environment import ROOT, read_json, require
import loadouts

CURRENT = ROOT/"Saved/Packages/Win64/Unified/current.txt"
EXPERIMENTS = CURRENT.parents[1]/"Experiments"
NAMES = {"Rider": "LegacyPilot", "Bike": "LegacyCycle", "Board": "LegacyBoard", "Skis": "LegacySkis"}


def default(source, kind):
    return next(x for x in source["items"] if x["is_default"] and x["kind"] == kind)


def verify_versions(info, payload):
    inventory = loadouts.inspect_catalog(payload)
    versions = {k: inventory[k] for k in ("protocol", "rules", "equipment", "appearance")}
    versions["map"] = info["Files"]["RidgeRide/Maps/Scenes.pb"]
    require(info["Versions"] == versions, "catalog / package versions")
    report = read_json(ROOT/"Saved/Reports/Tests/Loadout"/info["Version"]/"inventory.json")
    require(all(report[k] == v for k, v in inventory.items()) and report["versions"] == versions and
            report["changes"] == info.get("Changes", {}), "dependency report")
    return inventory


def run(package, out, batch):
    require(re.fullmatch("[A-Za-z0-9]+", batch) and out.is_relative_to(ROOT/"Saved/Reports"), "report arguments")
    out.mkdir(parents=True)
    work = ROOT/"Saved/Temp/Tests"/("LoadoutUpdate-"+batch)
    work.mkdir(parents=True)
    pointer = CURRENT.read_bytes()
    manifest = (package/"BuildInfo.json").read_bytes()
    original = base.check_build(package, out, "before")
    payload = (package/data.LOADOUTS).read_bytes()
    require(payload == loadouts.compile_catalog(ROOT), "expected the matching source catalog")
    before = verify_versions(original, payload)
    source = read_json(ROOT/loadouts.SOURCE)
    rows = []

    def publish(label, src, reason=None, *, install=package, interrupted=False):
        trial = work/label
        path = trial/loadouts.SOURCE
        path.parent.mkdir(parents=True)
        data.write_json(path, src, True)
        version = batch+"-"+label
        dest = EXPERIMENTS/version
        require(not dest.exists(), f"existing experiment {dest}")
        cmd = ["pwsh", "-NoProfile", "-File", "Scripts/Build/Build-Win64.ps1", "-DataOnly", "-Loadouts",
               "-BasePackage", str(install), "-Workspace", str(trial), "-Version", version]
        proc = subprocess.run(cmd, cwd=ROOT, timeout=180, creationflags=subprocess.CREATE_NO_WINDOW,
                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        log = proc.stdout.decode("utf8", errors="replace")
        (out/(label+".log")).write_text(subprocess.list2cmdline(cmd)+"\n"+log, encoding="utf8")
        require(CURRENT.read_bytes() == pointer and (package/"BuildInfo.json").read_bytes() == manifest,
                f"{label}: modified full package or current pointer")
        if reason:
            require(proc.returncode and reason in log and "Ready:" not in log and
                    (dest.exists() == interrupted) and not (dest/"BuildInfo.json").exists(), str(out/label))
        else:
            require(not proc.returncode and "DataOnly loadouts=" in log and (dest/"BuildInfo.json").is_file(),
                    str(out/label))
        rows.append(dict(case=label, exit=proc.returncode, expected=reason or "published",
                         source=data.digest(path).hex(), committed=(dest/"BuildInfo.json").exists()))
        base.write_table(out/"updates.csv", rows)
        print("PASS", label, reason or dest, flush=True)
        return dest

    for key in ("protocol", "rules"):
        publish(key, dict(source, **{key: 2}), "incompatible protocol/rules")
    physics = deepcopy(source)
    default(physics, "Rider")["rider"]["coast_rate"] = .13
    publish("Physical", physics, "incompatible gameplay or availability, full code rebuild required")
    missing = deepcopy(source)
    default(missing, "Bike")["display"]["mesh"] = "/Game/RidgeRide/Vehicles/Bikes/Absent.Absent"
    publish("MissingSource", missing, "UE Cook required: "+default(missing, "Bike")["id"]+": missing mesh")

    changed = deepcopy(source)
    aliases = {}
    for kind, target in NAMES.items():
        item = default(changed, kind)
        aliases[item["id"]] = target
        item["id"] = target
    publish("NoRedirect", changed, "incompatible gameplay or availability")
    changed["redirects"].extend(dict(old_id=k, target=v) for k, v in aliases.items())
    wrong = deepcopy(changed)
    wrong["redirects"][-1]["target"] = NAMES["Bike"]
    publish("CrossRig", wrong, "incompatible gameplay or availability")

    # Keep the contract and its outer hash consistent so each probe reaches its specific gate.
    with negative_copy(package, work) as bad:
        raw = (bad/data.CONTRACT).read_bytes()
        mesh = default(source, "Board")["display"]["mesh"].partition(".")[0]
        for key, reason in (
            ("schema_sha256", "full code rebuild required: incompatible schema_sha256"),
            ("source_sha256", "full code rebuild required: incompatible source_sha256"),
            ("cook_settings_sha256", "UE Cook required: changed settings"),
            ("shared_sources_sha256", "shared registration or physics changed"),
            ("NotInstalled", "UE Cook required: asset not installed: "+mesh),
            ("Version", "incompatible catalog versions"),
            ("Unlisted", "Incomplete binary or Cook manifest"),
        ):
            contract = data.DataContract.FromString(raw)
            info = deepcopy(original)
            if key == "NotInstalled":
                del contract.cooked_packages[mesh]
            elif key == "Version":
                info["Versions"]["equipment"] = "0"*64
            elif key == "Unlisted":
                del contract.runtime_files[data.LOADOUTS]
                del info["Files"][data.LOADOUTS]
            else:
                contract.ClearField(key)
            (bad/data.CONTRACT).write_bytes(contract.SerializeToString(deterministic=True))
            info["Files"][data.CONTRACT] = data.digest(bad/data.CONTRACT).hex().upper()
            data.write_json(bad/"BuildInfo.json", info)
            publish(key, source, reason, install=bad)

        (bad/data.CONTRACT).write_bytes(raw)
        (bad/"BuildInfo.json").write_bytes(manifest)
        # A directory at the pending file path forces a real disk write failure just before commit.
        (bad/"BuildInfo.json.partial").mkdir()
        incomplete = publish("Interrupted", changed, "BuildInfo.json.partial", install=bad, interrupted=True)
        expected = loadouts.compile_catalog(work/"Interrupted")
        require((incomplete/"BuildInfo.json.partial").is_dir() and
                (incomplete/data.LOADOUTS).read_bytes() == expected != payload, "missed last write boundary")
        for rel, digest in original["Files"].items():
            if rel != data.LOADOUTS:
                require(data.digest(incomplete/rel).hex().upper() == digest, "incomplete copy: "+rel)

    # Retry the same data under a fresh version. Never finish or reuse a failed publication.
    dest = publish("Redirect", changed)
    result = base.check_build(dest, out, "redirect")
    require(result["BaseVersion"] == original["Version"] and result["Version"] == dest.name and
            set(result["Files"]) == set(original["Files"]) and
            [k for k in original["Files"] if result["Files"][k] != original["Files"][k]] == [data.LOADOUTS],
            "unrelated package changes")
    require((dest/data.LOADOUTS).read_bytes() == expected and not (incomplete/"BuildInfo.json").exists(),
            "retry changed interrupted version")
    after = verify_versions(result, expected)
    require(before["resources"] == after["resources"] and after["redirects"] == aliases and
            result["Changes"]["redirects"] == aliases and not result["Changes"]["appearanceOnly"] and
            result["Changes"]["added"] == sorted(aliases.values()), "redirect dependencies or changes")
    require({k for k in result["Versions"] if result["Versions"][k] != original["Versions"][k]} ==
            {"equipment", "appearance"}, "redirect version separation")
    require(base.check_build(package, out, "rollback") == original and CURRENT.read_bytes() == pointer and
            (package/data.LOADOUTS).read_bytes() == payload, "rollback package changed")
    data.write_json(out/"rollback.json", dict(base=str(package), interrupted=str(incomplete), retry=str(dest),
                    current=pointer.decode("utf-8-sig").strip(), aliases=aliases,
                    before=original["Versions"], after=result["Versions"], exe=result["Files"][data.BINARY]), True)
    print("PASS interrupted publication, redirect retry and unchanged rollback package")


if __name__ == "__main__":
    pkg, report, name = sys.argv[1:]
    run(Path(pkg).resolve(strict=True), Path(report).resolve(), name)
