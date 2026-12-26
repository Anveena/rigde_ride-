"""UE 5.9 diagnostic only. Read post-cull ISM draws by cascade and test static CSM caching."""
import argparse
import json
from pathlib import Path
import re
import shutil
import struct
import sys
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parent))
import perf_display as display
import perf_display_passes as passes
from test_world_baseline import ROOT, read_table, require, write_table, distribution

FRAMES = (170, 340)
# Index counts for the two single-section LODs of the dense fixture's one non-Nanite ISM.
INDICES = (3564, 1188)
INSTANCES = 9000
SPLITS = ("split0", "split1", "split2", "split3")
VARIANTS = ("ShadowLive", "ShadowCache", "BatchedLive", "BatchedCache")
CACHE = "r.Shadow.CSMCaching"


def commands(root, cache, dump):
    if not dump:
        return ["-csvExecCmds=15:r.Shadow.CSMCaching 1"] if cache else []
    # Deferred RDG buffers have placeholder sizes when DumpGPU schedules readback.
    # Separate command builds only for the two structural captures.
    require(not re.search(r'[\s,"]', root.as_posix()), "DumpGPU needs an unambiguous output path")
    settings = ["r.InstanceCulling.AllowBatchedBuildRenderingCommands 0", "r.DumpGPU.Explore 0",
                "r.DumpGPU.Upload 0", "r.DumpGPU.Texture 0", "r.DumpGPU.Screenshot 0", "r.DumpGPU.Profile 0",
                "r.DumpGPU.ConsoleVariables 0", "r.DumpGPU.Test.PrettifyResourceFileNames 1",
                "r.DumpGPU.PassParameters 0", f"{CACHE} {int(cache)}", "r.Shadow.CSMShadowDepthReuse",
                "r.EarlyZPassOnlyMaterialMasking", "r.CullInstances", "r.Shadow.Virtual.Enable", "r.ShadowQuality"]
    schedule = ["15:"+s for s in settings]
    schedule += [f"{i}:DumpGPU -path={root.as_posix()}/F{i} -unified_filter=*@InstanceCulling.*" for i in FRAMES]
    return ["-csvExecCmds="+",".join(schedule)]


def graph(path):
    # UE writes consecutive JSON objects without a surrounding array.
    text = path.read_text(encoding="utf-8-sig")
    decoder = json.JSONDecoder()
    offset = 0
    while offset < len(text):
        if text[offset].isspace():
            offset += 1
            continue
        entry, offset = decoder.raw_decode(text, offset)
        yield entry


