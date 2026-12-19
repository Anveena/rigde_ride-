"""CPU accounting for one launch. The game outcome never depends on these values."""
from collections import defaultdict
import json
from pathlib import Path

CONFIG = Path(__file__).with_name("perf_limits.json")


def read(path):
    return json.loads(path.read_text(encoding="utf8"))


def save(path, data):
    with path.open("x", encoding="utf8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2, allow_nan=False)


def summarize(rows, logical):
    """Aggregate concurrent instances before computing peaks. Include idle intervals in averages."""
    apps = defaultdict(float)
    peaks = defaultdict(float)
    labels = {}
    duration = 0.
    totals = defaultdict(float)
    maximum = defaultdict(float)
    count = 0
    for row in rows:
        seconds = row["end"]-row["start"]
        if seconds <= 0 or row.get("error"):
            continue
        duration += seconds
        count += 1
        usage = defaultdict(float)
        combined = defaultdict(float)
        for identity, role, name, ticks in row["cpu"]:
            # Windows reports kernel + user times in 100 ns units.
            cpu_s = ticks/1e7
            usage[role] += cpu_s
            if role == "external":
                key = name.casefold()
                labels.setdefault(key,name)
                combined[key] += cpu_s
        for role,value in usage.items():
            totals[role] += value
            maximum[role] = max(maximum[role],value/seconds)
        for key,value in combined.items():
            apps[key] += value
            peaks[key] = max(peaks[key],value/seconds)

    def stats(total,peak):
        return dict(mean_pct=round(100*total/(duration*logical),4) if duration else None,
                    peak_pct=round(100*peak/logical,4) if duration else None)

    roles = {r:stats(totals[r],maximum[r]) for r in ("external","game","collector","unknown")}
    return dict(logical_processors=logical, measured_s=duration, intervals=count,
                **roles, applications=[dict(image=labels[k], **stats(apps[k],peaks[k]))
                                       for k in sorted(apps,key=lambda k:(-apps[k],k))])


def replay(dest):
    run = read(dest/"run.json")
    with (dest/"trace.jsonl").open(encoding="utf8") as f:
        return summarize((json.loads(line) for line in f),run["logical_processors"])
