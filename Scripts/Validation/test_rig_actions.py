"""Cross-check the G24 action contract against production tables, without running UE."""
import argparse
import csv
import hashlib
import re
from pathlib import Path

STANDARDS = Path("Docs/Art/Standards")
TABLE = STANDARDS / "G24动作映射.csv"
GUIDE = STANDARDS / "G24动作说明.md"
INPUT = Path("Docs/Game/花式输入与体能.md")
SOURCE = Path("Source/RidgeRide")
MOVES = SOURCE / "Gameplay/Tricks/RideStyle.h"
STATE = SOURCE / "Simulation/Common/RideState.h"
RIGS = ("Bike", "Board", "Skis")
FIELDS = "Rig Code Signature Input Name Steps Pose Rotation Hands Feet Hold Extend Return Interrupt".split()
BASE = ("Idle Pedal Steer Balance Wheel Edge Jump Land Swap Attack Hit Falling Rising "
        "Running Lifting Mounting SnowRecovery").split()


def read(path):
    return path.read_text(encoding="utf-8-sig")


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def rows(path):
    for line in read(path).splitlines():
        if line.startswith("|"):
            yield [cell.strip() for cell in line.strip("|").split("|")]


def chord(code):
    if code >= 64:
        return f"RT 按住 {['←→', '↑↓', '↓↑'][code - 64]} 松开"
    return "+".join(key for bit, key in enumerate("LB LT RB RT Y X".split()) if code & (1 << bit))


def entries(text, group):
    body = re.search(r"\b" + group + r"\[\]\s*=\s*\{(.*?)\};", text, re.S)
    require(body, f"missing C++ table {group}")
    pattern = r'\{(?:E|EAirMove)::(\w+),TEXT\("([^"]+)"\),(\d+),(\d+),(\d+)\}'
    result = re.findall(pattern, re.sub(r"\s*,\s*", ",", body[1]))
    require(len(result) == body[1].count("{"), f"unparsed rows in {group}")
    return result


def inventory():
    labels = {}
    for row in rows(INPUT):
        if row[0].startswith(("LB", "LT", "RB", "RT")):
            require(len(row) == 6 and row[0] not in labels, f"{INPUT} duplicate/malformed {row}")
            labels[row[0]] = [cell.split(" · ")[0].split(" / ") for cell in row[3:]]
    require(len(labels) == 33, f"{INPUT} expected 33 chords, got {len(labels)}")
    alternate = entries(read(STATE), "Alternate")
    require(len(alternate) == 3, f"{STATE} missing signature")
    source = read(MOVES)
    result = {}
    for i, rig in enumerate(RIGS):
        primary = entries(source, rig)
        require(len(primary) == 33 and len({r[-1] for r in primary}) == 33, f"{rig} expected 33 distinct codes")
        for index, (pose, name, steps, _points, raw) in enumerate(primary + [alternate[i]]):
            code = int(raw)
            sig = "Alternate" if index == len(primary) else "Standard" if code == 31 else "Any"
            key = rig, raw, sig
            require(sig != "Alternate" or code == 31, f"{key} wrong alternate code")
            names = labels.get(chord(code), [[], [], []])[i]
            require(len(names) == (2 if code == 31 else 1) and names[int(sig == "Alternate")] == name,
                    f"{INPUT} {key} {names} does not match {name}")
            result[key] = (chord(code), name, steps, pose)
    return result


def rotation(rig, code, sig, pose):
    # Axes, signs and overlays follow FBikeSimulation::UpdateMove.
    local = {"Roll": "Rdw", "Spin": "Ydw", "BackFlip": "Pw", "FrontFlip": "P-w",
             "Shifty": "Y68ds", "Table": "R62ds", "Method": "R-48s", "Whip": "Y54ds",
             "Toboggan": "R34s", "LookDown": "P-32s"}
    terms = [local[pose]] if pose in local else []
    if rig != "Bike" and 17 <= code <= 30:
        terms.append("Ydw")
    if code == 31:
        terms.extend(["Ydw", "P-w" if sig == "Alternate" else "Pw"])
    return "+".join(terms) or "0"


def targets(rig, pose):
    # Independent expectations from FRiderPose::Hand/Boot and FSnowPose.
    if rig == "Bike":
        hands = "把/把"
        if pose in {"NoHands", "Cliff", "Lazy", "Eagle", "Kneel", "Cordova", "BarHop"}:
            hands = "自由/自由"
        elif pose in {"McMetz", "Summit"}:
            hands = "自由/把"
        elif pose in {"Toboggan", "Barney"}:
            hands = "把/鞍"
        elif pose == "OneHand":
            hands = "把/自由"
        feet = "自由/自由"
        if pose in {"OneHand", "Table", "NoHands", "Toboggan", "Roll", "Spin", "BackFlip", "FrontFlip"}:
            feet = "踏/踏"
        elif pose in {"Wrap", "OneLeg", "Candy", "Nac", "Can", "Barney"}:
            feet = "踏/自由"
        return hands, feet
    if rig == "Board":
        hand = {"Indy": "自由/趾", "Melon": "跟/自由", "Method": "自由/跟",
                "Nose": "头趾/自由", "Tail": "自由/尾趾", "Stale": "自由/跟-15",
                "Japan": "趾+18/自由", "Crail": "自由/头趾", "Seatbelt": "尾跟/自由",
                "BoardMute": "趾/自由", "Roast": "自由/跟", "Chicken": "跟/自由",
                "Rocket": "头跟/头趾"}
        return hand.get(pose, "自由/自由"), "前绑/后绑"
    hand = {"Safety": "自由/右外+16", "Mute": "右外+16/自由", "JapanSki": "自由/左内+16",
            "Liu": "自由/右外-14", "TailSki": "自由/右尾", "Octo": "左尾/右尾",
            "TipSki": "自由/右头", "Truck": "左头/右头", "Venom": "右外-21/自由",
            "DoubleMute": "右外+16/左外+16"}
    return hand.get(pose, "自由/自由"), "左绑/右绑"


