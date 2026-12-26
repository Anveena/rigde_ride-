"""Verify Windows dispatch reads independently of the scale timer and retain all steps."""
from collections import defaultdict
from pathlib import Path
from statistics import median

from perf_rules import read
from test_world_baseline import read_table, require, write_table


WINDOW_HEADER = "0136e79411848581369e2eaee9592b8f3ff34db03723db654936d042f154b6ff"
# G2812 only. Reading the per-processor interrupt counts changed placement
# substantially. Keep its raw evidence replayable without enabling these reads.
INTERRUPT_HEADER = "81c92f51f2350ccaed4640378d1add833bb81ba731009b752f9c5e8a8fd730ba"
PREVIOUS_HEADER = "d5bfba633476c3ce10f72987d7fcd218c8d41b0b7a575db94d6915b447190b13"


def topology(plan, raw, count, header):
    version = plan["probe"]["instrumentation"]["perf_dispatch.inl"]
    sources = read_table(raw/"sources.csv")
    recorded = [r["sha256"] for r in sources
                if Path(r["path"]).name == "perf_dispatch.inl"]
    require(recorded == [version], "dispatch source mismatch")
    if version == INTERRUPT_HEADER:
        generator = plan["probe"]["instrumentation"]["perf_dispatch.py"]
        require([r["sha256"] for r in sources if Path(r["path"]).name == "perf_dispatch.py"] == [generator],
                "interrupt generator mismatch")
    after = raw/"machine-after.json"
    if version == PREVIOUS_HEADER:
        require("machine" not in plan and not after.exists(), "mixed dispatch formats")
        return None
    require(version in (WINDOW_HEADER, INTERRUPT_HEADER, header) and "machine" in plan, "unknown dispatch format")
    machine = plan["machine"]
    require(machine == read(after) and len(machine["processors"]) == count
            and machine["frequency"] > 0, "dispatch topology")
    return machine


def verify(key, run, machine, steps, dispatch, windows, interrupts=False):
    hz, cpus = machine["frequency"], machine["processors"]
    require(len(windows) == 608 and len(steps) == len(dispatch) == 480, "window count")
    require(run["logical_processors"] == len(cpus), "processor count")
    points = ("outer_start", "before_read", "start", "stop", "after_read", "outer_stop")
    previous_end, previous_cycles, prior = 0, 0, 0
    measured, empty = [], []
    last_irq = {}
    for i, raw in enumerate(windows, 1):
        w = {k:int(v) for k,v in raw.items()}
        cpu, last = w["cpu"], w["end_cpu"]
        require(w["index"] == i and 0 < w["thread"] == int(dispatch[0]["thread"])
                and 0 <= cpu < len(cpus) and 0 <= last < len(cpus), "window identity")
        ticks = [w[k] for k in points]
        require(previous_end <= ticks[0] and ticks == sorted(ticks)
                and run["launch"] <= ticks[0]/hz <= ticks[-1]/hz <= run["exit"], "window timing")
        require(previous_cycles <= w["cycle_start"] < w["cycle_stop"] < 2**64, "cycle order")
        require(all(0 <= w[k] < 2**32 for k in ("switch_start", "switch_stop", "dpc_before", "dpc_after")),
                "counter range")
        switches = (w["switch_stop"]-w["switch_start"]) % 2**32
        queued = (w["dpc_after"]-w["dpc_before"]) % 2**32
        cycles = w["cycle_stop"]-w["cycle_start"]
        gap = (w["switch_start"]-prior) % 2**32
        previous_end, previous_cycles, prior = ticks[-1], w["cycle_stop"], w["switch_stop"]
        inner = (w["stop"]-w["start"])*1e6/hz
        outer = (ticks[-1]-ticks[0])*1e6/hz
        reads = (w["after_read"]-w["before_read"])*1e6/hz
        common = dict(key=key, cpu=cpu, end_cpu=last, thread_cycles=cycles, switches=switches,
                      dpc_queued=queued, inner_us=inner, reads_us=reads, outer_us=outer)
        require(all((k in w) == interrupts for k in ("interrupt_before","interrupt_after")),
                "interrupt window format")
        if interrupts:
            start, stop = w["interrupt_before"], w["interrupt_after"]
            # Reject backwards counters, including in the empty pairs. Allow uint32 roll-over.
            count = (stop-start) % 2**32
            gap_irq = (start-last_irq.get(cpu, start)) % 2**32
            require(0 <= start < 2**32 and 0 <= stop < 2**32 and max(gap_irq,count) < 2**31,
                    "interrupt order")
            last_irq[cpu] = stop
            common["interrupts"] = count
        if i > 480:
            empty.append(dict(sample=i-480, **common))
            continue
        s, d = steps[i-1], dispatch[i-1]
        require(s["step"] == d["step"] == str(i)
                and w["start"] <= s["begin_ticks"] < s["begin_ticks"]+s["duration_ticks"] <= w["stop"],
                "step outside reads")
        require(all(int(d[k]) == common[k] for k in ("cpu", "end_cpu", "thread_cycles", "switches", "dpc_queued"))
                and gap == int(d["gap_switches"]) and abs(inner-float(d["qpc_us"])) <= .00051
                and abs(outer-float(d["outer_us"])) <= .00051, "counter replay")
        require(("interrupts" in d) == interrupts and
                (not interrupts or int(d["interrupts"]) == common["interrupts"]), "interrupt replay")
        steady = cpu == last == s["first_cpu"] == s["last_cpu"]
        group = "switch_or_move" if switches or not steady else "queued" if queued else "neither"
        measured.append(dict(**s, **common, group=group, slow=int(float(s["us"]) > 100)))
    return measured, empty


