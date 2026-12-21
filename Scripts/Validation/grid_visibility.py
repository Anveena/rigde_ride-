"""G27. Reconcile each draw with both view rectangles and one process budget."""
import csv
import re
from itertools import groupby, zip_longest
from pathlib import Path


def _rows(path):
    with path.open(encoding="utf-8-sig", newline="") as handle:
        for row in csv.DictReader(handle):
            yield {k: float(v) if "." in v else int(v) for k, v in row.items()}


def _check(valid, where, issue):
    if not valid:
        raise ValueError(f"{where}: {issue}")


def _budget(log, world, rows, steps):
    def records(tag):
        for line in log.splitlines():
            if "Display: " + tag + " " in line:
                record = {key: int(value) for key, value in re.findall(r"(\w+)=(\d+)\b", line)}
                if record.get("world") == world:
                    yield record

    streams = list(records("StreamBudget"))
    pools = list(records("GearBudget"))
    _check(len(streams) >= 2 and pools, world, "missing resource envelopes")
    # StreamBudget includes replacement generations. GearShare reserves the
    # full world envelope before charging any unique equipment roots.
    gear = pools[-1]
    cpu = max(s["cpu"] for s in streams)
    gpu = max(s["gpu"] for s in streams)
    cpu_charge = max(r["gear_cpu"] for r in rows)
    gpu_charge = max(r["gear_gpu"] for r in rows)
    _check(cpu_charge <= gear["cpu"] and gpu_charge <= gear["gpu"], world, "gear overcommit")
    first = rows[0]
    cpu_limit = min(min(s["cpu"] for s in streams) + gear["cpu"], first["available_cpu"] // 4)
    gpu_limit = min(min(s["gpu"] for s in streams) + gear["gpu"], (first["budget"] - first["gpu"]) // 4)
    peak_ws = max(max(r["peak_working_set"] for r in rows), max(int(s["working_set"]) for s in steps))
    peak_commit = max(max(r["peak_commit"] for r in rows), max(int(s["commit"]) for s in steps))
    peak_video = max(max(r["gpu"] for r in rows), max(int(v) for v in re.findall(r"peakGpu=(\d+)", log)))
    world_peak = max(int(v) for v in re.findall(r"worldBytes=(\d+)", log))
    _check(all(world_peak <= s["cpu"] and peak_video <= s["budget"] for s in streams) and
           peak_video <= min(r["budget"] for r in rows), world, "stream or DXGI peak")
    # Include world and equipment, UE, both views, tracing and unexplained
    # growth together. Keep absolute process high-water marks separately.
    ws_growth = max(0, peak_ws - min(first["working_set"], streams[-2]["process"]))
    commit_growth = max(0, peak_commit - first["commit"])
    video_growth = peak_video - min(first["gpu"], streams[-2]["video"])
    _check(max(cpu + cpu_charge, ws_growth, commit_growth) <= cpu_limit, world, "combined CPU budget")
    _check(max(gpu + gpu_charge, video_growth) <= gpu_limit, world, "combined GPU budget")
    return dict(cpu_limit=cpu_limit, gpu_limit=gpu_limit, reserved_cpu=cpu + cpu_charge,
                reserved_gpu=gpu + gpu_charge, peak_ws=peak_ws, peak_commit=peak_commit,
                sampled_gpu=peak_video, world_peak=world_peak, ws_growth=ws_growth, commit_growth=commit_growth,
                video_growth=video_growth, min_gpu_headroom=min(r["budget"] - r["gpu"] for r in rows))


def audit(directory, views, log, steps, tracks):
    """For a rendered 16-rider run. Directory contains views.csv and resources.csv."""
    directory = Path(directory)
    frames = list(_rows(directory / "resources.csv"))
    _check(views in (1, 2) and frames, directory, "empty run or incorrect view count")
    key = lambda r: (r["race"], r["step"], r["frame"])
    grouped = groupby(_rows(directory / "views.csv"), key)
    world = frames[0]["world"]
    by_seat = {(int(t["race"]), int(t["step"]), int(t["seat"])): t for t in tracks}
    committed = {(int(s["race"]), int(s["frame"])): int(s["step"]) for s in steps}
    drawn = {(r["race"], r["frame"]): r["step"] for r in frames}
    _check(committed.items() <= drawn.items(), directory, "incomplete draw after committed steps")
    totals = {}
    last = None
    for r, group in zip_longest(frames, grouped):
        _check(r and group and key(r) == group[0], directory, "draw and view sample mismatch")
        where = key(r)
        race, step, frame = where
        if last:
            _check(last[2] < frame and last[:2] <= where[:2], where, "draw or step order")
        last = where
        _check(r["world"] == world and world and r["views"] == views and r["simulated"] == r["proxies"] == 16,
               where, "different world, views or roster")
        _check(not r["errors"] and not r["denied"] and 0 < r["gpu"] <= r["budget"], where, "pool or DXGI")
        _check(r["roots"] == 3 and r["users"] == 3*r["slots"] and r["reads"] == 3 and
               r["shared"] == (3 if r["slots"] > 1 else 0), where, "duplicate or missing shared asset")
        _check(views <= r["slots"] <= 16 and 0 < r["roots"] <= r["users"] and
               0 <= r["shared"] <= r["roots"] and r["loaded"] <= r["roots"] and
               r["gear_cpu"] == r["roots"] * (96 << 20) and r["gear_gpu"] == r["roots"] * (64 << 20),
               where, "reservation or root count")
        counts = totals.setdefault(race, dict(draws=0, shared=0, separated=0, offscreen=0,
                                              max_left=0, max_right=0, max_union=0,
                                              local=[0]*views, swaps=[set() for _ in range(views)]))
        visible = [set(), set()]
        projected = [set(), set()]
        seats, identities, proxies = set(), {}, set()
        for row in group[1]:
            view, seat = row["view"], row["seat"]
            _check(1 <= view <= views and 1 <= seat <= 16 and (view, seat) not in seats,
                   where, "duplicate or unknown view and seat")
            seats.add((view, seat))
            identity = tuple(row[k] for k in ("player", "generation", "rig", "swap", "proxy"))
            state = by_seat[race, step, seat]
            _check(identity[:4] == tuple(int(state[k]) for k in ("player", "generation", "rig", "swap")),
                   where, "rendered seat diverged from committed loadout")
            _check(identities.setdefault(seat, identity) == identity, where, "different proxy across views")
            if row["proxy"]:
                proxies.add(seat)
            lo, hi = row["min_x"], row["max_x"]
            _check(0 <= lo < hi <= r["width"] and 0 <= row["min_y"] < row["max_y"] <= r["height"] and
                   (views == 1 or (hi <= (r["width"] + 1)//2 if view == 1 else lo >= r["width"]//2)),
                   where, "wrong viewport rectangle")
            if row["in_view"]:
                projected[view-1].add(seat)
                _check(all(lo <= row[x] < hi and row["min_y"] <= row[y] < row["max_y"]
                           for x, y in (("x1", "y1"), ("x2", "y2"))) and
                       abs(abs(row["y1"]-row["y2"]) - row["height_px"]) < 1e-6, where, "projection")
            seen = row["proxy"] and row["recent"] and row["in_view"] and row["height_px"] >= 12 and row["clear"] == 1
            _check(row["seen"] == seen, where, "visibility evidence")
            if seen:
                visible[view-1].add(seat)
                if view == seat:
                    counts["local"][view-1] += 1
                    if 120 <= row["swap"] <= step <= 600:
                        counts["swaps"][view-1].add(row["swap"])
        left, right = visible
        union = left | right
        _check(len(seats) == 16 * views and len({item[0] for item in identities.values()}) == 16 and
               (len(proxies), len(left), len(right), len(left & right), len(union)) ==
               tuple(r[k] for k in ("proxies", "left", "right", "both", "unique")), where, "counts")
        counts["draws"] += 1
        counts["shared"] += int(r["loaded"] == r["roots"] and r["shared"] > 0 and r["slots"] > views)
        counts["separated"] += int(320 <= step <= 500 and 1 in left - projected[1] and 2 in right - projected[0])
        counts["offscreen"] += int(0 < len(union) < 16)
        for name, group_seen in (("max_left", left), ("max_right", right), ("max_union", union)):
            counts[name] = max(counts[name], len(group_seen))
    _check(set(totals) == {27001, 27002}, directory, "missing rematch")
    for race, counts in totals.items():
        counts["swaps"] = [sorted(s) for s in counts["swaps"]]
        swaps = [[120+37*i, 330+32*i] for i in range(1, views+1)]
        _check(all(counts["local"]) and counts["swaps"] == swaps and counts["offscreen"] and
               counts["shared"] and (views == 1 or counts["separated"]), race, counts)
    return dict(world=world, rounds=totals, budget=_budget(log, world, frames, steps))
