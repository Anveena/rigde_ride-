"""Validate authoring failures and the packaged loader, including rehashed invalid messages."""
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_world_baseline as base
from test_plain_profile import negative_copy
from environment import ROOT, read_json, require
import data_update as data
import loadouts as api


def authoring(out):
    src = read_json(ROOT/api.SOURCE)
    rows = []
    for case, change in {
        "duplicate": lambda a: a.append(deepcopy(a[0])),
        "case_collision": lambda a: a.append(dict(a[0], id=a[0]["id"].lower())),
        "bad_id": lambda a: a[1].update(id="../Alias"),
        "default": lambda a: a[0].update(is_default=False),
        "bool": lambda a: a[0].update(shipping=2),
        "bool_score": lambda a: a[0]["display"].update(score=True),
        "bool_stat": lambda a: a[0]["display"].update(values=[False]*6),
        "null_size": lambda a: a[0]["display"].update(size=None),
        "bool_attack": lambda a: a[0]["rider"].update(attack=False),
        "clip_as_mesh": lambda a: a[0]["display"].update(mesh=a[0]["display"]["idle"]),
        "texture_as_bike": lambda a: a[2]["display"].update(mesh=a[2]["display"]["atlas"]),
        "display_score": lambda a: a[2]["display"].update(score=999),
        "bad_card": lambda a: a[0]["display"].update(card_slot=69),
        "nan": lambda a: a[0]["rider"].update(coast_rate=float("nan")),
        "missing_power": lambda a: a[0]["rider"].pop("attack"),
        "missing_action": lambda a: a[0].pop("actions"),
        "wrong_strategy": lambda a: a[2].update(motion=a[-1]["motion"]),
        "wrong_mesh": lambda a: a[0]["display"].update(mesh=a[2]["display"]["mesh"]),
        "wrong_clip": lambda a: a[0]["display"].update(idle=a[1]["display"]["idle"]),
        "bad_anchors": lambda a: a[-1].update(anchors=a[2]["anchors"]),
        "race": lambda a: a[0].update(race=True),
        "wrong_contact": lambda a: a[-1].update(contact=a[2]["contact"]),
    }.items():
        variant = deepcopy(src)
        change(variant["items"])
        path = out/case/api.SOURCE
        path.parent.mkdir(parents=True)
        path.write_text(json.dumps(variant), encoding="utf8")
        try:
            api.compile_catalog(out/case)
        except (TypeError, ValueError, KeyError, OverflowError) as exc:
            rows.append(dict(case=case, error=str(exc)))
        else:
            raise ValueError("source accepted: "+case)
    base.write_table(out/"authoring.csv", rows)
    print("PASS", len(rows), "source rejections")


