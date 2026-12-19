"""P00-G10. Production empty surface replay, paired with the original 0025 build."""
from pathlib import Path
from statistics import median
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_index_build import ORIGINAL, collect_runs
from test_world_migration import compare, read_table, require, write_table
from test_world_baseline import WARMUP, END


def summarize(report, runs):
    rows = []
    order = [(n, tag) for n in range(6) for tag in (("OR", "NR") if n % 2 else ("NR", "OR"))]
    require([(int(r["iteration"]), r["variant"]) for r in runs] == order, "Incomplete or reordered pairs")
    for metric in (k for k in runs[0] if k.endswith(("_ms", "_mib", "_p95"))):
        def group(tag):
            values = [float(r[metric]) for r in runs if r["variant"] == tag and int(r["iteration"])]
            return dict(n=str(len(values)), low=min(values), high=max(values), median=median(values))

        a, b = group("OR"), group("NR")
        rows.append(dict(load="empty-1", **compare(a, b, metric), old_low=a["low"], old_high=a["high"],
                         new_low=b["low"], new_high=b["high"]))
    write_table(report / "metrics.csv", rows)
    target, = (r for r in rows if r["metric"] == "us_p95")
    print(target)
    return target


def exercise(candidate, reference, report, clocks):
    runs = collect_runs(candidate, reference, report, ("empty",), clocks)
    counters = []
    fields = ("step", "support", "candidates", "triangles", "malloc", "realloc", "free", "cache_hits", "cache_misses")
    path = Path("Saved/Reports/Tests/WorldData/steps.csv")
    for r in runs:
        name = f'empty-1-{r["iteration"]}-{r["variant"]}'
        actual = read_table(report / name / path)[:END]
        expected = read_table(ORIGINAL / name / path)[:END]
        for a, b in zip(actual, expected, strict=True):
            require(all(a[k] == b[k] for k in fields), f"{name}: {a} != {b}")
        counters.append(dict(run=name, **{k: sum(int(a[k]) for a in actual[WARMUP:]) for k in fields[1:]}))
    write_table(report / "counters.csv", counters)
    target = summarize(report, runs)
    require(not target["over"], target)


if __name__ == "__main__":
    exercise(*(Path(p).resolve() for p in sys.argv[1:]))
