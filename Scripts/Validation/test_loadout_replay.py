"""G23: freeze two-seat selection physics and compare public quick-start replays."""
import argparse
from hashlib import sha256
import json
import math
from pathlib import Path
import re
import shutil
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_world_baseline import check_build, read_table, require, run, write_table
from test_input_replay import first_difference, get_text, log_result, reports, trace
from perf_windows import Monitor


END = 620
BASE = {
    "combat": ("combat", "Rider11", "Bike02", "Bike01"),
    "signature": ("signature", "Rider11", "Bike02", "Bike01"),
    "swap": ("swap", "Rider11", "Snowboard02", "Ski02"),
}
EXTRA = {
    "newCombat": ("combat", "PilotTest", "CycleTest", "Bike01"),
    "newSignature": ("signature", "PilotTest", "CycleTest", "Bike01"),
    "newSwap": ("swap", "PilotTest", "DeckTest", "PairTest"),
    "redirect": ("combat", "OldPilot", "OldCycle", "Bike01"),
}
CANONICAL = {"OldPilot": "PilotTest", "OldCycle": "CycleTest"}
CATALOG = "RidgeRide/Loadouts.pb"


def buttons(test, seat):
    """Legacy consumption-step CSV works across builds. Do not re-sign PB recordings."""
    inputs = []

    def press(start, end, action):
        inputs.extend([(start, action, 1), (end, action, 0)])

    if test == "combat":
        press(1, 61, 8)  # sprint, coast
        toss = 15 if seat == 1 else 130
        press(toss, toss+5, 28)
        press(260, 265, 29)  # reset
        press(300, 360, 8)
    elif test == "signature":
        # Two clean landings earning at least 150 each, then chord 31.
        for base, actions in [(0, [21]), (200, [20, 22]), (400, [20, 21, 22, 23, 24])]:
            press(base+1, base+52, 6)
            press(base+3, base+50, 14)
            for action in actions:
                press(base+55, base+56, action)
            press(base+183, base+195, 7)
    elif test == "swap":
        press(1, 160, 6)
        press(70, 120, 14)
        press(125, 130, 20)
        if seat == 1:
            press(290, 300, 33)
        press(303, 333, 8)
        press(350, 360, 29)
        press(380, 420, 8)
        if seat == 2:
            press(430, 440, 33)
    else:
        raise ValueError(test)
    return sorted(inputs)


def collect(pkg, raw, cases):
    info = check_build(pkg, raw, "Package")
    if CATALOG in info["Files"]:
        shutil.copyfile(pkg/CATALOG, raw/"Loadouts.pb")
    for test in BASE:
        for seat in (1, 2):
            text = "".join(f"{s},{a},{v}\n" for s, a, v in buttons(test, seat))
            (raw/f"{test}{seat}.csv").write_text("step,action,value\n"+text, encoding="ascii")
    for case, (test, rider, one, two) in cases.items():
        print(info["Version"], case, flush=True)
        speed = 0 if test == "signature" else 25
        dest = raw/case
        opts = ["--scene", "CollisionLab", "--mode", "free", "--quick_start", "2",
                "--p1_rider", rider, "--p2_rider", "Rider01", "--p1_vehicle", one, "--p2_vehicle", two,
                "--initial_speed", str(speed), "--spawn_xyz", "-8,0,0", "--spawn_yaw", "0",
                "--enable_debug_hud", "1", "--fps_limit", "0", "--replay", str(raw/(test+"{seat}.csv")),
                "-seconds=6", "-LogCmds=LogRideInputFixture Verbose,LogRideBaseline Verbose"]

        def launch(args, **kwargs):
            marker = dest/"Saved/Temp/RideInputFixture.enable"
            marker.parent.mkdir(parents=True)
            marker.touch(exist_ok=False)
            Monitor(dest)(args, **kwargs)

        run(pkg, dest, opts, runner=launch)


def catalog(raw):
    info = json.loads(get_text(raw/"Package-BuildInfo.json"))
    if CATALOG not in info["Files"]:
        return {}
    from Loadout.catalog_pb2 import Catalog
    payload = (raw/"Loadouts.pb").read_bytes()
    require(sha256(payload).hexdigest().upper() == info["Files"][CATALOG], "catalog hash")
    return {row.id: row.name for row in Catalog.FromString(payload).presentation.items}


