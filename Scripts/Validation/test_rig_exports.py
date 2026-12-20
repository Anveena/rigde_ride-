"""Blender 5.3 read-only G24 export regression. Run from Sports, -- <new report path>."""
import hashlib
import json
import sys
from collections import Counter
from copy import deepcopy
from math import cos, degrees, sin, tau
from pathlib import Path

import bpy
from mathutils import Quaternion, Vector

sys.dont_write_bytecode = True
sys.path[:0] = [str(Path(__file__).resolve().parent),
                str(Path(".agents/skills/ridge-model-capability-qa/scripts").resolve()),
                str(Path("Saved/Work/Tools/hero_deps").resolve())]
import inspect_asset
import inspect_hero as ski
import rig_contract as check

ASSETS = {
    "Rider11Race": "Characters/Rider11", "Rider01Display": "Characters/Rider01",
    "Bike01": "Vehicles/Bikes/Bike01", "Snowboard01": "Vehicles/Snowboards/Snowboard01",
    "Ski02": "Vehicles/Skis/Ski02",
}
paths = {name: Path("Assets", folder, "Export", name+".glb") for name, folder in ASSETS.items()}
out = Path(sys.argv[sys.argv.index("--")+1])
out.mkdir(parents=True, exist_ok=False)
cases = []


def save(file, rows):
    (out/file).write_text(json.dumps(rows, indent=2, ensure_ascii=False, allow_nan=False), encoding="utf8")


def case(name, findings, expected=None):
    issues = list(findings)
    ok = ([row[0] for row in issues] == ([expected] if expected else []))
    cases.append(dict(name=name, expected=expected or "clean", passed=ok, issues=issues))
    save("cases.json", cases)
    if not ok:
        raise ValueError(f"{name}: {issues[:3]} expected {expected or 'clean'}")


def load(name, reset=True):
    if reset:
        bpy.ops.wm.read_factory_settings(use_empty=True)
        bpy.context.scene.render.fps = 30
    bpy.ops.import_scene.gltf(filepath=str(paths[name].resolve()))
    bpy.context.view_layer.update()
    return bpy.context.scene.objects


def metadata():
    data = {name: inspect_asset.inspect(path) for name, path in paths.items()}
    save("exports.json", data)
    for name, profile in (("Rider11Race", check.RIDER), ("Bike01", check.BIKE),
                          ("Snowboard01", check.BOARD), ("Ski02", check.SKIS)):
        case(name, check.structure(data[name], profile))
    display = data["Rider01Display"]
    # Bind aliases only. Never synthesize intermediate joints or measurements.
    mapped = deepcopy(display)
    aliases = {"forearm": "LowerArm", "upperarm": "UpperArm", "spine": "Spine01",
               "Rider01Display": "Rider11Race"}
    for n in mapped["nodes"]:
        key, sep, side = n["name"].partition("_")
        n["name"] = aliases.get(key, key.title()) + sep + side.upper()
    missing = list(check.structure(mapped, check.RIDER))
    save("Rider01-gaps.json", missing)
    absent = {"Spine02", "Neck"} | {n+"_"+s for s in "LR" for n in
                                    ("Clavicle", "Palm", "Toe", "Tip", "Fingers", "Heel", "Sole")}
    if ({m[1] for m in missing if m[0] == "MISSING_BONE"} != absent
            or {m[1] for m in missing if m[0] == "PARENT"} != {"Chest", "Head", "UpperArm_L", "UpperArm_R"}
            or len(missing) != 20 or len(display["skin_joints"]) != 1 or len(display["skin_joints"][0]) != 17):
        raise ValueError("Rider01 display baseline changed, review Rider01-gaps.json")
    broken = deepcopy(data["Rider11Race"])
    palm = next(n for n in broken["nodes"] if n["name"] == "Palm_L")
    broken["skin_joints"][0].remove(palm["id"])
    case("Rider11Race.Palm_L not skinned", check.structure(broken, check.RIDER), "NOT_JOINT")
    palm["name"] = "removed"
    case("Rider11Race.Palm_L absent", check.structure(broken, check.RIDER), "MISSING_BONE")
    broken = deepcopy(data["Bike01"])
    next(n for n in broken["nodes"] if n["name"] == "Grip_R")["parent"] = None
    case("Bike01.Grip_R detached", check.structure(broken, check.BIKE), "PARENT")
    return data, missing


def ue(v):
    return [-v.y, -v.x, v.z]


