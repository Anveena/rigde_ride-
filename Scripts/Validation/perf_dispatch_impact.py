"""Check observer effects in a complete, already verified L1 control/probe batch."""
from statistics import median

import perf_placement
from perf_rules import read
from test_world_baseline import distribution, read_table, require, write_table


def pair(key, control, probe, windows, empty, runs):
    """Compare same-step work. In the probe the scale CPU endpoints also enclose all counter reads."""
    require(len(control) == len(probe) == len(windows) == 480 and len(empty) == 128, "pair coverage")
    result = []
    for index, (c, p, w) in enumerate(zip(control, probe, windows), 1):
        require(c["step"] == p["step"] == w["step"] == str(index)
                and w["key"] == key+"-probe" and all(str(p[k]) == w[k] for k in p), "pair alignment")
        for field in ("support","candidates","triangles","hits","misses","malloc","realloc","free","parse","mesh"):
            require(c[field] == p[field], f"pair work {index} {field}")
        if index <= 120:
            continue
        first, last = int(w["cpu"]), int(w["end_cpu"])
        pc, pe = p["first_cpu"], p["last_cpu"]
        result.append(dict(pair=key, step=index, slot=(index-1)%4+1, candidates=c["candidates"],
                           triangles=c["triangles"], control_us=float(c["us"]), probe_us=float(p["us"]),
                           control_start=c["first_cpu"], control_stop=c["last_cpu"],
                           probe_start=pc, probe_stop=pe, outer_start_cpu=first, outer_stop_cpu=last,
                           four_cpu_change=int(len({first,pc,pe,last}) > 1),
                           probe_group=w["group"], interrupts=w.get("interrupts",""),
                           dpc_queued=w["dpc_queued"], switches=w["switches"],
                           outer_us=float(w["outer_us"]), reads_us=float(w["reads_us"])))
    summary = dict(pair=key, first="probe" if int(key)%2 else "control")
    for label in ("control","probe"):
        run = runs[key+"-"+label]
        values = [r[label+"_us"] for r in result]
        p95 = distribution(values)["p95"]
        require(float(run["p95_us"]) == p95 and int(run["over"]) == (p95 > float(run["budget_us"])),
                "pair budget")
        summary[label+"_p95_us"] = p95
        summary[label+"_slow"] = sum(t > float(run["budget_us"]) for t in values)
        summary[label+"_cpu_change"] = sum(r[label+"_start"] != r[label+"_stop"] for r in result)
    require(all(e["key"] == key+"-probe" and int(e["sample"]) == i for i,e in enumerate(empty, 1)), "pair blanks")
    summary.update(four_cpu_change=sum(r["four_cpu_change"] for r in result),
                   outer_cpu_change=sum(r["outer_start_cpu"] != r["outer_stop_cpu"] for r in result),
                   outer_median_us=median(r["outer_us"] for r in result),
                   empty_median_us=median(float(e["outer_us"]) for e in empty),
                   empty_p95_us=distribution(float(e["outer_us"]) for e in empty)["p95"],
                   empty_cpu_change=sum(e["cpu"] != e["end_cpu"] for e in empty))
    return result, summary


def report(raw, audit, out, name):
    require((audit/"windows.csv").is_file() and (audit/"empty.csv").is_file(),
            "observer comparison requires dispatch windows and empty pairs")
    machine = read(raw/"machine-after.json")
    bounds = read_table(audit/"windows.csv")
    empty = read_table(audit/"empty.csv")
    runs = {r["key"]: r for r in read_table(audit/"runs.csv")}
    require(len(bounds) == 32*480 and len(empty) == 32*128 and len(runs) == 64, "observer coverage")

    def steps(label):
        dest = raw/label/name
        rows = perf_placement.join(read_table(dest/"Saved/scale-steps.csv"),
                                   read_table(dest/"Saved/scale-cores.csv"), machine)
        run = read(dest/"run.json")
        data = list(rows)
        hz = machine["frequency"]
        require(run["launch"] <= data[0]["begin_ticks"]/hz and
                (data[-1]["begin_ticks"]+data[-1]["duration_ticks"])/hz <= run["exit"], "pair clock")
        return data

    pairs, summary = [], []
    for i in range(32):
        key = f"{i:02d}"
        rows, record = pair(key, steps(key+"-control"), steps(key+"-probe"),
                            bounds[480*i:480*(i+1)], empty[128*i:128*(i+1)], runs)
        pairs.extend(rows)
        summary.append(record)
    write_table(out/"paired.csv", pairs)
    write_table(out/"exposure.csv", summary)