def evidence(raw, case, selection, names):
    test, rider, one, two = selection
    dest = raw/case
    code, log = log_result(dest)
    require(code == 0 and "LogTemp: Error:" not in log and "Creating D3D12 RHI" in log, case)
    monitor = json.loads(get_text(dest/"run.json"))
    require(not monitor["errors"] and not monitor["survivors"], f"{case} incomplete process audit")
    require("RidgeInputFixture injected" not in log and log.count("RidgeReplay ") == 2, case)
    require(re.findall(r"RidgeReady scene=CollisionLab seat=(\d+) .*? rig=(\d+)", log) ==
            [("1", "1" if test == "swap" else "0"), ("2", "2" if test == "swap" else "0")], "rig")
    world = reports(dest)/"WorldData"
    states = read_table(world/"states.csv")[:END*2]
    queries = [{k: v for k, v in row.items() if k not in ("us", "malloc", "realloc", "free")}
               for row in read_table(world/"steps.csv")[:END]]
    steps = list(range(1, END+1))
    require(len(states) == END*2 and all(
        int(r["step"]) == int(r["index"]) == i//2+1 and int(r["seat"]) == i%2+1
        and all(math.isfinite(float(v)) for v in r.values()) for i, r in enumerate(states)), "state coverage")
    require([int(r["step"]) for r in queries] == steps, "query coverage")
    events = [dict(step=s, event=e) for e, s in re.findall(r"(RidgeEvent P\d+ #(\d+) [^\r\n]+)", log)
              if int(s) <= END]
    result = dict(states=states, queries=queries, events=events)
    summary = []
    for seat, (body, gear) in enumerate([(rider, one), ("Rider01", two)], 1):
        body = CANONICAL.get(body, body)
        gear = CANONICAL.get(gear, gear)
        bike = "Bike01" if test == "swap" else gear
        if names:
            profile = "coast=0.15 special=1 attack=300 defense=300" if seat == 1 else (
                      "coast=0.12 special=0 attack=70 defense=78")
            require(log.count(f"RidgeLoadout seat={seat} rider={body} bike={bike} equipment={gear} {profile}") == 1,
                    f"{case} P{seat} assembled loadout")
            require(log.count(f'RidgeLoadoutNames seat={seat} rider="{names[body]}" bike="{names[bike]}" '
                              f'equipment="{names[gear]}"') == 1, f"{case} P{seat} presentation")
        folder = trace(dest, seat)
        consumed = [{k: v for k, v in r.items() if k != "commit"} for r in read_table(folder/"consumed.csv")]
        expected = buttons(test, seat)
        for rows in (read_table(raw/f"{test}{seat}.csv"), consumed):
            require([(int(r["step"]), int(r["action"]), float(r["value"])) for r in rows] == expected,
                    f"{case} P{seat} buttons")
        detail = read_table(folder/"detail.csv")[:END]
        require([int(r["step"]) for r in detail] == steps, f"{case} P{seat} details")
        result[f"P{seat}/consumed"] = consumed
        result[f"P{seat}/detail"] = detail
        summary.append(dict(case=case, seat=seat, rider=body, equipment=gear, name=names.get(gear, ""),
                            steps=END, inputs=len(consumed), events=sum(f"P{seat} " in r["event"] for r in events),
                            stability=min(float(r["stability"]) for r in detail),
                            energy_91=detail[90]["energy"], energy_400=detail[399]["energy"],
                            score=max(int(r["score"]) for r in detail)))
    return result, summary


def judge(test, result):
    for seat in (1, 2):
        detail = result[f"P{seat}/detail"]

        def value(step, key):
            return float(detail[step-1][key])

        if test == "combat":
            hit = 214 if seat == 1 else 98
            loss = 20*1.70/4.0 if seat == 1 else 20*4.0/1.78
            require(value(hit-1, "stability") == value(260, "stability") == 100 and
                    value(hit, "stability") == 100-loss, f"P{seat} hit and reset")
            for step in (61, 360):
                rate = (value(step+30, "energy")-value(step, "energy"))*4
                require(math.isclose(rate, .15 if seat == 1 else .12, abs_tol=1e-12), f"P{seat} coast")
        elif test == "signature":
            require([value(s, "chord") for s in (55, 255, 455)] == [2, 5, 31] and
                    [value(s, "score") for s in (181, 381, 581)] == [170, 400, 1000] and
                    value(END, "crash") == 0, f"P{seat} signature")
        else:
            require(value(251, "score") == value(349, "score") == (150 if seat == 1 else 140) and
                    value(350, "score") == value(350, "speed") == 0, f"P{seat} swap and retry")
            require((value(332, "energy") < 1) == (seat == 1) and
                    (value(END, "speed") > 0) == (seat == 1), f"P{seat} independent drive response")


def audit(raw, out, reference, cases):
    summary, diffs = [], []
    names = catalog(raw)
    if reference:
        require(names, "candidate catalog missing")
    baseline = catalog(reference) if reference else {}
    for case, selection in cases.items():
        test = selection[0]
        actual, rows = evidence(raw, case, selection, names)
        if reference:
            expected, _ = evidence(reference, test, BASE[test], baseline)
            judge(test, expected)
            diff = first_difference(expected, actual)
            if diff:
                diffs.append(dict(case=case, **diff))
                write_table(out/"first.csv", diffs)
        judge(test, actual)
        summary.extend(rows)
    write_table(out/"parity.csv", summary)
    if diffs:
        raise ValueError(f"first divergent step: {diffs[0]}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="Development package, or a raw run with --from-raw")
    parser.add_argument("out", type=Path)
    parser.add_argument("--reference", type=Path, help="frozen original run")
    parser.add_argument("--extended", action="store_true", help="also test four new IDs and two redirects")
    parser.add_argument("--from-raw", action="store_true")
    args = parser.parse_args()
    if args.extended and not args.reference:
        parser.error("--extended requires --reference")
    out = args.out.resolve()
    out.mkdir(parents=True)
    raw = args.source.resolve() if args.from_raw else out
    cases = BASE | EXTRA if args.extended else BASE
    result = dict(source=str(args.source), reference=str(args.reference or ""), cases=list(cases), success=False)
    try:
        if not args.from_raw:
            collect(args.source.resolve(), raw, cases)
        audit(raw, out, args.reference, cases)
        result["success"] = True
    except Exception as e:
        result["error"] = str(e)
        raise
    finally:
        (out/"result.json").write_text(json.dumps(result, indent=2), encoding="utf8")


if __name__ == "__main__":
    main()
