"""G24 reference profiles. All distances in cm except explicitly labelled mm."""
from math import acos, degrees, isfinite

RIDER = {"Root": "Rider11Race", "Pelvis": "Root", "Spine01": "Pelvis", "Spine02": "Spine01",
         "Chest": "Spine02", "Neck": "Chest", "Head": "Neck"}
BIKE = {"SteerPivot": "Bike01", "ForkSlider": "SteerPivot", "FrontAxle": "ForkSlider",
        "RearAxle": "Swingarm", "Swingarm": "Bike01", "CrankPivot": "Bike01",
        "SeatpostAxis": "Bike01", "SaddleContact": "SeatpostAxis", "SaddleGrab": "SeatpostAxis",
        "ShockMount_A": "Bike01", "ShockMount_B": "ShockRocker", "ShockRocker": "Bike01",
        "Freehub": "Swingarm", "Chain": "Swingarm"}
SKIS = {}
BOARD = {f"Grab_{end}_{edge}": "Snowboard01" for end in ("Nose", "Waist", "Tail")
         for edge in ("Toe", "Heel")}
for side in "LR":
    for base, chain in (("Chest", "Clavicle UpperArm LowerArm Hand Palm"),
                        ("Pelvis", "Thigh Calf Foot Toe Tip"), ("Hand_"+side, "Fingers"),
                        ("Foot_"+side, "Heel"), ("Foot_"+side, "Sole")):
        for bone in chain.split():
            RIDER[bone+"_"+side] = base
            base = bone+"_"+side
    BIKE.update({"Grip_"+side: "SteerPivot", "Pedal_"+side: "CrankPivot",
                 "PedalContact_"+side: "Pedal_"+side})
    SKIS["Binding_"+side] = "Ski_"+side
    for end in ("Tip", "Waist", "Tail"):
        for edge in ("Inside", "Outside"):
            SKIS[f"Grab_{side}_{end}_{edge}"] = "Ski_"+side
    for end in ("Rear", "Shovel"):
        for edge in "LR":
            SKIS[f"Edge_{side}_{end}_{edge}"] = "Ski_"+side
for end in ("Front", "Rear"):
    BOARD["Binding_"+end] = "Snowboard01"
for profile, ends in ((BOARD, ("Front", "Rear")), (SKIS, "LR")):
    for end in ends:
        for mark in ("BootSole", "Toe", "Heel"):
            profile[mark+"_"+end] = "Binding_"+end


def structure(inventory, profile):
    """Resolve by glTF node index first. A namesake outside the skin is not a joint."""
    nodes = inventory["nodes"]
    joints = {j for skin in inventory["skin_joints"] for j in skin}
    for name, parent in profile.items():
        found = [n for n in nodes if n["name"] == name]
        if len(found) != 1:
            yield ("MISSING_BONE" if profile is RIDER else "ANCHOR_COUNT", name, len(found), 1)
            continue
        node = found[0]
        if profile is RIDER and node["id"] not in joints:
            yield ("NOT_JOINT", name, node["id"], "skin.joints")
        actual = None if node["parent"] is None else nodes[node["parent"]]["name"]
        if actual != parent:
            yield ("PARENT", name, actual, parent)


def assignment(bindings, expected):
    for socket, side in expected.items():
        if bindings.get(socket) != side:
            yield ("FOOT_SIDE", socket, bindings.get(socket), side)


def axis_error(name, actual, expected, limit=1.0):
    if not 0.999 <= actual.length <= 1.001:
        yield ("AXIS_LENGTH", name, actual.length, 1)
    else:
        angle = degrees(actual.angle(expected))
        if not angle <= limit:
            yield ("AXIS_DEG", name, angle, limit)


def hinge(name, a, b, distance, limits):
    # Endpoint is the demanded wrist/ankle before clamping. Zero flexion = straight.
    if not 0 < a or not 0 < b or not abs(a-b) <= distance <= a+b:
        yield ("UNREACHABLE", name, distance, [abs(a-b), a+b])
        return
    flex = degrees(acos(max(-1, min(1, (distance**2-a*a-b*b)/(2*a*b)))))
    if not limits[0] <= flex <= limits[1]:
        yield ("FLEXION_DEG", name, flex, limits)


def position(name, error):
    if not 0 <= error <= 0.05:
        yield ("ANCHOR_CM", name, error, 0.05)


def contact(name, error, gap_min, gap_max):
    yield from position(name, error)
    if not -0.001 <= gap_min <= gap_max <= 0.02:
        yield ("SURFACE_CM", name, [gap_min, gap_max], [-0.001, 0.02])


def sequence(rows):
    """Rows carry (required, locked, error, angle, tangential drift), at 120 Hz."""
    for step, (required, locked, error, angle, drift) in enumerate(rows):
        if required != locked:
            yield ("LOCK_STEP", step, locked, required)
        if locked and not (0 <= error <= 0.05 and 0 <= angle <= 1 and 0 <= drift <= 0.05):
            yield ("RECONTACT", step, [error, angle, drift], [0.05, 1, 0.05])


def crossing(samples, projection):
    if len(samples) != 121 or not projection:
        yield ("SWEEP", "Cross", [len(samples), len(projection)], "121 + crossing")
    for step, gaps in enumerate(samples):
        if len(gaps) != 9 or any(not isfinite(g) or g <= 0 for g in gaps):
            yield ("INTERSECTION_MM", step, gaps, "9 positive distances")
    for step, station, height, clearance in projection:
        if not (abs(height-130) <= 0.01 and clearance > 0):
            yield ("LIFT_MM", step, [station, height, clearance], "130 mm lift, positive gap")