def bind_lengths(rig, names):
    a, b, c = [rig.matrix_world @ rig.data.bones[n].head_local*100 for n in names]
    return [(a-b).length, (b-c).length]


def display():
    objs = load("Rider01Display")
    rig = next(obj for obj in objs if obj.type == "ARMATURE")
    save("Rider01-bind-cm.json", {s: [bind_lengths(rig, [n+"_"+s for n in group])
         for group in (("upperarm", "forearm", "hand"), ("thigh", "calf", "foot"))] for s in "lr"})


def skin(rig):
    result = {}
    helpers = {bone.custom_shape for bone in rig.pose.bones}
    for obj in bpy.context.scene.objects:
        if obj.type != "MESH" or obj in helpers:
            continue
        groups = {g.index for g in obj.vertex_groups if g.name in rig.data.bones}
        weights = []
        for vertex in obj.data.vertices:
            if any(g.group not in groups or not 0 <= g.weight <= 1 for g in vertex.groups):
                raise ValueError(f"{obj.name}: invalid joint or weight on vertex {vertex.index}")
            weights.append(sum(g.weight for g in vertex.groups))
        result[obj.name] = [len(weights), min(weights), max(weights)]
        if obj.find_armature() != rig or not 0.9999 <= min(weights) <= max(weights) <= 1.0001:
            raise ValueError(f"{obj.name} skin: {result[obj.name]}")
    if len(result) != 12:
        raise ValueError("expected all 12 Rider11Race skinned meshes")
    return result


def pins(objs, side, target):
    # Same measured stud surface as review_rider11_race.py, in cm.
    sole = objs["Rider11_Onyx"].evaluated_get(bpy.context.evaluated_depsgraph_get())
    inv = sole.matrix_world.inverted()
    steel = objs["Pedal_"+side+" - Steel"]
    gaps = []
    for vertex in steel.data.vertices:
        pin = steel.matrix_world @ vertex.co
        if abs(pin.z-target.z) >= 0.0001:
            continue
        origin = inv @ (pin-Vector((0, 0, 0.04)))
        hit, pt, _, _ = sole.ray_cast(origin, inv.to_3x3() @ Vector((0, 0, 1)))
        if not hit:
            raise ValueError(f"{side} missed shoe at {pin}")
        gaps.append(((sole.matrix_world @ pt).z-pin.z)*100)
    if len(gaps) != 120:
        raise ValueError(f"{side} stud sample count {len(gaps)}")
    return min(gaps), max(gaps)


