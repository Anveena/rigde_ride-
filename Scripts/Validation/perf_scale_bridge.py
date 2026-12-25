"""P00-G28. Rejudge five untouched scale batches and preserve both strict and projected results."""
import argparse
from collections import Counter
from hashlib import sha256
import math
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from perf_matrix import cpu, G11
from perf_judge import verdict
from perf_rules import read, save
from perf_stress import check_display, flags, matrix, verify_row
from report_capacity_scale import check_inputs
from test_world_baseline import ROOT, INPUT, digest, read_table, require, wire, world_objects, write_table
from test_world_scale import LEVELS, CASES, fixture

G13 = G11.parents[2]/"Performance/G13/Stress01"
G15 = G11.parents[1]/"G15"
BATCHES = ("Base", "Historical", "Legacy", "Candidate", "Repeat")
PAIRS = (("Base","Historical"), ("Base","Legacy"), ("Historical","Legacy"),
         ("Base","Candidate"), ("Historical","Candidate"), ("Legacy","Candidate"), ("Candidate","Repeat"))
ARCHIVES = {"G13Base":(G13/"Base","Base"), "G13Candidate":(G13/"Candidate","Historical"),
            "G14":(G15/"Base01","Legacy"), "G15Old":(G15/"G1502QA/LegacyScale","Legacy"),
            "G15New":(G15/"G1502QA/Scale","Candidate")}
RAW = "Saved/Reports/Tests/WorldData"
SOURCE = "Source/RidgeRide/Tests/World/WorldScaleTests.cpp"
PLACEMENT_SOURCE = "449bb0d0d1d453ec3747b397b2742249b54f4901c13ece5976f486a0599f0419"
PRE_PLACEMENT = "984f9b75429d9d599cea2bdde69a1d8dbaee6a4ddd9b08d56c8ef9a492348552"


def without_placement(src):
    # Exact file and offsets, not patterns that can swallow arbitrary code.
    # Remove only storage, the two untimed endpoint samples and the final CSV export.
    require(digest(src) == PLACEMENT_SOURCE, "unreviewed scale source")
    lines = src.splitlines(True)
    original = b"".join(lines[:32]+lines[35:84]+lines[85:93]+lines[94:124]+lines[132:])
    require(digest(original) == PRE_PLACEMENT, "scale source before placement")
    return original


def input_proof(root, out, batches):
    # G15's projection validates the stable keys, then recomputes every block and manifest CRC.
    proof = read_table(root/"Projection/projection.csv")
    require(proof == read_table(G15/"Projection/projection.csv"), "G15 projection changed")
    check_inputs(read_table(G11/"Candidate/fixtures.csv"), proof, True)
    for path, tag in ARCHIVES.values():
        check_inputs(read_table(path/"fixtures.csv"), proof, tag != "Candidate")
    def source_hash(path):
        return next(r["sha256"] for r in read_table(path/"sources.csv") if Path(r["path"]) == Path(SOURCE))
    src = (ROOT/SOURCE).read_bytes()
    original = without_placement(src)
    addition = b"                Sim.SetIdentity({101u + I, 201u + I, 1u + I, 1});"
    require(original.splitlines().count(addition) == 1, "identity assignment")
    prior = digest(b"".join(line for line in original.splitlines(True) if line.rstrip(b"\r\n") != addition))
    require(prior == source_hash(G11/"Candidate") == source_hash(G11/"Base"), "scale input/timing source changed")
    anchor = read(G11/"Candidate/before-BuildInfo.json")
    physics = "RidgeRide/Maps/Physics.pb"
    builds = {"Base":read(G11/"Base/before-BuildInfo.json"), "Historical":anchor}
    candidate = read(root/"Candidate/before-BuildInfo.json")
    # Replays of archived batches must match the complete pre-instrumentation
    # source. A current batch must include endpoint evidence for every launch.
    recorded = source_hash(batches["Candidate"])
    require(recorded in (digest(src), digest(original)), "unknown scale source")
    inputs = []
    for tag in BATCHES:
        path = batches[tag]
        info = read(path/"before-BuildInfo.json")
        require(info == builds.get(tag, candidate) == read(path/"after-BuildInfo.json"), f"{tag} build")
        require(info["Files"][physics] == anchor["Files"][physics], f"{tag} physics")
        before = read_table(path/"before-files.csv")
        require(before == read_table(path/"after-files.csv") and
                {r["path"]:r["sha256"] for r in before} == info["Files"], f"{tag} inventory")
        fixtures = read_table(path/"fixtures.csv")
        legacy = tag in BATCHES[:3]
        check_inputs(fixtures, proof, legacy)
        if not legacy or tag == "Legacy":
            require(source_hash(path) == recorded, f"{tag} scale source")
            for name, _ in matrix():
                file = path/name/"Saved/scale-cores.csv"
                require(file.exists() == (recorded == PLACEMENT_SOURCE), f"{tag} {name} placement evidence")
        for seat in (1,2):
            f = f"input-{seat}.csv"
            require((path/f).read_text("ascii") == INPUT and
                    (path/f).read_bytes() == (G11/"Candidate"/f).read_bytes(), f"{tag} {f}")
        inputs.append(dict(batch=tag, version=info["Version"], physics=info["Files"][physics],
                           format="legacy" if legacy else "identity", scale_source=prior if tag in builds else recorded,
                           fixtures=len(fixtures), input_sha=digest((path/"input-1.csv").read_bytes())))
    write_table(out/"inputs.csv", inputs)


