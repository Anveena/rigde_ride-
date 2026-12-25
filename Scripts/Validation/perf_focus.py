"""Independent L1 dense Solo runs for one or two viewports. Keep the full scale verdict separate."""
from pathlib import Path
from tempfile import TemporaryDirectory
import argparse
import shutil
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
import perf_matrix as matrix
import perf_stress as stress
import test_world_scale as scale
from perf_rules import save, read
from perf_judge import POLICY, verdict, judge, paired
from test_world_baseline import ROOT, read_table, require, write_table, digest, check_build, snapshot, INPUT

VIEWS = ("low1", "low2")
ORDER = {phase: [(i, side) for i in range(6) for side in
                 ("ON" if (i % 2) ^ phase.endswith("Review") else "NO")] for phase in matrix.PHASES}


def dense_case(view):
    require(view in VIEWS, "dense viewport")
    return f"L1-dense-Solo-{view}-0", (1000, "dense", "Solo", view)


def check_command(dest, label, view):
    command = (dest/"command.txt").read_text(encoding="utf-8-sig")
    split = view == "low2"
    replay = dest.parent/("input-{seat}.csv" if split else "input-1.csv")
    require(dest.name == dense_case(view)[0] and f"\\{label}\\RidgeRide.exe " in command
            and command.count("--quick_start ") == command.count("--replay ") == 1
            and f"--quick_start {2 if split else 1} " in command
            and command.count("--p2_rider ") == int(split)
            and (not split or "--p2_rider Rider01 " in command)
            and f"--replay {replay} " in command, f"viewport or replay {dest}")


def runs(raw, view="low1"):
    name, _ = dense_case(view)
    for phase, order in ORDER.items():
        for i, side in order:
            yield phase, i, side, "N" if phase.startswith("AA") else side, raw/phase/(str(i)+side)/name


def collect(raw, packages, hashes, view="low1"):
    raw.mkdir(parents=True)
    snapshot(raw)
    save(raw/"plan.json", dict(order=ORDER, hashes=hashes, policy=POLICY, view=view))
    with TemporaryDirectory(dir=ROOT/"Saved/Temp/Tests") as tmp:
        versions = {}
        for tag, pkg in packages.items():
            versions[tag] = check_build(pkg, raw, tag)["Version"]
            maps = shutil.copytree(pkg, Path(tmp)/tag, ignore=shutil.ignore_patterns("Saved", "Profile"))/"RidgeRide/Maps"
            data = scale.fixture(pkg/"RidgeRide/Maps", 1000, "dense", legacy=None)
            require({k:digest(v) for k,v in data.items()} == hashes, "fixtures")
            for k,v in data.items():
                (maps/k).write_bytes(v)
        require(versions["O"] != versions["N"], "expected two versions")
        for phase, i, side, tag, dest in runs(raw, view):
            dest.parent.mkdir(parents=True)
            for seat in (1, 2):
                (dest.parent/f"input-{seat}.csv").write_text(INPUT, encoding="ascii")
            save(dest.parent/"start.json", dict(version=versions[tag], qpc=time.perf_counter()))
            _, elapsed = scale.launch(Path(tmp)/tag, dest, "Solo", view)
            print(phase, i, side, tag, round(elapsed, 3), flush=True)
        for tag, pkg in packages.items():
            check_build(pkg, raw, tag+"-after")


def audit(raw, out, before, hashes, view="low1"):
    out.mkdir(parents=True)
    plan = read(raw/"plan.json")
    name, spec = dense_case(view)
    require(plan.get("view", view) == view and plan["policy"] == POLICY and plan["hashes"] == hashes and
            {p:[tuple(a) for a in v] for p,v in plan["order"].items()} == ORDER, "plan")
    versions = {}
    for tag in "ON":
        info = read(raw/f"{tag}-BuildInfo.json")
        require(info == read(raw/f"{tag}-after-BuildInfo.json"), "build changed")
        versions[tag] = info["Version"]
    require(versions["O"] != versions["N"] and read(raw/"N-BuildInfo.json") == read(before/"before-BuildInfo.json") ==
            read(before/"after-BuildInfo.json"), "repeat build")
    fields = ("native_sha","queries_sha","states_sha","contacts","blocks","quality","nanite")
    anchor = stress.verify_row(before/name, spec)[0]
    display = stress.check_display(before/name, view)
    issues = set()
    samples, slow, tails = [], [], []
    end = 0
    for phase, i, side, tag, dest in runs(raw, view):
        meta, run = read(dest.parent/"start.json"), read(dest/"run.json")
        check_command(dest, tag, view)
        require(meta["qpc"] > end and run["launch"] >= meta["qpc"]
                and meta["version"] == versions[tag], f"order {dest}")
        for seat in (1, 2):
            file = f"input-{seat}.csv"
            require((dest.parent/file).read_bytes() == (before/file).read_bytes(), f"input {dest}")
        end = run["exit"]
        row, stats, _ = stress.verify_row(dest, spec)
        require(all(row[k] == anchor[k] for k in fields) and stress.check_display(dest, view) == display, f"drift {dest}")
        flags = stress.flags(row)
        cpu = matrix.cpu(dest)
        if cpu["missing"]:
            flags.add("missing")
        issues.update(flags)
        mark = dict(phase=phase, rep=i, side=side, build=versions[tag])
        samples.append(dict(**mark, **row, us_p95=row["p95_us"], over=int("over_budget" in flags), cpu=cpu))
        tails.extend(dict(**mark, **r) for r in stats)
        for r in read_table(dest/"Saved/scale-steps.csv")[120:]:
            if float(r["us"]) > float(row["budget_us"]):
                slow.append(dict(**mark, **r))
    write_table(out/"samples.csv", samples)
    write_table(out/"tails.csv", tails)
    if slow:
        write_table(out/"slow.csv", slow)
    pairs = []
    for phase in matrix.PHASES:
        groups = [[float(r["us_p95"]) for r in samples if r["phase"] == phase and r["side"] == side
                   and r["rep"]] for side in "ON"]
        pairs.append(paired(*groups, "us_p95"))
    result = judge(pairs[:2], pairs[2:])
    save(out/"pairs.json", pairs)
    return dict(**verdict(issues | (set(result["status"])-{"pass"})), relative=result, count=len(samples),
                over=sum(r["over"] for r in samples), warm_over=sum(r["over"] for r in samples if r["rep"]))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    parser.add_argument("--repeat", type=Path, required=True)
    parser.add_argument("--from-raw", type=Path)
    parser.add_argument("--package", type=Path)
    parser.add_argument("--reference", type=Path)
    parser.add_argument("--view", choices=VIEWS, default="low1")
    args = parser.parse_args()
    before = args.repeat.resolve()
    hashes = {r["file"]:r["sha256"] for r in read_table(before/"fixtures.csv")
              if r["n"] == "1000" and r["case"] == "dense"}
    require(hashes, "missing L1 dense fixtures")
    raw, out = args.from_raw, args.out.resolve()
    if raw is None:
        if not args.package or not args.reference:
            parser.error("collect requires --package and --reference")
        raw, out = out, out/"Report"
        collect(raw, {"O":args.reference.resolve(), "N":args.package.resolve()}, hashes, args.view)
    elif args.package or args.reference:
        parser.error("audit uses only raw evidence")
    result = audit(raw.resolve(), out, before, hashes, args.view)
    save(out/"result.json", result)
    print(result)
    return result["code"]


if __name__ == "__main__":
    sys.exit(main())
