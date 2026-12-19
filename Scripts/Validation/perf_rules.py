"""Deterministic environment verdicts from raw intervals. No game timing in the gate."""
from collections import defaultdict
from bisect import bisect_left, bisect_right
from datetime import datetime, timezone
import csv
import json
import math
from pathlib import Path
import re

CONFIG = Path(__file__).with_name("perf_limits.json")
CODES = {"clean": 0, "functional_failure": 1, "blocked": 2, "interference": 3,
         "pending": 4, "diagnostic": 5}


def read(path):
    return json.loads(path.read_text(encoding="utf8"))


def save(path, data):
    with path.open("x", encoding="utf8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2, allow_nan=False)


class Gate:
    def __init__(self, config):
        self.cfg = config
        self.active = {}
        self.events = []
        self.quiet = None
        self.peak = defaultdict(float)
        self.inventory = {}
        self.roles = set()
        self.previous = {}

    def sample(self, row):
        c = self.cfg
        start, end = row["start"], row["end"]
        current = {}
        window = {}
        suspect = False

        def record(rule, key, value, limit, duration=0, unknown=False, since=None):
            nonlocal suspect
            if value < limit:
                return
            suspect = True
            identity = rule, key, unknown
            hit = self.active.get(identity)
            if hit is None:
                hit = dict(rule=rule, source=key, start=start if since is None else since, peak=value, limit=limit,
                           required_ms=duration, unknown=unknown, fired=False)
            hit.update(end=end, duration_ms=(end-hit["start"])*1000, peak=max(hit["peak"], value))
            current[identity] = hit
            if not hit["fired"] and hit["duration_ms"] >= duration:
                hit["fired"] = True
                self.events.append(hit)

        def watch(metric, source, value, unknown=False):
            # Windows charges CPU in quanta. Check adjacent time-weighted intervals too:
            # 105% then 75% still represents a 90%-busy core. Keep every point rule.
            if metric == "cpu_pct_one_core":
                identity = source, unknown
                window[identity] = (start, end, value)
                if identity in self.previous:
                    left, right, prior = self.previous[identity]
                    if right == start and end > left:
                        mean = (prior*(right-left)+value*(end-start))/(end-left)
                        record(metric+".weighted_burst", source, mean, c[metric][1],
                               c["burst_ms"], unknown, left)
            for level, threshold, duration in zip(("spike", "burst", "sustained"), c[metric],
                                                 (0, c["burst_ms"], c["sustained_ms"]), strict=True):
                record(metric+"."+level, source, value, threshold, duration, unknown)

        for error in row["errors"]:
            record("unavailable", error, 1, 1, unknown=True)
        if row["dt_ms"] > c["max_gap_ms"]:
            record("gap_ms", "clock", row["dt_ms"], c["max_gap_ms"], unknown=True)
        if row.get("skew_ms", 0) > c["max_skew_ms"]:
            record("skew_ms", "clock", row["skew_ms"], c["max_skew_ms"], unknown=True)
        for key, name in row.get("busy", []):
            record("other_job", key+"/"+name, 1, 1)
        devices = row.get("devices", {})
        for device, engines in self.inventory.items():
            if not engines.issubset(devices.get(device, ())):
                record("lost_engine", device, 1, 1, unknown=True)
        for device, engines in devices.items():
            self.inventory.setdefault(device, set()).update(engines)
        totals = defaultdict(float)
        for key, role, name, pct in row.get("cpu", []):
            self.roles.add(role)
            totals[role] += pct
            if role in ("external", "unknown"):
                watch("cpu_pct_one_core", key+"/"+name, pct, role == "unknown")
        if row.get("unassigned_cpu_pct",0):
            watch("cpu_total_pct_one_core", "unassigned", row["unassigned_cpu_pct"], True)
        for role, pct in totals.items():
            self.peak[role+"_cpu_pct_one_core"] = max(self.peak[role+"_cpu_pct_one_core"], pct)
            if role in ("external", "unknown"):
                watch("cpu_total_pct_one_core", role, pct, role == "unknown")
        engine = defaultdict(float)
        for key, role, device, index, kind, pct in row.get("gpu", []):
            source = f"{device}/{index}/{kind}"
            engine[role, source] += pct
            if role in ("external", "unknown"):
                watch("gpu_engine_pct", key+"/"+source, pct, role == "unknown")
        for (role, source), pct in engine.items():
            self.peak[role+"_gpu_engine_pct"] = max(self.peak[role+"_gpu_engine_pct"], pct)
            if role in ("external", "unknown"):
                watch("gpu_engine_pct", role+"/"+source, pct, role == "unknown")
        self.previous = window
        self.active = current
        self.quiet = None if suspect else (start if self.quiet is None else self.quiet)
        return self.quiet is not None and (end-self.quiet)*1000 >= c["idle_ms"]

    def verdict(self):
        if any(e["unknown"] for e in self.events):
            return "pending"
        return "interference" if self.events else "clean"


def table(path):
    with path.open(encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def align(dest, run, rows, events, config):
    # Both UE frame streams are relative to GStartTime. Anchor via UTC log -> QPC pairs.
    log = (dest/"game.log").read_text(encoding="utf-8-sig")
    folder = dest/"Saved/Reports/Tests/WorldData"
    load, = table(folder/"load.csv")
    offsets = [r["utc"]-r["end"] for r in rows if "utc" in r]
    offset = offsets[len(offsets)//2]

    def stamp(pattern):
        match = re.search(r"^\[([\d.:\-]+)\]\[ *\d+\].*?"+pattern, log, re.M)
        if not match:
            raise ValueError(pattern)
        dt = datetime.strptime(match[1], "%Y.%m.%d-%H.%M.%S:%f")
        return dt.replace(tzinfo=timezone.utc).timestamp()-offset, match

    ready, _ = stamp("RidgeReady ")
    init, match = stamp(r"\(Engine Initialization\) Total time: ([\d.]+) seconds")
    origin = ready-float(load["ready_ms"])/1000
    cross = abs(init-float(match[2])-origin)*1000
    drift = (max(offsets)-min(offsets))*1000
    scale = dest/"Saved/scale-frames.csv"
    frames = table(scale if scale.exists() else folder/"frames.csv")
    times = [origin+float(f["draw_ms"])/1000 for f in frames]
    steps = [int(f.get("steps", f.get("step"))) for f in frames]
    # FScaleReplay removes its draw delegate in Update(480). The next draw of the
    # same viewport bounds steps 477..480, but is not an extra measured scale frame.
    bound = None
    if scale.exists() and steps and steps[-1] == 476:
        actual = table(dest/"Saved/scale-steps.csv")
        live = table(folder/"frames.csv")
        following = [origin+float(f["draw_ms"])/1000 for f in live
                     if origin+float(f["draw_ms"])/1000 > times[-1]+.0001]
        if len(actual)==480 and actual[-1]["step"]=="480" and following:
            bound = following[0]
    if (not times or times != sorted(times) or steps != sorted(steps) or (steps[-1] < 480 and bound is None)
            or not run["launch"] < ready <= times[0] < times[-1] <= run["exit"]):
        raise ValueError("incomplete frame clock")
    steady = times[bisect_left(steps, 120)]
    finish = bound or times[bisect_left(steps, 480)]
    phases = {"load": run["launch"], "warmup": ready, "steady": steady,
              "tail": finish, "exit": run["exit"]}
    for event in events:
        lo, hi = event["start"], event["end"]
        keys = list(phases)
        event["phases"] = [k for k,n in zip(keys, keys[1:]) if phases[k] <= hi and phases[n] >= lo]
        # A step happened between draws. Include both bounding frames and the clock uncertainty.
        margin = config["max_clock_error_ms"]/1000
        if hi+margin >= (ready if not scale.exists() else times[0]) and lo-margin <= (bound or times[-1]):
            i = max(0, bisect_left(times, lo-margin)-1)
            j = min(len(times)-1, bisect_right(times, hi+margin))
            event.update(frames_1based=[i+1,j+1], steps=[steps[i],480 if bound and hi+margin >= times[-1] else steps[j]])
    return dict(phases=phases, scale_last_step_upper_bound=bound, origin=origin, cross_check_ms=cross, utc_drift_ms=drift,
                frame_clock="scale" if scale.exists() else "baseline",
                valid=cross+drift <= config["max_clock_error_ms"])


def judge(dest, config):
    run = read(dest/"run.json")
    try:
        with (dest/"trace.jsonl").open(encoding="utf8") as f:
            rows = [json.loads(line) for line in f]
    except (OSError, ValueError):
        rows = []
    pre, game = Gate(config), Gate(config)
    errors, timeline = [], {}
    ready = False
    last = None
    costs = []
    for row in rows:
        if (not row.get("errors") and (not row.get("cpu") or not row.get("devices")
                or not row.get("vram") or "gpu" not in row or not row.get("cores_pct"))):
            errors.append("critical counter missing")
        if last is not None and row["start"] != last:
            errors.append("non-contiguous trace")
        last = row["end"]
        if row["end"] <= run.get("launch", float("inf")):
            ready = pre.sample(row)
        else:
            game.sample(row)
            costs.append(row.get("cost_ms",config["budget"]["p95_ms"]+1))
    overhead = {}
    if "launch" not in run:
        status = "pending" if errors or pre.verdict()=="pending" or not rows else "blocked"
    else:
        if "exit" not in run:
            run["exit"] = last or run["launch"]
            errors.append("missing exit")
        if (not ready and not run["diagnostic"]) or last is None or last < run["exit"] or "game" not in game.roles:
            errors.append("missing preflight / game tree / exit coverage")
        if run.get("survivors"):
            errors.append("game tree still running")
        if not game.peak.get("game_gpu_engine_pct"):
            errors.append("rendering process GPU missing")
        try:
            timeline = align(dest, run, rows, game.events, config)
            if not timeline["valid"]:
                errors.append("clock uncertainty")
        except (ValueError, KeyError, IndexError, OSError) as e:
            errors.append("timeline: "+str(e))
        if costs and run.get("enabled",True) and "collector_cpu_s" in run:
            overhead = dict(collector_core_pct=100*run["collector_cpu_s"]/(run["exit"]-run["launch"]),
                            p95_ms=sorted(costs)[math.ceil(.95*len(costs))-1])
            for metric,value in overhead.items():
                if value > config["budget"][metric]:
                    errors.append("collector budget: "+metric)
        status = "pending" if errors else game.verdict()
    result = ("functional_failure" if run.get("failure") else
              "blocked" if run.get("preflight")=="timeout" else
              "diagnostic" if run["diagnostic"] else status)
    return dict(result=result, code=CODES[result], environment=status, failure=run.get("failure"),
                errors=errors, preflight=pre.events, events=game.events, peaks=dict(game.peak),
                timeline=timeline, overhead=overhead, samples=len(rows), max_gap_ms=max((r["dt_ms"] for r in rows),default=None))
