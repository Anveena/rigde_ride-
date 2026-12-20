"""G18 packaged travel suite. Every case runs with its own UE user directory."""
import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lifecycle_fixtures import prepare
from perf_windows import Monitor
from test_world_baseline import check_build, read_table, require, write_table

DATA = "Saved/Reports/Tests/Lifecycle"
CASES = ("ColdSingle", "ColdSplit", "CycleSingle", "CycleSplit")


def run(package, root, case, *, precreate_workers=False):
    dest = root/case
    (dest/DATA).mkdir(parents=True)
    folder = dest/"Saved/Temp/Lifecycle"
    cold = case.startswith("Cold")
    seats = 1 if case.endswith("Single") else 2
    if cold:
        folder.mkdir(parents=True)
    else:
        write_table(dest/"inventory.csv", prepare(package, folder))
    (folder/"sample.enable").touch()
    options = (["--scene", "CollisionLab", "--quick_start", str(seats), "--p1_rider", "Rider11"]
               if cold else ["--scene", "RideLab", "--quick_start", "0"])
    args = [str(package/"RidgeRide.exe"), *options, "-RenderOffscreen", "-windowed", "-ResX=1600",
            "-ResY=900", "-unattended", "-nosound", "-NoSplash", "-NoP4", "-forcelogflush",
            f"-UserDir={dest}", f"-abslog={dest/'game.log'}", "-LogCmds=LogRideTravel Verbose",
            "-ExecCmds=Automation RunTests RidgeTravel."+case+";Quit", "-TestExit=Automation Test Queue Empty"]
    if precreate_workers:
        # Diagnostic control only. Create the full UE worker pool up front,
        # keeping the default worker limits and every lifecycle assertion.
        args.append("-TaskGraphUseDynamicThreadCreation=0")
    (dest/"command.txt").write_text(subprocess.list2cmdline(args), encoding="utf8")
    print(case, flush=True)
    Monitor(dest)(args, cwd=package, timeout=660, check=True, creationflags=subprocess.CREATE_NO_WINDOW)


def evidence(root, case):
    dest = root/case
    log = (dest/"game.log").read_text(encoding="utf-8-sig")
    require(json.loads((dest/"run.json").read_text())["returncode"] == 0, case)
    require("Creating D3D12 RHI with Max Feature Level SM6" in log and "PCD3D_SM6" in log, case)
    require(not re.search(r"Fatal error:|Ensure condition failed|LogTemp: Error:|Result=\{Fail|"
                          r"Failed to compile Material|Failed to find package|TravelFailure:", log), case)
    require(re.findall(r"Result=\{Success\} Name=\{[^}]+\} Path=\{([^}]+)\}", log) ==
            ["RidgeTravel."+case], case+" automation")
    return log, read_table(dest/DATA/"resources.csv")