def report(rows, empty, out):
    """Use same-step peers only for description. Do not convert cycles into wall time."""
    require(len(rows) == 32*480 and len(empty) == 32*128, "dispatch window coverage")
    peers = defaultdict(list)
    for r in rows:
        peers[r["step"]].append(r)
    for r in rows:
        other = [s for s in peers[r["step"]] if s["key"] != r["key"]]
        require(len(other) == 31, "step peers")
        r["peer_us"] = median(float(s["us"]) for s in other)
        r["peer_cycles"] = median(s["thread_cycles"] for s in other)
        r["cycle_ratio"] = r["thread_cycles"]/r["peer_cycles"]
        r["wall_ratio"] = float(r["us"])/r["peer_us"]
    write_table(out/"windows.csv", rows)
    write_table(out/"empty.csv", empty)
    groups = defaultdict(list)
    for r in rows:
        if int(r["step"]) > 120:
            groups[r["group"], r["placement"]].append(r)
    summary = []
    for (group, placement), cohort in sorted(groups.items()):
        slow = [r for r in cohort if r["slow"]]
        summary.append(dict(group=group, placement=placement, steps=len(cohort), slow=len(slow),
                            slow_cycle_ratio=median(r["cycle_ratio"] for r in slow) if slow else "",
                            slow_wall_ratio=median(r["wall_ratio"] for r in slow) if slow else ""))
    write_table(out/"cohorts.csv", summary)
    if "interrupts" in rows[0]:
        by_event = defaultdict(list)
        for r in rows:
            if int(r["step"]) > 120:
                by_event[r["group"], int(r["interrupts"] > 0), r["placement"]].append(r)
        evidence = []
        for (group, observed, placement), cohort in sorted(by_event.items()):
            slow = [r for r in cohort if r["slow"]]
            evidence.append(dict(group=group, interrupt_seen=observed, placement=placement,
                                 steps=len(cohort), slow=len(slow),
                                 empty_slow=sum(int(r["candidates"]) == 0 for r in slow),
                                 slow_cycle_ratio=median(r["cycle_ratio"] for r in slow) if slow else "",
                                 slow_wall_ratio=median(r["wall_ratio"] for r in slow) if slow else ""))
        write_table(out/"interrupts.csv", evidence)
