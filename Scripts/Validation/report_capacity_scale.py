"""Check the identity migration against the frozen five workloads without relaxing byte comparisons."""
import argparse
from pathlib import Path
import sys
from zlib import crc32

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_world_scale as scale
from report_world_scale import compare_traces
from test_world_baseline import digest, read_table, write_table, require, wire, world_objects
from test_world_capacity import LAB


def projection(files):
    """Strip only new identity fields. Recalculate offsets, lengths, and CRCs."""
    pb = wire.pb
    objects, stream = LAB + ".objects.pb", LAB + ".instances.pb"
    d = pb.ObjectDirectory.FromString(files[objects])
    require(d.identity_version == 1, "expected explicit identity")
    d.ClearField("identity_version")
    for definition in d.definitions:
        for part in definition.parts:
            require(part.part_id == wire.part_key(part) and part.stable_id == world_objects.stable_id(part.part_id),
                    "legacy part projection changed")
            part.ClearField("part_id")
            part.ClearField("stable_id")
    payload = bytearray()
    inline = d.HasField("inline_block")
    data = d.inline_block if inline else files[stream]
    for block in d.blocks:
        original = data[block.offset:block.offset + block.length]
        require(crc32(original) == block.crc32, "input block checksum")
        chunk = pb.InstanceChunk.FromString(original)
        for item in chunk.items:
            require(item.stable_id == world_objects.stable_id(item.id), "instance projection changed")
            item.ClearField("stable_id")
        encoded = wire.serialize(chunk)
        block.offset, block.length, block.crc32 = len(payload), len(encoded), crc32(encoded)
        payload.extend(encoded)
    result = dict(files)
    if inline:
        require(stream not in files and len(d.blocks) == 1, "ambiguous inline payload")
        d.inline_block = bytes(payload)
    else:
        result[stream] = bytes(payload)
    result[objects] = wire.serialize(d)
    manifest = wire.unpack(files[wire.CATALOG])
    for record in manifest.files:
        if record.name in (objects, stream):
            content = result[record.name]
            record.length, record.crc32 = len(content), crc32(content)
    result[wire.CATALOG] = wire.wrap(manifest)
    return result


def prepare(source, reference, target):
    target.mkdir(parents=True)
    frozen = read_table(reference/"fixtures.csv")
    proof = []
    for count in scale.LEVELS.values():
        for case in scale.CASES:
            files = scale.fixture(source/"RidgeRide/Maps", count, case)
            prior = projection(files)
            for name, data in files.items():
                proof.append(dict(n=count, case=case, file=name, bytes=len(data), sha256=digest(data),
                                  prior_bytes=len(prior[name]), prior_sha256=digest(prior[name]), seed=scale.SEED))
            write_table(target/"projection.csv", proof)
            print("projected", count, case, flush=True)
    check_inputs(frozen, read_table(target/"projection.csv"), True)


def check_inputs(rows, proof, legacy):
    require(len(rows) == len(proof) == 60, "missing input")
    for row, target in zip(rows, proof, strict=True):
        for key in ("n", "case", "file", "bytes", "sha256", "seed"):
            field = "prior_" + key if legacy and key in ("bytes","sha256") else key
            require(row[key] == target[field], f"Different {key} for {row}")


def compare(reference, legacy, modern, target):
    proof = read_table(target/"projection.csv")
    inputs = (reference, legacy, modern)
    for folder in inputs:
        check_inputs(read_table(folder/"fixtures.csv"), proof, folder != modern)
    records = [read_table(d/"runs.csv") for d in inputs]
    summaries = [read_table(d/"summary.csv") for d in inputs]
    require(all(len(r) == 105 for r in records + summaries), "incomplete matrix")
    comparisons, costs = [], []
    for index, group in enumerate(zip(*records, strict=True)):
        a, b, c = group
        key = {k:a[k] for k in ("instances","case","group","mode","iteration")}
        require(all(all(r[k] == v for k,v in key.items()) for r in group), str(key))
        same = {k: a[k] == b[k] == c[k] for k in ("native_sha","states_sha","queries_sha","contacts","seats",
                                                    "blocks","visuals","actors","models","width","height","quality",
                                                    "nanite","budget_us","switches")}
        comparisons.append(dict(**key, **same))
        for label, r, summary in zip(("reference","legacy","modern"),group,summaries,strict=True):
            measure = summary[index]
            require(all(measure[k] == v for k,v in key.items()), "summary order")
            row = {k:r[k] for k in ("read_ms","parse_ms","reference_ms","convert_ms","index_ms","mesh_ms",
                                    "create_ms","ready_ms","first_draw_ms","peak_bytes","end_bytes","p95_us",
                                    "budget_us","maximum_us","allocations","parses","mesh_loads")}
            row.update({k:measure[k] for k in ("over","candidates_p95","frame_ms_p95","us_p99")})
            costs.append(dict(**key, build=label, **row))
    write_table(target/"equal.csv", comparisons)
    write_table(target/"observations.csv", costs)
    require(all(all(r.values()) for r in comparisons), "five-tier native, query, or state difference")
    require(not any(float(r[k]) for r in costs for k in ("over","allocations","parses","mesh_loads")),
            "absolute budget or warm-path violation")
    compare_traces(legacy, modern)
    views = []
    for left, right in zip(read_table(legacy/"display.csv"), read_table(modern/"display.csv"), strict=True):
        require(left["run"] == right["run"], "live replay order")
        views.append(dict(run=left["run"], **{k: left[k] == right[k]
                          for k in ("views", "steps", "states", "events", "queries", "distances")}))
    write_table(target/"views.csv", views)
    require(len(views) == 84 and all(all(r.values()) for r in views), "live replay difference")
    print("PASS 60 payloads per encoding, 105 matched runs per build, absolute budgets and warm counters")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reference", type=Path)
    parser.add_argument("target", type=Path)
    parser.add_argument("--prepare", type=Path, metavar="PACKAGE")
    parser.add_argument("--compare", nargs=2, type=Path, metavar=("LEGACY","MODERN"))
    args = parser.parse_args()
    if args.prepare:
        prepare(args.prepare, args.reference, args.target)
    if args.compare:
        compare(args.reference, *args.compare, args.target)
    if not args.prepare and not args.compare:
        parser.error("supply --prepare or --compare")
