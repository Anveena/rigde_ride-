"""Recheck G2814 support queries on both sides of a UE update boundary."""
import argparse
from collections import defaultdict
from pathlib import Path
from statistics import median
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import perf_phase as phase
from perf_archive import sha
from perf_judge import verdict
from perf_matrix import cpu
from perf_rules import read, save
from test_world_baseline import read_table, require, write_table

LABELS = ("Base", "Axes", "Count", "Duplicate", "Mask", "AxesCount", "Combined")
# Each position has two observations of the same step, in successive four-step groups.
SLOTS = 8
FRAMES = 120 * len(LABELS)
PROBES = (
    "228e89d7c0e8db893ecb55e60d04cee68960823b3d86bb7f16921864ee00bb46",
    "f59b761e40b801f0c83a965be8b31ffcbde529679cc8d2a9aec3679f06ef70e0",
)
MANIFEST = "45a950f853f8dec7d57315b3d79438a76415444cd13aa7d9f4d92ee7ebb36f9d"


def position(index, reverse):
    update, offset = divmod(index, SLOTS)
    group, which = divmod(update, len(LABELS))
    if reverse:
        group, which = 119-group, len(LABELS)-1-which
    return update, group, (group+which) % len(LABELS), offset+1, (group*4+offset) % 480+1


def verify(rows, timed, machine, end, reverse):
    require(len(rows) == FRAMES*SLOTS and len(timed) == 480, "query coverage")
    hz = machine["frequency"]
    last = timed[-1]["begin_ticks"] + timed[-1]["duration_ticks"]
    frame = int(rows[0]["frame"])
    require(frame > 0, "frame origin")
    counts = {}
    for i,r in enumerate(rows):
        a = {k:int(v) for k,v in r.items()}
        update, group, trial, slot, step = position(i, reverse)
        require((a["pass"], a["group"], a["variant"], a["slot"], a["step"]) ==
                (update, group, trial, slot, step) and a["frame"] == frame+update, "trial order")
        require(all(0 <= a[k] < len(machine["processors"]) for k in ("cpu","end_cpu")), "CPU")
        require(0 < a["cycles"] < 2**63 and a["ticks"] > 0 and
                last <= a["begin"] < a["begin"]+a["ticks"] <= end*hz, "query clock")
        gap = a["begin"]-last
        last = a["begin"]+a["ticks"]
        b = timed[step-1]
        work = tuple(a[k] for k in ("calls","candidates","triangles","hits","misses"))
        require(counts.setdefault(step, work) == work, "changed query workload")
        # Sweeps and volumes can also contribute to the full step counters.
        require(a["calls"] == int(b["support"]) == a["hits"]+a["misses"] and
                all(a[k] == int(b[k]) >= 0 for k in ("hits","misses")) and
                all(0 <= a[k] <= int(b[k]) for k in ("triangles","candidates")), "support counts")
        yield dict(**a, label=LABELS[trial], us=a["ticks"]*1e6/hz, gap_us=gap*1e6/hz,
                   workload=phase.workload(b))
    require(len(counts) == 480 and sum(t[0] for t in counts.values()) == 111233 and
            sum(t[0] for s,t in counts.items() if s > 120) == 89640, "call totals")


def paired(rows):
    # Pair by actual step, not by the order the two updates happened to run in.
    lookup = {(a["label"],a["step"],a["slot"]):a for a in rows}
    require(len(lookup) == len(rows) == FRAMES*SLOTS, "pair coverage")
    for a in rows:
        if a["slot"] > 4:
            continue
        b = lookup[a["label"],a["step"],a["slot"]+4]
        yield dict(label=a["label"], step=a["step"], slot=a["slot"], workload=a["workload"],
                   frame=a["frame"], prior_frame=b["frame"], gap_us=a["gap_us"], prior_gap_us=b["gap_us"],
                   us=a["us"], prior_us=b["us"], delta_us=a["us"]-b["us"],
                   cycles=a["cycles"], prior_cycles=b["cycles"], delta_cycles=a["cycles"]-b["cycles"],
                   same_cpu=int(a["cpu"] == a["end_cpu"] == b["cpu"] == b["end_cpu"]))


def summarize(pairs):
    groups = defaultdict(list)
    for a in pairs:
        if a["step"] <= 120:
            continue
        for kind in ("all",a["workload"]):
            groups[a["view"],kind,a["slot"],a["label"]].append(a)
    for (view,kind,slot,label),g in sorted(groups.items()):
        base = groups[view,kind,slot,"Base"]
        require([(a["rep"],a["step"]) for a in g] == [(a["rep"],a["step"]) for a in base], "baseline alignment")
        def change(key, rep=None):
            def total(part):
                return sum(a[key] for a in part if rep is None or a["rep"] == rep)
            return round((total(g)/total(base)-1)*100, 3)
        yield dict(view=view, workload=kind, slot=slot, label=label, pairs=len(g),
                   slower=sum(a["delta_us"] > 0 for a in g),
                   **{k:median(a[k] for a in g) for k in ("us","prior_us","gap_us","prior_gap_us","delta_us","delta_cycles")},
                   cycles_pct=change("cycles"), prior_cycles_pct=change("prior_cycles"),
                   **{f"rep{i}_pct":change("cycles",i) for i in range(4)})


