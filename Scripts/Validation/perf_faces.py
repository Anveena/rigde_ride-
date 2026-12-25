"""PERF-06: compare the actual Win64 support spans with the pre-paging capture."""
import argparse
from pathlib import Path
import shutil
import struct
import sys
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import perf_matrix as matrix
import perf_probe as probe
from perf_rules import read, save
from test_world_baseline import (ROOT, STREAMS, INPUT, check_build, digest, fixture, options, read_table,
                                 require, run, write_table)

# Pin the captures separately from the code that builds faces. Recomputing
# bounds from geometry in the probe can change the last bit under /fp:fast.
ORIGINAL = "8388E06309CC8D7D66353ED4A50D2D8C6F97A212F250FE1D95D17FC6E67F7512"
REFERENCE = ROOT/"Saved/Reports/Tests/Performance/G28/G2810/G2810-Before2"
CASES = {
    "dense": (10000, "bee0e99ff1cedc8615fbc0a7abbbfbbd267cd7641f5bc8daba4c21d3c764f0e1"),
    "uniform": (10000, "1149da3604ae04d17fa121bcc4690ec6f0ba51d307de354b507d27d8b18a8516"),
    "real": (30, "3504981e775799d2ad2ece77b99d0f05fa3eddb9725bba10220eacd100a68b19"),
}
EXE = "RidgeRide/Binaries/Win64/RidgeRide.exe"
DUMP = r"""
        static_assert(sizeof(FSupportFace)==16*sizeof(double));
        TArray<uint8> Capture;
        for (int32 BodyIndex=0;BodyIndex<Contacts.Bodies.Num();++BodyIndex)
        {
            const auto View=Contacts.SupportFaces(BodyIndex);
            const int32 Count=View.Num();
            Capture.Append(reinterpret_cast<const uint8*>(&Count),sizeof(Count));
            if (Count)
                Capture.Append(reinterpret_cast<const uint8*>(View.GetData()),sizeof(FSupportFace)*Count);
        }
        if (!FFileHelper::SaveArrayToFile(Capture,*(FPaths::ProjectSavedDir()/TEXT("faces.bin"))))
            UE_LOG(LogTemp,Fatal,TEXT("Could not record faces"));
"""


def compare(reference, actual, bodies):
    """Both dumps store a signed count per body, followed by raw 16-double faces."""
    offset = total = 0
    for body in range(bodies):
        require(offset+4 <= min(len(actual), len(reference)), f"missing count at body {body}")
        count, = struct.unpack_from("<i", reference, offset)
        current, = struct.unpack_from("<i", actual, offset)
        require(count >= 0 and current == count, f"body {body} faces {current} vs {count}")
        offset += 4
        end = offset + count*128
        require(end <= min(len(actual), len(reference)), f"truncated body {body}")
        if actual[offset:end] != reference[offset:end]:
            at = next(i for i in range(offset, end) if actual[i] != reference[i])
            face, byte = divmod(at-offset, 128)
            field = ("A.x A.y A.z U.x U.y U.z V.x V.y V.z N.x N.y N.z Min.x Min.y Max.x Max.y"
                     .split()[byte//8])
            raise ValueError(f"body {body} face {face} {field} byte {at}: {actual[at]} vs {reference[at]}")
        total += count
        offset = end
    require(offset == len(actual) == len(reference), "trailing bytes")
    return total


def collect(package, temp, raw):
    require(not raw.exists(), "use a fresh report directory")
    info = probe.prepare(package, temp)
    source = ROOT/"Source/RidgeRide/World/Protocol/RuntimeMessages.cpp"
    code = source.read_text(encoding="utf8")
    for name in ("RuntimeMessages.h", "ObjectAssembly.h", "SpatialStore.h"):
        code = code.replace(f'"{name}"', f'"{source.with_name(name).as_posix()}"')
    marker = "if (Contacts.Instances.Num()!=int32(D.total())) return false;"
    require(code.count(marker) == 1, "review the end of assembly")
    probe.relink(package, temp, info, {source: code.replace(marker, marker+DUMP)}, [Path(__file__)])
    raw.mkdir(parents=True)
    for name in ("probe.json", source.name, "original-BuildInfo.json", "original-files.csv"):
        shutil.copyfile(temp/name, raw/name)
    (raw/"input-1.csv").write_text(INPUT, encoding="ascii", newline="")
    game = temp/"Probe"
    for case in CASES:
        with TemporaryDirectory(dir=temp) as folder:
            files, _ = fixture(case, package/"RidgeRide/Maps", Path(folder))
        for name in STREAMS:
            path = game/"RidgeRide/Maps"/name
            if name in files:
                path.write_bytes(files[name])
            else:
                path.unlink(missing_ok=True)
        run(game, raw/f"{case}-1-2-NR", options(raw, 1)+["-LogCmds=LogRideBaseline Verbose", "-seconds=5"])
    require(info == check_build(package, raw, "after"), "package changed")


def audit(raw, out):
    meta = read(raw/"probe.json")
    original = read(REFERENCE/"probe.json")
    require(original["original"] == ORIGINAL and original["version"] == "CacheG2809", "wrong control")
    for folder, record in ((REFERENCE, original), (raw, meta)):
        require(record["changed"] == [EXE] and record["engine"] == original["engine"] and
                probe.sha(folder/"RuntimeMessages.cpp") == record["instrumented_cpp"], "probe source")
    require(meta["instrumentation"].get("perf_faces.py") == probe.sha(Path(__file__)), "probe revision")
    info = read(raw/"original-BuildInfo.json")
    require(info == read(raw/"after-BuildInfo.json") and info["Version"] == meta["version"]
            and info["Files"][EXE] == meta["original"], "build identity")
    for stage in ("original", "after"):
        inventory = read_table(raw/f"{stage}-files.csv")
        require(len(inventory) == len(info["Files"]) and
                {r["path"]: r["sha256"] for r in inventory} == info["Files"], f"{stage} files")
    out.mkdir(parents=True)
    controls = matrix.controls()
    results = []
    for case, (bodies, expected) in CASES.items():
        name = f"{case}-1-2-NR"
        baseline = (REFERENCE/name/"Saved/faces.bin").read_bytes()
        require(digest(baseline) == expected, f"{case}: reference changed")
        actual = (raw/name/"Saved/faces.bin").read_bytes()
        count = compare(baseline, actual, bodies)
        dest = out/case
        dest.mkdir()
        row, _ = matrix.inspect(raw/name, controls, "P7Matrix704", dest)
        results.append(dict(case=case, bodies=bodies, faces=count, bytes=len(actual), sha256=digest(actual),
                            states=row["states_sha"], queries=row["queries_sha"], events=row["events_sha"]))
    write_table(out/"faces.csv", results)
    result = dict(version=meta["version"], original=meta["original"], probe=meta["probe"],
                  reference=ORIGINAL, cases=len(results), bytes=sum(r["bytes"] for r in results))
    save(out/"result.json", result)
    print(result)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="mode", required=True)
    for mode, fields in (("run", "package temp raw"), ("audit", "raw out")):
        command = sub.add_parser(mode)
        for field in fields.split():
            command.add_argument(field, type=lambda value: Path(value).resolve())
    args = parser.parse_args()
    if args.mode == "run":
        collect(args.package, args.temp, args.raw)
        audit(args.raw, args.raw/"Report")
    else:
        audit(args.raw, args.out)
