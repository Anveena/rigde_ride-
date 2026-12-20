"""G22 simulations in the G21 Stream experiment. Each order and cap gets its own process."""
import argparse
import json
import math
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_world_baseline as base
from test_world_capacity import LAB, stable
from environment import require

ROSTERS = {"Solo": 1, "Shared": 2, "Separate": 2, "Cluster": 16, "Spread": 16}
CAPS = (30, 60, 144, 0)
ORDERS = ("Forward", "Reverse")
STEPS = 1200


def launch(package, dest, cap, order):
    base.run(package, dest, ["--scene", LAB, "--quick_start", "2", "--mode", "free",
              "--spawn_xyz", "0,0,3.6", "--initial_speed", "250", "--fps_limit", str(cap),
              "-ExecCmds=Automation RunTests RidgeStreaming.Matrix."+order+";Quit",
              "-TestExit=Automation Test Queue Empty", "-forcelogflush"])


def compare(report, label, expected, actual):
    for left, right in zip(expected, actual):
        if left != right:
            base.write_table(report/"first.csv", [dict(run=label, side="expected", **left),
                                                   dict(run=label, side="actual", **right)])
            raise ValueError(f"{label} mismatch at {left['route']}:{left['step']}")
    require(len(actual) == len(expected), f"{label} incomplete: {len(actual)}")


def route_summary(label, route, count, tracks, inputs, frames, waits):
    label += "/"+route
    require(len(tracks) == count*STEPS and len(inputs) == count*10, label+" sample count")
    require(frames[-1]["empty"] == "1" and int(frames[-1]["step"]) == STEPS and
            all(int(frames[-1][k]) == 0 for k in ("labels", "bodies", "visible", "pending")), label+" cleanup")
    require(all(int(f["pending"]) <= 1 and int(f["visible"]) <= int(f["bodies"]) for f in frames), label+" residency")
    require(all(int(a["step"]) <= int(b["step"]) and float(a["wall"]) <= float(b["wall"])
                for a, b in zip(frames, frames[1:])), label+" clocks")
    require(waits[0]["reason"] == "spawn" and all(float(w["seconds"]) >= 0 and int(w["backlog"]) <= 0
                for w in waits), label+" clock debt")
    if label.startswith("Reverse"):
        require(any(w["step"] == "361" and w["reason"] == "rollback" for w in waits)
                and int(frames[-1]["rollbacks"]) >= 1, label+" late retry")
    distances = []
    rewound = []
    for i in range(count):
        rider = tracks[i::count]
        seat = str(i+1)
        require(all(int(r["step"]) == s and r["seat"] == seat and
                    bool(int(r["rewind"])) == (601 <= s < 896) for s, r in enumerate(rider, 1)), label+" seat "+seat)
        controls = [r for r in inputs if r["seat"] == seat]
        require([int(r["step"]) for r in controls] == [1+i, 150+i, 198+i, 330+i, 361, 601, 896, 980+i, 1081, 1160+i]
                and [int(r["sequence"]) for r in controls] == list(range(1, 11)), label+" inputs "+seat)
        require(int(rider[1080]["life"]) == int(rider[1079]["life"])+1, label+" reset "+seat)
        def point(row):
            return tuple(float(row[k]) for k in ("x", "y", "z"))
        lengths = [(math.dist(point(a), point(b)), b["rewind"]) for a, b in zip(rider, rider[1:])
                   if a["life"] == b["life"]]
        distances.append(sum(d for d, rew in lengths if rew == "0")*.01)
        rewound.append(sum(d for d, rew in lengths if rew == "1")*.01)
    require(any(int(r["takeoff"]) == int(r["step"]) for r in tracks) and
            any(int(r["landing"]) == int(r["step"]) for r in tracks) and
            any(int(r["down"]) for r in tracks), label+" takeoff/landing/fall")
    peak = max(float(r["kmh"]) for r in tracks)
    require(peak >= 240 and max(rewound) > 100, label+" high-speed range")
    if route == "Solo":
        # The same support survives as a key-only reference, then binds back
        # to the deck after the unloaded section of the rewind ring.
        for step in (1, 570, 895):
            row = tracks[step-1]
            require((int(row["id"]), int(row["part"])) == (stable("BridgeA"), stable("Deck")),
                    f"{label} lost bridge at {step}")
            require(int(row["slot"]) < -1 if step == 570 else int(row["slot"]) >= 0,
                    f"{label} wrong live/history slot at {step}")
        require(any(r["deck"] == "0" and 1 < int(r["step"]) < 601 for r in frames), label+" deck retained")
    if route == "Separate":
        require(float(tracks[1]["x"])-float(tracks[0]["x"]) > 25000 and
                float(tracks[3]["x"]) < float(tracks[1]["x"]), label+" reverse")
    if route == "Spread":
        require(any(r["seat"] == "3" and int(r["id"]) == stable("GuardRail") for r in tracks),
                label+" rail crossing")
    after = waits[1:]
    def phase(w):
        step = int(w["step"])
        if w["reason"] == "rollback" and step == 361 and label.startswith("Reverse"):
            return "injected"
        if 601 <= step <= 895:
            return "rewind"
        return "reset" if step == 1081 else "ride"

    phases = {}
    for key in ("ride", "injected", "rewind", "reset"):
        group = [w for w in after if phase(w) == key]
        phases[key+"_count"] = len(group)
        phases[key+"_s"] = sum(float(w["seconds"]) for w in group)
        phases[key+"_first"] = group[0]["step"] if group else ""
    worst = max(after, key=lambda w: float(w["seconds"]), default={})
    return dict(route=route, seats=count, steps=STEPS, inputs=len(inputs), frames=len(frames),
                elapsed_s=frames[-1]["wall"], peak_kmh=peak, min_m=min(distances), max_m=max(distances),
                rewind_max_m=max(rewound), spawn_s=waits[0]["seconds"], waits=len(after),
                wait_s=sum(float(w["seconds"]) for w in after), worst_step=worst.get("step", ""),
                worst_s=worst.get("seconds", 0), rollbacks=frames[-1]["rollbacks"], **phases,
                **{"max_"+k: max(int(f[k]) for f in frames) for k in ("labels", "bodies", "visible", "peak", "gpu")})


