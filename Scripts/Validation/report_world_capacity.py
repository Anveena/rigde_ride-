"""Cross-check two complete capacity runs, preserving all input, native and rejection differences."""
import argparse
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_world_capacity import (LAB, ROOT, LETTERS, NUMERIC, cases, digest, fixture, pb,
                                 read_table, require, wire, write_table)


def read(folder, legacy):
    require(not (folder/"failures.csv").exists(), f"failed launch in {folder}")
    expected = {f"{axis}-{n}" if n else axis: marker for axis,n,marker in cases(legacy)}
    records = read_table(folder/"results.csv")
    require(len(records) == len(expected) and {r["case"] for r in records} == expected.keys(),
            f"incomplete capacity run {folder}")
    rows = {}
    for row in records:
        case = row["case"]
        accepted = bool(row["native"])
        marker = expected[case]
        require(accepted == (not marker) and marker in row["rejection"], f"{folder}/{case}")
        if accepted:
            raw = folder/case/"Saved/Reports/Tests/WorldData"
            native = raw/("scale-native.csv" if max(int(row["bodies"]),int(row["bindings"])) > 10000
                          else "native.txt")
            require(digest(native.read_bytes()) == row["native"], f"native audit {native}")
        rows[case] = row
    inventory = {case:{} for case in rows}
    for record in read_table(folder/"fixtures.csv"):
        group = inventory[record["case"]]
        require(record["file"] not in group, "duplicate fixture")
        group[record["file"]] = (int(record["bytes"]), record["sha256"])
    require(all(inventory.values()), "missing fixture")
    return rows, inventory


def verify_codec(package, inventory, output):
    # Generate only the isolated object streams. Terrain and unrelated scene files are not staged.
    maps = package/"RidgeRide/Maps"
    bindings = pb.VisualBindings.FromString((maps/(LAB+".visuals.pb")).read_bytes())
    mesh = next(b.mesh for b in bindings.bindings if b.mesh)
    materials = {m["name"] for m in wire.read_physics(maps)["materials"]}
    rows = []
    for axis, n, marker in cases(False):
        case = f"{axis}-{n}" if n else axis
        files, _ = fixture(axis, n, mesh)
        entry = {"id": LAB}
        seen = {}
        with TemporaryDirectory(dir=ROOT/"Saved/Temp/Tests") as tmp:
            for field, data in files.items():
                filename = LAB+"."+wire.STREAMS[field]
                entry[field] = filename
                (Path(tmp)/filename).write_bytes(data)
                seen[filename] = (len(data), digest(data))
            require(seen == inventory[case], f"regenerated fixture changed {case}")
            reason = ""
            try:
                wire.verify_objects(Path(tmp), entry, materials)
            except ValueError as exc:
                reason = str(exc)
        # The reader's available memory budget is machine-specific, not a wire limit.
        passed = bool(reason) == bool(marker and axis != "budget")
        rows.append(dict(case=case, rejected=reason, passed=passed))
        write_table(output/"codec.csv", rows)
        print("PASS" if passed else "FAIL", case, reason, flush=True)
    return all(r["passed"] for r in rows)


def compare(old, new, output, package):
    output.mkdir(parents=True)
    before, source = read(old, True)
    after, candidate = read(new, False)
    rows = []
    for case, a in before.items():
        b = after[case]
        same_input = source[case] == candidate[case]
        # A pre-migration rejection has no native audit. A newly valid case must
        # pass the full runtime assertions in the candidate run.
        same_native = a["native"] == b["native"] if a["native"] else None
        rows.append(dict(case=case, same_input=same_input, same_native=same_native,
                         old_rejection=a["rejection"], rejection=b["rejection"],
                         old_peak=a["runPeak"], peak=b["runPeak"],
                         old_ready_ms=a["ready_ms"], ready_ms=b["ready_ms"]))
    write_table(output/"pairs.csv", rows)
    require(after[NUMERIC+"-1000000"]["native"] == after["instances-1000000"]["native"],
            "legacy to v1 native placement mismatch")
    require(after[NUMERIC+"-1000000"]["native"] != after[LETTERS+"-1000000"]["native"],
            "distinct instance IDs were lost")
    require(all(r["same_input"] and r["same_native"] is not False for r in rows),
            f"input or native difference in {output/'pairs.csv'}")
    if package:
        require((new/"before-BuildInfo.json").read_bytes() == (package/"BuildInfo.json").read_bytes(),
                "wrong candidate package")
        require(verify_codec(package, candidate, output), f"codec differences in {output/'codec.csv'}")
    print("PASS", len(rows), "common inputs,", sum(bool(r["same_native"]) for r in rows), "native audits")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("old", type=Path)
    parser.add_argument("new", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--verify-codec", type=Path, metavar="CANDIDATE")
    args = parser.parse_args()
    compare(args.old, args.new, args.output, args.verify_codec)