def constraints(rig, raw, sig, pose):
    code = int(raw)
    fixed = code >= 31 or (rig != "Bike" and code >= 17)
    return (rotation(rig, code, sig, pose), *targets(rig, pose),
            "定时" if fixed else "按住", "Y" if code < 16 else "无",
            {"Bike": "回把踏", "Board": "松抓保绑", "Skis": "解交叉松抓保绑"}[rig],
            "Falling" if rig == "Bike" else "SnowRecovery")


def validate(records, base, moves):
    seen = set()
    for line, row in enumerate(records, 2):
        key = tuple(row[:3])
        where = f"{TABLE.name}:{line} {key}"
        require(key in moves, f"{where} unknown")
        require(key not in seen, f"{where} duplicate")
        seen.add(key)
        require(len(row) == len(FIELDS), f"{where} invalid width")
        expected = (*key, *moves[key], *constraints(*key, moves[key][-1]))
        for field, actual, want in zip(FIELDS, row, expected):
            require(actual == want, f"{where} {field}: {actual!r} expected {want!r}")
    missing = moves.keys() - seen
    require(not missing, f"missing {sorted(missing)}")
    ids = [row[0] for row in base]
    require(sorted(ids) == sorted(BASE),
            f"{GUIDE.name} incomplete base actions, missing {sorted(set(BASE) - set(ids))}, "
            f"extra or duplicate {sorted(key for key in ids if key not in BASE or ids.count(key) > 1)}")
    for row in base:
        require(len(row) == 4 and all(row), f"{GUIDE.name} incomplete phases {row}")


def check(out):
    moves = inventory()
    with TABLE.open(encoding="utf-8-sig", newline="") as stream:
        data = csv.reader(stream)
        require(next(data, None) == FIELDS, f"{TABLE} invalid header")
        records = list(data)
    base = [row for row in rows(GUIDE) if row[0] not in {"动作", "---"}]
    validate(records, base, moves)
    with (out / "cases.csv").open("w", encoding="utf-8-sig", newline="") as stream:
        log = csv.writer(stream)
        log.writerow(("case", "result", "detail"))
        for row in records:
            log.writerow(("/".join(row[:3]), "PASS", " ".join(row[3:])))
        for row in base:
            log.writerow((row[0], "PASS", " ".join(row[1:])))

        rejections = 0

        def reject(case, items, actions, reason):
            nonlocal rejections
            try:
                validate(items, actions, moves)
            except ValueError as exc:
                rejections += 1
                log.writerow((case, "REJECT", str(exc)))
                require(reason in str(exc), f"{case} unexpected diagnostic {exc}")
            else:
                raise ValueError(f"{case} accepted")

        reject("missing", records[1:], base, "missing")
        reject("duplicate", records + records[:1], base, "duplicate")
        reject("base", records, base[:-1], "incomplete base")
        reject("phase", records, [base[0][:-1]] + base[1:], "incomplete phases")
        for rig, code, sig, field, bad in [
            ("Bike", "31", "Alternate", "Pose", "Summit"),
            ("Bike", "27", "Any", "Hold", "定时"),
            ("Bike", "9", "Any", "Feet", "自由/踏"),
            ("Bike", "25", "Any", "Hands", "把/把"),
            ("Board", "24", "Any", "Input", "LB+Y"),
            ("Board", "24", "Any", "Rotation", "0"),
            ("Board", "2", "Any", "Extend", "无"),
            ("Board", "1", "Any", "Steps", "68"),
            ("Skis", "15", "Any", "Hands", "左外+16/右外+16"),
            ("Skis", "3", "Any", "Return", "松抓保绑"),
            ("Skis", "31", "Standard", "Interrupt", "Falling"),
        ]:
            changed = [r[:] for r in records]
            row = next(r for r in changed if r[:3] == [rig, code, sig])
            row[FIELDS.index(field)] = bad
            reject(f"{rig}/{code}/{field}", changed, base, f" {field}:")
    inputs = len({key[:2] for key in moves})
    return f"PASS {inputs} inputs, {len(records)} branches, {len(base)} base actions, {rejections} rejections"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    out = parser.parse_args().out
    out.mkdir(parents=True, exist_ok=False)
    try:
        files = (Path(__file__), TABLE, GUIDE, INPUT, MOVES, STATE, SOURCE / "Gameplay/Tricks/RideStyle.cpp",
                 SOURCE / "Simulation/Bike/BikeInteractions.cpp", SOURCE / "Riders/Pose/SnowPose.h")
        (out / "sources.sha256").write_text(
            "".join(f"{hashlib.sha256(p.read_bytes()).hexdigest()}  {p.as_posix()}\n" for p in files),
            encoding="utf-8")
        summary = check(out)
    except Exception as error:
        (out / "summary.txt").write_text(f"FAIL {error}\n", encoding="utf-8")
        raise
    (out / "summary.txt").write_text(summary + "\n", encoding="utf-8")
    print(summary)