def runtime(pkg, out, batch):
    info = base.check_build(pkg, out, "before")
    payload = (pkg/data.LOADOUTS).read_bytes()
    rows = []

    def launch(folder, case, marker, args=(), reject=True):
        log = out/(case+".log")
        cmd = [folder/"RidgeRide.exe", "--scene", "CollisionLab", "--quick_start", "2", *args,
               "-nullrhi", "-unattended", "-nosound", "-forcelogflush", f"-abslog={log}",
               f"-UserDir={out/case}", "-seconds=4" if reject else "-ExecCmds=quit"]
        proc = subprocess.run(cmd, cwd=folder, timeout=70, creationflags=subprocess.CREATE_NO_WINDOW)
        text = log.read_text(encoding="utf-8-sig")
        require(marker in text and "Ensure condition failed" not in text and "Fatal error:" not in text, str(log))
        if reject:
            require(proc.returncode in (0, 2) and "RequestExitWithStatus(0, 2," in text and
                    "LogTemp: Error: RidgeLaunch:" in text and "RidgeReady" not in text and
                    "RidgeLoadout seat=" not in text, str(log))
        else:
            require(proc.returncode == 0 and "LogTemp: Error:" not in text and text.count("RidgeReady scene=") == 2,
                    str(log))
        rows.append(dict(case=case, exit=proc.returncode, rejected=reject, expected=marker,
                         command=subprocess.list2cmdline(cmd)))
        base.write_table(out/"runtime.csv", rows)
        print("PASS", case, marker, flush=True)
        return text

    for key, arg in [("display", "Bike14"), ("unknown", "Missing"), ("wrong_kind", "Rider01")]:
        launch(pkg, key, "no ride capability" if key == "display" else "Unavailable loadout ID",
               ["--p2_vehicle", arg])
    launch(pkg, "wrong_rider", "Unavailable loadout ID", ["--p1_rider", "Bike01"])
    work = ROOT/"Saved/Temp/Tests"
    with negative_copy(pkg, work) as test:
        for case, reason in (
            ("duplicate", "duplicate, unsorted"), ("invalid_num", "incompatible capabilities"),
            ("missing_power", "incompatible capabilities"), ("missing_action", "incompatible capabilities"),
            ("bad_strategy", "incompatible capabilities"), ("wrong_anchors", "incompatible capabilities"),
            ("invalid_ref", "invalid display reference"), ("bad_alias", "invalid redirect"),
            ("missing_resource", "missing resource"), ("rating", "invalid presentation"),
            ("protocol", "protocol or rules"), ("rules", "protocol or rules"),
            ("versions", "content version mismatch"), ("manifest", "BuildInfo.json"),
            ("file_hash", "BuildInfo.json"), ("truncated", "invalid Loadouts.pb"),
            ("missing", "invalid Loadouts.pb")):
            c = api.pb.Catalog.FromString(payload)
            defs, views = c.definitions.items, c.presentation.items
            rider = next(d for d in defs if d.kind == "Rider")
            bike = next(d for d in defs if d.kind == "Bike")
            if case == "duplicate": defs[1].id = defs[0].id
            if case == "invalid_num": rider.rider.coast_rate = float("nan")
            if case == "missing_power": rider.rider.ClearField("defense")
            if case == "missing_action": rider.ClearField("actions")
            if case == "bad_strategy": bike.motion = "Skis"
            if case == "wrong_anchors": bike.anchors = "BoardProxy"
            if case == "invalid_ref": views[1].id = views[0].id
            if case == "bad_alias": c.definitions.redirects.add(old_id="Alias", target="Unknown")
            if case == "missing_resource": views[0].mesh = "/Game/RidgeRide/Characters/Absent.Absent"
            if case == "rating": views[0].values[2] = float("inf")
            if case in ("protocol", "rules"): setattr(c, case, 2)
            c.equipment = api.version(c.definitions)
            c.appearance = api.version(c.presentation)
            if case == "versions": c.equipment = "0"*64
            raw = c.SerializeToString(deterministic=True)
            if case == "truncated": raw = raw[:-1]
            manifest = deepcopy(info)
            manifest["Files"][data.LOADOUTS] = "0"*64 if case == "file_hash" else sha256(raw).hexdigest().upper()
            manifest["Versions"].update(equipment=c.equipment, appearance=c.appearance)
            if case == "manifest": manifest["Versions"]["rules"] += 1
            data.write_json(test/"BuildInfo.json", manifest)
            (out/(case+".pb")).write_bytes(raw)
            (test/data.LOADOUTS).write_bytes(raw)
            if case == "missing": (test/data.LOADOUTS).unlink()
            launch(test, case, reason)
    experiment = ROOT/"Saved/Packages/Win64/Experiments"
    launch(experiment/(batch+"-Interrupted"), "interrupted", "BuildInfo.json")
    args = "--p1_rider Rider01 --p1_vehicle Bike01 --p2_vehicle Ski01".split()
    text = launch(experiment/(batch+"-Redirect"), "redirect", "rider=LegacyPilot bike=LegacyCycle", args, False)
    require("equipment=LegacySkis" in text, "legacy ski")
    launch(experiment/(batch+"-Redirect"), "redirect_board", "equipment=LegacyBoard",
           ["--p1_vehicle", "Snowboard01"], False)
    launch(pkg, "rollback", "rider=Rider01 bike=Bike01 equipment=Bike01", args, False)
    require(info == base.check_build(pkg, out, "after"), "base changed")


if __name__ == "__main__":
    pkg, dest, batch = sys.argv[1:]
    report = Path(dest).resolve()
    report.mkdir(parents=True)
    authoring(report)
    runtime(Path(pkg).resolve(strict=True), report, batch)