def bike():
    objs = load("Rider11Race")
    rig = next(obj for obj in objs if obj.type == "ARMATURE")
    save("skin.json", skin(rig))
    bones = rig.pose.bones
    objs = load("Bike01", reset=False)
    anchors = {}
    for name in check.BIKE:
        obj = objs[name]
        anchors[name] = dict(parent=obj.parent.name, position_cm=ue(obj.matrix_world.translation*100),
                             axis_ue=ue(Vector(obj["axis_blender"])) if "axis_blender" in obj else None)
    save("bike-anchors.json", anchors)
    for name in ("FrontAxle", "RearAxle", "CrankPivot", "Pedal_L", "Pedal_R"):
        case("Bike01."+name+" spin", check.axis_error(name, Vector(anchors[name]["axis_ue"]),
                                                      Vector((0, -1, 0))))
    rig.animation_data.action = bpy.data.actions["RacePedal"]
    rows, issues, subframes = [], [], []
    for step in range(121):
        bpy.context.scene.frame_set(1+step//4, subframe=(step % 4)/4)
        for name, direction in (("CrankPivot", 1), ("Pedal_L", -1), ("Pedal_R", -1)):
            obj = objs[name]
            obj.rotation_mode = "QUATERNION"
            obj.rotation_quaternion = Quaternion((1, 0, 0), direction*tau*step/120)
        bpy.context.view_layer.update()
        for side in "LR":
            foot = objs["PedalContact_"+side].matrix_world.translation
            low, high = pins(objs, side, foot)
            # Positive crank advance, zero at left-forward in BikeMount. Retain Bike01 dimensions.
            phase = tau*(0.5+step/120)
            sign = -1 if side == "L" else 1
            reference = Vector((-19.5-sign*16.5*cos(phase), sign*16.6, 36.6+sign*16.5*sin(phase)))
            delta = (Vector(ue(foot*100))-reference).length
            if delta > 0.001:
                issues.append(("PHASE_CM", f"{step}/PedalContact_{side}", delta, 0.001))
            for end, socket, chain, limits in (
                    ("Palm", "Grip", ("UpperArm", "LowerArm", "Hand"), (2, 150)),
                    ("Sole", "PedalContact", ("Thigh", "Calf", "Foot"), (2, 155))):
                tag = end+"_"+side
                location = f"RacePedal/{step}/{tag}"
                anchor = objs[socket+"_"+side]
                target = anchor.matrix_world.translation*100
                marker = rig.matrix_world @ bones[tag].head * 100
                axis = (rig.matrix_world.to_3x3() @ bones[tag].vector).normalized()
                goal = -(anchor.matrix_world.to_3x3() @ Vector(anchor["axis_blender"]))
                names = [n+"_"+side for n in chain]
                a, b, c = [rig.matrix_world @ bones[n].head*100 for n in names]
                lengths = [(a-b).length, (b-c).length]
                bind = bind_lengths(rig, names)
                if max(abs(x-y) for x, y in zip(lengths, bind)) > 0.001:
                    issues.append(("STRETCH_CM", location, lengths, bind))
                # Offset comes from the current end orientation, not a rescaled bone.
                demand = (target-(marker-c)-a).length
                error = (marker-target).length
                gap = [low, high] if end == "Sole" else None
                rows.append(dict(step=step, marker=tag, target_cm=ue(target), measured_cm=ue(marker),
                                 axis_deg=degrees(axis.angle(goal)), error_cm=error, gap_cm=gap,
                                 links_cm=lengths, demand_cm=demand, flexion_deg=degrees((b-a).angle(c-b))))
                issues.extend(check.axis_error(location, axis, goal))
                issues.extend(check.hinge(location, *bind, demand, limits))
                findings = list(check.contact(location, error, *gap)) if gap else list(check.position(location, error))
                (subframes if step % 4 else issues).extend(findings)
                if step == 0 and tag == "Palm_L":
                    case("Bike01.Grip_L reversed", check.axis_error(location, axis, -goal), "AXIS_DEG")
                    far = target+Vector((0, 0, 150))
                    case("Bike01.Grip_L too far", check.hinge(location, *bind, (far-(marker-c)-a).length, limits),
                         "UNREACHABLE")
                    case("Rider11Race.LowerArm_L straight", check.hinge(location, *lengths,
                                                                       sum(lengths), limits), "FLEXION_DEG")
                if step == 0 and tag == "Sole_R":
                    moved = target+Vector((0, 0, 1))
                    case("Bike01.PedalContact_R floating", check.contact(location, (moved-marker).length, low, high),
                         "ANCHOR_CM")
                    case("Bike01.PedalContact_R penetration", check.contact(location, error, low-1, high),
                         "SURFACE_CM")
    save("pedal.json", rows)
    save("interpolation.json", {"status": "FAIL" if subframes else "PASS", "issues": subframes})
    print(f"RacePedal interpolation: {'FAIL' if subframes else 'PASS'} ({len(subframes)} findings)")
    case("RacePedal 31 baked frames x 4 contacts", issues)
    return rows, subframes


def snow():
    objs = load("Snowboard01")
    feet = {end: objs["Binding_"+end]["foot"] for end in ("Front", "Rear")}
    expected = {"Front": "L", "Rear": "R"}
    case("Snowboard01.Regular", check.assignment(feet, expected))
    case("Snowboard01 swapped front", check.assignment(dict(feet, Front="R"), expected), "FOOT_SIDE")
    case("Snowboard01 synthetic Goofy", check.assignment({"Front": "R", "Rear": "L"},
                                                         {"Front": feet["Rear"], "Rear": feet["Front"]}))
    objs = load("Ski02")
    feet = {s: objs["BootSole_"+s].parent.parent["side"] for s in "LR"}
    case("Ski02 soles", check.assignment(feet, {"L": "L", "R": "R"}))
    swapped = {"L": feet["R"], "R": feet["L"]}
    for side in "LR":
        case("Ski02 swapped "+side, check.assignment(swapped, {side: side}), "FOOT_SIDE")
    result = {"fcl": ski.fcl.__version__, "slope": ski.slope_probe(bpy.context.scene)}
    groups = {}
    for side in "LR":
        metrics, groups[side], _ = ski.inspect(side)
        if metrics["sole_other_gap_mm"] <= 0 or min(metrics["roll_min_mm"]) <= 0:
            raise ValueError(f"Ski02/{side} boot or roll clearance")
        result[side] = metrics
    result["order"] = ["ski", "hardware", "sole"]
    result["sweep"] = ski.sweep(groups)
    save("ski.json", result)
    for action, row in result["sweep"].items():
        if action in ("Cross", "DoubleMute"):
            case("Ski02 "+action, check.crossing(row["samples_mm"], row["cross_step_station_height_clearance_mm"]))
        elif not row["minimum_mm"] > 0:
            raise ValueError(f"{action} overlap at {row['at_step']}")
    cross = result["sweep"]["Cross"]
    # Recompute the peak with both actual meshes at the same height.
    for side in "LR":
        rot, loc = ski.pose("Cross", side, 1)
        loc[2] = 0
        for obj in groups[side]:
            obj.setTransform(ski.fcl.Transform(rot, loc))
    samples = list(cross["samples_mm"])
    samples[60] = [ski.gap(a, b) for a in groups["L"] for b in groups["R"]]
    projection = cross["cross_step_station_height_clearance_mm"]
    case("Ski02 Cross/60 no separation", check.crossing(samples, projection), "INTERSECTION_MM")
    lowered = [row if row[0] != 60 else [60, row[1], 0, row[3]-row[2]] for row in projection]
    case("Ski02 Cross/60 lowered before uncrossing", check.crossing(cross["samples_mm"], lowered), "LIFT_MM")


def summary(rows, subframes, missing):
    # A green diagnostic suite must not confer a green asset assessment.
    report = {"fixture_checks": len(cases), "formal_race": "UNVERIFIED",
              "Rider01Display_fit": "FAIL" if missing else "PASS",
              "Rider11Race_interpolation": "FAIL" if subframes else "PASS",
              "issues": dict(Counter(row[0] for row in missing+subframes))}
    for name in ("Palm_L", "Palm_R", "Sole_L", "Sole_R"):
        group = [r for r in rows if r["marker"] == name]
        worst = max(group, key=lambda r: r["error_cm"])
        bad = {int(x[1].split("/")[1]) for x in subframes if x[1].endswith(name)}
        run = longest = 0
        for r in group:
            run = run+1 if r["step"] in bad else 0
            longest = max(longest, run)
        report[name] = dict(first_failed=min(bad, default=None), failed_steps=len(bad), longest=longest,
                            peak_step=worst["step"], peak_cm=worst["error_cm"],
                            baked_peak_cm=max(r["error_cm"] for r in group if r["step"] % 4 == 0))
        if name.startswith("Sole"):
            report[name]["min_gap_cm_step"] = min((r["gap_cm"][0], r["step"]) for r in group)
            report[name]["max_gap_cm_step"] = max((r["gap_cm"][1], r["step"]) for r in group)
    save("assessment.json", report)
    print(json.dumps(report))
    # Detect changes to the measured defect as well as new defects. Never accept
    # tighter or looser contact limits on the strength of this negative fixture.
    for name in ("Palm_L", "Palm_R", "Sole_L", "Sole_R"):
        found = report[name]
        if name.startswith("Palm"):
            if found["failed_steps"]:
                raise ValueError(f"{name} unexpected interpolation defect")
        elif (found["first_failed"], found["failed_steps"], found["longest"]) != (1, 90, 3):
            raise ValueError(f"{name} interpolation changed, review assessment.json")


def main():
    data, missing = metadata()
    display()
    rows, subframes = bike()
    snow()
    good = (True, True, 0.05, 1, 0.05)
    free = (False, False, 40, 90, 20)
    case("synthetic release/relock", check.sequence([good, free, good]))
    case("synthetic delayed relock", check.sequence([good, free, (True, False, 0, 0, 0)]), "LOCK_STEP")
    case("synthetic retained lock", check.sequence([good, (False, True, 0, 0, 0)]), "LOCK_STEP")
    case("synthetic sliding relock", check.sequence([good, free, (True, True, 0, 0, 0.051)]), "RECONTACT")
    for name, path in paths.items():
        if hashlib.sha256(path.read_bytes()).hexdigest() != data[name]["sha256"]:
            raise ValueError(f"{path} changed")
    summary(rows, subframes, missing)
    print(f"{bpy.app.version_string}: {len(cases)} export checks, fixture scope only")


if __name__ == "__main__":
    main()