def contact_parts():
    # Bind the derived keys to a frozen payload, independently of any measured process.
    (old,) = (ROOT/".user").glob("0027_*")
    maps = old/"RidgeRide/Maps"
    descriptor = fixture(maps,1000,"uniform",legacy=False)
    frozen = read_table(G15/"Projection/projection.csv")
    require(digest(descriptor["CollisionLab.objects.pb"]) == next(r["sha256"] for r in frozen
            if (r["file"],r["case"],r["n"]) == ("CollisionLab.objects.pb","uniform","1000")), "templates")
    directory = wire.pb.ObjectDirectory.FromString(descriptor["CollisionLab.objects.pb"])
    parts = {}
    for definition in directory.definitions:
        part, = definition.parts
        require(part.part_id == wire.part_key(part) and part.stable_id == world_objects.stable_id(part.part_id),
                "part key")
        parts[definition.id] = (part.part_id, part.stable_id, part.material_id)
    return parts


def verify_mapping(mapping):
    # Instance order and template selection are shared by every prefix for a given case.
    # Read back the shortest frozen prefix covering all observed hits in each layout.
    (old,) = (ROOT/".user").glob("0027_*")
    size = min(n for n in LEVELS.values() if n > max(mapping))
    frozen = read_table(G15/"Projection/projection.csv")
    for case in CASES:
        files = fixture(old/"RidgeRide/Maps",size,case,legacy=False)
        require({k:digest(v) for k,v in files.items()} ==
                {r["file"]:r["sha256"] for r in frozen if (r["case"],int(r["n"])) == (case,size)}, case)
        directory = wire.pb.ObjectDirectory.FromString(files["CollisionLab.objects.pb"])
        parts = {d.id:d.parts[0] for d in directory.definitions}
        stream = files["CollisionLab.instances.pb"]
        i = 0
        for block in directory.blocks:
            chunk = wire.pb.InstanceChunk.FromString(stream[block.offset:block.offset+block.length])
            for item in chunk.items:
                if i in mapping:
                    row = mapping[i]
                    part = parts[item.definition_id]
                    require((item.id,item.stable_id,part.stable_id,part.material_id) ==
                            (row["instance"],row["instance_id"],row["part_id"],row["material"]),
                            f"{case} stable mapping {i}")
                i += 1
        require(i == size,"mapping coverage")
    return size


def contacts(dest, n, parts, mapping):
    # Historical binaries only emit local slots. Derive keys from the verified placement order.
    if n <= 10000:
        native = (dest/RAW/"native.txt").read_text("utf8")
        labels = re.findall(r"^item_(\d+) B (\d+) \d+ (\w+) ", native, re.MULTILINE)
        require(len(labels) == n and len({a for a,_,_ in labels}) == n and
                all(a == b and int(a) < n and mat == parts["slab" if int(a)%10 == 0 else "meadow"][2].lower()
                    for a,b,mat in labels), f"{dest.name} native slot mapping")
    else:
        a,b,crc = (dest/RAW/"scale-native.csv").read_text("ascii").strip().split(",")
        require(int(a) == int(b) == n and len(crc) == 8, f"{dest.name} native CRC")
    trace = sha256()
    for row in read_table(dest/"Saved/scale-states.csv"):
        body = int(row["body"])
        require(-1 <= body < n, f"{dest.name} slot")
        if body not in mapping:
            name = f"Item_{body}"
            part, key, material = parts["slab" if body%10 == 0 else "meadow"]
            mapping[body] = dict(slot=body, instance=name, instance_id=world_objects.stable_id(name),
                                 part=part, part_id=key, material=material)
        hit = mapping[body]
        trace.update(f"{row['step']},{row['seat']},{hit['instance_id']},{hit['part_id']},{hit['material']}\n".encode())
    return trace.hexdigest()