def decode(args, offsets, ids):
    # FRHIDrawIndexedIndirectParameters, one uint32 offset per command.
    require(len(args) == 5*len(offsets) and len(ids) % 4 == len(offsets) % 4 == 0, "buffer length")
    positions = struct.unpack(f"<{len(offsets)//4}I", offsets)
    result = {}
    for i, (indices, count, first, base, start) in enumerate(struct.iter_unpack("<IIIiI", args)):
        if indices not in INDICES:
            continue
        lod = INDICES.index(indices)
        require(lod not in result and not (first or base or start), "ambiguous mesh section")
        end = positions[i+1] if i+1 < len(positions) else len(ids)//4
        require(end-positions[i] == INSTANCES and count <= INSTANCES and end <= len(ids)//4, "instance range")
        packed = struct.unpack_from(f"<{count}I", ids, 4*positions[i])
        # SceneDefinitions.h and SceneData.ush reserve the top byte for flags/view.
        require(all(x >> 28 == 0 for x in packed), "unexpected view")
        selected = {x & 0xffffff for x in packed}
        require(len(selected) == count, "repeated instance in one command")
        result[lod] = selected
    require(not result or set(result) == {0,1}, "missing LOD command")
    near, far = result.get(0, set()), result.get(1, set())
    require(not near & far and len(near)+len(far) <= INSTANCES, "overlapping LODs")
    return near, far


def inspect_frame(path, frame):
    require((path/"Base/Status.txt").read_text().strip() == "ok", "unfinished RDG capture")
    writers, views, copies = {}, {}, set()
    events = {"DepthPassParallel":"depth", "BasePassParallel":"base", "ShadowDepthPassParallel":"shadow"}
    for p in graph(path/"Base/Passes.json"):
        for res in p["OutputResources"]:
            writers[res] = p["Pointer"]
        name = p["EventName"]
        if name not in events and name not in ("ScrollingCachedWholeSceneDirectionalShadowMap", "CopyCachedShadowMap"):
            continue
        scopes = p["ParentEventScopes"]
        require(any(s.startswith(f"Frame {frame} ") for s in scopes), "wrong frame")
        view = events.get(name)
        if view in ("shadow", None):
            match = re.fullmatch(r"WholeScene (split[0-3]) 2040x2040", scopes[0])
            require(match, "unexpected cascade")
            if view is None:
                copies.add(match[1])
                continue
            view = match[1]
        require(view not in views, "duplicate view")

        def buffer(key, uploaded=False):
            prefix = "InstanceCulling."+key+"."
            resources = {r for r in p["InputResources"] if r.startswith(prefix)}
            require(len(resources) == 1, "ambiguous "+key)
            resource, = resources
            require(re.fullmatch(re.escape(prefix)+r"[0-9a-f]{20}", resource), "resource id")
            version = "0"*20 if uploaded else writers.get(resource, "")
            require(re.fullmatch(r"[0-9a-f]{20}", version), "missing producer")
            return (path/"Resources"/f"{resource}.v{version}.bin").read_bytes()

        views[view] = decode(buffer("DrawIndirectArgsBuffer"), buffer("InstanceIdOffsetBuffer", True),
                             buffer("InstanceIdsBuffer"))
    require(set(views) == {"depth", "base", *SPLITS}, "incomplete views")
    require(views["depth"] == views["base"] and any(views["depth"]), "unmatched main visibility")
    return views, copies


def summarize(views, copies, case, frame, step):
    rows, seen = [], set()
    for view in ("depth", "base", *SPLITS):
        near, far = views[view]
        visible = near | far
        shadow = view in SPLITS
        rows.append(dict(case=case, frame=frame, step=step, view=view, cached=int(view in copies),
                         lod0=len(near), lod1=len(far), instances=len(visible),
                         triangles=sum(len(s)*(n//3) for s,n in zip((near,far), INDICES)),
                         earlier_splits=len(visible & seen) if shadow else "",
                         outside_main=len(visible - set.union(*views["base"])) if shadow else ""))
        if shadow:
            seen.update(visible)
    return rows


def audit(pkg, roots, output, split=False):
    seats = 2 if split else 1
    variants = VARIANTS[2:] if split else VARIANTS
    manifest = display.read(pkg/"BuildInfo.json")
    with TemporaryDirectory(dir=ROOT/"Saved/Temp/Tests") as temp:
        stage = Path(temp)/"Maps"
        shutil.copytree(pkg/"RidgeRide/Maps", stage)
        files, _ = display.base.fixture("dense", stage, Path(temp))
        for key, data in files.items():
            (stage/key).write_bytes(data)
        payload = display.isolate(stage, "Complete")
        catalog = (stage/display.wire.CATALOG).read_bytes()
    totals, draws, changes, mismatches = [], [], [], []
    for case, root in zip(variants, roots, strict=True):
        cache, dump = case.endswith("Cache"), case.startswith("Shadow")
        for tag in ("before","after"):
            require(display.read(root/f"{tag}-BuildInfo.json") == manifest, "build")
            require({r["path"]:r["sha256"] for r in read_table(root/f"{tag}-files.csv")} == manifest["Files"], "files")
        require((root/"input-1.csv").read_bytes() == display.INPUT.read_bytes()
                and display.read(root/"Complete.json") == payload and (root/"Complete.pb").read_bytes() == catalog,
                "dense fixture")
        if split:
            require((root/"input-2.csv").read_bytes() == (display.INPUT.parent/"input-2.csv").read_bytes(), "seat 2")
        item, sig, window = display.sample(root, "Complete", seats)
        require(item["visuals"] == 10000 and not any(item[k] for k in ("sync_loads","flushes","queued")), "hot load")
        if case == variants[0]:
            anchor = sig
        require(sig == anchor, "states, events or counters changed")
        dest = root/"Complete"
        log = (dest/"game.log").read_text(encoding="utf-8-sig")
        if cache or dump:
            require(f']{CACHE} = "{int(cache)}"' in log, "cache command")
        opts = commands(root, cache, dump)
        if not dump:
            profile = passes.profile(dest, commands=opts, counters=("ShadowCacheUsageMB",), seats=seats)
            samples = passes.align(profile, window)
            require(any(r["ShadowCacheUsageMB"] for r in samples) == cache, "cache not as requested")
            totals.append(dict(case=case, stat="EndDraw", **distribution([r["interval_ms"] for r in window])))
            for k in (*passes.STAGES, "GPUTime", "DrawCall/ShadowDepths", "ShadowCacheUsageMB"):
                totals.append(dict(case=case, stat=k, **distribution([r[k] for r in samples])))
            continue
        # DumpGPU stalls render submission. Preserve the discrepancies and never
        # include either structural trace in a performance comparison.
        header, rows = passes.capture_rows(dest, opts)
        for field, unit in zip(passes.THREADS, ("game_ms","render_ms")):
            require(header.count(field) == 1, field)
            index = header.index(field)
            for r in window:
                value = float(rows[r["draw"]][index])
                if abs(value-float(r[unit])) > .000051:
                    mismatches.append(dict(case=case, draw=r["draw"], stat=field, csv_ms=value, unit_ms=r[unit]))
                    require(unit == "render_ms" and any(r["draw"] in (i,i+1) for i in FRAMES), "unexpected skew")
        for key, val in (("InstanceCulling.AllowBatchedBuildRenderingCommands",0), ("EarlyZPassOnlyMaterialMasking",1),
                         ("CullInstances",1), ("Shadow.Virtual.Enable",0), ("ShadowQuality",5),
                         ("Shadow.CSMShadowDepthReuse","false")):
            require(f']r.{key} = "{val}"' in log, key)
        steps = {r["draw"]:int(r["steps"]) for r in window}
        for frame in FRAMES:
            require(frame in steps, "snapshot outside warm interval")
            views, copies = inspect_frame(root/f"F{frame}", frame)
            require(bool(copies) == cache, "unexpected shadow copies")
            draws.extend(summarize(views, copies, case, frame, steps[frame]))
            if frame == FRAMES[0]:
                previous = views
            else:
                for view, (near,far) in views.items():
                    old_near, old_far = previous[view]
                    changes.append(dict(case=case, view=view, to_near=len(old_far & near), to_far=len(old_near & far)))
    output.mkdir(parents=True)
    write_table(output/"totals.csv", totals)
    if not split:
        write_table(output/"draws.csv", draws)
        write_table(output/"lod_changes.csv", changes)
    if mismatches:
        write_table(output/"dump_skew.csv", mismatches)
    print(f"PASS {len(variants)} windows, same states/events/counters. Diagnostic only. Visual parity unverified.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("package",type=Path)
    parser.add_argument("output",type=Path)
    parser.add_argument("--split", action="store_true", help="Two seats, batched timing only")
    parser.add_argument("--from-raw", type=Path, nargs="+", help="ShadowLive ShadowCache BatchedLive BatchedCache, last two only for --split")
    args = parser.parse_args()
    pkg, out = args.package.resolve(), args.output.resolve()
    if out.exists():
        parser.error("Use a fresh output path.")
    variants = VARIANTS[2:] if args.split else VARIANTS
    if args.from_raw and len(args.from_raw) != len(variants):
        parser.error("Expected raw directories for "+", ".join(variants))
    roots = [p.resolve() for p in args.from_raw] if args.from_raw else [out/k for k in variants]
    if not args.from_raw:
        for case, root in zip(variants, roots):
            opts = commands(root, case.endswith("Cache"), case.startswith("Shadow"))
            display.capture(pkg, root, ("Complete",), gpu_csv=True, commands=opts, seats=2 if args.split else 1)
    audit(pkg, roots, out/"Audit", args.split)