def audit(root, report):
    summaries = []
    parity = []
    for kind, seats in (("Single", 1), ("Split", 2)):
        cold, cycle = "Cold"+kind, "Cycle"+kind
        _, launch = evidence(root, cold)
        require(len(launch) == 1 and int(launch[0]["players"]) == seats, cold)
        reference = read_table(root/cold/DATA/(launch[0]["round"]+".csv"))
        require([int(r["step"]) for r in reference] == list(range(1, 121)) and
                sum(int(r["inputs"]) for r in reference) == seats*7, cold+" inputs")
        log, rows = evidence(root, cycle)
        require(len({r["pid"] for r in rows}) == 1 and rows[0]["pid"] != launch[0]["pid"], cycle+" process")
        for reason in ("missing", "corrupt", "invalid", "cancel", "field"):
            require("TravelRejected "+reason in log, reason)
        for error in ("instances.pb block 0 file/total", "instances.pb block 3 offset/length/count/crc32",
                      "Invalid spawn for scene", "Invalid field geometry or object visual StylePark"):
            require(error in log, error)
        expected = [(str(i), v) for i in range(1, 23) for v in
                    ("A", "menu", "B", "retry", "C", "A2", "menu", f"fresh{i:02}", "menu")]
        expected.extend(("23", v) for v in ("numeric", "menu", "letters", "menu"))
        require([(r["loop"], r["visit"]) for r in rows] == expected, cycle+" sequence")
        for col in ("world", "round", "generation", "request"):
            keys = [r[col] for r in rows if r["visit"] != "menu"]
            require("0" not in keys and len(keys) == len(set(keys)), col)
        inventory = [r for r in read_table(root/cycle/"inventory.csv")
                     if r["case"].startswith("fresh") or r["case"] in ("numeric", "letters")]
        require(len(inventory) == 24, cycle+" inventory")
        actual = [dict(re.findall(r"(\w+)=(\d+)", line)) for line in log.splitlines()
                  if "LogTemp: Display: WorldCapacity instances=" in line]
        for item in inventory:
            data = [a for a in actual if a["firstId"] == item["firstId"] and a["lastId"] == item["lastId"]]
            require(len(data) == 1 and data[0]["instances"] == item["instances"] and
                    data[0]["names"] == data[0]["nameBytes"] == "0", item["case"]+" names")
            visit = next(r for r in rows if r["visit"] == item["case"])
            require(visit["instances"] == item["instances"] and visit["mapBytes"] == data[0]["mapBytes"]
                    and int(visit["mapBytes"]) > 0, item["case"]+" map")
        for row in rows:
            label = row["visit"]
            require(all(int(row[k]) > 0 for k in ("rss", "commit", "vram", "heap")), label+" memory")
            if label == "menu":
                require(all(int(row[k]) == 0 for k in ("players", "visuals", "bodies", "instances", "parts",
                            "guide", "trees", "suns", "fogs", "world", "round")), label+" cleanup")
                require(row["mapBytes"] == row["emptyBytes"], label+" retained mapping allocation")
                continue
            require(int(row["players"]) == seats, label+" seats")
            if label not in ("A", "A2"):
                continue
            result = read_table(root/cycle/DATA/(row["round"]+".csv"))
            require(len(result) == len(reference), label+" steps")
            for left, right in zip(reference, result):
                if left != right:
                    write_table(report/"first.csv", [dict(source="cold", **left), dict(source=label, **right)])
                    raise ValueError(f"{cycle} loop {row['loop']} {label} step {left['step']}")
            parity.append(dict(case=cycle, loop=row["loop"], visit=label, world=row["world"],
                               round=row["round"], steps=len(result)))
        hot = [rows[i*9-1] for i in range(3, 23)]
        for i in range(22):
            before, first, after = rows[i*9+6:i*9+9]
            for field in ("names", "nameBytes"):
                require(before[field] == first[field] == after[field], f"{cycle} fresh{i+1:02} {field}")
        require(all(r["names"] == hot[-1]["names"] and r["nameBytes"] == hot[-1]["nameBytes"]
                    for r in rows[-4:]), cycle+" million pool")
        # Compare every phase against the same phase of every other hot loop.
        # Different visit labels on the generated maps have identical workloads.
        for phase in range(9):
            samples = rows[18+phase:198:9]
            for key in ("actors", "components", "objects", "names", "nameBytes", "suns", "fogs",
                        "visuals", "bodies", "instances", "parts", "mapBytes", "guide", "trees"):
                require(len({r[key] for r in samples}) == 1, f"{cycle} hot phase {phase} {key}")
        for key in ("rss", "commit", "vram", "heap", "objects", "actors", "components", "names", "nameBytes"):
            values = [int(r[key]) for r in hot]
            summaries.append(dict(case=cycle, metric=key, first=values[0], last=values[-1],
                                  low=min(values), high=max(values), delta=values[-1]-values[0]))
            require(not all(a < b for a, b in zip(values, values[1:])), cycle+" sustained growth "+key)
    write_table(report/"summary.csv", summaries)
    write_table(report/"parity.csv", parity)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("report", type=Path)
    parser.add_argument("--precreate-workers", action="store_true",
                        help="diagnostic control with the UE worker pool created at startup")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--package", type=Path)
    group.add_argument("--from-raw", type=Path)
    args = parser.parse_args()
    report = args.report.resolve()
    report.mkdir(parents=True)
    errors = []
    profile = "precreated" if args.precreate_workers else "default"
    print("UE worker profile", profile, flush=True)
    try:
        if args.package:
            pkg = args.package.resolve()
            check_build(pkg, report, "before")
            for case in CASES:
                run(pkg, report, case, precreate_workers=args.precreate_workers)
                evidence(report, case)
            check_build(pkg, report, "after")
        source = args.from_raw or report
        for case in CASES:
            command = (source/case/"command.txt").read_text(encoding="utf8")
            require(("-TaskGraphUseDynamicThreadCreation=0" in command) == args.precreate_workers,
                    case+" worker profile mismatch")
        audit(source, report)
    except Exception as error:
        errors.append(str(error))
        raise
    finally:
        (report/"result.json").write_text(json.dumps(dict(workers=profile, errors=errors), indent=2), encoding="utf8")


if __name__ == "__main__":
    main()
