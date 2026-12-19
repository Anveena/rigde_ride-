"""P00-G09. Repeat the four production load comparisons from P7 Followup01."""
from pathlib import Path
import shutil
from statistics import median
import sys
from tempfile import TemporaryDirectory
from time import perf_counter

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_world_baseline as base
from test_world_migration import REPORTS, compare, read_table, require, write_table
from test_world_optimization import parity

CASES = ("uniform", "dense")
PHASES = ("read_ms", "parse_ms", "reference_ms", "convert_ms", "index_ms", "messages_ms")
ORIGINAL = REPORTS / "P7/Run01/Followup01"


def summarize(report, runs):
    rows = []
    original = {(r["load"], r["metric"]): r for r in read_table(ORIGINAL / "outliers.csv")
                if r["source"] == "runtime"}
    for case in CASES:
        for metric in (*PHASES, "other_ms"):
            def group(tag):
                values = [r[metric] for r in runs if r["case"] == case and r["variant"] == tag and r["iteration"]]
                require(len(values) == 5, (case, tag, metric))
                return dict(n="5", low=min(values), median=median(values), high=max(values))

            old, new = group("OR"), group("NR")
            result = compare(old, new, metric)
            rows.append(dict(load=case+"-1", **result, old_low=old["low"], old_high=old["high"],
                             new_low=new["low"], new_high=new["high"]))
    write_table(report / "phases.csv", rows)
    targets = []
    for row in rows:
        if row["metric"] not in ("index_ms", "messages_ms"):
            continue
        prior = original[row["load"], row["metric"]]
        targets.append(dict(**row, original_delta=prior["delta"], original_tolerance=prior["tolerance"]))
    write_table(report / "targets.csv", targets)
    require(len(targets) == 4 and not any(r["over"] for r in targets), targets)


def collect_runs(candidate, reference, report, cases, clocks=None):
    report.mkdir(parents=True)
    base.snapshot(report)
    (report / "input-1.csv").write_text(base.INPUT, encoding="ascii")
    packages = {"OR": reference, "NR": candidate}
    baseline = base.reference_build()
    refs = {}
    for tag, group in (("OR", "P6Matrix601"), ("NR", "P7Matrix704")):
        info = base.check_build(packages[tag], report, tag)
        if tag == "OR":
            require(info == base.read_json(ORIGINAL / "old-BuildInfo.json"), "Expected original 0025")
        base.compare_maps(packages[tag], baseline, info)
        for row in read_table(REPORTS / "P2" / group / "runs.csv"):
            if row["seats"] == "1":
                refs[tag, row["case"]] = row
    expected = read_table(REPORTS / "P0/P7Baseline704/fixtures.csv")
    work = base.ROOT / "Saved/Temp/Tests"
    work.mkdir(parents=True, exist_ok=True)
    fixtures, runs, tails = [], [], []
    with TemporaryDirectory(dir=work) as tmp:
        temp = Path(tmp)
        installs = {k: shutil.copytree(v, temp / k, ignore=shutil.ignore_patterns("Profile", "Saved"))
                    for k, v in packages.items()}
        for case in cases:
            files, meta = base.fixture(case, candidate / "RidgeRide/Maps", temp)
            hashes = {r["file"]: r["sha256"] for r in expected if r["case"] == case}
            require(set(files) <= set(base.STREAMS), case)
            require({k: base.digest(files[k]) if k in files else "absent" for k in base.STREAMS} == hashes, case)
            for name in base.STREAMS:
                fixtures.append(dict(**meta, file=name, sha256=hashes[name]))
                for install in installs.values():
                    path = install / "RidgeRide/Maps" / name
                    if name in files:
                        path.write_bytes(files[name])
                    else:
                        path.unlink(missing_ok=True)
            write_table(report / "fixtures.csv", fixtures)
            for n in range(6):
                # Same order as P7. Ordinary launches remain in the raw output.
                for tag in (("OR", "NR") if n % 2 else ("NR", "OR")):
                    dest = report / f"{case}-1-{n}-{tag}"
                    start = perf_counter()
                    log = base.run(installs[tag], dest, base.options(report, 1) +
                                   ["-LogCmds=LogRideBaseline Verbose", "-seconds=5"])
                    end = perf_counter()
                    row, data = base.measure(dest, case, 1, n, meta["visuals"], log)
                    ref = refs[tag, case]
                    if clocks is not None:
                        from test_contact_index import check_live_clock
                        row.update(qpc_start=start, qpc_end=end)
                        row["clock"], expected_sha = check_live_clock(dest, clocks, case, 1, start, end)
                        # The complete trace has just matched an independent replay at this precision.
                        ref = dict(ref, states_sha=expected_sha)
                    row["variant"] = tag
                    row["other_ms"] = row["reference_ms"] + row["convert_ms"]
                    row["queries_sha"] = parity(dest, row, ref, False)
                    for key, values in data.items():
                        tails.append(dict(run=dest.name, metric=key, **base.distribution(values)))
                    for key in ("us", "frame_ms"):
                        row[key + "_p95"] = base.distribution(data[key])["p95"]
                    row["allocations"] = int(sum(data["alloc_calls"]))
                    runs.append(row)
                    write_table(report / "runs.csv", runs)
                    write_table(report / "tails.csv", tails)
                    print(dest.name, row["index_ms"], row["messages_ms"], row["allocations"], flush=True)
                    require(row["queries_sha"] == ref["queries_sha"], dest.name)
                    if tag == "NR":
                        require(not row["allocations"], dest.name)
    return runs


def exercise(candidate, reference, report):
    runs = collect_runs(candidate, reference, report, CASES)
    summarize(report, runs)
    print("PASS", len(runs), "launches, four G09 targets")


if __name__ == "__main__":
    exercise(*(Path(p).resolve() for p in sys.argv[1:]))
