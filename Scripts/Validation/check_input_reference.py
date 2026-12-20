"""Reconcile the legacy fixed samples with exact independent clocks and a retained absolute or ride-local control."""
import argparse
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_world_baseline as base
from test_contact_index import check_live_clock
from test_world_migration import compare
from perf_rules import read, save
from perf_matrix import LOADS, controls, cpu
from test_world_baseline import read_table, require, write_table


def check(out, fixed, clocks, previous, relative_reference=False):
    out.mkdir(parents=True)
    require(read(fixed/"P0-BuildInfo.json") == read(clocks/"package-BuildInfo.json"), "clock build")
    require(read(fixed/"reference-BuildInfo.json") == read(previous/"P0-BuildInfo.json"), "previous build")
    for i in (1, 2):
        for batch in (fixed, previous):
            require((batch/f"input-{i}.csv").read_text("ascii") == base.INPUT, "fixed input")
    changes, background = [], []
    for folder in sorted(fixed.glob("*/run.json")):
        data = read(folder)
        require(data["returncode"] == 0 and not data.get("survivors"), str(folder))
        background.append(dict(run=folder.parent.name, **cpu(folder.parent)))
    write_table(out/"cpu.csv", background)
    require(len(background) == 42, "30 fixed + 12 alternating renders")
    historical = controls()
    for load in LOADS:
        case, count = load.split("-")
        seats = int(count)
        for rep in range(6):
            name = f"{load}-{rep}"
            run = fixed/name
            # The route can miss a tie between two coplanar supports. The native
            # audit probes every body and records the selected surface gradient.
            native = (run/"Saved/Reports/Tests/WorldData/native.txt").read_bytes()
            _, separator, payload = native.partition(b"\n")
            expected = historical["P7Matrix704", case, seats]["native_sha"]
            require(separator and base.digest(payload) == expected, name+" native geometry, cells or support")
            log = read(run/"run.json")
            origin, _ = check_live_clock(run, clocks, case, seats, log["launch"], log["exit"])
            require(origin == 0, "expected ride-local clock")
            old = previous/name
            prev = read(old/"run.json")
            epoch, _ = check_live_clock(old, clocks, case, seats, prev["launch"], prev["exit"])
            if relative_reference:
                require(epoch == 0, "expected ride-local reference clock")
            else:
                require(epoch > 0, "expected G15 absolute clock")
            require((run/"events.txt").read_bytes() == (old/"events.txt").read_bytes(), name+" events")
            def rows(directory, filename):
                return read_table(directory/"Saved/Reports/Tests/WorldData"/filename)
            states = rows(run,"states.csv")[:base.END*seats]
            history = rows(old,"states.csv")[:len(states)]
            diffs = [(x["step"], x["seat"], k, y[k], x[k]) for x,y in zip(states, history, strict=True)
                     for k in x if x[k] != y[k]]
            query = rows(run,"steps.csv")[:base.END]
            earlier = rows(old,"steps.csv")[:base.END]
            counters = [(x["step"], k, y[k], x[k]) for x,y in zip(query,earlier,strict=True)
                        for k in x if k != "us" and x[k] != y[k]]
            allocations = sum(int(x["malloc"])+int(x["realloc"]) for x in query[base.WARMUP:])
            changes.append(dict(run=name, epoch=epoch, rows=len(states), clock_parity=True, native_sha=expected,
                                changed=len(diffs), first=diffs[:1], counter_changes=len(counters),
                                first_counter=counters[:1], hot_allocations=allocations))
    write_table(out/"clocks.csv", changes)
    def samples(batch):
        return {(r["case"], r["seats"], r["metric"]): r for r in read_table(batch/"warm.csv")}
    before, after = samples(previous), samples(fixed)
    require(len(before)==70 and before.keys()==after.keys(), "fixed metrics")
    costs = [dict(case=k[0], seats=k[1], **compare(before[k],after[k],k[2])) for k in before]
    write_table(out/"screen.csv", costs)
    result = dict(version=read(fixed/"P0-BuildInfo.json")["Version"], launches=len(background),
                  missing_cpu=sum(x["missing"] for x in background), raw_rows=sum(x["rows"] for x in changes),
                  changed_samples=sum(x["changed"]>0 for x in changes),
                  counter_changes=sum(x["counter_changes"] for x in changes),
                  hot_allocations=sum(x["hot_allocations"] for x in changes),
                  screening_over=sum(x["over"] for x in costs))
    save(out/"result.json", result)
    print(result)
    if relative_reference:
        require(not result["changed_samples"], "same-clock state divergence")
    require(not result["hot_allocations"] and not result["counter_changes"], "allocation or counter difference")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("out","fixed","clocks","previous"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--relative-reference", action="store_true",
                        help="Require a ride-local control and exact cross-build states in addition to both clock checks")
    check(**vars(parser.parse_args()))
