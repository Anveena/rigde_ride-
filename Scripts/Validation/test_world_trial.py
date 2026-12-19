"""Run matched P2 controls in alternating order on a disposable, independent package."""
import argparse
import json
from pathlib import Path
import re
import shutil
from statistics import median
import sys
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parent))
from world_trial import fixtures, packed, shared_files
import test_world_baseline as base
from test_world_baseline import ROOT, require, write_table, read_table, digest, distribution

LIMIT = 256
LOADS = (("uniform", 1), ("real", 1), ("dense", 1), ("empty", 1), ("real", 2))
ORDERS = ("ABCD", "DCBA", "BADC", "CDAB", "ADBC", "CBDA")


def inventory(report, install, case, temp, inputs, compact=False):
    maps = install / "RidgeRide/Maps"
    files, meta, variants = fixtures(case, inputs, temp, LIMIT, compact)
    require((files, meta, variants) == fixtures(case, inputs, temp, LIMIT, compact), f"generation changed {case}")
    counts = (meta["instances"], meta["bodies"], meta["visuals"])
    require(counts == {"empty": (0,0,0), "real": (26,30,29)}.get(case, (10000,10000,10000)), str(meta))
    # Use exactly the same empty object catalog across A/B/C/D. The corresponding
    # development reader supplies its own stream, with no production object I/O.
    files,_ = base.fixture("empty",inputs,temp)
    for name in base.STREAMS:
        if name in files:
            (maps/name).write_bytes(files[name])
        else:
            (maps/name).unlink(missing_ok=True)
    common = len(files[base.wire.CATALOG])+len(files[base.wire.PHYSICS])
    inventory = []
    for variant, blobs in variants.items():
        payload = blobs
        inventory.append(dict(**meta, variant=variant, common=common, objects=sum(map(len,payload.values())),
                              digests=" ".join(f"{k}={digest(v)}" for k,v in payload.items())))
    write_table(report/f"{case}-inputs.csv", inventory)
    return meta, variants


def capture(install, dest, report, case, seats, rep, variant, meta, blobs):
    args = base.options(report, seats) + ["-LogCmds=LogRideBaseline Verbose", "-seconds=5"]
    log = base.run(install, dest, args, blobs)
    row, data = base.measure(dest, case, seats, rep, meta["visuals"], log)
    path = dest/"Saved/Reports/Tests/WorldData"
    label, native = (path/"native.txt").read_bytes().split(b"\n", 1)
    require(label.decode() == variant, f"unexpected reader: {label}")
    require(native.count(b" B ") == meta["bodies"] and native.count(b" V ") == meta["visuals"]
            and native.count(b" S ") == meta["bodies"]*2, f"missing native records {dest}")
    queries = [{k: r[k] for k in ("step","support","candidates","triangles")} for r in read_table(path/"steps.csv")[:480]]
    row.update(variant=variant, native_sha=digest(native), queries_sha=digest(json.dumps(queries).encode()))
    return row, data


def run(package, batch, compact):
    require(re.fullmatch(r"[A-Za-z0-9_-]+", batch), batch)
    report = ROOT/"Saved/Reports/Tests/WorldData/P2"/batch
    report.mkdir(parents=True)
    base.snapshot(report)
    for i in (1,2):
        (report/f"input-{i}.csv").write_text(base.INPUT, encoding="ascii")
    base.check_build(package, report, "P2")
    rows, tails, summary, pooled, omission = [], [], [], [], []
    scratch = ROOT / "Saved/Temp/Tests"
    scratch.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=scratch) as tmp:
        temp = Path(tmp)
        install = temp/"Probe"
        shutil.copytree(package, install, ignore=shutil.ignore_patterns("Profile","Saved"))
        for case, seats in LOADS:
            meta, variants = inventory(report, install, case, temp, package/"RidgeRide/Maps", compact)
            ref, samples = None, {}
            for rep, order in enumerate(ORDERS):
                # Reverse each warm round on the repeat to counterbalance time-dependent frame shifts.
                if compact and rep:
                    order = order[::-1]
                for variant in order:
                    name = f"{case}-{seats}-{rep}-{variant}"
                    dest = report/name
                    print("START", name, flush=True)
                    row, data = capture(install, dest, report, case, seats, rep, variant, meta, variants[variant])
                    rows.append(row)
                    write_table(report/"runs.csv", rows)
                    for key, values in data.items():
                        tails.append(dict(case=case, seats=seats, iteration=rep, variant=variant, metric=key,
                                          **distribution(values)))
                        if rep:
                            samples.setdefault((variant,key), []).extend(values)
                    write_table(report/"per-run.csv", tails)
                    if ref is None:
                        ref = row
                    mismatches = [key for key in ("native_sha","queries_sha","states_sha","events_sha")
                                  if ref[key] != row[key]]
                    require(not mismatches, f"{dest} differs from expanded JSON: {mismatches}")
                    print("PASS", name, row["messages_ms"], distribution(data["us"]), flush=True)
                # Additional control only. Preserve all four explicit representations and their timings.
                if compact and not meta["instances"]:
                    optional = shared_files(*packed([], [], LIMIT), compact=True, omit_empty=True)
                    require(not optional and not meta["bodies"] and not meta["visuals"], "not empty")
                    name = f"absent-{rep}"
                    empty, metrics = capture(install, report/name, report, case, seats, rep, "A", meta, optional)
                    require(all(empty[k]==ref[k] for k in ("native_sha","queries_sha","states_sha","events_sha")),
                            "omission changed empty world")
                    empty.update(variant="no object stream", us_p95=distribution(metrics["us"])["p95"],
                                 frame_ms_p95=distribution(metrics["frame_ms"])["p95"])
                    omission.append(empty)
                    write_table(report/"omission.csv", omission)
            for (variant,metric), values in samples.items():
                pooled.append(dict(case=case,seats=seats,variant=variant,metric=metric,**distribution(values)))
            write_table(report/"pooled.csv", pooled)
            for variant in variants:
                group = [r for r in rows if r["case"]==case and r["seats"]==seats and
                         r["variant"]==variant and r["iteration"]>0]
                for key in [k for k in row if k.endswith(("_ms","_mib"))]+["frame_ms","us"]:
                    if key in data:
                        values = [t["p95"] for t in tails if t["case"]==case and t["seats"]==seats and
                                  t["variant"]==variant and t["metric"]==key and t["iteration"]>0]
                        key += "_p95"
                    else:
                        values = [r[key] for r in group]
                    require(len(values)==5, f"missing warm samples {case} {key}")
                    summary.append(dict(case=case,seats=seats,variant=variant,metric=key,n=len(values),
                                        low=min(values),median=median(values),high=max(values)))
            write_table(report/"warm.csv", summary)
    require(len(rows)==120, "incomplete trial")
    require(len(omission)==(6 if compact else 0), "incomplete omission control")
    print("PASS 120", report)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("package", type=Path)
    parser.add_argument("batch")
    parser.add_argument("--compact", action="store_true", help="embed at most one small D block in its directory")
    args = parser.parse_args()
    run(args.package.resolve(), args.batch, args.compact)