def audit(source, report, cap, order, reference):
    label = f"{order}{cap}"
    dest = source/label if (source/label).is_dir() else source/order/label
    log = (dest/"game.log").read_text(encoding="utf-8-sig")
    require(json.loads((dest/"run.json").read_text())["returncode"] == 0 and
            f"speed=250.00 km/h fps={cap} " in log and "Creating D3D12 RHI with Max Feature Level SM6" in log and
            not re.search(r"Fatal error:|Ensure condition failed|Result=\{Fail|LogTemp: Error:", log), label+" startup")
    require(re.findall(r"Result=\{Success\}.*?Path=\{([^}]+)\}", log) ==
            ["RidgeStreaming.Matrix."+order], label+" automation")
    require(re.findall(r"StreamMatrix route=(\w+) seats=\d+ reverse="+str(int(order == "Reverse"))+
                       r" steps=1200 .* empty=1", log) == list(ROSTERS), label+" routes")
    arrivals = re.findall(r"LogTemp: Display: StreamArrival order=(\d+) seat=(\d+) newPages=(\d+) held=(\d+)", log)
    order_pair = ["1","2"] if order == "Forward" else ["2","1"]
    require([a[1] for a in arrivals] == ["1"] + order_pair*4 and
            all(int(r[3]) >= int(r[2]) for r in arrivals), label+" seat completion order")
    bridge = re.findall(r"MatrixBridge step=(\d+) index=(\d+) id=(\d+) part=(\d+) time=([\d.]+)", log)
    require(len(bridge) == 8 and [v[0] for v in bridge] == ["1"]*4+["895"]*4 and
            [v[1:] for v in bridge[:4]] == [v[1:] for v in bridge[4:]] and
            {int(v[3]) for v in bridge} == {stable(k) for k in ("Deck", "Girder", "WestPier", "EastPier")},
            label+" G20 reentry")
    folder = dest/"Saved"
    oracle = base.read_table(folder/"matrix-reference.csv")
    require([(r["route"], int(r["step"])) for r in oracle] ==
            [(route, i) for route in ROSTERS for i in range(1, STEPS+1)], label+" oracle")
    if reference is None:
        reference = oracle
    compare(report, label+"/eager", reference, oracle)
    compare(report, label, reference, base.read_table(folder/"matrix-stream.csv"))
    tables = [base.read_table(folder/f"matrix-{k}.csv") for k in ("tracks", "inputs", "resources", "waits")]
    rows = []
    for route, count in ROSTERS.items():
        if count <= 2:
            require((folder/f"matrix-{route}.pb").stat().st_size > 0, label+" snapshot")
        row = route_summary(label, route, count, *([r for r in t if r["route"] == route] for t in tables))
        rows.append(dict(order=order, cap=cap, **row))
    return reference, rows


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("report", type=Path)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--package", type=Path)
    source.add_argument("--from-raw", type=Path)
    parser.add_argument("--fps", type=int, choices=CAPS)
    parser.add_argument("--order", choices=ORDERS)
    parser.add_argument("--independent", action="store_true", help="require exclusive pages in the split fixture")
    args = parser.parse_args()
    out = args.report.resolve()
    out.mkdir(parents=True)
    summary = []
    reference = None
    if args.package:
        package = args.package.resolve()
        build = base.check_build(package, out, "stream")
    for cap in (CAPS if args.fps is None else (args.fps,)):
        for order in ((args.order,) if args.order else ORDERS):
            if args.package:
                launch(package, out/f"{order}{cap}", cap, order)
            reference, rows = audit(args.from_raw or out, out, cap, order, reference)
            summary.extend(rows)
            base.write_table(out/"summary.csv", summary)
            print(f"PASS {order}{cap} compared={len(reference)} seats={sum(ROSTERS.values())}", flush=True)
    if args.package:
        require(build == base.check_build(package, out, "after"), "package changed")
    if len(summary) == 40:
        import stream_history
        stream_history.audit(args.from_raw or out, out, args.independent)
    print("PASS", "full matrix" if len(summary) == 40 else "diagnostic subset", len(summary), "routes")


if __name__ == "__main__":
    main()
