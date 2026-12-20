"""Publish three isolated data-only packages using the shared public build entry."""
from copy import deepcopy
from pathlib import Path
import re
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_world_baseline as base
import data_update as data
from environment import ROOT, read_json, require
import loadouts

COPIES = {"Rider11": "PilotTest", "Bike02": "CycleTest", "Snowboard02": "DeckTest", "Ski02": "PairTest"}
ALTERNATES = {"Rider11": "Rider01", "Bike02": "Bike01", "Snowboard02": "Snowboard01", "Ski02": "Ski01"}


def variants():
    src = read_json(ROOT/loadouts.SOURCE)
    by_id = {d["id"]: d for d in src["items"]}
    for key, new in COPIES.items():
        row = deepcopy(by_id[key])
        row.update(id=new, shipping=False)
        row["display"]["name"] = "QA "+new
        src["items"].append(row)
        by_id[new] = row
    src["redirects"].extend([dict(old_id="OldPilot", target="PilotTest"), dict(old_id="OldCycle", target="CycleTest")])
    yield "Add", deepcopy(src)
    src["items"].reverse()
    for row in src["items"]:
        row["display"]["name"] = "Reordered "+row["id"]
    yield "Rename", deepcopy(src)
    for key, other in ALTERNATES.items():
        for target in (key, COPIES[key]):
            # Replace the whole appearance bundle, including card and preview anchors.
            by_id[target]["display"] = dict(by_id[other]["display"], name=by_id[target]["display"]["name"])
    yield "Skin", src


def publish(package, report, batch):
    require(re.fullmatch("[A-Za-z0-9]+", batch) and report.is_relative_to(ROOT/"Saved/Reports"), "report")
    report.mkdir(parents=True)
    work = ROOT/"Saved/Temp/Tests"/("Loadouts-"+batch)
    work.mkdir(parents=True)
    info = base.check_build(package, report, "base")
    require((package/data.LOADOUTS).read_bytes() == loadouts.compile_catalog(ROOT), "base inventory")
    previous = (package/data.LOADOUTS).read_bytes()
    records = []
    for label, src in variants():
        trial = work/label
        path = trial/loadouts.SOURCE
        path.parent.mkdir(parents=True)
        data.write_json(path, src, True)
        version = batch+label
        dest = ROOT/"Saved/Packages/Win64/Experiments"/version
        cmd = ["pwsh", "-NoProfile", "-File", "Scripts/Build/Build-Win64.ps1", "-DataOnly", "-Loadouts",
               "-BasePackage", str(package), "-Workspace", str(trial), "-Version", version]
        with (report/(label+".log")).open("wb") as log:
            log.write((subprocess.list2cmdline(cmd)+"\n").encode())
            log.flush()
            subprocess.run(cmd, cwd=ROOT, timeout=240, creationflags=subprocess.CREATE_NO_WINDOW,
                           stdout=log, stderr=subprocess.STDOUT, check=True)
        check = base.check_build(dest, report, label)
        require(set(check["Files"]) == set(info["Files"]) and
                [k for k in info["Files"] if info["Files"][k] != check["Files"][k]] == [data.LOADOUTS],
                "code, map or Cook changed")
        payload = (dest/data.LOADOUTS).read_bytes()
        require(payload == loadouts.compile_catalog(trial), "recompilation differs")
        delta = loadouts.diff(previous, payload)
        require(delta["appearanceOnly"] == (label != "Add") and delta["reordered"] == (label == "Rename") and
                delta["added"] == (sorted(COPIES.values()) if label == "Add" else []) and
                len(delta["display"]) == dict(Add=0, Rename=73, Skin=8)[label], "unexpected changes")
        data.write_json(report/(label+"-delta.json"), delta, True)
        data.write_json(report/(label+".json"), src, True)
        subprocess.run([sys.executable, "-I", "-B", Path(__file__).with_name("check_loadout_branches.py"),
                        report/(label+"Scan"), path], check=True)
        records.append(dict(label=label, version=version, exe=check["Files"][data.BINARY], **check["Versions"]))
        base.write_table(report/"versions.csv", records)
        print("PASS", label, dest, flush=True)
        previous = payload
    require(base.check_build(package, report, "after") == info, "modified base")


if __name__ == "__main__":
    pkg, out, name = sys.argv[1:]
    publish(Path(pkg).resolve(strict=True), Path(out).resolve(), name)