def changes(a,b):
    for x,y in zip(a,b,strict=True):
        require(x.keys() == y.keys(), "trace schema")
        fields = [k for k in x if k != "us" and x[k] != y[k]]
        if fields:
            yield dict(step=x["step"], seat=x.get("seat",""), fields=" ".join(fields),
                       before=" ".join(x[k] for k in fields), after=" ".join(y[k] for k in fields))


def controls():
    sample = dict(step="1", us="0", hits="0", misses="2", realloc="0")
    require(not list(changes([sample],[dict(sample,us="4")])), "timing exclusion")
    for key in ("hits","misses","realloc","body","x"):
        row, = changes([{**sample,key:"0"}],[{**sample,key:"1"}])
        require(row["fields"] == key, key)
    require(flags(dict(p95_us=100,budget_us=100,allocations=0,parses=0,mesh_loads=0)) == set(), "boundary")
    require(flags(dict(p95_us=100.01,budget_us=100,allocations=1,parses=0,mesh_loads=0)) ==
            {"over_budget","functional"}, "negative budget/allocation")
    return ["timing-only", "hits", "misses", "realloc", "body", "x", "budget", "allocation"]


def command(dest):
    # Ignore only the temporary install and report paths.
    text = (dest/"command.txt").read_text("utf8").replace(str(dest.parent), "<batch>")
    require("RidgeRide.exe " in text and "<batch>" in text, f"{dest.name} command")
    return text.split("RidgeRide.exe ",1)[1]


def inspect(dest, spec, recorded, parts, mapping):
    n, case, group, mode = spec
    require(command(dest) == command(G11/"Candidate"/dest.name), "command changed")
    log = (dest/"game.log").read_text(encoding="utf-8-sig")
    require(not re.search(r"Fatal error:|Ensure condition failed|LogTemp: Error:|Result=\{Fail|"
                          r"Failed to compile Material|missing usage flag Nanite|Failed to find package", log), "log")
    row, tails, _ = verify_row(dest, spec)
    require(all(str(v) == recorded[k] for k,v in row.items()), "raw and runs.csv differ")
    issues = flags(row)
    chunks = read_table(dest/RAW/"blocks.csv")
    require(all(int(c["count"]) == min(256, n-256*i) for i,c in enumerate(chunks)), "chunk counts")
    row["stable_sha"] = contacts(dest, n, parts, mapping)
    row["over"] = int("over_budget" in issues)
    for tail in tails:
        if tail["metric"] in ("us","frame_ms"):
            for k in ("p95","p99","maximum"):
                row[tail["metric"]+"_"+k] = tail[k]
    for k in ("p95","p99","maximum"):
        row.setdefault("frame_ms_"+k, "")
    for kind in ("scale", "live"):
        path = "Saved/scale-steps.csv" if kind == "scale" else RAW+"/steps.csv"
        steps = read_table(dest/path)[:480] if kind == "scale" or mode != "null" else []
        hit, miss = ("hits","misses") if kind == "scale" else ("cache_hits","cache_misses")
        if steps:
            require(len(steps) == 480 and all(int(s["step"]) == i+1 and
                    int(s[hit])+int(s[miss]) == int(s["support"]) for i,s in enumerate(steps)), "cache or step")
        for phase, window in (("warmup",steps[:120]), ("hot",steps[120:])):
            for k in ("malloc","realloc","free","support","candidates","triangles",hit,miss):
                row[f"{kind}_{phase}_{k}"] = sum(int(s[k]) for s in window) if window else ""
    view = None
    if mode != "null":
        count, (states, events, counters) = check_display(dest,mode)
        dist = sorted(set(re.findall(r"ScaleDistance (\w+) start_cm=(\d+) end_cm=(\d+)",log)))
        require(len(dist) == 2, "distances")
        run = read(dest/"run.json")
        start,end = (2**(math.frexp(run[k])[1]-1) for k in ("launch","exit"))
        if start != end:
            issues.add("pending")
        view = dict(views=count, states=states, events=events, counters=counters, distances=str(dist),
                    start=start,end=end,screenshot=digest((dest/"Saved/Scale.png").read_bytes()))
    return row, view, issues