def validate_batch(raw, repeat, reverse):
    info = read(raw/"source-BuildInfo.json")
    meta = read(raw/"probe.json")
    machine = read(raw/"machine.json")
    require(info == read(raw/"after-BuildInfo.json") == read(repeat/"before-BuildInfo.json") ==
            read(repeat/"after-BuildInfo.json") and machine == read(raw/"after.json"), "environment drift")
    exe = phase.dispatch.EXE
    require(meta["original"] == info["Files"][exe] and meta["original"].lower() == phase.ORIGINAL
            and meta["changed"] == [exe] and meta["probe"] == PROBES[reverse], "program identity")
    for key,items,root in (("instrumented_cpp",("ContactScene.cpp","WorldScaleTests.cpp"),raw),
                           ("instrumentation",("QueryScene.h","QueryWorld.h"),raw),
                           ("instrumentation",("align.inl","after.inl","query.py"),raw.parent)):
        for f in items:
            require(sha(root/f) == meta[key][f], f)
    require(read(raw/"variants.json") == ["&FContactScene::Trial"+("Base" if k=="Duplicate" else k)
                                         for k in LABELS], "variant names")
    return machine


def audit(root, repeat, out):
    manifest = root/"boundary.json"
    require(sha(manifest) == MANIFEST, "archive index")
    trials, pairs, runs, flags = [], [], [], set()
    last = 0
    for reverse, path in enumerate((root,root/"Reverse")):
        raw = path/"Run"
        machine = validate_batch(raw,repeat,reverse)
        for rep in range(4):
            views = ("low1","low2")
            for view in (views[::-1] if (rep+reverse)%2 else views):
                name,spec = phase.dense_case(view)
                folder = raw/f"{rep}-{view}"
                dest = folder/name
                base = repeat/name
                run = read(dest/"run.json")
                launch = read(folder/"start.json")
                require(launch["probe"] == PROBES[reverse] and last < launch["qpc"] <= run["launch"] < run["exit"]
                        and not cpu(dest)["missing"], "launch sequence or counters")
                last = run["exit"]
                for seat in (1,2):
                    f = f"input-{seat}.csv"
                    require((folder/f).read_bytes() == (repeat/f).read_bytes(), "input drift")
                phase.check_arguments((dest/"command.txt").read_text(encoding="utf-8-sig"),
                                      (base/"command.txt").read_text(encoding="utf-8-sig"), folder, repeat)
                # Live capture uses the standard four steps, without dispatch instrumentation.
                row, timed, _ = phase.validate_run(dest,spec,"C",machine,phase.stress.verify_row(base,spec)[0],
                                                  phase.stress.check_display(base,view),
                                                  read_table(base/"Saved/scale-steps.csv"))
                issue = phase.stress.flags(row)
                flags.update(issue)
                key = dict(direction="reverse" if reverse else "forward",rep=rep,view=view)
                runs.append(dict(**key, p95_us=row["p95_us"], peak_us=row["maximum_us"],
                                 budget_us=row["budget_us"], over=int("over_budget" in issue),
                                 states=row["states_sha"], queries=row["queries_sha"]))
                data = read_table(dest/"Saved/aligned.csv")
                part = list(verify(data,timed,machine,last,reverse))
                trials.extend(dict(**key, **r) for r in part)
                pairs.extend(dict(**key, **r) for r in paired(part))
    for file,digest in read(manifest).items():
        require(sha(root/file) == digest, "archive mismatch "+file)
    summaries = []
    for direction in ("forward","reverse"):
        summaries.extend(dict(direction=direction, **s)
                         for s in summarize([r for r in pairs if r["direction"] == direction]))
    result = dict(**verdict(flags), diagnostic_only=True, launches=len(runs), steps=len(trials),
                  pairs=len(pairs), queries=sum(a["calls"] for a in trials))
    out.mkdir(parents=True)
    for stem, rows in (("runs",runs),("trials",trials),("pairs",pairs),("summary",summaries)):
        write_table(out/(stem+".csv"),rows)
    save(out/"result.json",result)
    print(result)
    return result["code"]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("root","repeat","out"):
        parser.add_argument(name,type=lambda p: Path(p).resolve())
    args = parser.parse_args()
    sys.exit(audit(args.root,args.repeat,args.out))