def audit(root, out, repeats=()):
    batches = {tag:root/tag for tag in BATCHES}
    for tag, raw in repeats:
        require(tag in batches and batches[tag] == root/tag, "unknown or repeated batch")
        original = root/tag/"runs.csv"
        require(not original.is_file() or len(read_table(original)) < 105, "original batch complete")
        path = Path(raw).resolve()
        require(path != root/tag and len(read_table(path/"runs.csv")) == 105, "need a complete new batch")
        batches[tag] = path
    save(out/"sources.json", dict(original=str(root), batches={k:str(v) for k,v in batches.items()}))
    proof = controls()
    save(out/"controls.json", proof)
    inputs_ok = True
    issues, errors = set(), []
    try:
        input_proof(root,out,batches)
    except (OSError, ValueError, KeyError, StopIteration) as exc:
        code = "missing" if isinstance(exc,OSError) else "functional"
        errors.append(["inputs", repr(exc)])
        issues.update((code,"pending"))
        inputs_ok = False
    mapping = {-1:dict(slot=-1,instance="",instance_id=0,part="",part_id=0,material="")}
    parts = contact_parts()
    data, views, usage = {}, {}, []
    results = {}
    for tag in BATCHES:
        path = batches[tag]
        own = set()
        try:
            table = read_table(path/"runs.csv")
            require(len(table) == 105, "105 rows")
        except (OSError,ValueError) as exc:
            errors.append([tag, repr(exc)])
            own.add("missing")
            table = read_table(path/"runs.csv") if (path/"runs.csv").is_file() else []
        fixed, rendered = {}, {}
        for i, (name, spec) in enumerate(matrix()):
            dest = path/name
            usage.append(dict(batch=tag,run=name,**cpu(dest)))
            try:
                row, view, flags_here = inspect(dest, spec, table[i], parts, mapping)
                own.update(flags_here)
                data[tag,name] = dict(batch=tag, run=name, **row)
                same = tuple(row[k] for k in ("states_sha","stable_sha","native_sha","queries_sha"))
                require(same == fixed.setdefault(spec[:3],same), "mode drift")
                if view:
                    views[tag,name] = dict(batch=tag,run=name,**view)
                    key = (*spec[:2], view["views"])
                    live = tuple(view[k] for k in ("states","events","counters"))
                    anchor, ref = rendered.setdefault(key,(name,live))
                    require(ref == live, "live mode drift vs "+anchor)
            except Exception as exc:
                own.add("missing" if isinstance(exc,(OSError,IndexError,KeyError)) else "functional")
                errors.append([tag,name,repr(exc)])
        rows = [v for (batch,_),v in data.items() if batch == tag]
        count = sum(batch == tag for batch,_ in views)
        if len(rows) != 105 or count != 84 or len(fixed) != 21 or len(rendered) != 30:
            own.add("missing")
        results[tag] = dict(**verdict(own), runs=len(rows), displays=count,
            over=sum(r["over"] for r in rows), max_p95_us=max((r["p95_us"] for r in rows),default=None),
            hot_allocations=sum(r["allocations"] for r in rows), contacts=sum(r["contacts"] for r in rows),
            seat_steps=sum(480*r["seats"] for r in rows))
        issues.update(own)
        print(tag, results[tag], flush=True)

    tables = {"cpu":usage, "observations":list(data.values()), "display":list(views.values()),
              "derived-keys":[mapping[k] for k in sorted(mapping)]}
    verified = 0
    try:
        verified = verify_mapping(mapping)
    except (OSError,ValueError,KeyError,StopIteration) as exc:
        errors.append(["stable mapping",repr(exc)])
        inputs_ok = False
        issues.update(("functional","pending"))
    comparisons, archive, diffs, deltas, pairs = [], [], [], [], {}
    for label,(source,tag) in ARCHIVES.items():
        old = read_table(source/"runs.csv")
        require(len(old) == 105, "archive "+label)
        for (name,_),prior in zip(matrix(),old,strict=True):
            new = data.get((tag,name))
            if not new:
                continue
            keys = ("case","instances","group","mode","iteration","states_sha","native_sha","queries_sha",
                    "contacts","blocks","quality","nanite")
            fields = [k for k in keys if str(new[k]) != prior[k]]
            archive.append(dict(source=label,batch=tag,run=name,differences=" ".join(fields),
                                raw=str(source/name),prior_us=prior["p95_us"],current_us=new["p95_us"]))
            if fields:
                issues.add("functional")

    for a,b in PAIRS:
        pair = f"{a}-{b}"
        own = set() if inputs_ok else {"pending"}
        rows = []
        offset = len(diffs)
        for name, spec in matrix():
            left,right = (data.get((tag,name)) for tag in (a,b))
            if not left or not right:
                own.add("missing")
                continue
            checked = ("states_sha","stable_sha","queries_sha","native_sha","blocks","contacts","quality",
                       "nanite","actors","visuals","models","switches","width","height")
            same = {k:left[k] == right[k] for k in checked}
            metrics = ("read_ms","parse_ms","reference_ms","convert_ms","index_ms","mesh_ms","create_ms",
                       "ready_ms","first_draw_ms","us_p95","us_p99","us_maximum","frame_ms_p95","frame_ms_p99",
                       "frame_ms_maximum","peak_bytes","end_bytes","max_block_us","blocks")
            deltas.append(dict(pair=pair,run=name,**{
                k:float(right[k])-float(left[k]) if right[k] != "" and left[k] != "" else ""
                for k in left if k in metrics or k.startswith(("scale_","live_"))}))
            view = {}
            if spec[-1] != "null":
                x,y = (views.get((tag,name)) for tag in (a,b))
                if not x or not y:
                    own.add("missing")
                else:
                    view = {k:x[k] == y[k] for k in ("views","states","events","counters","distances")}
            mismatch = " ".join(k for k,v in view.items() if not v)
            if mismatch or not all(same.values()):
                own.add("functional")
            rows.append(dict(pair=pair,run=name,**same,seat_steps=480*left["seats"],
                             display=mismatch or ("matched" if view else "missing" if spec[-1]!="null" else "null")))
            for kind, ok, rel, end in (
                    ("scale",same["queries_sha"],"Saved/scale-steps.csv",480),
                    ("seat",same["states_sha"],"Saved/scale-states.csv",480*left["seats"]),
                    ("live",view.get("counters",True),RAW+"/steps.csv",480),
                    ("local",view.get("states",True),RAW+"/states.csv",480*view_count(spec[-1]))):
                if not ok:
                    traces = (read_table(batches[tag]/name/rel)[:end] for tag in (a,b))
                    diffs.extend(dict(pair=pair,run=name,kind=kind,**r) for r in changes(*traces))
        comparisons.extend(rows)
        types = Counter(r["kind"] for r in diffs[offset:])
        pairs[pair] = dict(**verdict(own), runs=len(rows), differences=dict(types),
            strict_counters=sum(not r["queries_sha"] for r in rows), native=sum(not r["native_sha"] for r in rows),
            stable=sum(not r["stable_sha"] for r in rows), display=sum(r["display"] not in ("null","matched") for r in rows),
            equal_seat_steps=sum(r["seat_steps"] for r in rows if r["states_sha"]))
        issues.update(own)
        print(pair,pairs[pair],flush=True)
    changes_g11 = [{k:r[k] for k in ("run","step","fields","before","after")} for r in diffs
                   if r["pair"] == "Base-Historical" and r["kind"] == "scale"]
    expected = [{k:v for k,v in r.items() if k!="support"} for r in read_table(G11/"scale-changes.csv")]
    reproduced = changes_g11 == expected and len(expected)==200 and len({r["run"] for r in expected})==30
    if not reproduced:
        issues.add("functional")
    tables.update(pairs=comparisons,archive=archive,differences=diffs,deltas=deltas)
    for key, rows in tables.items():
        if rows:
            write_table(out/(key+".csv"),rows)
    return dict(**verdict(issues),inputs_ok=inputs_ok,verified_prefix=verified,
                history_reproduced=reproduced,batches=results,pairs=pairs,
                archive_differences=sum(bool(r["differences"]) for r in archive),errors=errors,
                cpu_missing=sum(r["missing"] for r in usage))


def view_count(mode):
    return 2 if mode in ("split","low2") else 1


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("raw",type=Path)
    parser.add_argument("out",type=Path)
    parser.add_argument("--repeat", nargs=2, action="append", default=[], metavar=("TAG","PATH"),
                        help="Independent full rerun of an incomplete batch only. Keep the original audit.")
    args = parser.parse_args()
    args.out.mkdir(parents=True)
    try:
        result = audit(args.raw.resolve(),args.out,args.repeat)
    except Exception:
        import traceback
        result = dict(**verdict(["tool_error"]), error=traceback.format_exc())
    save(args.out/"result.json",result)
    print(result)
    raise SystemExit(result["code"])
